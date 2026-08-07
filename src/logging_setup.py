"""logs/app.log 로깅 설정과 전역 예외 처리.

라벨 내용/환자 정보는 기록하지 않는다. 개수, 파일명, 프린터명만 남긴다.
"""

from __future__ import annotations

import logging
import logging.handlers
import sys
import traceback
from typing import Callable, Optional

from . import paths

_LOG_FORMAT = "%(asctime)s [%(levelname)s] %(name)s: %(message)s"


def setup_logging(level: int = logging.INFO) -> logging.Logger:
    paths.ensure_runtime_dirs()
    root = logging.getLogger()
    root.setLevel(level)

    # 중복 핸들러 방지 (테스트에서 여러 번 호출될 수 있다)
    for handler in list(root.handlers):
        root.removeHandler(handler)

    formatter = logging.Formatter(_LOG_FORMAT)
    try:
        file_handler = logging.handlers.RotatingFileHandler(
            str(paths.log_file()), maxBytes=1_000_000, backupCount=3, encoding="utf-8"
        )
        file_handler.setFormatter(formatter)
        root.addHandler(file_handler)
    except Exception:  # 로그 파일을 못 만들어도 프로그램은 계속 동작해야 한다
        pass

    stream_handler = logging.StreamHandler(stream=sys.stderr)
    stream_handler.setFormatter(formatter)
    root.addHandler(stream_handler)
    return root


def install_excepthook(on_error: Optional[Callable[[str], None]] = None) -> None:
    """예상하지 못한 예외로 프로그램이 즉시 종료되지 않게 한다."""
    log = logging.getLogger("excepthook")

    def handle(exc_type, exc_value, exc_tb):
        if issubclass(exc_type, KeyboardInterrupt):
            sys.__excepthook__(exc_type, exc_value, exc_tb)
            return
        log.error(
            "처리되지 않은 예외:\n%s",
            "".join(traceback.format_exception(exc_type, exc_value, exc_tb)),
        )
        if on_error is not None:
            try:
                on_error(str(exc_value))
            except Exception:
                log.exception("오류 안내 표시 실패")

    sys.excepthook = handle
