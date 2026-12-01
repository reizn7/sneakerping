"""VegNonVeg (custom site, server-rendered HTML).

search : /search?q= -> product cards with `data-product` JSON (id, name, price) + link
fetch  : /products/<handle> -> size boxes (`disabled` = sold out), price/MRP in the
         product-info block, `article_code` = brand style code.
Seller is always VegNonVeg (authorised boutique).
"""

from __future__ import annotations

import html as htmllib
import json
import re

from selectolax.lexbor import LexborHTMLParser

from ..http import FetchError
from ..models import Delivery, ListingSnapshot, SearchHit, SellerLabel, SizeOffer, StockState, Store
from ..util import find_style_code, norm_style, parse_uk_size, to_int
from .base import ListingRef, StoreAdapter
from .shopify import bad_pincode, policy_delivery

BASE = "https://www.vegnonveg.com"
_RUPEE = re.compile(r"(?:&#8377;|₹)\s*([\d,]+)")


class VegNonVeg(StoreAdapter):
    store = Store.VEGNONVEG

    def search(self, query: str) -> list[SearchHit]:
        html = self.http.get(f"{BASE}/search", params={"q": query}).text
        return self.parse_search(html)

    @staticmethod
    def parse_search(html: str) -> list[SearchHit]:
        tree = LexborHTMLParser(html)
        hits, seen = [], set()
        for a in tree.css("a.gt-product-click"):
            href = a.attributes.get("href") or ""
            m = re.search(r"/products/([a-z0-9-]+)", href)
            if not m or m.group(1) in seen:
                continue
            seen.add(m.group(1))
            try:
                meta = json.loads(htmllib.unescape(a.attributes.get("data-product") or "{}"))
            except json.JSONDecodeError:
                meta = {}
            handle = m.group(1)
            hits.append(
                SearchHit(
                    store=Store.VEGNONVEG,
                    store_product_id=handle,
                    url=f"{BASE}/products/{handle}",
                    title=f"{meta.get('name', '')} {handle.replace('-', ' ')}".strip(),
                    price=to_int(meta.get("price")),
                )
            )
        return hits

    def fetch(self, ref: ListingRef, want_sizes: set[float] | None = None) -> ListingSnapshot:
        html = self.http.get(f"{BASE}/products/{ref.store_product_id}").text
        return self.parse_pdp(html, ref)

    def check_pincode(
        self, ref: ListingRef, pincode: str, variant_id: str | None = None, size_uk: float | None = None
    ) -> Delivery:
        """No pincode box on the product page (checked 1 Dec 2026). /shipping-information: dispatch in
        1-2 working days, delivered 2-3 days after dispatch; free above Rs 2000, else Rs 150."""
        return bad_pincode(pincode) or policy_delivery(
            pincode,
            "Ships within India per store policy (no pincode checker); free shipping above Rs 2000, Rs 150 below",
            eta_text="Dispatch in 1-2 working days, delivery 2-3 days after dispatch (allow 3-4)",
        )

    @staticmethod
    def parse_pdp(html: str, ref: ListingRef) -> ListingSnapshot:
        tree = LexborHTMLParser(html)
        info = tree.css_first(".product-info")
        if info is None:
            raise FetchError("vegnonveg: no product-info block")
        info_html = info.html or ""
        amounts = [to_int(x) for x in _RUPEE.findall(info_html)]
        first = _RUPEE.search(info_html)
        del_open = info_html.rfind("<del", 0, first.start()) if first else -1
        first_is_struck = del_open >= 0 and info_html.find("</del>", del_open) > first.start()
        if len(amounts) >= 2 and first_is_struck:
            mrp, price = amounts[0], amounts[1]
        else:
            price = amounts[0] if amounts else None
            mrp = price
        code_node = tree.css_first(".article_code")
        style = norm_style(code_node.text(strip=True)) if code_node else norm_style(find_style_code(html))
        title_node = tree.css_first("h1") or tree.css_first(".p-name")
        title = title_node.text(strip=True) if title_node else ref.title
        offers, seen = [], set()
        for box in tree.css("div.size-box[data-size]"):
            label = (box.attributes.get("data-size") or "").strip()
            if label in seen:
                continue
            seen.add(label)
            classes = box.attributes.get("class") or ""
            sold_out = "disabled" in classes.split()
            offers.append(
                SizeOffer(
                    size_label=label,
                    size_uk=parse_uk_size(label),
                    stock=StockState.OUT if sold_out else StockState.IN_STOCK,
                    price=price,
                    mrp=mrp,
                    seller="VegNonVeg",
                    seller_label=SellerLabel.STORE,
                    variant_id=box.attributes.get("data-id"),
                )
            )
        return ListingSnapshot(
            store=Store.VEGNONVEG,
            store_product_id=ref.store_product_id,
            url=f"{BASE}/products/{ref.store_product_id}",
            title=title,
            style_code=style,
            offers=offers,
        )
