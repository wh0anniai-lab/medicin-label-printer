"""라벨 문자열 생성 규칙과 인쇄 전 검증 (v0.2)."""

from __future__ import annotations

import pytest

from src.models.drug_item import DrugItem
from src.models.label_data import DOSE_UNIT, LabelData, validate
from src.models.usage_item import UsageItem


def make_data(**kwargs) -> LabelData:
    base = dict(
        drug_name="세머원정 800mg",
        usage_name="매 식사 직후",
        dose="2",
        days="35",
        daily_dose_count=3,
    )
    base.update(kwargs)
    return LabelData(**base)


# ---------------------------------------------------------------------------
# 라벨 4개 논리 영역
# ---------------------------------------------------------------------------
def test_reference_label():
    """35일 x 3회 x 2정 = 210정 (v0.2 §20)."""
    assert make_data().lines() == [
        "세머원정 800mg",
        "매 식사 직후",
        "2정",
        "-210정-",
    ]


def test_dose_line_has_no_ssik_bokyong():
    """v0.2 §13: '씩 복용' 을 더 이상 표시하지 않는다."""
    line = make_data().lines()[2]
    assert line == "2정"
    assert "씩" not in line
    assert "복용" not in line


@pytest.mark.parametrize(
    "dose, expected",
    [("2", "2정"), ("1", "1정"), ("0.5", "0.5정"), ("1.50", "1.5정"), ("10", "10정")],
)
def test_dose_formatting(dose, expected):
    """v0.2 §40."""
    assert make_data(dose=dose).dose_line() == expected


@pytest.mark.parametrize("dose", ["", "0", "abc", None])
def test_invalid_dose_produces_empty_line(dose):
    assert make_data(dose=dose).dose_line() == ""


def test_dose_unit_is_fixed_to_jeong():
    assert DOSE_UNIT == "정"


# ---------------------------------------------------------------------------
# 총수량 (v0.2 §20~21, §39)
# ---------------------------------------------------------------------------
@pytest.mark.parametrize(
    "days, daily, dose, expected",
    [
        ("35", 3, "2", "-210정-"),
        ("14", 2, "1", "-28정-"),
        ("7", 1, "0.5", "-3.5정-"),
        ("10", 4, "1.5", "-60정-"),
    ],
)
def test_total_line(days, daily, dose, expected):
    data = make_data(days=days, daily_dose_count=daily, dose=dose)
    assert data.total_line() == expected


def test_total_line_prints_result_not_formula():
    """v0.2 §21: 수식이 아니라 계산 결과를 출력한다."""
    line = make_data().total_line()
    assert line == "-210정-"
    assert "*" not in line
    assert "x" not in line


def test_trailing_zeros_removed():
    assert make_data(days="10", daily_dose_count=1, dose="2.50").total_line() == "-25정-"
    assert make_data(days="3", daily_dose_count=1, dose="1.5").total_line() == "-4.5정-"


def test_total_is_none_when_daily_dose_count_unresolved():
    """v0.2 §18: daily_dose_count 미확정이면 계산하지 않는다."""
    data = make_data(daily_dose_count=None)
    assert data.total_quantity() is None
    assert data.total_line() == ""
    assert data.is_printable() is False


# ---------------------------------------------------------------------------
# 그 밖
# ---------------------------------------------------------------------------
def test_lines_always_four_logical_areas():
    assert len(LabelData().lines()) == 4


def test_incomplete_input_is_not_printable():
    assert LabelData().is_printable() is False
    assert make_data().is_printable() is True
    assert make_data(days="").is_printable() is False
    assert make_data(dose="").is_printable() is False


def test_drug_name_with_parentheses_and_english():
    assert make_data(drug_name="팍스로비드정(3정/set)").lines()[0] == "팍스로비드정(3정/set)"


def test_no_extra_whitespace():
    data = make_data(drug_name="  세머원정   800mg  ", usage_name=" 매 식사 직후 ")
    assert data.lines()[0] == "세머원정 800mg"
    assert data.lines()[1] == "매 식사 직후"


def test_usage_item_label_text_strips_dose_word():
    item = UsageItem(usage_type="내복약용법", usage_code="1BI", usage_name="아침 식사 직후 복용")
    assert item.label_text == "아침 식사 직후"
    assert item.display_text == "아침 식사 직후 복용    [1BI]"


def test_drug_item_display():
    item = DrugItem(drug_code="7PAX", drug_name="팍스로비드정(3정/set)")
    assert item.display_text == "팍스로비드정(3정/set)    [7PAX]"
    assert item.label_text == "팍스로비드정(3정/set)"


# ---------------------------------------------------------------------------
# 인쇄 전 검증 (v0.2 §37)
# ---------------------------------------------------------------------------
def test_validate_ok():
    data = make_data()
    assert validate(True, True, "2", "35", data, data_loaded=True) == []


@pytest.mark.parametrize(
    "kwargs, keyword",
    [
        (dict(drug_selected=False), "약품"),
        (dict(usage_selected=False), "용법"),
        (dict(dose_text=""), "1회 복용량"),
        (dict(dose_text="0", data=make_data(dose="0")), "0보다"),
        (dict(days_text=""), "총 복용 일수"),
        (dict(days_text="0"), "1일 이상"),
        (dict(data_loaded=False), "엑셀"),
    ],
)
def test_validate_errors(kwargs, keyword):
    params = dict(
        drug_selected=True,
        usage_selected=True,
        dose_text="2",
        days_text="35",
        data=make_data(),
        data_loaded=True,
    )
    params.update(kwargs)
    errors = validate(**params)
    assert any(keyword in message for message in errors), errors


def test_validate_requires_daily_dose_count():
    """v0.2 §18/§37: 미확정이면 인쇄를 막고 안내한다."""
    data = make_data(daily_dose_count=None)
    errors = validate(True, True, "2", "35", data, data_loaded=True)
    assert any("1일 복용 횟수를 입력해 주세요." in message for message in errors), errors


def test_validate_does_not_ask_daily_count_before_usage_selected():
    data = make_data(daily_dose_count=None, usage_name="")
    errors = validate(True, False, "2", "35", data, data_loaded=True)
    assert not any("1일 복용 횟수" in message for message in errors)


def test_validate_message_is_korean_and_friendly():
    errors = validate(False, False, "", "", make_data(), data_loaded=True)
    joined = " ".join(errors)
    for forbidden in ("Traceback", "None", "Exception", "Error:"):
        assert forbidden not in joined
