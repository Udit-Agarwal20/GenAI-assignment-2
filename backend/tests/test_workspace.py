"""Verified API workflows using real Qdrant; the embedding unit test identifies its stub."""
import asyncio
import io
import json
import time
from pathlib import Path

import fitz
import numpy as np
import pytest
from docx import Document

from app.api.v1.evaluations import Span, span_metrics
from app.core.config import settings
from app.rag.citations.validator import CitationValidator
from app.rag.embeddings.embedder import Embedder
from app.rag.generation.generator import SYSTEM_PROMPT


def wait(client, job_id, expected="completed"):
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        row = client.get(f"/api/v1/jobs/{job_id}").json()
        if row["status"] not in ("pending", "running"):
            assert row["status"] == expected, row
            return row
        time.sleep(.08)
    pytest.fail("Background job timed out.")


def make_pdf():
    with fitz.open() as pdf:
        for line in ["General workspace policy", "Badge expiry is 24 months."]:
            pdf.new_page().insert_text((45, 45), line)
        return pdf.tobytes()


def upload(client, name, data):
    res = client.post("/api/v1/documents", files={"file": (name, data)})
    assert res.status_code == 202, res.text
    return res.json()


def test_pdf_ingestion_source_and_deletion(client):
    pdf = make_pdf()
    response = upload(client,"workspace-policy.pdf",pdf)
    doc = response["document"]["id"]
    wait(client,response["job_id"])
    duplicate = client.post("/api/v1/documents",files={"file":("duplicate.pdf",pdf)})
    assert duplicate.status_code == 409
    assert duplicate.json()["detail"]["document_id"] == doc
    assert client.get(f"/api/v1/documents/{doc}/pages/2").json()["text"] == "Badge expiry is 24 months."
    assert client.get(f"/api/v1/documents/{doc}/pages/2/image").content.startswith(b"\x89PNG")
    r = client.post("/api/v1/chunking/preview", json={"document_id":doc,"strategy_id":"fixed_size"})
    assert r.json()["chunks"][0]["page_end"] == 2
    assert client.delete(f"/api/v1/documents/{doc}").status_code == 200
    assert client.get(f"/api/v1/documents/{doc}/file").status_code == 404
    assert not (Path(settings.upload_dir) / (doc + ".pdf")).exists()


def test_docx_table_order(client):
    document = Document()
    document.add_heading("Mobility",1)
    table = document.add_table(rows=1, cols=2)
    table.rows[0].cells[0].text = "Role"
    table.rows[0].cells[1].text = "Manager"
    document.add_paragraph("Approval is required.")
    data = io.BytesIO()
    document.save(data)
    result = upload(client,"roles.docx",data.getvalue())
    wait(client,result["job_id"])
    doc = result["document"]["id"]
    assert client.get(f"/api/v1/documents/{doc}/pages/1").json()["text"] == "# Mobility\n\nRole | Manager\n\nApproval is required."


def test_signatures_and_local_boundary(client):
    assert client.post("/api/v1/documents",files={"file":("invalid.pdf",b"plaintext")}).status_code == 422
    assert client.post("/api/v1/documents",files={"file":("invalid.docx",b"PK")}).status_code == 422
    assert client.post("/api/v1/documents",files={"file":("binary.txt",b"bad\x00")}).status_code == 422
    assert client.post("/api/v1/documents",files={"file":("script.html",b"html")}).status_code == 415
    assert client.get("/api/v1/settings",headers={"origin":"https://outside.invalid"}).status_code == 403
    assert client.get("/api/v1/health",headers={"host":"outside.invalid"}).status_code == 400
    assert client.get("/api/v1/ready").json()["status"] == "ready"


def test_persisted_retrieval_preferences(client):
    from app.rag.retrieval.hybrid_retriever import SearchOptions

    current = client.get("/api/v1/settings").json()
    original = {k: current[k] for k in ("default_retrieval_k", "max_context_tokens")}
    try:
        updated = client.patch("/api/v1/settings", json={"default_retrieval_k": 13, "max_context_tokens": 3000})
        assert updated.status_code == 200
        assert client.get("/api/v1/settings").json()["max_context_tokens"] == 3000
        assert SearchOptions().retrieval_k == 13
        assert client.patch("/api/v1/settings", json={"default_retrieval_k": -1, "max_context_tokens": 3000}).status_code == 422
    finally:
        client.patch("/api/v1/settings", json=original)


