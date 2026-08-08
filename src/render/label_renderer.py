"""라벨 레이아웃 계산과 QPainter 그리기.

화면 미리보기와 실제 인쇄가 **같은 코드**를 사용한다.

좌표계 전략
-----------
레이아웃은 항상 '논리 좌표'(1mm = LOGICAL_PX_PER_MM px)에서 계산한다.
그린 결과를 QPainter 의 scale 로 실제 장치 픽셀에 맞춰 확대/축소하므로
화면(≈96dpi)과 프린터(203/300/600dpi)에서 물리적 크기와 상대 위치가 동일하게 유지된다.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence, Tuple

from PySide6.QtCore import QRectF
from PySide6.QtGui import QColor, QFont, QFontDatabase, QFontMetricsF, QPainter, QPen

from ..models.label_data import (
    ROLE_DOSE,
    ROLE_DRUG,
    ROLE_TOTAL,
    ROLE_USAGE,
    LabelData,
)

log = logging.getLogger(__name__)

#: 논리 좌표 해상도 (1mm 당 논리 픽셀). 값이 클수록 글꼴 크기 계산 정밀도가 높다.
LOGICAL_PX_PER_MM = 40.0

_resolved_font_cache = {}


def mm_to_px(mm: float, dpi: float) -> float:
    """mm 를 해당 DPI 의 픽셀 값으로 변환."""
    return float(mm) * float(dpi) / 25.4


def px_to_mm(px: float, dpi: float) -> float:
    return float(px) * 25.4 / float(dpi)


def resolve_font_family(candidates: Sequence[str]) -> str:
    """설치된 글꼴 중 후보 목록에서 처음 발견되는 것을 고른다."""
    key = tuple(candidates)
    if key in _resolved_font_cache:
        return _resolved_font_cache[key]

    available = set()
    try:
        available = set(QFontDatabase.families())
    except Exception:  # pragma: no cover - Qt 버전 차이 방어
        log.debug("글꼴 목록을 가져오지 못했습니다.", exc_info=True)

    chosen = ""
    for name in candidates:
        if name and (not available or name in available):
            chosen = name
            break
    if not chosen:
        chosen = candidates[0] if candidates else "Sans Serif"
    _resolved_font_cache[key] = chosen
    return chosen


@dataclass
class LabelGeometry:
    """라벨 물리 치수 (mm)."""

    width_mm: float = 45.0
    height_mm: float = 34.0
    margin_top_mm: float = 2.0
    margin_right_mm: float = 2.0
    margin_bottom_mm: float = 2.0
    margin_left_mm: float = 2.0
    offset_x_mm: float = 0.0
    offset_y_mm: float = 0.0

    @classmethod
    def from_settings(cls, settings) -> "LabelGeometry":
        return cls(
            width_mm=settings.get_float("label_width_mm", 45.0),
            height_mm=settings.get_float("label_height_mm", 34.0),
            margin_top_mm=settings.get_float("margin_top_mm", 2.0),
            margin_right_mm=settings.get_float("margin_right_mm", 2.0),
            margin_bottom_mm=settings.get_float("margin_bottom_mm", 2.0),
            margin_left_mm=settings.get_float("margin_left_mm", 2.0),
            offset_x_mm=settings.get_float("offset_x_mm", 0.0),
            offset_y_mm=settings.get_float("offset_y_mm", 0.0),
        )

    @property
    def aspect_ratio(self) -> float:
        if self.height_mm <= 0:
            return 1.0
        return self.width_mm / self.height_mm

    def logical_rect(self) -> QRectF:
        return QRectF(0.0, 0.0, self.width_mm * LOGICAL_PX_PER_MM, self.height_mm * LOGICAL_PX_PER_MM)

    def logical_content_rect(self) -> QRectF:
        rect = self.logical_rect()
        left = self.margin_left_mm * LOGICAL_PX_PER_MM
        top = self.margin_top_mm * LOGICAL_PX_PER_MM
        right = self.margin_right_mm * LOGICAL_PX_PER_MM
        bottom = self.margin_bottom_mm * LOGICAL_PX_PER_MM
        content = QRectF(
            rect.left() + left,
            rect.top() + top,
            max(1.0, rect.width() - left - right),
            max(1.0, rect.height() - top - bottom),
        )
        return content


@dataclass
class LineLayout:
    """한 줄의 계산된 배치 정보 (논리 좌표)."""

    text: str
    font: QFont
    x: float
    baseline: float
    width: float
    squeeze: float = 1.0  # 1.0 미만이면 가로로 눌러서 맞춘 것
    role: str = ""  # drug / usage / dose / total
    box_top: float = 0.0  # 이 줄이 차지하는 상자의 위쪽 y
    box_height: float = 0.0  # 상자 높이 (줄 간격 계산의 기준)

    @property
    def box_bottom(self) -> float:
        return self.box_top + self.box_height


class LabelRenderer:
    """설정값을 받아 라벨을 배치하고 그린다 (v0.2).

    글꼴 크기 규칙
    --------------
    - 약품(1~2줄) : 하나의 공통 크기, Bold, 폭에 맞춰 자동 축소 (§27~29)
    - 용법/1회 복용량/총수량 : 하나의 공통 크기, 총수량만 Bold (§30)
    - 모든 줄 : 동일한 줄 간격, 라벨 가로 중앙 정렬 (§31~32)
    """

    def __init__(self, settings) -> None:
        self.settings = settings
        self.geometry = LabelGeometry.from_settings(settings)
        self.font_family = resolve_font_family(settings.font_candidates())

    def refresh(self) -> None:
        """설정이 바뀐 뒤 호출."""
        self.geometry = LabelGeometry.from_settings(self.settings)
        self.font_family = resolve_font_family(self.settings.font_candidates())

    # ------------------------------------------------------------------
    def _line_configs(self) -> Dict[str, dict]:
        """역할별 설정 (weight / bold). settings.json 의 lines 4개 항목을 쓴다."""
        defaults = {
            ROLE_DRUG: {"weight": 1.0, "bold": True},
            ROLE_USAGE: {"weight": 0.68, "bold": False},
            ROLE_DOSE: {"weight": 0.68, "bold": False},
            ROLE_TOTAL: {"weight": 0.68, "bold": True},
        }
        configured = self.settings.get("lines") or []
        if not isinstance(configured, list) or len(configured) != 4:
            return defaults

        result = {}
        for role, entry in zip((ROLE_DRUG, ROLE_USAGE, ROLE_DOSE, ROLE_TOTAL), configured):
            base = dict(defaults[role])
            if isinstance(entry, dict):
                try:
                    base["weight"] = max(0.05, float(entry.get("weight", base["weight"])))
                except (TypeError, ValueError):
                    pass
                base["bold"] = bool(entry.get("bold", base["bold"]))
            result[role] = base
        return result

    def _make_font(self, pixel_size: int, bold: bool) -> QFont:
        font = QFont(self.font_family)
        font.setPixelSize(max(1, int(pixel_size)))
        font.setBold(bool(bold))
        font.setStyleStrategy(QFont.PreferAntialias)
        return font

    # ------------------------------------------------------------------
    def _fit_group_size(
        self, base_size: int, entries: Sequence[Tuple[str, bool]], available: float
    ) -> int:
        """한 그룹의 모든 줄이 available 폭에 들어가는 **공통** 글꼴 크기를 찾는다.

        entries 는 (텍스트, bold) 목록. 가장 넓은 줄을 기준으로 축소하므로
        그룹 안의 줄들은 항상 같은 크기를 갖는다 (v0.2 §29~30).
        """
        texts = [(text, bold) for text, bold in entries if text]
        if not texts or available <= 0:
            return max(1, base_size)

        min_ratio = self.settings.get_float("min_shrink_ratio", 0.25)
        min_size = max(1, int(round(base_size * min_ratio)))
        size = max(1, base_size)

        def widest(current_size: int) -> float:
            return max(
                QFontMetricsF(self._make_font(current_size, bold)).horizontalAdvance(text)
                for text, bold in texts
            )

        width = widest(size)
        for _ in range(6):
            if width <= available or size <= min_size:
                break
            scale = available / width
            new_size = max(min_size, int(size * scale))
            if new_size >= size:
                new_size = size - 1
            size = max(min_size, new_size)
            width = widest(size)
        return size

    # ------------------------------------------------------------------
    def layout(self, data: LabelData) -> List[LineLayout]:
        """논리 좌표계에서 각 줄의 글꼴/위치를 계산한다.

        약품이 두 줄이면 전체 줄 수는 5줄이 되지만,
        줄 간격은 모든 줄에서 동일하게 유지된다 (v0.2 §31).
        """
        content = self.geometry.logical_content_rect()
        configs = self._line_configs()
        display = data.display_lines()
        if not display:
            return []

        spacing_ratio = self.settings.get_float("line_spacing_ratio", 0.12)
        fill_ratio = self.settings.get_float("font_fill_ratio", 0.92)

        drug_weight = float(configs[ROLE_DRUG]["weight"])
        # 용법 / 1회 복용량 / 총수량 은 반드시 같은 크기를 쓰므로 (v0.2 §30)
        # 세 항목 중 가장 작은 weight 하나로 묶는다.
        body_weight = min(
            float(configs[ROLE_USAGE]["weight"]),
            float(configs[ROLE_DOSE]["weight"]),
            float(configs[ROLE_TOTAL]["weight"]),
        )

        weights = [drug_weight if line.role == ROLE_DRUG else body_weight for line in display]
        gaps = max(0, len(display) - 1)
        total_weight = sum(weights) + spacing_ratio * gaps
        if total_weight <= 0:
            total_weight = 1.0
        unit = content.height() / total_weight

        # --- 그룹별 공통 글꼴 크기 ---------------------------------------
        drug_entries = [
            (line.text, bool(configs[ROLE_DRUG]["bold"]))
            for line in display
            if line.role == ROLE_DRUG
        ]
        body_entries = [
            (line.text, bool(configs[line.role]["bold"]))
            for line in display
            if line.role != ROLE_DRUG
        ]
        drug_size = self._fit_group_size(
            max(1, int(round(unit * drug_weight * fill_ratio))), drug_entries, content.width()
        )
        body_size = self._fit_group_size(
            max(1, int(round(unit * body_weight * fill_ratio))), body_entries, content.width()
        )

        # --- 배치 --------------------------------------------------------
        # 글꼴이 폭에 맞춰 축소될 수 있으므로, 줄 높이는 weight 가 아니라
        # 실제 글꼴 높이(ascent+descent)로 잡고 남는 세로 공간을 균등 분배한다.
        # 그래야 약품이 두 줄일 때도 모든 줄 간격이 눈으로 같아진다 (v0.2 §31).
        # (weights / spacing_ratio 는 위에서 글꼴 기준 크기를 정하는 데 쓰였다.)

        def build_fonts(drug_px: int, body_px: int):
            fonts = []
            for line in display:
                bold = bool(configs[line.role]["bold"])
                size = drug_px if line.role == ROLE_DRUG else body_px
                fonts.append(self._make_font(size, bold))
            return fonts

        fonts = build_fonts(drug_size, body_size)
        heights = [QFontMetricsF(font).height() for font in fonts]

        total_height = sum(heights)
        if total_height > content.height() and total_height > 0:
            # 줄 수가 늘어 세로가 모자라면 두 그룹을 같은 비율로 줄인다.
            shrink = content.height() / total_height
            drug_size = max(1, int(drug_size * shrink))
            body_size = max(1, int(body_size * shrink))
            fonts = build_fonts(drug_size, body_size)
            heights = [QFontMetricsF(font).height() for font in fonts]
            total_height = sum(heights)

        gaps_count = max(1, len(display) - 1)
        line_gap = max(0.0, (content.height() - total_height) / gaps_count)

        layouts: List[LineLayout] = []
        y = content.top()
        for index, line in enumerate(display):
            font = fonts[index]
            metrics = QFontMetricsF(font)
            box_height = heights[index]

            width = 0.0
            squeeze = 1.0
            if line.text:
                width = metrics.horizontalAdvance(line.text)
                if width > content.width() and width > 0:
                    # 최소 크기로도 넘치는 예외적인 문자열은 가로로만 눌러 넣는다.
                    squeeze = content.width() / width

            baseline = y + metrics.ascent()
            drawn_width = width * squeeze
            x = content.left() + (content.width() - drawn_width) / 2.0

            layouts.append(
                LineLayout(
                    text=line.text,
                    font=font,
                    x=x,
                    baseline=baseline,
                    width=drawn_width,
                    squeeze=squeeze,
                    role=line.role,
                    box_top=y,
                    box_height=box_height,
                )
            )
            y += box_height
            if index < len(display) - 1:
                y += line_gap

        return layouts

    # ------------------------------------------------------------------
    def render(
        self,
        painter: QPainter,
        target: QRectF,
        data: LabelData,
        draw_background: bool = True,
        border_color: Optional[QColor] = None,
    ) -> None:
        """target(장치 픽셀 사각형) 안에 라벨을 그린다.

        target 의 크기는 라벨 물리 크기에 비례해야 한다 (mm -> px 변환 결과).
        """
        logical = self.geometry.logical_rect()
        if logical.width() <= 0 or logical.height() <= 0:
            return

        scale_x = target.width() / logical.width()
        scale_y = target.height() / logical.height()

        painter.save()
        try:
            painter.setRenderHint(QPainter.Antialiasing, True)
            painter.setRenderHint(QPainter.TextAntialiasing, True)
            painter.translate(target.left(), target.top())
            painter.scale(scale_x, scale_y)

            if draw_background:
                painter.fillRect(logical, QColor("white"))

            if border_color is not None:
                pen = QPen(border_color)
                pen.setWidthF(max(1.0, 1.0 / max(scale_x, 1e-6)))
                painter.setPen(pen)
                painter.drawRect(logical.adjusted(0.5, 0.5, -0.5, -0.5))

            painter.setPen(QPen(QColor("black")))
            for line in self.layout(data):
                if not line.text:
                    continue
                painter.save()
                painter.setFont(line.font)
                if abs(line.squeeze - 1.0) > 1e-6:
                    painter.translate(line.x, line.baseline)
                    painter.scale(line.squeeze, 1.0)
                    painter.drawText(0.0, 0.0, line.text)
                else:
                    painter.drawText(line.x, line.baseline, line.text)
                painter.restore()
        finally:
            painter.restore()

    # ------------------------------------------------------------------
    def target_rect_for_dpi(self, dpi: float, origin_x: float = 0.0, origin_y: float = 0.0) -> QRectF:
        """프린터 DPI 에 맞는 라벨 사각형 (오프셋 보정 포함)."""
        width = mm_to_px(self.geometry.width_mm, dpi)
        height = mm_to_px(self.geometry.height_mm, dpi)
        dx = mm_to_px(self.geometry.offset_x_mm, dpi)
        dy = mm_to_px(self.geometry.offset_y_mm, dpi)
        return QRectF(origin_x + dx, origin_y + dy, width, height)

    def preview_target_rect(self, widget_width: float, widget_height: float, padding: float = 8.0) -> QRectF:
        """위젯 크기에 맞춰 비율을 유지한 채 가운데 배치되는 사각형."""
        available_w = max(1.0, widget_width - padding * 2)
        available_h = max(1.0, widget_height - padding * 2)
        ratio = self.geometry.aspect_ratio
        width = available_w
        height = width / ratio if ratio > 0 else available_h
        if height > available_h:
            height = available_h
            width = height * ratio
        x = (widget_width - width) / 2.0
        y = (widget_height - height) / 2.0
        return QRectF(x, y, width, height)
