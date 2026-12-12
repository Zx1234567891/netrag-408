"""Small synthetic cases independent of the exam corpus and assessment files."""

from unittest.mock import Mock

import pytest

from netrag.app import source_view
from netrag.retrieval import HybridRetriever, rewrite_query


@pytest.mark.parametrize(("question", "term"), [
    ("机械特性和电气特性的差异", "物理层接口特性"),
    ("校园主干网选双绞线还是光缆", "传输介质"),
    ("TDMA 和 FDMA 的差异", "信道复用"),
    ("码片长度怎样决定信号展开倍数", "信道复用"),
    ("无线设备采用竞争接入", "介质访问控制"),
    ("EtherType 和 FCS 分别多少位", "以太网帧"),
    ("如何验证 FCS", "CRC循环冗余校验"),
    ("IPv6 的 Hop Limit 由哪一端设置", "生存时间"),
    ("哪一层处理跳限", "生存时间"),
    ("平滑 RTT 怎么估计", "往返时间"),
    ("访问网站时要用什么协议", "WWW与万维网"),
])
def test_domain_vocabulary(question, term):
    assert term in rewrite_query(question)["aliases"]


def test_ttl_disambiguation_and_protocol_boundaries():
    cached = rewrite_query("DNS 资源记录的 TTL 多久后失效")
    assert cached["chapters"] == [6] and "生存时间" not in cached["aliases"]
    assert "生存时间" in rewrite_query("路由器转发 DNS 数据报时会修改 TTL 吗")["aliases"]
    assert "生存时间" not in rewrite_query("battle")["aliases"]
    assert "信道复用" not in rewrite_query("以太网碰撞后的退避时隙")["aliases"]


def test_multitopic_coverage_uses_evidence_not_metadata_or_incorrect_options():
    rows = [
        {"id": "both", "question": "为何使用光纤？", "answer": "A",
         "options": {"A": "电气特性与介质有关", "B": "无需考虑接口"}},
        {"id": "part", "question": "光纤的折射率如何决定传播速度？"},
        {"id": "none", "question": "描述无线信道", "tags": ["物理层接口特性", "传输介质"],
         "answer": "A", "options": {"A": "无线电波", "B": "双绞线的机械特性"}},
    ]
    idx = HybridRetriever(rows)
    idx._reranker = Mock()
    idx._reranker.predict.side_effect = lambda pairs, **kw: [
        0.87 if "描述无线信道" in doc else 0.65 for _, doc in pairs]
    query = "比较光纤与铜线的接口规程和机械特性"
    hits = idx.search(query)["results"]
    assert hits[0]["document"]["id"] == "both"
    by_id = {h["document"]["id"]: h for h in hits}
    assert by_id["both"]["topic_coverage"] == 1
    assert 0 < by_id["part"]["topic_coverage"] < 1
    assert by_id["none"]["topic_coverage"] == 0
    assert by_id["none"]["rerank_score"] > by_id["both"]["rerank_score"]
    assert source_view(rows[0], hits[0])["ranking"]["topic_coverage"] == 1
    assert all(h["topic_coverage"] is None for h in idx.search(query, strategy="bm25")["results"])


def test_single_topic_preserves_original_neural_weight():
    idx = HybridRetriever([{"id": "cable", "question": "光纤适用距离"}])
    idx._reranker = Mock()
    idx._reranker.predict.return_value = [0.4]
    hit = idx.search("单模光纤")["results"][0]
    assert hit["score"] == pytest.approx(0.9 * 0.4 + 0.1)


def test_rtt_as_a_window_growth_axis_is_not_a_latency_request():
    axis = rewrite_query("慢启动期间每轮 RTT 结束后 cwnd 怎样变化？")
    assert "rtt" in axis["normalized"]
    assert "往返时间" not in axis["aliases"] and "TCP拥塞控制" in axis["aliases"]
    timing = rewrite_query("慢启动阶段需要多少个 RTT 才能达到门限？")
    assert "往返时间" in timing["aliases"]


@pytest.mark.parametrize("partial_only", [True, False])
def test_partial_matches_keep_original_ranking_without_an_evidence_conflict(partial_only):
    docs = [{"id": "a", "question": "使用双绞线时的电气特性"},
            {"id": "b", "question": "双绞线的类型"}]
    if partial_only:
        docs[0]["question"] = "网卡接口的电气特性"
        docs.append({"id": "c", "question": "编码规则", "tags": ["传输介质"]})
    idx = HybridRetriever(docs)
    idx._reranker = Mock()
    idx._reranker.predict.return_value = [0.85] * len(docs)
    hits = idx.search("双绞线的电气特性")["results"]
    assert len(hits) == len(docs)
    strongest = max(h["fused_score"] for h in hits)
    for h in hits:
        expected = 0.9 * 0.85 + 0.1 * h["fused_score"] / strongest
        assert h["score"] == pytest.approx(expected, abs=5e-6)
