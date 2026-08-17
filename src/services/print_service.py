"""프린터 선택과 실제 인쇄.

- QPrinter(HighResolution) + QPrintDialog 로 Windows 프린터 선택 창을 띄운다.
- 화면 캡처가 아니라 QPainter 로 프린터 해상도에서 텍스트를 직접 그린다.
- mm -> 프린터 DPI 픽셀 변환은 LabelRenderer 가 담당한다.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import List, Optional

from PySide6.QtCore import QMarginsF, QSizeF
from PySide6.QtGui import QPageLayout, QPageSize, QPainter
from PySide6.QtPrintSupport import QPrintDialog, QPrinter, QPrinterInfo

from ..models.label_data import LabelData
from ..render.label_renderer import LabelRenderer

log = logging.getLogger(__name__)


@dataclass
class PrintResult:
    ok: bool
    cancelled: bool = False
    message: str = ""
    printer_name: str = ""
    copies: int = 0


def available_printers() -> List[str]:
    try:
        return [info.printerName() for info in QPrinterInfo.availablePrinters()]
    except Exception:  # pragma: no cover
        log.exception("프린터 목록 조회 실패")
        return []


def default_printer_name() -> str:
    try:
        info = QPrinterInfo.defaultPrinter()
        return "" if info.isNull() else info.printerName()
    except Exception:  # pragma: no cover
        return ""


class PrintService:
    def __init__(self, settings, renderer: LabelRenderer) -> None:
        self.settings = settings
        self.renderer = renderer

    # ------------------------------------------------------------------
    def _apply_page_size(self, printer: QPrinter) -> Optional[str]:
        """설정된 라벨 크기를 사용자 정의 용지로 적용한다.

        실패하면 경고 문구를 돌려주되 인쇄 자체는 계속 진행한다.
        """
        if not bool(self.settings.get("use_custom_page_size", True)):
            return None

        geometry = self.renderer.geometry
        size = QSizeF(geometry.width_mm, geometry.height_mm)
        page_size = QPageSize(size, QPageSize.Millimeter, "LabelCustom", QPageSize.ExactMatch)
        if not page_size.isValid():
            return (
                "라벨 용지 크기({}x{}mm)를 만들 수 없습니다.\n"
                "config/settings.json 의 label_width_mm / label_height_mm 값을 확인해 주세요."
            ).format(geometry.width_mm, geometry.height_mm)

        if not printer.setPageSize(page_size):
            return (
                "이 프린터 드라이버가 사용자 정의 용지({}x{}mm)를 지원하지 않습니다.\n"
                "프린터 속성에서 라벨 크기와 같은 용지를 먼저 등록한 뒤 다시 시도해 주세요.\n"
                "(ZEBRA ZT411: 프린터 속성 > 고급 설정 > 용지 크기)"
            ).format(geometry.width_mm, geometry.height_mm)

        printer.setPageOrientation(QPageLayout.Portrait)
        if bool(self.settings.get("full_page", True)):
            printer.setFullPage(True)
            printer.setPageMargins(QMarginsF(0, 0, 0, 0), QPageLayout.Millimeter)
        return None

    # ------------------------------------------------------------------
    def create_printer(self) -> QPrinter:
        printer = QPrinter(QPrinter.HighResolution)
        name = str(self.settings.get("printer_name", "") or "")
        if name and name in available_printers():
            printer.setPrinterName(name)
        copies = max(1, self.settings.get_int("copies", 1))
        printer.setCopyCount(copies)
        printer.setDocName("통조제 라벨")
        return printer

    # ------------------------------------------------------------------
    def export_pdf(self, data: LabelData, path) -> PrintResult:
        """프린터 없이 출력 결과를 확인하기 위한 PDF 저장.

        인쇄와 완전히 같은 렌더링 경로를 사용하므로,
        실제 프린터로 보내기 전에 레이아웃을 검증할 때 쓸 수 있다.
        """
        printer = QPrinter(QPrinter.HighResolution)
        printer.setOutputFormat(QPrinter.PdfFormat)
        printer.setOutputFileName(str(path))
        warning = self._apply_page_size(printer)

        painter = QPainter()
        if not painter.begin(printer):
            return PrintResult(ok=False, message="PDF 파일을 만들 수 없습니다: {}".format(path))
        try:
            dpi = float(printer.resolution()) or 300.0
            page_rect = printer.pageRect(QPrinter.DevicePixel)
            target = self.renderer.target_rect_for_dpi(dpi, page_rect.left(), page_rect.top())
            self.renderer.render(painter, target, data, draw_background=False, border_color=None)
        finally:
            painter.end()
        log.info("PDF 저장: %s", path)
        return PrintResult(ok=True, message=warning or "PDF 로 저장했습니다.")

    # ------------------------------------------------------------------
    def print_label(self, data: LabelData, parent=None, show_dialog: Optional[bool] = None) -> PrintResult:
        if not available_printers():
            message = (
                "사용할 수 있는 프린터가 없습니다.\n"
                "Windows 설정 > 프린터 및 스캐너 에서 프린터를 먼저 추가해 주세요."
            )
            log.warning("인쇄 실패: 프린터 없음")
            return PrintResult(ok=False, message=message)

        printer = self.create_printer()
        warning = self._apply_page_size(printer)

        configured_printer = str(
            self.settings.get("printer_name", "") or ""
        ).strip()

# show_dialog가 명시적으로 전달되지 않은 경우 자동 판단
        if show_dialog is None:
            show_dialog = not (
                configured_printer
                and configured_printer in available_printers()
            )   
        if show_dialog:
            dialog = QPrintDialog(printer, parent)
            dialog.setWindowTitle("라벨 인쇄")
            if dialog.exec() != QPrintDialog.Accepted:
                log.info("인쇄 취소됨 (사용자)")
                return PrintResult(ok=True, cancelled=True, message="인쇄를 취소했습니다.")

        printer_name = printer.printerName()
        copies = printer.copyCount()
        log.info(
            "프린터 선택: name=%s copies=%d resolution=%d",
            printer_name,
            copies,
            printer.resolution(),
        )

        painter = QPainter()
        if not painter.begin(printer):
            message = (
                "프린터를 열지 못했습니다.\n"
                "프린터 전원과 연결 상태를 확인한 뒤 다시 시도해 주세요."
            )
            log.error("인쇄 실패: QPainter.begin 실패 (printer=%s)", printer_name)
            return PrintResult(ok=False, message=message, printer_name=printer_name)

        try:
            dpi = float(printer.resolution()) or 300.0
            # setFullPage(True) 이면 paintRect 가 용지 전체가 된다.
            page_rect = printer.pageRect(QPrinter.DevicePixel)
            origin_x = page_rect.left()
            origin_y = page_rect.top()
            target = self.renderer.target_rect_for_dpi(dpi, origin_x, origin_y)
            self.renderer.render(painter, target, data, draw_background=False, border_color=None)
        except Exception as exc:
            painter.end()
            log.exception("인쇄 중 오류")
            return PrintResult(
                ok=False,
                message="인쇄 중 오류가 발생했습니다.\n자세한 내용은 logs/app.log 를 확인해 주세요.\n({})".format(exc),
                printer_name=printer_name,
            )

        painter.end()
        log.info("인쇄 성공: printer=%s copies=%d", printer_name, copies)
        message = "'{}' 프린터로 {}장 인쇄했습니다.".format(printer_name, copies)
        if warning:
            message += "\n\n[주의] " + warning
        return PrintResult(ok=True, message=message, printer_name=printer_name, copies=copies)
