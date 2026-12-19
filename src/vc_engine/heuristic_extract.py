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

from vc_engine.emails import clean_emails
from vc_engine.sections import heading_kind, strip_mark
import unicodedata

ROLE_WORDS = {
    "partner", "managing partner", "general partner", "founding partner", "venture partner",
    "operating partner", "principal", "associate", "analyst", "director", "managing director",
    "investment director", "founder", "co-founder", "ceo", "cto", "coo", "cfo", "chairman",
    "head", "chief", "vice president", "vp", "socio", "socia", "directora", "director general",
    "analista", "gerente", "presidente",
    # titles funds invent that still show up as a short role line
    "lead", "manager", "entrepreneur in residence", "investor",
    "diretor", "diretora", "coordenador", "coordenadora", "associe", "associee", "associes",
    "md", "gp", "eir", "lp", "cio", "cto", "coo", "cfo",
    "venture partner", "platform", "talent", "operations", "finance",
    "controller", "bookkeeper", "chief of staff", "special advisor", "senior advisor",
    "legal counsel", "executive assistant", "marketing", "financial accountant",
}
ROLE_RE = re.compile(
    r"\b(?:" + "|".join(sorted((re.escape(r) for r in ROLE_WORDS), key=len, reverse=True))
    + r")(?:s|es)?\b", re.I)   # "Partners" is the same role as "Partner"
HONORIFIC = re.compile(r"^(?:Dr|Dra|Mr|Mrs|Ms|Mme|Mlle|Prof|Sr|Sra|Srta|Ing|Lic)\.\s+", re.IGNORECASE)
NAME_SEPARATORS = (",", " - ", " \u2014 ", " \u2013 ", " | ", " \u00b7 ", " \u2022 ")  # text order


# "Jay Lichter, Ph.D.", "Jesse Zondervan, PhD": la credencial va detras del nombre y no es parte
# del nombre ni un cargo
CREDENTIALS = re.compile(r"(?:,)?\s*\b(?:Ph\.?\s?D|M\.?\s?D|MBA|CPA|CFA|JD|Esq|MSc|BSc|MPH|RN)"
                         r"\b\.?,?\s*$", re.IGNORECASE)


def _strip_honorific(s: str) -> str:
    out = HONORIFIC.sub("", s.strip()).strip()
    for _ in range(3):
        trimmed = CREDENTIALS.sub("", out).strip(" ,")
        if trimmed == out:
            break
        out = trimmed
    return out


NAME_TOKEN = r"(?:[A-ZÁÉÍÓÚÑÜ]\.|[A-ZÁÉÍÓÚÑÜ][\w'’´-]*)"
NAME_CONNECTOR = r"(?:de|da|do|dos|das|del|la|van|von|der|y|e)"
# Case matters: NAME_LINE must not accept "nadia on linkedin" as a name, so the suffix is
# spelled out in both cases instead of compiling the whole pattern case-insensitively.
NAME_SUFFIX = r"(?:[Jj]r|[Ss]r|[Ii][Ii]|[Ii][Ii][Ii]|[Ii][Vv]|[Pp]h[Dd]|[Mm][Bb][Aa]|[Ee]sq)\.?"
NAME_LINE = re.compile(
    rf"^{NAME_TOKEN}(?:\s+(?:(?:{NAME_CONNECTOR})\s+)*{NAME_TOKEN}){{1,4}}(?:\s+{NAME_SUFFIX})?$")
EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
# "nora [at] pinewood [dot] vc" -> nora@pinewood.vc
OBFUSCATED_EMAIL = re.compile(
    r"([\w.+-]+)\s*(?:\[|\()?\s*(?:at|arroba)\s*(?:\]|\))?\s*([\w-]+(?:\s*(?:\[|\()?\s*(?:dot|punto)\s*(?:\]|\))?\s*[\w-]+)+)",
    re.IGNORECASE)
BAD_EMAIL_HOSTS = ("example.com", "sentry.io", "wixpress.com", "domain.com", "email.com")
IMAGE_EXT = (".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp")
# "CEO of Acme Robotics" / "Founder at Bluepeak" is somebody else's team, usually quoted in a
# news or portfolio block. It is the one false positive that shows up on real fund pages.
# Only the titles that news and portfolio blocks actually use for somebody else's team.
# "Head of Platform" or "Director de Inversiones" are our own roles and must survive.
EXTERNAL_HEADS = {"ceo", "cto", "coo", "cfo", "founder", "co-founder", "cofounder", "president",
                  "chairman", "chief"}
ROLE_CONTEXT = {"inversiones", "inversión", "inversion", "operaciones", "finanzas", "tecnología",
                "tecnologia", "capital", "riesgo", "portafolio", "patrimonio", "negocio", "negocios"}
EXTERNAL_ROLE = re.compile(
    r"\b(?:of|at)\s+[A-ZÁÉÍÓÚÑÜ]|\b(?:de|del|da|do|dos|das)\s+([A-ZÁÉÍÓÚÑÜ][\wáéíóúñãõç]+)", re.UNICODE)


def _external(s: str) -> bool:
    n = _norm(s)
    head = n.split()[0].strip(",") if n.split() else ""
    if head not in EXTERNAL_HEADS:
        return False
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


# A section label is not a person: "Investment Professionals", "Our Team", "Board of Advisors".
SECTION_WORDS = {"investment", "investments", "professional", "professionals", "team", "teams",
                 "leadership", "people", "staff", "management", "board", "advisors", "advisers",
                 "investors", "our", "the", "of", "and", "y", "e", "equipo", "nosso", "time",
                 "socios", "sócios", "dirección", "directorio", "members", "miembros",
                 "team members"}


