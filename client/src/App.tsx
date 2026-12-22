import { useMemo, useState } from "react";
import { AudienceProvider, AudienceSwitch, Kid, Sci, useAudienceState } from "./audience";
import { AnimalPicker } from "./components/AnimalPicker";
import { AnalysisSection, EncounterSection } from "./components/AuditResult";
import { BranchResult } from "./components/BranchResult";
import { BentoGrid, Card } from "./components/Card";
import { ComparisonCard } from "./components/Comparison";
import { BranchPicker, ModeSelect } from "./components/Controls";
import { HistoryPanel, SourcesPanel } from "./components/Panels";
import { PlanReview } from "./components/PlanReview";
import { SpeciesProfile } from "./components/SpeciesProfile";
import { useAnimalIntel } from "./hooks/useAnimalIntel";
import { useAudit } from "./hooks/useAudit";
import { useBranchRuns } from "./hooks/useBranchRuns";
import { useCatalog } from "./hooks/useCatalog";
import { usePlanner } from "./hooks/usePlanner";
import { usePreview } from "./hooks/usePreview";
import { useRunHistory } from "./hooks/useRunHistory";
import type { AuditRenderMode, Catalog, PlannedScenario, RenderMode } from "./types";

export default function App() {
  const { catalog, error: catalogError, loading } = useCatalog();
  const [audience, setAudience] = useAudienceState();
  const [speciesId, setSpeciesId] = useState("monk_seal");
  const animalIntel = useAnimalIntel(speciesId);
  const { audit, start: startAudit } = useAudit();
  const [auditMode, setAuditMode] = useState<AuditRenderMode>("pan2");
  const [currentT, setCurrentT] = useState(0);
  const [autoPreview, setAutoPreview] = useState(() => localStorage.getItem("autoPreview") !== "off");
  const preview = usePreview(speciesId, autoPreview, auditMode === "mock" ? "mock" : "pan2");

  const statuses = useMemo(
    () => Object.fromEntries((animalIntel.directory?.animals ?? []).map((a) => [a.slug, a.iucn_status])),
    [animalIntel.directory],
  );

  if (loading) return <div className="spin page-pad">Loading the animals…</div>;
  if (catalogError || !catalog)
    return <div className="error-text page-pad">{catalogError ?? "no catalog"}</div>;

  const species = catalog.species.find((s) => s.id === speciesId) ?? catalog.species[0];
  const toggleAutoPreview = (v: boolean) => {
    setAutoPreview(v);
    localStorage.setItem("autoPreview", v ? "on" : "off");
  };
  // Clicking an animal opens its profile AND rolls its first encounter.
  const pick = (id: string) => {
    setSpeciesId(id);
    setCurrentT(0);
    void startAudit(id, 42, auditMode);
  };
  const roll = () => {
    setCurrentT(0);
    const seed = audit.status === "idle" ? 42 : Math.floor(Math.random() * 100000);
    void startAudit(species.id, seed, auditMode);
  };
  const report = audit.status === "done" && audit.species === species.id ? audit.job?.audit : undefined;

  return (
    <AudienceProvider value={audience}>
      <header className="topbar">
        <div className="topbar-inner">
          <div className="brand">
            <svg width="44" height="44" viewBox="0 0 48 48" aria-hidden="true">
              <circle cx="24" cy="24" r="22" fill="#F2B134" stroke="#FBF6EC" strokeWidth="2" />
              <path d="M10 30c4-7 12-10 20-8 4 1 7 4 8 8-6 3-20 4-28 0z" fill="#17323B" />
              <circle cx="32" cy="24" r="1.6" fill="#F2B134" />
            </svg>
            <div>
              <div className="brand-name">Wild Encounter Lab</div>
              <div className="brand-tag">Would you break the law near this animal?</div>
            </div>
          </div>
          <AudienceSwitch value={audience} onChange={setAudience} />
        </div>
      </header>

      <main className="page">
        <section className="page-section">
          <div className="section-head">
            <h1>1 · Meet the animal</h1>
            <span className="eyebrow">Species dashboard · IFAW directory + agency guidance</span>
          </div>
          <Kid>Pick an animal to meet it — then watch what happens when a visitor gets close.</Kid>
          <div className="split">
            <nav className="split-side picker-col" aria-label="Endangered animals">
              <AnimalPicker
                species={catalog.species}
                statuses={statuses}
                selected={species.id}
                busy={audit.status === "running"}
                onPick={pick}
              />
            </nav>
            <div className="split-main">
              <SpeciesProfile
                species={species}
                intel={animalIntel.intel}
                preview={preview}
                autoPreview={autoPreview}
                onToggleAutoPreview={toggleAutoPreview}
              />
            </div>
          </div>
        </section>

        <section className="page-section">
          <div className="section-head">
            <h2>2 · Watch the encounter</h2>
            <span className="eyebrow">Random scenario · simulated · rendered by Reactor FastH3-Omni</span>
          </div>
          <EncounterSection
            audit={audit.species === species.id || audit.status === "idle" ? audit : { status: "idle" }}
            speciesName={species.name}
            mode={auditMode}
            onMode={setAuditMode}
            onStart={roll}
            onRoll={roll}
            onTime={setCurrentT}
            currentT={currentT}
          />
        </section>

        <section className="page-section">
          <div className="section-head">
            <h2>3 · Did they break the law?</h2>
            <span className="eyebrow">Potential outcomes only — not legal advice</span>
          </div>
          {report ? (
            <AnalysisSection report={report} currentT={currentT} />
          ) : (
            <div className="sticker callout">
              <Kid>When the video is ready, our robot detectives will tell you if any rules were broken.</Kid>
              <Sci>
                The verdict, potential fines, behavioural analysis and the agents-vs-ground-truth
                comparison appear here once an encounter has been analysed.
              </Sci>
            </div>
          )}
        </section>

        <ScenarioLab catalog={catalog} speciesId={species.id} />
      </main>
    </AudienceProvider>
  );
}

