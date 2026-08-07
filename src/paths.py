"""실행 위치와 무관하게 data/config/logs 폴더를 찾기 위한 경로 유틸.

PyInstaller 로 묶은 exe 에서는 exe 파일이 있는 폴더를,
소스에서 실행할 때는 프로젝트 루트를 기준으로 한다.
한글/공백이 포함된 Windows 경로에서도 동작하도록 pathlib 만 사용한다.
"""

from __future__ import annotations

import sys
from pathlib import Path


def is_frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def base_dir() -> Path:
    """data / config / logs 폴더의 부모가 되는 기준 폴더."""
    if is_frozen():
        # exe 옆에 data, config, logs 를 둔다.
        return Path(sys.executable).resolve().parent
    # src/paths.py -> src -> 프로젝트 루트
    return Path(__file__).resolve().parent.parent


def config_dir() -> Path:
    return base_dir() / "config"


def settings_path() -> Path:
    return config_dir() / "settings.json"


def data_dir() -> Path:
    return base_dir() / "data"


def usage_dir() -> Path:
    return data_dir() / "usage"


def drugs_dir() -> Path:
    return data_dir() / "drugs"


def logs_dir() -> Path:
    return base_dir() / "logs"


def log_file() -> Path:
    return logs_dir() / "app.log"


def ensure_runtime_dirs() -> None:
    """필요한 폴더가 없으면 만들어 둔다 (엑셀 파일은 만들지 않는다)."""
    for path in (config_dir(), usage_dir(), drugs_dir(), logs_dir()):
        path.mkdir(parents=True, exist_ok=True)
