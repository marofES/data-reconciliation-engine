import pytest

from dre.normalize import (ean_valid, name_key, norm_brand, norm_ean, norm_mpn, norm_name, norm_text, parse_date, parse_number, parse_weight, to_kg)

FACTORS = {"kg": 1.0, "g": 0.001, "lb": 0.45359237}


@pytest.mark.parametrize("raw,decimal,expected", [
    ("1.234,56", ",", 1234.56), ("1,234.56", ".", 1234.56), ("1.234,56", None, 1234.56), ("1,234.56", None, 1234.56),
    ("25,5", ",", 25.5), ("EUR 150", ".", 150.0), ("-12.5", ".", -12.5), ("", ".", None), ("n/a", ".", None),
])
def test_parse_number(raw, decimal, expected):
    assert parse_number(raw, decimal) == expected


def test_weight_unit_inside_value_wins_over_default():
    assert parse_weight("55 lb", "kg", ".") == (55.0, "lb")
    assert parse_weight("1830 g", "mixed", ".") == (1830.0, "g")
    assert parse_weight("1,48", "kg", ",") == (1.48, "kg")
    assert parse_weight("12", "mixed", ".") == (12.0, None)     # no unit anywhere: cannot convert
    assert parse_weight("", "kg", ".") == (None, None)


def test_unit_conversion():
    assert to_kg(1000, "g", FACTORS) == 1.0
    assert round(to_kg(55, "lb", FACTORS), 2) == 24.95
    assert to_kg(5, "stone", FACTORS) is None
    assert to_kg(None, "kg", FACTORS) is None


def test_ean_check_digit_and_cleaning():
    assert ean_valid("4006381333931")
    assert not ean_valid("4006381333932")
    assert norm_ean("400 63813-33931") == ("4006381333931", True)
    assert norm_ean("400 63813-33932") == ("4006381333932", False)
    assert norm_ean("") == (None, False)


def test_names_compare_equal_despite_noise():
    brand = norm_brand("Dynamo Works GmbH")
    assert brand == "dynamo works"
    base = norm_name("Industrial Motor X1 750W", brand)
    assert norm_name("DYNAMO WORKS INDUSTRIAL MOTOR X1 750W - EU", brand) == base         # decorated
    assert norm_name("Ind. Motor X1 750W", brand) == base                                    # abbreviated
    assert name_key(norm_name("Motor X1 750W Industrial", brand)) == name_key(base)         # reordered
    assert norm_name("Circuit Breaker K7 16A", "") != norm_name("Circuit Breaker K8 16A", "")


def test_text_and_ids():
    assert norm_text("  Café  Müller-Werk ") == "cafe muller werk"
    assert norm_text("3-Pole 2.5mm") == "3 pole 2.5mm"
    assert norm_mpn("ab-12 345") == "AB12345"
    assert norm_brand("Voltrix LTD.") == "voltrix"


def test_dates():
    assert parse_date("06/01/2025", "%d/%m/%Y").isoformat() == "2025-01-06"
    assert parse_date("01/06/2025", "%m/%d/%Y").isoformat() == "2025-01-06"
    assert parse_date("20250106", "%Y%m%d").isoformat() == "2025-01-06"
    assert parse_date("31/02/2025", "%d/%m/%Y") is None
