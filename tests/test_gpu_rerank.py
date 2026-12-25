"""Test hosted and local HTTP rerankers without a GPU, network or API key."""

from unittest.mock import Mock

import httpx
import pytest

from netrag.retrieval import HybridRetriever


BASE = "http://127.0.0.1:8092"
DOCS = [
    {"id": f"{year}_36", "year": year, "question": f"ARP 地址解析，示例 {year}", "tags": ["ARP"]}
    for year in range(2010, 2026)
]


def response(payload, status=200):
    return httpx.Response(status, json=payload, request=httpx.Request("POST", BASE + "/reranking"))


def ranked(count):
    return response({"results": [{"index": i, "relevance_score": (i + 1) / count}
                                  for i in reversed(range(count))]})


def assert_rerank_fallback(actual, expected):
    assert expected["query_info"]["rerank_status"] == "skipped"
    assert actual == {**expected, "query_info": {**expected["query_info"], "rerank_status": "fallback"}}


@pytest.mark.parametrize("config", [
    {"reranker_model": "local", "reranker_url": BASE},
    {"reranker_url": "ftp://host/reranking"},
    {"reranker_url": "http://"},
    {"reranker_url": "http://host:invalid"},
    {"reranker_url": "https://user:pass@host"},
    {"reranker_url": BASE + "/reranking?token=value"},
    {"reranker_url": BASE + "#fragment"},
    {"reranker_api_key": "sample"},
    {"reranker_api_model": "example/model"},
    {"reranker_url": BASE, "reranker_api_key": "bad\r\nheader"},
    {"reranker_timeout": 0}, {"reranker_timeout": -0.25},
    {"reranker_timeout": float("nan")}, {"reranker_timeout": float("inf")},
    {"rerank_k": 0}, {"rerank_k": -1}, {"rerank_k": 2.5},
])
def test_invalid_reranking_configuration(config):
    with pytest.raises(ValueError):
        HybridRetriever(DOCS, **config)


def test_no_http_request_for_default_single_channel_or_direct_lookups(monkeypatch):
    send = Mock()
    monkeypatch.setattr(httpx, "post", send)
    assert HybridRetriever(DOCS).search("ARP")["query_info"]["rerank_status"] == "skipped"
    idx = HybridRetriever(DOCS, reranker_url=BASE)
    assert idx.search("ARP", strategy="bm25")["query_info"]["rerank_status"] == "skipped"
    assert idx.search("ARP", strategy="dense")["query_info"]["rerank_status"] == "skipped"
    assert idx.search("2024_36")["query_info"]["rerank_status"] == "skipped"
    assert idx.search("ARP", year=1990)["query_info"]["rerank_status"] == "skipped"
    send.assert_not_called()


@pytest.mark.parametrize(("endpoint", "count"), [(BASE, 8), (BASE + "/v1/rerank", 16)])
def test_batched_ranking_restores_order_and_caches_scores(monkeypatch, endpoint, count):
    send = Mock(side_effect=[ranked(count), ranked(1)])
    monkeypatch.setattr(httpx, "post", send)
    idx = HybridRetriever(DOCS, reranker_url=endpoint, rerank_k=count)
    assert "llama.cpp" in idx.reranker_backend and "127.0.0.1" not in idx.reranker_backend
    first = idx.search("ARP")["results"]
    assert len(first) == 3 and first[0]["rerank_score"] == 1
    assert first[0]["document"]["id"] == DOCS[count - 1]["id"]
    request = send.call_args
    assert str(request.args[0]) == (endpoint if endpoint != BASE else BASE + "/reranking")
    assert request.kwargs["follow_redirects"] is False and request.kwargs["trust_env"] is False
    assert request.kwargs["headers"] == {}
    payload = request.kwargs["json"]
    assert set(payload) == {"query", "documents"} and payload["query"] == "ARP"
    assert len(payload["documents"]) == count and all(isinstance(item, str) for item in payload["documents"])
    assert idx.search(" ARP ")["results"] == first
    assert send.call_count == 1
    assert idx.search("ARP", year=2022)["results"][0]["rerank_score"] == 1
    assert send.call_count == 2


