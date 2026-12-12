"""Hybrid candidate selection and implicit networking terminology."""

from unittest.mock import Mock

import pytest

from netrag.retrieval import HybridRetriever, rewrite_query


def test_keep_leading_evidence_from_each_channel_without_widening_the_batch():
    retriever = HybridRetriever([], rerank_k=8)
    order = list(range(13))
    bm25 = {10: 1, 9: 2, 7: 3}
    dense = {12: 1, 11: 2, 8: 3}
    coverage = dict.fromkeys(order, 1.0)
    assert retriever._shortlist(order, 3, bm25, dense, coverage) == (0, 1, 2, 3, 9, 10, 11, 12)
    # A label without evidence in the body does not earn a reserved slot.
    coverage[10] = 0.0
    assert retriever._shortlist(order, 3, bm25, dense, coverage) == (0, 1, 2, 3, 4, 9, 11, 12)
    assert retriever._shortlist(order, 3, bm25, dense, {}) == tuple(range(8))
    assert order == list(range(13))


@pytest.mark.parametrize("size,k", [(1, 3), (4, 3), (6, 2), (8, 7), (8, 10), (16, 3)])
def test_shortlist_preserves_fused_leaders_order_and_budget(size, k):
    index = HybridRetriever([], rerank_k=size)
    order = list(range(12))
    channel = {v: 12 - v for v in order}
    chosen = index._shortlist(order, k, channel, channel, dict.fromkeys(order, 1.0))
    assert chosen[:k] == tuple(range(k))
    assert len(chosen) == len(set(chosen)) == min(len(order), max(size, k))
    assert chosen == tuple(sorted(chosen))


def test_layer_comparison_needs_specific_evidence_beyond_the_model_name():
    index = HybridRetriever([
        {"id": "both", "question": "会话层与表示层有哪些区别？"},
        {"id": "one", "question": "会话管理由哪一层负责？"},
        {"id": "general", "question": "OSI 参考模型中的网络层有什么作用？"},
    ])
    index._reranker = Mock()
    index._reranker.predict.return_value = [0.8] * 3
    hits = index.search("OSI 的表示层和会话层有什么区别？")["results"]
    scores = {h["document"]["id"]: h["topic_coverage"] for h in hits}
    assert scores["both"] == 1
    assert 0 < scores["one"] < 1
    assert scores["general"] == 0


@pytest.mark.parametrize("question,terms", [
    ("逐跳传输的总用时要累加什么？", {"排队时延", "发送时延"}),
    ("路由器收到一个完整的报文才转发", {"存储转发"}),
    ("能否把相邻网段用前缀更短的表项替换？", {"路由聚合"}),
    ("给定掩码，怎样找出网段的首个地址？", {"网络地址", "按位与"}),
    ("超时以后拥塞窗口和门限如何变化？", {"ssthresh", "cwnd"}),
    ("已知信噪比，求最大信道容量", {"香农公式"}),
])
def test_implicit_tasks(question, terms):
    assert terms <= set(rewrite_query(question)["aliases"])


@pytest.mark.parametrize("question,terms", [
    ("接收端收到完整的文件以后再打开", {"存储转发"}),
    ("文档的第一个地址写错了", {"子网划分与CIDR"}),
    ("登录超时的门限在哪里设置？", {"ssthresh", "cwnd"}),
    ("无噪声信道容量有上限吗？", {"香农公式"}),
])
def test_avoid_unrelated_expansions(question, terms):
    assert terms.isdisjoint(rewrite_query(question)["aliases"])


@pytest.mark.parametrize("score,adjustment", [(0.99, 0.95), (0.90, 1.0)])
def test_topic_in_solution_only_needs_three_strong_direct_alternatives(score, adjustment):
    docs = [{"id": str(i), "question": f"ARP 报文的第 {i} 个字段是什么？"} for i in range(3)]
    docs.append({"id": "aside", "question": "计算转发表大小。", "analysis": "还可以分析 ARP 报文。"})
    index = HybridRetriever(docs)
    index._reranker = Mock()
    index._reranker.predict.side_effect = lambda pairs, **kw: [
        1.0 if "计算转发表" in text else score for _, text in pairs]
    hits = index.search("ARP", k=3)["results"]
    if adjustment < 1:
        assert all(h["document"]["id"] != "aside" for h in hits)
    else:
        assert hits[0]["document"]["id"] == "aside"
    # No fourth direct alternative exists, so the larger request keeps the
    # original blend, including for the mention in the solution.
    all_hits = index.search("ARP", k=4)["results"]
    aside = next(h for h in all_hits if h["document"]["id"] == "aside")
    expected = 0.9 + 0.1 * aside["fused_score"] / max(h["fused_score"] for h in all_hits)
    assert aside["score"] == pytest.approx(expected, abs=5e-6)


@pytest.mark.parametrize("table", [
    r"\begin{array}{cc}" + r"1 & 2 \\" * 200 + r"\end{array}",
    "<table>" + "<tr><td>42</td></tr>" * 100 + "</table>",
])
def test_large_table_moves_after_reasoning_for_scoring_only(table):
    stem = "路由聚合后剩下几项？\n" + table
    analysis = "根据公共前缀和地址块对齐情况来判断。"
    index = HybridRetriever([{"id": "long", "question": stem, "analysis": analysis}])
    index._reranker = Mock()
    index._reranker.predict.return_value = [0.98]
    hit = index.search("能把这些网段合并成一项吗？")["results"][0]
    question, snippet = index._reranker.predict.call_args.args[0][0]
    assert snippet.endswith(table)
    assert analysis.encode() in (question + snippet).encode()[:900]
    assert hit["document"]["question"] == stem
