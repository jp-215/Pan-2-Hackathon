import { useMemo, useState } from "react";
import type { SpeciesMeta } from "../types";
import { StatusPill } from "./SpeciesDashboard";

const RANK: Record<string, number> = {
  "critically endangered": 0,
  "extinct in the wild": 0,
  endangered: 1,
  vulnerable: 2,
};

/** Click-an-animal grid: curated species first (sourced rules), then IFAW
 * animals ranked by IUCN status. Clicking a card starts a blind audit. */
export function AnimalPicker({
  species,
  statuses,
  selected,
  busy,
  onPick,
}: {
  species: SpeciesMeta[];
  statuses: Record<string, string | null | undefined>;
  selected?: string;
  busy: boolean;
  onPick: (id: string) => void;
}) {
  const [query, setQuery] = useState("");
  const [threatenedOnly, setThreatenedOnly] = useState(true);

  const list = useMemo(() => {
    const q = query.trim().toLowerCase();
    return species
      .filter((s) => !q || s.name.toLowerCase().includes(q))
      .filter((s) => s.origin !== "ifaw" || !threatenedOnly || (statuses[s.id] ?? "") in RANK)
      .sort((a, b) => {
        const ca = a.origin === "ifaw" ? 1 : 0;
        const cb = b.origin === "ifaw" ? 1 : 0;
        if (ca !== cb) return ca - cb;
        const ra = RANK[statuses[a.id] ?? ""] ?? 9;
        const rb = RANK[statuses[b.id] ?? ""] ?? 9;
        return ra - rb || a.name.localeCompare(b.name);
      });
  }, [species, statuses, query, threatenedOnly]);

  return (
    <div>
      <div className="controls-row">
        <input
          style={{ flex: 1, maxWidth: 320 }}
          placeholder="Search animals…"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
        />
        <label style={{ fontSize: 13, color: "var(--muted)" }}>
          <input
            type="checkbox"
            checked={threatenedOnly}
            onChange={(e) => setThreatenedOnly(e.target.checked)}
          />{" "}
          threatened species only
        </label>
        <small className="muted-note">{list.length} animals</small>
      </div>
      <div className="animal-grid">
        {list.map((s) => (
          <button
            key={s.id}
            className={`animal-card ${s.id === selected ? "selected" : ""}`}
            disabled={busy}
            onClick={() => onPick(s.id)}
            title={s.scene_description}
          >
            <b>{s.name}</b>
            <span className="animal-card-meta">
              {s.origin === "ifaw" ? (
                <StatusPill status={statuses[s.id]} />
              ) : (
                <span className="badge sourced">SOURCED RULE</span>
              )}
              <small>
                keep {s.viewing_rule.min_distance_m} m
                {s.origin === "ifaw" ? " (assumed)" : ""}
              </small>
            </span>
          </button>
        ))}
      </div>
    </div>
  );
}
