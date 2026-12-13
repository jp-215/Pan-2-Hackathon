"""Real-data ingestion: crawl government websites with Apify, extract the
legally sourced species facts with Claude, and merge them into
data/species/*.json (replacing the hand-authored seed values).

Flow per species:
  1. Apify Website Content Crawler fetches the government pages listed in
     GOV_SOURCES (NOAA Fisheries, Hawaiʻi DLNR, Washington State Legislature).
  2. Claude extracts structured facts (viewing distances, tier, legal status,
     fines) WITH verbatim quotes, so every number is traceable to its page.
  3. The species profile's sourced fields are updated in place; descriptive
     fields used for captions (appearance, behaviour visuals, scene) are kept.
     A `provenance` block records the URLs, crawl time, and extraction quotes.

Needs APIFY_TOKEN (apify.com -> Settings -> API tokens) and ANTHROPIC_API_KEY
in .env. The sim never reads anything but the JSON files, so ingestion is a
pure data refresh — no simulator code changes.
"""

from __future__ import annotations

import json
import os
import time
from pathlib import Path
from typing import Optional

import httpx
from pydantic import BaseModel, Field

from .config import load_env
from .species import DATA_DIR

APIFY_ACTOR = "apify~website-content-crawler"
APIFY_RUN_SYNC = "https://api.apify.com/v2/acts/{actor}/run-sync-get-dataset-items"

# Government pages that carry each species' viewing rules and legal status.
GOV_SOURCES: dict[str, list[dict]] = {
    "monk_seal": [
        {"url": "https://www.fisheries.noaa.gov/species/hawaiian-monk-seal",
         "note": "NOAA Fisheries species page (ESA/MMPA status, viewing guidance)"},
        {"url": "https://www.fisheries.noaa.gov/pacific-islands/marine-life-viewing-guidelines/viewing-marine-wildlife-hawaii",
         "note": "NOAA Pacific Islands marine wildlife viewing distances"},
    ],
    "green_turtle": [
        {"url": "https://www.fisheries.noaa.gov/species/green-turtle",
         "note": "NOAA Fisheries species page (ESA status)"},
        {"url": "https://www.fisheries.noaa.gov/pacific-islands/marine-life-viewing-guidelines/viewing-marine-wildlife-hawaii",
         "note": "NOAA Pacific Islands viewing distances (sea turtles)"},
    ],
    "sr_orca": [
        {"url": "https://www.fisheries.noaa.gov/west-coast/endangered-species-conservation/southern-resident-killer-whale-vessel-regulations",
         "note": "NOAA West Coast vessel regulations for Southern Residents"},
        {"url": "https://app.leg.wa.gov/rcw/default.aspx?cite=77.15.740",
         "note": "RCW 77.15.740 (Washington state vessel-distance law)"},
    ],
}


class ExtractedRule(BaseModel):
    min_distance_m: Optional[float] = Field(
        default=None, description="Required/recommended minimum viewing distance in METRES "
        "(convert from feet/yards if needed); null if the pages don't state one")
    tier: Optional[str] = Field(
        default=None, description="'guideline' | 'state_law' | 'federal_law' based on what the pages say")
    source: Optional[str] = Field(default=None, description="One-line citation: agency/statute + what it says")
    quote: Optional[str] = Field(default=None, description="Short verbatim quote stating the distance")
    note: Optional[str] = Field(default=None, description="Caveats: fines, enforcement, applicability")


class ExtractedFacts(BaseModel):
    legal_status: list[str] = Field(description="Legal designations with their statutes (ESA/MMPA/state)")
    viewing_rule: ExtractedRule
    mother_pup_rule: Optional[ExtractedRule] = Field(
        default=None, description="Separate rule for a mother with pup/calf, if the pages state one")
    confidence: str = Field(description="'high' if distances were stated verbatim on the pages; else 'low'")


