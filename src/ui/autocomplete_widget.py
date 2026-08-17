"""자동완성 입력창 (v0.2).

v0.1 의 문제
------------
후보 목록을 `Qt.Popup` 플래그가 붙은 **최상위 윈도우**로 띄웠다.
`Qt.Popup` 윈도우는 show() 되는 순간 Qt 가 애플리케이션 전역 키보드/마우스 grab 을
걸기 때문에, 이후 키 입력이 입력창이 아니라 팝업으로 먼저 전달된다.
`setFocusProxy()` 로 되돌리려 해도 팝업이 다른 최상위 윈도우라
Windows 에서는 네이티브 포커스와 한글 IME 컨텍스트가 이미 분리된 뒤였다.
그래서 목록이 뜨면 더 이상 타이핑이 되지 않고 ESC 로 닫아야만 입력이 재개됐다.

v0.2 의 구조
------------
후보 목록을 **메인 레이아웃 안의 일반 자식 위젯**으로 만든다.
- 윈도우 플래그 없음 → grab 없음, 포커스 이동 없음, IME 분리 없음
- `Qt.NoFocus` → 목록이 표시되어도 키보드 포커스를 절대 가져가지 않는다
- 목록은 입력창 **바로 아래**에 배치된다 (입력창을 가리지 않는다)

키보드 규칙
-----------
- 타이핑: 항상 입력창에 그대로 들어간다. 목록은 실시간으로 갱신된다.
- ↓ : 이때 처음으로 후보 선택 모드로 들어간다 (첫 후보가 선택된다)
- ↑ ↓ : 후보 이동
- Enter : 후보가 선택되어 있으면 확정, 아니면 다음 입력창으로 이동
- Esc : 목록만 닫는다 (입력 중인 텍스트는 지우지 않는다)
- 마우스 클릭 : Enter 와 완전히 같은 처리 (공통 `_commit`)
"""

from __future__ import annotations

from typing import Any, List, Optional

from PySide6.QtCore import QPoint, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QTextDocument
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QFrame,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QStyle,
    QStyledItemDelegate,
    QStyleOptionViewItem,
    QWidget,
)

from ..services.search_index import SearchIndex
from ..utils.text_utils import highlight_html, normalize_search

NAME_HTML_ROLE = Qt.UserRole + 1
ITEM_ROLE = Qt.UserRole + 2
CODE_HTML_ROLE = Qt.UserRole + 3


class _HtmlDelegate(QStyledItemDelegate):
    """검색어 강조를 위해 HTML 로 항목을 그린다.

    선택된 행에서도 코드가 읽히도록 색을 팔레트에 맞춰 바꾼다.
    """

    def paint(self, painter, option, index):
        name_html = index.data(NAME_HTML_ROLE)
        if not name_html:
            super().paint(painter, option, index)
            return
        code_html = index.data(CODE_HTML_ROLE) or ""

        style_option = QStyleOptionViewItem(option)
        self.initStyleOption(style_option, index)
        style_option.text = ""
        widget = style_option.widget
        style = widget.style() if widget else QApplication.style()
        style.drawControl(QStyle.CE_ItemViewItem, style_option, painter, widget)

        selected = bool(style_option.state & QStyle.State_Selected)
        palette = style_option.palette
        text_color = palette.highlightedText().color() if selected else palette.text().color()
        code_color = text_color if selected else QColor("#777777")

        document = QTextDocument()
        document.setDefaultFont(style_option.font)
        document.setHtml(
            "<span style='color:{}'>{}</span>"
            "&nbsp;&nbsp;&nbsp;&nbsp;"
            "<span style='color:{}'>[{}]</span>".format(
                text_color.name(), name_html, code_color.name(), code_html
            )
        )
        document.setTextWidth(style_option.rect.width() - 8)

        painter.save()
        painter.translate(style_option.rect.left() + 4, style_option.rect.top() + 2)
        document.drawContents(painter)
        painter.restore()

    def sizeHint(self, option, index):
        size = super().sizeHint(option, index)
        return QSize(size.width(), max(size.height(), 22))


