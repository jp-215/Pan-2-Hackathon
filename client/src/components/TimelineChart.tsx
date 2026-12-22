import type { SimResult } from "../types";

const W = 420;
const H = 150;
const PAD = 28;

/** Distance / stress / crowd over the 30 s sim, with the sourced buffer line
 * and a playhead synced to video playback. */
export function TimelineChart({ result, currentT }: { result: SimResult; currentT: number }) {
  const tl = result.timeline;
  const tMax = result.sim_seconds;
  const rule = result.enforcement.rule_applied;
  const dMax = Math.max(rule.min_distance_m * 1.3, ...tl.map((r) => r.visitor_distance_m));
  const crowdMax = Math.max(4, ...tl.map((r) => r.crowd));
  const x = (t: number) => PAD + (t / tMax) * (W - PAD - 6);
  const y = (frac: number) => H - 18 - frac * (H - 30);
  const points = (f: (r: SimResult["timeline"][number]) => number) =>
    tl.map((r) => `${x(r.t)},${y(f(r))}`).join(" ");

  const bufY = y(rule.min_distance_m / dMax);
  const phX = x(Math.min(currentT, tMax));

  return (
    <div>
      <svg className="chart" viewBox={`0 0 ${W} ${H}`}>
        <line x1={PAD} y1={y(0)} x2={W - 6} y2={y(0)} stroke="#d9e2ea" />
        <line x1={PAD} y1={bufY} x2={W - 6} y2={bufY} stroke="#b33636" strokeDasharray="4 3" opacity={0.7} />
        <text x={W - 8} y={bufY - 3} textAnchor="end" fill="#b33636">
          buffer {rule.min_distance_m} m
        </text>
        <polyline fill="none" stroke="#0b6e6e" strokeWidth={1.8} points={points((r) => r.visitor_distance_m / dMax)} />
        <polyline fill="none" stroke="#b33636" strokeWidth={1.8} points={points((r) => r.stress)} />
        <polyline fill="none" stroke="#b37d1e" strokeWidth={1.8} points={points((r) => r.crowd / crowdMax)} />
        <line x1={phX} y1={12} x2={phX} y2={y(0)} stroke="#1b2733" strokeWidth={1} opacity={0.6} />
        <text x={PAD} y={H - 4}>0s</text>
        <text x={W - 8} y={H - 4} textAnchor="end">{tMax}s</text>
      </svg>
      <div className="legend">
        <span><i style={{ background: "#0b6e6e" }} />distance (max {dMax.toFixed(0)} m)</span>
        <span>
          <i style={{ background: "#b33636" }} />stress 0–1{" "}
          <span className="badge assumption">MODELLING ASSUMPTION</span>
        </span>
        <span><i style={{ background: "#b37d1e" }} />crowd (max {crowdMax})</span>
      </div>
    </div>
  );
}
