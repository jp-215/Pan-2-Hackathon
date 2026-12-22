import type { Catalog, RunRecordOut, RunSummary, SimResult, SpeciesMeta } from "../types";

export function EnforcementPanel({ result }: { result: SimResult }) {
  const e = result.enforcement;
  return (
    <div>
      <div>
        Closest approach: <b>{e.closest_approach_m} m</b>
        {e.closest_dog_approach_m != null && (
          <>
            {" "}· dog: <b>{e.closest_dog_approach_m} m</b>
          </>
        )}
      </div>
      <div>
        Time inside {e.rule_applied.min_distance_m} m buffer{" "}
        <span className="badge sourced">SOURCED</span>: <b>{e.seconds_inside_buffer}s</b>
      </div>
      <div>
        Animal visibly reacted: {e.animal_reacted ? "yes" : "no"} · reported:{" "}
        {e.reported ? "yes" : "no"} · ranger on scene: {e.ranger_arrived ? "yes" : "no"}
      </div>
      <div className={`outcome-${e.severity}`}>{e.outcome}</div>
      <small style={{ color: "var(--muted)" }}>{e.rule_applied.source}</small>
    </div>
  );
}

export function ConsequencesPanel({ result }: { result: SimResult }) {
  const eco = result.ecology;
  const W = 420;
  const H = 70;
  const n = eco.season.series.length;
  const pts = eco.season.series
    .map((p, i) => `${20 + (i / (n - 1)) * (W - 30)},${H - 12 - p.haulout_usage_index * (H - 24)}`)
    .join(" ");
  return (
    <div>
      <div>
        {Object.entries(result.risk_flags).map(([k, v]) => (
          <span key={k} className={`flag ${v ? "" : "off"}`}>
            {k}
          </span>
        ))}
      </div>
      <div style={{ marginTop: 6 }}>
        <b>Hours:</b> {eco.hours}
      </div>
      <div>
        <b>Days:</b> {eco.days}
      </div>
      <div style={{ marginTop: 6 }}>
        <b>Season:</b> {eco.season.text}
      </div>
      <svg className="chart" viewBox={`0 0 ${W} ${H}`}>
        <line x1={20} y1={H - 12} x2={W - 10} y2={H - 12} stroke="#d9e2ea" />
        <polyline fill="none" stroke="#0b6e6e" strokeWidth={2} points={pts} />
        <text x={20} y={H - 2}>week 1</text>
        <text x={W - 10} y={H - 2} textAnchor="end">week {n}</text>
      </svg>
    </div>
  );
}

export function MonitorPanel({ monitor }: { monitor: { clip: string; status: string }[] }) {
  return (
    <div>
      {monitor.map((m) => (
        <span key={m.clip} className={`badge ${m.status}`} style={{ marginRight: 6 }}>
          {m.clip.replace(".mp4", "")}: {m.status}
        </span>
      ))}
      <div>
        <small style={{ color: "var(--muted)" }}>
          The sim is the source of truth; drifting clips are regenerated, then marked unverified.
        </small>
      </div>
    </div>
  );
}

function RuleItem({ label, rule }: { label: string; rule: SpeciesMeta["viewing_rule"] | null | undefined }) {
  if (!rule) return null;
  return (
    <div className="rule-item">
      <span className="badge sourced">SOURCED</span> <b>{label}:</b> {rule.min_distance_m} m (
      {rule.tier.replace("_", " ")}) — {rule.source}
      {rule.note && (
        <>
          <br />
          <small style={{ color: "var(--muted)" }}>{rule.note}</small>
        </>
      )}
    </div>
  );
}

export function SourcesPanel({ species, catalog }: { species: SpeciesMeta; catalog: Catalog }) {
  return (
    <div>
      <div className="rule-item">
        <span className="badge sourced">SOURCED</span> <b>Legal status:</b>{" "}
        {species.legal_status.join("; ")}
      </div>
      <RuleItem label="Viewing distance" rule={species.viewing_rule} />
      <RuleItem label="Mother with pup/calf" rule={species.mother_pup_rule} />
      {species.provenance && (
        <small style={{ color: "var(--muted)" }}>
          Data provenance: {species.provenance.method}
        </small>
      )}
      <details style={{ marginTop: 8 }}>
        <summary>All modelling assumptions</summary>
        {Object.entries(catalog.modelling_assumptions).map(([k, v]) => (
          <div key={k} style={{ fontSize: 13, padding: "3px 0" }}>
            <span className="badge assumption">ASSUMPTION</span> <b>{k}</b> ={" "}
            {JSON.stringify(v.value)} — <span style={{ color: "var(--muted)" }}>{v.note}</span>
          </div>
        ))}
      </details>
    </div>
  );
}

