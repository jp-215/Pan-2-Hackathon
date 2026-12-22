import { useEffect, useState } from "react";
import type { PlannedScenario } from "../types";
import { Card } from "./Card";

/** The reviewed-before-run gate for free-text plans: the user sees and can
 * edit the timed actions before anything executes. */
export function PlanReview({
  scenario,
  onRun,
  onCancel,
}: {
  scenario: PlannedScenario;
  onRun: (edited: PlannedScenario) => void;
  onCancel: () => void;
}) {
  const [planJson, setPlanJson] = useState("");
  const [parseError, setParseError] = useState<string | null>(null);

  useEffect(() => {
    setPlanJson(JSON.stringify(scenario.plan, null, 2));
  }, [scenario]);

  const run = () => {
    try {
      const plan = JSON.parse(planJson);
      setParseError(null);
      onRun({ ...scenario, plan });
    } catch {
      setParseError("Plan JSON is invalid");
    }
  };

  return (
    <Card span={8} title="Review the planned actions before running" className="plan-review">
      <p>
        {scenario.summary}{" "}
        <small>
          (dog: {scenario.has_dog ? "yes" : "no"}, mother with pup:{" "}
          {scenario.has_pup ? "yes" : "no"})
        </small>
      </p>
      <textarea
        rows={10}
        spellCheck={false}
        value={planJson}
        onChange={(e) => setPlanJson(e.target.value)}
      />
      {parseError && <div className="error-text">{parseError}</div>}
      <div style={{ display: "flex", gap: 8 }}>
        <button className="primary" onClick={run}>
          Run this plan
        </button>
        <button onClick={onCancel}>Cancel</button>
      </div>
    </Card>
  );
}
