"""config/settings.json 로딩과 저장.

파일이 없거나 깨져 있어도 프로그램이 죽지 않고 기본값으로 동작해야 한다.
"""

from __future__ import annotations

import copy
import json
import logging
from pathlib import Path
from typing import Any, Dict, List, Optional

from .. import paths

log = logging.getLogger(__name__)

DEFAULT_SETTINGS: Dict[str, Any] = {
    "label_width_mm": 45,
    "label_height_mm": 34,
    "margin_top_mm": 2,
    "margin_right_mm": 2,
    "margin_bottom_mm": 2,
    "margin_left_mm": 2,
    "offset_x_mm": 0,
    "offset_y_mm": 0,
    "copies": 1,
    # v0.2: 1일 복용 횟수는 고정값이 아니라 선택된 용법의 용법코드에서 결정된다.
    #       (설정 항목으로 두지 않는다 — docs/changes/v0.2.md §14)
    "drug_name_wrap_length": 11,
    "font_family": "Malgun Gothic",
    "font_family_fallbacks": [
        "Malgun Gothic",
        "맑은 고딕",
        "Apple SD Gothic Neo",
        "Noto Sans KR",
        "NanumGothic",
        "Arial",
    ],
    "line_spacing_ratio": 0.12,
    "font_fill_ratio": 0.92,
    "min_shrink_ratio": 0.25,
    # v0.2: 용법/1회 복용량/총수량은 반드시 같은 글꼴 크기를 쓰므로 (§30)
    #       세 항목의 weight 중 가장 작은 값 하나로 묶여 적용된다.
    "lines": [
        {"key": "drug", "weight": 1.0, "bold": True},
        {"key": "usage", "weight": 0.68, "bold": False},
        {"key": "dose", "weight": 0.68, "bold": False},
        {"key": "total", "weight": 0.68, "bold": True},
    ],
    "preview_border": True,
    "printer_name": "",
    "use_custom_page_size": True,
    "full_page": True,
    "autocomplete_max_results": 200,
    "autocomplete_popup_rows": 10,
}

#: 양수여야 하는 항목
_POSITIVE_KEYS = ("label_width_mm", "label_height_mm", "copies", "drug_name_wrap_length")


class SettingsService:
    def __init__(self, path: Optional[Path] = None) -> None:
        self.path = Path(path) if path else paths.settings_path()
        self._data: Dict[str, Any] = copy.deepcopy(DEFAULT_SETTINGS)
        self.load()

    # ------------------------------------------------------------------
    def load(self) -> Dict[str, Any]:
        data = copy.deepcopy(DEFAULT_SETTINGS)
        if self.path.exists():
            try:
                with self.path.open("r", encoding="utf-8") as fp:
                    loaded = json.load(fp)
                if isinstance(loaded, dict):
                    data.update(loaded)
                else:
                    log.warning("settings.json 형식이 올바르지 않아 기본값을 사용합니다.")
            except Exception:
                log.exception("settings.json 을 읽지 못해 기본값을 사용합니다: %s", self.path)
        else:
            log.info("settings.json 이 없어 기본값으로 생성합니다: %s", self.path)
            self._data = data
            self.save()
            return self._data
        self._data = self._sanitize(data)
        return self._data

    def save(self) -> bool:
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open("w", encoding="utf-8") as fp:
                json.dump(self._data, fp, ensure_ascii=False, indent=2)
            log.info("설정 저장: %s", self.path)
            return True
        except Exception:
            log.exception("설정 저장 실패: %s", self.path)
            return False

    # ------------------------------------------------------------------
    def _sanitize(self, data: Dict[str, Any]) -> Dict[str, Any]:
        for key in _POSITIVE_KEYS:
            try:
                value = float(data.get(key, DEFAULT_SETTINGS[key]))
            except (TypeError, ValueError):
                value = float(DEFAULT_SETTINGS[key])
            if value <= 0:
                log.warning("설정 '%s' 값이 올바르지 않아 기본값을 사용합니다.", key)
                value = float(DEFAULT_SETTINGS[key])
            data[key] = int(value) if key in ("copies", "drug_name_wrap_length") else value

        lines = data.get("lines")
        if not isinstance(lines, list) or len(lines) != 4:
            log.warning("설정 'lines' 는 4개 항목이어야 합니다. 기본값을 사용합니다.")
            data["lines"] = copy.deepcopy(DEFAULT_SETTINGS["lines"])
        else:
            fixed = []
            for index, line in enumerate(lines):
                base = copy.deepcopy(DEFAULT_SETTINGS["lines"][index])
                if isinstance(line, dict):
                    base.update(line)
                try:
                    base["weight"] = max(0.05, float(base.get("weight", 1.0)))
                except (TypeError, ValueError):
                    base["weight"] = float(DEFAULT_SETTINGS["lines"][index]["weight"])
                base["bold"] = bool(base.get("bold", False))
                fixed.append(base)
            data["lines"] = fixed
        return data

    # ------------------------------------------------------------------
    def as_dict(self) -> Dict[str, Any]:
        return self._data

    def get(self, key: str, default: Any = None) -> Any:
        return self._data.get(key, DEFAULT_SETTINGS.get(key, default))

    def get_float(self, key: str, default: float = 0.0) -> float:
        try:
            return float(self.get(key, default))
        except (TypeError, ValueError):
            return float(DEFAULT_SETTINGS.get(key, default) or default)

    def get_int(self, key: str, default: int = 0) -> int:
        try:
            return int(float(self.get(key, default)))
        except (TypeError, ValueError):
            return int(DEFAULT_SETTINGS.get(key, default) or default)

    def set(self, key: str, value: Any) -> None:
        self._data[key] = value

    def update(self, values: Dict[str, Any]) -> None:
        self._data.update(values)
        self._data = self._sanitize(self._data)

    # ------------------------------------------------------------------
    def font_candidates(self) -> List[str]:
        """설정된 글꼴 + 대체 글꼴 목록 (중복 제거)."""
        from ..utils.text_utils import dedupe_preserve_order

        fallbacks = self.get("font_family_fallbacks") or []
        if not isinstance(fallbacks, list):
            fallbacks = []
        return dedupe_preserve_order(
            [str(self.get("font_family", ""))] + [str(f) for f in fallbacks]
        )