// Rarity weighting (MODELLING ASSUMPTION): the same disturbance counts for more
// when few individuals remain. Multiplier on the IUCN status shown in the dashboard.
const RARITY_MULT: Record<string, number> = {
  "critically endangered": 2.0,
  "extinct in the wild": 2.0,
  endangered: 1.75,
  vulnerable: 1.5,
  "near threatened": 1.25,
};

export function KpiRow({
  result,
  summary,
  iucnStatus,
}: {
  result: SimResult;
  summary: RunSummary;
  iucnStatus?: string | null;
}) {
  const e = result.enforcement;
  const peakStress = Math.max(...result.timeline.map((r) => r.stress));
  const scored = summary.monitor.filter((m) => m.status !== "unscored");
  const verified = scored.filter((m) => m.status === "verified").length;
  const buffer = e.rule_applied.min_distance_m;
  const kpis: { label: string; value: string; tone: "ok" | "warn" | "bad" }[] = [
    {
      label: `closest approach (buffer ${buffer} m)`,
      value: `${e.closest_approach_m} m`,
      tone: e.closest_approach_m >= buffer ? "ok" : e.closest_approach_m >= buffer / 2 ? "warn" : "bad",
    },
    {
      label: "time inside buffer",
      value: `${e.seconds_inside_buffer}s`,
      tone: e.seconds_inside_buffer === 0 ? "ok" : e.seconds_inside_buffer < 10 ? "warn" : "bad",
    },
    {
      label: "peak animal stress",
      value: `${Math.round(peakStress * 100)}%`,
      tone: peakStress < 0.34 ? "ok" : peakStress < 0.67 ? "warn" : "bad",
    },
    {
      label: "disturbance score",
      value: `${result.ecology.disturbance_score}`,
      tone: result.ecology.disturbance_score < 0.34 ? "ok" : result.ecology.disturbance_score < 0.67 ? "warn" : "bad",
    },
    {
      label: "potential outcome",
      value: e.severity === "none" ? "no action" : e.severity.replace("_", " "),
      tone: e.severity === "none" ? "ok" : e.severity === "education" ? "warn" : "bad",
    },
    ...(scored.length
      ? [{
          label: "video verified vs sim",
          value: `${verified}/${scored.length}`,
          tone: (verified === scored.length ? "ok" : verified > 0 ? "warn" : "bad") as "ok" | "warn" | "bad",
        }]
      : []),
  ];
  const mult = iucnStatus ? RARITY_MULT[iucnStatus] : undefined;
  if (mult) {
    const weighted = result.ecology.disturbance_score * mult;
    kpis.push({
      label: `rarity-weighted impact (${iucnStatus} ×${mult})`,
      value: weighted.toFixed(2),
      tone: weighted < 0.34 ? "ok" : weighted < 1.0 ? "warn" : "bad",
    });
  }
  return (
    <div className="kpi-row">
      {kpis.map((k) => (
        <div key={k.label} className={`kpi kpi-${k.tone}`}>
          <div className="kpi-value">{k.value}</div>
          <div className="kpi-label">{k.label}</div>
        </div>
      ))}
    </div>
  );
}

export function HistoryPanel({ history }: { history: RunRecordOut[] }) {
  if (history.length === 0) return <small style={{ color: "var(--muted)" }}>No persisted runs yet.</small>;
  return (
    <div>
      {history.map((r) => (
        <div key={r.id} className="history-row">
          <span>
            <b>{r.branch}</b> · {r.species} · seed {r.seed}
          </span>
          <span>
            <span className={`outcome-${r.severity}`}>{r.severity}</span>{" "}
            <small>
              {r.renderer} · {new Date(r.created_at).toLocaleTimeString()}
            </small>
          </span>
        </div>
      ))}
    </div>
  );
}
