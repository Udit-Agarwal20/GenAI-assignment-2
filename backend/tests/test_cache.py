import pytest

from app.rag.embeddings.embedder import Embedder


@pytest.mark.asyncio
async def test_persisted_vectors_reused_across_adapter_instances(monkeypatch):
    seen = []
    def controlled_encoding(self, inputs):
        seen.append(inputs)
        return [[3., 4.] for _ in inputs]
    monkeypatch.setattr(Embedder, "_local_batch", controlled_encoding)
    first = Embedder("local", "persistent-unit-stub", "test")
    second = Embedder("local", "persistent-unit-stub", "test")
    assert (await first.embed_texts(["test cache persistence"])).calls == 1
    assert (await second.embed_texts(["test cache persistence"])).calls == 0
    assert len(seen) == 1
