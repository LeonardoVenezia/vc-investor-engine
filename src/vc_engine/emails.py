"""Email hygiene shared by the pattern extractor and the model path.

The base had zero malformed addresses but a couple of placeholders ("name@domain.com",
"company@domain.com") that would look like contacts in a directory. Placeholders and vendor
noise are dropped; a mismatch between the address domain and the firm's website is *not*
dropped, because most such mismatches are legitimate brand variants, so it is only flagged.
"""
from __future__ import annotations

import re

EMAIL_RE = re.compile(r"^[\w.+-]+@[\w-]+(?:\.[\w-]+)+$")
IMAGE_EXT = (".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp")
JUNK_DOMAINS = {
    "domain.com", "example.com", "example.org", "email.com", "yourdomain.com",
    "sentry.io", "wixpress.com", "sentry.wixpress.com", "godaddy.com",
}
JUNK_LOCAL = {"name", "yourname", "email", "youremail", "user", "username", "company",
              "example", "test", "info@example"}
FREE_DOMAINS = {"gmail.com", "outlook.com", "hotmail.com", "yahoo.com", "icloud.com",
                "aol.com", "protonmail.com", "proton.me", "live.com", "gmx.com"}


def is_junk(email: str) -> bool:
    e = (email or "").strip().lower()
    if not EMAIL_RE.match(e) or e.endswith(IMAGE_EXT):
        return False if not EMAIL_RE.match(e) else True
    local, _, domain = e.partition("@")
    return domain in JUNK_DOMAINS or local in JUNK_LOCAL


def clean_emails(values) -> list[str]:
    out: list[str] = []
    for v in values or []:
        e = (v or "").strip().lower()
        if not EMAIL_RE.match(e) or is_junk(e):
            continue
        if e not in out:
            out.append(e)
    return out


def domain_mismatch(email: str, website: str | None) -> bool:
    """True when the address domain is unrelated to the firm's own site (an audit flag)."""
    if not email or "@" not in email or not website:
        return False
    site = website.lower()
    brand = email.split("@")[1].split(".")[0]
    return bool(brand) and brand not in site


def is_free_mail(email: str) -> bool:
    return "@" in (email or "") and email.split("@")[1].lower() in FREE_DOMAINS
