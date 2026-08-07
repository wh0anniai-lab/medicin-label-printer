from __future__ import annotations

import pytest

from src.utils.text_utils import (
    collapse_spaces,
    highlight_html,
    normalize_header,
    normalize_search,
    split_amount_and_unit,
    strip_trailing_dose_word,
)


@pytest.mark.parametrize(
    "raw, expected",
    [
        ("매 식사 직후 복용", "매 식사 직후"),
        ("아침 식후 30분 복용", "아침 식후 30분"),
        ("필요시 복용", "필요시"),
        ("복용 전 확인 후 복용", "복용 전 확인 후"),
        ("복용", ""),
    ],
)
def test_strip_trailing_dose_word(raw, expected):
    assert strip_trailing_dose_word(raw) == expected


def test_strip_only_last_word():
    # 중간에 쓰인 '복용' 은 유지된다
    assert strip_trailing_dose_word("복용 방법 안내") == "복용 방법 안내"
    # 문장 끝이 '복용' 이 아니면 그대로 둔다 (실제 엑셀 데이터)
    assert strip_trailing_dose_word("격일로, 아침식전30분") == "격일로, 아침식전30분"
    assert (
        strip_trailing_dose_word("통증시 혀밑에 1정씩 넣어 녹여 복용(삼키지 말 것)")
        == "통증시 혀밑에 1정씩 넣어 녹여 복용(삼키지 말 것)"
    )


def test_strip_handles_extra_spaces():
    # 실제 엑셀에 존재하는 '월 1회, 식후 1시간  복용 ' 형태
    assert strip_trailing_dose_word("월 1회, 식후 1시간  복용 ") == "월 1회, 식후 1시간"


def test_strip_none_and_empty():
    assert strip_trailing_dose_word(None) == ""
    assert strip_trailing_dose_word("   ") == ""


def test_collapse_spaces():
    assert collapse_spaces("  아침   식후\n30분  ") == "아침 식후 30분"
    assert collapse_spaces(None) == ""


def test_normalize_header():
    assert normalize_header(" 용법 코드 \n") == "용법코드"
    assert normalize_header("Drug Code") == "drugcode"
    assert normalize_header(None) == ""


def test_normalize_search_case_and_space():
    assert normalize_search("  7PaX  ") == "7pax"
    assert normalize_search("아침  식후") == "아침 식후"


@pytest.mark.parametrize(
    "raw, amount, unit",
    [
        ("2정", "2", "정"),
        ("15ml", "15", "ml"),
        ("0.5정", "0.5", "정"),
        ("1.5 정", "1.5", "정"),
        ("정", "", "정"),
        ("", "", ""),
        ("10", "10", ""),
    ],
)
def test_split_amount_and_unit(raw, amount, unit):
    assert split_amount_and_unit(raw) == (amount, unit)


def test_highlight_html_wraps_match():
    html = highlight_html("아침 식사 직후 복용", "직후")
    assert "<b>직후</b>" in html


def test_highlight_html_escapes():
    html = highlight_html("팍스로비드정(3정/set)", "")
    assert "&lt;" not in html  # 원문에 < 가 없으므로
    assert "(3정/set)" in html
    assert "<b>" not in html


def test_highlight_html_no_match_returns_escaped():
    assert highlight_html("가나다", "xyz") == "가나다"
