import type { BranchRunState } from "../hooks/useBranchRuns";
import { Card } from "./Card";

/** Side-by-side outcome table once >=2 branches are done — the "respectful
 * twin" story: the respect column is the baseline the others are judged against. */
export function ComparisonCard({ runs }: { runs: BranchRunState[] }) {
  const done = runs.filter((r) => r.status === "done" && r.result && r.summary);
  if (done.length < 2) return null;
  const ordered = [...done].sort((a, b) => (a.key === "respect" ? -1 : b.key === "respect" ? 1 : 0));

  const peak = (r: BranchRunState) => Math.max(...r.result!.timeline.map((t) => t.stress));
  const rows: { label: string; value: (r: BranchRunState) => string; worst: (r: BranchRunState) => number }[] = [
    { label: "closest approach", value: (r) => `${r.result!.enforcement.closest_approach_m} m`,
      worst: (r) => -r.result!.enforcement.closest_approach_m },
    { label: "time inside buffer", value: (r) => `${r.result!.enforcement.seconds_inside_buffer}s`,
      worst: (r) => r.result!.enforcement.seconds_inside_buffer },
    { label: "peak stress", value: (r) => `${Math.round(peak(r) * 100)}%`, worst: peak },
    { label: "disturbance score", value: (r) => `${r.result!.ecology.disturbance_score}`,
      worst: (r) => r.result!.ecology.disturbance_score },
    { label: "potential outcome", value: (r) => r.result!.enforcement.severity.replace("_", " "),
      worst: (r) => ["none", "education", "state", "possible_federal", "federal"]
        .indexOf(r.result!.enforcement.severity) },
  ];

  return (
    <Card span={12} title="Outcome comparison — the respectful choice vs the rest">
      <div style={{ overflowX: "auto" }}>
        <table className="compare-table">
          <thead>
            <tr>
              <th />
              {ordered.map((r) => (
                <th key={r.key} className={r.key === "respect" ? "compare-baseline" : undefined}>
                  {r.key === "respect" ? "🌿 respect (baseline)" : r.key}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => {
              const worstVal = Math.max(...ordered.map(row.worst));
              return (
                <tr key={row.label}>
                  <td className="compare-label">{row.label}</td>
                  {ordered.map((r) => (
                    <td
                      key={r.key}
                      className={
                        r.key === "respect"
                          ? "compare-baseline"
                          : row.worst(r) >= worstVal && worstVal > row.worst(ordered[0])
                            ? "compare-worst"
                            : undefined
                      }
                    >
                      {row.value(r)}
                    </td>
                  ))}
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      <small className="muted-note">
        Same species, same seed, same 30 s — only the visitor's choices differ.
      </small>
    </Card>
  );
}
