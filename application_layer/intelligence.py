"""Animal-intelligence query layer over the scraped IFAW data.

One module serves every consumer: the /api/animals routes, the free-text
planner's behaviour notes, and the stdio MCP server (mcp_server.py) the agent
uses. Reads go to MongoDB (`animals`, `animal-behavior`, `characteristics`,
loaded by load_mongo.py); when Mongo is unreachable or unconfigured, the same
documents are rebuilt in-memory from the local crawl cache in data/ifaw/, so
the feature degrades to "last scrape" instead of erroring.

Everything returned is verbatim IFAW page text with its source URL — sourced
material, never modelling assumptions.
"""

from __future__ import annotations

import json
import os
import re
import threading
from typing import Optional

from .ifaw import IFAW_DIR

COLLECTIONS = ("animals", "animal-behavior", "characteristics")

# Nearest IFAW directory page for each sim species. IFAW has no orca page
# (orcas are only mentioned on group pages), so sr_orca stays unmapped rather
# than borrowing facts from a related species.
SPECIES_TO_IFAW: dict[str, Optional[dict]] = {
    "monk_seal": {"slug": "seals", "match_note": "IFAW covers seals as a family, not Hawaiian monk seals specifically"},
    "green_turtle": {"slug": "green-turtles", "match_note": "exact species match"},
    "sr_orca": None,
}

_lock = threading.Lock()
_cache: dict | None = None  # {"docs": {coll: {slug: doc}}, "source": "mongodb"|"local-cache"}


def _load_from_mongo(uri: str) -> dict[str, dict[str, dict]]:
    from pymongo import MongoClient

    client = MongoClient(uri, serverSelectionTimeoutMS=5_000)
    try:
        db = client.get_default_database("pan2")
        docs = {coll: {d["_id"]: d for d in db[coll].find()} for coll in COLLECTIONS}
        if not docs["animals"]:
            raise RuntimeError("Mongo `animals` collection is empty — run load_mongo.py")
        return docs
    finally:
        client.close()


def _load_from_local_cache() -> dict[str, dict[str, dict]]:
    from .mongo_store import build_docs

    crawl_path, animals_path = IFAW_DIR / "crawl.json", IFAW_DIR / "animals.json"
    if not (crawl_path.exists() and animals_path.exists()):
        raise RuntimeError(
            "Animal intelligence is unavailable: MongoDB is unreachable and there is no "
            f"local scrape cache in {IFAW_DIR}. Run `uv run python ingest_ifaw.py`.")
    crawl = json.loads(crawl_path.read_text())
    listing = json.loads(animals_path.read_text())
    docs = build_docs(listing["animals"], crawl["pages"], listing["retrieved"])
    return {coll: {d["_id"]: d for d in docs[coll]} for coll in COLLECTIONS}


def _docs() -> dict:
    """Load once per process; Mongo first, local scrape cache as fallback."""
    global _cache
    with _lock:
        if _cache is not None:
            return _cache
        uri = os.environ.get("MONGO_DB_CONNECTION_STRING", "")
        if uri:
            try:
                _cache = {"docs": _load_from_mongo(uri), "source": "mongodb"}
                return _cache
            except Exception:
                pass  # fall through to the local cache
        _cache = {"docs": _load_from_local_cache(), "source": "local-cache"}
        return _cache


def reset_cache() -> None:
    """For tests and after re-ingestion."""
    global _cache
    with _lock:
        _cache = None


def data_source() -> str:
    return _docs()["source"]


def _summary(core: dict) -> dict:
    return {"slug": core["_id"],
            **{k: core.get(k) for k in ("name", "url", "iucn_status", "endangered", "retrieved")}}


def list_animals(endangered_only: bool = False) -> list[dict]:
    """Directory summaries, name-sorted."""
    out = [_summary(a) for a in _docs()["docs"]["animals"].values()
           if not endangered_only or a.get("endangered")]
    return sorted(out, key=lambda a: (a["name"] or "").lower())


def get_animal(slug: str) -> Optional[dict]:
    """Full intelligence for one animal: status + behaviour + characteristics."""
    docs = _docs()["docs"]
    core = docs["animals"].get(slug)
    if core is None:
        return None
    behavior = docs["animal-behavior"].get(slug) or {}
    characteristics = docs["characteristics"].get(slug) or {}
    sections = behavior.get("sections", []) + characteristics.get("sections", [])
    return {
        **_summary(core),
        **{k: core.get(k) for k in ("status_quote", "source")},
        "behavior": behavior.get("sections", []),
        "characteristics": characteristics.get("sections", []),
        "key_facts": key_facts(sections),
    }


