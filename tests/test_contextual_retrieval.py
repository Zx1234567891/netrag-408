"""Domain paraphrases, ambiguous terms and evidence quality on synthetic passages."""

from unittest.mock import Mock

import pytest

from netrag.retrieval import HybridRetriever, rewrite_query


@pytest.mark.parametrize(("query", "expected"), [
    ("表示和会话在 OSI 里分别做什么", {"会话层", "表示层", "OSI七层模型"}),
    ("7 层结构中表示、会话的分工", {"会话层", "表示层"}),
    ("session layer 和 presentation layer", {"会话层", "表示层"}),
    ("两台无线设备彼此听不到对方", {"信道预约"}),
    ("Wi-Fi 的隐藏终端和 NAV", {"信道预约"}),
    ("接入点旁的站点互相无法侦听", {"信道预约"}),
    ("把连续的地址块并成一个较短的前缀", {"路由聚合"}),
    ("RIPv2 怎样处理路由失效", {"RIP距离向量路由", "路由不可达"}),
    ("距离矢量协议里的毒性逆转", {"距离向量路由", "路由不可达"}),
    ("TCP 的对端缓冲区快满时还有多少可发", {"TCP流量控制"}),
    ("cwnd 较大，已发但尚未收到确认的数据占窗口吗", {"TCP流量控制"}),
])
def test_colloquial_queries(query, expected):
    assert expected <= set(rewrite_query(query)["aliases"])


@pytest.mark.parametrize(("query", "excluded"), [
    ("HTTP 会话标识能表示登录状态吗", {"OSI七层模型", "会话层", "表示层"}),
    ("UDP 语音通话双方互相听不到", {"信道预约"}),
    ("AP 使用什么频段", {"信道预约"}),
    ("ICMP 目的端口不可达", {"路由不可达", "RIP距离向量路由"}),
    ("用距离向量算法计算带权图的下一跳", {"RIP距离向量路由"}),
    ("traceroute 如何查路径跳数", {"RIP距离向量路由", "距离向量路由"}),
    ("子网地址和前缀长度怎样换算", {"路由聚合"}),
    ("DNS 缓存满了怎样更新", {"TCP流量控制"}),
    ("TCP 发送窗口会怎样随慢启动增长", {"TCP流量控制"}),
])
def test_ambiguous_terms_do_not_trigger_unrelated_topics(query, excluded):
    assert excluded.isdisjoint(rewrite_query(query)["aliases"])


def test_literal_protocol_evidence_beats_a_broad_tag_on_route_failure():
    docs = [
        {"id": "weights", "question": "通过距离向量算法计算最小路径开销。", "tags": ["RIP协议"]},
        {"id": "notification", "question": "RIP 路由不可达时发出什么通告？"},
    ]
    index = HybridRetriever(docs)
    index._reranker = Mock()
    index._reranker.predict.side_effect = lambda pairs, **kw: [
        0.95 if "最小路径" in text else 0.9 for _, text in pairs]
    hits = index.search("RIP 如何处理链路故障？", k=2)["results"]
    assert [h["document"]["id"] for h in hits] == ["notification", "weights"]
    assert [h["topic_coverage"] for h in hits] == [1.0, 0.0]
    assert hits[0]["rerank_score"] < hits[1]["rerank_score"]


def test_reservation_queries_use_the_concept_index_without_a_neural_model():
    index = HybridRetriever([
        {"id": "channel", "question": "虚拟载波侦听和网络分配向量"},
        {"id": "signal", "question": "AP 的天线增益和功率"},
    ])
    result = index.search("无线终端彼此听不见，怎么办？")
    assert result["results"][0]["document"]["id"] == "channel"
