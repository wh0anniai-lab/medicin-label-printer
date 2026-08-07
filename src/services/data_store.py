"""두 폴더의 엑셀 데이터를 담고 새로고침하는 저장소."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import List, Optional

from .. import paths
from .excel_loader import ExcelLoadError, LoadResult, load_drugs, load_usages, pick_default_file
from .search_index import SearchIndex, build_drug_index, build_usage_index

log = logging.getLogger(__name__)


@dataclass
class DataStatus:
    usage_count: int = 0
    drug_count: int = 0
    usage_file: str = ""
    drug_file: str = ""
    usage_sheet: str = ""
    drug_sheet: str = ""
    loaded_at: Optional[datetime] = None
    errors: List[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.errors and self.usage_count > 0 and self.drug_count > 0

    def summary(self) -> str:
        if self.errors:
            return "데이터 오류: " + " / ".join(self.errors)
        time_text = self.loaded_at.strftime("%Y-%m-%d %H:%M:%S") if self.loaded_at else "-"
        return (
            "용법 {usage}건 ({usage_file}) · 약품 {drug}건 ({drug_file}) · 갱신 {time}"
        ).format(
            usage=self.usage_count,
            usage_file=self.usage_file or "없음",
            drug=self.drug_count,
            drug_file=self.drug_file or "없음",
            time=time_text,
        )


class DataStore:
    def __init__(self, usage_folder: Optional[Path] = None, drugs_folder: Optional[Path] = None) -> None:
        self.usage_folder = Path(usage_folder) if usage_folder else paths.usage_dir()
        self.drugs_folder = Path(drugs_folder) if drugs_folder else paths.drugs_dir()
        self.usage_index: SearchIndex = build_usage_index([])
        self.drug_index: SearchIndex = build_drug_index([])
        self.status = DataStatus()
        #: 여러 파일 중 사용자가 고른 파일 (None 이면 자동 선택)
        self.usage_file_override: Optional[Path] = None
        self.drug_file_override: Optional[Path] = None

    # ------------------------------------------------------------------
    def reload(self) -> DataStatus:
        status = DataStatus(loaded_at=datetime.now())

        usage_result = self._load_one(
            folder=self.usage_folder,
            override=self.usage_file_override,
            loader=load_usages,
            label="용법",
            status=status,
        )
        if usage_result:
            self.usage_index = build_usage_index(usage_result.items)
            status.usage_count = usage_result.count
            status.usage_file = usage_result.file_name
            status.usage_sheet = usage_result.sheet_name
        else:
            self.usage_index = build_usage_index([])

        drug_result = self._load_one(
            folder=self.drugs_folder,
            override=self.drug_file_override,
            loader=load_drugs,
            label="약품",
            status=status,
        )
        if drug_result:
            self.drug_index = build_drug_index(drug_result.items)
            status.drug_count = drug_result.count
            status.drug_file = drug_result.file_name
            status.drug_sheet = drug_result.sheet_name
        else:
            self.drug_index = build_drug_index([])

        self.status = status
        log.info(
            "데이터 새로고침: 용법 %d건(%s), 약품 %d건(%s), 오류 %d건",
            status.usage_count,
            status.usage_file,
            status.drug_count,
            status.drug_file,
            len(status.errors),
        )
        return status

    # ------------------------------------------------------------------
    def _load_one(self, folder: Path, override, loader, label: str, status: DataStatus) -> Optional[LoadResult]:
        try:
            path = Path(override) if override else pick_default_file(folder)
            if not path.exists():
                raise ExcelLoadError("'{}' 파일을 찾을 수 없습니다.".format(path.name))
            log.info("%s 엑셀 읽는 중: %s", label, path)
            return loader(path)
        except ExcelLoadError as exc:
            status.errors.append(str(exc))
            log.warning("%s 데이터 로딩 실패: %s", label, exc)
        except Exception as exc:
            status.errors.append("{} 데이터를 읽는 중 오류가 발생했습니다. ({})".format(label, exc))
            log.exception("%s 데이터 로딩 중 예기치 못한 오류", label)
        return None
