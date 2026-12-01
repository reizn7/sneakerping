"""Mainstreet Marketplace (Shopify, marketplace.mainstreet.co.in; mainstreetmarketplace.com is a parked domain).

Resale. Sizes are UK ("UK 9"); variants have a second option "Delivery Timeline" = "Ships In 28 Days".
Tags STOCK-X / WTB / Deadstock mark pairs sourced from outside, so we label them SOURCED.
Variant SKU is the brand style code (1201B019-100).
"""

from __future__ import annotations

import re

from ..models import SellerLabel, Store
from .shopify import ShopifyAdapter

_DAYS = re.compile(r"(\d+)\s*(?:-\s*\d+\s*)?days?", re.I)


class Mainstreet(ShopifyAdapter):
    store = Store.MAINSTREET
    base_url = "https://marketplace.mainstreet.co.in"
    seller_name = "Mainstreet Marketplace"
    seller_label = SellerLabel.RESELLER
    # No pincode box on the product page (checked 1 Dec 2026). Shipping policy: domestic transit
    # 2-7 days, mostly Blue Dart, dispatch after the product's own processing period.
    policy_note = "Ships across India via Blue Dart per store policy (no pincode checker)"
    policy_eta = "2-7 days transit after dispatch"
    sourcing_note = True

    @classmethod
    def delivery_text(cls, p: dict) -> str | None:
        for o in p.get("options") or []:
            if "deliver" in str(o.get("name", "")).lower() and o.get("values"):
                text = o["values"][0]
                m = _DAYS.search(text)
                sourced = (not m) or int(m.group(1)) >= 5 or "WTB" in (p.get("tags") or [])
                return f"SOURCED: {text}" if sourced else text
        return None
