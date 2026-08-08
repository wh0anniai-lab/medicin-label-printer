"""약품명 줄바꿈 규칙 (v0.2 §23~26, §41)."""

from __future__ import annotations

import pytest

from src.models.label_data import LabelData
from src.utils.text_utils import drug_display_lines, split_drug_name


# ---------------------------------------------------------------------------
# '정 ' 패턴으로 본체/나머지 분리
# ---------------------------------------------------------------------------
@pytest.mark.parametrize(
    "raw, head, tail",
    [
        ("엔트레스토필름코팅정 50mg", "엔트레스토필름코팅정", "50mg"),
        ("세머원정 800mg", "세머원정", "800mg"),
        ("아토르바스타틴칼슘정 20mg", "아토르바스타틴칼슘정", "20mg"),
    ],
)
def test_split_at_jeong_followed_by_space(raw, head, tail):
    assert split_drug_name(raw) == (head, tail)


def test_jeong_in_middle_without_space_is_not_a_boundary():
    """뒤가 공백이 아닌 '정' 에서는 자르지 않는다 (v0.2 §23)."""
    assert split_drug_name("팍스로비드정(3정/set)") == ("팍스로비드정(3정/set)", "")
    assert split_drug_name("정제분말시럽") == ("정제분말시럽", "")


def test_first_jeong_space_is_used():
    head, tail = split_drug_name("가나다정 라마정 바사")
    assert head == "가나다정"
    assert tail == "라마정 바사"


def test_no_jeong_pattern_keeps_original():
    """'정 ' 이 없어도 오류를 내지 않는다 (v0.2 §26)."""
    for name in ("시럽병 100ml", "인슐린 주사제", "연고", "산제 10g"):
        assert split_drug_name(name) == (name, "")


# ---------------------------------------------------------------------------
# 표시 줄 생성
# ---------------------------------------------------------------------------
@pytest.mark.parametrize(
    "name, head_length, expected",
    [
        ("아토르바스타틴칼슘정 20mg", 10, ["아토르바스타틴칼슘정 20mg"]),  # 10글자 -> 한 줄
        ("리바로브이정 2.5/10mg", 6, ["리바로브이정 2.5/10mg"]),  # 6글자 -> 한 줄
        ("메토포르민염산염서방정 500mg", 11, ["메토포르민염산염서방정", "500mg"]),  # 11글자 -> 두 줄
    ],
)
def test_wrap_at_default_threshold(name, head_length, expected):
    """기본 기준(11글자) 에서의 줄바꿈 여부."""
    head, _tail = split_drug_name(name)
    assert len(head) == head_length
    assert drug_display_lines(name, 11) == expected


def test_wrap_threshold_is_configurable():
    """§24 는 11글자, §41 예시(엔트레스토필름코팅정=10글자)는 10글자 기준이라
    임계값을 설정으로 조정할 수 있어야 한다."""
    name = "엔트레스토필름코팅정 50mg"
    assert len("엔트레스토필름코팅정") == 10
    assert drug_display_lines(name, 11) == [name]  # 명세 §24 문자 그대로 (11 이상)
    assert drug_display_lines(name, 10) == ["엔트레스토필름코팅정", "50mg"]


def test_clearly_long_name_wraps_at_default_threshold():
    name = "엔트레스토필름코팅정정 50mg"  # 본체 11글자
    assert drug_display_lines(name, 11) == ["엔트레스토필름코팅정정", "50mg"]


def test_short_drug_name_stays_one_line():
    """10글자 이하 본체는 한 줄 유지 (v0.2 §25)."""
    assert drug_display_lines("세머원정 800mg", 11) == ["세머원정 800mg"]


def test_no_jeong_pattern_is_never_force_wrapped():
    """'정 ' 이 없으면 임의 위치에서 자르지 않는다 (v0.2 §26)."""
    long_name = "(임상)SA21901-2 삼아아토크건조시럽 40mcg/g 또는 위약"
    assert drug_display_lines(long_name, 11) == [long_name]


def test_empty_name():
    assert drug_display_lines("", 11) == [""]
    assert drug_display_lines(None, 11) == [""]


def test_invalid_threshold_falls_back_to_default():
    assert drug_display_lines("세머원정 800mg", "abc") == ["세머원정 800mg"]


# ---------------------------------------------------------------------------
# LabelData 통합
# ---------------------------------------------------------------------------
def test_label_data_drug_lines_do_not_modify_source():
    data = LabelData(drug_name="엔트레스토필름코팅정 50mg", drug_wrap_length=10)
    assert data.drug_lines() == ["엔트레스토필름코팅정", "50mg"]
    # 원본 문자열은 그대로다 (v0.2 §24: 파괴적 수정 금지)
    assert data.drug_name == "엔트레스토필름코팅정 50mg"


def test_display_lines_count_changes_but_logical_areas_stay_four():
    one_line = LabelData(
        drug_name="세머원정 800mg",
        usage_name="매 식사 직후",
        dose="2",
        days="35",
        daily_dose_count=3,
    )
    assert len(one_line.display_lines()) == 4
    assert len(one_line.lines()) == 4

    two_line = LabelData(
        drug_name="엔트레스토필름코팅정 50mg",
        usage_name="매 식사 직후",
        dose="2",
        days="35",
        daily_dose_count=3,
        drug_wrap_length=10,
    )
    assert len(two_line.display_lines()) == 5
    assert len(two_line.lines()) == 4
    assert two_line.lines()[0] == "엔트레스토필름코팅정\n50mg"
    assert "/n" not in two_line.lines()[0]


def test_display_line_roles():
    data = LabelData(
        drug_name="엔트레스토필름코팅정 50mg",
        usage_name="매 식사 직후",
        dose="2",
        days="35",
        daily_dose_count=3,
        drug_wrap_length=10,
    )
    assert [line.role for line in data.display_lines()] == [
        "drug",
        "drug",
        "usage",
        "dose",
        "total",
    ]
