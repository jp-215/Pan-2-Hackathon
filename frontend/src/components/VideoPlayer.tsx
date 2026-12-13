import { useEffect, useRef, useState } from "react";
import { clipUrl } from "../api/client";
import type { RunSummary } from "../types";

const CLIP_SECONDS = 10;

const RENDERER_BADGE: Record<string, { cls: string; label: string } | undefined> = {
  pan2: { cls: "sourced", label: "HOSTED RENDER — Reactor FastH3-Omni" },
  pan2_space: { cls: "sourced", label: "IFM/PAN2 29B weights via HF Space" },
  mock_previs: { cls: "assumption", label: "SIM PREVIS — schematic, not a generative model" },
};

/** Chained playback of a branch's clips + aftermath; reports sim time so the
 * timeline playhead stays in sync with the video. */
export function VideoPlayer({
  summary,
  onTime,
  playToken,
}: {
  summary: RunSummary;
  onTime: (t: number) => void;
  playToken: number; // bump to (re)start playback (play-all)
}) {
  const videos = [
    ...summary.clips.filter((c) => c.video).map((c) => clipUrl(c.video!)),
    ...(summary.aftermath.video ? [clipUrl(summary.aftermath.video)] : []),
  ];
  const nClips = summary.clips.filter((c) => c.video).length;
  const [idx, setIdx] = useState(0);
  const ref = useRef<HTMLVideoElement>(null);

  useEffect(() => {
    if (playToken > 0 && ref.current) {
      setIdx(0);
      ref.current.currentTime = 0;
      void ref.current.play();
    }
  }, [playToken]);

  if (videos.length === 0) return <CaptionFallback summary={summary} />;
  const badge = RENDERER_BADGE[summary.renderer];

  return (
    <div>
      {badge && (
        <div style={{ marginBottom: 4 }}>
          <span className={`badge ${badge.cls}`}>{badge.label}</span>
        </div>
      )}
      <video
        ref={ref}
        key={videos[idx]}
        src={videos[idx]}
        controls
        muted
        autoPlay={idx > 0}
        onEnded={() => idx < videos.length - 1 && setIdx(idx + 1)}
        onTimeUpdate={(e) =>
          onTime(Math.min(idx, nClips - 1) * CLIP_SECONDS + e.currentTarget.currentTime)
        }
      />
      <small style={{ color: "var(--muted)" }}>
        clip {Math.min(idx + 1, videos.length)}/{videos.length}
        {idx >= nClips ? " · hours later" : ""}
      </small>
    </div>
  );
}

/** Dry-run with no cached clips: show the captions that WOULD go to PAN 2. */
function CaptionFallback({ summary }: { summary: RunSummary }) {
  const stems = [...summary.clips.map((c) => c.entry), summary.aftermath.entry];
  const labels = [...summary.clips.map((_, i) => `clip ${i + 1}`), "hours later"];
  const [active, setActive] = useState(0);
  const [text, setText] = useState("loading caption…");

  useEffect(() => {
    const stem = stems[active].replace(/\.mp4$/, "");
    fetch(`/${summary.out_dir}/${stem}.caption.txt`)
      .then((r) => (r.ok ? r.text() : "(caption not found)"))
      .then(setText)
      .catch(() => setText("(caption not found)"));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [active, summary.out_dir]);

  return (
    <div>
      <div className="clip-tabs">
        {labels.map((l, i) => (
          <button key={l} className={i === active ? "active" : ""} onClick={() => setActive(i)}>
            {l}
          </button>
        ))}
      </div>
      <div className="caption-card">{text}</div>
    </div>
  );
}
