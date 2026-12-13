# What if I approach this animal?

A "what-if" simulator for encounters with endangered species (PAN 2 | IFM
hackathon). A tick-based agent simulation (people + wildlife in one shared
world) decides what happens; a hosted video model renders each branch
photorealistically; a vision-LLM monitor checks every clip against the sim.

**The simulation is the source of truth. Video never decides outcomes.**
Legal outcomes are always worded as *potential* — this is not legal advice.

## Repo layout

```
application_layer/   backend microservice: router.py (API) -> handlers.py (business
                     logic) -> orchestrator.py (job lifecycle + persistence);
                     models.py (SQLAlchemy ORM) + schemas.py (Pydantic contract);
                     main.py loads ALL env vars from .env before the app boots;
                     plus the sim engine, captions, render clients, monitor, ingestion
frontend/            React + TypeScript (Vite): bento-grid UI, reusable components,
                     typed service hooks (useCatalog/useBranchRuns/usePlanner/useRunHistory)
data/species/        species profiles (sourced rules + provenance; refreshed by ingest.py)
run.py               CLI — simulate & render branches
ingest.py            CLI — refresh species data from government sites (Apify + Claude)
server.py            thin shim -> application_layer.main:app
prerender.py         batch-render all preset branches (demo fallback assets)
tests/               sim determinism, branch invariants, caption format
out/                 per-run artifacts + SQLite DB (gitignored)
```

## Setup

```bash
uv sync            # installs everything (Python 3.11+, uv-managed)
brew install ffmpeg  # needed for frame extraction and the local previs renderer
```

All configuration lives in **`.env`** (gitignored — keys only ever live there):

| Variable | Needed for | Notes |
|---|---|---|
| `REFACTOR-API-KEY` | hosted realistic rendering | hackathon Reactor key (aliased to `PAN2_API_KEY`) |
| `ANTHROPIC_API_KEY` | free-text planner, vision monitor, ingestion extraction | |
| `APIFY_TOKEN` | `ingest.py` web crawling | create at apify.com → Settings → API tokens |
| `PAN2_URL` / `PAN2_MODEL` | optional overrides | default `https://api.reactor.inc` / `reactor/fast-h3-omni` |
| `WHATIF_LLM_MODEL` | optional Claude override | default `claude-opus-5` |

## Run everything from the CLI

```bash
# 1) Tests — sim determinism, branch invariants, caption format
uv run pytest

# 2) Simulate all four preset branches, no network (timelines, events,
#    enforcement, captions written to out/)
uv run python run.py --all --dry-run --seed 42

# 3) Realistic video via the hosted renderer (Reactor FastH3-Omni):
#    3 chained 10 s clips + an "hours later" clip per branch.
#    Finished clips are cached — reruns only render what's missing.
uv run python run.py --all --seed 42
uv run python run.py --species monk_seal --branch mom_pup   # one branch

# 4) Local schematic previs instead (free, instant, watermarked;
#    note: overwrites hosted renders for the same branch)
uv run python run.py --all --mock

# 5) Free-text what-if (Claude builds a timed plan; you review before it runs)
uv run python run.py --species monk_seal --what-if "what if I feed it?"

# 6) Refresh species data from government websites (Apify crawl + Claude
#    extraction with verbatim quotes; writes data/species/*.json + provenance)
uv run python ingest.py --all --dry-run   # show which pages would be crawled
uv run python ingest.py --all             # needs APIFY_TOKEN + ANTHROPIC_API_KEY

# 7) Pre-render demo fallback assets for every preset branch
uv run python prerender.py          # hosted renderer
uv run python prerender.py --mock   # local previs

# 8) Web UI — side-by-side branches, synced timelines, sources panel
uv run uvicorn server:app --port 8000
# open http://127.0.0.1:8000/  (default mode replays existing renders)
```

Per-branch artifacts land in `out/<species>/<branch>/`: `timeline.json`
(per-tick distance/stress/crowd/behaviour + events + enforcement + risk
flags), `clip_*.mp4` + `aftermath.mp4`, exact request/caption files,
`monitor.json` (vision checks vs the sim), `summary.json`. Every API call is
logged to `out/api_log.jsonl`.

## Species data: real sources, labelled provenance

Species rules are **data, not code** (`data/species/*.json`). The sourced
fields (viewing distances, tier, legal status) are refreshed by `ingest.py`,
which crawls government pages with **Apify's Website Content Crawler** and has
Claude extract the facts with verbatim quotes:

- Hawaiian monk seal — NOAA Fisheries species page + Pacific Islands viewing guidelines
- Green sea turtle — NOAA Fisheries + Pacific Islands viewing guidelines
- Southern Resident killer whale — NOAA West Coast vessel regulations + RCW 77.15.740

Each refreshed profile carries a `provenance` block (URLs, crawl timestamp,
quotes, confidence). The shipped seed profiles are marked
`curated_seed (DEPRECATED)` until the first ingestion run replaces them.
Everything *not* legally sourced (stress rates, crowd growth, ranger delay,
season curve) is a **MODELLING ASSUMPTION**, declared in
`application_layer/sim.py` and badged in the UI.

## Renderers

| Mode | What it is | Cost |
|---|---|---|
| hosted (default) | Reactor `fast-h3-omni`: photorealistic 1344×768 clips with audio; chaining pins each clip's returned last frame as the next clip's first frame | hackathon API key |
| `--mock` | local schematic previs drawn from the sim timeline (Pillow+ffmpeg), watermarked "SIM PREVIS" | free |
| `--dry-run` | captions/requests only; replays cached renders if present | free |
| `--space` | the actual open **IFM/PAN2 29B weights** via a Hugging Face Space | needs HF PRO |

The monitor samples ~3 frames near each clip's end and asks Claude a
checklist built from the sim state (animal present? behaviour? distance within
50%? dog? crowd ≈ N? ranger?). Drifting clips are regenerated up to 2×, then
marked **unverified** — the sim stays authoritative.

## Out of scope

Real biological stress modelling, legal advice, live camera input, clip
chains longer than 4.
