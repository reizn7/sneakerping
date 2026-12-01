"""Turn a store's size label into a UK size, per brand. Unknown labels return None: skipped and
logged by the caller, never guessed. A wrong size means a wrong alert, so conversions only exist
where the brand's chart is unambiguous.

Rules:
- Explicit system in the label wins: "UK 9", "US M 10", "US W 8", "EU 43 1/3", "28 cm" (cm: never).
- A bare number ("9") uses the hint from the store's option name ("Shoe Size (UK)") or the
  listing's default system. No hint -> None.
- Labels listing several systems ("UK 9 / US 10 / EU 43") use the UK part.
- US without a gender marker is treated as men's (US M), the convention on Indian stores.
- EU only converts for brands with a fixed EU chart below; others return None until verified.
"""

from __future__ import annotations

import re
from fractions import Fraction

UK_MIN, UK_MAX = 2.0, 16.0

# UK = US - offset. Men's / women's, from each brand's published size chart.
US_OFFSETS: dict[str, tuple[float, float]] = {
    "adidas": (0.5, 1.5),   # UK 9 = US M 9.5 = US W 10.5
    "new balance": (0.5, 2.0),  # UK 9 = US M 9.5; women's US 8 = UK 6
    "nike": (1.0, 2.5),     # UK 8 = US M 9; women's US 8 = UK 5.5 (Jordan uses Nike's chart)
    "asics": (1.0, 2.0),    # UK 8 = US M 9; women's US 8 = UK 6
    "onitsuka tiger": (1.0, 2.0),  # Asics group, same chart
    "puma": (1.0, 2.5),     # UK 8 = US M 9; women's US 8 = UK 5.5
}

BRAND_ALIASES = {
    "adidas originals": "adidas", "adidas": "adidas",
    "new balance": "new balance", "nb": "new balance",
    "nike": "nike", "jordan": "nike", "air jordan": "nike", "nike sportswear": "nike",
    "asics": "asics", "asics sportstyle": "asics",
    "onitsuka tiger": "onitsuka tiger", "onitsuka": "onitsuka tiger",
    "puma": "puma",
}


def _adidas_eu_to_uk() -> dict[Fraction, float]:
    # adidas EU steps by 2/3 per half UK size: UK 3.5 = EU 36, UK 9 = EU 43 1/3, UK 12 = EU 47 1/3.
    table = {}
    uk = Fraction(7, 2)
    while uk <= 15:
        table[Fraction(36) + (uk - Fraction(7, 2)) * Fraction(4, 3)] = float(uk)
        uk += Fraction(1, 2)
    return table


EU_TO_UK: dict[str, dict[Fraction, float]] = {
    "adidas": _adidas_eu_to_uk(),
    "nike": {Fraction(k).limit_denominator(2): v for k, v in {
        38.5: 5.5, 39: 6, 40: 6, 40.5: 6.5, 41: 7, 42: 7.5, 42.5: 8, 43: 8.5, 44: 9, 44.5: 9.5,
        45: 10, 45.5: 10.5, 46: 11, 47: 11.5, 47.5: 12, 48: 12.5, 48.5: 13,
    }.items()},
}
# Nike's men's chart has UK 6 twice (US 6.5 = EU 39 and US 7 = EU 40). Many-to-one is fine here.

# A size number: 9, 9.5, 9½, 9 1/2, 43 1/3. Never followed by more digits ("9.25" is not a size).
_NUM = r"(\d{1,2}(?:\.\d)?(?:\s*(?:½|⅓|⅔|1/2|1/3|2/3))?)(?![\d.])"
_FRACTIONS = {"½": Fraction(1, 2), "⅓": Fraction(1, 3), "⅔": Fraction(2, 3),
              "1/2": Fraction(1, 2), "1/3": Fraction(1, 3), "2/3": Fraction(2, 3)}


def canonical_brand(brand: str) -> str | None:
    return BRAND_ALIASES.get(brand.strip().lower())