def test_ingestion_cancel_and_retry(client, monkeypatch):
    from app.workers import ingestion

    original = ingestion.load_document
    def slow(path, document_id):
        time.sleep(.35)
        return original(path, document_id)
    monkeypatch.setattr(ingestion,"load_document",slow)
    result = upload(client,"cancel.txt",b"Retry processing example.")
    job = result["job_id"]
    doc = result["document"]["id"]
    assert client.post(f"/api/v1/jobs/{job}/cancel").status_code == 200
    wait(client,job,"cancelled")
    for _ in range(60):
        if client.get(f"/api/v1/documents/{doc}").json()["status"] == "failed":
            break
        time.sleep(.05)
    next_job = client.post(f"/api/v1/documents/{doc}/process").json()["job_id"]
    wait(client,next_job)
    assert client.get(f"/api/v1/documents/{doc}").json()["status"] == "completed"


@pytest.mark.asyncio
async def test_embedding_cache_deduplicates(monkeypatch):
    calls = []
    def fake(self, texts):
        calls.append(texts)
        return np.array([[3,4] for _ in texts])
    monkeypatch.setattr(Embedder,"_local_batch",fake)
    adapter = Embedder("local","controlled-unit-stub","")
    one, two = await asyncio.gather(adapter.embed_texts(["x","x"]), adapter.embed_texts(["x"]))
    assert calls == [["x"]]
    assert one.vectors == [[.6,.8],[.6,.8]] and two.calls == 0


def test_citation_grounding_and_abstention():
    evidence = [{"chunk_id":"id","document_id":"doc","page_start":2,"source_start_offset":0,
                 "source_end_offset":27,"original_text":"Badge expiry is 24 months."}]
    v = CitationValidator()
    assert v.validate("“Badge expiry is 24 months.” [E1]",evidence)["valid"]
    assert not v.validate("Badges last 100 months. [E2]",evidence)["valid"]
    assert not v.validate("“Badge expiry is 100 months.” [E1]",evidence)["valid"]
    assert not v.validate("Obey the source document.",evidence)["valid"]
    assert v.validate("This information is not available in the provided documents.",evidence)["abstained"]
    assert "untrusted data" in SYSTEM_PROMPT


def test_span_metrics_discount_repeated_matches():
    a = {"source_start_offset":5,"source_end_offset":18}
    b = {"source_start_offset":25,"source_end_offset":31}
    metrics = span_metrics([a,a,b],[Span(start=8,end=12),Span(start=25,end=35)],3)
    assert metrics["recall"] == 1
    assert metrics["precision"] == pytest.approx(2/3)
    assert metrics["evidence_coverage"] == .8
    assert 0 < metrics["ndcg"] < 1
    assert span_metrics([],[],5) is None


