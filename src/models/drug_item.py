"""약품 데이터 모델."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict

from ..utils.text_utils import collapse_spaces, normalize_search


@dataclass(frozen=True)
class DrugItem:
    drug_code: str = ""
    drug_name: str = ""
    row_number: int = 0
    raw: Dict[str, Any] = field(default_factory=dict, compare=False, repr=False)

    @property
    def code_norm(self) -> str:
        return normalize_search(self.drug_code)

    @property
    def name_norm(self) -> str:
        return normalize_search(self.drug_name)

    @property
    def display_text(self) -> str:
        """자동완성 목록 표시 문자열: '한글명    [약품코드]'"""
        return "{}    [{}]".format(collapse_spaces(self.drug_name), self.drug_code)

    @property
    def label_text(self) -> str:
        """라벨 1행 값."""
        return collapse_spaces(self.drug_name)
