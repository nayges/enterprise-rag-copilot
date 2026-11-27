import math

from app.config import Settings
from app.services.embeddings import HashingEmbedder, OpenAICompatibleEmbedder, get_embedder
from app.services.vector_store import VectorStore


def _cos(a, b):
    return sum(x * y for x, y in zip(a, b))


def test_hashing_embedder_is_deterministic_and_normalised():
    e = HashingEmbedder(256)
    a1, a2 = e.embed(["vacation days per year", "vacation days per year"])
    assert a1 == a2 and len(a1) == 256
    assert math.isclose(math.sqrt(sum(v * v for v in a1)), 1.0, rel_tol=1e-9)


def test_hashing_embedder_similarity_orders_related_text_higher():
    e = HashingEmbedder(512)
    q, near, far = e.embed(["how many vacation days", "employees receive 20 days of paid vacation", "SEV1 incidents page on-call"])
    assert _cos(q, near) > _cos(q, far)


def test_empty_text_embeds_to_zero_safe_vector():
    v = HashingEmbedder(64).embed([""])[0]
    assert all(x == 0 for x in v)


def test_embedder_selection():
    assert isinstance(get_embedder(Settings(embeddings_provider="hashing")), HashingEmbedder)
    assert isinstance(get_embedder(Settings(embeddings_provider="openai-compatible", embeddings_api_key="k")), OpenAICompatibleEmbedder)
    # no key -> falls back to the local embedder
    assert isinstance(get_embedder(Settings(embeddings_provider="openai-compatible")), HashingEmbedder)


def test_vector_store_filters_by_role_and_current_version():
    st = Settings(qdrant_url=None, qdrant_path=":memory:", qdrant_collection="unit_vs")
    vs = VectorStore(st, 4)
    vs.recreate()
    vs.upsert([(1, [1, 0, 0, 0], {"role_ids": [1], "is_current": True}),
               (2, [1, 0, 0, 0], {"role_ids": [2], "is_current": True}),
               (3, [1, 0, 0, 0], {"role_ids": [1], "is_current": False})])
    assert [i for i, _ in vs.search([1, 0, 0, 0], [1], 10)] == [1]
    assert {i for i, _ in vs.search([1, 0, 0, 0], [1, 2], 10)} == {1, 2}
    vs.set_payload([3], {"is_current": True})
    assert {i for i, _ in vs.search([1, 0, 0, 0], [1], 10)} == {1, 3}
    vs.delete([1, 3])
    assert vs.search([1, 0, 0, 0], [1], 10) == [] and vs.count() == 1
