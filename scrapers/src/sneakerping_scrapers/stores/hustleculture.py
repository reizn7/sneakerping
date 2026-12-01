"""Hustle Culture / Hustle Club (Shopify, hustleculture.co.in): resale, UK sizes.

Every variant carries a "Shipping Method" option ("21 - 28 Days") and the description says
"The pair ships in 21-28 working days": pairs are sourced after payment.
Style code is in the description ("SKU : JI0217"); variant SKUs look like "JI0217-UK 3.5".
"""

from __future__ import annotations

import re

from ..models import SellerLabel, Store
from ..util import find_style_code
from .shopify import ShopifyAdapter

_DESC_SKU = re.compile(r"SKU\s*:\s*([A-Z0-9]{5,})", re.I)
_SHIP_NOTE = re.compile(r"ships in ([^.<]{3,40})", re.I)


class HustleCulture(ShopifyAdapter):
    store = Store.HUSTLECULTURE
    base_url = "https://hustleculture.co.in"
    seller_name = "Hustle Culture"
    seller_label = SellerLabel.RESELLER
    # No pincode box on the product page (checked 1 Dec 2026; site now redirects to hustleclub.co.in).
    # Shipping policy: "PAN India shipping on all apparel and sneakers"; no transit days stated, the
    # product's own "ships in 21-28 days" option is the delay.
    policy_note = "Ships pan-India per store policy (no pincode checker)"
    sourcing_note = True

    @classmethod
    def delivery_text(cls, p: dict) -> str | None:
        for o in p.get("options") or []:
            if "ship" in str(o.get("name", "")).lower() and o.get("values"):
                return f"SOURCED: ships in {o['values'][0]}"
        m = _SHIP_NOTE.search(p.get("description") or "")
        return f"SOURCED: ships in {m.group(1).strip()}" if m else None

    @classmethod
    def style_code(cls, p: dict, sku: str | None) -> str | None:
        m = _DESC_SKU.search(p.get("description") or "")
        if m:
            return m.group(1).upper()
        return find_style_code(sku) or find_style_code(p.get("title"))
