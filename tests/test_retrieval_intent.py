"""Task-specific query expansion and bounded reranker context."""

from unittest.mock import Mock

import pytest

from netrag.retrieval import HybridRetriever, rewrite_query


@pytest.mark.parametrize(("query", "expected"), [
    ("三条链路串联，带宽不同，下载最快能有多快？", {"吞吐量与链路瓶颈", "最大吞吐量"}),
    ("文件分成多个小包，中间节点收全才往下发", {"存储转发", "分组交换", "传输时延"}),
    ("多跳传输的总时间由哪些部分组成？", {"发送时延", "传播时延", "处理时延", "排队时延"}),
    ("已知掩码怎样算主机的网络号？", {"子网掩码", "按位与", "网络地址"}),
    ("噪声功率比怎么换算成可用的速率？", {"信噪比", "信道容量"}),
    ("IPv4 数据报每片多长，偏移和 MF 怎么填？", {"IP数据报与分片", "片偏移", "MTU"}),
    ("TCP 建立连接时初始序号如何取值？", {"三次握手", "SYN", "ACK"}),
])
def test_implicit_inputs_recover_relevant_fields(query, expected):
    info = rewrite_query(query)
    assert expected <= set(info["aliases"])
    assert len(info["aliases"]) == len(set(info["aliases"]))
    assert info["expanded"].startswith(info["normalized"])


@pytest.mark.parametrize(("query", "unexpected"), [
    ("几段链路分别有多长？", {"吞吐量与链路瓶颈", "最大吞吐量"}),
    ("接收窗口满了还要多久才能收齐数据？", {"存储转发", "分组交换"}),
    ("主机号全为一的广播地址有什么用？", {"按位与"}),
    ("文件偏移量和缓冲区大小是什么关系？", {"片偏移", "IP数据报与分片"}),
    ("TLS 第一次握手包含什么？", {"SYN", "ACK"}),
])
def test_no_expansion_on_ambiguous_fragment(query, unexpected):
    assert unexpected.isdisjoint(rewrite_query(query)["aliases"])


def test_late_question_about_offsets_is_visible_without_changing_the_source():
    query = "IPv4 数据报每片的偏移和长度如何计算？"
    question = ("路由器的出口 MTU 为 900。\n（1）" + "查找路由表。" * 100
                + "如何选择接口？\n（2）每个分片的片偏移是多少？")
    docs = [{"id": "multi", "question": question, "answer": "按八字节为单位计算。"}]
    index = HybridRetriever(docs)
    index._reranker = Mock()
    index._reranker.predict.return_value = [0.96]
    hit = index.search(query)["results"][0]
    pairs = index._reranker.predict.call_args.args[0]
    assert len(pairs) == 1
    sent, passage = pairs[0]
    assert sent.startswith(query) and "片偏移" in sent
    assert passage.startswith("（2）每个分片")
    assert hit["document"]["question"] == question


def test_numbered_solution_and_tags_do_not_displace_the_stem():
    question = "各接口连接不同网络。" * 60 + "\n（2）解答中提及最大吞吐量。"
    docs = [{"id": "multi", "question": question, "tags": ["吞吐量"]}]
    index = HybridRetriever(docs)
    index._reranker = Mock()
    index._reranker.predict.return_value = [0.5]
    index.search("最大吞吐量怎么求？")
    assert index._reranker.predict.call_args.args[0][0][1].startswith(question)


def test_prefer_subquestion_covering_more_of_the_missing_topics():
    stem = ("两端经过多段线路连接。" * 60
            + "\n(1) 传播时延是多少？"
            + "\n(2) 求最慢链路的吞吐量和传播时延？")
    index = HybridRetriever([{"id": "mixed", "question": stem}])
    index._reranker = Mock()
    index._reranker.predict.return_value = [0.92]
    index.search("如何从链路参数求吞吐量与传播时延？")
    assert index._reranker.predict.call_args.args[0][0][1].startswith("(2)")
    index.search("传播时延如何计算？")
    assert index._reranker.predict.call_args.args[0][0][1].startswith("(1)")
