"""End-to-end pipeline for one branch: sim -> captions -> render -> monitor.
Used by run.py (CLI), server.py (web UI) and prerender.py."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Optional

from .monitor import verify_chain
from .pan2_client import MockPan2Client, Pan2Client, SpacePan2Client
from .prompts import build_captions
from .scenarios import preset_plan
from .sim import run_sim
from .species import SpeciesProfile
from .species_gen import ensure_species

from .config import OUT_DIR, PROJECT_ROOT


def _rel(path: str | None) -> str | None:
    """Artifact paths are stored relative to the project root so they map
    directly onto the server's /out static mount for the frontend."""
    if path is None:
        return None
    p = Path(path)
    try:
        return str(p.relative_to(PROJECT_ROOT))
    except ValueError:
        return str(p)


def _renderer_name(client, chain: list[dict], out_dir: Path) -> str:
    if isinstance(client, SpacePan2Client):
        return "pan2_space"
    if isinstance(client, MockPan2Client):
        return "mock_previs"
    if not client.dry_run:
        return "pan2"
    # Dry-run serving cached clips: report what actually rendered them.
    if any(c["video"] for c in chain):
        marker = out_dir / "clip_00.rendered.json"
        if marker.exists():
            model = json.loads(marker.read_text()).get("model", "")
            return "mock_previs" if model == "mock_previs" else "pan2"
    return "dry_run"


def simulate_branch(species: SpeciesProfile, branch: Optional[str] = None,
                    scenario: Optional[dict] = None, seed: int = 42) -> dict:
    """Run the sim for a preset branch or a custom scenario dict
    ({plan, has_pup, has_dog})."""
    sc = scenario if scenario is not None else preset_plan(branch, species)
    result = run_sim(species, sc["plan"], has_pup=sc.get("has_pup", False),
                     has_dog=sc.get("has_dog", False),
                     group_size=int(sc.get("group_size") or 0), seed=seed)
    result["branch"] = branch or "custom"
    return result


def run_branch(
    species_id: str,
    branch: Optional[str] = None,
    scenario: Optional[dict] = None,
    seed: int = 42,
    dry_run: bool = False,
    mock: bool = False,
    space: bool = False,
    out_root: Path = OUT_DIR,
    client: Optional[Pan2Client] = None,
) -> dict:
    """Full pipeline for one branch. Writes artifacts under
    out/<species>/<branch>/ and returns a summary dict."""
    species = ensure_species(species_id)
    result = simulate_branch(species, branch, scenario, seed)
    captions = build_captions(result, species)

    out_dir = out_root / species_id / result["branch"]
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "timeline.json").write_text(json.dumps(result, indent=2))

    if client is None:
        log = out_root / "api_log.jsonl"
        client = (SpacePan2Client(log_path=log) if space
                  else MockPan2Client(log_path=log) if mock
                  else Pan2Client(dry_run=dry_run, log_path=log))
    # The mock renderer draws from the sim itself; underscore keys never reach PAN 2.
    for entry in captions["clips"] + [captions["aftermath"]]:
        entry["_result"], entry["_species"] = result, species
    chain = client.generate_chain(captions["clips"], out_dir, species=species)
    aftermath = client.generate_chain([captions["aftermath"]], out_dir, species=species)[0]

    if client.dry_run:
        # No regeneration possible in dry-run, but cached clips still get
        # checked against the sim when a vision-LLM key is available.
        from .monitor import check_clip
        monitor = []
        for entry, cr in zip(captions["clips"], chain):
            video = Path(cr["video"]) if cr["video"] else None
            verdict = check_clip(video, entry.get("_end_state"), species, result)
            status = ("verified" if verdict.get("pass")
                      else "unverified" if verdict.get("scored") else "unscored")
            monitor.append({"clip": cr["entry"], "status": status,
                            "regenerations": 0, "verdict": verdict})
    else:
        monitor = verify_chain(client, captions["clips"], chain, out_dir, species, result)
    (out_dir / "monitor.json").write_text(json.dumps(monitor, indent=2))

    # Paths in the summary are project-root-relative: the frontend maps them
    # straight onto the /out static mount regardless of the server's cwd.
    for item in chain + [aftermath]:
        item["video"] = _rel(item["video"])

    summary = {
        "species": species_id,
        "branch": result["branch"],
        "seed": seed,
        "dry_run": client.dry_run,
        "renderer": _renderer_name(client, chain, out_dir),
        "out_dir": _rel(str(out_dir)),
        "clips": chain,
        "aftermath": aftermath,
        "monitor": monitor,
        "enforcement": result["enforcement"],
        "risk_flags": result["risk_flags"],
        "ecology": result["ecology"],
        "final": result["final"],
    }
    (out_dir / "summary.json").write_text(json.dumps(summary, indent=2))
    return summary
