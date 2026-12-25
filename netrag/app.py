"""FastAPI application for the network question-answering system."""

from __future__ import annotations

import os
import re
from contextlib import asynccontextmanager
from dataclasses import dataclass
from pathlib import Path
from time import perf_counter
from typing import Literal

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, field_validator

from . import __version__
from .corpus import Corpus, load_corpus
from .generation import AnswerGenerator, ModelConfig
from .providers import ENV_FILE, cloud_provider, load_env
from .retrieval import HybridRetriever

STATIC = Path(__file__).with_name("static")


class Query(BaseModel):
    query: str = Field(min_length=2, max_length=1500)
    year: int | None = Field(default=None, ge=1900, le=2100)
    strategy: Literal["hybrid", "dense", "bm25"] = "hybrid"

    @field_validator("query", mode="before")
    @classmethod
    def trim_query(cls, value: object) -> object:
        return value.strip() if isinstance(value, str) else value


@dataclass
class Service:
    corpus: Corpus
    retriever: HybridRetriever
    generator: AnswerGenerator
    by_id: dict[str, dict]
    knowledge_base: str
    rerank_provider: str | None
    chat_provider: str | None


def create_service(data_dir: str | Path | None = None, llm_config: ModelConfig | None = None,
                   *, demo: bool = False) -> Service:
    if not demo:
        data_dir = data_dir or os.getenv("NETRAG_DATA_DIR") or None
    corpus = load_corpus(data_dir, demo=demo)
    provider = cloud_provider()
    local_model = os.getenv("NETRAG_RERANKER_MODEL") or None
    url = os.getenv("NETRAG_RERANKER_URL", "").strip()
    # Explicit endpoints only receive their own key, never the preset's key.
    rank = provider if not (local_model or url) else None
    chat = provider if llm_config is None and not os.getenv("NETRAG_LLM_BASE_URL", "").strip() else None
    retriever = HybridRetriever(corpus.documents, embedding_model=os.getenv("NETRAG_EMBEDDING_MODEL") or None,
                                reranker_model=local_model,
                                reranker_url=rank.rerank_url if rank else url or None,
                                reranker_api_key=rank.key if rank else os.getenv("NETRAG_RERANKER_API_KEY"),
                                reranker_api_model=os.getenv("NETRAG_RERANKER_API_MODEL", "").strip()
                                or (rank.rerank_model if rank else None),
                                reranker_timeout=float(os.getenv("NETRAG_RERANKER_TIMEOUT", "4")),
                                rerank_k=int(os.getenv("NETRAG_RERANK_K", "8")),
                                candidate_k=int(os.getenv("NETRAG_CANDIDATE_K", "20")),
                                bm25_weight=float(os.getenv("NETRAG_BM25_WEIGHT", "1")),
                                dense_weight=float(os.getenv("NETRAG_DENSE_WEIGHT", "1")),
                                use_jieba=os.getenv("NETRAG_USE_JIEBA", "0") == "1",
                                use_faiss=os.getenv("NETRAG_USE_FAISS", "0") == "1")
    generator = AnswerGenerator(llm_config)
    return Service(corpus, retriever, generator, {doc["id"]: doc for doc in corpus.documents},
                   "custom" if data_dir else "demo" if demo else "bundled",
                   rank.name if rank else "custom" if url else None,
                   (chat.name if chat else "custom") if generator.config.configured else None)


def source_view(doc: dict, hit: dict | None = None) -> dict:
    public_fields = ("id", "kind", "year", "number", "question", "options", "answer", "analysis", "chapter", "tags",
                     "analysis_source",
                     "osi_layer", "tcpip_layer", "quality_flags", "source_url", "type", "score_points", "errata")
    view = {k: doc[k] for k in public_fields if k in doc}
    if hit is not None:
        view.update(score=hit["score"], channels=hit["channels"])
        signals = ("bm25_rank", "dense_rank", "bm25_score", "dense_score",
                   "fused_score", "rerank_score", "topic_coverage")
        view["ranking"] = {key: hit[key] for key in signals if key in hit}
    return view


def relevant_frequency(corpus: Corpus, docs: list[dict], limit: int = 6) -> list[dict]:
    tags = dict.fromkeys(tag for doc in docs for tag in doc["tags"] if tag in corpus.frequency)
    ordered = sorted(tags, key=lambda tag: -corpus.frequency[tag]["recent"])
    return [{"tag": tag, **corpus.frequency[tag]} for tag in ordered[:limit]]


