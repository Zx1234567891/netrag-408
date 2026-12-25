import sys
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from netrag.corpus import load_corpus
from netrag.retrieval import HybridRetriever, rewrite_query


def exam(year):
    return {"id": f"{year}_36", "year": year, "kind": "exam", "question": "ARP 地址解析", "tags": ["ARP"]}


def test_explicit_and_filtered_question_numbers():
    index = HybridRetriever([exam(2020), exam(2021)])
    for query in ("2020年408计算机网络第36题", "２０２０ 年计网真题 第 ３６ 题", "第 36 题", "#36", "36"):
        result = index.search(query, year=2020)
        assert result["query_info"]["exam_id"] == "2020_36"
        assert [r["document"]["id"] for r in result["results"]] == ["2020_36"]
        assert result["results"][0]["channels"] == ["exact"]
    assert not index.search("2021年计网第36题", year=2020)["results"]
    assert not index.search("第 37 题", year=2020)["results"]
    assert rewrite_query("第36题")["exam_id"] is None
    for query in ("给第 36 个主机分配 IP", "2020-12-01", "36 字节的报文"):
        assert rewrite_query(query, year=2020)["exam_id"] is None


def test_common_abbreviations_and_terms_retrieve_the_right_concept():
    index = HybridRetriever(load_corpus(demo=True).documents)
    for query, key in (
        ("数据封装", "encapsulation"), ("奈氏定理", "nyquist"), ("香农极限", "shannon"),
        ("停等 ARQ", "stop-and-wait"), ("go back n", "gbn-sr"), ("CSMA-CD", "ethernet-collision"),
        ("如何划分子网", "subnet-cidr"), ("TCP 滑窗", "tcp-flow"), ("TIME-WAIT", "tcp-close"),
        ("协商缓存", "http-cache"),
    ):
        hits = index.search(query)["results"]
        assert "concept-" + key in [hit["document"]["id"] for hit in hits], query


def test_broad_section_tag_does_not_earn_a_content_match_boost():
    index = HybridRetriever([
        {"id": "tag-only", "question": "以太网交换机如何转发？", "tags": ["CSMA/CD与以太网"]},
        {"id": "direct", "question": "以太网 CSMA/CD 如何检测冲突？"},
    ])
    hits = index.search("CSMA/CD")["results"]
    assert [hit["document"]["id"] for hit in hits] == ["direct", "tag-only"]
    tag_only = hits[-1]
    expected_rrf = sum(1 / (60 + tag_only[key]) for key in ("bm25_rank", "dense_rank"))
    assert tag_only["fused_score"] == pytest.approx(expected_rrf, abs=1e-6)


def test_reranker_caches_only_valid_scores_for_identical_inputs(monkeypatch):
    # Exercise the configured model path without downloading optional dependencies.
    model = Mock()
    model.predict.side_effect = [RuntimeError("transient error"), [float("nan"), .4], [.8, .4], [.3]]
    monkeypatch.setitem(sys.modules, "sentence_transformers", SimpleNamespace(CrossEncoder=Mock(return_value=model)))
    monkeypatch.setitem(sys.modules, "torch.nn", SimpleNamespace(Sigmoid=Mock()))
    index = HybridRetriever([exam(2020), exam(2021)], reranker_model="test-model")
    for _ in range(2):
        assert all(hit["rerank_score"] is None for hit in index.search("ARP")["results"])
    first = index.search("ARP")["results"]
    assert first[0]["rerank_score"] == .8
    first[0]["channels"].clear()
    assert index.search(" ARP ")["results"][0]["channels"] == ["bm25", "dense"]
    assert model.predict.call_count == 3
    narrowed = index.search("ARP", year=2021)["results"]
    assert len(narrowed) == 1 and narrowed[0]["rerank_score"] == .3
    assert model.predict.call_count == 4
