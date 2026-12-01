"""The models we track. Discovery finds every colourway of each model on every store.

`must`    : regex the listing title has to match (case-insensitive)
`exclude` : regex that disqualifies a title (kids sizes, spin-off models)
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

KIDS = r"\b(kids?|boys?|girls?|gs|ps|td|infants?|toddlers?|junior|jr|youth|little)\b"


@dataclass(frozen=True)
class Model:
    id: str
    brand: str
    name: str
    queries: tuple[str, ...]
    must: str
    exclude: str = ""
    brand_aliases: tuple[str, ...] = field(default=())

    def matches(self, title: str, brand: str | None = None) -> bool:
        t = f"{brand or ''} {title}".lower()
        if not any(b in t for b in (self.brand.lower(), *self.brand_aliases)):
            return False
        if not re.search(self.must, t, re.I):
            return False
        bad = f"{KIDS}|{self.exclude}" if self.exclude else KIDS
        return not re.search(bad, t, re.I)


MODELS: list[Model] = [
    Model("asics-gel-1130", "ASICS", "Gel-1130", ("asics gel 1130",), r"gel[- ]?1130", r"mule|slide"),
    Model("asics-gel-nyc", "ASICS", "Gel-NYC", ("asics gel nyc",), r"gel[- ]?nyc", r"2\.0|mule"),
    Model("asics-gel-kayano-14", "ASICS", "Gel-Kayano 14", ("asics gel kayano 14",), r"kayano[- ]?14"),
    Model("adidas-samba-og", "adidas", "Samba OG", ("adidas samba og",), r"samba\s*og", r"xlg|jane|decon|mule|\blt\b"),
    Model("adidas-spezial", "adidas", "Handball Spezial", ("adidas handball spezial",), r"spezial", r"\bmule\b"),
    Model("adidas-sl-72", "adidas", "SL 72", ("adidas sl 72",), r"\bsl[- ]?72\b"),
    Model("puma-palermo", "Puma", "Palermo", ("puma palermo",), r"palermo", r"moda|leather|mule"),
    Model("puma-speedcat", "Puma", "Speedcat", ("puma speedcat",), r"speed\s?cat", r"ballet|mule"),
    Model("nb-530", "New Balance", "530", ("new balance 530",), r"(?<![\d.])530(?![\d.])", brand_aliases=("nb ",)),
    Model("nb-1906r", "New Balance", "1906R", ("new balance 1906r",), r"1906\s?r", r"loafer|1906l", ("nb ",)),
    Model("nb-9060", "New Balance", "9060", ("new balance 9060",), r"(?<![\d.])9060(?![\d.])", brand_aliases=("nb ",)),
    Model("nike-p-6000", "Nike", "P-6000", ("nike p-6000", "nike p6000"), r"p[- ]?6000"),
    Model(
        "nike-af1-07",
        "Nike",
        "Air Force 1 '07",
        ("nike air force 1 07",),
        r"air force 1|af[- ]?1",
        r"shadow|\bmid\b|\bhigh\b|crater|react|sage|wild|luxe|flyknit|dance|platform|jester|pltaform",
    ),
    Model("nike-vomero-5", "Nike", "Vomero 5", ("nike zoom vomero 5", "nike vomero 5"), r"vomero\s?5"),
    Model(
        "onitsuka-mexico-66",
        "Onitsuka Tiger",
        "Mexico 66",
        ("onitsuka tiger mexico 66", "mexico 66"),
        r"mexico\s?66",
        r"sabot|slip[- ]?on|paraty",
        ("onitsuka", "tiger"),
    ),
    Model(
        "jordan-flight-court",
        "Jordan",
        "Flight Court",
        ("jordan flight court", "nike jordan flight court"),
        r"flight\s?court",
        brand_aliases=("nike", "air jordan"),
    ),
    Model("converse-chuck-70", "Converse", "Chuck 70", ("converse chuck 70", "chuck 70"), r"chuck\s?70|chuck taylor all star 70", r"\bplus\b"),
]

BY_ID = {m.id: m for m in MODELS}