def _decoration(text: str) -> bool:
    """A heading with no words ("##", "#", "## ##") marks nothing: it is decoration."""
    return not re.sub(r"[#\s\u00b7•|\-–—*]+", "", text or "").strip()


def _section_label(s: str) -> bool:
    words = re.findall(r"[a-záéíóúñ]+", s.lower())
    return bool(words) and all(w in SECTION_WORDS or w in FIRM_TOKENS for w in words)


def _name_ok(s: str) -> bool:
    s = _strip_honorific(s.strip())
    if _section_label(s):
        return False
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
    # "Chief of Staff / Analyst", "Partner & Investment Committee": compound titles are titles
    parts = [x.strip() for x in re.split(r"\s*/\s*|\s*&\s*|\s+and\s+", s or "") if x.strip()]
    if len(parts) > 1 and all(_role_words(x) for x in parts):
        return True
    return _role_ok_simple(s)


def _role_phrase(s: str) -> bool:
    """A title written as a list: "Co-founder, Chairman", "Partner, CFO & CCO".

    Each comma-separated part has to be a title on its own. Without this, a role line like
    "Co-founder, Chairman" is name-shaped ("Word, Word") and a heading over it is read as
    somebody else's section instead of a person's card.
    """
    parts = [x.strip() for x in (s or "").split(",") if x.strip()]
    return len(parts) >= 2 and all(_role_words(x) for x in parts)


def _role_words(s: str) -> bool:
    """A role phrase, judged on its words alone: "Chief of Staff" is a title even though "Chief"
    on its own usually introduces somebody else's title at another company."""
    return bool(ROLE_RE.search(_norm(s or ""))) and len((s or "").split()) <= 6


# Titulos genericos que la heuristica de "cargo de otra empresa" rechaza por error: "Chief of
# Staff" se lee como "chief ... of <otra empresa>" y "Special Advisor" ni siquiera esta en la lista.
# Se aceptan solo al emparejar un nombre con el cargo que tiene al lado, nunca al leer una tabla.
KNOWN_TITLES = {"chief of staff", "special advisor", "special adviser", "senior advisor",
                "senior adviser", "legal counsel", "general counsel", "executive assistant",
                "marketing", "financial accountant", "office & communications coordinator",
                "platform", "counsel", "bookkeeper"}


def _role_ok_pair(s: str) -> bool:
    """A title that pairs with the name next to it, including the titles the vocabulary misses."""
    if _role_ok(s) or _role_phrase(s):
        return True
    # "Head of Venture Systems & Operations at Wilbe": el "at <empresa>" cierra el cargo
    if " at " in (s or ""):
        head, _, tail = s.rpartition(" at ")
        if head.strip() and (_role_ok(head) or _role_phrase(head)):
            return True
    return " ".join(_norm(s or "").split()) in KNOWN_TITLES


def _role_ok_simple(s: str) -> bool:
    s = s or ""
    # "General Counsel" y compañia: la heuristica de cargo externo los descarta por error
    if " ".join(_norm(s).split()) in KNOWN_TITLES:
        return len(s.split()) <= 6
    if _external(s):                     # role of somebody at another company
        return False
    # accents are stripped before matching so "Sócio" hits the role list
    return bool(ROLE_RE.search(_norm(s))) and len(s.split()) <= 6


def _column_pairs(lines: list[str]) -> tuple[dict[int, str], set[int]]:
    """Names stacked in one column and roles stacked in another.

    HTML order puts all the names first and then all the roles, so pairing by adjacency
    attaches the first role to the last name. When a run of k names is followed by a run of k
    roles, pair them in order instead.
    """
    pairs: dict[int, str] = {}
    blocked: set[int] = set()
    i = 0
    while i < len(lines):
        if _name_ok(lines[i]):
            j = i
            while j < len(lines) and _name_ok(lines[j]):
                j += 1
            k = j
            while k < len(lines) and _role_ok(lines[k]) and not _name_ok(lines[k]):
                k += 1
            names, roles = list(range(i, j)), lines[j:k]
            # Exact counts are required: with 3 names and 2 roles, pairing the tail is a guess.
            if len(names) > 1 and len(names) == len(roles):
                for idx, role in zip(names, roles):
                    pairs[idx] = role
                i = k
                continue
            if len(names) > 1 and k > j:
                # a name run whose role run does not match in length: abstain for the whole
                # run, and block the adjacent roles too so the fallback rule cannot pair a
                # name with a role that belongs to somebody else in the other column.
                # (A name run with no roles at all is left alone: those names can still be
                # reported as people with no title, under a team heading.)
                blocked.update(names)
                blocked.update(range(j, k))
                i = max(j, k)
                continue
        i += 1
    return pairs, blocked


def _blocks(text: str) -> list[list[str]]:
    """Split the pruned text on blank lines: one list of lines per visual block."""
    blocks, cur = [], []
    for ln in text.split("\n"):
        ln = ln.strip()
        if ln:
            cur.append(ln)
        elif cur:
            blocks.append(cur); cur = []
    if cur:
        blocks.append(cur)
    return blocks


LOCATION_LINE = re.compile(r"^[A-Z][\w'’ .-]+,\s*(?:[A-Z]{2}|[A-Z][a-z]+)$")


