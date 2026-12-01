from pathlib import Path

import pytest

from sneakerping.config import build_config, read_csv_dir
from sneakerping.models import Confidence, FetchMethod, parse_bool, parse_rupees

ROOT = Path(__file__).resolve().parents[1]

SKU = {"sku_id": "s1", "brand": "Adidas", "model": "Samba OG", "colorway": "White/Black",
       "style_code": "", "active": "Y"}
SELLER = {"store": "Myntra", "authorized": "Y", "trustpilot_score": "", "return_policy": "",
          "typical_delivery_days": "2-3", "stock_type": "in_hand", "confidence": "high"}
LISTING = {"listing_id": "l1", "sku_id": "s1", "store": "myntra ", "url": "https://www.myntra.com/x",
           "fetch_method": "Direct", "affiliate_url": "https://ekaro.in/abc", "commission_pct": "3.75"}


def raw(**tabs):
    base = {"skus": [SKU], "sellers": [SELLER], "listings": [LISTING],
            "manual_prices": [], "paid_users": []}
    return base | tabs


@pytest.mark.parametrize("v,expected", [("Y", True), ("yes", True), ("TRUE", True), (True, True),
                                        ("N", False), ("", False), ("FALSE", False)])
def test_parse_bool(v, expected):
    assert parse_bool(v) is expected


def test_parse_bool_rejects_garbage():
    with pytest.raises(ValueError):
        parse_bool("maybe")


@pytest.mark.parametrize("v,expected", [("₹10,999", 10999), ("Rs. 7,699", 7699), ("10999", 10999),
                                        (10999.0, 10999), ("", None), (None, None)])
def test_parse_rupees(v, expected):
    assert parse_rupees(v) == expected


def test_happy_path():
    cfg = build_config(raw())
    assert not cfg.problems and not cfg.fatal
    assert [s.name for s in cfg.active_skus()] == ["Adidas Samba OG White/Black"]
    (lst,) = cfg.active_listings()
    assert lst.fetch_method is FetchMethod.direct
    assert lst.commission_pct == 3.75
    seller = cfg.seller_for(lst.store)  # store names match case/whitespace-insensitively
    assert seller is not None and seller.confidence is Confidence.high


def test_inactive_sku_listings_are_not_active():
    cfg = build_config(raw(skus=[SKU | {"active": "N"}]))
    assert cfg.active_skus() == [] and cfg.active_listings() == []


def test_bad_rows_are_skipped_not_fatal():
    bad_listing = LISTING | {"listing_id": "l2", "fetch_method": "scrape"}
    cfg = build_config(raw(listings=[LISTING, bad_listing]))
    assert [lst.listing_id for lst in cfg.listings] == ["l1"]
    assert any("listings row 3" in p and "fetch_method" in p for p in cfg.problems)
    assert not cfg.fatal


def test_cross_reference_problems():
    orphan = LISTING | {"listing_id": "l2", "sku_id": "nope"}
    no_seller = LISTING | {"listing_id": "l3", "store": "Hypefly", "affiliate_url": ""}
    dup = LISTING
    cfg = build_config(raw(listings=[LISTING, orphan, no_seller, dup]))
    assert [lst.listing_id for lst in cfg.listings] == ["l1", "l3"]
    text = "\n".join(cfg.problems)
    assert "unknown sku_id 'nope'" in text
    assert "'Hypefly' has no row in sellers" in text
    assert "l3 has no affiliate_url" in text
    assert "duplicate listing_id 'l1'" in text


def test_blank_rows_ignored_and_missing_required_tab_is_fatal():
    cfg = build_config(raw(skus=[SKU, {k: "" for k in SKU}], sellers=None))
    assert len(cfg.skus) == 1
    assert cfg.fatal and "sellers: tab is missing" in cfg.problems


def test_paid_usernames_normalized():
    cfg = build_config(raw(paid_users=[{"telegram_username": "@Piyush_P", "razorpay_payment_id": "pay_1"}]))
    assert cfg.paid_usernames() == {"piyush_p"}


def test_manual_price_parsing_and_unknown_listing():
    rows = [{"listing_id": "l1", "uk_size": "9.5", "price": "₹7,699", "in_stock": "Y", "updated_at": ""},
            {"listing_id": "zz", "uk_size": "9", "price": "100", "in_stock": "N"}]
    cfg = build_config(raw(manual_prices=rows))
    (mp,) = cfg.manual_prices
    assert (mp.uk_size, mp.price, mp.in_stock) == (9.5, 7699, True)
    assert any("unknown listing_id 'zz'" in p for p in cfg.problems)


def test_sample_csvs_are_valid():
    cfg = build_config(read_csv_dir(ROOT / "config" / "sample"))
    assert not cfg.fatal
    assert not [p for p in cfg.problems if "skipped" in p]
    assert len(cfg.active_skus()) == 21
