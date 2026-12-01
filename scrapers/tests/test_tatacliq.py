"""Offline Tata CLiQ parser tests (pages captured 29 Nov 2026)."""

import gzip
import json
from pathlib import Path

from sneakerping_scrapers.models import SellerLabel, SizeOffer, StockState
from sneakerping_scrapers.stores.base import ListingRef
from sneakerping_scrapers.stores.tatacliq import TataCliq

FIX = Path(__file__).parent / "fixtures"


def load(name: str) -> dict:
    return json.loads(gzip.decompress((FIX / name).read_bytes()))


def test_search():
    hits = TataCliq.parse_search(load("tatacliq_search.json.gz"))
    assert len(hits) == 3
    h = hits[0]
    assert h.store_product_id == "MP000000029498250" and h.price == 7999 and h.mrp == 9999
    assert h.url.startswith("https://www.tatacliq.com/") and h.available
    assert h.style_code == "1203B045200"


def test_pdp_asics_single_size_in_stock():
    snap = TataCliq.parse_pdp(load("tatacliq_pdp_asics.json.gz"), ListingRef("MP000000029496628", ""))
    by = {o.size_uk: o for o in snap.offers}
    assert by[6.0].stock == StockState.LOW and by[6.0].stock_left == 1  # buy-box size, 1 unit
    assert by[6.0].price == 7199 and by[6.0].mrp == 8999
    assert by[6.0].seller_label == SellerLabel.BRAND
    assert by[9.5].stock == StockState.OUT and by[9.5].price is None
    assert 7.5 in by and 13.0 not in by
    assert snap.style_code == "1203A609001"
    assert snap.colour == "Black & Cream" and snap.return_days == 7
    assert snap.in_stock_sizes() == [6.0]


def test_pdp_samba_several_sizes():
    snap = TataCliq.parse_pdp(load("tatacliq_pdp_samba.json.gz"), ListingRef("MP000000027866132", ""))
    ok = [o.size_uk for o in snap.offers if o.stock != StockState.OUT]
    assert ok == [4.0, 8.0, 11.0]
    me = next(o for o in snap.offers if o.price)
    assert me.price == 5499 and me.mrp == 10999 and me.seller_label == SellerLabel.BRAND


def test_pdp_grouped_listing_keeps_only_own_colour():
    snap = TataCliq.parse_pdp(load("tatacliq_pdp_puma_grouped.json.gz"), ListingRef("MP000000030096750", ""))
    sizes = [o.size_uk for o in snap.offers]
    assert len(sizes) == len(set(sizes))  # one row per size, not colour x size


def test_apply_size_page():
    sub = load("tatacliq_pdp_samba.json.gz")
    o = SizeOffer(size_label="UK/IND-8", size_uk=8.0, stock=StockState.IN_STOCK, price=None, variant_id="x")
    TataCliq.apply_size_page(o, sub)
    assert o.price == 5499 and o.stock_left == 9 and o.seller_label == SellerLabel.BRAND
