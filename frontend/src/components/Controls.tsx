import type { BranchInfo, RenderMode, SpeciesMeta } from "../types";

export function SpeciesSelect({
  species,
  value,
  onChange,
}: {
  species: SpeciesMeta[];
  value: string;
  onChange: (id: string) => void;
}) {
  const curated = species.filter((s) => s.origin !== "ifaw");
  const ifaw = species.filter((s) => s.origin === "ifaw");
  return (
    <label>
      Species{" "}
      <select value={value} onChange={(e) => onChange(e.target.value)}>
        <optgroup label="Curated (sourced viewing rules)">
          {curated.map((s) => (
            <option key={s.id} value={s.id}>
              {s.name}
            </option>
          ))}
        </optgroup>
        {ifaw.length > 0 && (
          <optgroup label={`IFAW directory (${ifaw.length} · profile auto-generated)`}>
            {ifaw.map((s) => (
              <option key={s.id} value={s.id}>
                {s.name}
              </option>
            ))}
          </optgroup>
        )}
      </select>
    </label>
  );
}

export function BranchPicker({
  branches,
  selected,
  onToggle,
}: {
  branches: BranchInfo[];
  selected: Set<string>;
  onToggle: (id: string) => void;
}) {
  return (
    <div className="branch-cards">
      {branches.map((b) => (
        <button
          key={b.id}
          type="button"
          className={`branch-chip ${selected.has(b.id) ? "selected" : ""}`}
          onClick={() => onToggle(b.id)}
        >
          <b>{b.id}</b>
          <small>{b.info}</small>
        </button>
      ))}
    </div>
  );
}

const MODE_LABELS: Record<RenderMode, string> = {
  dry: "play existing renders / captions (no new rendering)",
  pan2: "hosted realistic render (Reactor FastH3-Omni)",
  mock: "local sim previs (schematic — overwrites hosted renders!)",
  space: "PAN 2 weights via HF Space (needs HF PRO)",
};

export function ModeSelect({
  value,
  onChange,
}: {
  value: RenderMode;
  onChange: (m: RenderMode) => void;
}) {
  return (
    <label>
      Video{" "}
      <select value={value} onChange={(e) => onChange(e.target.value as RenderMode)}>
        {(Object.keys(MODE_LABELS) as RenderMode[]).map((m) => (
          <option key={m} value={m}>
            {MODE_LABELS[m]}
          </option>
        ))}
      </select>
    </label>
  );
}
