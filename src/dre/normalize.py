"""Pure normalization helpers. Originals are never modified; callers keep both values."""
from __future__ import annotations

import re
import unicodedata
from datetime import date, datetime
from typing import Dict, Optional, Tuple

LEGAL_SUFFIXES = {"gmbh", "ltd", "co", "inc", "llc", "sl", "ab", "bv", "ag", "sa", "sp", "zoo", "plc", "corp"}
# abbreviation -> full wording (documented synonym table)
SYNONYMS = {"ind": "industrial", "temp": "temperature", "cb": "circuit breaker", "rcd": "residual current", "trfmr": "transformer",
            "conn": "connector", "photo": "photoelectric", "mini": "miniature"}
DROP_TOKENS = {"eu", "new"}


def strip_accents(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c))


def norm_text(s: Optional[str]) -> str:
    """Lowercase, no accents, punctuation to spaces (dots inside numbers kept), single spaces."""
    if not s:
        return ""
    s = strip_accents(str(s)).lower()
    s = re.sub(r"[-_/]", " ", s)
    s = re.sub(r"[^a-z0-9. ]", " ", s)
    s = re.sub(r"(?<!\d)\.|\.(?!\d)", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def norm_brand(s: Optional[str]) -> str:
    toks = norm_text(s).split()
    while len(toks) > 1 and toks[-1] in LEGAL_SUFFIXES:
        toks.pop()
    return " ".join(toks)


def norm_name(name: Optional[str], brand_norm: str = "") -> str:
    """Product name for comparison: brand words and noise removed, abbreviations expanded."""
    brand_tokens = set(brand_norm.split())
    out = []
    for t in norm_text(name).split():
        if t in brand_tokens or t in DROP_TOKENS:
            continue
        out.append(SYNONYMS.get(t, t))
    return " ".join(" ".join(out).split())


def name_key(name_norm: str) -> str:
    """Order-insensitive key: 'motor x industrial' equals 'industrial motor x'."""
    return " ".join(sorted(name_norm.split()))


def ean_valid(d: str) -> bool:
    if len(d) != 13 or not d.isdigit():
        return False
    s = sum(int(c) * (3 if i % 2 else 1) for i, c in enumerate(d[:12]))
    return (10 - s % 10) % 10 == int(d[12])


def norm_ean(raw: Optional[str]) -> Tuple[Optional[str], bool]:
    """(digits or None, passes the check digit). Spaces and hyphens are removed."""
    d = re.sub(r"\D", "", raw or "")
    if not d:
        return None, False
    return d, ean_valid(d)


def norm_mpn(raw: Optional[str]) -> Optional[str]:
    s = re.sub(r"[^A-Z0-9]", "", (raw or "").upper())
    return s or None


def parse_number(text: Optional[str], decimal: Optional[str] = None) -> Optional[float]:
    """Locale-aware number parser. `decimal` is '.' or ',' when the partner's convention is known."""
    s = re.sub(r"[^\d.,\-]", "", (text or "").strip())
    if not s or s in "-.,":
        return None
    if decimal == ",":
        s = s.replace(".", "").replace(",", ".")
    elif decimal == ".":
        s = s.replace(",", "")
    elif "," in s and "." in s:
        s = s.replace(",", "") if s.rfind(".") > s.rfind(",") else s.replace(".", "").replace(",", ".")
    elif "," in s:
        head, _, tail = s.rpartition(",")
        s = head.replace(",", "") + "." + tail if len(tail) in (1, 2) else s.replace(",", "")
    try:
        return float(s)
    except ValueError:
        return None


_WEIGHT_RE = re.compile(r"^\s*([\d.,\-]+)\s*([A-Za-z]*)\s*$")


def parse_weight(text: Optional[str], default_unit: str, decimal: Optional[str]) -> Tuple[Optional[float], Optional[str]]:
    """Value and unit as submitted. A unit inside the text wins over the partner default."""
    if not text or not text.strip():
        return None, None
    m = _WEIGHT_RE.match(text)
    if not m:
        return None, None
    unit = (m.group(2) or "").lower() or (default_unit if default_unit != "mixed" else "")
    return parse_number(m.group(1), decimal), (unit or None)


def to_kg(value: Optional[float], unit: Optional[str], factors: Dict[str, float]) -> Optional[float]:
    if value is None or unit is None or unit not in factors:
        return None
    return value * factors[unit]


def parse_date(text: Optional[str], fmt: str) -> Optional[date]:
    try:
        return datetime.strptime((text or "").strip(), fmt).date()
    except ValueError:
        return None
