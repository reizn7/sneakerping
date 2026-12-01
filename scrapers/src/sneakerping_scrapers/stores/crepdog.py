"""Crepdog Crew (Shopify, crepdogcrew.com): resale. Options are COLOR then Size ("UK 9").

Dispatch promise is not in the product JSON. Tags IMPORT / NOTINSTANT appear on
sourced-to-order pairs (inferred from tags, not confirmed on the page).
"""

from __future__ import annotations

from ..models import SellerLabel, Store
from .shopify import ShopifyAdapter

_SOURCED_TAGS = {"IMPORT", "NOTINSTANT"}


class Crepdog(ShopifyAdapter):
    store = Store.CREPDOG
    base_url = "https://www.crepdogcrew.com"
    seller_name = "Crepdog Crew"
    seller_label = SellerLabel.RESELLER
    # No pincode box on the product page (checked 1 Dec 2026). Shipping policy: standard 8-10
    # business days, "instant" pairs dispatched in 24-48 business hours.
    policy_note = "Shipping per store policy (no pincode checker); instant pairs dispatch in 24-48 business hours"
    policy_eta = "Standard shipping 8-10 business days"
    sourcing_note = True

    @classmethod
    def delivery_text(cls, p: dict) -> str | None:
        hit = sorted(t for t in p.get("tags") or [] if t.upper() in _SOURCED_TAGS)
        return f"SOURCED: tagged {', '.join(hit)} (imported / not instant)" if hit else None
