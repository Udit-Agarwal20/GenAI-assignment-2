"""Source-span retrieval benchmarks with persisted per-question measurements."""
import asyncio
import math
import re
from statistics import mean, median
from time import perf_counter
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.retrieval import ready_indexes
from app.core.config import settings as workspace_settings
from app.core.database import get_db
from app.models import Document, EvaluationRun, Job
from app.rag.citations.validator import CITATIONS, CitationValidator
from app.rag.generation.generator import ABSTENTION, get_generator
from app.rag.retrieval.hybrid_retriever import SearchOptions, assemble_context, index_embedder, search
from app.workers.queue import progress, schedule

router = APIRouter()


class Span(BaseModel):
    start: int = Field(ge=0)
    end: int = Field(gt=0)
    page: int | None = Field(None, ge=1)

    @model_validator(mode="after")
    def valid_order(self):
        if self.end <= self.start:
            raise ValueError("Evidence end offset must follow start.")
        return self


class Example(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    expected_answer: str = Field("", max_length=4000)
    evidence: list[Span] = Field(default_factory=list, max_length=20)
    history: list[str] = Field(default_factory=list, max_length=4)
    category: str = Field("factual", max_length=60)
    review_required: bool = True


class EvaluationRequest(BaseModel):
    name: str = Field("Retrieval benchmark", min_length=1, max_length=100)
    index_ids: list[str] = Field(min_length=1, max_length=12)
    examples: list[Example] = Field(min_length=1, max_length=100)
    top_k: int = Field(5, ge=1, le=30)
    mode: Literal["dense", "hybrid", "lexical", "faiss"] = "hybrid"
    rerank: bool = False
    evaluate_answers: bool = False


def span_metrics(chunks, spans, k):
    if not spans:
        return None
    hits = set()
    rank_gains = []
    coverage = []
    for chunk in chunks[:k]:
        left, right = chunk["source_start_offset"], chunk["source_end_offset"]
        matches = {i for i, s in enumerate(spans)
                   if max(0, min(right, s.end) - max(left, s.start)) >= (s.end - s.start) * 0.5}
        new = matches - hits
        hits.update(matches)
        rank_gains.append(len(new))
    for s in spans:
        intervals = sorted((max(s.start, c["source_start_offset"]), min(s.end, c["source_end_offset"]))
                           for c in chunks[:k])
        end, used = s.start, 0
        for a, b in intervals:
            used += max(0, b - max(end, a))
            end = max(end, b)
        coverage.append(used / (s.end - s.start))
    return {"recall": len(hits) / len(spans), "precision": sum(bool(gain) for gain in rank_gains) / k,
            "hit_rate": int(bool(hits)), "mrr": next((1 / i for i, v in enumerate(rank_gains, 1) if v), 0),
            "ndcg": sum(v / math.log2(i + 2) for i, v in enumerate(rank_gains)) / len(spans),
            "evidence_coverage": mean(coverage)}


def evaluation_data(run):
    return {k: getattr(run, k) for k in ("id", "name", "status", "index_ids", "strategy_ids", "config", "results",
                                        "created_at", "completed_at")}


@router.get("")
async def list_evaluations(db: AsyncSession = Depends(get_db)):
    runs = (await db.scalars(select(EvaluationRun).order_by(EvaluationRun.created_at.desc()).limit(30))).all()
    output = []
    for run in runs:
        data = evaluation_data(run)
        data.pop("config")
        results = data.get("results") or {}
        data["results"] = {**results, "leaderboard": [
            {key: value for key, value in row.items() if key != "cases"}
            for row in results.get("leaderboard", [])
        ]}
        output.append(data)
    return output


@router.get("/{run_id}")
async def get_evaluation(run_id: str, db: AsyncSession = Depends(get_db)):
    run = await db.get(EvaluationRun, run_id)
    if not run:
        raise HTTPException(404, "Evaluation not found.")
    return evaluation_data(run)


@router.post("", status_code=202)
async def create_evaluation(req: EvaluationRequest, db: AsyncSession = Depends(get_db)):
    indexes = await ready_indexes(db, req.index_ids)
    if len({(i.document_id, i.manifest.get("version"), i.embedding_model) for i in indexes}) != 1:
        raise HTTPException(422, "Use the same document, version, and embedding model for every index.")
    if req.evaluate_answers and (not get_generator() or len(indexes) * len(req.examples) > 18):
        raise HTTPException(422, "Answer evaluation needs a configured generator and at most 18 index/question pairs.")
    if req.mode == "faiss":
        from importlib.util import find_spec
        if not find_spec("faiss"):
            raise HTTPException(409, "Install the optional FAISS baseline dependency first.")
    doc = await db.get(Document, indexes[0].document_id)
    source_len = len(doc.extracted_text)
    for item in req.examples:
        if any(s.end > source_len for s in item.evidence):
            raise HTTPException(422, f"Evidence offsets exceed the source for: {item.question}")
    config = {**req.model_dump(), "document_id": doc.id, "document_version": doc.sha256_hash}
    run = EvaluationRun(name=req.name, index_ids=req.index_ids, strategy_ids=[i.strategy_id for i in indexes], config=config)
    db.add(run)
    await db.flush()
    job = Job(type="evaluate", document_id=doc.id, progress={"evaluation_id": run.id, "message": "Queued"})
    db.add(job)
    await db.commit()
    schedule(job.id, run_benchmark, run.id, req)
    return {"evaluation": evaluation_data(run), "job_id": job.id}


def evaluation_query(example):
    return " ".join([*example.history[-1:], example.question])[:4000]


async def score_answer(example, rows, provider):
    t = perf_counter()
    evidence, context_tokens = assemble_context(rows, workspace_settings.max_context_tokens)
    answer = ABSTENTION
    if evidence:
        async with asyncio.timeout(100):
            answer = "".join([text async for text in provider.stream(evidence, example.history, example.question)]).strip()
    validation = CitationValidator().validate(answer, evidence)
    if not validation["valid"]:
        return {"status": "rejected", "generation_ms": round((perf_counter() - t) * 1000, 2),
                "citation_identifiers_valid": False, "context_reference_tokens": context_tokens}
    citations = validation["citations"]
    cited_spans = span_metrics(citations, example.evidence, max(1, len(citations)))
    correct_citations = sum(any(
        max(0, min(c["source_end_offset"], span.end) - max(c["source_start_offset"], span.start))
        >= (span.end - span.start) * .5 for span in example.evidence
    ) for c in citations)
    def normalize(value):
        return re.sub(r"[^\w]+", " ", CITATIONS.sub("", value).casefold()).strip()
    return {
        "status": "scored", "answer": answer, "citation_identifiers_valid": True,
        "citation_correctness": correct_citations / len(citations) if citations else None,
        "citation_coverage": cited_spans["recall"] if cited_spans else None,
        "answer_exact_match": (normalize(answer) == normalize(example.expected_answer)
                               if example.expected_answer and example.evidence else None),
        "abstention_correct": validation["abstained"] == (not example.evidence),
        "generation_ms": round((perf_counter() - t) * 1000, 2), "context_reference_tokens": context_tokens,
    }


async def run_benchmark(db, job, run_id, req):
    from datetime import datetime, timezone
    run = await db.get(EvaluationRun, run_id)
    run.status = "running"
    indexes = await ready_indexes(db, req.index_ids)
    settings = SearchOptions(retrieval_k=req.top_k, retrieval_mode="dense" if req.mode == "faiss" else req.mode,
                             rerank=req.rerank)
    vector_engine = "faiss" if req.mode == "faiss" else "qdrant"
    provider = get_generator() if req.evaluate_answers else None
    leaderboard = []
    warmup = "No query embedding is needed for lexical retrieval."
    if req.mode != "lexical":
        await progress(db, job, 0, len(indexes), "Warming shared query embeddings")
        adapter = index_embedder(indexes[0])
        try:
            queries = [evaluation_query(example) for example in req.examples]
            await adapter.embed_texts(queries, "query")
            warmup = "Shared query embeddings warmed before timing."
        except RuntimeError:
            warmup = "Query warm-up failed. Per-case failures are reported."
    for n, index in enumerate(indexes):
        await progress(db, job, n, len(indexes), f"Evaluating {index.strategy_id}")
        cases, latencies = [], []
        for example in req.examples:
            t = perf_counter()
            try:
                query = evaluation_query(example)
                rows, _ = await search([index], query, settings, vector_engine=vector_engine)
                latency = (perf_counter() - t) * 1000
                latencies.append(latency)
                case = {"question": example.question, "category": example.category,
                        "latency_ms": round(latency, 2), "retrieved": len(rows),
                        "metrics": span_metrics([r["chunk"] for r in rows], example.evidence, req.top_k)}
                if provider:
                    try:
                        case["answer_metrics"] = await score_answer(example, rows, provider)
                    except (RuntimeError, TimeoutError) as exc:
                        case["answer_metrics"] = {"status": "error", "error": type(exc).__name__}
                cases.append(case)
            except Exception as exc:
                cases.append({"question": example.question, "error": type(exc).__name__})
        values = [c["metrics"] for c in cases if c.get("metrics") is not None]
        aggregate = {key: round(mean(v[key] for v in values), 4) for key in values[0]} if values else {}
        latency = sorted(latencies)
        leaderboard.append({"index_id": index.id, "name": index.name, "strategy_id": index.strategy_id,
                            "metrics": aggregate, "failed": sum("error" in c for c in cases),
                            "scored_examples": len(values), "p50_ms": round(median(latency), 2) if latency else None,
                            "p95_ms": round(latency[math.ceil(len(latency) * .95) - 1], 2) if len(latency) >= 20 else None,
                            "index_size_bytes": index.index_size_bytes, "index_metrics": index.manifest.get("metrics"), "cases": cases})
    answer_failures = sum(case.get("answer_metrics", {}).get("status") in ("rejected", "error")
                          for row in leaderboard for case in row["cases"])
    run.results = {"leaderboard": leaderboard, "top_k": req.top_k, "mode": req.mode,
                   "scope": "retrieval and deterministic answer checks" if provider else "retrieval only",
                   "answer_failures": answer_failures, "span_overlap_threshold": 0.5, "timing_note": warmup}
    run.status = "completed" if not answer_failures and all(not row["failed"] for row in leaderboard) else "completed_with_errors"
    run.completed_at = datetime.now(timezone.utc)
    await progress(db, job, len(indexes), len(indexes), "Benchmark complete")
    return {"evaluation_id": run_id}
