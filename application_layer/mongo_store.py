"""Load the scraped IFAW directory into MongoDB for the animal-intelligence MCP.

Collections (existing in the cluster, upserted by slug):
  animals          core record: name, url, IUCN status, endangered flag, quote
  animal-behavior  page sections about how the animal acts (social life,
                   communication, mating, movement, response to humans)
  characteristics  page sections describing the animal (appearance, size,
                   diet, habitat, lifespan, species/types)

Section texts stay verbatim from the crawled markdown so every fact remains
traceable to its IFAW page (each doc carries url + retrieved). Sections that
fit neither bucket (threats, FAQs, donation copy) are left out of the two
topic collections but counted in the report.

Needs MONGO_DB_CONNECTION_STRING in .env.
"""

from __future__ import annotations

import json
import os
import re

from pymongo import MongoClient, ReplaceOne

from .ifaw import IFAW_DIR, INDEX_URL

DEFAULT_DB = "pan2"

BEHAVIOR_KEYWORDS = (
    "behav", "social", "communicat", "mate", "mating", "breed", "reproduc",
    "hunt", "migrat", "sleep", "swim", "move", "intelligen", "aggress",
    "dangerous", "attack", "interact", "friendly", "play", "territor", "raise",
    "young", "pup", "calf", "cub",
)
CHARACTERISTIC_KEYWORDS = (
    "look like", "appearance", "size", "big", "tall", "long", "weigh", "heavy",
    "fast", "lifespan", "live", "habitat", "found", "eat", "diet", "species",
    "types of", "kinds of", "difference", "scientific name", "teeth", "fur",
    "color", "colour",
)

_HEADING_RE = re.compile(r"^#{1,5}\s+(.+)$", re.MULTILINE)

# Word-level cues for classifying prose paragraphs on pages without subheadings
# (several IFAW articles are plain prose under a single H1).
BEHAVIOR_WORDS = re.compile(
    r"\b(behaviou?r|social|solitary|communicat\w*|echolocat\w*|vocal\w*|mat(?:e|ing)|"
    r"breed\w*|courtship|territor\w*|aggress\w*|shy|elusive|nocturnal|diurnal|"
    r"hunt\w*|forag\w*|migrat\w*|swim\w*|dive|dives|diving|play\w*|groom\w*|"
    r"herd|pack|pod|troop|dominan\w*|raise their|calves|pups|cubs)\b", re.IGNORECASE)
CHARACTERISTIC_WORDS = re.compile(
    r"\b(weigh\w*|pounds|kilograms|kg|lbs|feet|metres|meters|centimetres|length|tall|"
    r"size|colou?r\w*|skin|fur|feathers|scales|fins?|snouts?|tusks?|horns?|teeth|"
    r"diet|carnivor\w*|herbivor\w*|omnivor\w*|eats?|feed\w*|prey|"
    r"habitats?|found in|native to|live in|lifespan|years old|subspecies|species of)\b",
    re.IGNORECASE)


def split_sections(markdown: str) -> list[dict]:
    """Split page markdown into [{heading, level, text}] on #–##### headings."""
    sections = []
    matches = list(_HEADING_RE.finditer(markdown))
    for i, m in enumerate(matches):
        end = matches[i + 1].start() if i + 1 < len(matches) else len(markdown)
        text = markdown[m.end():end].strip()
        if text:
            level = m.group(0).split(" ", 1)[0].count("#")
            sections.append({"heading": m.group(1).strip(), "level": level, "text": text[:8_000]})
    return sections


def classify(heading: str) -> str | None:
    h = heading.lower()
    if any(k in h for k in BEHAVIOR_KEYWORDS):
        return "behavior"
    if any(k in h for k in CHARACTERISTIC_KEYWORDS):
        return "characteristics"
    return None


def classify_paragraph(text: str) -> str | None:
    """Keyword-score a prose paragraph; needs a clear signal (>=2 hits) to land
    in a bucket, so boilerplate (donation copy, threats) stays out."""
    b = len(BEHAVIOR_WORDS.findall(text))
    c = len(CHARACTERISTIC_WORDS.findall(text))
    if max(b, c) < 2:
        return None
    return "behavior" if b > c else "characteristics"


def build_docs(animals: list[dict], pages: list[dict], retrieved: str) -> dict[str, list[dict]]:
    """Join the parsed animal list with its crawled pages into per-collection docs."""
    page_by_url = {p["url"]: p for p in pages}
    docs: dict[str, list[dict]] = {"animals": [], "animal-behavior": [], "characteristics": []}
    for a in animals:
        base = {"_id": a["slug"], "name": a["name"], "url": a["url"],
                "source": INDEX_URL, "retrieved": retrieved}
        docs["animals"].append({**base, "iucn_status": a["iucn_status"],
                                "endangered": a["endangered"], "status_quote": a["quote"]})
        page = page_by_url.get(a["url"])
        if not page:
            continue
        buckets: dict[str, list[dict]] = {"behavior": [], "characteristics": []}
        for section in split_sections(page["text"]):
            # H1 is the page title ("Vaquitas: Facts, Habitat, Diet...") — its
            # keywords describe the page, not the section, so never trust it.
            kind = classify(section["heading"]) if section["level"] >= 2 else None
            if kind:
                buckets[kind].append({"heading": section["heading"], "text": section["text"]})
                continue
            # No informative heading (prose articles, intro under the H1):
            # classify paragraph by paragraph instead.
            for para in re.split(r"\n{2,}", section["text"]):
                para = para.strip()
                if len(para) < 200:
                    continue
                pkind = classify_paragraph(para)
                if pkind:
                    buckets[pkind].append({"heading": section["heading"], "text": para[:8_000]})
        if buckets["behavior"]:
            docs["animal-behavior"].append({**base, "sections": buckets["behavior"]})
        if buckets["characteristics"]:
            docs["characteristics"].append({**base, "sections": buckets["characteristics"]})
    return docs


def store(docs: dict[str, list[dict]]) -> dict[str, int]:
    uri = os.environ.get("MONGO_DB_CONNECTION_STRING", "")
    if not uri:
        raise RuntimeError("MONGO_DB_CONNECTION_STRING is not set in .env")
    client: MongoClient = MongoClient(uri, serverSelectionTimeoutMS=20_000)
    try:
        db = client.get_default_database(DEFAULT_DB)
        written = {}
        for coll, items in docs.items():
            if items:
                db[coll].bulk_write([ReplaceOne({"_id": d["_id"]}, d, upsert=True) for d in items])
            # Drop stale docs from earlier IFAW loads (never touches docs from
            # other sources living in the same collections).
            stale = db[coll].delete_many(
                {"source": INDEX_URL, "_id": {"$nin": [d["_id"] for d in items]}})
            written[coll] = {"upserted": len(items), "stale_removed": stale.deleted_count}
        return written
    finally:
        client.close()


def load_ifaw_into_mongo() -> dict:
    crawl_path, animals_path = IFAW_DIR / "crawl.json", IFAW_DIR / "animals.json"
    if not (crawl_path.exists() and animals_path.exists()):
        raise RuntimeError(f"No scraped data in {IFAW_DIR}; run `uv run python ingest_ifaw.py` first")
    crawl = json.loads(crawl_path.read_text())
    listing = json.loads(animals_path.read_text())
    docs = build_docs(listing["animals"], crawl["pages"], listing["retrieved"])
    written = store(docs)
    return {
        "written": written,
        "behavior_coverage": f'{len(docs["animal-behavior"])}/{len(docs["animals"])}',
        "characteristics_coverage": f'{len(docs["characteristics"])}/{len(docs["animals"])}',
    }
