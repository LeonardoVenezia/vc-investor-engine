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
NAME_TOKEN = r"(?:[A-ZÁÉÍÓÚÑÜ]\.|[A-ZÁÉÍÓÚÑÜ][\w'’´-]*)"
NAME_CONNECTOR = r"(?:de|da|do|dos|das|del|la|van|von|der|y|e)"
NAME_LINE = re.compile(rf"^{NAME_TOKEN}(?:\s+(?:(?:{NAME_CONNECTOR})\s+)*{NAME_TOKEN}){{1,4}}$")
EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
# "nora [at] pinewood [dot] vc" -> nora@pinewood.vc
OBFUSCATED_EMAIL = re.compile(
    r"([\w.+-]+)\s*(?:\[|\()?\s*(?:at|arroba)\s*(?:\]|\))?\s*([\w-]+(?:\s*(?:\[|\()?\s*(?:dot|punto)\s*(?:\]|\))?\s*[\w-]+)+)",
    re.IGNORECASE)
BAD_EMAIL_HOSTS = ("example.com", "sentry.io", "wixpress.com", "domain.com", "email.com")
IMAGE_EXT = (".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp")
# "CEO of Acme Robotics" / "Founder at Bluepeak" is somebody else's team, usually quoted in a
# news or portfolio block. It is the one false positive that shows up on real fund pages.
# "de Inversiones" is a Spanish role, not another company; "de Nimbus AI" is a company.
ROLE_CONTEXT = {"inversiones", "inversión", "inversion", "operaciones", "finanzas", "tecnología",
                "tecnologia", "capital", "riesgo", "portafolio", "patrimonio", "negocio", "negocios"}
EXTERNAL_ROLE = re.compile(
    r"\b(?:of|at)\s+[A-ZÁÉÍÓÚÑÜ]|\b(?:de|del|da|do|dos|das)\s+([A-ZÁÉÍÓÚÑÜ][\wáéíóúñãõç]+)", re.UNICODE)


def _external(s: str) -> bool:
    m = EXTERNAL_ROLE.search(s or "")
    if not m:
        return False
    if m.group(1):
        return m.group(1).lower() not in ROLE_CONTEXT
    return True
ROLE_ONLY = re.compile(r"^(?:%s)\b[\w\s&/,-]{0,40}$" % ROLE_RE.pattern, re.I)


def _norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", s or "")
    s = "".join(c for c in s if not unicodedata.combining(c))
    return " ".join(s.lower().replace("’", "'").split()).strip(" .,;:-")


# Headings are capitalised like names ("Our Team"), so they need an explicit stop list.
NAME_STOP = {"team", "people", "about", "contact", "portfolio", "equipo", "nosotros", "contacto",
             "equipe", "time", "leadership", "liderazgo", "firm", "fund", "company", "fondo",
             "home", "inicio", "news", "noticias", "notícias", "careers", "carreras"}


def _name_ok(s: str) -> bool:
    s = s.strip()
    if not NAME_LINE.match(s):
        return False
    words = s.split()
    if len(words) < 2 or len(words) > 6:
        return False
    if any(_norm(w).strip(".") in NAME_STOP for w in words):
        return False
    if ROLE_RE.search(_norm(s)):
        return False
    return not ROLE_RE.fullmatch(s)


def _role_ok(s: str) -> bool:
    s = s or ""
    if _external(s):                     # role of somebody at another company
        return False
    # accents are stripped before matching so "Sócio" hits the role list
    return bool(ROLE_RE.search(_norm(s))) and len(s.split()) <= 6


def extract(text: str) -> dict:
    lines = [ln.strip() for ln in text.split("\n") if ln.strip()]
    team, emails = [], []
    for i, line in enumerate(lines):
        plain = re.sub(r"\s*<[^>]+>\s*$", "", line)          # drop trailing <url> from anchors
        if ":" in plain:
            left, _, right = plain.partition(":")
            if _role_ok(left.strip()) and _name_ok(right.strip()):
                team.append({"name": " ".join(right.split()), "role": " ".join(left.split())})
                continue
        for sep in (",", " - ", " — ", " – "):
            if sep in plain:
                left, _, right = plain.partition(sep)
                if _name_ok(left) and _role_ok(right):
                    team.append({"name": " ".join(left.split()), "role": " ".join(right.split())})
                break
        else:
            if _name_ok(plain) and i + 1 < len(lines):
                nxt = re.sub(r"\s*<[^>]+>\s*$", "", lines[i + 1])
                if _role_ok(nxt) and not _name_ok(nxt):
                    team.append({"name": " ".join(plain.split()), "role": " ".join(nxt.split())})
        if "linkedin.com/in/" in line:
            # "and our analyst Tom Lee <https://linkedin.com/in/tom-lee>" -> Tom Lee
            head = line.split("<")[0]
            cands = re.findall(r"[A-ZÁÉÍÓÚÑÜ][\w'’-]+(?:\s+[A-ZÁÉÍÓÚÑÜ][\w'’-]+){1,3}", head)
            if cands:
                cand = cands[-1].strip()
                role_m = ROLE_RE.search(head[: head.find(cand)] if cand in head else "")
                team.append({"name": cand, "role": role_m.group(0) if role_m else None})
        for local, host in OBFUSCATED_EMAIL.findall(line):
            host = re.sub(r"\s*(?:\[|\()?\s*(?:dot|punto)\s*(?:\]|\))?\s*", ".", host.strip())
            cand = f"{local}@{host}".lower()
            if EMAIL_RE.fullmatch(cand) and cand not in emails:
                emails.append(cand)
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