@pytest.mark.parametrize(("base", "target"), [
    ("", "/v1/rerank"), ("/v1/", "/v1/rerank"), ("/gateway/v1", "/gateway/v1/rerank"),
    ("/v1/rerank", "/v1/rerank"), ("/custom/rerank", "/custom/rerank"),
])
def test_rerank_api_endpoint_and_bearer_auth(monkeypatch, base, target):
    send = Mock(return_value=ranked(8))
    monkeypatch.setattr(httpx, "post", send)
    idx = HybridRetriever(DOCS, reranker_url="https://example.test" + base,
                          reranker_api_model="provider/model", reranker_api_key="test-token",
                          reranker_timeout=1.25)
    result = idx.search("ARP")
    assert result["query_info"]["rerank_status"] == "applied"
    assert result["results"][0]["document"] == DOCS[7]
    assert result["results"][0]["rerank_score"] == 1
    assert idx.reranker_backend == "rerank-api"
    request = send.call_args
    assert str(request.args[0]) == "https://example.test" + target
    assert request.kwargs["headers"] == {"Authorization": "Bearer test-token"}
    assert request.kwargs["timeout"] == 1.25
    assert request.kwargs["follow_redirects"] is False
    body = request.kwargs["json"]
    assert body["model"] == "provider/model" and body["query"] == "ARP"
    assert body["top_n"] == len(body["documents"]) == 8
    assert "test-token" not in str(body) + str(result)


def test_rerank_api_recovers_without_logging_secrets(monkeypatch, caplog):
    send = Mock(side_effect=[httpx.ReadTimeout("test-token"), response({"error": "test-token"}, 401),
                             response({"results": []}), ranked(8)])
    monkeypatch.setattr(httpx, "post", send)
    idx = HybridRetriever(DOCS, reranker_url="https://example.test/v1",
                          reranker_api_model="provider/model", reranker_api_key="test-token")
    expected = HybridRetriever(DOCS).search("ARP")
    for _ in range(3):
        assert_rerank_fallback(idx.search("ARP"), expected)
    assert idx.search("ARP")["results"][0]["rerank_score"] == 1
    assert send.call_count == 4
    assert "test-token" not in caplog.text


def test_only_passage_excerpts_are_sent(monkeypatch):
    send = Mock(return_value=ranked(1))
    monkeypatch.setattr(httpx, "post", send)
    doc = {"id": "private-id", "question": "ARP " + "问" * 1800, "analysis": "解析" * 2000}
    idx = HybridRetriever([doc], reranker_url=BASE)
    assert idx.search("ARP " + "答" * 400)["results"][0]["document"] == doc
    payload = send.call_args.kwargs["json"]
    assert len(payload["query"].encode()) <= 256
    assert len((payload["query"] + payload["documents"][0]).encode()) <= 900
    assert "�" not in str(payload) and doc["id"] not in str(payload)


@pytest.mark.parametrize("bad", [
    httpx.ConnectTimeout("down"),
    response({}, status=503),
    response({}, status=307),
    httpx.Response(200, text="not JSON", request=httpx.Request("POST", BASE)),
    response(None), response({}), response({"results": []}),
    response({"results": ["invalid"]}),
    response({"results": [{"index": True, "relevance_score": .8}]}),
    response({"results": [{"index": -1, "relevance_score": .8}]}),
    response({"results": [{"index": 1, "relevance_score": .8}]}),
    response({"results": [{"index": 0, "relevance_score": "1.0"}]}),
    response({"results": [{"index": 0, "relevance_score": True}]}),
    response({"results": [{"index": 0, "relevance_score": 1.2}]}),
    response({"results": [{"index": 0, "relevance_score": 0}]}),
])
def test_invalid_predictions_fall_back_without_poisoning_cache(monkeypatch, bad):
    send = Mock(side_effect=[bad, ranked(1)])
    monkeypatch.setattr(httpx, "post", send)
    idx = HybridRetriever(DOCS[:1], reranker_url=BASE)
    assert_rerank_fallback(idx.search("ARP"), HybridRetriever(DOCS[:1]).search("ARP"))
    assert idx.search("ARP")["results"][0]["rerank_score"] == 1
    assert send.call_count == 2


def test_duplicate_indices_never_partially_override_rrf(monkeypatch):
    bad = response({"results": [{"index": 0, "relevance_score": .9}] * 2})
    monkeypatch.setattr(httpx, "post", Mock(return_value=bad))
    assert_rerank_fallback(HybridRetriever(DOCS[:2], reranker_url=BASE).search("ARP"),
                           HybridRetriever(DOCS[:2]).search("ARP"))
