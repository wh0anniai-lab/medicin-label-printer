"""통조제 라벨 출력 프로그램 실행 파일.

    python main.py
"""

from __future__ import annotations

import sys
from pathlib import Path

# PyInstaller 로 묶었을 때와 소스 실행 모두에서 src 패키지를 찾을 수 있게 한다.
ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.app import run  # noqa: E402

if __name__ == "__main__":
    sys.exit(run())