# Numeric facts worth surfacing as stat chips, by theme. Sentences are kept
# verbatim (sourced text), only categorized.
_FACT_KINDS: list[tuple[str, re.Pattern]] = [
    ("population", re.compile(r"population|individuals|left in the wild|left in the world|"
                              r"remain(?:ing)?|fewer than|estimated.{0,30}\d|survive", re.I)),
    ("lifespan", re.compile(r"lifespan|live(?:s)? (?:for|up to|around|about)|years old|years in the wild", re.I)),
    ("size", re.compile(r"weigh|pounds|kilograms|\bkg\b|lbs|feet|metres|meters|\btall\b|length|long\b", re.I)),
    ("speed", re.compile(r"km/h|mph|miles per hour|kilometers per hour|speed", re.I)),
]
_HAS_NUMBER = re.compile(r"\d")
_SENTENCE_SPLIT = re.compile(r"(?<=[.!?])\s+")


def key_facts(sections: list[dict], per_kind: int = 2) -> list[dict]:
    """Verbatim sentences with numbers, themed (population, lifespan, size,
    speed). Markdown links are flattened to their text first."""
    found: dict[str, list[str]] = {kind: [] for kind, _ in _FACT_KINDS}
    for section in sections:
        text = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", section["text"])  # [txt](url) -> txt
        for sentence in _SENTENCE_SPLIT.split(text):
            sentence = re.sub(r"\s+", " ", sentence).strip()
            if not (40 < len(sentence) < 320) or not _HAS_NUMBER.search(sentence):
                continue
            for kind, pat in _FACT_KINDS:
                if len(found[kind]) < per_kind and pat.search(sentence) and sentence not in found[kind]:
                    found[kind].append(sentence)
                    break
    return [{"kind": kind, "text": s} for kind, _ in _FACT_KINDS for s in found[kind]]


def search_animals(query: str, limit: int = 10) -> list[dict]:
    """Case-insensitive match over names, slugs, and section text."""
    q = query.strip().lower()
    if not q:
        return []
    docs = _docs()["docs"]
    scored = []
    for slug, core in docs["animals"].items():
        name = (core.get("name") or "").lower()
        score = 0
        if q in name or q in slug:
            score += 10
        for coll in ("animal-behavior", "characteristics"):
            doc = docs[coll].get(slug)
            if doc and any(q in s["text"].lower() for s in doc.get("sections", [])):
                score += 1
        if score:
            scored.append((score, core))
    scored.sort(key=lambda t: (-t[0], (t[1].get("name") or "").lower()))
    return [_summary(c) for _, c in scored[:limit]]


def species_intel(species_id: str) -> dict:
    """IFAW intelligence for a species id: curated sim species map via
    SPECIES_TO_IFAW; an IFAW slug (dropdown directory animals) is itself the page."""
    if species_id not in SPECIES_TO_IFAW and get_animal(species_id) is not None:
        return {"species_id": species_id, "ifaw_slug": species_id,
                "match_note": "exact IFAW directory page", "intel": get_animal(species_id)}
    mapping = SPECIES_TO_IFAW.get(species_id)
    if mapping is None:
        return {"species_id": species_id, "ifaw_slug": None, "match_note":
                "no IFAW directory page for this species", "intel": None}
    return {"species_id": species_id, "ifaw_slug": mapping["slug"],
            "match_note": mapping["match_note"], "intel": get_animal(mapping["slug"])}


def behavior_digest(species_id: str, max_chars: int = 700) -> Optional[str]:
    """Short IFAW-sourced behaviour summary for prompt enrichment (planner).
    Returns None when nothing is mapped/available — callers must degrade quietly."""
    try:
        intel = species_intel(species_id).get("intel")
    except RuntimeError:
        return None
    if not intel or not intel["behavior"]:
        return None
    parts: list[str] = []
    used = 0
    for s in intel["behavior"]:
        t = s["text"].strip()
        if used + len(t) > max_chars:
            t = t[: max_chars - used].rsplit(" ", 1)[0] + "…"
        parts.append(t)
        used += len(t)
        if used >= max_chars:
            break
    return " ".join(parts)