class SuggestionList(QListWidget):
    """입력창 바로 아래에 겹쳐서 표시되는 후보 목록.

    - 포커스를 절대 받지 않는다 — v0.2 포커스 버그 수정의 핵심이다.
    - 레이아웃에 넣지 않고 오버레이로 직접 배치한다 (v0.2.1).
    """

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        # 윈도우 플래그를 주지 않는다 (Qt.Popup 금지). 일반 자식 위젯으로 둔다.
        self.setFocusPolicy(Qt.NoFocus)
        # 오버레이이므로 뒤가 비쳐 보이지 않도록 배경을 채운다.
        self.setAutoFillBackground(True)
        self.setFrameShape(QFrame.StyledPanel)
        self.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.setSelectionMode(QAbstractItemView.SingleSelection)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setUniformItemSizes(False)
        self.setMouseTracking(True)
        self.setItemDelegate(_HtmlDelegate(self))
        self.setVisible(False)

    def focusInEvent(self, event) -> None:  # noqa: N802 (Qt 명명 규칙)
        """어떤 경로로도 포커스를 잡지 않도록 이중으로 막는다."""
        event.ignore()


class AutoCompleteLineEdit(QLineEdit):
    """검색 인덱스와 연결된 입력창.

    후보 목록 위젯은 `suggestion_list` 로 꺼내서
    메인 창의 레이아웃에 입력창 바로 아래로 배치한다.
    """

    itemSelected = Signal(object)
    selectionCleared = Signal()

    def __init__(self, parent=None, max_results: int = 200, visible_rows: int = 8) -> None:
        super().__init__(parent)
        self._index: Optional[SearchIndex] = None
        self._selected_item: Any = None
        self._max_results = max_results
        self._visible_rows = max(1, int(visible_rows))
        self._suppress_search = False

        self._list = SuggestionList()
        self._list.itemClicked.connect(self._on_item_clicked)
        #: 후보 목록을 겹쳐 그릴 상위 위젯 (attach_overlay 로 지정)
        self._overlay_host: Optional[QWidget] = None

        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(60)
        self._timer.timeout.connect(self._refresh_list)

        self.textEdited.connect(self._on_text_edited)

    # ------------------------------------------------------------------
    # 위젯 연결
    # ------------------------------------------------------------------
    @property
    def suggestion_list(self) -> SuggestionList:
        """후보 목록 위젯."""
        return self._list

    def attach_overlay(self, host: QWidget) -> None:
        """후보 목록을 host 위에 겹쳐 그리도록 붙인다 (레이아웃에 넣지 않는다).

        레이아웃에 넣으면 목록이 나타날 때 다른 입력창을 아래로 밀거나,
        행 높이를 넘어서면서 형제 위젯 뒤에 가려진다. 오버레이로 두면
        입력창 바로 아래에서 다른 UI 위에 그려진다.
        """
        self._overlay_host = host
        self._list.setParent(host)
        self._list.hide()

    def set_index(self, index: SearchIndex) -> None:
        self._index = index
        self.clear_selection()

    # ------------------------------------------------------------------
    # 선택 상태
    # ------------------------------------------------------------------
    @property
    def selected_item(self) -> Any:
        return self._selected_item

    def has_selection(self) -> bool:
        return self._selected_item is not None

    def clear_selection(self, emit: bool = True) -> None:
        self._selected_item = None
        if emit:
            self.selectionCleared.emit()

    def reset(self) -> None:
        self._suppress_search = True
        self.clear()
        self._selected_item = None
        self.hide_list()
        self._suppress_search = False
        self.selectionCleared.emit()

    def apply_item(self, item: Any, text: str) -> None:
        """외부(테스트/초기값)에서 선택 상태를 강제로 지정."""
        self._suppress_search = True
        self.setText(text)
        self._suppress_search = False
        self._selected_item = item
        self.hide_list()
        self.itemSelected.emit(item)

    # ------------------------------------------------------------------
    # 후보 목록
    # ------------------------------------------------------------------
    def _on_text_edited(self, _text: str) -> None:
        # 선택 후 텍스트를 직접 고치면 선택 상태를 해제한다 (v0.2 §36).
        if self._selected_item is not None:
            self._selected_item = None
            self.selectionCleared.emit()
        if self._suppress_search:
            return
        self._timer.start()

    def _refresh_list(self) -> None:
        """현재 입력 문자열 전체를 기준으로 후보를 다시 계산한다 (v0.2 §6)."""
        if self._index is None or len(self._index) == 0:
            self.hide_list()
            return
        query = self.text()
        if not query.strip():
            self.hide_list()
            return

        hits = self._index.search(query, limit=self._max_results)
        if not hits:
            self.hide_list()
            return

        needle = normalize_search(query)
        self._list.clear()
        for hit in hits:
            widget_item = QListWidgetItem()
            widget_item.setData(NAME_HTML_ROLE, highlight_html(hit.name, needle))
            widget_item.setData(CODE_HTML_ROLE, highlight_html(hit.code, needle))
            widget_item.setData(ITEM_ROLE, hit.item)
            widget_item.setText("{}    [{}]".format(hit.name, hit.code))
            self._list.addItem(widget_item)

        # v0.2 §7: 목록이 표시되었다는 것만으로 후보를 선택하지 않는다.
        #          사용자가 ↓ 를 눌렀을 때 비로소 첫 후보가 선택된다.
        self._list.setCurrentRow(-1)
        self._list.clearSelection()
        self._show_list()

    def _list_height(self) -> int:
        """후보 개수와 최대 표시 줄 수로 높이를 정한다 (v0.2 정책 그대로)."""
        rows = min(self._visible_rows, self._list.count())
        row_height = self._list.sizeHintForRow(0) if self._list.count() else 22
        return int(rows * max(row_height, 22) + 6)

    def _position_list(self) -> None:
        """입력창 바로 아래에 배치하고 형제 위젯보다 앞으로 올린다 (v0.2.1).

        popup_x = 입력창 왼쪽, popup_y = 입력창 아래. 폭은 입력창과 같다.
        raise_() 로 stacking order 최상단에 두어 아래쪽 입력창에 가려지지 않게 한다.
        (포커스는 건드리지 않는다 — z-order 와 keyboard focus 는 별개다.)
        """
        host = self._overlay_host or self._list.parentWidget()
        if host is None:
            return
        # rect().bottomLeft() 은 y = height-1 이므로 정확히 아래 모서리를 쓴다.
        origin = self.mapTo(host, QPoint(0, self.height()))
        height = self._list_height()
        # 자식 위젯은 부모 밖으로 나가면 잘리므로 호스트 안쪽으로만 그린다.
        available = host.height() - origin.y()
        if available > 0:
            height = min(height, available)
        self._list.setGeometry(origin.x(), origin.y(), self.width(), max(1, height))
        self._list.raise_()

    def _show_list(self) -> None:
        self._position_list()
        self._list.setVisible(True)
        self._list.raise_()

    def hide_list(self) -> None:
        self._list.setCurrentRow(-1)
        self._list.clearSelection()
        self._list.setVisible(False)

    def list_visible(self) -> bool:
        return self._list.isVisible()

    def has_highlighted_candidate(self) -> bool:
        """↓ 를 눌러 후보가 실제로 선택된 상태인지."""
        return self._list.isVisible() and self._list.currentRow() >= 0

    # ------------------------------------------------------------------
    # 선택 확정 — 키보드와 마우스가 같은 경로를 쓴다 (v0.2 §9)
    # ------------------------------------------------------------------
    def _on_item_clicked(self, widget_item: QListWidgetItem) -> None:
        self._commit(widget_item)

    def _commit(self, widget_item: Optional[QListWidgetItem]) -> bool:
        if widget_item is None:
            return False
        item = widget_item.data(ITEM_ROLE)
        if item is None:
            return False
        display = self._display_text(item)
        self._suppress_search = True
        self.setText(display)
        self._suppress_search = False
        self._selected_item = item
        self.hide_list()
        # 마우스로 골랐더라도 계속 타이핑할 수 있게 입력창으로 포커스를 돌려준다.
        self.setFocus(Qt.OtherFocusReason)
        self.itemSelected.emit(item)
        return True

    def _display_text(self, item: Any) -> str:
        """선택 후 입력창에 남길 텍스트 (이름만)."""
        for attr in ("usage_name", "drug_name", "name"):
            value = getattr(item, attr, None)
            if value:
                return str(value)
        return str(item)

    # ------------------------------------------------------------------
    # 키 입력
    # ------------------------------------------------------------------
    def keyPressEvent(self, event) -> None:  # noqa: N802
        key = event.key()

        if key == Qt.Key_Escape:
            # 목록만 닫는다. 입력 중인 텍스트는 그대로 둔다 (v0.2 §10).
            if self.list_visible():
                self.hide_list()
                event.accept()
                return
            super().keyPressEvent(event)
            return

        if key in (Qt.Key_Down, Qt.Key_Up, Qt.Key_PageDown, Qt.Key_PageUp):
            if not self.list_visible():
                if key == Qt.Key_Down:
                    # 목록이 닫혀 있으면 ↓ 로 다시 연다.
                    self._timer.stop()
                    self._refresh_list()
                    event.accept()
                    return
            else:
                self._move_selection(key)
                event.accept()
                return

        if key in (Qt.Key_Return, Qt.Key_Enter):
            if self.has_highlighted_candidate():
                if self._commit(self._list.currentItem()):
                    event.accept()
                    return
            # 후보를 고르지 않은 상태의 Enter 는 다음 입력창으로 넘어가게 둔다.
            super().keyPressEvent(event)
            return

        # 그 밖의 모든 키(문자 입력 포함)는 항상 입력창이 처리한다.
        super().keyPressEvent(event)

    def _move_selection(self, key) -> None:
        count = self._list.count()
        if count == 0:
            return
        current = self._list.currentRow()
        if current < 0:
            # v0.2 §7: 첫 ↓ 는 첫 번째 후보를, 첫 ↑ 는 마지막 후보를 선택한다.
            new_row = 0 if key in (Qt.Key_Down, Qt.Key_PageDown) else count - 1
        else:
            step = {
                Qt.Key_Down: 1,
                Qt.Key_Up: -1,
                Qt.Key_PageDown: self._visible_rows,
                Qt.Key_PageUp: -self._visible_rows,
            }.get(key, 0)
            new_row = current + step
            if new_row < 0:
                new_row = count - 1
            elif new_row >= count:
                new_row = 0
        self._list.setCurrentRow(new_row)
        self._list.scrollToItem(self._list.currentItem())

    # ------------------------------------------------------------------
    # 오버레이 위치 유지
    # ------------------------------------------------------------------
    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        if self.list_visible():
            self._position_list()

    def moveEvent(self, event) -> None:  # noqa: N802
        super().moveEvent(event)
        if self.list_visible():
            self._position_list()

    def focusOutEvent(self, event) -> None:  # noqa: N802
        """다른 입력창으로 포커스가 옮겨가면 목록을 닫는다 (v0.2.1 §9).

        후보 목록은 Qt.NoFocus 라 마우스로 클릭해도 포커스가 빠지지 않는다.
        """
        self.hide_list()
        super().focusOutEvent(event)

    # ------------------------------------------------------------------
    def current_candidates(self) -> List[Any]:
        return [self._list.item(i).data(ITEM_ROLE) for i in range(self._list.count())]
