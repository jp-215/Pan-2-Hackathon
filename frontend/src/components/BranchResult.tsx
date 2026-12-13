import { useState } from "react";
import type { BranchRunState } from "../hooks/useBranchRuns";
import { Card } from "./Card";
import { Debrief } from "./Debrief";
import { ConsequencesPanel, EnforcementPanel, KpiRow, MonitorPanel } from "./Panels";
import { TimelineChart } from "./TimelineChart";
import { VideoPlayer } from "./VideoPlayer";

/** One branch's outcome as a bento cluster: video tile, synced timeline tile,
 * enforcement tile, consequences tile. */
export function BranchResult({
  run,
  playToken,
  iucnStatus,
}: {
  run: BranchRunState;
  playToken: number;
  iucnStatus?: string | null;
}) {
  const [currentT, setCurrentT] = useState(0);

  if (run.status === "running") {
    return (
      <Card span={6} title={run.key}>
        <div className="spin">simulating / rendering… (hosted renders can take minutes)</div>
      </Card>
    );
  }
  if (run.status === "error" || !run.summary || !run.result) {
    return (
      <Card span={6} title={run.key}>
        <div className="error-text">{run.error ?? "no result"}</div>
      </Card>
    );
  }

  const { summary, result } = run;
  return (
    <Card span={6}>
      <div className="result-head">
        <h2>{run.key}</h2>
        <small style={{ color: "var(--muted)" }}>
          {result.plan
            .map((a) => `${a.t}s ${a.action}${a.params?.target_m ? `→${a.params.target_m}m` : ""}`)
            .join(" · ")}
        </small>
      </div>
      <VideoPlayer summary={summary} onTime={setCurrentT} playToken={playToken} />
      <KpiRow result={result} summary={summary} iucnStatus={iucnStatus} />
      <Debrief jobId={run.jobId} />
      <div style={{ marginTop: 10 }}>
        <TimelineChart result={result} currentT={currentT} />
      </div>
      <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 12, marginTop: 10 }}>
        <div>
          <h3 style={{ margin: "0 0 6px", fontSize: 12, textTransform: "uppercase", color: "var(--muted)" }}>
            Enforcement (potential — not legal advice)
          </h3>
          <EnforcementPanel result={result} />
        </div>
        <div>
          <h3 style={{ margin: "0 0 6px", fontSize: 12, textTransform: "uppercase", color: "var(--muted)" }}>
            Consequences <span className="badge assumption">MODELLING ASSUMPTION</span>
          </h3>
          <ConsequencesPanel result={result} />
        </div>
      </div>
      <div style={{ marginTop: 10 }}>
        <h3 style={{ margin: "0 0 6px", fontSize: 12, textTransform: "uppercase", color: "var(--muted)" }}>
          Monitor (video vs sim)
        </h3>
        <MonitorPanel monitor={summary.monitor} />
      </div>
    </Card>
  );
}
