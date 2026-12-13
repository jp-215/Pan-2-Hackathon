"""Scrape IFAW's animal directory with Apify and build an endangered-species list.

Flow:
  1. Apify Website Content Crawler starts at https://www.ifaw.org/animals and
     follows only /animals/* links (depth 1) — the index plus every animal page.
  2. Candidate sentences mentioning an IUCN category (or "IUCN"/"Red List")
     are pulled mechanically from each page's markdown, then Claude assigns
     the page animal's OWN status from that evidence with a verbatim quote.
     Regex alone misfires here: e.g. the domestic-cats page says "endangered"
     only about species cats threaten — its own status must stay null.
  3. Results land in data/ifaw/: the raw crawl (crawl.json) and the parsed
     list (animals.json) with an `endangered` flag for CR/EN/EW species.

The crawl can exceed the Apify sync endpoint's window (113 pages), so this
module starts an async actor run and polls it, unlike ingest.crawl().
Needs APIFY_TOKEN and ANTHROPIC_API_KEY in .env.
"""

from __future__ import annotations

import json
import os
import re
import time
from typing import Optional

import httpx
from pydantic import BaseModel, Field

from .config import PROJECT_ROOT

APIFY_ACTOR = "apify~website-content-crawler"
APIFY_BASE = "https://api.apify.com/v2"

INDEX_URL = "https://www.ifaw.org/animals"
IFAW_DIR = PROJECT_ROOT / "data" / "ifaw"

# IUCN Red List categories, longest first so "critically endangered" wins over
# "endangered" when both would match at the same spot.
IUCN_STATUSES = [
    "critically endangered",
    "extinct in the wild",
    "near threatened",
    "least concern",
    "data deficient",
    "endangered",
    "vulnerable",
    "extinct",
]
ENDANGERED = {"critically endangered", "endangered", "extinct in the wild"}
_STATUS_RE = re.compile("|".join(re.escape(s) for s in IUCN_STATUSES), re.IGNORECASE)
_ANCHOR_RE = re.compile(r"IUCN|Red List|conservation status", re.IGNORECASE)


def crawl_directory(token: str, timeout_s: float = 900.0) -> list[dict]:
    """Crawl the IFAW animals index + every /animals/* page. Returns
    [{url, title, text}] per page, markdown text."""
    payload = {
        "startUrls": [{"url": INDEX_URL}],
        "maxCrawlDepth": 1,
        "maxCrawlPages": 150,
        "includeUrlGlobs": [{"glob": "https://www.ifaw.org/animals/**"}],
        "crawlerType": "cheerio",
        "removeCookieWarnings": True,
        "saveMarkdown": True,
    }
    with httpx.Client(timeout=60.0) as client:
        resp = client.post(
            f"{APIFY_BASE}/acts/{APIFY_ACTOR}/runs",
            params={"token": token},
            json=payload,
        )
        resp.raise_for_status()
        run = resp.json()["data"]
        run_id, dataset_id = run["id"], run["defaultDatasetId"]

        deadline = time.monotonic() + timeout_s
        status = run["status"]
        while status in ("READY", "RUNNING"):
            if time.monotonic() > deadline:
                client.post(f"{APIFY_BASE}/actor-runs/{run_id}/abort", params={"token": token})
                raise RuntimeError(f"Apify run {run_id} exceeded {timeout_s:.0f}s; aborted")
            time.sleep(10)
            resp = client.get(f"{APIFY_BASE}/actor-runs/{run_id}", params={"token": token})
            resp.raise_for_status()
            status = resp.json()["data"]["status"]
        if status != "SUCCEEDED":
            raise RuntimeError(f"Apify run {run_id} finished with status {status}")

        items: list[dict] = []
        offset = 0
        while True:
            resp = client.get(
                f"{APIFY_BASE}/datasets/{dataset_id}/items",
                params={"token": token, "offset": offset, "limit": 500},
            )
            resp.raise_for_status()
            batch = resp.json()
            items.extend(batch)
            if len(batch) < 500:
                break
            offset += len(batch)

    pages = []
    for item in items:
        text = item.get("markdown") or item.get("text") or ""
        if text.strip():
            pages.append({
                "url": (item.get("url") or "").split("?")[0].rstrip("/"),
                "title": (item.get("metadata") or {}).get("title") or "",
                "text": text[:80_000],
            })
    if not pages:
        raise RuntimeError("Apify crawl returned no page content")
    return pages


def status_evidence(text: str, max_sentences: int = 8) -> list[str]:
    """Sentences that mention an IUCN category or the Red List — the only
    material Claude sees, so quotes stay verbatim-checkable."""
    sentences = re.split(r"(?<=[.!?])\s+|\n+", text)
    hits = []
    for s in sentences:
        s = re.sub(r"\s+", " ", s).strip()
        if s and (_STATUS_RE.search(s) or _ANCHOR_RE.search(s)):
            hits.append(s[:400])
        if len(hits) >= max_sentences:
            break
    return hits


