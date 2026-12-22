import { clipUrl } from "../api/client";
import type {
  AnimalListResponse,
  AnimalSection,
  KeyFact,
  PreviewStatus,
  SpeciesIntelResponse,
} from "../types";

const STATUS_CLASS: Record<string, string> = {
  "critically endangered": "status-cr",
  endangered: "status-en",
  "extinct in the wild": "status-cr",
  extinct: "status-cr",
  vulnerable: "status-vu",
  "near threatened": "status-nt",
  "least concern": "status-lc",
};

const FACT_ICONS: Record<KeyFact["kind"], string> = {
  population: "🌍",
  lifespan: "⏳",
  size: "📏",
  speed: "⚡",
};

export function StatusPill({ status }: { status?: string | null }) {
  if (!status) return <span className="status-pill status-unknown">status not stated</span>;
  return <span className={`status-pill ${STATUS_CLASS[status] ?? "status-unknown"}`}>{status}</span>;
}

export function PreviewTile({ preview }: { preview: PreviewStatus | null }) {
  if (!preview || preview.status === "none")
    return <div className="preview-box muted-note">no habitat preview yet</div>;
  if (preview.status === "running")
    return (
      <div className="preview-box shimmer">
        <span>🎬 rendering habitat preview… (~15 s, cached afterwards)</span>
      </div>
    );
  if (preview.status === "error")
    return <div className="preview-box muted-note">preview unavailable: {preview.error}</div>;
  return (
    <div className="preview-wrap">
      <video src={clipUrl(preview.video!)} autoPlay muted loop playsInline controls />
      <span className={`badge ${preview.renderer === "mock_previs" ? "assumption" : "sourced"}`}>
        {preview.renderer === "mock_previs" ? "SIM PREVIS (mock)" : `hosted · ${preview.renderer}`}
      </span>
    </div>
  );
}

export function SectionCards({ title, icon, sections }: { title: string; icon: string; sections: AnimalSection[] }) {
  if (sections.length === 0) return null;
  return (
    <details className="intel-sections">
      <summary>
        {icon} {title} ({sections.length})
      </summary>
      {sections.map((s, i) => (
        <div key={i} className="intel-section-card">
          {s.heading && <b>{s.heading}</b>}
          <p>{s.text}</p>
        </div>
      ))}
    </details>
  );
}

export function SpeciesDashboard({
  intel,
  directory,
  preview,
  auto,
  onToggleAuto,
}: {
  intel: SpeciesIntelResponse | null;
  directory: AnimalListResponse | null;
  preview: PreviewStatus | null;
  auto: boolean;
  onToggleAuto: (v: boolean) => void;
}) {
  const a = intel?.intel;
  return (
    <div>
      <div className="dash-grid">
        <div>
          <PreviewTile preview={preview} />
          <label className="auto-toggle">
            <input type="checkbox" checked={auto} onChange={(e) => onToggleAuto(e.target.checked)} />{" "}
            auto-generate habitat preview on species select
          </label>
        </div>
        <div>
          {a ? (
            <>
              <div className="dash-head">
                <h2>{a.name}</h2>
                <StatusPill status={a.iucn_status} />
                <a href={a.url} target="_blank" rel="noreferrer">
                  IFAW page ↗
                </a>
              </div>
              {intel?.match_note && <small className="muted-note">{intel.match_note}</small>}
              {a.status_quote && <blockquote className="status-quote">“{a.status_quote}”</blockquote>}
              {a.key_facts.length > 0 && (
                <div className="fact-chips">
                  {a.key_facts.map((f, i) => (
                    <span key={i} className={`fact-chip fact-${f.kind}`} title={f.kind}>
                      {FACT_ICONS[f.kind]} {f.text}
                    </span>
                  ))}
                </div>
              )}
              <SectionCards title="Behaviour" icon="🧠" sections={a.behavior} />
              <SectionCards title="Characteristics" icon="🔬" sections={a.characteristics} />
            </>
          ) : (
            <small className="muted-note">
              {intel?.match_note ?? "No IFAW intelligence mapped for this species."}
            </small>
          )}
        </div>
      </div>
      {directory && (
        <details style={{ marginTop: 10 }}>
          <summary>
            IFAW endangered directory ({directory.total} species · {directory.data_source})
          </summary>
          <div className="directory-grid">
            {directory.animals.map((d) => (
              <span key={d.slug}>
                <a href={d.url} target="_blank" rel="noreferrer">
                  {d.name}
                </a>{" "}
                <StatusPill status={d.iucn_status} />
              </span>
            ))}
          </div>
        </details>
      )}
    </div>
  );
}
