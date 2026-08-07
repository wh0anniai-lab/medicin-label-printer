from __future__ import annotations

from src.models.drug_item import DrugItem
from src.models.usage_item import UsageItem
from src.services.search_index import build_drug_index, build_usage_index

USAGES = [
    UsageItem(usage_code="1BA", usage_name="아침 식전 30분 복용"),
    UsageItem(usage_code="1BI", usage_name="아침 식사 직후 복용"),
    UsageItem(usage_code="1BP", usage_name="아침 식후 30분 복용"),
    UsageItem(usage_code="3PI", usage_name="매 식사 직후 복용"),
    UsageItem(usage_code="PRN", usage_name="필요시 복용"),
]

DRUGS = [
    DrugItem(drug_code="100BT", drug_name="시럽병 100ml"),
    DrugItem(drug_code="7PAX", drug_name="팍스로비드정(3정/set)"),
    DrugItem(drug_code="SEM800", drug_name="세머원정 800mg"),
]


def names(hits):
    return [hit.name for hit in hits]


def test_middle_substring_search_korean():
    index = build_usage_index(USAGES)
    result = names(index.search("직후"))
    assert "아침 식사 직후 복용" in result
    assert "매 식사 직후 복용" in result
    assert "필요시 복용" not in result


def test_search_by_code():
    index = build_usage_index(USAGES)
    hits = index.search("1BI")
    assert hits[0].code == "1BI"


def test_code_search_is_case_insensitive():
    index = build_usage_index(USAGES)
    assert index.search("1bi")[0].code == "1BI"


def test_search_all_matching_word():
    index = build_usage_index(USAGES)
    assert len(index.search("식사")) == 2


def test_code_prefix_ranks_first():
    index = build_drug_index(DRUGS)
    hits = index.search("7PAX")
    assert hits[0].code == "7PAX"


def test_name_search_with_numbers_and_parens():
    index = build_drug_index(DRUGS)
    assert names(index.search("(3정"))[0] == "팍스로비드정(3정/set)"
    assert names(index.search("800mg"))[0] == "세머원정 800mg"
    assert names(index.search("100ml"))[0] == "시럽병 100ml"


def test_empty_query_returns_head():
    index = build_drug_index(DRUGS)
    assert len(index.search("", limit=2)) == 2
    assert index.search("   ", limit=10)


def test_no_match():
    index = build_drug_index(DRUGS)
    assert index.search("존재하지않는약") == []


def test_limit_is_respected():
    items = [DrugItem(drug_code="C%04d" % i, drug_name="테스트약품 %d" % i) for i in range(5000)]
    index = build_drug_index(items)
    hits = index.search("테스트", limit=50)
    assert len(hits) == 50


def test_large_dataset_is_fast():
    import time

    items = [DrugItem(drug_code="C%05d" % i, drug_name="약품이름 %d 정" % i) for i in range(50000)]
    index = build_drug_index(items)
    start = time.time()
    index.search("약품이름 1234", limit=200)
    assert time.time() - start < 1.0


def test_whitespace_normalized_search():
    items = [DrugItem(drug_code="A", drug_name="세머원정   800mg")]
    index = build_drug_index(items)
    assert len(index.search("세머원정 800mg")) == 1


def test_set_items_replaces_data():
    index = build_drug_index(DRUGS)
    assert len(index) == 3
    index.set_items([])
    assert len(index) == 0
    assert index.search("시럽") == []
