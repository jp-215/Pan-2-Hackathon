"""Ranger debrief: a short grounded explanation of a finished run.

One Claude call per run (cached by job id), grounded ONLY in material we can
cite: the sim's own event log and enforcement verdict (the source of truth),
the sourced viewing rule, and the species' scraped IFAW behaviour text. The
model is told to explain — never to invent facts or give legal advice.
"""

from __future__ import annotations

import os
import threading

from fastapi import HTTPException

from .. import intelligence
from ..models import DebriefOut
from ..orchestrator import orchestrator

_cache: dict[str, DebriefOut] = {}
_lock = threading.Lock()


def _build_context(summary: dict, result: dict) -> tuple[str, list[str]]:
    enf = result["enforcement"]
    sources = [f"Viewing rule: {enf['rule_applied']['source']}"]
    lines = [
        f"SPECIES: {summary['species']}  BRANCH: {summary['branch']}",
        f"SIM EVENTS (the source of truth):",
        *[f"  {e['t']:>5}s [{e['actor']}] {e['text']}" for e in result["events"]],
        f"ENFORCEMENT: closest approach {enf['closest_approach_m']} m vs "
        f"{enf['rule_applied']['min_distance_m']} m buffer ({enf['rule_applied']['tier']}); "
        f"{enf['seconds_inside_buffer']}s inside; severity {enf['severity']}; outcome: {enf['outcome']}",
        f"RISK FLAGS: {', '.join(k for k, v in result['risk_flags'].items() if v) or 'none'}",
        f"AFTERMATH (modelling assumption): {result['ecology']['hours']} {result['ecology']['days']}",
    ]
    try:
        intel = intelligence.species_intel(summary["species"]).get("intel")
    except RuntimeError:
        intel = None
    if intel:
        sources.append(f"IFAW page: {intel['url']}")
        if intel["behavior"]:
            lines.append("IFAW BEHAVIOUR NOTES (verbatim, citable):")
            lines += [f"  - {s['text'][:500]}" for s in intel["behavior"][:3]]
        if intel.get("key_facts"):
            lines.append("IFAW KEY FACTS (verbatim, citable):")
            lines += [f"  - {f['text']}" for f in intel["key_facts"][:4]]
    return "\n".join(lines), sources


def create_debrief(job_id: str) -> DebriefOut:
    with _lock:
        if job_id in _cache:
            return _cache[job_id]
    job = orchestrator.status(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="unknown job")
    if job.get("status") != "done":
        raise HTTPException(status_code=409, detail=f"job is {job.get('status')}, not done")
    if not os.environ.get("ANTHROPIC_API_KEY"):
        raise HTTPException(status_code=503, detail="Debrief needs ANTHROPIC_API_KEY")

    import anthropic

    context, sources = _build_context(job["summary"], job["result"])
    response = anthropic.Anthropic().messages.create(
        model=os.environ.get("WHATIF_LLM_MODEL", "claude-opus-5"),
        max_tokens=800,
        system=(
            "You are a wildlife ranger debriefing a visitor after a simulated encounter. "
            "In ~150 words of plain, warm, non-preachy prose: (1) explain what the animal's "
            "reactions in the event log meant, connecting them to the IFAW behaviour notes when "
            "they apply; (2) state the potential consequence ALREADY decided by the enforcement "
            "verdict — word it as 'potential', never as legal advice, and never invent statutes; "
            "(3) end with the one concrete thing to do differently. Use ONLY the provided "
            "material; if the notes don't cover something, don't claim it."
        ),
        messages=[{"role": "user", "content": context}],
    )
    text = "\n".join(b.text for b in response.content if b.type == "text").strip()
    out = DebriefOut(job_id=job_id, text=text, sources=sources)
    with _lock:
        _cache[job_id] = out
    return out
