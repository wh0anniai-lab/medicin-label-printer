"""애플리케이션 진입점."""

from __future__ import annotations

import logging
import sys

from PySide6.QtWidgets import QApplication, QMessageBox

from . import paths
from .logging_setup import install_excepthook, setup_logging
from .services.data_store import DataStore
from .services.settings_service import SettingsService
from .ui.main_window import MainWindow

log = logging.getLogger(__name__)


def run(argv=None) -> int:
    paths.ensure_runtime_dirs()
    setup_logging()
    log.info("프로그램 시작 (base_dir=%s, frozen=%s)", paths.base_dir(), paths.is_frozen())

    app = QApplication(argv if argv is not None else sys.argv)
    app.setApplicationName("MedicineLabelPrinter")
    app.setOrganizationName("MedicineLabelPrinter")

    def show_error(message: str) -> None:
        QMessageBox.critical(
            None,
            "오류가 발생했습니다",
            "예상하지 못한 오류가 발생했습니다.\n"
            "프로그램은 계속 사용할 수 있습니다.\n"
            "자세한 내용은 logs/app.log 를 확인해 주세요.\n\n{}".format(message),
        )

    install_excepthook(show_error)

    settings = SettingsService()
    store = DataStore()

    window = MainWindow(settings, store)
    window.show()
    exit_code = app.exec()
    log.info("프로그램 종료 (code=%s)", exit_code)
    return exit_code
