"""메인 창 통합 테스트 (offscreen Qt) — v0.2.

입력 순서(약품 -> 용법 -> 1회 복용량 -> 총 복용 일수),
자동완성 포커스 규칙, 용법코드 기반 1일 복용 횟수, 총수량 계산까지 검증한다.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

pytest.importorskip("PySide6")

from openpyxl import Workbook  # noqa: E402
from PySide6.QtCore import QPoint, QRect, Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from src.services.data_store import DataStore  # noqa: E402
from src.services.settings_service import SettingsService  # noqa: E402
from src.ui import main_window as main_window_module  # noqa: E402
from src.ui.main_window import MainWindow  # noqa: E402

USAGE_ROWS = [
    ["용법종류", "용법코드", "용법명"],
    ["내복약용법", "1BA", "아침 식전 30분 복용"],
    ["내복약용법", "1BI", "아침 식사 직후 복용"],
    ["내복약용법", "3I", "매 식사 직후 복용"],
    ["내복약용법", "2PC", "아침 저녁 식후 복용"],
    ["내복약용법", "PRN", "필요시 복용"],
]

DRUG_ROWS = [
    ["약품코드", "한글명"],
    ["XTSE", "세머원정 800mg"],
    ["7PAX", "팍스로비드정(3정/set)"],
    ["100BT", "시럽병 100ml"],
    ["ENT50", "엔트레스토필름코팅정 50mg"],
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
    win.show()
    QTest.qWait(20)
    yield win
    win.close()


# ---------------------------------------------------------------------------
# 도우미
# ---------------------------------------------------------------------------
def _window_rect(window, widget) -> QRect:
    """위젯의 사각형을 메인 창 좌표계로 변환한다 (부모가 서로 달라도 비교 가능)."""
    top_left = widget.mapTo(window, QPoint(0, 0))
    return QRect(top_left, widget.size())


def type_query(edit, text: str) -> None:
    """사용자가 직접 입력한 것과 같은 상태를 만든다 (한글은 QTest 로 못 친다)."""
    edit.setFocus()
    edit.setText(text)
    edit.textEdited.emit(text)
    QTest.qWait(120)
    QApplication.processEvents()


def pick_first(edit) -> None:
    """↓ 로 첫 후보를 고르고 Enter 로 확정."""
    QTest.keyClick(edit, Qt.Key_Down)
    QTest.keyClick(edit, Qt.Key_Return)
    QApplication.processEvents()


def select_usage(window, query: str) -> None:
    type_query(window.usage_edit, query)
    pick_first(window.usage_edit)


def select_drug(window, query: str) -> None:
    type_query(window.drug_edit, query)
    pick_first(window.drug_edit)


def fill_valid(window, monkeypatch=None) -> None:
    select_drug(window, "세머")
    select_usage(window, "매 식사 직후")
    window.dose_edit.setText("2")
    window.days_edit.setText("35")
    QApplication.processEvents()


# ---------------------------------------------------------------------------
# 데이터 로딩 / 입력 순서
# ---------------------------------------------------------------------------
def test_data_loaded_on_startup(window):
    assert window.store.status.ok
    assert window.store.status.usage_count == 5
    assert window.store.status.drug_count == 4


def test_tab_order_is_drug_usage_dose_days(window):
    """v0.2 §2: 약품 -> 용법 -> 1회 복용량 -> 총 복용 일수 -> 인쇄."""
    fill_valid(window)  # 인쇄 버튼이 활성화되어 있어야 포커스를 받을 수 있다
    window.drug_edit.setFocus()
    assert QApplication.focusWidget() is window.drug_edit
    for expected in (window.usage_edit, window.dose_edit, window.days_edit, window.print_button):
        QTest.keyClick(QApplication.focusWidget(), Qt.Key_Tab)
        QApplication.processEvents()
        assert QApplication.focusWidget() is expected


def test_drug_input_uses_drug_excel_and_usage_uses_usage_excel(window):
    """입력창 위치만 바뀌고 엑셀 연결은 서로 바뀌지 않는다 (v0.2 §2, §11)."""
    type_query(window.drug_edit, "세머")
    assert window.drug_edit._list.count() == 1
    assert window.drug_edit.current_candidates()[0].drug_code == "XTSE"

    type_query(window.usage_edit, "직후")
    usage_codes = [item.usage_code for item in window.usage_edit.current_candidates()]
    assert "1BI" in usage_codes and "3I" in usage_codes

    # 약품 입력창에서 용법을 검색하면 후보가 없어야 한다
    type_query(window.drug_edit, "직후")
    assert window.drug_edit.list_visible() is False


# ---------------------------------------------------------------------------
# 자동완성 포커스 규칙 (v0.2 §3, §5, §42) — 이번 버전의 핵심 수정
# ---------------------------------------------------------------------------
def test_suggestion_list_is_not_a_popup_window(window):
    """Qt.Popup 최상위 윈도우를 쓰지 않는다 (포커스 탈취의 원인이었다)."""
    for edit in (window.drug_edit, window.usage_edit):
        suggestions = edit.suggestion_list
        assert suggestions.isWindow() is False
        assert not (suggestions.windowFlags() & Qt.Popup)
        assert suggestions.focusPolicy() == Qt.NoFocus


def test_suggestion_list_is_placed_below_its_input(window):
    """v0.2 §4 / v0.2.1 §7: 후보 목록이 입력창 바로 아래에서 시작한다."""
    for edit, query in ((window.drug_edit, "정"), (window.usage_edit, "직후")):
        type_query(edit, query)
        assert edit.list_visible() is True
        suggestions = edit.suggestion_list
        assert suggestions.parent() is not None
        edit_rect = _window_rect(window, edit)
        list_rect = _window_rect(window, suggestions)
        # popup_y = input_bottom, popup_x = input_left
        assert list_rect.top() == pytest.approx(edit_rect.bottom(), abs=2)
        assert list_rect.left() == edit_rect.left()
        # 현재 입력창 자체는 절대 덮지 않는다
        assert not list_rect.intersects(edit_rect)


def test_suggestion_list_is_an_overlay_not_a_layout_row(window):
    """v0.2.1: 목록이 레이아웃에 들어가면 다른 입력창을 아래로 밀어낸다.

    오버레이여야 아래 입력창 위에 겹쳐 그려진다.
    """
    edit = window.drug_edit
    before = _window_rect(window, window.usage_edit)
    type_query(edit, "정")
    after = _window_rect(window, window.usage_edit)
    # 목록이 떠도 다른 입력창 위치가 움직이지 않는다
    assert after.top() == before.top()
    # 레이아웃에 등록되어 있지 않다
    assert window.centralWidget().layout().indexOf(edit.suggestion_list) == -1


def test_suggestion_list_overlaps_and_is_above_other_inputs(window):
    """v0.2.1 §1/§8: 아래쪽 입력창과 겹치며, 그 위에 렌더링된다."""
    edit = window.drug_edit
    type_query(edit, "정")
    list_rect = _window_rect(window, edit.suggestion_list)

    covered = [
        other
        for other in (window.usage_edit, window.dose_edit, window.days_edit)
        if list_rect.intersects(_window_rect(window, other))
    ]
    assert covered, "후보 목록이 아래쪽 입력창과 전혀 겹치지 않습니다"

    # 같은 부모 안의 형제 중 가장 뒤(=가장 위) 에 있어야 가려지지 않는다.
    suggestions = edit.suggestion_list
    siblings = [c for c in suggestions.parent().children() if c.isWidgetType()]
    assert siblings[-1] is suggestions


def test_both_suggestion_lists_are_never_visible_together(window):
    """v0.2.1 §9: 팝업은 한 번에 하나만 뜬다."""
    type_query(window.drug_edit, "정")
    assert window.drug_edit.list_visible() is True

    window.usage_edit.setFocus()
    QApplication.processEvents()
    assert window.drug_edit.list_visible() is False

    type_query(window.usage_edit, "직후")
    assert window.usage_edit.list_visible() is True
    assert window.drug_edit.list_visible() is False


def test_overlay_follows_input_when_window_is_resized(window):
    """창 크기가 바뀌어도 목록이 입력창 아래에 붙어 있어야 한다."""
    edit = window.drug_edit
    type_query(edit, "정")
    window.resize(1100, 780)
    QApplication.processEvents()
    QTest.qWait(50)
    edit_rect = _window_rect(window, edit)
    list_rect = _window_rect(window, edit.suggestion_list)
    assert list_rect.top() == pytest.approx(edit_rect.bottom(), abs=2)
    assert list_rect.left() == edit_rect.left()
    assert list_rect.width() == edit_rect.width()


def test_zorder_fix_does_not_touch_focus(window):
    """v0.2.1 §5: z-order 를 올리려고 목록에 포커스를 주면 안 된다."""
    edit = window.drug_edit
    edit.setFocus()
    type_query(edit, "정")
    assert QApplication.focusWidget() is edit
    assert edit.suggestion_list.hasFocus() is False
    assert edit.suggestion_list.focusPolicy() == Qt.NoFocus
    # ↓ 로 후보를 이동해도 포커스는 그대로
    QTest.keyClick(edit, Qt.Key_Down)
    QTest.keyClick(edit, Qt.Key_Down)
    QApplication.processEvents()
    assert QApplication.focusWidget() is edit
    assert edit.has_highlighted_candidate() is True


def test_focus_stays_in_input_while_list_is_shown(window):
    """v0.2 §5: 목록이 떠도 키보드 포커스는 입력창에 남는다."""
    window.drug_edit.setFocus()
    type_query(window.drug_edit, "정")
    assert window.drug_edit.list_visible() is True
    assert QApplication.focusWidget() is window.drug_edit
    assert window.drug_edit.hasFocus() is True
    assert window.drug_edit.suggestion_list.hasFocus() is False


def test_can_keep_typing_while_list_is_shown(window):
    """v0.2 §3/§6: 목록이 뜬 뒤에도 계속 타이핑되고 후보가 갱신된다."""
    edit = window.drug_edit
    edit.setFocus()
    edit.clear()

    QTest.keyClicks(edit, "7")
    QTest.qWait(120)
    QApplication.processEvents()
    assert edit.text() == "7"
    assert edit.list_visible() is True
    first_count = edit._list.count()

    # 목록이 떠 있는 상태에서 계속 입력 -> 입력창에 그대로 들어가야 한다
    QTest.keyClicks(edit, "P")
    QTest.qWait(120)
    QApplication.processEvents()
    assert edit.text() == "7P"
    assert QApplication.focusWidget() is edit

    QTest.keyClicks(edit, "A")
    QTest.qWait(120)
    QApplication.processEvents()
    assert edit.text() == "7PA"
    assert edit.list_visible() is True
    assert edit._list.count() <= first_count


def test_list_shown_does_not_preselect_a_candidate(window):
    """v0.2 §7: 목록 표시만으로는 후보가 선택되지 않는다."""
    type_query(window.drug_edit, "정")
    assert window.drug_edit.list_visible() is True
    assert window.drug_edit._list.currentRow() == -1
    assert window.drug_edit.has_highlighted_candidate() is False


def test_down_arrow_starts_candidate_selection(window):
    """v0.2 §7: ↓ 를 눌러야 첫 후보가 선택되고, 이어서 이동한다."""
    edit = window.drug_edit
    type_query(edit, "정")
    assert edit._list.count() >= 2

    QTest.keyClick(edit, Qt.Key_Down)
    assert edit._list.currentRow() == 0
    assert edit.has_highlighted_candidate() is True

    QTest.keyClick(edit, Qt.Key_Down)
    assert edit._list.currentRow() == 1

    QTest.keyClick(edit, Qt.Key_Up)
    assert edit._list.currentRow() == 0
    # 후보를 이동해도 포커스는 입력창에 있다
    assert QApplication.focusWidget() is edit


def test_enter_confirms_highlighted_candidate(window):
    """v0.2 §8: 선택된 후보를 Enter 로 확정한다."""
    edit = window.drug_edit
    type_query(edit, "엔트레")
    QTest.keyClick(edit, Qt.Key_Down)
    QTest.keyClick(edit, Qt.Key_Return)
    QApplication.processEvents()

    assert edit.text() == "엔트레스토필름코팅정 50mg"
    assert edit.has_selection() is True
    assert edit.selected_item.drug_code == "ENT50"
    assert edit.list_visible() is False


def test_enter_without_highlight_moves_to_next_field(window):
    """후보를 고르지 않은 Enter 는 다음 입력창으로 넘어간다."""
    window.drug_edit.setFocus()
    window.drug_edit.setText("아무거나")
    QTest.keyClick(window.drug_edit, Qt.Key_Return)
    QApplication.processEvents()
    assert QApplication.focusWidget() is window.usage_edit


def test_mouse_click_selects_same_as_enter(window):
    """v0.2 §9: 마우스 클릭도 Enter 와 동일한 처리."""
    edit = window.drug_edit
    type_query(edit, "엔트레")
    assert edit._list.count() == 1

    item = edit._list.item(0)
    rect = edit._list.visualItemRect(item)
    QTest.mouseClick(edit._list.viewport(), Qt.LeftButton, Qt.NoModifier, rect.center())
    QApplication.processEvents()

    assert edit.text() == "엔트레스토필름코팅정 50mg"
    assert edit.has_selection() is True
    assert edit.selected_item.drug_code == "ENT50"
    assert edit.list_visible() is False
    # 클릭 후에도 계속 타이핑할 수 있어야 한다
    assert QApplication.focusWidget() is edit


def test_escape_closes_list_but_keeps_text(window):
    """v0.2 §10: ESC 는 목록만 닫고 입력 텍스트는 유지한다."""
    edit = window.drug_edit
    type_query(edit, "정")
    assert edit.list_visible() is True
    QTest.keyClick(edit, Qt.Key_Escape)
    QApplication.processEvents()
    assert edit.list_visible() is False
    assert edit.text() == "정"
    assert QApplication.focusWidget() is edit


def test_single_candidate_is_not_auto_selected(window):
    type_query(window.usage_edit, "필요시")
    assert window.usage_edit._list.count() == 1
    assert window.usage_edit.has_selection() is False


def test_editing_after_selection_clears_it(window):
    select_drug(window, "세머")
    assert window.drug_edit.has_selection()
    type_query(window.drug_edit, "세머원정 800mg2")
    assert window.drug_edit.has_selection() is False
    assert "미선택" in window.drug_state.text()


# ---------------------------------------------------------------------------
# 용법코드 기반 1일 복용 횟수 (v0.2 §14~19)
# ---------------------------------------------------------------------------
def test_numeric_usage_code_sets_daily_dose_count(window):
    select_usage(window, "매 식사 직후")
    assert window.usage_edit.selected_item.usage_code == "3I"
    assert window.daily_dose_count == 3
    assert "3회" in window.daily_label.text()


def test_usage_code_2_sets_two(window):
    select_usage(window, "아침 저녁 식후")
    assert window.usage_edit.selected_item.usage_code == "2PC"
    assert window.daily_dose_count == 2


def test_non_numeric_usage_code_asks_user(window, monkeypatch):
    """v0.2 §17: 자동 결정 불가 -> 사용자 입력 Dialog."""
    calls = []

    def fake_ask(usage_code="", usage_name="", parent=None):
        calls.append(usage_code)
        return 4

    monkeypatch.setattr(main_window_module, "ask_daily_dose_count", fake_ask)
    select_usage(window, "필요시")
    assert calls == ["PRN"]
    assert window.daily_dose_count == 4


def test_dialog_cancel_leaves_count_unresolved(window, monkeypatch):
    """v0.2 §18: 취소하면 기본값 3 을 적용하지 않고 인쇄를 막는다."""
    monkeypatch.setattr(
        main_window_module, "ask_daily_dose_count", lambda **kwargs: None
    )
    select_drug(window, "세머")
    select_usage(window, "필요시")
    window.dose_edit.setText("2")
    window.days_edit.setText("35")
    QApplication.processEvents()

    assert window.usage_edit.has_selection() is True  # 용법 선택 자체는 유지
    assert window.daily_dose_count is None
    assert window.print_button.isEnabled() is False
    assert "1일 복용 횟수를 입력해 주세요." in window.message_label.text()
    assert window.current_label_data().total_line() == ""


def test_changing_usage_recalculates_count(window, monkeypatch):
    """v0.2 §19: 용법을 바꾸면 이전 값을 재사용하지 않는다."""
    select_usage(window, "매 식사 직후")
    assert window.daily_dose_count == 3

    select_usage(window, "아침 저녁 식후")
    assert window.daily_dose_count == 2

    monkeypatch.setattr(
        main_window_module, "ask_daily_dose_count", lambda **kwargs: None
    )
    select_usage(window, "필요시")
    assert window.daily_dose_count is None


def test_clearing_usage_text_clears_count(window):
    """v0.2 §36: 용법 텍스트를 고치면 daily_dose_count 도 해제된다."""
    select_usage(window, "매 식사 직후")
    assert window.daily_dose_count == 3
    type_query(window.usage_edit, "매 식사 직후 복용aa")
    assert window.usage_edit.has_selection() is False
    assert window.daily_dose_count is None


# ---------------------------------------------------------------------------
# 1회 복용량 / 총수량 / 라벨
# ---------------------------------------------------------------------------
def test_dose_accepts_numbers_only(window):
    """v0.2 §12: 숫자만 입력 가능."""
    window.dose_edit.setText("")
    QTest.keyClicks(window.dose_edit, "2ab")  # 한글은 QTest 로 입력할 수 없어 영문으로 검증
    assert window.dose_edit.text() == "2"
    # 한글 단위는 validator 가 직접 거부하는지로 확인한다
    from PySide6.QtGui import QValidator

    state, _text, _pos = window.dose_edit.validator().validate("2정", 2)
    assert state == QValidator.Invalid

    window.dose_edit.setText("")
    QTest.keyClicks(window.dose_edit, "0.5")
    assert window.dose_edit.text() == "0.5"


def test_days_validator_rejects_letters(window):
    window.days_edit.setText("")
    QTest.keyClicks(window.days_edit, "3a5")
    assert window.days_edit.text() == "35"


def test_full_flow_produces_v02_label(window):
    fill_valid(window)
    assert window.current_label_data().lines() == [
        "세머원정 800mg",
        "매 식사 직후",
        "2정",
        "-210정-",
    ]
    assert window.print_button.isEnabled()
    assert window.message_label.text() == ""
    assert "210정" in window.total_label.text()


def test_total_uses_usage_code_not_fixed_three(window):
    """14일 x 2회 x 1정 = 28정 (v0.2 §20)."""
    select_drug(window, "세머")
    select_usage(window, "아침 저녁 식후")
    window.dose_edit.setText("1")
    window.days_edit.setText("14")
    QApplication.processEvents()
    assert window.current_label_data().total_line() == "-28정-"


def test_long_drug_name_wraps_in_preview(window):
    """미리보기 데이터가 두 줄 약품을 반영한다 (v0.2 §23~24)."""
    window.settings.update({"drug_name_wrap_length": 10})
    select_drug(window, "엔트레")
    select_usage(window, "매 식사 직후")
    window.dose_edit.setText("2")
    window.days_edit.setText("35")
    QApplication.processEvents()

    data = window.preview.data()
    assert data.drug_lines() == ["엔트레스토필름코팅정", "50mg"]
    assert len(data.display_lines()) == 5


def test_preview_updates_immediately(window):
    select_drug(window, "세머")
    window.dose_edit.setText("1.5")
    QApplication.processEvents()
    assert window.preview.data().dose == "1.5"
    window.days_edit.setText("35")
    QApplication.processEvents()
    assert window.preview.data().days == "35"


def test_print_blocked_without_selection(window):
    window.dose_edit.setText("2")
    window.days_edit.setText("35")
    QApplication.processEvents()
    assert window.print_button.isEnabled() is False
    assert "약품" in window.message_label.text()


@pytest.mark.parametrize("days", ["", "0"])
def test_print_blocked_for_invalid_days(window, days):
    fill_valid(window)
    window.days_edit.setText(days)
    QApplication.processEvents()
    assert window.print_button.isEnabled() is False


def test_clear_resets_everything(window):
    fill_valid(window)
    window.on_clear()
    QApplication.processEvents()
    assert window.drug_edit.text() == ""
    assert window.usage_edit.text() == ""
    assert window.drug_edit.has_selection() is False
    assert window.usage_edit.has_selection() is False
    assert window.daily_dose_count is None
    assert window.dose_edit.text() == ""
    assert window.days_edit.text() == ""
    assert window.print_button.isEnabled() is False


# ---------------------------------------------------------------------------
# 기존 기능 유지 확인
# ---------------------------------------------------------------------------
def test_reload_picks_up_replaced_excel(window, tmp_path):
    usage_dir = tmp_path / "data" / "usage"
    for old in usage_dir.glob("*.xlsx"):
        old.unlink()
    _write(
        usage_dir / "새이름_2026.xlsx",
        "다른시트",
        [["용법코드", "용법명"], ["1ZZ", "취침 전 복용"]],
    )
    window.reload_data()
    assert window.store.status.usage_count == 1
    assert window.store.status.usage_file == "새이름_2026.xlsx"
    select_usage(window, "취침")
    assert window.usage_edit.selected_item.label_text == "취침 전"
    assert window.daily_dose_count == 1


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


def test_middle_string_autocomplete_still_works(window):
    """검색 로직은 v0.1 그대로 유지된다."""
    type_query(window.usage_edit, "직후")
    texts = [
        window.usage_edit._list.item(i).text()
        for i in range(window.usage_edit._list.count())
    ]
    assert any("아침 식사 직후" in t for t in texts)
    assert any("매 식사 직후" in t for t in texts)
    assert not any("필요시" in t for t in texts)


def test_code_search_still_works(window):
    type_query(window.usage_edit, "1bi")
    pick_first(window.usage_edit)
    assert window.usage_edit.selected_item.usage_code == "1BI"