def _affiliation(lines: list[str], j: int) -> bool:
    """Does the line after a person's role name another organisation?

    "Lydia Jett" / "Investment Partner" / "Softbank": the third line is where she works, not our
    fund, so she is an external expert. A location ("San Francisco, CA"), an email, a heading or a
    sentence is not an affiliation, and when the line is ambiguous this returns False: the rule
    only fires on a clear organisation name, never on a guess.
    """
    if j >= len(lines):
        return False
    text, is_head = strip_mark(lines[j])
    nxt = text.strip()
    if not nxt or is_head or "@" in nxt or "<" in nxt:
        return False
    if _role_ok(nxt) or LOCATION_LINE.match(nxt):
        return False
    words = nxt.split()
    if len(words) > 4:
        return False                      # a sentence, not an organisation
    if _firm_shaped(nxt):
        return True                       # "Share Ventures", "Plexo Capital"
    return len(words) == 1 and nxt[:1].isupper()      # "Softbank"


def _merge_name_role_blocks(blocks: list[list[str]]) -> list[list[str]]:
    """Join a name block with the role block right under it.

    Real pages often put every element in its own block: "## Sean Sebastian" is one block and
    "Partner" the next, so a name and its title never meet inside one block. When two consecutive
    blocks are single lines and the first is a name and the second is only a role, that is the
    page's own card order, so they are read together. Nothing else is merged.
    """
    out: list[list[str]] = []
    i = 0
    while i < len(blocks):
        b = blocks[i]
        if len(b) == 1 and i + 1 < len(blocks) and len(blocks[i + 1]) == 1:
            head, _ = strip_mark(b[0])
            nxt, _ = strip_mark(blocks[i + 1][0])
            if (_name_ok(head) and (_role_phrase(nxt) or (_role_ok(nxt) and not _name_ok(nxt)))
                    and " | " not in nxt and not _firm_shaped(head)):
                # the block under the role says where the person works: an external expert, not
                # our fund's team. Abstain instead of attributing them to the fund.
                if i + 2 < len(blocks) and len(blocks[i + 2]) == 1:
                    third, _ = strip_mark(blocks[i + 2][0])
                    if _affiliation([third], 0):
                        i += 3
                        continue
                out.append([b[0], blocks[i + 1][0]])
                i += 2
                continue
            # the mirror case: the role comes first and the person's name block is below it
            if ((_role_ok(head) or _role_phrase(head)) and not _name_ok(head) and _name_ok(nxt)
                    and not _role_ok(nxt) and not _role_phrase(nxt) and " | " not in nxt):
                out.append([b[0], blocks[i + 1][0]])
                i += 2
                continue
        # A heading over a card: the name is its own one-line block and the block under it
        # opens with the title and then the biography ("## Arjun Sethi" / "Co-founder,
        # Chairman" / "Arjun is ..."). Only the first line of the next block is the title;
        # the rest stays its own block so the biography is never read as a person.
        if len(b) == 1 and i + 1 < len(blocks) and blocks[i + 1]:
            head, _ = strip_mark(b[0])
            first, _ = strip_mark(blocks[i + 1][0])
            if (_name_ok(head) and (_role_phrase(first) or (_role_ok(first) and not _name_ok(first)))
                    and not _firm_shaped(head) and " | " not in first):
                out.append([b[0], blocks[i + 1][0]])
                rest = blocks[i + 1][1:]
                if rest:
                    blocks[i + 1] = rest
                else:
                    i += 1
                i += 1
                continue
            if ((_role_ok(head) or _role_phrase(head)) and not _name_ok(head)
                    and _name_ok(first) and not _role_ok(first) and " | " not in first):
                out.append([b[0], blocks[i + 1][0]])
                rest = blocks[i + 1][1:]
                if rest:
                    blocks[i + 1] = rest
                else:
                    i += 1
                i += 1
                continue
        out.append(b)
        i += 1
    return out


# A block this big is a page section, not a person's card: sharing it says nothing about
# whether the role belongs to the name, so such pairs are kept but marked unverified.
MAX_CARD_LINES = 6

# A firm's own name is name-shaped ("Two Rivers", "Northline Ventures"). Under a team heading a
# line is only a person if it does not carry one of these words.
# "led by X", "founded by X": a cue that the next name-like sequence is a person. Used only for
# names, never for roles, and only inside a team section.
# "our team is led by ..." carries the section signal inside the sentence itself, which is the
# only way a page with no team heading can still yield its people.
TEAM_HINT = re.compile(r"\b(?:our|the)\s+team\b|\bequipo\b|\bnosso time\b", re.IGNORECASE)
PROSE_CUE = re.compile(
    r"\b(?:led by|joined by|supported by|founded by|run by|headed by|partners? at|"
    r"dirigido por|liderado por|fundado por)\b", re.IGNORECASE)
FIRM_TOKENS = {"ventures", "venture", "capital", "partners", "partner", "fund", "funds", "management",
               "seed", "equity", "advisory",
               "group", "holdings", "holding", "vc", "llc", "lp", "inc", "advisors", "advisers",
               "investments", "equity", "asset", "assets", "company", "co", "gmbh", "sarl",
               # company-suffix words: "Acme Robotics", "Northline Labs", "Vega Technologies"
               "robotics", "labs", "lab", "technologies", "technology", "solutions", "systems",
               "software", "health", "bio", "biosciences", "therapeutics", "energy", "data",
               "analytics", "digital", "media", "networks", "industries", "international",
               "sgr", "family", "office", "trust", "bank", "ventures."}


