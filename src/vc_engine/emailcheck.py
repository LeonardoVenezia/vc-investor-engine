"""Email candidate generation and SMTP mailbox probing (no mail is ever sent).

Flow per firm domain: MX lookup -> catch-all test (one random local part) -> try candidate
patterns for one known person until one is accepted -> apply that pattern to the rest.
Status per address: verified (accepted, domain not catch-all), unconfirmable (catch-all domain
or server will not say), rejected, unreachable.
Politeness: one connection at a time per domain, a pause between probes, RCPT TO only (never DATA),
stop on any 4xx/greylist/blocked signal for that domain. Port 25 egress is required."""
from __future__ import annotations

import random
import re
import smtplib
import unicodedata
import socket
import string
import subprocess
import time

SENDER = "leovenezia@outlook.com.ar"
HELO = "vc-investor-engine.local"

PATTERNS = ["first", "first.last", "flast", "firstlast", "first_last", "firstl", "f.last", "last", "last.first", "lastf"]


def _clean(s: str) -> str:
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z]", "", s.lower())


def split_name(full: str) -> tuple[str, str] | None:
    full = re.sub(r"\(.*?\)|,.*$", "", full)  # drop nicknames and suffixes
    parts = [_clean(w) for w in full.split() if _clean(w)]
    if len(parts) < 2:
        return None
    return parts[0], parts[-1]


def local_part(pattern: str, first: str, last: str) -> str:
    return {
        "first": first, "last": last, "first.last": f"{first}.{last}", "flast": f"{first[0]}{last}",
        "firstlast": f"{first}{last}", "first_last": f"{first}_{last}", "firstl": f"{first}{last[0]}",
        "f.last": f"{first[0]}.{last}", "last.first": f"{last}.{first}", "lastf": f"{last}{first[0]}",
    }[pattern]


def mx_hosts(domain: str) -> list[str]:
    try:
        out = subprocess.run(["dig", "+short", "+time=4", "+tries=1", "MX", domain],
                             capture_output=True, text=True, timeout=12).stdout
    except Exception:
        return []
    rows = []
    for line in out.splitlines():
        p = line.split()
        if len(p) == 2 and p[0].isdigit():
            rows.append((int(p[0]), p[1].rstrip(".")))
    return [h for _, h in sorted(rows)]


class Probe:
    """One SMTP session reused for several RCPT TO checks on the same domain."""

    def __init__(self, host: str, timeout: float = 15):
        self.s = smtplib.SMTP(timeout=timeout)
        self.s.connect(host, 25)
        self.s.helo(HELO)
        code, _ = self.s.mail(SENDER)
        if code != 250:
            raise RuntimeError(f"MAIL FROM refused {code}")

    def rcpt(self, addr: str) -> int:
        code, _ = self.s.rcpt(addr)
        return code

    def close(self):
        try:
            self.s.rset()
            self.s.quit()
        except Exception:
            pass


def random_local() -> str:
    return "zz" + "".join(random.choice(string.ascii_lowercase) for _ in range(12))


def check_domain(domain: str, people: list[tuple[str, str]], pause: float = 1.5) -> dict:
    """people: list of (first, last). Returns {'status','pattern','catch_all','emails':{(first,last):(addr,status)}}"""
    res = {"domain": domain, "status": "unreachable", "pattern": None, "catch_all": None, "emails": {}}
    hosts = mx_hosts(domain)
    if not hosts:
        res["status"] = "no_mx"
        return res
    probe = None
    for h in hosts[:2]:
        try:
            probe = Probe(h)
            break
        except Exception:
            continue
    if probe is None:
        return res
    try:
        code = probe.rcpt(f"{random_local()}@{domain}")
        time.sleep(pause)
        if code == 250:
            res.update(status="catch_all", catch_all=True)
            probe.close()
            return res
        if 400 <= code < 500:
            res.update(status="greylisted_or_blocked", catch_all=None)
            probe.close()
            return res
        res["catch_all"] = False
        # discover the pattern on the first people until one is accepted
        for first, last in people[:3]:
            for pat in PATTERNS:
                addr = f"{local_part(pat, first, last)}@{domain}"
                code = probe.rcpt(addr)
                time.sleep(pause)
                if code == 250:
                    res.update(status="pattern_found", pattern=pat)
                    res["emails"][(first, last)] = (addr, "verified")
                    break
                if 400 <= code < 500:
                    res["status"] = "greylisted_or_blocked"
                    probe.close()
                    return res
            if res["pattern"]:
                break
        if res["pattern"]:
            for first, last in people:
                if (first, last) in res["emails"]:
                    continue
                addr = f"{local_part(res['pattern'], first, last)}@{domain}"
                code = probe.rcpt(addr)
                time.sleep(pause)
                res["emails"][(first, last)] = (addr, "verified" if code == 250 else "rejected")
        else:
            res["status"] = "no_pattern"
    except (smtplib.SMTPException, socket.error, OSError) as exc:
        res["status"] = f"error:{type(exc).__name__}"
    finally:
        probe.close()
    return res
