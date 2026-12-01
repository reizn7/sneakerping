"""Small parsing helpers: sizes, style codes, seller labels, embedded JSON."""

from __future__ import annotations

import json
import re

from .models import SellerLabel

# --- sizes -----------------------------------------------------------------

_UK = re.compile(r"^\s*(?:uk|ind|india)?\s*-?\s*(\d{1,2}(?:\.5)?)\b", re.I)


def parse_uk_size(label: str | None) -> float | None:
    """'UK 9' / 'UK9' / '9' / '6 (EU 39)' / '9.5' -> 9.0 etc. US/EU-only labels -> None."""
    if not label:
        return None
    s = label.strip()
    if re.match(r"^\s*(us|eu|cm)\b", s, re.I):
        return None
    m = _UK.match(s)
    if not m:
        return None
    v = float(m.group(1))
    return v if 1 <= v <= 16 else None


# --- style codes -------------------------------------------------------------

# ASICS 1201A995-200, Nike FQ8249-104 / DD1391-100, adidas IE3437 / B75806,
# New Balance U9060EEB / BB550WT1, Puma 396463-01, Onitsuka 1183A201-100
_STYLE_PATTERNS = [
    re.compile(r"\b(1[012]\d{2}[AB]\d{3})[-._ ]?(\d{3})\b"),  # ASICS / Onitsuka
    re.compile(r"\b([A-Z]{2}\d{4})[-._ ]?(\d{3})\b"),  # Nike / Jordan
    re.compile(r"\b(\d{6})[-._ ](\d{2})\b"),  # Puma
]


def norm_style(code: str | None) -> str | None:
    if not code:
        return None
    c = re.sub(r"[^A-Z0-9]", "", code.upper())
    return c or None


def find_style_code(text: str | None) -> str | None:
    if not text:
        return None
    for pat in _STYLE_PATTERNS:
        m = pat.search(text.upper())
        if m:
            return "".join(m.groups())
    return None


# --- sellers -----------------------------------------------------------------

# Lower-cased substrings that identify a brand's own Indian selling entity.
BRAND_SELLERS = (
    "asics india",
    "asicsindia",
    "asipl",
    "nike india",
    "nikeindia",
    "puma sports india",
    "pumaindia",
    "puma india",
    "adidas india",
    "adidasindia",
    "new balance",
    "newbalance",
    "skechers south asia",
    "converse",
    "onitsuka",
    "reebok india",
    "vans",
    "crocs india",
)


def seller_label(seller: str | None) -> SellerLabel:
    if not seller:
        return SellerLabel.UNKNOWN
    s = seller.lower()
    if any(b in s for b in BRAND_SELLERS):
        return SellerLabel.BRAND
    return SellerLabel.THIRD_PARTY


# --- misc --------------------------------------------------------------------


def to_int(v) -> int | None:
    if v is None or v == "":
        return None
    try:
        return int(round(float(str(v).replace(",", "").replace("₹", "").strip())))
    except ValueError:
        return None


def embedded_json(html: str, var: str) -> dict | None:
    """Extract `window.<var> = {...}` from a page by brace matching (regex alone is fragile)."""
    i = html.find(f"window.{var}")
    if i < 0:
        return None
    start = html.find("{", i)
    if start < 0:
        return None
    depth, in_str, esc = 0, False, False
    for j in range(start, len(html)):
        ch = html[j]
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
        elif ch == '"':
            in_str = True
        elif ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return json.loads(html[start : j + 1])
    return None


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