ROLE_START = re.compile(
    r"\b(?:Partner|Director|Manager|Analyst|Associate|Principal|Officer|Advisor|Adviser|"
    r"Assistant|Controller|CFO|CEO|COO|CTO|Head of|Chief|President|Chair|Scientist|Consultant|"
    r"Middle Office|Investment|Senior|Legal|Finance|ESG|Impact|Platform|Operations|Founder|"
    r"General|Managing|Executive|Vice President|Board|Talent|Marketing|People|Sprints|"
    r"Sustainability|Counsel|Tax|Compliance|Investor Relations)\b")


# Same role words, but allowed to start in the middle of a glued token ("SSAssociate"): a page
# that glues the role onto the name leaves no word boundary in front of it.
ROLE_INLINE = re.compile(ROLE_START.pattern.replace(r"\b(?:", "(?:", 1), ROLE_START.flags)


TESTIMONIAL_ROLE = re.compile(r"^(?:ceo|cto|coo|cfo|founder|co-?founders?|founder & ceo|ceo & founder|"
                              r"co-?founder & ceo|ceo & co-?founder)$", re.I)
FIRST_PERSON = re.compile(r"\b(?:i|we|our|my|us)\b", re.I)


def _portfolio_quote(lines: list[str], i: int, role: str) -> bool:
    """A portfolio founder's testimonial, not the fund's team.

    The page prints the founder with their own company title and then their quote: a long
    paragraph in the first person, or one about the fund backing them. Fund staff never look
    like that, and attributing a founder to the fund is the worst error this tool can make.
    """
    if not TESTIMONIAL_ROLE.match(role.strip()):
        return False
    for j in range(i + 1, min(len(lines), i + 5)):
        plain, _ = strip_mark(lines[j])
        plain = plain.strip()
        if len(plain) < 100:
            continue
        return bool(FIRST_PERSON.search(plain) or re.search(r"\b(?:fund|investor|invested|backed|seed round)\b", plain, re.I))
    return False


UI_STOPWORDS = {"join us", "read more", "read bio", "view profile", "learn more", "who we are",
                "our team", "the team", "contact us", "meet the team", "see more", "show more"}
PERSON_URL = re.compile(r"/[^\s<>]*(?:team|people|person|bios?|bio|who-we-are|our-team|staff)[^\s<>]*",
                       re.I)
ORG_WORD = re.compile(r"\b(?:vc|ventures?|capital|partners?|fund|llc|inc|corp|group|labs?|"
                      r"holdings?|management|advisors?|advisers?|bank|trust|equity)\b", re.I)


ROLE_IN_BIO = re.compile(
    r"\b(?:is|serves as|joined[^.]{0,40}?as|works as)\s+(?:the\s+|a\s+|an\s+)?"
    r"((?:[A-Z][\w&/-]*)(?:\s+(?:of|and|&|for|the|[A-Z][\w&/-]*)){0,4})")


def _role_from_bio(lines: list[str], i: int) -> str | None:
    """The title a biography states in its first sentence, or None when it is not explicit.

    Only an "is / serves as / joined as <title>" construction counts, and the title has to be one
    the vocabulary knows. A biography that does not say it plainly leaves the role empty: an empty
    cell is visible, a wrong title is not.
    """
    for j in range(i + 1, min(len(lines), i + 4)):
        plain, _ = strip_mark(lines[j])
        plain = re.sub(r"\s*<[^>]+>\s*$", "", plain).strip()
        if len(plain) < 40:
            continue
        sentence = re.split(r"(?<=[.!?])\s", plain)[0][:200]
        for m in ROLE_IN_BIO.finditer(sentence):
            cand = re.sub(r"\s+(?:of|at|and|&|for|the)$", "", m.group(1).strip(" ,.;:")).strip()
            if (_role_ok(cand) or _role_phrase(cand)) and not _name_ok(cand):
                return " ".join(cand.split())
        return None
    return None


def _firm_shaped(name: str) -> bool:
    return any(w.strip(".,").lower() in FIRM_TOKENS for w in name.split())


SUB_SECTION = "sub"   # a heading inside the page that is not a team heading
NON_TEAM_SECTIONS = {"board", "news", "press", "portfolio", "careers", "hiring", "advisor",
                     "adviser", "speaking", "events", "blog", "companies", "collective",
                     "community", "network", "council", "committee", "experts", "mentor",
                     "scout", "scouts", "advisory"}


def _emails_only(lines: list[str]) -> list[str]:
    out: list[str] = []
    for line in lines:
        for local, host in OBFUSCATED_EMAIL.findall(line):
            host = re.sub(r"\s*(?:\[|\()?\s*(?:dot|punto)\s*(?:\]|\))?\s*", ".", host.strip())
            cand = f"{local}@{host}".lower()
            if EMAIL_RE.fullmatch(cand) and cand not in out:
                out.append(cand)
        for m in EMAIL_RE.findall(line):
            low = m.lower()
            if low.endswith(IMAGE_EXT) or any(h in low for h in BAD_EMAIL_HOSTS):
                continue
            if low not in out:
                out.append(low)
    return out


