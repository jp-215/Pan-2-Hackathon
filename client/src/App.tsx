import { useMemo, useState } from "react";
import { AnimalPicker } from "./components/AnimalPicker";
import { AuditResult } from "./components/AuditResult";
import { BranchResult } from "./components/BranchResult";
import { BentoGrid, Card } from "./components/Card";
import { ComparisonCard } from "./components/Comparison";
import { BranchPicker, ModeSelect, SpeciesSelect } from "./components/Controls";
import { HistoryPanel, SourcesPanel } from "./components/Panels";
import { PlanReview } from "./components/PlanReview";
import { SpeciesDashboard } from "./components/SpeciesDashboard";
import { useAnimalIntel } from "./hooks/useAnimalIntel";
import { useAudit } from "./hooks/useAudit";
import { usePreview } from "./hooks/usePreview";
import { useBranchRuns } from "./hooks/useBranchRuns";
import { useCatalog } from "./hooks/useCatalog";
import { usePlanner } from "./hooks/usePlanner";
import { useRunHistory } from "./hooks/useRunHistory";
import type { AuditRenderMode, PlannedScenario, RenderMode } from "./types";

export default function App() {
  const { catalog, error: catalogError, loading } = useCatalog();
  const { runs, runBranches } = useBranchRuns();
  const planner = usePlanner();
  const { history, refresh: refreshHistory } = useRunHistory();

  const [speciesId, setSpeciesId] = useState("monk_seal");
  const animalIntel = useAnimalIntel(speciesId);
  const [autoPreview, setAutoPreview] = useState(
    () => localStorage.getItem("autoPreview") !== "off",
  );
  const toggleAutoPreview = (v: boolean) => {
    setAutoPreview(v);
    localStorage.setItem("autoPreview", v ? "on" : "off");
  };
  const [selected, setSelected] = useState<Set<string>>(new Set(["respect", "selfie"]));
  const [mode, setMode] = useState<RenderMode>("dry");
  const [whatIf, setWhatIf] = useState("");
  const [playToken, setPlayToken] = useState(0);
  const [compareRespect, setCompareRespect] = useState(true);
  const preview = usePreview(speciesId, autoPreview, mode);
  const { audit, start: startAudit } = useAudit();
  const [auditMode, setAuditMode] = useState<AuditRenderMode>("pan2");
  const statuses = useMemo(
    () =>
      Object.fromEntries(
        (animalIntel.directory?.animals ?? []).map((a) => [a.slug, a.iucn_status]),
      ),
    [animalIntel.directory],
  );

  const species = useMemo(
    () => catalog?.species.find((s) => s.id === speciesId) ?? catalog?.species[0],
    [catalog, speciesId],
  );

  if (loading) return <div className="spin">loading catalog…</div>;
  if (catalogError || !catalog || !species)
    return <div className="error-text" style={{ padding: 24 }}>{catalogError ?? "no catalog"}</div>;

  const toggleBranch = (id: string) =>
    setSelected((prev) => {
      const next = new Set(prev);
      next.has(id) ? next.delete(id) : next.add(id);
      return next;
    });

  const runSelected = async () => {
    const branches = [...selected];
    // The respectful twin: judge every risky branch against the baseline.
    if (compareRespect && !selected.has("respect")) branches.unshift("respect");
    await runBranches(speciesId, branches.map((b) => ({ branch: b })), mode);
    refreshHistory();
  };

  const runCustom = async (scenario: PlannedScenario) => {
    planner.reset();
    await runBranches(speciesId, [{ scenario, label: "custom" }], mode);
    refreshHistory();
  };

  // Blind audit: picking an animal also makes it the active species below.
  const auditAnimal = (id: string, seed = 42) => {
    setSpeciesId(id);
    void startAudit(id, seed, auditMode);
  };
  const newEncounter = () =>
    audit.species && auditAnimal(audit.species, Math.floor(Math.random() * 100000));
  const auditSpecies = catalog.species.find((s) => s.id === audit.species);

  const runList = Object.values(runs);
  const anyVideo = runList.some((r) => r.summary?.clips.some((c) => c.video));

  return (
    <BentoGrid>
      <Card span={12} className="masthead">
        <h1>🦭 Would you break the law near this animal?</h1>
        <p>
          Click an animal. The simulator invents a <b>random</b> encounter — the visitor might keep a
          respectful distance, crowd in for a selfie, feed it or touch it — and a world model renders
          it as video. Three <b>blind</b> AI agents then watch only the video and judge what the
          human did, how the animal reacted and whether a law was broken. Finally their verdict is
          scored against the simulation's ground truth. Outcomes are <em>potential</em> — not
          legal advice.
        </p>
        <div className="controls-row">
          <label>
            Video{" "}
            <select value={auditMode} onChange={(e) => setAuditMode(e.target.value as AuditRenderMode)}>
              <option value="pan2">realistic (hosted, cached per encounter)</option>
              <option value="mock">schematic previs (local, free)</option>
              <option value="dry">replay existing renders only</option>
            </select>
          </label>
        </div>
        <AnimalPicker
          species={catalog.species}
          statuses={statuses}
          selected={audit.species}
          busy={audit.status === "running"}
          onPick={(id) => auditAnimal(id)}
        />
      </Card>

      {audit.status !== "idle" && (
        <Card span={12}>
          <div className="audit-head">
            <h2>
              Blind audit · {auditSpecies?.name ?? audit.species}{" "}
              <small className="muted-note">encounter #{audit.seed}</small>
            </h2>
            <button onClick={newEncounter} disabled={audit.status === "running"}>
              🎲 New random encounter
            </button>
          </div>
          {audit.status === "running" && (
            <div className="spin">
              generating encounter → rendering video → agents analysing… (a new hosted render can
              take several minutes; cached encounters are quick)
            </div>
          )}
          {audit.status === "error" && <div className="error-text">{audit.error}</div>}
          {audit.status === "done" && audit.job?.audit && audit.job.summary && (
            <AuditResult
              report={audit.job.audit}
              summary={audit.job.summary}
              speciesName={auditSpecies?.name ?? audit.species ?? ""}
            />
          )}
        </Card>
      )}

      <Card span={8} className="masthead lab-intro">
        <h2>Scenario lab: what if I approach this animal?</h2>
        <p>
          Agent simulation decides what happens · a world model renders it · a monitor checks the
          video against the sim. Legal outcomes are worded as <em>potential</em> — not legal advice.
        </p>
        <div className="controls-row">
          <SpeciesSelect species={catalog.species} value={speciesId} onChange={setSpeciesId} />
          <ModeSelect value={mode} onChange={setMode} />
          <button className="primary" onClick={runSelected} disabled={selected.size === 0}>
            Run selected branches
          </button>
          {anyVideo && (
            <button onClick={() => setPlayToken((t) => t + 1)}>▶ Play all side by side</button>
          )}
        </div>
        <div className="controls-row">
          <BranchPicker branches={catalog.branches} selected={selected} onToggle={toggleBranch} />
        </div>
        <div className="controls-row">
          <label style={{ fontSize: 13, color: "var(--muted)" }}>
            <input
              type="checkbox"
              checked={compareRespect}
              onChange={(e) => setCompareRespect(e.target.checked)}
            />{" "}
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

      {planner.scenario && (
        <PlanReview scenario={planner.scenario} onRun={runCustom} onCancel={planner.reset} />
      )}

      <ComparisonCard runs={runList} />

      {runList.map((run) => (
        <BranchResult
          key={run.key}
          run={run}
          playToken={playToken}
          iucnStatus={animalIntel.intel?.intel?.iucn_status}
        />
      ))}

      {!animalIntel.unavailable && (
        <Card span={12} title="Species dashboard (IFAW · scraped directory)">
          <SpeciesDashboard
            intel={animalIntel.intel}
            directory={animalIntel.directory}
            preview={preview}
            auto={autoPreview}
            onToggleAuto={toggleAutoPreview}
          />
        </Card>
      )}

      <Card span={12} title="Sources & modelling assumptions">
        <p style={{ marginTop: 0 }}>
          Items marked <span className="badge sourced">SOURCED</span> come from law or agency
          guidance. Items marked <span className="badge assumption">MODELLING ASSUMPTION</span> are
          hand-tuned simulation parameters with no biological or legal authority.
        </p>
        <SourcesPanel species={species} catalog={catalog} />
      </Card>
    </BentoGrid>
  );
}
