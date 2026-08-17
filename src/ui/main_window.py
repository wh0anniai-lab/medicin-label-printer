"""메인 창: 입력 -> 미리보기 -> 인쇄."""

from __future__ import annotations

import logging
import os
import subprocess
import sys
from pathlib import Path
from typing import Optional

from PySide6.QtCore import QEvent, QRegularExpression, Qt
from PySide6.QtGui import QAction, QIntValidator, QKeySequence, QRegularExpressionValidator
from PySide6.QtWidgets import (
    QFormLayout,
    QFrame,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from .. import paths
from ..models.label_data import DOSE_UNIT,DOSE_UNIT_TOTAL, LabelData, validate
from ..render.label_renderer import LabelRenderer
from ..services.data_store import DataStore
from ..services.excel_loader import find_excel_files
from ..services.print_service import PrintService
from ..services.settings_service import SettingsService
from ..utils.number_utils import format_number
from ..utils.text_utils import collapse_spaces
from .autocomplete_widget import AutoCompleteLineEdit
from .dose_count_dialog import ask_daily_dose_count
from .label_preview import LabelPreview
from .print_settings_dialog import PrintSettingsDialog

log = logging.getLogger(__name__)

#: v0.2 §12 — 1회 복용량은 숫자(정수/소수)만 허용한다.
DOSE_PATTERN = r"^\d{0,6}(\.\d{0,3})?$"

APP_TITLE = "통조제 라벨 출력"


class MainWindow(QMainWindow):
    def __init__(self, settings: SettingsService, store: DataStore) -> None:
        super().__init__()
        self.settings = settings
        self.store = store
        self.renderer = LabelRenderer(settings)
        self.print_service = PrintService(settings, self.renderer)

        #: v0.2 §35 — 선택된 용법의 용법코드에서 결정된다. None 이면 미확정.
        self.daily_dose_count: Optional[int] = None

        self.setWindowTitle(APP_TITLE)
        self.resize(940, 720)
        self.setMinimumSize(760, 620)

        self._build_ui()
        self._build_shortcuts()
        self.reload_data(ask_when_multiple=True)
        self._update_preview()

    # ==================================================================
    # UI 구성
    # ==================================================================
    def _build_ui(self) -> None:
        central = QWidget()
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(16, 12, 16, 12)
        root.setSpacing(10)

        root.addWidget(self._build_header())
        root.addWidget(self._build_form())
        root.addWidget(self._build_calc_box())

        preview_box = QGroupBox("라벨 미리보기")
        preview_layout = QVBoxLayout(preview_box)
        self.preview = LabelPreview(self.renderer)
        preview_layout.addWidget(self.preview)
        root.addWidget(preview_box, 1)

        self.message_label = QLabel("")
        self.message_label.setWordWrap(True)
        self.message_label.setStyleSheet("color: #b3261e;")
        root.addWidget(self.message_label)

        root.addLayout(self._build_buttons())

        # 자동완성 후보 목록은 레이아웃이 아니라 중앙 위젯 위에 겹쳐 그린다 (v0.2.1).
        # 두 입력창 모두 같은 컴포넌트를 쓰므로 별도 처리가 필요 없다.
        for edit in (self.drug_edit, self.usage_edit):
            edit.attach_overlay(central)

        # Tab 순서 (v0.2 §2): 약품 -> 용법 -> 1회 복용량 -> 총 복용 일수 -> 인쇄
        # (모든 위젯이 같은 창에 붙은 뒤에 지정해야 한다)
        for first, second in (
            (self.drug_edit, self.usage_edit),
            (self.usage_edit, self.dose_edit),
            (self.dose_edit, self.days_edit),
            (self.days_edit, self.print_button),
        ):
            self.setTabOrder(first, second)
        # 입력 폼(QGroupBox) 과 버튼 영역은 부모가 달라 setTabOrder 만으로는
        # '총 복용 일수 -> 인쇄' 이동이 보장되지 않는다. 마지막 칸만 직접 처리한다.
        self.days_edit.installEventFilter(self)
        self.drug_edit.setFocus()

    def _build_header(self) -> QWidget:
        frame = QFrame()
        frame.setFrameShape(QFrame.NoFrame)
        layout = QVBoxLayout(frame)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(2)

        title = QLabel(APP_TITLE)
        title.setStyleSheet("font-size: 20px; font-weight: bold;")
        layout.addWidget(title)

        self.status_label = QLabel("데이터를 불러오는 중입니다...")
        self.status_label.setWordWrap(True)
        self.status_label.setStyleSheet("color: #444;")
        layout.addWidget(self.status_label)
        return frame

    def _build_form(self) -> QWidget:
        """입력 순서 (v0.2 §2): Drug -> Usage -> Dose -> Days.

        각 검색 입력창 바로 아래에 후보 목록이 표시된다 (v0.2 §4).
        후보 목록은 팝업 윈도우가 아니라 일반 자식 위젯이라
        표시되어도 입력창의 키보드 포커스를 가져가지 않는다 (v0.2 §5).
        목록 자체는 레이아웃에 넣지 않고 오버레이로 띄운다 (v0.2.1)
        — 아래쪽 입력창을 밀어내지 않고 그 위에 그려지도록 하기 위해서다.
        """
        box = QGroupBox("입력")
        form = QGridLayout(box)
        form.setHorizontalSpacing(10)
        form.setVerticalSpacing(6)

        max_results = self.settings.get_int("autocomplete_max_results", 200)
        visible_rows = self.settings.get_int("autocomplete_popup_rows", 8)

        # 1) 약품 (Drug Input)
        self.drug_edit = AutoCompleteLineEdit(max_results=max_results, visible_rows=visible_rows)
        self.drug_edit.setPlaceholderText("약품 한글명 또는 약품코드로 검색 (예: 시럽, 7PAX)")
        self.drug_state = QLabel("미선택")
        self.drug_edit.itemSelected.connect(self._on_drug_selected)
        self.drug_edit.selectionCleared.connect(self._on_drug_cleared)
        self.drug_edit.returnPressed.connect(self._on_drug_return)
        form.addWidget(QLabel("약품"), 0, 0)
        form.addWidget(self.drug_edit, 0, 1)
        form.addWidget(self.drug_state, 0, 2)

        # 2) 용법 (Usage Input)
        self.usage_edit = AutoCompleteLineEdit(max_results=max_results, visible_rows=visible_rows)
        self.usage_edit.setPlaceholderText("용법명 또는 용법코드로 검색 (예: 직후, 1BI)")
        self.usage_state = QLabel("미선택")
        self.usage_edit.itemSelected.connect(self._on_usage_selected)
        self.usage_edit.selectionCleared.connect(self._on_usage_cleared)
        self.usage_edit.returnPressed.connect(self._on_usage_return)
        form.addWidget(QLabel("용법"), 1, 0)
        form.addWidget(self.usage_edit, 1, 1)
        form.addWidget(self.usage_state, 1, 2)

        # 3) 1회 복용량 (Dose Input) — v0.2 §12: 숫자만 허용
        self.dose_edit = QLineEdit()
        self.dose_edit.setPlaceholderText("숫자만 입력 (예: 1, 2, 0.5)")
        self.dose_edit.setValidator(
            QRegularExpressionValidator(QRegularExpression(DOSE_PATTERN), self.dose_edit)
        )
        self.dose_edit.textChanged.connect(self._update_preview)
        self.dose_edit.returnPressed.connect(lambda: self.days_edit.setFocus())
        form.addWidget(QLabel("1회 복용량"), 2, 0)
        form.addWidget(self.dose_edit, 2, 1)
        self.dose_hint = QLabel("정")
        self.dose_hint.setStyleSheet("color:#777;")
        form.addWidget(self.dose_hint, 2, 2)

        # 4) 총 복용 일수 (Days Input)
        # 입력창을 별도 컨테이너로 감싸지 않는다 — 감싸면 Tab 순서 지정이 적용되지 않는다.
        self.days_edit = QLineEdit()
        self.days_edit.setPlaceholderText("예: 35")
        self.days_edit.setValidator(QIntValidator(1, 99999, self.days_edit))
        self.days_edit.textChanged.connect(self._update_preview)
        self.days_edit.returnPressed.connect(self.on_print)
        form.addWidget(QLabel("총 복용 일수"), 3, 0)
        form.addWidget(self.days_edit, 3, 1)
        self.days_unit_label = QLabel("일")
        self.days_unit_label.setStyleSheet("color:#777;")
        form.addWidget(self.days_unit_label, 3, 2)

        form.setColumnStretch(1, 1)

        for label in (self.usage_state, self.drug_state):
            label.setMinimumWidth(160)
            label.setStyleSheet("color:#b3261e;")

        return box

    def _on_drug_return(self) -> None:
        """후보를 고르지 않은 채 Enter → 다음 입력창(용법)으로 이동."""
        self.usage_edit.setFocus()

    def _on_usage_return(self) -> None:
        self.dose_edit.setFocus()

    def _build_calc_box(self) -> QWidget:
        box = QGroupBox("계산 정보")
        layout = QFormLayout(box)
        self.daily_label = QLabel("")
        self.total_label = QLabel("-")
        self.total_label.setStyleSheet("font-weight: bold; font-size: 15px;")
        layout.addRow("1일 복용 횟수", self.daily_label)
        layout.addRow("계산된 총수량", self.total_label)
        return box

    def _build_buttons(self) -> QHBoxLayout:
        layout = QHBoxLayout()
        self.print_button = QPushButton("인쇄 (Ctrl+P)")
        self.print_button.setMinimumHeight(38)
        self.print_button.clicked.connect(self.on_print)

        self.clear_button = QPushButton("입력 초기화 (Ctrl+L)")
        self.clear_button.clicked.connect(self.on_clear)

        self.reload_button = QPushButton("데이터 새로고침 (Ctrl+R)")
        self.reload_button.clicked.connect(lambda: self.reload_data(ask_when_multiple=True, notify=True))

        self.settings_button = QPushButton("인쇄 설정")
        self.settings_button.clicked.connect(self.on_print_settings)

        self.folder_button = QPushButton("data 폴더 열기")
        self.folder_button.clicked.connect(self.on_open_data_folder)

        layout.addWidget(self.print_button, 2)
        layout.addWidget(self.clear_button, 1)
        layout.addWidget(self.reload_button, 1)
        layout.addWidget(self.settings_button, 1)
        layout.addWidget(self.folder_button, 1)
        return layout

    def _build_shortcuts(self) -> None:
        def add(sequence: str, slot) -> None:
            action = QAction(self)
            action.setShortcut(QKeySequence(sequence))
            action.triggered.connect(slot)
            self.addAction(action)

        add("Ctrl+P", self.on_print)
        add("Ctrl+R", lambda: self.reload_data(ask_when_multiple=True, notify=True))
        add("Ctrl+L", self.on_clear)

    # ==================================================================
    # 데이터
    # ==================================================================
    def reload_data(self, ask_when_multiple: bool = False, notify: bool = False) -> None:
        if ask_when_multiple:
            self.store.usage_file_override = self._choose_file(
                self.store.usage_folder, self.store.usage_file_override, "용법"
            )
            self.store.drug_file_override = self._choose_file(
                self.store.drugs_folder, self.store.drug_file_override, "약품"
            )

        status = self.store.reload()
        self.usage_edit.set_index(self.store.usage_index)
        self.drug_edit.set_index(self.store.drug_index)
        self.usage_edit.reset()
        self.drug_edit.reset()
        self.daily_dose_count = None

        self.status_label.setText(status.summary())
        self.status_label.setStyleSheet("color: #b3261e;" if status.errors else "color: #2e7d32;")

        if status.errors:
            text = "\n".join(status.errors)
            text += "\n\n엑셀 파일을 data/usage, data/drugs 폴더에 넣은 뒤 '데이터 새로고침' 을 눌러 주세요."
            QMessageBox.warning(self, "데이터를 불러오지 못했습니다", text)
        elif notify:
            QMessageBox.information(
                self,
                "데이터 새로고침 완료",
                "용법 {}건 ({} / 시트 {})\n약품 {}건 ({} / 시트 {})\n갱신 시각: {}".format(
                    status.usage_count,
                    status.usage_file,
                    status.usage_sheet,
                    status.drug_count,
                    status.drug_file,
                    status.drug_sheet,
                    status.loaded_at.strftime("%Y-%m-%d %H:%M:%S") if status.loaded_at else "-",
                ),
            )
        self._update_preview()

    def _choose_file(self, folder: Path, current: Optional[Path], label: str) -> Optional[Path]:
        """폴더에 xlsx 가 여러 개면 사용자에게 고르게 한다."""
        files = find_excel_files(folder)
        if len(files) <= 1:
            return None
        names = [path.name for path in files]
        current_index = 0
        if current is not None and current.name in names:
            current_index = names.index(current.name)
        name, ok = QInputDialog.getItem(
            self,
            "{} 파일 선택".format(label),
            "'{}' 폴더에 엑셀 파일이 여러 개 있습니다.\n사용할 파일을 선택해 주세요.".format(folder.name),
            names,
            current_index,
            False,
        )
        if not ok:
            return current if current else files[0]
        return folder / name

    # ==================================================================
    # 선택 상태
    # ==================================================================
    def _on_usage_selected(self, item) -> None:
        """용법이 선택되면 용법코드로 1일 복용 횟수를 다시 결정한다 (v0.2 §19)."""
        self.usage_state.setText("선택됨 [{}]".format(item.usage_code))
        self.usage_state.setStyleSheet("color:#2e7d32;")

        # 1) 기존 값 초기화
        self.daily_dose_count = None
        # 2) 새 용법코드 분석
        auto = item.auto_daily_dose_count
        if auto is not None:
            # 3) 첫 문자가 숫자 -> 자동 설정
            self.daily_dose_count = auto
            log.info("1일 복용 횟수 자동 결정: code=%s -> %d", item.usage_code, auto)
        else:
            # 4) 숫자가 아님 -> 사용자에게 입력 요청
            log.info("1일 복용 횟수 자동 결정 불가: code=%s", item.usage_code)
            entered = ask_daily_dose_count(
                usage_code=item.usage_code, usage_name=item.usage_name, parent=self
            )
            if entered is None:
                # 취소: 임의의 기본값을 넣지 않는다 (v0.2 §18)
                log.info("1일 복용 횟수 입력 취소 (미확정 유지)")
            else:
                self.daily_dose_count = entered
                log.info("1일 복용 횟수 사용자 입력: %d", entered)

        self._update_preview()

    def _on_usage_cleared(self) -> None:
        """용법 선택이 풀리면 1일 복용 횟수도 함께 해제한다 (v0.2 §36)."""
        self.usage_state.setText("미선택")
        self.usage_state.setStyleSheet("color:#b3261e;")
        self.daily_dose_count = None
        self._update_preview()

    def _on_drug_selected(self, item) -> None:
        self.drug_state.setText("선택됨 [{}]".format(item.drug_code))
        self.drug_state.setStyleSheet("color:#2e7d32;")
        self._update_preview()

    def _on_drug_cleared(self) -> None:
        self.drug_state.setText("미선택")
        self.drug_state.setStyleSheet("color:#b3261e;")
        self._update_preview()

    def ask_daily_dose_count_again(self) -> None:
        """미확정 상태에서 사용자가 다시 입력하고 싶을 때 사용."""
        usage = self.usage_edit.selected_item
        if usage is None:
            return
        entered = ask_daily_dose_count(
            usage_code=usage.usage_code, usage_name=usage.usage_name, parent=self
        )
        if entered is not None:
            self.daily_dose_count = entered
            self._update_preview()

    # ==================================================================
    # 미리보기 / 검증
    # ==================================================================
    def current_label_data(self) -> LabelData:
        usage = self.usage_edit.selected_item
        drug = self.drug_edit.selected_item
        return LabelData(
            drug_name=drug.drug_name if drug else "",
            usage_name=usage.label_text if usage else "",
            dose=collapse_spaces(self.dose_edit.text()),
            days=collapse_spaces(self.days_edit.text()),
            daily_dose_count=self.daily_dose_count,
            drug_wrap_length=self.settings.get_int("drug_name_wrap_length", 11),
        )

    def _update_preview(self) -> None:
        if self.daily_dose_count is None:
            if self.usage_edit.has_selection():
                self.daily_label.setText("미확정 — 1일 복용 횟수를 입력해 주세요")
                self.daily_label.setStyleSheet("color:#b3261e;")
            else:
                self.daily_label.setText("-")
                self.daily_label.setStyleSheet("color:#777;")
        else:
            self.daily_label.setText("{}회".format(self.daily_dose_count))
            self.daily_label.setStyleSheet("color:#2e7d32;")

        data = self.current_label_data()
        self.preview.set_data(data)

        total = data.total_quantity()
        if total is None:
            self.total_label.setText("-")
        else:
            self.total_label.setText(
                "{}일 x {}회 x {} = {}{}".format(
                    data.days,
                    self.daily_dose_count,
                    format_number(data.dose),
                    data.total_quantity_text(),
                    DOSE_UNIT_TOTAL,
                )
            )

        errors = self._validate(data)
        self.print_button.setEnabled(not errors)
        self.message_label.setText("· " + "\n· ".join(errors) if errors else "")

    def _validate(self, data: LabelData):
        return validate(
            drug_selected=self.drug_edit.has_selection(),
            usage_selected=self.usage_edit.has_selection(),
            dose_text=self.dose_edit.text(),
            days_text=self.days_edit.text(),
            data=data,
            data_loaded=self.store.status.ok,
        )

    # ==================================================================
    # 동작
    # ==================================================================
    def on_print(self) -> None:
        data = self.current_label_data()
        errors = self._validate(data)
        if errors:
            QMessageBox.warning(self, "입력을 확인해 주세요", "· " + "\n· ".join(errors))
            return
        try:
            result = self.print_service.print_label(data, parent=self)
        except Exception as exc:
            log.exception("인쇄 처리 중 예외")
            QMessageBox.critical(
                self,
                "인쇄 오류",
                "인쇄 중 문제가 발생했습니다.\n자세한 내용은 logs/app.log 를 확인해 주세요.\n({})".format(exc),
            )
            return

        if result.cancelled:
            self.statusBar().showMessage("인쇄를 취소했습니다.", 4000)
            return
        if result.ok:
            self.statusBar().showMessage(result.message.replace("\n", " "), 6000)
            if "[주의]" in result.message:
                QMessageBox.information(self, "인쇄 완료", result.message)
        else:
            QMessageBox.critical(self, "인쇄할 수 없습니다", result.message)

    def on_clear(self) -> None:
        self.drug_edit.reset()
        self.usage_edit.reset()
        self.dose_edit.clear()
        self.days_edit.clear()
        self.daily_dose_count = None
        self.drug_edit.setFocus()
        self._update_preview()

    def on_print_settings(self) -> None:
        dialog = PrintSettingsDialog(self.settings, self)
        if dialog.exec() == PrintSettingsDialog.Accepted:
            self.renderer.refresh()
            self.preview.refresh_geometry()
            self._update_preview()
            self.statusBar().showMessage("인쇄 설정을 저장했습니다.", 4000)

    def on_open_data_folder(self) -> None:
        folder = paths.data_dir()
        folder.mkdir(parents=True, exist_ok=True)
        try:
            if sys.platform.startswith("win"):
                os.startfile(str(folder))  # noqa: S606  (Windows 전용 API)
            elif sys.platform == "darwin":
                subprocess.Popen(["open", str(folder)])
            else:
                subprocess.Popen(["xdg-open", str(folder)])
        except Exception:
            log.exception("폴더 열기 실패")
            QMessageBox.information(self, "폴더 위치", str(folder))

    # ==================================================================
    def eventFilter(self, watched, event) -> bool:  # noqa: N802
        """총 복용 일수에서 Tab 을 누르면 인쇄 버튼으로 이동한다 (v0.2 §2)."""
        if watched is self.days_edit and event.type() == QEvent.KeyPress:
            if (
                event.key() == Qt.Key_Tab
                and event.modifiers() == Qt.NoModifier
                and self.print_button.isEnabled()  # 비활성 버튼은 포커스를 받을 수 없다
            ):
                self.print_button.setFocus(Qt.TabFocusReason)
                return True
            if event.key() == Qt.Key_Backtab:
                self.dose_edit.setFocus(Qt.BacktabFocusReason)
                return True
        return super().eventFilter(watched, event)

    def keyPressEvent(self, event) -> None:  # noqa: N802
        if event.key() == Qt.Key_Escape:
            self.drug_edit.hide_list()
            self.usage_edit.hide_list()
            event.accept()
            return
        super().keyPressEvent(event)

    def closeEvent(self, event) -> None:  # noqa: N802
        log.info("프로그램 종료")
        super().closeEvent(event)
