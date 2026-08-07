from __future__ import annotations

import os
import sys
from pathlib import Path

# 테스트는 화면 없이 실행한다 (CI / 원격 접속 환경 대응).
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
