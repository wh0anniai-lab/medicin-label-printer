"""라벨 4줄을 만드는 규칙. 미리보기와 인쇄가 같은 모델을 사용한다."""

from __future__ import annotations

from dataclasses import dataclass
from typing import List

from ..utils.number_utils import calc_total_quantity, format_number
from ..utils.text_utils import collapse_spaces


@dataclass
class LabelData:
    """라벨 4줄의 원본 입력값."""

    drug_name: str = ""
    usage_name: str = ""  # 이미 '복용' 이 제거된 값
    dose_amount: str = ""  # '2', '15', '0.5'
    dose_unit: str = ""  # '정', 'ml'
    days: str = ""  # '35'
    daily_dose_count: object = 3

    # --- 계산 -------------------------------------------------------------
    def total_quantity(self):
        return calc_total_quantity(self.days, self.dose_amount, self.daily_dose_count)

    def total_quantity_text(self) -> str:
        total = self.total_quantity()
        if total is None:
            return ""
        return format_number(total)

    # --- 4줄 생성 ---------------------------------------------------------
    def line1(self) -> str:
        return collapse_spaces(self.drug_name)

    def line2(self) -> str:
        return collapse_spaces(self.usage_name)

    def line3(self) -> str:
        amount = collapse_spaces(self.dose_amount)
        if not amount:
            return ""
        return "{}{}씩 복용".format(format_number(amount) or amount, collapse_spaces(self.dose_unit))

    def line4(self) -> str:
        total = self.total_quantity_text()
        if not total:
            return ""
        return "-{}{}-".format(total, collapse_spaces(self.dose_unit))

    def lines(self) -> List[str]:
        """항상 4개 원소를 돌려준다 (빈 줄이라도 자리를 유지한다)."""
        return [self.line1(), self.line2(), self.line3(), self.line4()]

    def is_printable(self) -> bool:
        return all(bool(line) for line in self.lines())


def sample_label_data(daily_dose_count: object = 3) -> LabelData:
    """미리보기 초기 화면에 쓰는 예시 데이터."""
    return LabelData(
        drug_name="세머원정 800mg",
        usage_name="매 식사 직후",
        dose_amount="2",
        dose_unit="정",
        days="35",
        daily_dose_count=daily_dose_count,
    )


def validate(
    usage_selected: bool,
    drug_selected: bool,
    dose_text: str,
    dose_amount: str,
    days_text: str,
    data: LabelData,
    data_loaded: bool,
) -> List[str]:
    """인쇄 전 검증. 사용자에게 그대로 보여줄 한국어 메시지 목록을 돌려준다."""
    errors: List[str] = []
    if not data_loaded:
        errors.append("엑셀 데이터를 먼저 불러와 주세요. (데이터 새로고침)")
    if not usage_selected:
        errors.append("용법을 목록에서 선택해 주세요.")
    if not drug_selected:
        errors.append("약품을 목록에서 선택해 주세요.")

    if not collapse_spaces(dose_text):
        errors.append("1회 복용량을 입력해 주세요.")
    else:
        from ..utils.number_utils import parse_decimal

        amount = parse_decimal(dose_amount)
        if amount is None:
            errors.append("1회 복용량은 '2정', '15ml' 처럼 숫자로 시작해야 합니다.")
        elif amount <= 0:
            errors.append("1회 복용량은 0보다 커야 합니다.")

    if not collapse_spaces(days_text):
        errors.append("총 복용 일수를 입력해 주세요.")
    else:
        from ..utils.number_utils import parse_positive_int

        if parse_positive_int(days_text) is None:
            errors.append("총 복용 일수는 1일 이상이어야 합니다.")

    if not errors and data.total_quantity() is None:
        errors.append("총수량을 계산할 수 없습니다. 1회 복용량과 복용 일수를 확인해 주세요.")

    return errors
