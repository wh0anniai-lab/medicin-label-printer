"""인쇄 설정 대화상자.

라벨 물리 크기(mm), 여백, 인쇄 위치 보정(offset), 매수, 하루 복용 횟수,
글꼴, 기본 프린터를 config/settings.json 에 저장한다.
"""

from __future__ import annotations

import logging

from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFormLayout,
    QGroupBox,
    QLabel,
    QMessageBox,
    QSpinBox,
    QVBoxLayout,
)

from ..services.print_service import available_printers
from ..services.settings_service import SettingsService

log = logging.getLogger(__name__)


def _mm_spin(value: float, maximum: float = 500.0) -> QDoubleSpinBox:
    spin = QDoubleSpinBox()
    spin.setRange(-maximum, maximum)
    spin.setDecimals(2)
    spin.setSingleStep(0.5)
    spin.setSuffix(" mm")
    spin.setValue(float(value))
    return spin


class PrintSettingsDialog(QDialog):
    def __init__(self, settings: SettingsService, parent=None) -> None:
        super().__init__(parent)
        self.settings = settings
        self.setWindowTitle("인쇄 설정")
        self.setMinimumWidth(420)

        layout = QVBoxLayout(self)

        # --- 라벨 크기 -----------------------------------------------------
        size_box = QGroupBox("라벨 크기")
        size_form = QFormLayout(size_box)
        self.width_spin = _mm_spin(settings.get_float("label_width_mm", 45.0))
        self.width_spin.setRange(5.0, 500.0)
        self.height_spin = _mm_spin(settings.get_float("label_height_mm", 34.0))
        self.height_spin.setRange(5.0, 500.0)
        size_form.addRow("가로", self.width_spin)
        size_form.addRow("세로", self.height_spin)
        layout.addWidget(size_box)

        # --- 여백 ---------------------------------------------------------
        margin_box = QGroupBox("여백")
        margin_form = QFormLayout(margin_box)
        self.margin_top = _mm_spin(settings.get_float("margin_top_mm", 2.0), 100)
        self.margin_right = _mm_spin(settings.get_float("margin_right_mm", 2.0), 100)
        self.margin_bottom = _mm_spin(settings.get_float("margin_bottom_mm", 2.0), 100)
        self.margin_left = _mm_spin(settings.get_float("margin_left_mm", 2.0), 100)
        margin_form.addRow("위", self.margin_top)
        margin_form.addRow("오른쪽", self.margin_right)
        margin_form.addRow("아래", self.margin_bottom)
        margin_form.addRow("왼쪽", self.margin_left)
        layout.addWidget(margin_box)

        # --- 인쇄 위치 보정 -------------------------------------------------
        offset_box = QGroupBox("인쇄 위치 보정")
        offset_form = QFormLayout(offset_box)
        self.offset_x = _mm_spin(settings.get_float("offset_x_mm", 0.0), 100)
        self.offset_y = _mm_spin(settings.get_float("offset_y_mm", 0.0), 100)
        offset_form.addRow("가로(+오른쪽)", self.offset_x)
        offset_form.addRow("세로(+아래쪽)", self.offset_y)
        offset_form.addRow(QLabel("실제 출력물이 밀려 나오면 이 값으로 보정합니다."))
        layout.addWidget(offset_box)

        # --- 인쇄 옵션 -----------------------------------------------------
        print_box = QGroupBox("인쇄 옵션")
        print_form = QFormLayout(print_box)

        self.copies_spin = QSpinBox()
        self.copies_spin.setRange(1, 999)
        self.copies_spin.setValue(max(1, settings.get_int("copies", 1)))
        print_form.addRow("기본 매수", self.copies_spin)

        # v0.2: 1일 복용 횟수는 선택된 용법의 용법코드에서 결정되므로 설정 항목이 아니다.

        self.wrap_spin = QSpinBox()
        self.wrap_spin.setRange(1, 40)
        self.wrap_spin.setValue(max(1, settings.get_int("drug_name_wrap_length", 11)))
        self.wrap_spin.setSuffix(" 글자")
        self.wrap_spin.setToolTip(
            "'정 ' 앞의 약품명이 이 글자 수 이상이면 뒤쪽 용량을 다음 줄로 내립니다."
        )
        print_form.addRow("약품명 줄바꿈 기준", self.wrap_spin)

        self.printer_combo = QComboBox()
        self.printer_combo.addItem("(인쇄할 때 선택)", "")
        for name in available_printers():
            self.printer_combo.addItem(name, name)
        current_printer = str(settings.get("printer_name", "") or "")
        index = self.printer_combo.findData(current_printer)
        self.printer_combo.setCurrentIndex(index if index >= 0 else 0)
        print_form.addRow("기본 프린터", self.printer_combo)

        self.custom_page = QCheckBox("라벨 크기를 사용자 정의 용지로 지정")
        self.custom_page.setChecked(bool(settings.get("use_custom_page_size", True)))
        print_form.addRow(self.custom_page)

        self.font_combo = QComboBox()
        self.font_combo.setEditable(True)
        for name in settings.font_candidates():
            self.font_combo.addItem(name)
        self.font_combo.setCurrentText(str(settings.get("font_family", "")))
        print_form.addRow("글꼴", self.font_combo)

        layout.addWidget(print_box)

        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Save).setText("저장")
        buttons.button(QDialogButtonBox.Cancel).setText("취소")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    # ------------------------------------------------------------------
    def accept(self) -> None:
        values = {
            "label_width_mm": self.width_spin.value(),
            "label_height_mm": self.height_spin.value(),
            "margin_top_mm": self.margin_top.value(),
            "margin_right_mm": self.margin_right.value(),
            "margin_bottom_mm": self.margin_bottom.value(),
            "margin_left_mm": self.margin_left.value(),
            "offset_x_mm": self.offset_x.value(),
            "offset_y_mm": self.offset_y.value(),
            "copies": self.copies_spin.value(),
            "drug_name_wrap_length": self.wrap_spin.value(),
            "printer_name": self.printer_combo.currentData() or "",
            "use_custom_page_size": self.custom_page.isChecked(),
            "font_family": self.font_combo.currentText().strip(),
        }
        horizontal = values["margin_left_mm"] + values["margin_right_mm"]
        vertical = values["margin_top_mm"] + values["margin_bottom_mm"]
        if horizontal >= values["label_width_mm"] or vertical >= values["label_height_mm"]:
            QMessageBox.warning(
                self,
                "설정 확인",
                "여백이 라벨 크기보다 큽니다.\n여백을 줄이거나 라벨 크기를 늘려 주세요.",
            )
            return

        self.settings.update(values)
        if not self.settings.save():
            QMessageBox.warning(
                self,
                "저장 실패",
                "설정을 저장하지 못했습니다.\nconfig 폴더의 쓰기 권한을 확인해 주세요.",
            )
            return
        log.info("인쇄 설정 저장됨")
        super().accept()
