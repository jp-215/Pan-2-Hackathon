"""Animal-intelligence layer: section bucketing and the local-cache fallback."""

from __future__ import annotations

import json

import pytest

from application_layer import intelligence
from application_layer.mongo_store import build_docs, classify, classify_paragraph, split_sections

PAGE = """# Vaquitas: Facts, Habitat, Diet, and Conservation Status

Known for their elusive nature, vaquitas tend to shy away from boats and human
activity. These expert and graceful swimmers come up to the surface to breathe,
and they communicate using echolocation by emitting high-frequency clicks that
reflect off objects around them in murky waters where visibility is reduced.

##### What do vaquitas look like?

They have chunky bodies and rounded heads with no snouts, dark rings around
their eyes, and grey skin that fades into a paler grey color on the underside.

##### Are vaquitas endangered?

Yes, according to the IUCN Red List, vaquitas are critically endangered.
"""


def test_split_sections_keeps_levels():
    sections = split_sections(PAGE)
    assert [s["level"] for s in sections] == [1, 5, 5]


def test_heading_classification():
    assert classify("How do seals communicate?") == "behavior"
    assert classify("What do vaquitas look like?") == "characteristics"
    # "endangered" must not hit the "dangerous" behaviour keyword
    assert classify("Are vaquitas endangered?") is None


def test_paragraph_classification_needs_clear_signal():
    assert classify_paragraph("They communicate using echolocation and are social swimmers.") == "behavior"
    assert classify_paragraph("Donate today to protect wildlife everywhere.") is None


def test_build_docs_buckets_prose_pages():
    animals = [{"slug": "vaquitas", "name": "Vaquita", "url": "https://www.ifaw.org/animals/vaquitas",
                "iucn_status": "critically endangered", "endangered": True, "quote": None}]
    pages = [{"url": "https://www.ifaw.org/animals/vaquitas", "title": "Vaquitas", "text": PAGE}]
    docs = build_docs(animals, pages, retrieved="2026-12-13T00:00:00Z")
    behavior = docs["animal-behavior"][0]["sections"]
    chars = docs["characteristics"][0]["sections"]
    assert any("echolocation" in s["text"] for s in behavior)
    assert any("look like" in (s["heading"] or "") for s in chars)
    # H1-title keywords ("Diet", "Habitat") must not swallow the intro prose
    assert not any("elusive nature" in s["text"] for s in chars)


def test_local_cache_fallback(tmp_path, monkeypatch):
    monkeypatch.delenv("MONGO_DB_CONNECTION_STRING", raising=False)
    monkeypatch.setattr(intelligence, "IFAW_DIR", tmp_path)
    import application_layer.ifaw as ifaw_mod
    monkeypatch.setattr(ifaw_mod, "IFAW_DIR", tmp_path)
    (tmp_path / "crawl.json").write_text(json.dumps({
        "retrieved": "2026-12-13T00:00:00Z",
        "pages": [{"url": "https://www.ifaw.org/animals/vaquitas", "title": "Vaquitas", "text": PAGE}],
    }))
    (tmp_path / "animals.json").write_text(json.dumps({
        "retrieved": "2026-12-13T00:00:00Z",
        "animals": [{"slug": "vaquitas", "name": "Vaquita",
                     "url": "https://www.ifaw.org/animals/vaquitas",
                     "iucn_status": "critically endangered", "endangered": True, "quote": None}],
    }))
    intelligence.reset_cache()
    try:
        assert intelligence.data_source() == "local-cache"
        assert [a["slug"] for a in intelligence.list_animals(endangered_only=True)] == ["vaquitas"]
        intel = intelligence.get_animal("vaquitas")
        assert intel["iucn_status"] == "critically endangered"
        assert intel["behavior"] and intel["characteristics"]
        assert intelligence.get_animal("unicorns") is None
        assert intelligence.search_animals("echolocation")[0]["slug"] == "vaquitas"
    finally:
        intelligence.reset_cache()


def test_species_mapping_is_honest():
    # sr_orca has no IFAW page — it must stay unmapped, never borrow facts.
    assert intelligence.SPECIES_TO_IFAW["sr_orca"] is None
    assert intelligence.SPECIES_TO_IFAW["green_turtle"]["slug"] == "green-turtles"


def test_behavior_digest_absent_species(monkeypatch):
    def boom():
        raise RuntimeError("nothing available")
    monkeypatch.setattr(intelligence, "_docs", boom)
    assert intelligence.behavior_digest("monk_seal") is None