def create_app(data_dir: str | Path | None = None, llm_config: ModelConfig | None = None, *,
               demo: bool = False, env_file: Path | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        if env_file is not None:
            load_env(env_file)
        app.state.service = create_service(data_dir, llm_config, demo=demo)
        yield

    app = FastAPI(title="网络问答实验室 · NetRAG 408", version=__version__, lifespan=lifespan,
                  description="计算机网络考点与 408 真题的混合检索及来源可追溯问答")
    app.mount("/static", StaticFiles(directory=STATIC), name="static")

    @app.middleware("http")
    async def privacy_headers(request: Request, call_next):
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        if request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        elif request.url.path == "/" or request.url.path.startswith("/static/"):
            response.headers["Content-Security-Policy"] = "default-src 'self'; img-src 'self' data:; object-src 'none'; base-uri 'none'; frame-ancestors 'none'"
            response.headers["Referrer-Policy"] = "no-referrer"
        return response

    @app.get("/", include_in_schema=False)
    def homepage():
        return FileResponse(STATIC / "index.html")

    @app.get("/api/health")
    def health(request: Request):
        svc: Service = request.app.state.service
        exams = [doc for doc in svc.corpus.documents if doc["kind"] == "exam"]
        return {"status": "ok", "version": __version__, "mode": svc.corpus.mode, "exam_count": len(exams),
                "concept_count": len(svc.corpus.documents) - len(exams), "years": svc.corpus.years,
                "dense_backend": Path(svc.retriever.dense_backend).name,
                "reranker": Path(svc.retriever.reranker_backend).name,
                "vector_index": svc.retriever.vector_index, "tokenizer": svc.retriever.tokenizer_backend,
                "knowledge_base": svc.knowledge_base, "rerank_provider": svc.rerank_provider,
                "llm_provider": svc.chat_provider, "llm_configured": svc.generator.config.configured}

    @app.get("/api/catalog")
    def catalog(request: Request):
        """Small index for browsing. Fetch answers only when a source is opened."""
        svc: Service = request.app.state.service
        fields = ("id", "kind", "year", "number", "type", "chapter", "chapter_number", "tags")
        entries = []
        for doc in svc.corpus.documents:
            item = {field: doc[field] for field in fields if field in doc}
            question = re.sub(r"!\[[^\]]*\]\([^)]+\)", "［题图］", doc["question"])
            question = re.sub(r"(?is)<table\b.*?</table>", "［表格］", question)
            item["preview"] = " ".join(question.split())[:180]
            entries.append(item)
        return {"items": entries}

    @app.get("/api/sources/{source_id}")
    def source(source_id: str, request: Request):
        svc: Service = request.app.state.service
        if source_id not in svc.by_id:
            raise HTTPException(404, "未找到此来源。")
        return source_view(svc.by_id[source_id])

    @app.get("/api/frequency")
    def frequency(request: Request):
        svc: Service = request.app.state.service
        return {"mode": svc.corpus.mode, "tags": [{"tag": tag, **stats} for tag, stats in
                sorted(svc.corpus.frequency.items(), key=lambda item: (-item[1]["recent"], item[0]))]}

    def run(query: Query, svc: Service, ask: bool):
        start = perf_counter()
        result = svc.retriever.search(query.query, k=3, year=query.year, strategy=query.strategy)
        sources = [source_view(hit["document"], hit) for hit in result["results"]]
        body = {"query_info": result["query_info"], "sources": sources,
                "retrieval_ms": round((perf_counter() - start) * 1000, 2),
                "frequency": relevant_frequency(svc.corpus, sources)}
        if ask:
            exam_id = result["query_info"].get("exam_id")
            body["generation_status"] = "skipped"
            if exam_id and query.year and not exam_id.startswith(f"{query.year}_"):
                answer = f"题号中的年份与筛选的 {query.year} 年不一致。请切换年份或选择「全部年份」后重试。"
                mode = "insufficient"
            else:
                answer, mode = svc.generator.answer(query.query, sources, exact=bool(exam_id),
                                                    started_at=start, trace=body)
            body.update(answer=answer, mode=mode)
        body["elapsed_ms"] = round((perf_counter() - start) * 1000, 2)
        return body

    @app.post("/api/search")
    def search(query: Query, request: Request):
        return run(query, request.app.state.service, ask=False)

    @app.post("/api/ask")
    def ask(query: Query, request: Request):
        return run(query, request.app.state.service, ask=True)

    return app


app = create_app(env_file=ENV_FILE)
