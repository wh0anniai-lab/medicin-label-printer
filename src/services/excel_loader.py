"""data/usage, data/drugs 폴더의 xlsx 를 읽어 모델 목록으로 변환한다.

- 파일명, 시트명은 고정하지 않는다.
- 헤더 이름을 정규화해서 필요한 열을 자동 탐색한다.
- 원본 파일은 읽기 전용으로만 연다 (수정/저장하지 않는다).
- Microsoft Excel 이 설치되어 있지 않아도 동작한다 (openpyxl 만 사용).
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

from openpyxl import load_workbook

from ..models.drug_item import DrugItem
from ..models.usage_item import UsageItem
from ..utils.text_utils import collapse_spaces, normalize_header

log = logging.getLogger(__name__)

EXCEL_SUFFIXES = (".xlsx", ".xlsm")
#: 헤더를 찾기 위해 위에서부터 훑어볼 최대 행 수
HEADER_SCAN_ROWS = 20

# 열 이름 후보 (정규화된 형태로 비교한다: 공백 제거 + 소문자)
USAGE_CODE_HEADERS = ("용법코드", "용법cd", "코드", "code", "usagecode")
USAGE_NAME_HEADERS = ("용법명", "용법내용", "용법", "용법설명", "name", "usagename")
USAGE_TYPE_HEADERS = ("용법종류", "종류", "구분", "분류", "usagetype")

DRUG_CODE_HEADERS = ("약품코드", "제품코드", "약품cd", "코드", "code", "drugcode")
DRUG_NAME_HEADERS = ("한글명", "약품명", "제품명", "약품한글명", "name", "drugname")


class ExcelLoadError(Exception):
    """사용자에게 그대로 보여줄 수 있는 한국어 메시지를 담는 예외."""


@dataclass
class LoadResult:
    """한 폴더에 대한 로딩 결과."""

    items: List[Any] = field(default_factory=list)
    file_path: Optional[Path] = None
    sheet_name: str = ""
    skipped_rows: int = 0

    @property
    def file_name(self) -> str:
        return self.file_path.name if self.file_path else ""

    @property
    def count(self) -> int:
        return len(self.items)


# ---------------------------------------------------------------------------
# 파일 탐색
# ---------------------------------------------------------------------------
def find_excel_files(folder: Path) -> List[Path]:
    """폴더 안의 사용 가능한 엑셀 파일 목록. '~$' 임시 파일과 숨김 파일은 제외."""
    if not folder.exists():
        return []
    files = []
    for path in sorted(folder.iterdir()):
        if not path.is_file():
            continue
        if path.name.startswith("~$") or path.name.startswith("."):
            continue
        if path.suffix.lower() in EXCEL_SUFFIXES:
            files.append(path)
    return files


def pick_default_file(folder: Path) -> Path:
    """파일이 정확히 1개면 그 파일. 없으면 예외. 여러 개면 가장 최근 수정 파일."""
    files = find_excel_files(folder)
    if not files:
        raise ExcelLoadError(
            "'{}' 폴더에서 엑셀 파일(.xlsx)을 찾을 수 없습니다.".format(folder.name)
        )
    if len(files) == 1:
        return files[0]
    return max(files, key=lambda p: p.stat().st_mtime)


# ---------------------------------------------------------------------------
# 헤더 탐색
# ---------------------------------------------------------------------------
def _match_column(headers_norm: Sequence[str], candidates: Sequence[str]) -> int:
    """후보 이름과 정확히 일치하는 열을 먼저 찾고, 없으면 포함 관계로 찾는다."""
    for candidate in candidates:
        key = normalize_header(candidate)
        for index, header in enumerate(headers_norm):
            if header == key:
                return index
    for candidate in candidates:
        key = normalize_header(candidate)
        for index, header in enumerate(headers_norm):
            if header and key and key in header:
                return index
    return -1


def _find_header_row(
    rows: Sequence[Sequence[Any]],
    required: Sequence[Sequence[str]],
) -> Tuple[int, List[int], List[str]]:
    """헤더 행 인덱스와 required 각 항목에 대응하는 열 인덱스를 찾는다."""
    for row_index, row in enumerate(rows[:HEADER_SCAN_ROWS]):
        headers_norm = [normalize_header(cell) for cell in row]
        if not any(headers_norm):
            continue
        found = [_match_column(headers_norm, group) for group in required]
        if all(index >= 0 for index in found):
            headers = [collapse_spaces(cell) if cell is not None else "" for cell in row]
            return row_index, found, headers
    return -1, [], []


def _cell_text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return collapse_spaces(value)


def _read_sheet_rows(path: Path) -> List[Tuple[str, List[List[Any]]]]:
    """모든 시트를 (시트명, 행 목록) 으로 읽는다. 읽기 전용."""
    workbook = load_workbook(filename=str(path), read_only=True, data_only=True)
    try:
        result = []
        for sheet in workbook.worksheets:
            rows = [list(row) for row in sheet.iter_rows(values_only=True)]
            result.append((sheet.title, rows))
        return result
    finally:
        workbook.close()


# ---------------------------------------------------------------------------
# 로딩
# ---------------------------------------------------------------------------
def _load_generic(
    path: Path,
    required_groups: Sequence[Sequence[str]],
    optional_groups: Sequence[Sequence[str]],
    build,
    missing_message: str,
) -> LoadResult:
    try:
        sheets = _read_sheet_rows(path)
    except ExcelLoadError:
        raise
    except Exception as exc:  # openpyxl 이 던지는 다양한 예외를 사용자 메시지로 변환
        log.exception("엑셀 파일 읽기 실패: %s", path)
        raise ExcelLoadError(
            "'{}' 파일을 읽을 수 없습니다.\n파일이 열려 있거나 손상되었을 수 있습니다.\n({})".format(
                path.name, exc
            )
        )

    for sheet_name, rows in sheets:
        header_index, columns, headers = _find_header_row(rows, required_groups)
        if header_index < 0:
            continue

        headers_norm = [normalize_header(cell) for cell in rows[header_index]]
        optional_columns = [_match_column(headers_norm, group) for group in optional_groups]

        items: List[Any] = []
        skipped = 0
        for offset, row in enumerate(rows[header_index + 1 :], start=header_index + 2):
            values = [
                _cell_text(row[index]) if index < len(row) else "" for index in columns
            ]
            optional_values = [
                _cell_text(row[index]) if 0 <= index < len(row) else ""
                for index in optional_columns
            ]
            if not any(values):
                continue  # 완전히 빈 행은 조용히 건너뛴다
            raw: Dict[str, Any] = {}
            for col_index, header in enumerate(headers):
                if col_index < len(row):
                    raw[header or "col{}".format(col_index + 1)] = row[col_index]
            item = build(values, optional_values, offset, raw)
            if item is None:
                skipped += 1
                continue
            items.append(item)

        log.info(
            "엑셀 로딩 완료: file=%s sheet=%s rows=%d skipped=%d",
            path.name,
            sheet_name,
            len(items),
            skipped,
        )
        return LoadResult(items=items, file_path=path, sheet_name=sheet_name, skipped_rows=skipped)

    raise ExcelLoadError(missing_message.format(file=path.name))


def load_usages(path: Path) -> LoadResult:
    """용법 엑셀 로딩."""

    def build(values, optional_values, row_number, raw):
        code, name = values[0], values[1]
        if not code and not name:
            return None
        return UsageItem(
            usage_type=optional_values[0] if optional_values else "",
            usage_code=code,
            usage_name=name,
            row_number=row_number,
            raw=raw,
        )

    return _load_generic(
        path,
        required_groups=[USAGE_CODE_HEADERS, USAGE_NAME_HEADERS],
        optional_groups=[USAGE_TYPE_HEADERS],
        build=build,
        missing_message=(
            "'{file}' 에서 용법 데이터를 찾지 못했습니다.\n"
            "첫 행에 '용법코드' 와 '용법명' 열이 있어야 합니다."
        ),
    )


def load_drugs(path: Path) -> LoadResult:
    """약품 엑셀 로딩."""

    def build(values, optional_values, row_number, raw):
        code, name = values[0], values[1]
        if not code and not name:
            return None
        return DrugItem(drug_code=code, drug_name=name, row_number=row_number, raw=raw)

    return _load_generic(
        path,
        required_groups=[DRUG_CODE_HEADERS, DRUG_NAME_HEADERS],
        optional_groups=[],
        build=build,
        missing_message=(
            "'{file}' 에서 약품 데이터를 찾지 못했습니다.\n"
            "첫 행에 '약품코드' 와 '한글명' 열이 있어야 합니다."
        ),
    )
