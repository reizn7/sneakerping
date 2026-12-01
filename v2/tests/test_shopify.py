import json
from pathlib import Path

import httpx
import pytest

from sneakerping.fetchers.base import PoliteClient, SizeInfo
from sneakerping.fetchers.shopify import fetch, js_url, parse_product
from sneakerping.settings import Settings

FIX = Path(__file__).parent / "fixtures" / "superkicks"


def load(name: str) -> dict:
    return json.loads((FIX / f"{name}.js").read_text())


def test_js_url():
    assert js_url("https://www.superkicks.in/products/nb-9060?variant=1#x") == \
        "https://www.superkicks.in/products/nb-9060.js"
    assert js_url("https://shop.in/collections/men/products/abc/") == "https://shop.in/collections/men/products/abc.js"
    with pytest.raises(ValueError):
        js_url("https://www.myntra.com/sneakers/123")


def test_real_superkicks_samba_black():
    r = parse_product(load("samba-og-core-black-cloud-white-gum-shoes-for-men"), "Adidas")
    assert r.ok and not r.unknown_labels
    assert sorted(r.sizes) == [3, 4, 5, 6, 7, 8, 9, 10, 11, 12]
    assert r.sizes[9.0] == SizeInfo(price=10999, in_stock=True)
    assert r.sizes[7.0] == SizeInfo(price=10999, in_stock=False)
    assert (r.price, r.mrp) == (10999, 10999)


def test_real_superkicks_markdown_uses_compare_at_as_mrp():
    r = parse_product(load("asics-gel-1130-verdigris-pure-silver"), "Asics")
    assert r.ok and sorted(r.sizes) == [7, 8, 9, 10, 11]
    assert all(not s.in_stock for s in r.sizes.values())  # fully sold out in this capture
    assert (r.price, r.mrp) == (6749, 8999)


def test_real_superkicks_9060():
    r = parse_product(load("new-balance-9060-driftwood-brighten-grey"), "New Balance")
    assert {k for k, v in r.sizes.items() if v.in_stock} == {7, 8, 10}
    assert r.price == 18999


def test_unknown_labels_skipped_not_guessed():
    data = {"handle": "x", "options": [{"name": "Size"}], "variants": [
        {"option1": "UK 9", "price": 799900, "compare_at_price": None, "available": True},
        {"option1": "One Size", "price": 799900, "compare_at_price": None, "available": True},
        {"option1": "10", "price": 799900, "compare_at_price": None, "available": True},  # no hint
    ]}
    r = parse_product(data, "Adidas")
    assert list(r.sizes) == [9.0] and r.unknown_labels == ["One Size", "10"]


def test_duplicate_uk_sizes_merge_in_stock_if_any():
    data = {"options": [{"name": "Size"}, {"name": "Width"}], "variants": [
        {"option1": "UK 9", "option2": "D", "price": 900000, "available": False},
        {"option1": "UK 9", "option2": "2E", "price": 950000, "available": True},
    ]}
    assert parse_product(data, "New Balance").sizes[9.0] == SizeInfo(price=9500, in_stock=True)


def test_no_size_option_or_no_sizes_is_failure():
    assert not parse_product({"options": [{"name": "Colour"}, {"name": "Material"}],
                              "variants": [{"option1": "Red"}]}, "Adidas").ok
    assert not parse_product({"options": [{"name": "Size"}], "variants": []}, "Adidas").ok
    r = parse_product({"options": [{"name": "Size"}], "variants": [{"option1": "XL", "price": 1}]}, "Adidas")
    assert not r.ok and "no recognisable sizes" in r.error


def make_client(handler) -> PoliteClient:
    return PoliteClient(Settings(), transport=httpx.MockTransport(handler),
                        sleep=lambda s: None)


@pytest.mark.parametrize("response,expected_error", [
    (httpx.Response(403, text="Forbidden"), "HTTP 403"),
    (httpx.Response(429, text="slow down"), "HTTP 429"),
    (httpx.Response(200, text="<html>Are you human?</html>", headers={"content-type": "text/html"}), "not JSON"),
    (httpx.Response(200, json=[1, 2]), "unexpected JSON shape"),
])
def test_blocked_or_odd_responses_are_failures_not_sold_out(response, expected_error):
    r = fetch(make_client(lambda req: response), "https://s.in/products/x", "Adidas")
    assert not r.ok and expected_error in r.error and r.sizes == {}


def test_network_error_is_failure():
    def boom(req):
        raise httpx.ConnectTimeout("timed out")
    r = fetch(make_client(boom), "https://s.in/products/x", "Adidas")
    assert not r.ok and "request failed" in r.error


def test_fetch_requests_js_endpoint_with_user_agent():
    seen = {}

    def handler(req: httpx.Request):
        seen["url"], seen["ua"] = str(req.url), req.headers["user-agent"]
        return httpx.Response(200, json=load("new-balance-9060-driftwood-brighten-grey"))

    r = fetch(make_client(handler), "https://www.superkicks.in/products/nb?utm=1", "New Balance")
    assert r.ok
    assert seen["url"] == "https://www.superkicks.in/products/nb.js"
    assert seen["ua"].startswith("SneakerPingBot")


def test_polite_client_spaces_requests_per_host():
    sleeps, now = [], [100.0]
    client = PoliteClient(Settings(min_seconds_between_requests_per_host=1.0),
                          transport=httpx.MockTransport(lambda r: httpx.Response(200)),
                          sleep=sleeps.append, clock=lambda: now[0])
    client.get("https://a.in/1")
    client.get("https://b.in/1")   # other host: no wait
    client.get("https://a.in/2")   # same host, no time passed: waits >= 1 s
    assert len(sleeps) == 1 and 1.0 <= sleeps[0] <= 1.5


def test_real_crepdog_size_is_second_option_with_uk_labels():
    data = json.loads((Path(__file__).parent / "fixtures" / "crepdog" / "new-balance-9060-black-sea-salt.js").read_text())
    r = parse_product(data, "New Balance")
    assert sorted(r.sizes) == [8, 8.5, 9, 9.5, 10] and not r.unknown_labels
    assert r.sizes[8.5] == SizeInfo(12999, True)
    assert (r.price, r.mrp) == (12999, 17500)
