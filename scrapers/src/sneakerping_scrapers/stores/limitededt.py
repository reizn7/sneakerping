"""Limited Edt (Shopify, limitededt.in): authorised retailer, UK sizes, SKU carries the style code."""

from __future__ import annotations

from ..models import SellerLabel, Store
from .shopify import ShopifyAdapter


class LimitedEdt(ShopifyAdapter):
    store = Store.LIMITEDEDT
    base_url = "https://limitededt.in"
    seller_name = "Limited Edt"
    seller_label = SellerLabel.STORE
    # Product page has no pincode box (checked 1 Dec 2026). /policies/shipping-policy: Blue Dart,
    # 1-3 working days processing + 2-3 days metros / 3-5 days rest of India.
    policy_note = "Ships across India via Blue Dart per store policy; no pincode checker on the store"
    policy_eta = "1-3 working days processing + 2-3 days to metros / 3-5 days to rest of India"