/** The original what-if tools: preset branches, free-text plans, run history,
 * and the full sources & assumptions list. */
function ScenarioLab({ catalog, speciesId }: { catalog: Catalog; speciesId: string }) {
  const { runs, runBranches } = useBranchRuns();
  const planner = usePlanner();
  const { history, refresh: refreshHistory } = useRunHistory();
  const [selected, setSelected] = useState<Set<string>>(new Set(["respect", "selfie"]));
  const [mode, setMode] = useState<RenderMode>("dry");
  const [whatIf, setWhatIf] = useState("");
  const [playToken, setPlayToken] = useState(0);
  const [compareRespect, setCompareRespect] = useState(true);
  const intel = useAnimalIntel(speciesId);

  const species = catalog.species.find((s) => s.id === speciesId) ?? catalog.species[0];
  const toggle = (id: string) =>
    setSelected((prev) => {
      const next = new Set(prev);
      next.has(id) ? next.delete(id) : next.add(id);
      return next;
    });
  const runSelected = async () => {
    const branches = [...selected];
    if (compareRespect && !selected.has("respect")) branches.unshift("respect");
    await runBranches(speciesId, branches.map((b) => ({ branch: b })), mode);
    refreshHistory();
  };
  const runCustom = async (scenario: PlannedScenario) => {
    planner.reset();
    await runBranches(speciesId, [{ scenario, label: "custom" }], mode);
    refreshHistory();
  };
  const runList = Object.values(runs);
  const anyVideo = runList.some((r) => r.summary?.clips.some((c) => c.video));

  return (
    <details className="lab">
      <summary>
        Scenario lab — choose the visitor's actions yourself (preset branches &amp; free-text what-ifs)
      </summary>
      <BentoGrid>
        <Card span={8}>
          <div className="controls-row">
            <ModeSelect value={mode} onChange={setMode} />
            <button className="primary" onClick={runSelected} disabled={selected.size === 0}>
              Run selected branches for the {species.name}
            </button>
            {anyVideo && <button onClick={() => setPlayToken((t) => t + 1)}>Play all side by side</button>}
          </div>
          <div className="controls-row">
            <BranchPicker branches={catalog.branches} selected={selected} onToggle={toggle} />
          </div>
          <div className="controls-row">
            <label className="muted-note">
              <input type="checkbox" checked={compareRespect} onChange={(e) => setCompareRespect(e.target.checked)} />{" "}
              always compare against the respectful baseline
            </label>
          </div>
          <div className="controls-row">
            <input
              style={{ flex: 1, maxWidth: 480 }}
              placeholder='Or ask your own: "what if I feed it?"'
              value={whatIf}
              onChange={(e) => setWhatIf(e.target.value)}
            />
            <button onClick={() => whatIf.trim() && planner.plan(speciesId, whatIf)} disabled={planner.loading}>
              {planner.loading ? "planning…" : "Plan it"}
            </button>
            {planner.error && <span className="error-text">{planner.error}</span>}
          </div>
        </Card>
        <Card span={4} title="Run history (persisted)">
          <HistoryPanel history={history} />
        </Card>
        {planner.scenario && <PlanReview scenario={planner.scenario} onRun={runCustom} onCancel={planner.reset} />}
        <ComparisonCard runs={runList} />
        {runList.map((run) => (
          <BranchResult key={run.key} run={run} playToken={playToken} iucnStatus={intel.intel?.intel?.iucn_status} />
        ))}
        <Card span={12} title="All sources & modelling assumptions">
          <SourcesPanel species={species} catalog={catalog} />
        </Card>
      </BentoGrid>
    </details>
  );
}