def _to_fraction(num: str) -> Fraction:
    num = num.strip()
    for sym, frac in _FRACTIONS.items():
        if num.endswith(sym):
            return Fraction(num[: -len(sym)].strip() or "0") + frac
    return Fraction(num)


def _valid_uk(x: Fraction | float) -> float | None:
    x = float(x)
    if not (UK_MIN <= x <= UK_MAX) or abs(x * 2 - round(x * 2)) > 1e-9:
        return None
    return round(x * 2) / 2


def system_hint(option_name: str) -> str | None:
    """'Shoe Size (UK)' -> 'uk'. Returns None if the option name names no single system."""
    found = {s for s in ("uk", "us", "eu") if re.search(rf"\b{s}\b", option_name.lower())}
    return found.pop() if len(found) == 1 else None


def to_uk(label: str, brand: str, default_system: str | None = None) -> float | None:
    """Convert one size label to a UK size (e.g. 9.0, 9.5), or None if it can't be done safely."""
    b = canonical_brand(brand)
    text = label.strip().lower().replace(",", ".")
    if not text:
        return None
    # "6 (EU 39)": a bare primary size with another system in brackets. Use the primary number
    # with the hint; the bracketed part is often rounded (adidas UK 6 is really EU 39 1/3).
    m = re.fullmatch(rf"{_NUM}\s*\(.*\)", text)
    if m and default_system:
        return to_uk(m.group(1), brand, default_system)

    # 1. Explicit UK anywhere in the label ("uk 9", "9 uk", "uk9", "UK 9 / US 10").
    m = re.search(rf"\buk\s*{_NUM}\b|{_NUM}\s*uk\b", text)
    if m:
        return _valid_uk(_to_fraction(m.group(1) or m.group(2)))

    if re.search(r"\b(cm|jp|mm)\b|\d\s*(cm|mm)\b", text) or re.search(r"\d\s*[cy]\b", text):
        return None  # cm/JP/kids' sizes: not supported

    # 2. Explicit US, optionally gendered: "us 10", "us m 10", "us men 10", "us w 8", "w 8", "women's 8".
    women = bool(re.search(r"\b(w|wmns|women'?s?|womens|ladies)\b", text))
    m = re.search(rf"\bus\s*(?:m|men'?s?|w|wmns|women'?s?)?\s*{_NUM}", text)
    if m or (women and default_system in (None, "us")):
        num_m = m or re.search(_NUM, text)
        if not num_m or b not in US_OFFSETS:
            return None
        men_off, women_off = US_OFFSETS[b]
        us = _to_fraction(num_m.group(1))
        if b == "nike" and not women and us < 7:
            men_off = 0.5  # Nike men's: US 6.5 = UK 6, US 6 = UK 5.5 (the chart steps by 0.5 below US 7)
        return _valid_uk(us - Fraction(women_off if women else men_off))

    # 3. Explicit EU.
    m = re.search(rf"\beu(?:r)?\s*{_NUM}|{_NUM}\s*eu\b", text)
    if m:
        return _eu(_to_fraction(m.group(1) or m.group(2)), b)

    # 4. Bare number: needs a hint.
    m = re.fullmatch(_NUM, text)
    if not m:
        return None
    n = _to_fraction(m.group(1))
    if default_system == "uk":
        return _valid_uk(n)
    if default_system == "us":
        return to_uk(f"us {m.group(1)}", brand)
    if default_system == "eu":
        return _eu(n, b)
    return None


def _eu(n: Fraction, b: str | None) -> float | None:
    table = EU_TO_UK.get(b or "")
    if not table:
        return None
    # Labels like "43.3" mean 43 1/3; snap to the nearest third before lookup.
    snapped = Fraction(round(n * 3), 3) if abs(n * 3 - round(n * 3)) < Fraction(1, 5) else n
    return table.get(snapped) or table.get(n)


def format_uk(uk: float) -> str:
    """9.0 -> '9', 9.5 -> '9.5' (map keys and display)."""
    return str(int(uk)) if uk == int(uk) else str(uk)
