"""Section context for a pruned page: which heading a block sits under.

Used for two things: deciding whether a name without a role can be a person at all (only under
a team-like heading), and rejecting quotes that come from news, portfolio, advisor or board
sections. Kept in its own module so the pattern extractor and the evidence filter share it.
"""
from __future__ import annotations

import re

TEAM = re.compile(r"team|people|equipo|equipe|nosso time|leadership|who we are|staff|firm|about us|"
                  r"professionals|investors|investment team|our people|partners",
                  re.IGNORECASE)
# "Our network", "Mentor network", "Advisory council": people listed there are external experts
# presented with their own company, not the fund's team.
OTHER = re.compile(r"news|press|portfolio|companies|board|advisor|adviser|noticias|notícias|"
                   r"conselho|speaking|events|blog|jobs|careers|hiring|"
                   r"network|mentor|mentors|scout|advisory|council|committee|experts|collective|"
                   r"community|board partners", re.IGNORECASE)


HEADING_MARK = "## "


def strip_mark(line: str) -> tuple[str, bool]:
    """Return (text, is_heading) for a pruned line."""
    if line.startswith(HEADING_MARK):
        return line[len(HEADING_MARK):].strip(), True
    return line.strip(), False


def heading_kind(line: str) -> str | None:
    """Classify a short line as a section heading, or None if it is not one."""
    text = line.strip()
    if not text or len(text.split()) > 5 or " | " in text or "," in text:
        return None
    # primero lo que saca a la seccion del equipo: "Board Partners" y "Advisory Council" llevan
    # palabras del equipo ("partners") pero son consejo, no equipo
    m = OTHER.search(text)
    if m:
        return m.group(0).lower()
    if TEAM.search(text):
        return "team"
    return None


def section_of(text: str, needle: str) -> str:
    """The heading a quoted line sits under ('team', 'news', ..., or 'unknown')."""
    current = ""
    for ln in (ln.strip() for ln in text.split("\n")):
        if not ln:
            continue
        kind = heading_kind(ln)
        if kind:
            current = kind
        if needle and needle in ln:
            return current or "unknown"
    return "unknown"
