"""A clean checkout has a usable exam bank. Hosted inference is mocked in CI."""

import json
import os
from collections import Counter
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from netrag.app import create_app, create_service
from netrag.corpus import load_corpus
from netrag.providers import cloud_provider, load_env


def test_checkout_contains_complete_exam_records_and_all_evaluation_ids():
    docs = load_corpus().documents
    by_id = {doc["id"]: doc for doc in docs}
    exams = [doc for doc in docs if doc["kind"] == "exam"]
    assert len(by_id) == len(docs) == 222
    assert Counter(doc["year"] for doc in exams) == {year: 9 for year in range(2009, 2027)}
    assert Counter(doc["type"] for doc in exams) == {"选择题": 144, "综合应用题": 18}
    assert all(doc["analysis"] and "# 解答：" not in doc["question"] for doc in exams)
    for doc in exams:
        if doc["type"] == "选择题":
            assert set(doc["options"]) == set("ABCD")
            assert all(doc["options"].values()) and doc["answer"] in doc["options"]
    for suite in (Path(__file__).resolve().parents[1] / "eval" / "samples").glob("*.jsonl"):
        for line in suite.read_text(encoding="utf-8-sig").splitlines():
            case = json.loads(line)
            for field in ("relevant_ids", "hard_negative_ids", "evidence_ids"):
                assert set(case.get(field, [])) <= by_id.keys(), (suite.name, case["id"])


def test_default_startup_outside_repo_is_offline_and_searchable(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(httpx, "post", lambda *a, **k: pytest.fail("unexpected network request"))
    with TestClient(create_app()) as client:
        health = client.get("/api/health").json()
        assert health["knowledge_base"] == "bundled" and health["mode"] == "exam"
        assert (health["exam_count"], health["concept_count"]) == (162, 60)
        assert health["years"] == list(range(2009, 2027))
        assert not health["llm_configured"] and not health["rerank_provider"]
        assert len(client.get("/api/catalog").json()["items"]) == 222
        assert client.get("/api/frequency").json()["tags"]
        exact = client.post("/api/ask", json={"query": "2024 年第 38 题"}).json()
        assert "[2024_38]" in exact["answer"] and "60.04" in exact["answer"]
        recovered = client.post("/api/ask", json={"query": "2011_47"}).json()
        assert "64.170.98.32" in recovered["answer"] and "补充解析" in recovered["answer"]
        assert client.post("/api/search", json={"query": "TCP 三次握手"}).json()["sources"]


@pytest.mark.parametrize("name,key,rank,chat,rank_model,chat_model", [
    ("siliconflow", "SILICONFLOW_API_KEY", "https://api.siliconflow.cn/v1/rerank",
     "https://api.siliconflow.cn/v1/chat/completions", "Qwen/Qwen3-Reranker-0.6B", "Qwen/Qwen3-8B"),
    ("dashscope", "DASHSCOPE_API_KEY", "https://dashscope.aliyuncs.com/compatible-api/v1/reranks",
     "https://dashscope.aliyuncs.com/compatible-mode/v1/chat/completions", "qwen3-rerank", "qwen-plus"),
])
def test_one_key_enables_both_apis(tmp_path, monkeypatch, name, key, rank, chat, rank_model, chat_model):
    secret = "private-test-value"
    env = tmp_path / ".env"
    env.write_text(f'{key}="{secret}"\nUNRELATED_VARIABLE=ignored\n', encoding="utf-8-sig")
    calls = []

    def post(url, *, headers, json: dict, follow_redirects=False, **kwargs):
        calls.append(str(url))
        assert headers["Authorization"] == "Bearer " + secret and not follow_redirects
        assert secret not in str(json)
        if str(url) == rank:
            assert json["model"] == rank_model and json["top_n"] == len(json["documents"])
            rows = [{"index": i, "relevance_score": 1 / (1 + i)} for i in range(json["top_n"])]
            data = {"results": rows}
        else:
            assert str(url) == chat and json["model"] == chat_model
            assert json["enable_thinking"] is False and json["response_format"]["type"] == "json_object"
            assert "concept-tcp-handshake" in json["messages"][1]["content"]
            content = '{"answer":"服务端确认自己的 SYN 已到达客户端。","citations":["concept-tcp-handshake"],"insufficient":false}'
            data = {"choices": [{"message": {"content": content}}]}
        return httpx.Response(200, json=data, request=httpx.Request("POST", url))

    monkeypatch.setattr(httpx, "post", post)
    with TestClient(create_app(env_file=env)) as client:
        health = client.get("/api/health").json()
        assert "UNRELATED_VARIABLE" not in os.environ
        assert health["rerank_provider"] == health["llm_provider"] == name
        assert secret not in str(health) + repr(cloud_provider())
        assert client.post("/api/ask", json={"query": "2024_38"}).json()["generation_status"] == "skipped"
        assert not calls
        result = client.post("/api/ask", json={"query": "TCP 三次握手为什么需要第三次确认？"}).json()
        assert calls == [rank, chat]
        assert result["query_info"]["rerank_status"] == result["generation_status"] == "applied"
        assert result["mode"] == "llm" and "[concept-tcp-handshake]" in result["answer"]
        assert secret not in str(result)


def test_api_auth_failure_keeps_local_answer_without_leaking_secret(monkeypatch, caplog):
    key = "private-test-token"
    monkeypatch.setenv("DASHSCOPE_API_KEY", key)
    monkeypatch.setattr(httpx, "post", lambda url, **kw: httpx.Response(
        401, text=key, request=httpx.Request("POST", url)))
    with TestClient(create_app()) as client:
        result = client.post("/api/ask", json={"query": "TCP 三次握手为什么需要第三次确认？"}).json()
        assert result["query_info"]["rerank_status"] == result["generation_status"] == "fallback"
        assert result["mode"] == "extractive" and "[concept-tcp-handshake]" in result["answer"]
        assert key not in str(result) + caplog.text


def test_custom_endpoints_never_inherit_a_shared_secret(monkeypatch):
    monkeypatch.setenv("SILICONFLOW_API_KEY", "private-test-token")
    monkeypatch.setenv("NETRAG_RERANKER_URL", "http://127.0.0.1:8092")
    monkeypatch.setenv("NETRAG_LLM_BASE_URL", "http://127.0.0.1:8090/v1")
    monkeypatch.setenv("NETRAG_LLM_MODEL", "local")
    svc = create_service()
    assert not svc.generator.config.api_key
    assert not svc.retriever._reranker._headers


def test_provider_selection_is_explicit_if_ambiguous(tmp_path, monkeypatch):
    monkeypatch.setenv("SILICONFLOW_API_KEY", "env-key")
    path = tmp_path / ".env"
    path.write_text("SILICONFLOW_API_KEY=file-key\nDASHSCOPE_API_KEY=sk-sp-test\n")
    load_env(path)
    with pytest.raises(ValueError, match="NETRAG_PROVIDER"):
        cloud_provider()
    monkeypatch.setenv("NETRAG_PROVIDER", "siliconflow")
    assert cloud_provider().key == "env-key"
    monkeypatch.setenv("NETRAG_PROVIDER", "dashscope")
    with pytest.raises(ValueError, match="订阅") as exc:
        cloud_provider()
    assert "sk-sp-test" not in str(exc.value)
