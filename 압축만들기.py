"""배포용 압축 파일을 만듭니다. 이 파일을 두 번 클릭하세요.

프로젝트 폴더를 통째로 압축하면 .venv (약 1GB) 때문에 파일이 매우 커집니다.
.venv 는 각 PC 에서 run_windows.bat 이 새로 만들기 때문에 압축에 넣을 필요가 없습니다.

만들어지는 파일 (프로젝트 폴더 바로 바깥에 생성):

  medicin-label-printer-실행용.zip   USB / 클라우드로 옮길 때
  medicin-label-printer-메일용.zip   메일로 보낼 때 (.bat -> .bat.txt)
"""

from __future__ import annotations

import os
import unicodedata
import zipfile
from pathlib import Path

PROJECT = Path(__file__).resolve().parent
OUT_DIR = PROJECT.parent
NAME = PROJECT.name

#: 압축에서 제외할 폴더 (여기에 용량의 99% 가 들어 있다)
EXCLUDE_DIRS = {
    ".venv",  # 가상환경 — 약 1GB, 각 PC 에서 새로 만들어야 한다
    "venv",
    "env",
    "build",  # PyInstaller 중간 산출물
    "dist",  # PyInstaller 결과물 (exe)
    ".git",  # 형상관리 기록
    "__pycache__",  # 파이썬 캐시
    ".pytest_cache",
    ".idea",
    ".vscode",
    ".claude",
    "logs",  # 실행 기록
}

#: 압축에서 제외할 파일
EXCLUDE_FILES = {".DS_Store", "Thumbs.db"}

#: 메일이 차단하는 실행 스크립트 (메일용 압축본에서 .txt 를 덧붙인다)
SCRIPTS = ["run_windows.bat", "build_windows.bat", "test_windows.bat"]

MAIL_HEADER = """========================================================
 !! 압축을 푼 뒤 가장 먼저 할 일 !!
========================================================

메일 서비스가 실행 스크립트(.bat)를 차단하기 때문에
아래 3개 파일 이름 끝에 .txt 를 붙여 두었습니다.

압축을 푼 다음, 아래 3개 파일 이름에서 끝의 " .txt " 를 지우세요.

    run_windows.bat.txt     ->  run_windows.bat
    build_windows.bat.txt   ->  build_windows.bat
    test_windows.bat.txt    ->  test_windows.bat

[더 쉬운 방법]
  같이 들어 있는  이름복구.py  를 두 번 클릭하면 자동으로 바꿔 줍니다.
  (Python 을 먼저 설치한 뒤 실행하세요)

[확장자가 안 보이면]
  탐색기 상단 [보기] > [파일 확장명] 체크

"""

RENAMER = '''"""메일 전송용으로 .txt 가 붙은 실행 스크립트의 이름을 되돌립니다."""

from pathlib import Path

folder = Path(__file__).resolve().parent
changed = []
for name in ["run_windows.bat", "build_windows.bat", "test_windows.bat"]:
    source = folder / (name + ".txt")
    if source.exists():
        source.replace(folder / name)
        changed.append(name)

if changed:
    print("이름을 되돌렸습니다:")
    for name in changed:
        print("  -", name)
    print()
    print("이제 run_windows.bat 을 두 번 클릭하세요.")
else:
    print("바꿀 파일이 없습니다. 이미 정리된 상태입니다.")

try:
    input("\\n엔터를 누르면 창이 닫힙니다...")
except (EOFError, KeyboardInterrupt):
    pass
'''


def collect_files() -> list:
    """제외 규칙을 적용해 압축할 파일 목록을 만든다."""
    found = []
    for dirpath, dirnames, filenames in os.walk(PROJECT):
        dirnames[:] = [d for d in dirnames if d not in EXCLUDE_DIRS]
        for name in filenames:
            if name in EXCLUDE_FILES or name.endswith(".pyc") or name.startswith("~$"):
                continue
            if name.endswith(".zip"):  # 이전에 만든 압축본은 넣지 않는다
                continue
            found.append(Path(dirpath) / name)
    return sorted(found)


def archive_name(path: Path) -> str:
    """압축 안에서 쓸 경로. 한글 파일명은 NFC 로 정규화해야 Windows 에서 안 깨진다."""
    return unicodedata.normalize("NFC", str(Path(NAME) / path.relative_to(PROJECT)))


def build_direct(files: list, target: Path) -> None:
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for path in files:
            zf.write(path, archive_name(path))
        zf.writestr(NAME + "/logs/", "")  # 빈 logs 폴더 유지


def build_mail(source: Path, target: Path) -> None:
    """실행용 압축본을 읽어 .bat 만 .bat.txt 로 바꿔 다시 담는다."""
    with zipfile.ZipFile(source) as src, zipfile.ZipFile(
        target, "w", zipfile.ZIP_DEFLATED, compresslevel=6
    ) as out:
        for info in src.infolist():
            name = info.filename
            data = src.read(name) if not name.endswith("/") else b""
            if Path(name).name in SCRIPTS:
                out.writestr(name + ".txt", data)
            elif name.endswith("시작하기.txt"):
                out.writestr(name, MAIL_HEADER.replace("\n", "\r\n").encode("utf-8") + data)
            else:
                out.writestr(name, data)
        out.writestr(NAME + "/이름복구.py", RENAMER)


def megabytes(path: Path) -> str:
    size = path.stat().st_size
    if size < 1024 * 1024:
        return "{:.1f} KB".format(size / 1024)
    return "{:.1f} MB".format(size / 1024 / 1024)


def main() -> None:
    print("프로젝트 폴더:", PROJECT)
    print("제외하는 폴더:", ", ".join(sorted(EXCLUDE_DIRS)))
    print()

    files = collect_files()
    print("압축할 파일: {}개".format(len(files)))

    direct = OUT_DIR / "{}-실행용.zip".format(NAME)
    mail = OUT_DIR / "{}-메일용.zip".format(NAME)

    build_direct(files, direct)
    print("  만들었습니다:", direct.name, "({})".format(megabytes(direct)))

    build_mail(direct, mail)
    print("  만들었습니다:", mail.name, "({})".format(megabytes(mail)))

    print()
    print("두 파일 모두 아래 폴더에 있습니다:")
    print("  ", OUT_DIR)

    try:
        input("\n엔터를 누르면 창이 닫힙니다...")
    except (EOFError, KeyboardInterrupt):
        pass


if __name__ == "__main__":
    main()
