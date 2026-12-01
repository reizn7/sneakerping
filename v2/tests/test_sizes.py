import pytest

from sneakerping.sizes import canonical_brand, format_uk, system_hint, to_uk


@pytest.mark.parametrize("label,expected", [
    ("UK 9", 9.0), ("uk9", 9.0), ("9 UK", 9.0), ("UK 9.5", 9.5), ("UK 9½", 9.5), ("UK 9 1/2", 9.5),
    ("UK 10 / US 11 / EU 45", 10.0), ("US 11 | UK 10", 10.0), ("UK 5", 5.0), ("UK 12", 12.0),
])
def test_explicit_uk_any_brand(label, expected):
    for brand in ("Adidas", "New Balance", "Asics", "Nike", "Unknown Brand"):
        assert to_uk(label, brand) == expected


@pytest.mark.parametrize("brand,label,expected", [
    ("Adidas", "US 10", 9.5), ("Adidas", "US M 9.5", 9.0), ("adidas Originals", "US Men's 10.5", 10.0),
    ("Adidas", "US W 8", 6.5), ("Adidas", "W 8", 6.5), ("Adidas", "Women's US 7.5", 6.0),
    ("New Balance", "US 10", 9.5), ("New Balance", "US W 8", 6.0),
    ("Asics", "US 9", 8.0), ("Asics", "US W 8", 6.0), ("Onitsuka Tiger", "US 10", 9.0),
    ("Nike", "US 9", 8.0), ("Nike", "US 7", 6.0), ("Nike", "US 6.5", 6.0), ("Nike", "US 6", 5.5),
    ("Jordan", "US 11", 10.0), ("Nike", "US W 8", 5.5),
    ("Puma", "US 9", 8.0),
])
def test_us_per_brand(brand, label, expected):
    assert to_uk(label, brand) == expected


@pytest.mark.parametrize("brand,label,expected", [
    ("Adidas", "EU 43 1/3", 9.0), ("Adidas", "EU 43⅓", 9.0), ("Adidas", "43.3 EU", 9.0),
    ("Adidas", "EU 42", 8.0), ("Adidas", "EU 42 2/3", 8.5), ("Adidas", "EU 44", 9.5),
    ("Adidas", "EU 47 1/3", 12.0), ("Adidas", "EU 38", 5.0),
    ("Nike", "EU 44", 9.0), ("Nike", "EU 42.5", 8.0), ("Nike", "EU 40", 6.0), ("Nike", "EU 39", 6.0),
])
def test_eu_known_charts(brand, label, expected):
    assert to_uk(label, brand) == expected


@pytest.mark.parametrize("brand,label", [
    ("New Balance", "EU 43"),   # no verified EU chart yet -> skip, don't guess
    ("Asics", "EU 44"),
    ("Adidas", "EU 43.5"),      # not a real adidas EU size
    ("Unknown", "US 10"),       # unknown brand: no US offset
])
def test_unverified_conversions_return_none(brand, label):
    assert to_uk(label, brand) is None


@pytest.mark.parametrize("label", ["", "One Size", "M", "XL", "28 cm", "JP 27", "4Y", "10C", "UK 25",
                                   "UK 9.25", "Free", "S/M"])
def test_garbage_and_unsupported_return_none(label):
    assert to_uk(label, "Adidas", default_system="uk") is None


def test_bare_number_needs_a_hint():
    assert to_uk("9", "Adidas") is None
    assert to_uk("9", "Adidas", default_system="uk") == 9.0
    assert to_uk("9.5", "Asics", default_system="uk") == 9.5
    assert to_uk("10", "Adidas", default_system="us") == 9.5
    assert to_uk("44", "Adidas", default_system="eu") == 9.5
    assert to_uk("44", "New Balance", default_system="eu") is None


def test_explicit_label_beats_hint():
    assert to_uk("US 10", "Adidas", default_system="uk") == 9.5
    assert to_uk("UK 10", "Adidas", default_system="us") == 10.0


@pytest.mark.parametrize("name,expected", [
    ("Shoe Size (UK)", "uk"), ("Size UK", "uk"), ("US Size", "us"), ("EU", "eu"),
    ("Size", None), ("Size (UK/US)", None), ("Colour", None),
])
def test_system_hint(name, expected):
    assert system_hint(name) == expected


def test_helpers():
    assert format_uk(9.0) == "9" and format_uk(9.5) == "9.5"
    assert canonical_brand(" adidas Originals ") == "adidas"
    assert canonical_brand("Air Jordan") == "nike"
    assert canonical_brand("Crocs") is None
