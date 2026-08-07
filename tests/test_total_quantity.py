from __future__ import annotations

from decimal import Decimal

import pytest

from src.utils.number_utils import (
    calc_total_quantity,
    format_number,
    parse_decimal,
    parse_positive_int,
)


@pytest.mark.parametrize(
    "days, dose, expected",
    [
        (35, "2", "210"),  # 35일 x 3회 x 2정 = 210정
        (7, "1", "21"),  # 7일 x 3회 x 1정 = 21정
        (10, "0.5", "15"),  # 10일 x 3회 x 0.5정 = 15정
        (1, "1.5", "4.5"),  # 1일 x 3회 x 1.5정 = 4.5정
        (35, "15", "1575"),  # 35일 x 3회 x 15ml = 1575ml
    ],
)
def test_calc_total_quantity(days, dose, expected):
    total = calc_total_quantity(days, dose, 3)
    assert total is not None
    assert format_number(total) == expected


def test_daily_dose_count_is_configurable():
    assert format_number(calc_total_quantity(10, "2", 2)) == "40"
    assert format_number(calc_total_quantity(10, "2", 1)) == "20"


@pytest.mark.parametrize(
    "days, dose, daily",
    [
        (0, "2", 3),
        (-1, "2", 3),
        (35, "0", 3),
        (35, "-2", 3),
        (35, "", 3),
        ("", "2", 3),
        ("abc", "2", 3),
        (35, "2", 0),
        (None, None, 3),
    ],
)
def test_calc_total_quantity_invalid(days, dose, daily):
    assert calc_total_quantity(days, dose, daily) is None


@pytest.mark.parametrize(
    "value, expected",
    [
        (210.0, "210"),
        (Decimal("210.0"), "210"),
        (Decimal("22.50"), "22.5"),
        (Decimal("4.5"), "4.5"),
        (Decimal("1575"), "1575"),
        (Decimal("1000"), "1000"),
        ("15", "15"),
        (None, ""),
        ("abc", ""),
    ],
)
def test_format_number(value, expected):
    assert format_number(value) == expected


def test_parse_positive_int():
    assert parse_positive_int("35") == 35
    assert parse_positive_int("0") is None
    assert parse_positive_int("-3") is None
    assert parse_positive_int("3.5") is None
    assert parse_positive_int("") is None


def test_parse_decimal():
    assert parse_decimal("0.5") == Decimal("0.5")
    assert parse_decimal("  12 ") == Decimal("12")
    assert parse_decimal("x") is None
