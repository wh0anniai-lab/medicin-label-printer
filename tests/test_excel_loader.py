from __future__ import annotations

from pathlib import Path

import pytest
from openpyxl import Workbook

from src.services.excel_loader import (
    ExcelLoadError,
    find_excel_files,
    load_drugs,
    load_usages,
    pick_default_file,
)

REFERENCE_DIR = Path(__file__).resolve().parent.parent / "references"


# ---------------------------------------------------------------------------
# 임시 엑셀 만들기
# ---------------------------------------------------------------------------
def write_xlsx(path: Path, sheet_name: str, rows) -> Path:
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = sheet_name
    for row in rows:
        sheet.append(list(row))
    workbook.save(str(path))
    return path


@pytest.fixture()
def usage_file(tmp_path: Path) -> Path:
    return write_xlsx(
        tmp_path / "아무이름이나.xlsx",
        "임의시트",
        [
            ["용법종류", "용법코드", "용법명"],
            ["내복약용법", "1BA", "아침 식전 30분 복용"],
            ["내복약용법", "1BI", "아침 식사 직후 복용"],
            ["내복약용법", "3PI", "매 식사 직후 복용"],
        ],
    )


@pytest.fixture()
def drug_file(tmp_path: Path) -> Path:
    return write_xlsx(
        tmp_path / "drugs_2026.xlsx",
        "sheet-이름-변경됨",
        [
            ["약품코드", "한글명"],
            ["100BT", "시럽병 100ml"],
            ["7PAX", "팍스로비드정(3정/set)"],
        ],
    )


# ---------------------------------------------------------------------------
# 파일 탐색
# ---------------------------------------------------------------------------
def test_find_excel_files_skips_temp_files(tmp_path: Path):
    write_xlsx(tmp_path / "a.xlsx", "s", [["약품코드", "한글명"]])
    (tmp_path / "~$a.xlsx").write_text("temp", encoding="utf-8")
    (tmp_path / "메모.txt").write_text("x", encoding="utf-8")
    files = find_excel_files(tmp_path)
    assert [f.name for f in files] == ["a.xlsx"]


def test_find_excel_files_missing_folder(tmp_path: Path):
    assert find_excel_files(tmp_path / "없는폴더") == []


def test_pick_default_file_raises_when_empty(tmp_path: Path):
    with pytest.raises(ExcelLoadError) as exc:
        pick_default_file(tmp_path)
    assert "엑셀 파일" in str(exc.value)


def test_pick_default_file_single(tmp_path: Path, drug_file: Path):
    target = tmp_path / "only.xlsx"
    write_xlsx(target, "s", [["약품코드", "한글명"], ["A", "가"]])
    assert pick_default_file(tmp_path).name == "only.xlsx"


# ---------------------------------------------------------------------------
# 로딩 (파일명 / 시트명 비고정)
# ---------------------------------------------------------------------------
def test_load_usages_any_file_and_sheet_name(usage_file: Path):
    result = load_usages(usage_file)
    assert result.count == 3
    assert result.sheet_name == "임의시트"
    first = result.items[0]
    assert first.usage_code == "1BA"
    assert first.usage_name == "아침 식전 30분 복용"
    assert first.usage_type == "내복약용법"
    assert first.label_text == "아침 식전 30분"
    assert first.raw  # 원본 행 보존


def test_load_drugs_any_file_and_sheet_name(drug_file: Path):
    result = load_drugs(drug_file)
    assert result.count == 2
    assert result.items[1].drug_code == "7PAX"
    assert result.items[1].drug_name == "팍스로비드정(3정/set)"


def test_headers_with_spaces_and_newlines(tmp_path: Path):
    path = write_xlsx(
        tmp_path / "b.xlsx",
        "x",
        [[" 약품 코드 ", "한글명\n"], ["A1", "가나다"]],
    )
    result = load_drugs(path)
    assert result.count == 1
    assert result.items[0].drug_code == "A1"


def test_header_not_on_first_row(tmp_path: Path):
    path = write_xlsx(
        tmp_path / "c.xlsx",
        "x",
        [
            ["약품 목록 (2026년)", None],
            [None, None],
            ["약품코드", "한글명"],
            ["A1", "가나다"],
        ],
    )
    result = load_drugs(path)
    assert result.count == 1


def test_blank_rows_are_skipped(tmp_path: Path):
    path = write_xlsx(
        tmp_path / "d.xlsx",
        "x",
        [["약품코드", "한글명"], ["A1", "가"], [None, None], ["", ""], ["B2", "나"]],
    )
    assert load_drugs(path).count == 2


def test_numeric_code_is_read_as_text(tmp_path: Path):
    path = write_xlsx(tmp_path / "e.xlsx", "x", [["약품코드", "한글명"], [12345, "가"]])
    assert load_drugs(path).items[0].drug_code == "12345"


def test_missing_columns_raises_friendly_error(tmp_path: Path):
    path = write_xlsx(tmp_path / "f.xlsx", "x", [["이름", "값"], ["a", "b"]])
    with pytest.raises(ExcelLoadError) as exc:
        load_drugs(path)
    message = str(exc.value)
    assert "약품코드" in message and "한글명" in message


def test_second_sheet_is_used_when_first_has_no_headers(tmp_path: Path):
    from openpyxl import Workbook

    path = tmp_path / "g.xlsx"
    workbook = Workbook()
    first = workbook.active
    first.title = "메모"
    first.append(["설명", "이 파일은 약품 목록입니다"])
    second = workbook.create_sheet("데이터")
    second.append(["약품코드", "한글명"])
    second.append(["A1", "가나다"])
    workbook.save(str(path))

    result = load_drugs(path)
    assert result.sheet_name == "데이터"
    assert result.count == 1


# ---------------------------------------------------------------------------
# 실제 제공된 참고 파일
# ---------------------------------------------------------------------------
@pytest.mark.skipif(not REFERENCE_DIR.exists(), reason="references 폴더가 없습니다")
def test_reference_usage_file():
    path = REFERENCE_DIR / "용법내역.xlsx"
    if not path.exists():
        pytest.skip("참고 용법 파일 없음")
    result = load_usages(path)
    assert result.sheet_name == "용법리스트"
    assert result.count == 207
    codes = {item.usage_code for item in result.items}
    assert "1BI" in codes


@pytest.mark.skipif(not REFERENCE_DIR.exists(), reason="references 폴더가 없습니다")
def test_reference_drug_file():
    path = REFERENCE_DIR / "약품정보.xlsx"
    if not path.exists():
        pytest.skip("참고 약품 파일 없음")
    result = load_drugs(path)
    assert result.sheet_name == "see"
    assert result.count == 743
    names = {item.drug_code: item.drug_name for item in result.items}
    assert names["7PAX"] == "팍스로비드정(3정/set)"


def test_original_file_is_not_modified(drug_file: Path):
    before = drug_file.stat().st_mtime_ns
    digest_before = drug_file.read_bytes()
    load_drugs(drug_file)
    assert drug_file.stat().st_mtime_ns == before
    assert drug_file.read_bytes() == digest_before
