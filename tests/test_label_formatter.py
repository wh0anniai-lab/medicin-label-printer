from __future__ import annotations

import pytest

from src.models.drug_item import DrugItem
from src.models.label_data import LabelData, validate
from src.models.usage_item import UsageItem


def make_data(**kwargs) -> LabelData:
    base = dict(
        drug_name="세머원정 800mg",
        usage_name="매 식사 직후",
        dose_amount="2",
        dose_unit="정",
        days="35",
        daily_dose_count=3,
    )
    base.update(kwargs)
    return LabelData(**base)


def test_reference_label_four_lines():
    data = make_data()
    assert data.lines() == [
        "세머원정 800mg",
        "매 식사 직후",
        "2정씩 복용",
        "-210정-",
    ]


def test_ml_label():
    data = make_data(drug_name="시럽병 100ml", dose_amount="15", dose_unit="ml")
    assert data.line3() == "15ml씩 복용"
    assert data.line4() == "-1575ml-"


def test_decimal_dose():
    data = make_data(dose_amount="0.5", days="10")
    assert data.line3() == "0.5정씩 복용"
    assert data.line4() == "-15정-"


def test_fractional_total():
    data = make_data(dose_amount="1.5", days="1")
    assert data.line4() == "-4.5정-"


def test_lines_always_four_elements():
    assert len(LabelData().lines()) == 4


def test_incomplete_input_is_not_printable():
    assert LabelData().is_printable() is False
    assert make_data().is_printable() is True
    assert make_data(days="").is_printable() is False


def test_drug_name_with_parentheses_and_english():
    data = make_data(drug_name="팍스로비드정(3정/set)")
    assert data.line1() == "팍스로비드정(3정/set)"


def test_no_extra_whitespace():
    data = make_data(drug_name="  세머원정   800mg  ", usage_name=" 매 식사 직후 ")
    assert data.line1() == "세머원정 800mg"
    assert data.line2() == "매 식사 직후"


def test_daily_dose_count_from_settings():
    data = make_data(daily_dose_count=2)
    assert data.line4() == "-140정-"


def test_usage_item_label_text_strips_dose_word():
    item = UsageItem(usage_type="내복약용법", usage_code="1BI", usage_name="아침 식사 직후 복용")
    assert item.label_text == "아침 식사 직후"
    assert item.display_text == "아침 식사 직후 복용    [1BI]"


def test_drug_item_display():
    item = DrugItem(drug_code="7PAX", drug_name="팍스로비드정(3정/set)")
    assert item.display_text == "팍스로비드정(3정/set)    [7PAX]"
    assert item.label_text == "팍스로비드정(3정/set)"


# ---------------------------------------------------------------------------
# 인쇄 전 검증
# ---------------------------------------------------------------------------
def test_validate_ok():
    data = make_data()
    errors = validate(True, True, "2정", "2", "35", data, data_loaded=True)
    assert errors == []


@pytest.mark.parametrize(
    "kwargs, keyword",
    [
        (dict(usage_selected=False), "용법"),
        (dict(drug_selected=False), "약품"),
        (dict(dose_text="", dose_amount=""), "1회 복용량"),
        (dict(dose_text="0정", dose_amount="0"), "0보다"),
        (dict(days_text=""), "총 복용 일수"),
        (dict(days_text="0"), "1일 이상"),
        (dict(data_loaded=False), "엑셀"),
    ],
)
def test_validate_errors(kwargs, keyword):
    params = dict(
        usage_selected=True,
        drug_selected=True,
        dose_text="2정",
        dose_amount="2",
        days_text="35",
        data=make_data(),
        data_loaded=True,
    )
    params.update(kwargs)
    errors = validate(**params)
    assert any(keyword in message for message in errors), errors


def test_validate_message_is_korean_and_friendly():
    errors = validate(False, False, "", "", "", make_data(), data_loaded=True)
    joined = " ".join(errors)
    for forbidden in ("Traceback", "None", "Exception", "Error:"):
        assert forbidden not in joined
