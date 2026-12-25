"""Regression coverage for grounded exam answers, abstentions and calculations."""

import json
from time import perf_counter

import httpx
import pytest

from netrag.generation import AnswerGenerator, ModelConfig, calculate


EXAM = {
    "id": "2020_36", "year": 2020, "kind": "exam", "question": "哪种协议自动分配 IP 地址？",
    "answer": "B", "analysis": "DHCP 客户端向服务器申请地址租约。", "options": {"A": "DNS", "B": "DHCP"},
}
CONCEPT = {
    "id": "lease", "kind": "concept", "question": "地址租约是什么？", "options": {},
    "answer": "DHCP 地址租约有有效期。", "analysis": "到期前可尝试续租。",
}


@pytest.fixture
def local():
    def unexpected(request):
        pytest.fail("应在本地完成，不能调用模型")

    with httpx.Client(transport=httpx.MockTransport(unexpected)) as client:
        yield AnswerGenerator(ModelConfig("http://example.test/v1", "model"), client)


@pytest.mark.parametrize("query", ["2020_36", "２０２０ 年 ４０８ 真题 第 ３６ 题", "第36题", "讲解 2020_36 的依据"])
def test_exam_lookup_keeps_key_option_and_explanation(local, query):
    text, mode = local.answer(query, [EXAM], exact=True)
    assert mode == "extractive"
    assert "[2020_36]" in text and "B. DHCP" in text and EXAM["analysis"] in text
    assert "A. DNS" not in text


def test_exam_lookup_does_not_substitute_nearby_questions(local):
    for sources in ([], [CONCEPT], [EXAM]):
        text, mode = local.answer("2021_36", sources, exact=True)
        assert mode == "insufficient" and "年份" in text and "DHCP" not in text


def test_exam_with_missing_figure_and_rationale(local):
    doc = {**EXAM, "analysis": "", "quality_flags": ["stem_has_image", "source_answer_corrected"]}
    text, mode = local.answer("2020_36", [doc])
    assert mode == "extractive"
    assert all(term in text for term in ("题图", "勘误", "B. DHCP", "未提供独立解析", "[2020_36]"))
    assert local.answer("2020_36", [{**doc, "answer": ""}])[1] == "insufficient"


def test_exam_with_mismatched_analysis_explains_why_it_is_unavailable(local):
    doc = {**EXAM, "answer": "", "analysis": "", "quality_flags": ["analysis_mismatch"]}
    text, mode = local.answer("2020_36", [doc])
    assert mode == "insufficient" and "与题干不符" in text and "[2020_36]" in text


def test_exam_subnet_verification_uses_stem_not_user_supplied_numbers(local):
    doc = {**EXAM, "question": "192.0.2.48/27 所在子网的广播地址是？",
           "options": {"B": "192.0.2.63"}, "analysis": "主机位全部置 1。"}
    text, mode = local.answer("复算 2020_36，192.0.2.48/24 是题中所给的地址吗？", [doc])
    assert mode == "extractive" and "按题干复算" in text
    assert "192.0.2.32" in text and "192.0.2.63" in text and "192.0.2.255" not in text


@pytest.mark.parametrize(("query", "hint"), [
    ("请根据下图计算路由器的最短路径。", "题图"),
    ("如图所示，给 192.0.2.0/26 分配子网地址。", "题图"),
    ("192.0.2.48 的网络地址是什么？", "前缀"),
    ("TCP rwnd 5 KB，在途 1 KB，还能发多少？", "拥塞窗口"),
    ("TCP 接收窗口 8 KB，拥塞窗口 6 KB，还能发多少字节？", "在途"),
])
def test_incomplete_problem_requests_input_before_model(local, query, hint):
    text, mode = local.answer(query, [CONCEPT])
    assert mode == "insufficient" and hint in text and "DHCP" not in text


@pytest.mark.parametrize(("query", "checks"), [
    ("192.0.2.129/25", ("192.0.2.128", "192.0.2.255", "126")),
    ("IP 地址为 192.0.2.201，子网掩码 255.255.255.192，求网络号和广播地址。",
     ("/26", "192.0.2.192", "192.0.2.255")),
    ("192.0.2.201/255.255.255.224 的可用主机地址范围", ("192.0.2.193", "192.0.2.222")),
    ("IP 192.0.2.201 掩码 255.0.255.0，求广播地址。", ("输入有误",)),
    ("将 192.0.2.0/24 等分为 4 个子网，每个可分配几个主机地址？", ("/26", "64 − 2 = 62")),
    ("IPv4 首部 20 字节，载荷 960 字节，MTU 400 字节，怎么分片？", ("共 3 片", "载荷 208 字节，偏移 94，MF=0")),
    ("IPv4 总长 776 B，首部长 20 B，MTU=400 B，计算片偏移", ("共 2 片", "载荷 380 字节，偏移 47")),
    ("IPv4 总长 500 B，首部长 20 B，MTU=500 B，是否分片？", ("无需分片",)),
    ("TCP 三次握手，客户端初始序号 4294967295，服务端初始序号 58，写出 seq 和 ack。",
     ("seq=58", "ack=0", "seq=0", "ack=59")),
    ("TCP 慢开始，cwnd=2 MSS，ssthresh=32 MSS，如何增长？", ("2 → 4 → 8 → 16 → 32", "4 个 RTT", "拥塞避免")),
    ("TCP rwnd=4 KB，cwnd=2 KB，没有在途数据，还能发送多少？", ("1 KB = 1024", "2048 字节")),
])
def test_numeric_questions_bypass_model(local, query, checks):
    text, mode = local.answer(query, [CONCEPT])
    assert mode == "calculation" and all(check in text for check in checks)


