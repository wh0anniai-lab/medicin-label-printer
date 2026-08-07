"""라벨 미리보기 위젯.

인쇄와 동일한 LabelRenderer 를 사용하므로,
화면 크기가 줄어도 각 줄의 상대적 크기와 위치는 그대로 유지된다.
"""

from __future__ import annotations

from PySide6.QtCore import QRectF, QSize, Qt
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QSizePolicy, QWidget

from ..models.label_data import LabelData
from ..render.label_renderer import LabelRenderer


class LabelPreview(QWidget):
    def __init__(self, renderer: LabelRenderer, parent=None) -> None:
        super().__init__(parent)
        self.renderer = renderer
        self._data = LabelData()
        self.setMinimumSize(QSize(280, 180))
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setStyleSheet("background: #f2f3f5;")

    # ------------------------------------------------------------------
    def set_data(self, data: LabelData) -> None:
        self._data = data
        self.update()

    def data(self) -> LabelData:
        return self._data

    def refresh_geometry(self) -> None:
        """설정(라벨 크기 등)이 바뀐 뒤 호출."""
        self.renderer.refresh()
        self.update()

    # ------------------------------------------------------------------
    def paintEvent(self, event) -> None:  # noqa: N802 (Qt 명명 규칙)
        painter = QPainter(self)
        try:
            painter.fillRect(self.rect(), QColor("#f2f3f5"))
            target = self.renderer.preview_target_rect(float(self.width()), float(self.height()))
            self._draw_shadow(painter, target)
            border = QColor("#b8bcc4") if self.renderer.settings.get("preview_border", True) else None
            self.renderer.render(painter, target, self._data, draw_background=True, border_color=border)
        finally:
            painter.end()

    @staticmethod
    def _draw_shadow(painter: QPainter, target: QRectF) -> None:
        shadow = QColor(0, 0, 0, 24)
        painter.fillRect(target.adjusted(3, 3, 3, 3), shadow)
