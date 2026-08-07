"""메인 창 통합 테스트 (offscreen Qt).

자동완성 -> 선택 -> 계산 -> 미리보기 -> 인쇄 버튼 활성화까지를 확인한다.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

pytest.importorskip("PySide6")

from openpyxl import Workbook  # noqa: E402
from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from src.services.data_store import DataStore  # noqa: E402
from src.services.settings_service import SettingsService  # noqa: E402
from src.ui.main_window import MainWindow  # noqa: E402

USAGE_ROWS = [
    ["용법종류", "용법코드", "용법명"],
    ["내복약용법", "1BA", "아침 식전 30분 복용"],
    ["내복약용법", "1BI", "아침 식사 직후 복용"],
    ["내복약용법", "3I", "매 식사 직후 복용"],
    ["내복약용법", "PRN", "필요시 복용"],
]

DRUG_ROWS = [
    ["약품코드", "한글명"],
    ["XTSE", "세머원정 800mg"],
    ["7PAX", "팍스로비드정(3정/set)"],
    ["100BT", "시럽병 100ml"],
]


@pytest.fixture(scope="session")
def qt_app():
    app = QApplication.instance() or QApplication([])
    yield app


def _write(path: Path, sheet: str, rows) -> None:
    workbook = Workbook()
    sheet_obj = workbook.active
    sheet_obj.title = sheet
    for row in rows:
        sheet_obj.append(list(row))
    workbook.save(str(path))


@pytest.fixture()
def window(qt_app, tmp_path):
    usage_dir = tmp_path / "data" / "usage"
    drugs_dir = tmp_path / "data" / "drugs"
    usage_dir.mkdir(parents=True)
    drugs_dir.mkdir(parents=True)
    _write(usage_dir / "용법.xlsx", "용법리스트", USAGE_ROWS)
    _write(drugs_dir / "약품.xlsx", "see", DRUG_ROWS)

    settings = SettingsService(tmp_path / "config" / "settings.json")
    store = DataStore(usage_dir, drugs_dir)
    win = MainWindow(settings, store)
    yield win
    win.close()


def type_query(edit, text: str) -> None:
    """사용자가 직접 입력한 것과 같은 상태를 만든다."""
    edit.setText(text)
    edit.textEdited.emit(text)
    QTest.qWait(120)
    QApplication.processEvents()


def pick_first(edit) -> None:
    QTest.keyClick(edit, Qt.Key_Down)
    QTest.keyClick(edit, Qt.Key_Return)
    QApplication.processEvents()


# ---------------------------------------------------------------------------
def test_data_loaded_on_startup(window):
    assert window.store.status.ok
    assert window.store.status.usage_count == 4
    assert window.store.status.drug_count == 3
    assert "용법 4건" in window.status_label.text()
    assert "약품 3건" in window.status_label.text()


def test_middle_string_autocomplete(window):
    type_query(window.usage_edit, "직후")
    assert window.usage_edit.popup_visible()
    texts = [window.usage_edit._popup.item(i).text() for i in range(window.usage_edit._popup.count())]
    assert any("아침 식사 직후" in t for t in texts)
    assert any("매 식사 직후" in t for t in texts)
    assert not any("필요시" in t for t in texts)


def test_single_candidate_is_not_auto_selected(window):
    type_query(window.usage_edit, "필요시")
    assert window.usage_edit._popup.count() == 1
    assert window.usage_edit.has_selection() is False


def test_escape_closes_popup(window):
    type_query(window.drug_edit, "정")
    assert window.drug_edit.popup_visible()
    QTest.keyClick(window.drug_edit, Qt.Key_Escape)
    assert window.drug_edit.popup_visible() is False


def test_code_search_and_enter_selects(window):
    type_query(window.usage_edit, "1bi")
    pick_first(window.usage_edit)
    assert window.usage_edit.has_selection()
    assert window.usage_edit.selected_item.usage_code == "1BI"
    assert "선택됨" in window.usage_state.text()


def test_full_flow_produces_reference_label(window):
    type_query(window.usage_edit, "매 식사 직후")
    pick_first(window.usage_edit)
    type_query(window.drug_edit, "세머")
    pick_first(window.drug_edit)
    window.dose_edit.setText("2정")
    window.days_edit.setText("35")
    QApplication.processEvents()

    assert window.current_label_data().lines() == [
        "세머원정 800mg",
        "매 식사 직후",
        "2정씩 복용",
        "-210정-",
    ]
    assert window.print_button.isEnabled()
    assert window.message_label.text() == ""
    assert "210정" in window.total_label.text()


def test_preview_updates_immediately(window):
    window.dose_edit.setText("15ml")
    QApplication.processEvents()
    assert window.preview.data().dose_unit == "ml"
    window.days_edit.setText("35")
    QApplication.processEvents()
    assert window.preview.data().days == "35"


def test_editing_after_selection_clears_it(window):
    type_query(window.drug_edit, "세머")
    pick_first(window.drug_edit)
    assert window.drug_edit.has_selection()
    type_query(window.drug_edit, "세머원정 800mg2")
    assert window.drug_edit.has_selection() is False
    assert "미선택" in window.drug_state.text()


def test_print_blocked_without_selection(window):
    window.dose_edit.setText("2정")
    window.days_edit.setText("35")
    QApplication.processEvents()
    assert window.print_button.isEnabled() is False
    assert "용법" in window.message_label.text()


@pytest.mark.parametrize("days", ["", "0"])
def test_print_blocked_for_invalid_days(window, days):
    type_query(window.usage_edit, "매 식사 직후")
    pick_first(window.usage_edit)
    type_query(window.drug_edit, "세머")
    pick_first(window.drug_edit)
    window.dose_edit.setText("2정")
    window.days_edit.setText(days)
    QApplication.processEvents()
    assert window.print_button.isEnabled() is False


def test_dose_validator_rejects_symbols(window):
    window.dose_edit.setText("")
    QTest.keyClicks(window.dose_edit, "2@#")
    assert window.dose_edit.text() == "2"


def test_days_validator_rejects_letters(window):
    window.days_edit.setText("")
    QTest.keyClicks(window.days_edit, "3a5")
    assert window.days_edit.text() == "35"


def test_clear_resets_everything(window):
    type_query(window.usage_edit, "매 식사 직후")
    pick_first(window.usage_edit)
    window.dose_edit.setText("2정")
    window.days_edit.setText("35")
    window.on_clear()
    QApplication.processEvents()
    assert window.usage_edit.text() == ""
    assert window.usage_edit.has_selection() is False
    assert window.dose_edit.text() == ""
    assert window.days_edit.text() == ""
    assert window.print_button.isEnabled() is False


def test_reload_picks_up_replaced_excel(window, tmp_path):
    usage_dir = tmp_path / "data" / "usage"
    for old in usage_dir.glob("*.xlsx"):
        old.unlink()
    _write(
        usage_dir / "새이름_2026.xlsx",
        "다른시트",
        [["용법코드", "용법명"], ["ZZ", "취침 전 복용"]],
    )
    window.reload_data()
    assert window.store.status.usage_count == 1
    assert window.store.status.usage_file == "새이름_2026.xlsx"
    type_query(window.usage_edit, "취침")
    pick_first(window.usage_edit)
    assert window.usage_edit.selected_item.label_text == "취침 전"


def test_missing_excel_does_not_crash(qt_app, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QMessageBox

    monkeypatch.setattr(QMessageBox, "warning", lambda *args, **kwargs: None)
    usage_dir = tmp_path / "u"
    drugs_dir = tmp_path / "d"
    usage_dir.mkdir()
    drugs_dir.mkdir()
    settings = SettingsService(tmp_path / "settings.json")
    win = MainWindow(settings, DataStore(usage_dir, drugs_dir))
    try:
        assert win.store.status.ok is False
        assert win.print_button.isEnabled() is False
        assert "엑셀 파일" in win.status_label.text()
    finally:
        win.close()


def test_daily_dose_count_setting_applies(window):
    window.settings.update({"daily_dose_count": 2})
    type_query(window.usage_edit, "매 식사 직후")
    pick_first(window.usage_edit)
    type_query(window.drug_edit, "세머")
    pick_first(window.drug_edit)
    window.dose_edit.setText("2정")
    window.days_edit.setText("35")
    QApplication.processEvents()
    assert window.current_label_data().line4() == "-140정-"
    assert "2회" in window.daily_label.text()
