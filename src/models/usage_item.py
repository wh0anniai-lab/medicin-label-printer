"""용법 데이터 모델."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict

from ..utils.text_utils import collapse_spaces, normalize_search, strip_trailing_dose_word


@dataclass(frozen=True)
class UsageItem:
    usage_type: str = ""
    usage_code: str = ""
    usage_name: str = ""
    row_number: int = 0
    #: 선택한 엑셀 행 전체를 보존한다 (라벨에는 필요한 값만 사용).
    raw: Dict[str, Any] = field(default_factory=dict, compare=False, repr=False)

    # --- 검색용 캐시 ------------------------------------------------------
    @property
    def code_norm(self) -> str:
        return normalize_search(self.usage_code)

    @property
    def name_norm(self) -> str:
        return normalize_search(self.usage_name)

    # --- 표시 / 출력 ------------------------------------------------------
    @property
    def display_text(self) -> str:
        """자동완성 목록 표시 문자열: '용법명    [용법코드]'"""
        return "{}    [{}]".format(collapse_spaces(self.usage_name), self.usage_code)

    @property
    def label_text(self) -> str:
        """라벨 2행 값: 마지막 '복용' 을 제거한 용법명."""
        return strip_trailing_dose_word(self.usage_name)
