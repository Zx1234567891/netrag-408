"""Recompute the published scores without downloading private sources or models."""

import hashlib
import json
import statistics
from pathlib import Path

import pytest

from netrag.evaluate import read_rows, retrieval_metrics


EVAL = Path(__file__).resolve().parents[1] / "eval"
SAMPLES = EVAL / "samples"


SUITES_V12 = ("confirmation", "holdout", "exam", "fresh", "blind")
SUITES_V13 = (*SUITES_V12, "paraphrase")
SUITES_V14 = (*SUITES_V13, "robustness")


@pytest.mark.parametrize("release,suite", [
    *(("v1.2", suite) for suite in SUITES_V12),
    *(("v1.3", suite) for suite in SUITES_V13),
    *(("v1.4", suite) for suite in SUITES_V14),
    *(("v1.5", suite) for suite in SUITES_V14),
])
def test_report_matches_frozen_relevance_labels(release, suite):
    directory = EVAL / "results" / release
    report = json.loads((directory / f"{suite}.json").read_text(encoding="utf-8"))
    assert report["cases_file"] == ("exam.jsonl" if suite == "exam" else f"retrieval-{suite}.jsonl")
    path = SAMPLES / report["cases_file"]
    assert hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest() == report["cases_sha256"]
    cases = [case for case in read_rows(path) if case.get("relevant_ids")]
    assert len({case["id"] for case in cases}) == len(cases)
    if release == "v1.2":
        versions = ("v1.1", "initial", "v1.2") if "initial" in report else ("v1.1", "v1.2")
    else:
        previous, new_suite = {
            "v1.3": ("v1.2", "paraphrase"),
            "v1.4": ("v1.3", "robustness"),
            "v1.5": ("v1.4", None),
        }[release]
        if suite == new_suite:
            versions = (previous, release)
        else:
            versions = (release,)
            assert report["prior_results"] == f"../{previous}/{suite}.json"
            prior = json.loads((directory / report["prior_results"]).read_text(encoding="utf-8"))
            assert prior["cases_sha256"] == report["cases_sha256"]
        assert {key for key in report if key.startswith("v1.")} == set(versions)
    for version in versions:
        summary = report[version]
        assert summary["ranking_cases"] == len(cases)
        metrics = []
        hits = 0
        shortlist_hits = 0
        for case, result in zip(cases, summary["details"], strict=True):
            assert result["id"] == case["id"]
            sources = result["source_ids"]
            assert len(set(sources)) == len(sources) <= 3
            relevant = set(case["relevant_ids"])
            matched = len(relevant.intersection(sources))
            hits += matched
            if version == "v1.5":
                shortlist = result["shortlist_ids"]
                assert isinstance(shortlist, list)
                assert all(isinstance(item, str) and item for item in shortlist)
                assert len(shortlist) == len(set(shortlist)) <= report["rerank_k"]
                if shortlist:
                    assert set(sources) <= set(shortlist)
                # Exact lookup and fallback paths can bypass the reranker.
                candidates = set(shortlist).union(sources)
                shortlist_hits += min(3, len(relevant.intersection(candidates)))
            scores = retrieval_metrics(sources, relevant)
            assert matched / 3 == scores[0] == result["precision_at_3"]
            assert scores[1] == result["context_precision"]
            assert matched == result["relevant_in_top_3"]
            metrics.append(scores)
        assert hits == summary["relevant_in_top_3"]
        if version == "v1.5":
            assert hits <= shortlist_hits == summary["relevant_in_shortlist_capped_at_3"]
        assert round(hits / (3 * len(cases)), 6) == summary["precision_at_3"]
        fields = ("precision_at_3", "context_precision", "hit_at_3", "mrr_at_3")
        for key, values in zip(fields, zip(*metrics), strict=True):
            assert round(statistics.mean(values), 6) == summary[key]


@pytest.mark.parametrize("sources,suite", [
    (("retrieval-blind.jsonl",), "paraphrase"),
    (("exam.jsonl", "retrieval-fresh.jsonl"), "robustness"),
])
def test_paraphrases_only_change_question_text(sources, suite):
    original = [row for name in sources for row in read_rows(SAMPLES / name) if row.get("relevant_ids")]
    variants = read_rows(SAMPLES / f"retrieval-{suite}.jsonl")
    assert len(original) == len(variants) == 18 * len(sources)
    for item, variant in zip(original, variants, strict=True):
        assert item["query"] != variant["query"]
        assert {**item, "query": variant["query"]} == variant


def test_robustness_baseline_shortlist_matches_historical_results():
    root = EVAL / "results" / "v1.5"
    report = json.loads((root / "robustness.json").read_text(encoding="utf-8"))
    previous = json.loads((root / report["prior_results"]).read_text(encoding="utf-8"))
    cases = read_rows(SAMPLES / report["cases_file"])
    upper = 0
    for case, row, before in zip(cases, report["v1.5"]["details"], previous["v1.4"]["details"], strict=True):
        assert case["id"] == before["id"] == row["id"]
        candidates = row["prior_shortlist_ids"]
        assert len(candidates) == len(set(candidates)) <= previous["rerank_k"]
        assert set(before["source_ids"]) <= set(candidates)
        upper += min(3, len(set(case["relevant_ids"]).intersection(candidates)))
    assert upper == report["prior_relevant_in_shortlist_capped_at_3"]
