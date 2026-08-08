"""용법코드 기반 1일 복용 횟수 결정 (v0.2 §14~19, §38)."""

from __future__ import annotations

import pytest

from src.models.usage_item import UsageItem
from src.utils.number_utils import daily_dose_count_from_usage_code


@pytest.mark.parametrize(
    "code, expected",
    [
        ("3TA", 3),
        ("2PC", 2),
        ("1BA", 1),
        ("4ABC", 4),
        ("9Z", 9),
    ],
)
def test_first_char_digit_is_used(code, expected):
    assert daily_dose_count_from_usage_code(code) == expected


def test_surrounding_whitespace_is_stripped():
    assert daily_dose_count_from_usage_code("  3TA  ") == 3
    assert daily_dose_count_from_usage_code("\t2PC\n") == 2


@pytest.mark.parametrize("code", [" PRN ", "PRN", "ABC", "", "   ", None, "XPC", "AA01"])
def test_non_digit_first_char_cannot_be_resolved(code):
    assert daily_dose_count_from_usage_code(code) is None


def test_zero_is_not_a_valid_count():
    assert daily_dose_count_from_usage_code("0AB") is None


def test_only_first_character_is_used():
    """문자열 전체를 숫자로 변환하지 않는다 (v0.2 §16)."""
    assert daily_dose_count_from_usage_code("12BA") == 1
    assert daily_dose_count_from_usage_code("35") == 3


def test_usage_item_exposes_auto_count():
    item = UsageItem(usage_code="3I", usage_name="매 식사 직후 복용")
    assert item.auto_daily_dose_count == 3
    assert item.label_text == "매 식사 직후"


def test_usage_item_without_auto_count():
    item = UsageItem(usage_code="PRN", usage_name="필요시 복용")
    assert item.auto_daily_dose_count is None


def test_real_usage_codes_from_reference_file():
    """실제 용법 엑셀의 코드가 규칙에 맞게 해석되는지 확인."""
    from pathlib import Path

    path = Path(__file__).resolve().parent.parent / "references" / "용법내역.xlsx"
    if not path.exists():
        pytest.skip("참고 용법 파일 없음")

    from src.services.excel_loader import load_usages

    items = load_usages(path).items
    resolved = [i for i in items if i.auto_daily_dose_count is not None]
    # 대부분의 내복약 용법코드는 숫자로 시작한다.
    assert len(resolved) > 0
    for item in resolved:
        assert 1 <= item.auto_daily_dose_count <= 9
        assert str(item.usage_code).strip()[0] == str(item.auto_daily_dose_count)