class AnimalStatus(BaseModel):
    slug: str
    common_name: str = Field(description="Short common name of the animal, e.g. 'Amur leopard' — "
                                         "no title suffixes like 'Facts' or '| IFAW'")
    iucn_status: Optional[str] = Field(
        default=None,
        description="IUCN Red List category the evidence states for THIS animal itself "
                    "(lowercase, e.g. 'critically endangered'); null if the evidence does not "
                    "state this animal's own status. Statuses of OTHER species mentioned on the "
                    "page (e.g. prey or species it threatens) must NOT be used.")
    quote: Optional[str] = Field(default=None,
                                 description="Verbatim evidence sentence stating the status; null if none")


class StatusBatch(BaseModel):
    animals: list[AnimalStatus]


def extract_statuses(candidates: list[dict], chunk_size: int = 20) -> dict[str, AnimalStatus]:
    """Claude assigns each animal's own IUCN status from its evidence sentences.
    candidates: [{slug, title, evidence: [str]}]. Returns {slug: AnimalStatus}."""
    import anthropic

    if not os.environ.get("ANTHROPIC_API_KEY"):
        raise RuntimeError("ANTHROPIC_API_KEY is not set in .env (needed for status extraction)")
    model = os.environ.get("WHATIF_LLM_MODEL", "claude-opus-5")
    client = anthropic.Anthropic()
    out: dict[str, AnimalStatus] = {}
    for i in range(0, len(candidates), chunk_size):
        chunk = candidates[i:i + chunk_size]
        corpus = "\n\n".join(
            f"=== ANIMAL slug={c['slug']} page-title={c['title']!r} ===\n" +
            ("\n".join(f"- {s}" for s in c["evidence"]) or "(no status-related sentences on page)")
            for c in chunk)
        response = client.messages.parse(
            model=model,
            max_tokens=4000,
            system=(
                "Each block below is evidence from one IFAW animal page. For each animal, report "
                "the IUCN Red List status the evidence states for that animal ITSELF, with the "
                "verbatim sentence as quote. If the evidence only mentions statuses of other "
                "species (prey, threatened species, sub-species exceptions), or states no status, "
                "return null — never infer from your own knowledge. Also return a clean short "
                "common_name derived from the page title or slug. Return one entry per block, "
                "same slugs."
            ),
            messages=[{"role": "user", "content": corpus}],
            output_format=StatusBatch,
        )
        for a in response.parsed_output.animals:
            status = (a.iucn_status or "").strip().lower() or None
            if status is not None and status not in IUCN_STATUSES:
                status = None
            a.iucn_status = status
            out[a.slug] = a
    return out


def parse_animals(pages: list[dict]) -> list[dict]:
    """Turn crawled /animals/<slug> pages into status records (Claude-checked)."""
    candidates = []
    for page in sorted(pages, key=lambda p: p["url"]):
        if page["url"].rstrip("/") == INDEX_URL or "/animals/" not in page["url"]:
            continue
        slug = page["url"].rsplit("/", 1)[-1]
        candidates.append({"slug": slug, "url": page["url"],
                           "title": page["title"].split("|")[0].strip() or slug,
                           "evidence": status_evidence(page["text"])})

    statuses = extract_statuses([{k: c[k] for k in ("slug", "title", "evidence")} for c in candidates])

    animals = []
    for c in candidates:
        s = statuses.get(c["slug"])
        fallback_name = c["slug"].replace("-", " ").capitalize()
        animals.append({
            "name": (s.common_name.strip() if s and s.common_name.strip() else fallback_name),
            "slug": c["slug"],
            "url": c["url"],
            "iucn_status": s.iucn_status if s else None,
            "endangered": (s.iucn_status in ENDANGERED) if s and s.iucn_status else None,
            "quote": s.quote if s else None,
        })
    return animals


def _write_outputs(pages: list[dict], animals: list[dict]) -> dict:
    retrieved = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    IFAW_DIR.mkdir(parents=True, exist_ok=True)
    (IFAW_DIR / "crawl.json").write_text(
        json.dumps({"retrieved": retrieved, "pages": pages}, ensure_ascii=False) + "\n")
    (IFAW_DIR / "animals.json").write_text(json.dumps({
        "source": INDEX_URL,
        "method": "apify_website_content_crawler + claude status extraction",
        "retrieved": retrieved,
        "animals": animals,
    }, indent=2, ensure_ascii=False) + "\n")

    endangered = [a for a in animals if a["endangered"]]
    return {
        "pages_crawled": len(pages),
        "animals": len(animals),
        "endangered": len(endangered),
        "endangered_names": [f"{a['name']} ({a['iucn_status']})" for a in endangered],
        "no_status": [a["slug"] for a in animals if a["iucn_status"] is None],
        "written": [str(IFAW_DIR / "crawl.json"), str(IFAW_DIR / "animals.json")],
    }


def ingest_ifaw(token: str) -> dict:
    """Crawl, extract, persist. Returns a summary report."""
    pages = crawl_directory(token)
    return _write_outputs(pages, parse_animals(pages))


def reparse_from_cache() -> dict:
    """Re-run extraction over the cached crawl (no Apify call)."""
    cache = IFAW_DIR / "crawl.json"
    if not cache.exists():
        raise RuntimeError(f"No cached crawl at {cache}; run a full ingest first")
    pages = json.loads(cache.read_text())["pages"]
    return _write_outputs(pages, parse_animals(pages))
