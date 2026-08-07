"""인쇄 경로 테스트.

실제 프린터 없이도 QPrinter(PDF) 를 사용해 인쇄와 동일한 렌더링 경로를 검증한다.
"""

from __future__ import annotations

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

pytest.importorskip("PySide6")

from PySide6.QtWidgets import QApplication  # noqa: E402

from src.models.label_data import sample_label_data  # noqa: E402
from src.render.label_renderer import LabelRenderer, mm_to_px  # noqa: E402
from src.services.print_service import PrintService, available_printers  # noqa: E402
from src.services.settings_service import SettingsService  # noqa: E402


@pytest.fixture(scope="session")
def qt_app():
    app = QApplication.instance() or QApplication([])
    yield app


@pytest.fixture()
def service(qt_app, tmp_path):
    settings = SettingsService(tmp_path / "settings.json")
    return PrintService(settings, LabelRenderer(settings))


def test_available_printers_returns_list():
    assert isinstance(available_printers(), list)


def test_export_pdf_creates_file(service, tmp_path):
    path = tmp_path / "label.pdf"
    result = service.export_pdf(sample_label_data(), path)
    assert result.ok
    assert path.exists()
    assert path.stat().st_size > 1000
    assert path.read_bytes().startswith(b"%PDF")


def test_export_pdf_uses_custom_page_size(service, tmp_path):
    """PDF 페이지 크기가 설정된 라벨 크기(mm)와 일치해야 한다."""
    path = tmp_path / "size.pdf"
    service.export_pdf(sample_label_data(), path)
    content = path.read_bytes()
    # PDF 의 MediaBox 는 pt (1pt = 1/72 inch) 단위로 기록된다.
    import re

    match = re.search(rb"MediaBox\s*\[\s*0\s+0\s+([\d.]+)\s+([\d.]+)\s*\]", content)
    assert match, "MediaBox 를 찾지 못했습니다"
    width_pt = float(match.group(1))
    height_pt = float(match.group(2))
    expected_w = service.renderer.geometry.width_mm * 72.0 / 25.4
    expected_h = service.renderer.geometry.height_mm * 72.0 / 25.4
    assert width_pt == pytest.approx(expected_w, abs=1.5)
    assert height_pt == pytest.approx(expected_h, abs=1.5)


def test_export_pdf_after_changing_label_size(service, tmp_path):
    service.settings.update({"label_width_mm": 80.0, "label_height_mm": 62.5})
    service.renderer.refresh()
    path = tmp_path / "big.pdf"
    assert service.export_pdf(sample_label_data(), path).ok

    import re

    match = re.search(rb"MediaBox\s*\[\s*0\s+0\s+([\d.]+)\s+([\d.]+)\s*\]", path.read_bytes())
    assert float(match.group(1)) == pytest.approx(80.0 * 72.0 / 25.4, abs=1.5)


def test_print_target_rect_scales_with_dpi(service):
    geometry = service.renderer.geometry
    for dpi in (203.0, 300.0, 600.0):
        rect = service.renderer.target_rect_for_dpi(dpi)
        assert rect.width() == pytest.approx(mm_to_px(geometry.width_mm, dpi))
        assert rect.height() == pytest.approx(mm_to_px(geometry.height_mm, dpi))


def test_print_without_printer_returns_message(service, monkeypatch):
    monkeypatch.setattr("src.services.print_service.available_printers", lambda: [])
    result = service.print_label(sample_label_data(), show_dialog=False)
    assert result.ok is False
    assert "프린터" in result.message


def test_cancel_is_not_an_error(service, monkeypatch, qt_app):
    """인쇄 대화상자를 취소해도 오류로 처리하지 않는다."""
    monkeypatch.setattr("src.services.print_service.available_printers", lambda: ["가상프린터"])

    class FakeDialog:
        Accepted = 1

        def __init__(self, *args, **kwargs):
            pass

        def setWindowTitle(self, *_args):
            pass

        def exec(self):
            return 0  # Rejected

    monkeypatch.setattr("src.services.print_service.QPrintDialog", FakeDialog)
    result = service.print_label(sample_label_data(), show_dialog=True)
    assert result.ok is True
    assert result.cancelled is True
    assert "취소" in result.message
