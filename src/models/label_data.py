"""라벨 출력 문자열을 만드는 규칙 (v0.2).

미리보기와 인쇄가 같은 모델을 사용한다.

논리적인 데이터 영역은 항상 4개다 (v0.2 §22).

    1. Drug   — 약품 (표시상 1줄 또는 2줄)
    2. Usage  — 용법
    3. Dose   — 1회 복용량   `{dose}정`
    4. Total  — 총수량       `-{총수량}정-`
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, NamedTuple, Optional

from ..utils.number_utils import calc_total_quantity, format_number, parse_decimal
from ..utils.text_utils import (
    DEFAULT_DRUG_WRAP_LENGTH,
    collapse_spaces,
    drug_display_lines,
)

#: v0.2 는 1회 복용량/총수량 단위를 '정' 으로 고정한다 (§13, §21).
DOSE_UNIT = "정씩 복용"
DOSE_UNIT_TOTAL = "정"
#: 라벨에 실제로 그려지는 줄의 역할
ROLE_DRUG = "drug"
ROLE_USAGE = "usage"
ROLE_DOSE = "dose"
ROLE_TOTAL = "total"


class LabelLine(NamedTuple):
    """라벨에 실제로 그려지는 한 줄."""

    text: str
    role: str


@dataclass
class LabelData:
    """라벨을 구성하는 원본 입력값."""

    drug_name: str = ""
    usage_name: str = ""  # 이미 마지막 '복용' 이 제거된 값
    dose: str = ""  # 숫자 문자열 ('2', '0.5')
    days: str = ""  # 숫자 문자열 ('35')
    #: 선택된 용법의 용법코드에서 결정된다. None 이면 미확정 (v0.2 §18).
    daily_dose_count: Optional[int] = None
    drug_wrap_length: int = DEFAULT_DRUG_WRAP_LENGTH
    #: 선택된 엑셀 행 원본을 보존하고 싶을 때 사용
    meta: dict = field(default_factory=dict, repr=False, compare=False)

    # ------------------------------------------------------------------
    # 계산
    # ------------------------------------------------------------------
    def total_quantity(self):
        """총수량 = days x daily_dose_count x dose (v0.2 §20)."""
        if self.daily_dose_count is None:
            return None
        return calc_total_quantity(self.days, self.dose, self.daily_dose_count)

    def total_quantity_text(self) -> str:
        total = self.total_quantity()
        if total is None:
            return ""
        return format_number(total)

    # ------------------------------------------------------------------
    # 각 영역의 표시 문자열
    # ------------------------------------------------------------------
    def drug_lines(self) -> List[str]:
        """약품 영역 (1줄 또는 2줄). 원본 문자열은 수정하지 않는다 (v0.2 §23~26)."""
        lines = drug_display_lines(self.drug_name, self.drug_wrap_length)
        return [line for line in lines if line] or [""]

    def usage_line(self) -> str:
        return collapse_spaces(self.usage_name)

    def dose_line(self) -> str:
        """`{숫자}정` — '씩 복용' 은 v0.2 에서 표시하지 않는다 (§13)."""
        amount = parse_decimal(collapse_spaces(self.dose))
        if amount is None or amount <= 0:
            return ""
        return "{}{}".format(format_number(amount), DOSE_UNIT)

    def total_line(self) -> str:
        """`-{총수량}정-` — 수식이 아니라 계산 결과를 출력한다 (§21)."""
        total = self.total_quantity_text()
        if not total:
            return ""
        return "-{}{}-".format(total, DOSE_UNIT_TOTAL)

    # ------------------------------------------------------------------
    # 라벨 구성
    # ------------------------------------------------------------------
    def display_lines(self) -> List[LabelLine]:
        """실제로 그려질 줄 목록 (약품이 2줄이면 5줄이 된다)."""
        lines: List[LabelLine] = [LabelLine(text, ROLE_DRUG) for text in self.drug_lines()]
        lines.append(LabelLine(self.usage_line(), ROLE_USAGE))
        lines.append(LabelLine(self.dose_line(), ROLE_DOSE))
        lines.append(LabelLine(self.total_line(), ROLE_TOTAL))
        return lines

    def lines(self) -> List[str]:
        """논리 영역 4개의 문자열. 약품이 2줄이면 개행(\\n)으로 이어 붙인다."""
        return [
            "\n".join(self.drug_lines()),
            self.usage_line(),
            self.dose_line(),
            self.total_line(),
        ]

    def is_printable(self) -> bool:
        return all(bool(line) for line in self.lines())


def sample_label_data(daily_dose_count: Optional[int] = 3) -> LabelData:
    """미리보기 초기 화면과 테스트에 쓰는 예시 데이터."""
    return LabelData(
        drug_name="세머원정 800mg",
        usage_name="매 식사 직후",
        dose="2",
        days="35",
        daily_dose_count=daily_dose_count,
    )


# ---------------------------------------------------------------------------
# 인쇄 전 검증 (v0.2 §37)
# ---------------------------------------------------------------------------
def validate(
    drug_selected: bool,
    usage_selected: bool,
    dose_text: str,
    days_text: str,
    data: LabelData,
    data_loaded: bool,
) -> List[str]:
    """사용자에게 그대로 보여줄 한국어 메시지 목록을 돌려준다."""
    errors: List[str] = []
    if not data_loaded:
        errors.append("엑셀 데이터를 먼저 불러와 주세요. (데이터 새로고침)")
    if not drug_selected:
        errors.append("약품을 목록에서 선택해 주세요.")
    if not usage_selected:
        errors.append("용법을 목록에서 선택해 주세요.")

    if usage_selected and data.daily_dose_count is None:
        errors.append("1일 복용 횟수를 입력해 주세요.")

    dose_clean = collapse_spaces(dose_text)
    if not dose_clean:
        errors.append("1회 복용량을 입력해 주세요.")
    else:
        amount = parse_decimal(dose_clean)
        if amount is None:
            errors.append("1회 복용량은 숫자로만 입력해 주세요. (예: 1, 2, 0.5)")
        elif amount <= 0:
            errors.append("1회 복용량은 0보다 커야 합니다.")

    days_clean = collapse_spaces(days_text)
    if not days_clean:
        errors.append("총 복용 일수를 입력해 주세요.")
    else:
        from ..utils.number_utils import parse_positive_int

        if parse_positive_int(days_clean) is None:
            errors.append("총 복용 일수는 1일 이상이어야 합니다.")

    if not errors and data.total_quantity() is None:
        errors.append("총수량을 계산할 수 없습니다. 1회 복용량과 복용 일수를 확인해 주세요.")

    return errors