def crawl(urls: list[str], token: str, timeout_s: float = 300.0) -> list[dict]:
    """Run Apify's Website Content Crawler on the exact pages (no deep crawl).
    Returns [{url, text}] per crawled page."""
    payload = {
        "startUrls": [{"url": u} for u in urls],
        "maxCrawlDepth": 0,
        "maxCrawlPages": len(urls),
        "crawlerType": "cheerio",
        "removeCookieWarnings": True,
        "saveMarkdown": True,
    }
    resp = httpx.post(
        APIFY_RUN_SYNC.format(actor=APIFY_ACTOR),
        params={"token": token, "timeout": int(timeout_s)},
        json=payload,
        timeout=timeout_s + 30,
    )
    resp.raise_for_status()
    items = resp.json()
    pages = []
    for item in items:
        text = item.get("markdown") or item.get("text") or ""
        if text.strip():
            pages.append({"url": item.get("url", ""), "text": text[:60_000]})
    if not pages:
        raise RuntimeError("Apify crawl returned no page content")
    return pages


def extract_facts(species_name: str, pages: list[dict], model: Optional[str] = None) -> ExtractedFacts:
    """Claude reads the crawled pages and returns structured, quoted facts."""
    import anthropic

    model = model or os.environ.get("WHATIF_LLM_MODEL", "claude-opus-5")
    corpus = "\n\n".join(f"=== PAGE: {p['url']} ===\n{p['text']}" for p in pages)
    client = anthropic.Anthropic()
    response = client.messages.parse(
        model=model,
        max_tokens=4000,
        system=(
            f"You extract legally sourced wildlife-viewing facts about {species_name} from "
            "crawled government web pages. Use ONLY what the pages state; convert distances "
            "to metres (50 ft = 15.2 m, 10 ft = 3 m, 100 yd = 91.4 m, 1000 yd = 914 m). "
            "Include short verbatim quotes. If a fact is not on the pages, leave it null — "
            "never fill from your own knowledge."
        ),
        messages=[{"role": "user", "content": corpus}],
        output_format=ExtractedFacts,
    )
    return response.parsed_output


def merge_profile(species_id: str, facts: ExtractedFacts, pages: list[dict]) -> dict:
    """Update the species JSON's sourced fields in place; keep descriptive
    fields (appearance, behaviour visuals, scene) that captions need."""
    path = DATA_DIR / f"{species_id}.json"
    profile = json.loads(path.read_text())

    changed = {}
    if facts.legal_status:
        changed["legal_status"] = (profile.get("legal_status"), facts.legal_status)
        profile["legal_status"] = facts.legal_status
    vr = facts.viewing_rule
    if vr and vr.min_distance_m:
        new_rule = {"min_distance_m": vr.min_distance_m, "tier": vr.tier or "guideline",
                    "source": vr.source or "", "note": vr.note}
        changed["viewing_rule"] = (profile.get("viewing_rule"), new_rule)
        profile["viewing_rule"] = new_rule
    mp = facts.mother_pup_rule
    if mp and mp.min_distance_m:
        new_rule = {"min_distance_m": mp.min_distance_m, "tier": mp.tier or "guideline",
                    "source": mp.source or "", "note": mp.note}
        changed["mother_pup_rule"] = (profile.get("mother_pup_rule"), new_rule)
        profile["mother_pup_rule"] = new_rule

    profile["provenance"] = {
        "method": "apify_website_content_crawler + claude extraction",
        "urls": [p["url"] for p in pages],
        "retrieved": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "confidence": facts.confidence,
        "quotes": {
            "viewing_rule": vr.quote if vr else None,
            "mother_pup_rule": mp.quote if mp else None,
        },
    }
    path.write_text(json.dumps(profile, indent=2, ensure_ascii=False) + "\n")
    return changed


def ingest_species(species_id: str, dry_run: bool = False) -> dict:
    load_env()
    if species_id not in GOV_SOURCES:
        raise ValueError(f"No government sources registered for {species_id!r}; "
                         f"add them to GOV_SOURCES in {__name__}")
    sources = GOV_SOURCES[species_id]
    if dry_run:
        return {"species": species_id, "would_crawl": sources, "dry_run": True}
    token = os.environ.get("APIFY_TOKEN", "")
    if not token:
        raise RuntimeError(
            "APIFY_TOKEN is not set. Create one at apify.com (Settings -> API tokens) "
            "and add `APIFY_TOKEN=apify_api_...` to .env."
        )
    pages = crawl([s["url"] for s in sources], token)
    facts = extract_facts(species_id.replace("_", " "), pages)
    changed = merge_profile(species_id, facts, pages)
    return {"species": species_id, "pages": [p["url"] for p in pages],
            "confidence": facts.confidence,
            "changed_fields": {k: {"old": old, "new": new} for k, (old, new) in changed.items()}}
