"""Recompute the published scores without downloading private sources or models."""

import hashlib
import json
import statistics
from pathlib import Path

import pytest

from netrag.evaluate import read_rows, retrieval_metrics


EVAL = Path(__file__).resolve().parents[1] / "eval"


SUITES = ("confirmation", "holdout", "exam", "fresh", "blind")


@pytest.mark.parametrize("release,suite", [
    *((version, suite) for version in ("v1.2", "v1.3") for suite in SUITES),
    ("v1.3", "paraphrase"),
])
def test_report_matches_frozen_relevance_labels(release, suite):
    report = json.loads((EVAL / "results" / release / f"{suite}.json").read_text(encoding="utf-8"))
    path = EVAL / report["cases_file"]
    assert hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest() == report["cases_sha256"]
    cases = [case for case in read_rows(path) if case.get("relevant_ids")]
    assert len({case["id"] for case in cases}) == len(cases)
    if release == "v1.2":
        versions = ("v1.1", "initial", "v1.2") if "initial" in report else ("v1.1", "v1.2")
    else:
        versions = ("v1.2", "v1.3") if suite == "paraphrase" else ("v1.3",)
    for version in versions:
        summary = report[version]
        assert summary["ranking_cases"] == len(cases)
        metrics = []
        for case, result in zip(cases, summary["details"], strict=True):
            assert result["id"] == case["id"]
            sources = result["source_ids"]
            assert len(set(sources)) == len(sources) <= 3
            scores = retrieval_metrics(sources, set(case["relevant_ids"]))
            assert scores[0] == result["precision_at_3"]
            assert scores[1] == result["context_precision"]
            assert round(scores[0] * 3) == result["relevant_in_top_3"]
            metrics.append(scores)
        assert sum(round(row[0] * 3) for row in metrics) == summary["relevant_in_top_3"]
        fields = ("precision_at_3", "context_precision", "hit_at_3", "mrr_at_3")
        for key, values in zip(fields, zip(*metrics), strict=True):
            assert round(statistics.mean(values), 6) == summary[key]


def test_paraphrases_only_change_question_text():
    original = read_rows(EVAL / "retrieval-blind.jsonl")
    variants = read_rows(EVAL / "retrieval-paraphrase.jsonl")
    assert len(original) == len(variants) == 18
    for item, variant in zip(original, variants, strict=True):
        assert item["query"] != variant["query"]
        assert {**item, "query": variant["query"]} == variant
