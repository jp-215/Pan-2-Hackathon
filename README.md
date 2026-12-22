# What if I approach this animal?

A "what-if" simulator for encounters with endangered species (PAN 2 | IFM
hackathon). A tick-based agent simulation (people + wildlife in one shared
world) decides what happens; a hosted video model renders each branch
photorealistically; a vision-LLM monitor checks every clip against the sim.

**The simulation is the source of truth. Video never decides outcomes.**
Legal outcomes are always worded as *potential* — this is not legal advice.

## Blind audit (main flow)

Click an animal in the web UI. The simulator generates a **random** encounter
(respectful viewing, a selfie at arm's length, feeding, touching, a loose dog, a
drone…), renders it as video, and three **blind** vision agents watch only the
video:

| Agent | Reports, per frame (every 2 s) |
|---|---|
| Human-behaviour | what the visitor is doing, estimated distance to the animal, touching/feeding/dog |
| Animal-behaviour | resting → alert → moving away → fleeing / defensive / left the scene |
| Scene & text | onlookers, drone, loud speaker, ranger, any readable signs |

The same strict rule engine then judges both the agents' observations and the
simulation's ground truth (any time inside the legal distance is a breach;
touching, feeding and dog harassment always are), and the UI scores how well
the agents matched reality. Potential fines are shown only where a sourced
penalty exists (statutory maxima for ESA/MMPA, the $500 Washington orca
infraction). Each encounter is cached by seed; **🎲 New random encounter** picks a new one.

```bash
curl -X POST localhost:8000/api/audit -H 'content-type: application/json' \
     -d '{"species": "monk_seal", "seed": 7, "render": true}'   # then poll /api/job/{id}
```

## Repo layout

```
backend/             Python project (uv): pyproject.toml, uv.lock, tests/
  application_layer/   FastAPI service: routers/ -> handlers/ -> orchestrator.py;
                       models/ (Pydantic contract) + orm.py (SQLAlchemy); sim engine,
                       captions, render clients, vision monitor, ingestion, IFAW intel
  run.py               CLI — simulate & render branches
  server.py            thin shim -> application_layer.main:app
  ingest.py            refresh species data from government sites (Apify + Claude)
  ingest_ifaw.py       scrape ifaw.org/animals -> data/ifaw/
  load_mongo.py        data/ifaw/ -> MongoDB
  mcp_server.py        stdio MCP server "animal-intel" (registered in .mcp.json)
  prerender*.py        batch-render preset branches / habitat previews
client/              React + TypeScript (Vite) bento-grid UI
data/                species profiles (sourced rules + provenance) + IFAW scrape cache
docker-compose.yml   backend (:8000) + client (nginx, :5173)
.env                 secrets (gitignored) — read by the backend from the repo root
out/                 runtime artifacts + SQLite DB (gitignored)
```

The backend resolves `data/`, `out/`, `.env` and `client/dist` relative to the
repo root (`application_layer/config.py`), so it works from any directory.

## Setup

```bash
cd backend && uv sync     # Python 3.11+, uv-managed
cd client && npm install
# ffmpeg: optional — a bundled binary (imageio-ffmpeg) is used if none is on PATH
```

All configuration lives in **`.env`** at the repo root (gitignored — keys only ever live there).
Start from the template and fill in what you have — every key is optional:

```bash
cp .env-template .env
```

| Variable | Needed for | Notes |
|---|---|---|
| `REACTOR_API_KEY` | hosted realistic rendering | Reactor key (`rk_…`) issued for the hackathon |
| `ANTHROPIC_API_KEY` | free-text planner, vision monitor, ingestion extraction | |
| `APIFY_TOKEN` | `ingest.py` / `ingest_ifaw.py` web crawling | create at apify.com → Settings → API tokens |
| `MONGO_DB_CONNECTION_STRING` | IFAW animal intelligence | optional; falls back to `data/ifaw/` |
| `PAN2_URL` / `PAN2_MODEL` | optional overrides | default `https://api.reactor.inc` / `reactor/fast-h3-omni` |
| `WHATIF_LLM_MODEL` | optional Claude override | default `claude-opus-5` |
| `DATABASE_URL` | optional | default SQLite `out/whatif.db` |

## Run with Docker

```bash
cp .env-template .env         # must exist (it is bind-mounted read-only)
docker compose up --build     # UI: http://localhost:5173   API: http://localhost:8000
```

`data/` and `out/` are mounted as volumes, so renders and ingested data persist.

## Run everything from the CLI

All backend commands run from `backend/`:

```bash
cd backend

# 1) Tests — sim determinism, branch invariants, captions, intelligence, blind audit
uv run pytest

# 2) Simulate all preset branches, no network (timelines, events,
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
# open http://127.0.0.1:8000/  (serves client/dist; default mode replays existing renders)
```

Frontend dev server (hot reload, proxies `/api` and `/out` to :8000):

```bash
cd client && npm run dev     # http://localhost:5173
cd client && npm run build   # production bundle -> client/dist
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
`backend/application_layer/sim.py` and badged in the UI.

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
