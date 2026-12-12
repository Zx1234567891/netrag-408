import json
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient

from netrag.app import create_app
from netrag.corpus import load_corpus, normalize_document
from netrag.generation import AnswerGenerator, ModelConfig, _unsupported_quantity
from netrag.import_data import import_data
from netrag.retrieval import HybridRetriever, _rerank_text


def row(year):
    return {"kind": "exam", "id": f"{year}_34", "year": year, "number": 34,
            "question": "数据分组如何转发？", "chapter": "网络层", "tags": ["路由器"],
            "answer": "B", "options": {"B": "查询转发表", "D": "广播"}}


def test_merged_inputs_validate_before_replacing_output(tmp_path):
    inputs = []
    for year in (2018, 2026):
        src = tmp_path / f"{year}.jsonl"
        item = dict(row(year), subject="计算机网络", metadata={"chapter": 4, "chapter_name": "网络层",
                                                          "exam_points": ["路由器"]})
        src.write_text(json.dumps(item) + "\n", encoding="utf8")
        inputs.append(src)
    out = tmp_path / "kb"
    assert import_data(inputs[0], out, inputs[1]) == (2, 2)
    with pytest.raises(ValueError, match="重复 ID"):
        import_data(inputs[0], out, inputs[0])
    assert load_corpus(out).years == [2018, 2026]


def test_a_scanned_solution_does_not_leak_into_the_options():
    item = row(2025)
    item["options"]["D"] += "\n\n解答：B。目的地址决定转发路径。\n# 二、综合应用题"
    d = normalize_document(item, "fixture")
    assert d["options"]["D"] == "广播"
    assert d["analysis"] == "目的地址决定转发路径。"
    assert d["quality_flags"] == ["analysis_recovered"]
    assert _rerank_text(d).index("查询转发表") < _rerank_text(d).index("考点")
    assert "广播" not in _rerank_text(d)
    assert normalize_document(d, "fixture") == d


def test_foreign_material_is_excluded_from_the_index():
    item = row(2025)
    item["analysis"] = "根据目的地址查表。\n# 2025年全国硕士研究生入学统一考试\n其他试卷"
    d = normalize_document(item, "fixture")
    assert d["analysis"] == "根据目的地址查表。" and "其他试卷" not in d["text"]
    item["analysis"] = "比较邻接矩阵与邻接表，再检查拓扑序列。"
    d = normalize_document(item, "fixture")
    assert d["analysis"] == "" and "analysis_mismatch" in d["quality_flags"]


def test_index_is_a_preview_and_detail_is_loaded_separately(tmp_path, monkeypatch):
    import os
    for key in tuple(os.environ):
        if key.startswith("NETRAG_"):
            monkeypatch.delenv(key)
    item = row(2024)
    item["question"] += "<table><tr><td>数据</td></tr></table> ![](https://example.org/image)"
    (tmp_path / "documents.jsonl").write_text(json.dumps(item), encoding="utf8")
    with TestClient(create_app(tmp_path, ModelConfig())) as c:
        response = c.get("/api/catalog")
        assert response.headers["cache-control"] == "no-store"
        preview = response.json()["items"][-1]
        assert "［表格］" in preview["preview"] and "［题图］" in preview["preview"]
        assert not {"question", "answer", "options", "analysis", "text"}.intersection(preview)
        assert c.get("/api/sources/2024_34").json()["answer"] == "B"
        result = c.post("/api/ask", json={"query": "2024_34", "year": 2023}).json()
        assert result["mode"] == "insufficient" and "不一致" in result["answer"]
        assert 0 <= result["retrieval_ms"] <= result["elapsed_ms"]
        assert not result["sources"]
        for asset in ("app.js", "ui.js", "icons.svg", "mark.svg", "mesh.svg", "theme.js", "vendor/katex.min.js"):
            assert c.get("/static/" + asset).status_code == 200


def test_quantity_check_ignores_list_markers_and_citation_ids():
    evidence = [{"question": "这个帧的长度？", "answer": "帧长 64 字节。", "analysis": ""}]
    assert not _unsupported_quantity("1. 帧长 64 字节 [2020_33]", "", evidence)
    assert _unsupported_quantity("帧长 65 字节 [2020_33]", "", evidence)


def test_sequence_keeps_roles_and_directions():
    source = {"kind": "concept", "question": "ABC 消息交换顺序？", "id": "sequence",
              "answer": "客户端发 Start，服务器回 Ready，客户端发 Data。", "analysis": ""}
    generator = AnswerGenerator(ModelConfig("http://127.0.0.1:8090", "test"))
    generator._model_answer = Mock(return_value=("generated", "llm"))
    answer, mode = generator.answer("ABC 的报文顺序是什么？", [source])
    assert mode == "extractive" and "服务器回 Ready" in answer
    assert generator.answer("ABC 异常时顺序呢？", [source])[1] == "llm"


def test_paraphrases_require_neural_confirmation(monkeypatch):
    retriever = HybridRetriever([row(2020), row(2024)])
    monkeypatch.setattr(retriever, "_cosines", lambda *args: {0: .61, 1: .55})
    monkeypatch.setattr(retriever, "_lexical_support", lambda *args: set())
    retriever._reranker = Mock()
    retriever._reranker.predict.return_value = [.2, .8]
    result = retriever.search("怎样选择去往别处的路径？")
    assert [hit["document"]["id"] for hit in result["results"]] == ["2024_34"]
    retriever._reranker.predict.side_effect = RuntimeError()
    assert not retriever.search("怎样选择去往别处的路径？")["results"]


def test_answer_budget_prevents_a_second_full_timeout():
    from time import perf_counter
    import httpx

    def unexpected(request):
        pytest.fail("the search already exhausted the generation budget")

    doc = {"id": "abc", "kind": "concept", "question": "什么是协议？", "analysis": "",
           "answer": "通信双方遵循的规则。", "options": {}}
    with httpx.Client(transport=httpx.MockTransport(unexpected)) as http:
        generator = AnswerGenerator(ModelConfig("http://example.test/v1", "test"), http)
        text, mode = generator.answer("什么是协议？", [doc], started_at=perf_counter() - 5)
        assert mode == "extractive" and "[abc]" in text


def test_live_device_values_are_not_implied_by_course_material():
    item = {"kind": "concept", "question": "如何分配地址？", "id": "lease",
            "answer": "设备可使用动态地址分配协议。", "analysis": ""}
    generator = AnswerGenerator(ModelConfig())
    text, mode = generator.answer("这台机器的实际地址是多少？", [item])
    assert mode == "insufficient" and "观测" in text
    assert generator.answer("如何查询这台机器的实际地址？", [item])[1] == "extractive"
