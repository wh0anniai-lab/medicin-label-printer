"""문자열 정규화 / 검색 / 라벨 문구 가공 유틸."""

from __future__ import annotations

import re
import unicodedata
from typing import List, Tuple

_WS_RE = re.compile(r"\s+")

# 라벨 2행에서 제거할 마지막 어미
TRAILING_WORD = "복용"


def collapse_spaces(text: str) -> str:
    """앞뒤 공백 제거 + 연속 공백 1칸으로 정규화. 줄바꿈/탭도 공백 취급."""
    if text is None:
        return ""
    return _WS_RE.sub(" ", str(text)).strip()


def normalize_header(text: object) -> str:
    """엑셀 헤더 비교용 정규화: 공백/줄바꿈 전부 제거 + 소문자 + NFKC."""
    if text is None:
        return ""
    value = unicodedata.normalize("NFKC", str(text))
    return _WS_RE.sub("", value).strip().lower()


def normalize_search(text: object) -> str:
    """검색 비교용 정규화: NFKC + 소문자 + 연속 공백 정리 + 앞뒤 공백 제거."""
    if text is None:
        return ""
    value = unicodedata.normalize("NFKC", str(text))
    return collapse_spaces(value).lower()


def strip_trailing_dose_word(usage_name: object, word: str = TRAILING_WORD) -> str:
    """용법명 문자열 '마지막'에 붙은 "복용" 과 그 앞 공백만 제거한다.

    >>> strip_trailing_dose_word("매 식사 직후 복용")
    '매 식사 직후'
    >>> strip_trailing_dose_word("복용 전 확인 후 복용")
    '복용 전 확인 후'
    >>> strip_trailing_dose_word("복용")
    ''
    문자열 중간에 쓰인 "복용" 은 건드리지 않는다.
    """
    text = collapse_spaces(usage_name)
    if not text:
        return ""
    if text.endswith(word):
        text = text[: -len(word)]
        text = text.rstrip()
    return text


def find_match_span(haystack_norm: str, needle_norm: str) -> Tuple[int, int]:
    """정규화된 문자열에서 검색어 위치 (start, end). 없으면 (-1, -1)."""
    if not needle_norm:
        return (-1, -1)
    idx = haystack_norm.find(needle_norm)
    if idx < 0:
        return (-1, -1)
    return (idx, idx + len(needle_norm))


def highlight_html(text: str, needle_norm: str) -> str:
    """검색어가 포함된 부분을 <b> 로 감싼 HTML 을 만든다.

    정규화 과정에서 길이가 달라질 수 있으므로, 길이가 보존되는 경우에만
    강조하고 아니면 원문을 그대로 이스케이프해서 돌려준다.
    """
    from html import escape

    if not text:
        return ""
    if not needle_norm:
        return escape(text)

    lowered = text.lower()
    idx = lowered.find(needle_norm)
    if idx < 0:
        # 공백 정규화가 필요한 경우: 정규화 문자열에서 다시 시도
        norm = normalize_search(text)
        if len(norm) == len(text.strip()) and text == text.strip():
            idx = norm.find(needle_norm)
        if idx < 0:
            return escape(text)
    end = idx + len(needle_norm)
    return "{}<b>{}</b>{}".format(
        escape(text[:idx]), escape(text[idx:end]), escape(text[end:])
    )


def split_amount_and_unit(text: object) -> Tuple[str, str]:
    """'2정' -> ('2', '정'),  '15ml' -> ('15', 'ml'),  '0.5 정' -> ('0.5', '정').

    숫자 부분이 없으면 ('', 원문) 을 돌려준다.
    """
    raw = collapse_spaces(text)
    if not raw:
        return ("", "")
    m = re.match(r"^\s*(\d+(?:\.\d+)?)\s*(.*)$", raw)
    if not m:
        return ("", raw)
    return (m.group(1), m.group(2).strip())


#: 약품명 본체가 이 길이 이상이면 뒤쪽 정보를 다음 줄로 내린다 (v0.2 §24)
DEFAULT_DRUG_WRAP_LENGTH = 11

#: 약품명 본체의 끝을 판단하는 패턴: '정' 바로 뒤에 공백
_DRUG_NAME_END_RE = re.compile(r"정\s")


def split_drug_name(drug_name: object) -> Tuple[str, str]:
    """'정' + 공백 이 처음 나타나는 위치로 약품명 본체와 나머지를 나눈다 (v0.2 §23).

    >>> split_drug_name("엔트레스토필름코팅정 50mg")
    ('엔트레스토필름코팅정', '50mg')
    >>> split_drug_name("시럽병 100ml")
    ('시럽병 100ml', '')

    문자열 중간의 '정' 이라도 뒤가 공백이 아니면 끝으로 보지 않는다.
    패턴이 없으면 (원본, '') 을 돌려준다 — 오류로 처리하지 않는다 (v0.2 §26).
    """
    text = collapse_spaces(drug_name)
    if not text:
        return ("", "")
    match = _DRUG_NAME_END_RE.search(text)
    if not match:
        return (text, "")
    # match.start() 는 '정' 의 위치이므로 +1 해야 '정' 까지 포함된다.
    end = match.start() + 1
    return (text[:end], text[end:].strip())


def drug_display_lines(
    drug_name: object, wrap_length: int = DEFAULT_DRUG_WRAP_LENGTH
) -> List[str]:
    """라벨에 표시할 약품 줄 목록 (1줄 또는 2줄) — 원본 문자열은 수정하지 않는다.

    v0.2 §24: 약품명 본체가 wrap_length 글자 이상이면 나머지를 다음 줄로 내린다.
    v0.2 §25: 그보다 짧으면 한 줄을 유지한다.
    v0.2 §26: '정 ' 패턴이 없으면 임의 위치에서 자르지 않고 한 줄로 둔다.
    """
    text = collapse_spaces(drug_name)
    if not text:
        return [""]
    head, tail = split_drug_name(text)
    if not tail:
        return [text]
    try:
        threshold = int(wrap_length)
    except (TypeError, ValueError):
        threshold = DEFAULT_DRUG_WRAP_LENGTH
    if len(head) >= threshold:
        return [head, tail]
    return [text]


def dedupe_preserve_order(values: List[str]) -> List[str]:
    seen = set()
    out: List[str] = []
    for v in values:
        if v and v not in seen:
            seen.add(v)
            out.append(v)
    return out
