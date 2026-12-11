"""Deterministic (no-AI) extraction baseline: people and emails out of pruned page text.

Its only job is to be a measurable floor. The LLM path (extract.py) has to beat it on the
same labelled fixtures, and this module says by how much without spending anything.

Patterns, all on the pruned text where one block is one line:
    Name Surname, Role            Maria Fernandez, Managing Partner
    NAME SURNAME - Role           ANA MARTINEZ - General Partner
    Name Surname  + next line Role
Emails: plain text emails, minus image filenames and vendor noise.
"""
from __future__ import annotations

import re
import unicodedata

ROLE_WORDS = {
    "partner", "managing partner", "general partner", "founding partner", "venture partner",
    "operating partner", "principal", "associate", "analyst", "director", "managing director",
    "investment director", "founder", "co-founder", "ceo", "cto", "coo", "cfo", "chairman",
    "head", "chief", "vice president", "vp", "socio", "socia", "directora", "director general",
    "analista", "gerente", "presidente",
}
ROLE_RE = re.compile("|".join(sorted((re.escape(r) for r in ROLE_WORDS), key=len, reverse=True)), re.I)
NAME_LINE = re.compile(r"^[A-ZÁÉÍÓÚÑÜ][\w'’´-]+(?:\s+[A-ZÁÉÍÓÚÑÜ][\w'’´.-]+){1,3}$")
EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
BAD_EMAIL_HOSTS = ("example.com", "sentry.io", "wixpress.com", "domain.com", "email.com")
IMAGE_EXT = (".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp")
ROLE_ONLY = re.compile(r"^(?:%s)\b[\w\s&/,-]{0,40}$" % ROLE_RE.pattern, re.I)


def _norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", s or "")
    s = "".join(c for c in s if not unicodedata.combining(c))
    return " ".join(s.lower().replace("’", "'").split()).strip(" .,;:-")


def _name_ok(s: str) -> bool:
    s = s.strip()
    if not NAME_LINE.match(s):
        return False
    words = s.split()
    if len(words) < 2 or len(words) > 4:
        return False
    return not ROLE_RE.fullmatch(s)


def _role_ok(s: str) -> bool:
    return bool(ROLE_RE.search(s or "")) and len((s or "").split()) <= 6


def extract(text: str) -> dict:
    lines = [ln.strip() for ln in text.split("\n") if ln.strip()]
    team, emails = [], []
    for i, line in enumerate(lines):
        plain = re.sub(r"\s*<[^>]+>\s*$", "", line)          # drop trailing <url> from anchors
        for sep in (",", " - ", " — ", " – "):
            if sep in plain:
                left, _, right = plain.partition(sep)
                if _name_ok(left) and _role_ok(right):
                    team.append({"name": " ".join(left.split()), "role": " ".join(right.split())})
                break
        else:
            if _name_ok(plain) and i + 1 < len(lines):
                nxt = re.sub(r"\s*<[^>]+>\s*$", "", lines[i + 1])
                if ROLE_ONLY.match(nxt) and not _name_ok(nxt):
                    team.append({"name": " ".join(plain.split()), "role": " ".join(nxt.split())})
        if "linkedin.com/in/" in line:
            # "and our analyst Tom Lee <https://linkedin.com/in/tom-lee>" -> Tom Lee
            head = line.split("<")[0]
            cands = re.findall(r"[A-ZÁÉÍÓÚÑÜ][\w'’-]+(?:\s+[A-ZÁÉÍÓÚÑÜ][\w'’-]+){1,3}", head)
            if cands:
                cand = cands[-1].strip()
                role_m = ROLE_RE.search(head[: head.find(cand)] if cand in head else "")
                team.append({"name": cand, "role": role_m.group(0) if role_m else None})
        for m in EMAIL_RE.findall(line):
            low = m.lower()
            if low.endswith(IMAGE_EXT) or any(h in low for h in BAD_EMAIL_HOSTS):
                continue
            if low not in emails:
                emails.append(low)
    seen, out = set(), []
    for p in team:
        key = _norm(p["name"])
        if key and key not in seen:
            seen.add(key)
            out.append(p)
    return {"team": out, "emails": emails}


if __name__ == "__main__":  # tiny manual check
    import sys

    print(extract(sys.stdin.read()))
