"""Run all strategies through the public preview contract."""
import pytest

from app.rag.chunking.registry import STRATEGY_METADATA, validate_config
from app.rag.chunking.spans import token_count, token_windows

SOURCE = (
    "# General Policy\n\nDr. Reyes issues badges. Badge A-211 expires after two years.\n"
    "1. Complete orientation.\n2. Bring proof of role.\n"
    "\n## Exception\n\nContractors have restricted access.\n"
    " | Type | Days |\n | Staff | 24 |\n" + "界🧪 café alpha policy wording " * 422
)
SEMANTIC = {"semantic", "adaptive_hybrid"}


@pytest.mark.parametrize("strategy", list(STRATEGY_METADATA))
def test_empty(client, strategy):
    result = client.post("/api/v1/chunking/preview", json={"strategy_id": strategy, "text": " \n "})
    assert result.status_code == 200, result.text
    assert result.json()["chunks"] == []


@pytest.mark.parametrize("strategy", list(STRATEGY_METADATA))
def test_exact_spans(client, strategy, monkeypatch):
    if strategy in SEMANTIC:
        from app.rag.embeddings.embedder import Embedder, EmbeddingResult

        async def controlled_embeddings(self, texts, task_type="document"):
            return EmbeddingResult([[1., 0.] if "orientation" in text else [0., 1.] for text in texts],
                                   self.identity, 2, 1)
        # Controlled boundary inputs. The rulebook benchmark separately verifies real MiniLM.
        monkeypatch.setattr(Embedder, "embed_texts", controlled_embeddings)
    config = {"chunk_size": 32, "overlap": 8} if strategy == "token_based" else {}
    result = client.post("/api/v1/chunking/preview", json={"strategy_id": strategy, "text": SOURCE, "params": config})
    assert result.status_code == 200, result.text
    data = result.json()
    chunks = data["chunks"]
    assert chunks
    assert len({c["chunk_id"] for c in chunks}) == len(chunks)
    assert data["metrics"]["source_coverage"] > .99
    assert all(c["page_start"] == 1 and c["page_end"] == 1 for c in chunks)
    for chunk in chunks:
        start, end = chunk["source_start_offset"], chunk["source_end_offset"]
        assert chunk["original_text"] == SOURCE[start:end]
        assert chunk["token_count"] == token_count(chunk["original_text"])
    if strategy == "token_based":
        assert all(c["token_count"] <= 32 for c in chunks)
    if strategy == "hierarchical":
        parents = {c["chunk_id"]: c for c in chunks if c["metadata"]["is_parent"]}
        assert parents
        assert all(c["parent_chunk_id"] in parents for c in chunks if not c["metadata"]["is_parent"])
    if strategy == "proposition_based":
        assert all(c["metadata"]["fallback"] for c in chunks)
    repeat = client.post("/api/v1/chunking/preview", json={"strategy_id": strategy, "text": SOURCE, "params": config})
    assert [x["chunk_id"] for x in repeat.json()["chunks"]] == [x["chunk_id"] for x in chunks]


def test_unicode_windows_and_overlap():
    text = " 🧪🧪星 café" * 15
    spans = list(token_windows(text, 15, 5))
    assert spans[0][0] == 0 and spans[-1][1] == len(text)
    assert all(b >= next_a for (_, b), (next_a, _) in zip(spans, spans[1:]))
    assert all(token_count(text[a:b]) <= 15 for a, b in spans)


@pytest.mark.parametrize(("strategy", "params"), [
    ("token_based", {"chunk_size": 32, "overlap": 32}),
    ("fixed_size", {"chunk_size": -5}),
    ("fixed_size", {"chunk_size": True}),
    ("recursive_character", {"separators": ["unknown"]}),
    ("hierarchical", {"parent_size": 100, "child_size": 200}),
    ("sentence_based", {"max_sentences": 4, "min_sentences": 5}),
    ("semantic", {"breakpoint_method": "std", "threshold": 90}),
])
def test_invalid_parameters(strategy, params):
    with pytest.raises(ValueError):
        validate_config(strategy, params)


def test_comparison_and_validation(client):
    path = "/api/v1/chunking/compare"
    assert client.post(path, json={"strategy_ids":["fixed_size"]}).status_code == 422
    result = client.post(path, json={"strategy_ids":["fixed_size","section_aware"], "text":SOURCE})
    assert result.status_code == 200
    assert result.json()["fixed_size"]["chunks"] != result.json()["section_aware"]["chunks"]
