# CLAUDE.md — What-if Endangered Species Encounter Simulator

PAN 2 | IFM hackathon project. A user asks "what if I approach this animal?";
a tick-based agent simulation decides what happens; a hosted video model
renders each branch photorealistically; a vision-LLM monitor checks every clip
against the sim. Original spec: `prompt.txt`.

## Non-negotiable principles

1. **The simulation is the source of truth. Video only illustrates it** —
   drifting clips are regenerated (≤2×) then marked `unverified`, never believed.
2. **Sourced facts vs assumptions are always distinguished.** Legal viewing
   rules live in `data/species/*.json` with citations (badge: SOURCED). Every
   unsourced number lives in `MODELLING_ASSUMPTIONS` in `backend/application_layer/sim.py`
   (badge: MODELLING ASSUMPTION). Never blur the two.
3. **Enforcement outcomes are always worded "potential" — never legal advice.**
4. **Clip chains stay ≤ 4** (3×10 s sim clips + 1 aftermath); longer chains
   compound generation errors.
5. **Determinism**: seed 42 everywhere by default; same seed + prompt must
   reproduce the same sim timeline (tested) and the same hosted render.

## Commands

```bash
# backend — run from backend/
cd backend && uv sync && uv run pytest        # install + 31 tests (sim determinism, branch invariants, captions, intelligence, blind audit)
uv run python run.py --all --dry-run          # simulate preset branches, no network
uv run python run.py --all                    # hosted realistic render (cached: only missing clips render)
uv run python run.py --all --mock             # local schematic previs (WARNING: overwrites hosted renders)
uv run python run.py --species monk_seal --what-if "what if I feed it?"   # free-text plan (reviewed before run)
uv run python ingest.py --all                 # refresh species data (Apify crawl + Claude extraction; needs APIFY_TOKEN)
uv run python ingest_ifaw.py                  # scrape ifaw.org/animals (Apify + Claude IUCN extraction) -> data/ifaw/
uv run python load_mongo.py                   # data/ifaw/ -> MongoDB collections animals / animal-behavior / characteristics
uv run python mcp_server.py                   # stdio MCP server "animal-intel" over that data (registered in .mcp.json)
uv run uvicorn server:app --port 8000         # backend (serves client/dist + /api + /out)

# client
cd client && npm run dev                      # React dev server on :5173, proxies /api + /out to :8000
cd client && npm run build                    # production bundle -> client/dist (tsc strict + vite)

# everything in containers (repo root)
docker compose up --build                     # client :5173 (nginx) + backend :8000; .env bind-mounted
```

Repo layout: `backend/` (Python project: `application_layer/`, `tests/`, CLI
scripts, `pyproject.toml`), `client/` (React), `data/` (shared), plus root
`README.md`, `CLAUDE.md`, `docker-compose.yml`, `.env`, `out/`.
Everything is cwd-proof: `config.py` anchors `PROJECT_ROOT` (repo root),
`DATA_DIR`, `OUT_DIR`, `CLIENT_DIST` and `ENV_PATH` — use those, never
`Path(__file__).parent...` (`python backend/application_layer/main.py` works too).

## Architecture

**Backend — `backend/application_layer/` (FastAPI microservice layout):**
- `main.py` — access point. Imports `settings` FIRST (loads every .env var
  before DB/orchestrator/routes exist), attaches `SettingsMiddleware`
  (`request.state.settings`) + CORS, mounts `routers.api_router`, `/out`, `client/dist`.
- `settings.py` — frozen typed `Settings` built on `config.load_env()`;
  `key_report()` logs which capabilities are configured at startup.
- `config.py` — stdlib dotenv (`KEY=val` or `KEY: val`, dash→underscore,
  `REACTOR_API_KEY` → `PAN2_API_KEY` alias), repo-root path anchors, `from_root()`.
- `routers/` — one APIRouter per domain (catalog/plan/runs), aggregated under `/api`.
- `handlers/` — business logic per domain; routers delegate here.
- `models/` — **Pydantic schemas** (the API contract). NOT the ORM.
- `orm.py` — SQLAlchemy models (`runs`/`clips`/`monitor_results`); `db.py` —
  engine from `settings.database_url` (default SQLite `out/whatif.db`).
