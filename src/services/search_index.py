"""자동완성용 검색 인덱스.

수만 행까지 늘어나도 UI 가 멈추지 않도록,
정규화 문자열을 미리 계산해 두고 단순 substring 스캔 + 결과 개수 제한으로 처리한다.
"""

from __future__ import annotations

from typing import Any, Callable, List, NamedTuple, Sequence

from ..utils.text_utils import normalize_search


class IndexedItem(NamedTuple):
    item: Any
    code: str
    name: str
    code_norm: str
    name_norm: str


class SearchHit(NamedTuple):
    item: Any
    code: str
    name: str
    name_match: int  # 이름에서 검색어가 시작하는 위치 (-1 이면 매치 없음)
    code_match: int


class SearchIndex:
    """코드/이름 두 필드에 대한 부분 문자열 검색."""

    def __init__(
        self,
        items: Sequence[Any] = (),
        code_getter: Callable[[Any], str] = lambda x: "",
        name_getter: Callable[[Any], str] = lambda x: "",
    ) -> None:
        self._code_getter = code_getter
        self._name_getter = name_getter
        self._entries: List[IndexedItem] = []
        self.set_items(items)

    # ------------------------------------------------------------------
    def set_items(self, items: Sequence[Any]) -> None:
        entries = []
        for item in items:
            code = self._code_getter(item) or ""
            name = self._name_getter(item) or ""
            entries.append(
                IndexedItem(
                    item=item,
                    code=code,
                    name=name,
                    code_norm=normalize_search(code),
                    name_norm=normalize_search(name),
                )
            )
        self._entries = entries

    def __len__(self) -> int:
        return len(self._entries)

    @property
    def items(self) -> List[Any]:
        return [entry.item for entry in self._entries]

    # ------------------------------------------------------------------
    def search(self, query: str, limit: int = 200) -> List[SearchHit]:
        """검색어가 비어 있으면 앞에서부터 limit 개를 돌려준다.

        정렬 우선순위:
          1) 코드 앞부분 일치
          2) 이름 앞부분 일치
          3) 코드 중간 일치
          4) 이름 중간 일치 (일치 위치가 앞일수록 우선)
        """
        needle = normalize_search(query)
        if not needle:
            return [
                SearchHit(e.item, e.code, e.name, -1, -1) for e in self._entries[:limit]
            ]

        scored = []
        for entry in self._entries:
            code_pos = entry.code_norm.find(needle)
            name_pos = entry.name_norm.find(needle)
            if code_pos < 0 and name_pos < 0:
                continue
            if code_pos == 0:
                rank = 0
            elif name_pos == 0:
                rank = 1
            elif code_pos > 0:
                rank = 2
            else:
                rank = 3
            position = name_pos if name_pos >= 0 else code_pos
            scored.append(
                (rank, position, len(entry.name), entry.name_norm, SearchHit(
                    entry.item, entry.code, entry.name, name_pos, code_pos
                ))
            )
            if len(scored) > limit * 8:
                # 지나치게 많은 후보를 모으지 않는다 (대용량 데이터 보호)
                break

        scored.sort(key=lambda t: (t[0], t[1], t[2], t[3]))
        return [entry[4] for entry in scored[:limit]]


def build_usage_index(items: Sequence[Any]) -> SearchIndex:
    return SearchIndex(items, lambda x: x.usage_code, lambda x: x.usage_name)


def build_drug_index(items: Sequence[Any]) -> SearchIndex:
    return SearchIndex(items, lambda x: x.drug_code, lambda x: x.drug_name)