def _extract_block(lines: list[str], section: str = "") -> tuple[list[dict], list[str]]:
    strict = section == "team_strict"      # pair names with titles, but no bare names
    if strict:
        section = "team"
    if section in NON_TEAM_SECTIONS:
        # a board, press, portfolio or careers list is not the fund's team: nothing on it
        # becomes a person, whatever the line looks like
        return [], _emails_only(lines)
    if section == SUB_SECTION and not any(TEAM_HINT.search(ln) for ln in lines):
        # a sub-section (another company's page) is not our team either, unless a line says
        # in so many words that the team being described is ours
        return [], _emails_only(lines)
    column_roles, blocked = _column_pairs(lines)
    consumed: set[int] = set()
    adjacent: list[tuple[int, dict]] = []      # (name line index, person) from the adjacency rule
    team: list[dict] = []
    emails: list[str] = []
    for i, line in enumerate(lines):
        # emails are collected before any person rule can skip the line: a table row or a
        # "Name — email" line is both a person and a contact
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
        plain, is_heading = strip_mark(line)
        plain = re.sub(r"\s*<[^>]+>\s*$", "", plain)
        if is_heading and (_decoration(plain) or not plain.strip()):
            continue                      # a bare "##" is decoration, not a section
        if is_heading:
            # una tarjeta puede poner una linea vacia o un "##" suelto entre el nombre y el
            # cargo ("## Heather Stickel" / "##" / "## Executive Assistant")
            nxt = ""
            for _j in range(i + 1, min(len(lines), i + 4)):
                _p, _ = strip_mark(lines[_j])
                _p = re.sub(r"\s*<[^>]+>\s*$", "", _p).strip()
                if _p and not _decoration(_p):
                    nxt = _p
                    break
            # "## Sofia Duarte" followed by her title is a person; "## Acme Robotics" followed
            # by "Maria Lopez, CEO" is another company's section, not our team
            role_over_name = _role_ok_pair(plain) and _name_ok(nxt) and not _role_ok_pair(nxt)
            if not ((_name_ok(plain) and _role_ok_pair(nxt) and not _name_ok(nxt)) or role_over_name):
                continue
        if i in blocked:
            continue
        if i in column_roles:
            team.append({"name": " ".join(plain.split()), "role": column_roles[i],
                         "evidence": line, "role_evidence": column_roles[i],
                         "pairing": "column", "pairing_unverified": True})
            continue
        # "LinkedInAshok RampalliChief of Staff / Analyst": a site label glued in front, and the
        # role glued to the name at a lower-to-upper case boundary
        glued = re.sub(r"^(?:LinkedIn|Linkedin|Linkedin:|LinkedIn:)\s*", "", plain)
        # a card's UI label in front of the text: "View Profile→Avichal GargGeneral Partner"
        glued = re.sub(r"^(?:View Profile|View Bio|Read more|Read bio|Read Bio|Learn more|Bio)\s*[\u2192>\-\u2013\u2014]?\s*", "", glued, flags=re.I)
        for m in sorted(re.finditer(r"(?<=[a-z])(?=[A-Z])", glued), key=lambda x: -x.start()):
            nm, rl = glued[: m.start()].strip(), glued[m.start():].strip()
            if _name_ok(nm) and _role_ok(rl) and not _name_ok(rl) and len(rl.split()) <= 5:
                team.append({"name": " ".join(_strip_honorific(nm).split()), "role": " ".join(rl.split()),
                             "evidence": line})
                consumed.add(i)
                break
        if i in consumed:
            continue
        # "Monika Adamowicz Head of People <https://site/team/monika>": the link marks a person
        # card, and the text in front of it is that person's name followed by their role
        if "<http" in line and line.rstrip().endswith(">"):
            head_text = re.sub(r"\s*<http\S*>\s*$", "", line).strip()
            head_text = re.sub(r"^(?:LinkedIn|Linkedin)\s*", "", head_text)
            # "View Bio Martin Gedalin Partner <https://…>": la etiqueta de interfaz no es el nombre
            head_text = re.sub(r"^(?:MEET|View Profile|View Bio|Read more|Read bio|Read Bio|Learn more|Bio)"
                               r"\s*[\u2192>\-\u2013\u2014]?\s*", "", head_text, flags=re.I)
            for m in ROLE_INLINE.finditer(head_text):
                nm, rl = head_text[: m.start()].strip(" ,-\u2013\u2014"), head_text[m.start():].strip()
                if _name_ok(nm) and _role_ok(rl) and not _name_ok(rl):
                    team.append({"name": " ".join(_strip_honorific(nm).split()), "role": " ".join(rl.split()),
                                 "evidence": line})
                    consumed.add(i)
                    break
            if i in consumed:
                continue
        if " | " in plain:
            cells = [c.strip() for c in plain.split("|") if c.strip()]
            # "Gavin Uberti | Robert Wachen" sobre "Co-Founders": dos personas con un cargo
            # compartido. Se emiten todas las celdas que son nombre, con el mismo cargo.
            names = [c for c in cells if _name_ok(c)]
            role = next((x for x in cells if _role_ok(x) and not _name_ok(x)), None)
            if role is None and names:
                nxt_line = ""
                for _j in range(i + 1, min(len(lines), i + 4)):
                    _p, _ = strip_mark(lines[_j])
                    _p = re.sub(r"\s*<[^>]+>\s*$", "", _p).strip()
                    if _p and not _decoration(_p):
                        nxt_line = _p
                        break
                if _role_ok(nxt_line) and not _name_ok(nxt_line):
                    role = nxt_line
                    consumed.add(i + 1)
            if len(names) > 1 and role:
                for c in names:
                    team.append({"name": " ".join(c.split()), "role": " ".join(role.split()), "evidence": line})
                continue
            for j, c in enumerate(cells):
                if _name_ok(c):
                    r2 = next((x for x in cells[j + 1:] if _role_ok(x)), None)
                    team.append({"name": " ".join(c.split()), "role": " ".join(r2.split()) if r2 else None,
                                 "evidence": line})
                    break
            continue
        if ":" in plain:
            left, _, right = plain.partition(":")
            if _role_ok(left.strip()) and _name_ok(right.strip()):
                team.append({"name": " ".join(right.split()), "role": " ".join(left.split()), "evidence": line})
                continue
        # "BillHelman": una linea de una sola palabra con mayuscula interna, bajo una seccion de
        # equipo y con el enlace en la linea siguiente. Se parte solo si las dos mitades son
        # nombres propios plausibles; si no, no se toca.
        if (section in ("team", "") or TEAM_HINT.search(plain)) and " " not in plain.strip():
            tok = plain.strip()
            for m in re.finditer(r"(?<=[a-z])(?=[A-Z])", tok):
                left, right = tok[: m.start()], tok[m.start():]
                if (len(left) >= 3 and len(right) >= 3 and left[0].isupper() and right[0].isupper()
                        and left.isalpha() and right.isalpha()):
                    team.append({"name": left + " " + right, "role": None, "evidence": line,
                                 "role_missing": True})
                    consumed.add(i)
                    break
            if i in consumed:
                continue
        # "Kevin Kinsella <https://.../bios/kevin-kinsella>": una tarjeta de persona sin cargo
        # impreso. Bajo una seccion de equipo el nombre solo sigue siendo una persona: se emite
        # con el cargo vacio y marcado, nunca heredado de la fila de arriba. No se aceptan
        # nombres de organizacion ni etiquetas de interfaz, que tambien vienen con enlace.
        if ((section in ("team", "") or TEAM_HINT.search(plain)) and "<http" in line
                and PERSON_URL.search(line)):
            cand = re.sub(r"\s*<[^>]+>\s*$", "", plain).strip()
            cand = re.sub(r"^(?:MEET|Meet|View Profile|View Bio|Read more|Read bio|Read Bio|Learn more|Bio)"
                          r"\s*[\u2192>\-\u2013\u2014]?\s*", "", cand, flags=re.I)
            low = " ".join(cand.lower().split())
            nxt2 = ""
            for _j in range(i + 1, min(len(lines), i + 3)):
                _p, _ = strip_mark(lines[_j])
                _p = re.sub(r"\s*<[^>]+>\s*$", "", _p).strip()
                if _p:
                    nxt2 = _p
                    break
            if low in UI_STOPWORDS or ORG_WORD.search(cand) or _firm_shaped(cand):
                cand = ""
            if cand and " " not in cand:
                # "BillHelman": una sola palabra con mayuscula interna. Solo se parte si las dos
                # mitades son nombres propios plausibles; si no, se deja como esta.
                for m in re.finditer(r"(?<=[a-z])(?=[A-Z])", cand):
                    left, right = cand[:m.start()], cand[m.start():]
                    if (len(left) >= 3 and len(right) >= 3 and left[0].isupper() and right[0].isupper()
                            and left.isalpha() and right.isalpha()):
                        cand = left + " " + right
                        break
            if (cand and _name_ok(cand) and len(cand.split()) <= 4
                    and not (_role_ok(nxt2) or _role_phrase(nxt2))):
                pass
                team.append({"name": " ".join(_strip_honorific(cand).split()), "role": None,
                             "evidence": line, "role_missing": True})
                continue
        # "Ana Ruiz \u2014 ana@vega.vc": a name with an email where the title would be
        if section in ("team", "") or TEAM_HINT.search(plain):
            m = re.match(r"^(.+?)\s+[\u2014\u2013-]\s+([\w.+-]+@[\w-]+\.[\w.]{2,})$", plain)
            if m and _name_ok(m.group(1)):
                team.append({"name": " ".join(_strip_honorific(m.group(1)).split()), "role": None,
                             "evidence": line, "role_missing": True})
                continue
        # the separator that appears first in the line is the one that splits it
        found = [(plain.find(sep), sep) for sep in NAME_SEPARATORS if sep in plain]
        if found:
            _, sep = min(found)
            left, _, right = plain.partition(sep)
            # "Ana Ruiz and Beto Salas, Partners": two people, one title
            parts = re.split(r"\s+(?:and|y|&)\s+", left) if not _name_ok(left) else [left]
            people = [x for x in parts if _name_ok(x)]
            if people and _role_ok(right):
                for person in people:
                    team.append({"name": " ".join(_strip_honorific(person).split()),
                                 "role": " ".join(right.split()), "evidence": line})
                consumed.add(i)
        else:
            if _name_ok(plain) and i + 1 < len(lines):
                # "Adam Eliason" / linea vacia / "Controller": la linea en blanco no rompe el par
                nxt = ""
                for _j in range(i + 1, min(len(lines), i + 4)):
                    _p, _ = strip_mark(lines[_j])
                    _p = re.sub(r"\s*<[^>]+>\s*$", "", _p).strip()
                    if _p:
                        nxt = _p
                        break
                if _role_ok_pair(nxt) and not _name_ok(nxt):
                    if _portfolio_quote(lines, i + 1, nxt):
                        continue
                    consumed.add(i + 1)   # this role line is taken; do not read it as a header
                    if _affiliation(lines, i + 2):
                        # the card says where this person works: it is not our fund's team
                        consumed.add(i + 1)
                        continue
                    person = {"name": " ".join(plain.split()), "role": " ".join(nxt.split()),
                              "evidence": line + "\n" + lines[i + 1]}
                    if len(lines) > MAX_CARD_LINES:
                        person["pairing"] = "generic_block"
                        person["pairing_unverified"] = True
                        adjacent.append((i, person))
                    team.append(person)
        if section == "team" or TEAM_HINT.search(plain):
            for m in PROSE_CUE.finditer(plain):
                tail = plain[m.end():]
                cands = re.findall(r"[A-ZÁÉÍÓÚÑÜ][\w'’-]+(?:\s+[A-ZÁÉÍÓÚÑÜ][\w'’-]+){1,3}", tail)
                if cands:
                    cand = cands[0].strip()
                    if not _firm_shaped(cand) and not any(p["name"].lower() == cand.lower() for p in team):
                        team.append({"name": cand, "role": None, "evidence": line,
                                     "role_missing": True, "role_source": "prose"})
        if (i not in consumed and _role_ok(plain) and not _name_ok(plain) and "," not in plain
                and len(plain.split()) <= 5 and i + 1 < len(lines)
                and len(lines) <= MAX_CARD_LINES):
            j = i + 1
            while j < len(lines) and not strip_mark(lines[j])[0].strip():
                j += 1                      # "##" decoration between the role and the name
            nxt_name = (re.sub(r"\s*<[^>]+>\s*$", "", strip_mark(lines[j])[0])
                        if j < len(lines) else "")
            if _name_ok(nxt_name) and not _role_ok(nxt_name):
                team.append({"name": " ".join(nxt_name.split()), "role": " ".join(plain.split()),
                             "evidence": line + "\n" + lines[i + 1]})
        if (section == "team" and not strict and _name_ok(plain) and not _firm_shaped(plain)
                and not any(p["name"].lower() == plain.lower() for p in team)):
            # a person whose title this page never states: the name is evidenced, the role is
            # unknown, and no role is invented for them
            team.append({"name": " ".join(plain.split()), "role": None,
                         "evidence": line, "role_missing": True})
        if not _name_ok(plain) and "," not in plain and " | " not in plain:
            words = plain.split()
            for cut in (2, 1):          # "Grace Kim Principal" -> name + title
                if len(words) > cut:
                    head, tail = " ".join(words[:-cut]), " ".join(words[-cut:])
                    if _name_ok(head) and _role_ok(tail) and not _name_ok(tail):
                        team.append({"name": " ".join(_strip_honorific(head).split()),
                                     "role": " ".join(tail.split()), "evidence": line})
                        consumed.add(i)
                        break
        if "linkedin.com/in/" in line:
            head = line.split("<")[0]
            cands = re.findall(r"[A-Z\u00c1\u00c9\u00cd\u00d3\u00da\u00d1\u00dc][\w'\u2019-]+(?:\s+[A-Z\u00c1\u00c9\u00cd\u00d3\u00da\u00d1\u00dc][\w'\u2019-]+){1,3}", head)
            if cands:
                cand = cands[-1].strip()
                role_m = ROLE_RE.search(head[: head.find(cand)] if cand in head else "")
                team.append({"name": cand, "role": role_m.group(0) if role_m else None, "evidence": line})
    _resolve_alternation(lines, adjacent)
    return team, emails


