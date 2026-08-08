"""1일 복용 횟수 입력 대화상자 (v0.2 §17~18).

용법코드의 첫 문자가 숫자가 아니어서 1일 복용 횟수를 자동으로 결정할 수 없을 때
사용자에게 직접 입력받는다. 취소하면 임의의 기본값을 적용하지 않는다.
"""

from __future__ import annotations

from typing import Optional

from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLabel,
    QSpinBox,
    QVBoxLayout,
)

TITLE = "1일 복용 횟수"
MESSAGE = "1일 복용 횟수를 입력해주세요"


class DoseCountDialog(QDialog):
    def __init__(self, usage_code: str = "", usage_name: str = "", parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle(TITLE)
        self.setMinimumWidth(360)

        layout = QVBoxLayout(self)

        message = QLabel(MESSAGE)
        message.setStyleSheet("font-size: 14px; font-weight: bold;")
        layout.addWidget(message)

        if usage_name or usage_code:
            detail = QLabel(
                "선택한 용법: {}{}".format(
                    usage_name or "-", "  [{}]".format(usage_code) if usage_code else ""
                )
            )
            detail.setWordWrap(True)
            detail.setStyleSheet("color:#555;")
            layout.addWidget(detail)

        hint = QLabel("이 용법의 용법코드로는 하루에 몇 번 복용하는지 알 수 없습니다.")
        hint.setWordWrap(True)
        hint.setStyleSheet("color:#777;")
        layout.addWidget(hint)

        form = QFormLayout()
        self.count_spin = QSpinBox()
        self.count_spin.setRange(1, 24)
        self.count_spin.setValue(1)
        self.count_spin.setSuffix(" 회")
        self.count_spin.selectAll()
        form.addRow("하루 복용 횟수", self.count_spin)
        layout.addLayout(form)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Ok).setText("확인")
        buttons.button(QDialogButtonBox.Cancel).setText("취소")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

        self.count_spin.setFocus()

    def value(self) -> int:
        return int(self.count_spin.value())


def ask_daily_dose_count(
    usage_code: str = "", usage_name: str = "", parent=None
) -> Optional[int]:
    """양의 정수를 돌려준다. 사용자가 취소하면 None (기본값을 적용하지 않는다)."""
    dialog = DoseCountDialog(usage_code=usage_code, usage_name=usage_name, parent=parent)
    if dialog.exec() != QDialog.Accepted:
        return None
    value = dialog.value()
    return value if value > 0 else None
