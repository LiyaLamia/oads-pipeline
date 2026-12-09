"""Wording rules for everything shown in the deck (slides, notes, charts):
no dashes used as separators, and 'discipline' in place of 'arXiv group'. Hyphens inside words (OADS-URL,
Third-party) stay."""
import re

RULES = [
    (r"\bField: discipline \((8 top-level disciplines, primary category)\)", r"Discipline: \1"),
    (r"\bfield composition\b", "discipline composition"), (r"\bField composition\b", "Discipline composition"),
    (r"\bevery field\b", "every discipline"), (r"\bfield size\b", "discipline size"),
    (r"\barXiv groups\b", "disciplines"), (r"\barXiv group\b", "discipline"), (r"\bArXiv group\b", "Discipline"),
    (r"\bgroups\b", "disciplines"), (r"\bgroup\b", "discipline"), (r"\bGroups\b", "Disciplines"), (r"\bGroup\b", "Discipline"),
    (r"(RQ[\d.]+)\s*[–—]\s*(RQ)", r"\1 to \2"),
    (r"(\d{4})\s*[–—]\s*(\d{4})", r"\1 to \2"),            # 1992–2024 -> 1992 to 2024
    (r"(\d[\d.,]*%?)\s*[–—]\s*(\d)", r"\1 to \2"),          # 83–97% -> 83 to 97%
    (r"\s+—\s+", ", "),
    (r"\s+–\s+", ": "),
    (r"(\w)[–—](\w)", r"\1 \2"),                            # document–URL -> document URL
    (r"[–—]", ""),
]


def _tail(m):
    head, tail = m.group(1), m.group(2)
    t = tail if tail[:2].isupper() else tail[0].lower() + tail[1:]
    return f"{head}, {t}"


def clean(s):
    if not s or not isinstance(s, str):
        return s
    s = re.sub(r"^(.*\S)\s+—\s+([^—\n]+?)\s*$", _tail, s, flags=re.M)   # 'Title — All URLs' -> 'Title (All URLs)'
    for a, b in RULES:
        s = re.sub(a, b, s, flags=re.M)
    return s
