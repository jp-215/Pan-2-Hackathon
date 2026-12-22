import { clipUrl } from "../api/client";
import { Kid, Sci } from "../audience";
import type { PreviewStatus, SpeciesIntelResponse, SpeciesMeta, ViewingRule } from "../types";
import { SectionCards, StatusPill } from "./SpeciesDashboard";

const M_PER_FT = 0.3048;
const BUS_M = 12; // a full-size school bus, for the kids' comparison

/** Behaviour states in escalation order, with the explorer's word for each. */
const LADDER: { state: string; kid: string }[] = [
  { state: "resting", kid: "Snoozing" },
  { state: "alert", kid: "Watching you" },
  { state: "moving_away", kid: "Moving off" },
  { state: "fleeing", kid: "Running away" },
  { state: "defensive", kid: "Guarding its baby" },
  { state: "left_scene", kid: "Gone" },
];

function Banner({ preview, name }: { preview: PreviewStatus | null; name: string }) {
  if (preview?.status === "ready" && preview.video) {
    return (
      <div className="profile-banner">
        <video src={clipUrl(preview.video)} autoPlay muted loop playsInline aria-label={`${name} in its habitat`} />
        <span className={`badge ${preview.renderer === "mock_previs" ? "assumption" : "sourced"}`}>
          {preview.renderer === "mock_previs" ? "schematic preview" : "generated habitat preview"}
        </span>
      </div>
    );
  }
  return (
    <div className="profile-banner">
      <svg viewBox="0 0 800 200" role="img" aria-label={`Illustrated habitat for the ${name}`}>
        <rect width="800" height="200" fill="#BFE3E0" />
        <path d="M0 110 Q200 95 400 108 T800 104 V200 H0z" fill="#7CC2BC" />
        <path d="M0 132 Q220 118 420 134 T800 126 V200 H0z" fill="#F1DDB3" />
        <circle cx="120" cy="50" r="26" fill="#F2B134" />
      </svg>
      {preview?.status === "running" && <span className="badge unscored">rendering habitat preview…</span>}
    </div>
  );
}

function RuleCard({ title, rule, sourced, tone }: {
  title: string;
  rule: ViewingRule;
  sourced: boolean;
  tone: "calm" | "alarm";
}) {
  const ft = Math.round(rule.min_distance_m / M_PER_FT);
  return (
    <div className={`rule-card rule-${tone}`}>
      <div className="eyebrow">{title}</div>
      <div className="rule-value">
        {rule.min_distance_m} m <span>({ft.toLocaleString()} ft)</span>
      </div>
      <small>
        {rule.tier.replace("_", " ")} ·{" "}
        <span className={`badge ${sourced ? "sourced" : "assumption"}`}>
          {sourced ? "SOURCED" : "MODELLING ASSUMPTION"}
        </span>
      </small>
      <Sci>
        <small className="muted-note">{rule.source}</small>
      </Sci>
    </div>
  );
}

/** Section 1's main card: who this animal is, how it is protected, and what
 * its stress responses look like. */
export function SpeciesProfile({
  species,
  intel,
  preview,
  autoPreview,
  onToggleAutoPreview,
}: {
  species: SpeciesMeta;
  intel: SpeciesIntelResponse | null;
  preview: PreviewStatus | null;
  autoPreview: boolean;
  onToggleAutoPreview: (v: boolean) => void;
}) {
  const sourced = species.origin !== "ifaw";
  const rule = species.viewing_rule;
  const buses = Math.max(1, Math.round(rule.min_distance_m / BUS_M));
  const a = intel?.intel;
  const visuals = species.behavior_visuals ?? {};
  const ladder = LADDER.filter((l) => l.state !== "defensive" || species.mother_pup_rule || visuals.defensive);

  return (
    <article className="sticker profile">
      <Banner preview={preview} name={species.name} />
      <div className="profile-body">
        <div className="profile-head">
          <h2>{species.name}</h2>
          {a?.iucn_status && <StatusPill status={a.iucn_status} />}
          {a?.url && (
            <a href={a.url} target="_blank" rel="noreferrer">
              IFAW page
            </a>
          )}
        </div>
        <div className="pill-row">
          {species.legal_status.map((s) => (
            <span key={s} className="pill">
              {s}
            </span>
          ))}
        </div>

        <Kid>
          Give it space! Stay at least {rule.min_distance_m} metres away — that's about {buses} school
          bus{buses === 1 ? "" : "es"} long. Getting closer can scare it and make it leave its safe spot.
        </Kid>
        <Sci>
          {species.animal_appearance && <p>{species.animal_appearance}</p>}
          {rule.note && <p className="muted-note">{rule.note}</p>}
        </Sci>

        <div className="rule-row">
          <RuleCard title="Keep at least" rule={rule} sourced={sourced} tone="calm" />
          {species.mother_pup_rule && (
            <RuleCard title="Mother with young" rule={species.mother_pup_rule} sourced={sourced} tone="alarm" />
          )}
        </div>

        <div>
          <div className="eyebrow">How it feels — behaviour ladder</div>
          <div className="ladder">
            {ladder.map((l, i) => (
              <div key={l.state} className={`ladder-step step-${i}`}>
                <b>{l.kid}</b>
                <code>{l.state}</code>
                <Sci>{visuals[l.state] && <small>{visuals[l.state]}</small>}</Sci>
              </div>
            ))}
          </div>
          <Sci>
            <small className="muted-note">
              State thresholds are a <span className="badge assumption">MODELLING ASSUMPTION</span>, not
              measured biology.
            </small>
          </Sci>
        </div>

        {a && (
          <Sci>
            {a.key_facts.length > 0 && (
              <div className="pill-row">
                {a.key_facts.map((f, i) => (
                  <span key={i} className="pill fact" title={f.kind}>
                    {f.text}
                  </span>
                ))}
              </div>
            )}
            <SectionCards title="Behaviour (IFAW)" icon="" sections={a.behavior} />
            <SectionCards title="Characteristics (IFAW)" icon="" sections={a.characteristics} />
          </Sci>
        )}
        <label className="muted-note">
          <input type="checkbox" checked={autoPreview} onChange={(e) => onToggleAutoPreview(e.target.checked)} />{" "}
          generate a habitat preview video when I pick an animal
        </label>
      </div>
    </article>
  );
}
