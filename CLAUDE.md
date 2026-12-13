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
   unsourced number lives in `MODELLING_ASSUMPTIONS` in `application_layer/sim.py`
   (badge: MODELLING ASSUMPTION). Never blur the two.
3. **Enforcement outcomes are always worded "potential" — never legal advice.**
4. **Clip chains stay ≤ 4** (3×10 s sim clips + 1 aftermath); longer chains
   compound generation errors.
5. **Determinism**: seed 42 everywhere by default; same seed + prompt must
   reproduce the same sim timeline (tested) and the same hosted render.

## Commands

```bash
uv sync && uv run pytest                      # install + 14 tests (sim determinism, branch invariants, caption format)
uv run python run.py --all --dry-run          # simulate 4 preset branches, no network
uv run python run.py --all                    # hosted realistic render (cached: only missing clips render)
uv run python run.py --all --mock             # local schematic previs (WARNING: overwrites hosted renders)
uv run python run.py --species monk_seal --what-if "what if I feed it?"   # free-text plan (reviewed before run)
uv run python ingest.py --all                 # refresh species data (Apify crawl + Claude extraction; needs APIFY_TOKEN)
uv run uvicorn server:app --port 8000         # backend (serves frontend/dist + /api + /out)
cd frontend && npm run dev                    # React dev server on :5173, proxies /api + /out to :8000
cd frontend && npm run build                  # production bundle -> frontend/dist (tsc strict + vite)
```

Everything is cwd-proof: all artifact paths anchor to `config.PROJECT_ROOT`,
so launching from any directory works (`python application_layer/main.py` included).

## Architecture

**Backend — `application_layer/` (FastAPI microservice layout):**
- `main.py` — access point. Imports `settings` FIRST (loads every .env var
  before DB/orchestrator/routes exist), attaches `SettingsMiddleware`
  (`request.state.settings`) + CORS, mounts `routers.api_router`, `/out`, `frontend/dist`.
- `settings.py` — frozen typed `Settings` built on `config.load_env()`;
  `key_report()` logs which capabilities are configured at startup.
- `config.py` — stdlib dotenv (`KEY=val` or `KEY: val`, dash→underscore,
  `REFACTOR-API-KEY` → `PAN2_API_KEY` alias), `PROJECT_ROOT`, `OUT_DIR`, `from_root()`.
- `routers/` — one APIRouter per domain (catalog/plan/runs), aggregated under `/api`.
- `handlers/` — business logic per domain; routers delegate here.
- `models/` — **Pydantic schemas** (the API contract). NOT the ORM.
- `orm.py` — SQLAlchemy models (`runs`/`clips`/`monitor_results`); `db.py` —
  engine from `settings.database_url` (default SQLite `out/whatif.db`).
- `orchestrator.py` — thread-pool job lifecycle; persists completed runs via ORM.
- Sim core: `sim.py` (tick loop dt=0.5 s, 30 s, seeded) + `agents.py` (Visitor
  action plans, copycat Bystanders, Ranger, Animal stress state machine:
  resting→alert→moving_away→fleeing, defensive for mother-with-pup <5 m).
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

**Frontend — `frontend/` (React 18 + TypeScript, Vite, bento-grid UI):**
- Service hooks in `src/hooks/`: `useCatalog`, `useBranchRuns` (job polling),
  `usePlanner`, `useRunHistory`. All HTTP via `src/api/client.ts`.
- Reusable components in `src/components/`: `Card`/`BentoGrid`, `Controls`,
  `VideoPlayer` (chained playback, renderer badges, sim-time callback),
  `TimelineChart` (SVG + playhead synced to video), `Panels`
  (enforcement/consequences/monitor/sources/history), `PlanReview`, `BranchResult`.
- `src/types.ts` mirrors `application_layer/models/`. Keep them in sync.

## Configuration (.env — gitignored, NEVER commit; template keys documented in README)

- `REFACTOR-API-KEY` — hackathon Reactor key (aliased to `PAN2_API_KEY`). sic: "REFACTOR".
- `ANTHROPIC_API_KEY` — free-text planner, vision monitor, ingestion extraction
  (`WHATIF_LLM_MODEL` override, default `claude-opus-5`).
- `APIFY_TOKEN` — **NOT yet provided**; `ingest.py` blocks with instructions until set.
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
  default mode is "play existing renders" and never renders anything new.
- `out/` is gitignored and was once wiped/moved externally — renders are
  reproducible (fixed seed) but cost shared Reactor capacity to redo.
- Seed species JSONs are marked `curated_seed (DEPRECATED)` until the first
  real `ingest.py` run replaces their sourced fields.
- The real IFM/PAN2 29B weights cannot run locally (8 GB M1); `--space` needs
  the user's HF account (`jayTech456`) upgraded to PRO.

## Out of scope (from spec)

Real biological stress modelling, legal advice, live camera input, chains > 4 clips.
