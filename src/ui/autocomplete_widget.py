"""VS Code 스타일 자동완성 입력창.

- 입력 즉시 후보 표시 (중간 문자열 검색)
- 위/아래 방향키 이동, Enter 선택, Esc 닫기, 마우스 클릭 선택
- 후보가 1개여도 자동 확정하지 않는다
- 선택 상태와 단순 입력 상태를 구분한다
- 검색어와 일치하는 부분을 굵게 강조
"""

from __future__ import annotations

from typing import Any, List, Optional

from PySide6.QtCore import QEvent, QObject, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QTextDocument
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QStyle,
    QStyledItemDelegate,
    QStyleOptionViewItem,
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


class AutoCompleteLineEdit(QLineEdit):
    """검색 인덱스와 연결된 입력창."""

    itemSelected = Signal(object)
    selectionCleared = Signal()

    def __init__(self, parent=None, max_results: int = 200, popup_rows: int = 10) -> None:
        super().__init__(parent)
        self._index: Optional[SearchIndex] = None
        self._selected_item: Any = None
        self._max_results = max_results
        self._popup_rows = popup_rows
        self._suppress_popup = False

        self._popup = QListWidget()
        self._popup.setWindowFlags(Qt.Popup)
        self._popup.setFocusPolicy(Qt.NoFocus)
        self._popup.setFocusProxy(self)
        self._popup.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self._popup.setSelectionMode(QAbstractItemView.SingleSelection)
        self._popup.setUniformItemSizes(False)
        self._popup.setMouseTracking(True)
        self._popup.setItemDelegate(_HtmlDelegate(self._popup))
        self._popup.installEventFilter(self)
        self._popup.itemClicked.connect(self._on_item_clicked)

        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(60)
        self._timer.timeout.connect(self._refresh_popup)

        self.textEdited.connect(self._on_text_edited)

    # ------------------------------------------------------------------
    # 데이터 연결
    # ------------------------------------------------------------------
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
        if self._selected_item is not None:
            self._selected_item = None
            if emit:
                self.selectionCleared.emit()
        elif emit:
            self.selectionCleared.emit()

    def reset(self) -> None:
        self._suppress_popup = True
        self.clear()
        self._selected_item = None
        self.hide_popup()
        self._suppress_popup = False
        self.selectionCleared.emit()

    def apply_item(self, item: Any, text: str) -> None:
        """외부에서 선택 상태를 강제로 지정."""
        self._suppress_popup = True
        self.setText(text)
        self._suppress_popup = False
        self._selected_item = item
        self.hide_popup()
        self.itemSelected.emit(item)

    # ------------------------------------------------------------------
    # 팝업
    # ------------------------------------------------------------------
    def _on_text_edited(self, _text: str) -> None:
        if self._selected_item is not None:
            self._selected_item = None
            self.selectionCleared.emit()
        if self._suppress_popup:
            return
        self._timer.start()

    def _refresh_popup(self) -> None:
        if self._index is None or len(self._index) == 0:
            self.hide_popup()
            return
        query = self.text()
        if not query.strip():
            self.hide_popup()
            return

        hits = self._index.search(query, limit=self._max_results)
        if not hits:
            self.hide_popup()
            return

        needle = normalize_search(query)
        self._popup.clear()
        for hit in hits:
            widget_item = QListWidgetItem()
            widget_item.setData(NAME_HTML_ROLE, highlight_html(hit.name, needle))
            widget_item.setData(CODE_HTML_ROLE, highlight_html(hit.code, needle))
            widget_item.setData(ITEM_ROLE, hit.item)
            widget_item.setText("{}    [{}]".format(hit.name, hit.code))
            self._popup.addItem(widget_item)

        self._popup.setCurrentRow(0)
        self._show_popup()

    def _show_popup(self) -> None:
        rows = min(self._popup_rows, self._popup.count())
        row_height = self._popup.sizeHintForRow(0) if self._popup.count() else 22
        height = rows * max(row_height, 22) + 6
        width = max(self.width(), 380)
        self._popup.setFixedSize(width, int(height))
        self._popup.move(self.mapToGlobal(self.rect().bottomLeft()))
        if not self._popup.isVisible():
            self._popup.show()

    def hide_popup(self) -> None:
        if self._popup.isVisible():
            self._popup.hide()

    def popup_visible(self) -> bool:
        return self._popup.isVisible()

    # ------------------------------------------------------------------
    def _on_item_clicked(self, widget_item: QListWidgetItem) -> None:
        self._commit(widget_item)

    def _commit(self, widget_item: Optional[QListWidgetItem]) -> None:
        if widget_item is None:
            return
        item = widget_item.data(ITEM_ROLE)
        if item is None:
            return
        display = self._display_text(item)
        self._suppress_popup = True
        self.setText(display)
        self._suppress_popup = False
        self._selected_item = item
        self.hide_popup()
        self.itemSelected.emit(item)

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
    def keyPressEvent(self, event) -> None:
        key = event.key()
        if self._popup.isVisible():
            if key in (Qt.Key_Down, Qt.Key_Up, Qt.Key_PageDown, Qt.Key_PageUp):
                self._move_selection(key)
                event.accept()
                return
            if key in (Qt.Key_Return, Qt.Key_Enter):
                self._commit(self._popup.currentItem())
                event.accept()
                return
            if key == Qt.Key_Escape:
                self.hide_popup()
                event.accept()
                return
        else:
            if key == Qt.Key_Down and not self._popup.isVisible():
                self._timer.stop()
                self._refresh_popup()
                event.accept()
                return
        super().keyPressEvent(event)

    def _move_selection(self, key) -> None:
        count = self._popup.count()
        if count == 0:
            return
        current = self._popup.currentRow()
        step = {
            Qt.Key_Down: 1,
            Qt.Key_Up: -1,
            Qt.Key_PageDown: self._popup_rows,
            Qt.Key_PageUp: -self._popup_rows,
        }.get(key, 0)
        new_row = current + step
        if new_row < 0:
            new_row = count - 1
        elif new_row >= count:
            new_row = 0
        self._popup.setCurrentRow(new_row)

    # ------------------------------------------------------------------
    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if watched is self._popup:
            if event.type() == QEvent.MouseButtonPress:
                if not self._popup.rect().contains(event.position().toPoint()):
                    self.hide_popup()
                    return True
        return super().eventFilter(watched, event)

    def focusOutEvent(self, event) -> None:
        if not self._popup.isVisible():
            self.hide_popup()
        super().focusOutEvent(event)

    def current_hits(self) -> List[Any]:
        return [self._popup.item(i).data(ITEM_ROLE) for i in range(self._popup.count())]
