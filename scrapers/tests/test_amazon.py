"""Offline Amazon India parser tests (pages captured 29 Nov 2026)."""

import gzip
from pathlib import Path

import pytest

from sneakerping_scrapers.http import Blocked
from sneakerping_scrapers.models import SellerLabel, SizeOffer, StockState
from sneakerping_scrapers.stores.amazon import Amazon
from sneakerping_scrapers.stores.base import ListingRef

FIX = Path(__file__).parent / "fixtures"


def load(name: str) -> str:
    return gzip.decompress((FIX / name).read_bytes()).decode("utf-8")


def test_search():
    hits = Amazon.parse_search(load("amazon_search.html.gz"))
    assert len(hits) > 40
    h = next(x for x in hits if x.store_product_id == "B0D79FQR8N")
    assert h.brand == "ASICS" and "Gel-1130" in h.title
    assert h.price == 6749 and h.mrp == 8999
    assert h.url.startswith("https://www.amazon.in/") and "/dp/B0D79FQR8N" in h.url


def test_pdp_buybox_size_and_sibling_sizes():
    snap = Amazon.parse_pdp(load("amazon_pdp_1130.html.gz"), ListingRef("B0D79FQR8N", ""))
    by = {o.size_uk: o for o in snap.offers}
    assert sorted(by) == [3.0, 4.0, 5.0, 6.0, 7.0, 8.0, 9.0, 10.0, 11.0, 12.0]
    me = by[11.0]  # "11 UK Men/ 10 UK Women" is this ASIN
    assert me.price == 6749 and me.mrp == 8999 and me.stock_left == 2 and me.stock == StockState.LOW
    assert me.seller == "Cocoblu Retail" and me.seller_label == SellerLabel.THIRD_PARTY
    assert by[9.0].price is None and by[9.0].variant_id == "B0D79HFF7H"  # other sizes: price only via their own ASIN
    assert snap.style_code == "1203A609101" and snap.colour == "CREAM/BLUEBERRY"
    assert snap.return_days == 10 and snap.delivery_text.startswith("FREE delivery")


def test_pdp_out_of_stock_page():
    snap = Amazon.parse_pdp(load("amazon_pdp_oos_child.html.gz"), ListingRef("B0D79HGG9B", ""))
    by = {o.size_uk: o for o in snap.offers}
    assert by[10.0].stock == StockState.OUT and by[10.0].price is None
    assert by[11.0].stock != StockState.OUT


def test_pdp_other_colours_are_not_mixed_in():
    snap = Amazon.parse_pdp(load("amazon_pdp_k1011.html.gz"), ListingRef("B0DV5HYF68", ""))
    assert snap.colour == "CLOUD GREY/CREAM"
    assert len(snap.offers) == len({o.size_label for o in snap.offers}) == 8
    by = {o.size_uk: o for o in snap.offers}
    assert by[10.0].price == 9599 and by[10.0].mrp == 11999 and by[10.0].stock == StockState.LOW


def test_apply_size_page():
    live = SizeOffer("9 UK", 9.0, StockState.IN_STOCK, None, variant_id="B0DV5HYF68")
    Amazon.apply_size_page(live, load("amazon_pdp_k1011.html.gz"))
    assert live.price == 9599 and live.stock_left == 2 and live.stock == StockState.LOW
    dead = SizeOffer("10 UK", 10.0, StockState.IN_STOCK, 1, variant_id="B0D79HGG9B")
    Amazon.apply_size_page(dead, load("amazon_pdp_oos_child.html.gz"))
    assert dead.stock == StockState.OUT and dead.price is None


def test_robot_check_is_blocked():
    with pytest.raises(Blocked):
        Amazon.parse_pdp("<html><title>Robot Check</title>Enter the characters you see below</html>", ListingRef("X", ""))