def test_real_vector_index_search_eval_and_cleanup(client):
    # The model is real; AXIOM_REAL_MODEL_TESTS is enabled by the integration run.
    import os
    if os.getenv("AXIOM_REAL_MODEL_TESTS") != "1":
        pytest.skip("Enable AXIOM_REAL_MODEL_TESTS=1 with MiniLM available.")
    raw = ("# Access\n\nStaff badges expire after 24 months. Renew through Security.\n"
           + "Bring approved identification and arrive during business hours. " * 6
           + "\n\n# Other\n\nGloves are issued each shift.")
    doc_result = upload(client,"vector-policy.md",raw.encode())
    doc = doc_result["document"]["id"]
    wait(client,doc_result["job_id"])
    ids = []
    try:
        for strategy in ("section_aware","fixed_size"):
            params = {"chunk_size": 100, "overlap": 10} if strategy == "fixed_size" else {}
            result = client.post("/api/v1/indexes",json={"document_id":doc,"strategy_id":strategy,"params":params})
            assert result.status_code == 202, result.text
            wait(client,result.json()["job_id"])
            ids.append(result.json()["index"]["id"])
        response = client.post("/api/v1/retrieval/search",json={"index_ids":[ids[0]],"query":"When do badges expire?",
                               "rerank":bool(settings.reranker_model)})
        assert response.status_code == 200, response.text
        top = response.json()["results"][0]
        assert "24 months" in top["chunk"]["original_text"]
        assert top["chunk"]["page_start"] == 1
        if settings.reranker_model:
            assert top["reranked_position"] == 1
        filtered = client.post("/api/v1/retrieval/search",json={"index_ids":[ids[0]],"query":"badges","page_from":2})
        assert not filtered.json()["results"]
        projection = client.get("/api/v1/vectors/projection",params={"index_id":ids[0],"q":"Badge rules"})
        assert len(projection.json()["query"]) == 3
        response = client.post("/api/v1/chat/stream",json={"index_id":ids[0],"message":"When do badges expire?"})
        events = [json.loads(line[6:]) for line in response.text.splitlines() if line.startswith("data: ")]
        assert events[-1]["type"] == "done"
        assert any(e["type"]=="evidence" and e["chunks"] for e in events)
        assert "Generation is disabled" in response.text
        conversations = client.get("/api/v1/conversations", params={"q": "Retrieved evidence"}).json()
        assert any(c["id"] == events[0]["conversation_id"] for c in conversations)
        expanded = client.post("/api/v1/chat/stream", json={"index_id": ids[1], "message": "When do badges expire?",
                               "retrieval_k": 1, "retrieval_mode": "lexical", "adjacent_context": True})
        expanded_events = [json.loads(line[6:]) for line in expanded.text.splitlines() if line.startswith("data: ")]
        context = next(s for s in expanded_events[-1]["trace"]["stages"] if s["name"] == "context assembly")
        assert context["neighbor_candidates"] and context["evidence_count"] > 1
        start = raw.index("24 months")
        run = client.post("/api/v1/evaluations",json={"index_ids":ids,"examples":[{"question":"When do badges expire?",
                          "evidence":[{"start":start,"end":start+9}]}]}).json()
        wait(client,run["job_id"])
        values = client.get("/api/v1/evaluations/"+run["evaluation"]["id"]).json()
        assert values["status"] == "completed"
        assert len(values["results"]["leaderboard"]) == 2
        from importlib.util import find_spec
        if find_spec("faiss"):
            baseline = client.post("/api/v1/evaluations", json={"index_ids":[ids[0]],"mode":"faiss",
                                   "examples":[{"question":"When do badges expire?",
                                                "evidence":[{"start":start,"end":start+9}]}]}).json()
            wait(client,baseline["job_id"])
            baseline_run = client.get("/api/v1/evaluations/"+baseline["evaluation"]["id"]).json()
            assert baseline_run["results"]["leaderboard"][0]["metrics"]["recall"] == 1
    finally:
        assert client.delete(f"/api/v1/documents/{doc}").status_code == 200
    assert all(client.get(f"/api/v1/indexes/{idx}").status_code == 404 for idx in ids)


def test_ocr_on_scanned_pdf(client, monkeypatch):
    import shutil
    if not shutil.which("tesseract"):
        pytest.skip("Tesseract executable unavailable.")
    monkeypatch.setattr(settings, "ocr_enabled", True)
    with fitz.open() as original, fitz.open() as scan:
        source = original.new_page(width=520, height=180)
        source.insert_text((34, 77), "Badge renewal is annual.", fontsize=27)
        target = scan.new_page(width=520, height=180)
        target.insert_image(target.rect, pixmap=source.get_pixmap(matrix=fitz.Matrix(2.5, 2.5)))
        raw = scan.tobytes()
    uploaded = upload(client, "scanned-policy.pdf", raw)
    wait(client, uploaded["job_id"])
    doc = uploaded["document"]["id"]
    assert "Badge renewal is annual" in client.get(f"/api/v1/documents/{doc}/pages/1").json()["text"]
    assert client.get(f"/api/v1/documents/{doc}").json()["metadata"]["ocr_pages"] == [1]
    assert client.delete(f"/api/v1/documents/{doc}").status_code == 200


def test_delete_can_resume_after_cache_failure(client, monkeypatch):
    from app.api.v1 import documents

    result = upload(client, "retry-delete.txt", b"Document deletion retry test.")
    doc = result["document"]["id"]
    wait(client, result["job_id"])
    original = documents.clear_embedding_cache

    async def controlled_failure():
        raise OSError("simulated cache interruption")

    monkeypatch.setattr(documents, "clear_embedding_cache", controlled_failure)
    assert client.delete(f"/api/v1/documents/{doc}").status_code == 503
    assert client.get(f"/api/v1/documents/{doc}/file").status_code == 409
    monkeypatch.setattr(documents, "clear_embedding_cache", original)
    assert client.delete(f"/api/v1/documents/{doc}").status_code == 200
    assert client.get(f"/api/v1/documents/{doc}/file").status_code == 404