def _resolve_alternation(lines: list[str], adjacent: list[tuple[int, dict]]) -> None:
    """A block that alternates name/role for its whole length is not a vague list of names.

    In a generic block the pairing of a name with the line under it is normally unverified: the
    page could be a names column followed by a titles column. But when EVERY line of the block is
    consumed by the pattern name, role, name, role... with no leftover and at least two pairs,
    the page itself states the pairs in order. The pairing is then verified by alternation, which
    is weaker than a single-line "Name, Role" quote, so it keeps its own label.
    """
    if len(adjacent) < 2:
        return
    starts = sorted(i for i, _ in adjacent)
    if starts != list(range(starts[0], starts[-1] + 2, 2)):
        return                      # gaps: some line was not part of a pair
    if starts[-1] + 1 != len(lines) - 1:
        return                      # stray lines after the run
    before = [ln for ln in lines[: starts[0]] if strip_mark(ln)[0].strip()]
    if before and not strip_mark(lines[starts[0] - 1])[1]:
        return                      # content (not just a heading) sits between the top and the run
    for _, person in adjacent:
        person.pop("pairing_unverified", None)
        person["pairing"] = "alternation"
        person["pairing_basis"] = "alternation"


def extract(text: str) -> dict:
    """Return {"team": [{"name", "role", "evidence"}], "emails": [...]}.

    Each visual block is read on its own: a name and a role only belong together when they sit
    in the same block. `evidence` is the exact source line, and any consumer drops a person whose
    quote is not in the page text.
    """
    team: list[dict] = []
    emails: list[str] = []
    section = ""
    _last_label = ""            # ultimo encabezado reconocido: una seccion externa no se reabre
    _blocks_all = _merge_name_role_blocks(_blocks(text))
    for _bi, block in enumerate(_blocks_all):
        # a heading can be its own block or the first line of the block it introduces
        head_text, is_head = strip_mark(block[0]) if block else ("", False)
        if (not is_head and len(block) == 1 and heading_kind(head_text) is not None
                and _section_label(head_text)):
            # a section label that the pruner did not mark ("TEAM MEMBERS") still opens a section
            section = heading_kind(head_text)
        if (is_head and len(block) > 1 and section in ("", SUB_SECTION)
                and _last_label not in NON_TEAM_SECTIONS
                and _name_ok(head_text) and not _firm_shaped(head_text)):
            # "## Arjun Sethi" over "Co-founder, Chairman": a person's card reopens the team
            # even after a heading that had ended it. Only from the neutral or sub-section
            # state: a board, press or portfolio section is never reopened by a card.
            second, _ = strip_mark(block[1])
            if _role_phrase(second) or (_role_ok(second) and not _name_ok(second)):
                section = "team"
        if is_head and len(head_text.split()) > 12:
            # una frase con marca de encabezado es texto, no un titulo de seccion: si se toma
            # como encabezado, cierra la seccion de equipo y se pierde todo lo que viene
            # ("## Our team here at Building Ventures includes experienced investors, ...")
            is_head = False
        if (len(block) == 1 and is_head and _name_ok(head_text) and len(head_text.split()) <= 4
                and not _firm_shaped(head_text) and " ".join(head_text.lower().split()) not in UI_STOPWORDS
                and not ORG_WORD.search(head_text) and _bi + 1 < len(_blocks_all)
                and (section in ("team", "") or TEAM_HINT.search(head_text))):
            # "## Karen Roter Davis" con la biografia en el bloque siguiente y sin cargo impreso:
            # bajo una seccion de equipo es una persona. El cargo sale de la biografia solo si
            # esta dicho de forma explicita; si no, queda vacio y marcado.
            _nb = _blocks_all[_bi + 1]
            _n0, _nh = strip_mark(_nb[0]) if _nb else ("", False)
            _n0 = re.sub(r"\s*<[^>]+>\s*$", "", _n0).strip()
            if not _nh and len(_n0) >= 80 and not _role_ok(_n0) and not _role_phrase(_n0):
                _bio = _role_from_bio(list(_nb), -1)
                _person = {"name": " ".join(_strip_honorific(head_text).split()), "role": _bio,
                           "evidence": block[0]}
                if _bio:
                    _person["role_evidence"] = _bio
                    _person["role_from"] = "bio"
                else:
                    _person["role_missing"] = True
                team.append(_person)
                continue
        if is_head and not _decoration(head_text):
            # "## The Collective <https://...>": el enlace pegado no cambia el nombre de la
            # seccion, y sin quitarlo la seccion deja de reconocerse
            kind = heading_kind(re.sub(r"\s*<[^>]+>\s*$", "", head_text))
            if kind:
                section = kind
                _last_label = kind
            elif not (_name_ok(head_text) and len(block) > 1
                      and _role_ok(strip_mark(block[1])[0]) and not _name_ok(strip_mark(block[1])[0])
                      and "," not in strip_mark(block[1])[0]):
                # A short heading inside the team section that is not a company name and not a
                # known section ("Filter", "Our Crew") is decoration: it does not mean the team
                # ended. Anything longer or firm-shaped still ends it.
                role_over_name = (len(block) > 1 and _role_ok(head_text)
                                  and _name_ok(strip_mark(block[1])[0]))
                if role_over_name:
                    # a card that is a title over a person's name is a person card even when a
                    # previous heading had ended the section
                    section = "team" if section in ("", SUB_SECTION) else section
                    t, e = _extract_block(block, section)
                    team += t
                    emails += e
                    continue
                words = head_text.split()
                prose = len(words) >= 5 and any(w[:1].islower() for w in words[1:])
                keep = ((prose or (section == "team" and len(words) <= 3))
                        and not _firm_shaped(head_text))
                if keep:
                    # pairs still count, but a bare name does not: a portfolio founder's name
                    # under a decorative heading must not become team
                    section = "team_strict"
                else:
                    # a heading that is neither team nor a known section and is not somebody's
                    # name over their title (a portfolio company name, say) means we have left the
                    # fund's own team: nobody in this block is attributed to it
                    section = SUB_SECTION
        t, e = _extract_block(block, section)
        team += t
        emails += e
    # un fundador de portafolio no es el equipo del fondo: si su cargo es el de su propia
    # empresa y debajo viene su testimonio, se descarta
    if team:
        text_lines = text.split("\n")
        kept = []
        for p_ in team:
            role = p_.get("role") or ""
            if TESTIMONIAL_ROLE.match(role.strip()):
                ev = (p_.get("evidence") or "").split("\n")[0].strip()
                idx = next((j for j, ln in enumerate(text_lines) if ev and ev in ln), None)
                if idx is not None and _portfolio_quote(text_lines, idx + 1, role):
                    continue
            kept.append(p_)
        team = kept
    # a card is often a name block over a title block, so the quote joins two lines that sit
    # apart in the page. The contract is a quote the page contains, so when the joined form is
    # not contiguous the quote becomes the name line and the title line moves to role_evidence.
    for p in team:
        ev = p.get("evidence") or ""
        if "\n" in ev and ev not in text:
            parts = [x for x in ev.split("\n") if x.strip()]
            if parts:
                p["evidence"] = parts[0]
                if len(parts) > 1 and not p.get("role_evidence"):
                    p["role_evidence"] = parts[1]
    # a quote may join two lines that sit in different blocks, so it is verified line by line
    team = [p for p in team
            if all(part.strip() in text for part in (p.get("evidence") or "").split("\n") if part.strip())]
    seen, out = set(), []
    for p in team:
        # una credencial academica ("Jesse Zondervan, PhD") no es parte del nombre
        p["name"] = _strip_honorific(p["name"])
        # "Acre Venture Partners", "KH2 Capital", "Dynamo Ventures": el nombre de la firma nunca es
        # una persona, aunque la pagina lo ponga en una tarjeta con un cargo al lado
        if _firm_shaped(p["name"]):
            continue
        if (p["name"].split() or [""])[0].lower() in {"your", "our", "the", "we", "my"}:
            continue
        key = _norm(p["name"])
        if key and key not in seen:
            seen.add(key)
            out.append(p)
    return {"team": out, "emails": clean_emails(emails)}


if __name__ == "__main__":  # tiny manual check
    import sys

    print(extract(sys.stdin.read()))