@pytest.mark.parametrize("query", [
    "IPv4 的 DF=1，首部 20 B，载荷 3000 B，MTU 1500 B，如何分片？",
    "IPv4 首部 24 B，载荷 3000 B，MTU 1500 B，如何分片？",
    "IPv4 首部 20 B，先经 MTU 1000 B 再经 MTU 600 B，载荷 1800 B，如何分片？",
    "TCP 三次握手携带数据，客户端初始序号 60，服务器初始序号 99，求确认号。",
    "TCP 三次握手，客户端 ISN=4294967296，服务端 ISN=1，求确认号。",
    "TCP 的 cwnd=3 MSS，ssthresh=16 MSS，发生超时后慢开始如何变化？",
    "TCP rwnd=8000 B，rwnd=4000 B，cwnd=6000 B，在途 1000 B，还能发送多少？",
])
def test_ambiguous_scenarios_do_not_receive_false_calculations(query):
    assert calculate(query) is None


@pytest.mark.parametrize("invalid", ["【invented】", "[9]", "2020_36", "[invalid](url)"])
def test_unverified_inline_references_fall_back_to_grounded_concept(invalid):
    def provider(request):
        payload = json.loads(request.content)
        context = json.loads(payload["messages"][1]["content"])["sources"]
        assert [item["id"] for item in context] == [CONCEPT["id"]]
        answer = {"answer": f"无法核实的结论 {invalid}", "citations": ["lease"], "insufficient": False}
        return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(answer)}}]})

    with httpx.Client(transport=httpx.MockTransport(provider)) as client:
        generator = AnswerGenerator(ModelConfig("http://example.test/v1", "model"), client)
        text, mode = generator.answer("DHCP 租约是什么？", [EXAM, CONCEPT])
    assert mode == "extractive" and "[lease]" in text and "无法核实" not in text


@pytest.mark.parametrize(("base", "model", "siliconflow_qwen"), [
    ("https://api.siliconflow.cn/v1", "Qwen/Qwen3-8B", True),
    ("https://api.siliconflow.cn/v1/chat/completions/", "Qwen/Qwen3-8B", True),
    ("https://api.siliconflow.cn/v1", "another-model", False),
    ("https://provider.test/v1/", "Qwen/Qwen3-8B", False),
])
def test_chat_api_request_and_extended_timeout(monkeypatch, base, model, siliconflow_qwen):
    key = "test-chat-token"
    monkeypatch.setenv("NETRAG_LLM_BASE_URL", base)
    monkeypatch.setenv("NETRAG_LLM_API_KEY", key)
    monkeypatch.setenv("NETRAG_LLM_MODEL", model)
    monkeypatch.setenv("NETRAG_LLM_JSON_MODE", "1")
    monkeypatch.setenv("NETRAG_LLM_TIMEOUT", "25")
    config = ModelConfig.from_env()
    assert key not in repr(config)

    def provider(request):
        assert request.url.path == "/v1/chat/completions"
        assert request.headers["Authorization"] == f"Bearer {key}"
        assert key.encode() not in request.content
        assert request.extensions["timeout"]["read"] == 25
        payload = json.loads(request.content)
        assert payload["model"] == model and payload["temperature"] == 0
        assert payload["response_format"] == {"type": "json_object"}
        assert "seed" not in payload
        if siliconflow_qwen:
            assert payload["enable_thinking"] is False
        else:
            assert "enable_thinking" not in payload
        answer = {"answer": "地址租约有有效期。", "citations": ["lease"], "insufficient": False}
        return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(answer)}}]})

    with httpx.Client(transport=httpx.MockTransport(provider)) as client:
        generator = AnswerGenerator(config, client)
        text, mode = generator.answer("DHCP 租约是什么？", [CONCEPT], started_at=perf_counter() - 6)
    assert mode == "llm" and "[lease]" in text


@pytest.mark.parametrize("url", [
    "https://user:secret@provider.test/v1", "https://provider.test/v1?token=secret",
    "https://provider.test:65536/v1", "https://provider.test:unknown/v1", "file:///v1",
])
def test_invalid_chat_endpoint_is_disabled(url):
    config = ModelConfig(url, "model")
    assert not config.configured and "secret" not in repr(config)


@pytest.mark.parametrize("failure", ["timeout", "redirect", "unauthorized", "bad-json", "echo"])
def test_unavailable_chat_api_keeps_evidence_and_protects_key(failure, caplog):
    key = "test-chat-token"

    def provider(request):
        assert request.url.host == "provider.test"
        if failure == "timeout":
            raise httpx.ReadTimeout(key)
        if failure == "redirect":
            return httpx.Response(307, headers={"Location": "https://other.test/"})
        if failure == "unauthorized":
            return httpx.Response(401, json={"error": key})
        if failure == "bad-json":
            return httpx.Response(200, text="Invalid JSON")
        answer = {"answer": key, "citations": ["lease"], "insufficient": False}
        return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(answer)}}]})

    config = ModelConfig("https://provider.test/v1", "model", key)
    with caplog.at_level("INFO"), httpx.Client(transport=httpx.MockTransport(provider), follow_redirects=True) as client:
        text, mode = AnswerGenerator(config, client).answer("DHCP 租约是什么？", [CONCEPT])
    assert mode == "extractive" and "[lease]" in text
    assert key not in text and key not in caplog.text