- `orchestrator.py` — thread-pool job lifecycle; persists completed runs via ORM.
- Sim core: `sim.py` (tick loop dt=0.5 s, 30 s, seeded) + `agents.py` (Visitor
  action plans, copycat Bystanders, Ranger, Animal stress state machine:
  resting→alert→moving_away→fleeing, defensive for mother-with-pup <5 m).
- `audit.py` — **blind audit** (the UI's main flow, `POST /api/audit`): seeded
  `random_scenario()` (hidden plan) → sim → render (`out/<sp>/audit_<seed>/`,
  cached by seed) → 15 frames (every 2 s) → three BLIND Claude-vision agents
  (human actions + distance, animal behaviour, scene/visible text) that never see
  the plan/timeline/rule → `assess_compliance()` — ONE deterministic strict-rule
  engine applied to both the agents' track and the sim's ground-truth track →
  `score()` (action/behaviour accuracy, distance ±50%, violation P/R/F1, verdict
  match). No LLM decides legality or fines: fines come only from sourced
  `penalties` in `data/species/*.json` (statutory maxima; species without them
  show "no sourced penalty data"). `AUDIT_ASSUMPTIONS` are badged assumptions.
- `media.py` — `ffmpeg()` resolves system ffmpeg, else the imageio-ffmpeg
  bundled binary; ALL video subprocesses go through it (no ffprobe needed).
- `prompts.py` — THE single caption module (PAN 2 `refined_prompt` JSON format
  from ifm-ai/PAN2 examples.json). All caption-format knowledge stays here.
- `pan2_client.py` — ALL render-protocol code: `Pan2Client` (Reactor
  generations API), `MockPan2Client` (Pillow+ffmpeg previs), `SpacePan2Client`
  (IFM/PAN2 weights via HF Space, needs HF PRO). Render cache: a clip is reused
  iff `{stem}.rendered.json` marker matches model + byte size + request JSON.
- `monitor.py` — samples ~3 end-of-clip frames, Claude-vision checklist from
  sim state; `pipeline.py` — sim→captions→render→monitor for one branch,
  summary paths stored project-root-relative (they map onto the `/out` mount).
- `ingest.py` — Apify Website Content Crawler over government pages
  (GOV_SOURCES: NOAA, RCW 77.15.740) + Claude quote-backed extraction →
  updates `data/species/*.json` with a `provenance` block.
- Animal intelligence (IFAW): `ifaw.py` (async Apify crawl of ifaw.org/animals
  + Claude IUCN-status extraction from evidence sentences — regex alone misfires
  on prose about OTHER species) → `data/ifaw/`; `mongo_store.py` buckets page
  sections (heading keywords + paragraph fallback; H1 titles never trusted)
  and upserts MongoDB `animals`/`animal-behavior`/`characteristics`;
  `intelligence.py` is the single query layer (Mongo first, data/ifaw/ cache
  fallback) behind `/api/animals*`, `/api/species/{id}/intel`, the planner's
  behaviour notes, and `mcp_server.py` (stdio MCP "animal-intel", .mcp.json).
  Sim species map via `SPECIES_TO_IFAW` — sr_orca stays unmapped (no IFAW page;
  never borrow facts from a related species).
- `species_gen.py` — ALL 112 IFAW animals are selectable in the UI dropdown
  (catalog `origin: "ifaw"` entries). `ensure_species()` (used by pipeline,
  planner, run.py) generates a full cinematic profile on first use (one Claude
  call from the scraped IFAW text), cached in `data/species/generated/`.
  Their viewing rule is a 25 m MODELLING ASSUMPTION default (no sourced
  distances exist); start distance is pinned to 30–40 m so preset branches
  stay meaningful inside the 30 s sim. Curated profiles always win over
  generated ones.

**Frontend — `client/` (React 18 + TypeScript, Vite) — "Wild Encounter Lab":**
- One scrolling page in three sections (design canvas: claude.ai artifact
  "Endangered species encounter dashboard"): **1 · Meet the animal**
  (`AnimalPicker` list + `SpeciesProfile`: habitat preview/banner, status,
  sourced-vs-assumed distance rules, behaviour ladder, IFAW bio) → **2 · Watch
  the encounter** (`EncounterSection`: chained video, clip fidelity, distance
  chart, pipeline steps, roll button, hidden-script reveal) → **3 · Did they
  break the law?** (`AnalysisSection`: scores, agents-vs-truth verdicts,
  potential fines, behavioural analysis, frame table, sourced vs assumptions).
  Clicking an animal opens its profile AND starts its blind audit (seed 42).
- Audience switch (`src/audience.tsx`): Everyone / Young explorer / Scientist.
  Wrap copy in `<Kid>` (plain sentences) and `<Sci>` (detail); every agent also
  returns a `kid_summary`. Theme: Fredoka display, Inter body, IBM Plex Mono data.
- The older preset-branch tools live in a collapsible "Scenario lab" at the bottom.
- Service hooks in `src/hooks/`: `useCatalog`, `useAudit`, `useBranchRuns` (job polling),
  `usePlanner`, `useRunHistory`, `usePreview`. All HTTP via `src/api/client.ts`.
- `src/types.ts` mirrors `backend/application_layer/models/`. Keep them in sync.

## Configuration (.env — gitignored, NEVER commit; copy from `.env-template`)

- `REACTOR_API_KEY` — hackathon Reactor key (`rk_…`), aliased to `PAN2_API_KEY`.
  Legacy `REFACTOR-API-KEY: …` lines (typo from the original key handout) still work.
  `.env-template` lists every variable — keep it in sync when adding one.
- `ANTHROPIC_API_KEY` — free-text planner, vision monitor, ingestion extraction
  (`WHATIF_LLM_MODEL` override, default `claude-opus-5`).
- `APIFY_TOKEN` — set; used by `ingest.py` and `ingest_ifaw.py`.
- `MONGO_DB_CONNECTION_STRING` — MongoDB (db `pan2`) for the scraped IFAW
  animal intelligence; absent/unreachable → `intelligence.py` falls back to
  the `data/ifaw/` scrape cache.
- `PAN2_URL`/`PAN2_MODEL` — default `https://api.reactor.inc` / `reactor/fast-h3-omni`.
- `DATABASE_URL` — default SQLite at project root `out/whatif.db`.

## Gotchas learned the hard way

- The hosted Reactor instance 429s with `no_capacity` in bursts — `_request()`
  retries ≥12 s per attempt, ~25 tries. Don't shortcut it.
- Reactor prompt = plain `original_prompt` (FastH3 isn't PAN 2; 2048-token cap).
  The structured `refined_prompt` is preserved in `*.request.json` for real PAN 2.
- Clip chaining passes Reactor's returned `last_frame.png` as the next clip's
  `first_frame_image` + required `reference_images` entry.
- With `ANTHROPIC_API_KEY` set, even dry-run scores the monitor checklist
  (≈3 Claude vision calls per branch) — jobs take ~30–60 s, not instant.
- Mock mode overwrites hosted renders in place (labeled in the UI). The UI's
  default mode is "play existing renders" and never renders anything new —
  EXCEPT the species habitat preview (`preview.py`, `/api/preview/{id}`):
  selecting a species auto-renders ONE ambient 10 s clip (no visitor, not a
  sim branch, cached forever in `out/previews/`), toggleable in the dashboard
  card. A hosted request upgrades a mock preview; pre-render the demo set with
  `uv run python prerender_previews.py --endangered`. 10 preset branches exist
  (respect/selfie/touch_dog/mom_pup/feed/chase/paparazzi/drone/boombox/crowd);
  the action vocabulary is observe/approach/selfie/touch/feed/dog_off_leash/
  retreat/drone/play_music plus a `group_size` scenario field (friends join the
  crowd at t=0). Drone/noise stress the animal regardless of the ground buffer
  (new MODELLING_ASSUMPTIONS entries) and carry their own enforcement wording.
  `POST /api/job/{id}/debrief` = ranger debrief: one cached Claude call grounded
  ONLY in the sim event log + sourced rule + IFAW behaviour text. The UI
  auto-runs the "respect" baseline alongside risky branches (toggleable) and
  shows an outcome-comparison table; the KPI row adds a rarity-weighted impact
  tile (IUCN-status multiplier — a MODELLING ASSUMPTION).
- `out/` is gitignored and was once wiped/moved externally — renders are
  reproducible (fixed seed) but cost shared Reactor capacity to redo.
- Seed species JSONs are marked `curated_seed (DEPRECATED)` until the first
  real `ingest.py` run replaces their sourced fields.
- The real IFM/PAN2 29B weights cannot run locally (8 GB M1); `--space` needs
  the user's HF account (`jayTech456`) upgraded to PRO.

## Out of scope (from spec)

Real biological stress modelling, legal advice, live camera input, chains > 4 clips.
