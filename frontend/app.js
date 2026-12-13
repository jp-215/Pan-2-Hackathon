/* What-if encounter simulator UI. The sim is the source of truth; videos and
   captions only illustrate it. */

const $ = (sel, el = document) => el.querySelector(sel);
const CLIP_SECONDS = 10;

const state = { meta: null, selected: new Set(["respect", "selfie"]), scenario: null };

async function init() {
  state.meta = await (await fetch("/api/species")).json();
  const sel = $("#species");
  for (const sp of state.meta.species) {
    const o = document.createElement("option");
    o.value = sp.id; o.textContent = sp.name;
    sel.appendChild(o);
  }
  if (state.meta.species.some(s => s.id === "monk_seal")) sel.value = "monk_seal";
  sel.addEventListener("change", renderSources);

  const branches = $("#branches");
  for (const b of state.meta.branches) {
    const card = document.createElement("div");
    card.className = "branch-card" + (state.selected.has(b.id) ? " selected" : "");
    card.innerHTML = `<div><b>${b.id}</b><small>${b.info}</small></div>`;
    card.addEventListener("click", () => {
      state.selected.has(b.id) ? state.selected.delete(b.id) : state.selected.add(b.id);
      card.classList.toggle("selected");
    });
    branches.appendChild(card);
  }

  $("#run-btn").addEventListener("click", () => runBranches([...state.selected].map(b => ({ branch: b }))));
  $("#whatif-btn").addEventListener("click", planWhatIf);
  $("#plan-run").addEventListener("click", runReviewedPlan);
  $("#plan-cancel").addEventListener("click", () => { $("#plan-review").hidden = true; });
  $("#playall-btn").addEventListener("click", playAll);
  renderSources();
}

function species() { return $("#species").value; }

/* ---------- free-text what-if ---------- */

async function planWhatIf() {
  const text = $("#whatif-text").value.trim();
  if (!text) return;
  $("#whatif-btn").disabled = true;
  try {
    const r = await fetch("/api/plan", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ species: species(), text }),
    });
    const data = await r.json();
    if (!r.ok) throw new Error(data.detail || "planning failed");
    state.scenario = data;
    $("#plan-summary").textContent = data.summary +
      `  (dog: ${data.has_dog ? "yes" : "no"}, mother with pup: ${data.has_pup ? "yes" : "no"})`;
    $("#plan-json").value = JSON.stringify(data.plan, null, 2);
    $("#plan-review").hidden = false;
  } catch (e) {
    alert(e.message);
  } finally {
    $("#whatif-btn").disabled = false;
  }
}

function runReviewedPlan() {
  let plan;
  try { plan = JSON.parse($("#plan-json").value); }
  catch { alert("Plan JSON is invalid"); return; }
  const sc = { plan, has_dog: state.scenario.has_dog, has_pup: state.scenario.has_pup };
  $("#plan-review").hidden = true;
  runBranches([{ scenario: sc, label: "custom" }]);
}

/* ---------- running branches ---------- */

async function runBranches(specs) {
  if (!specs.length) return;
  const results = $("#results");
  results.innerHTML = "";
  $("#playall-btn").hidden = true;
  const mode = $("#mode").value;
  const render = mode === "pan2", mock = mode === "mock", space = mode === "space";
  await Promise.all(specs.map(async (spec) => {
    const col = document.createElement("div");
    col.className = "branch-col";
    col.innerHTML = `<h2>${spec.branch || spec.label}</h2><div class="spin">simulating${render || space ? " + rendering via PAN 2 (several minutes per clip)" : mock ? " + rendering previs video" : ""}…</div>`;
    results.appendChild(col);
    try {
      const r = await fetch("/api/run", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ species: species(), branch: spec.branch || null, scenario: spec.scenario || null, seed: 42, render, mock, space }),
      });
      const { job_id } = await r.json();
      const job = await pollJob(job_id);
      if (job.status === "error") throw new Error(job.error);
      await renderBranchCol(col, spec.branch || spec.label, job);
    } catch (e) {
      col.innerHTML = `<h2>${spec.branch || spec.label}</h2><div class="error">${e.message}</div>`;
    }
  }));
  $("#playall-btn").hidden = !document.querySelector("video");
}

async function pollJob(id) {
  for (;;) {
    const job = await (await fetch(`/api/job/${id}`)).json();
    if (job.status !== "running") return job;
    await new Promise(res => setTimeout(res, 800));
  }
}

function playAll() {
  document.querySelectorAll("video").forEach(v => { v.currentTime = 0; v.play(); });
}

/* ---------- branch column ---------- */

async function renderBranchCol(col, label, job) {
  const { summary, result } = job;
  col.innerHTML = `<h2>${label}</h2>
    <p class="plan-line">${result.plan.map(a => `${a.t}s ${a.action}${a.params?.target_m ? "→" + a.params.target_m + "m" : ""}`).join(" · ")}</p>`;

  col.appendChild(await videoOrCaptions(summary));
  col.appendChild(timelineChart(result, summary));
  col.appendChild(enforcementPanel(result));
  col.appendChild(consequencesPanel(result, summary));
  col.appendChild(monitorPanel(summary));
}

function outUrl(p) { return "/" + p.replace(/^\/?/, "").replace(/^out\//, "out/"); }

async function videoOrCaptions(summary) {
  const box = document.createElement("div");
  box.className = "video-box";
  const videos = summary.clips.filter(c => c.video).map(c => outUrl(c.video));
  if (summary.aftermath && summary.aftermath.video) videos.push(outUrl(summary.aftermath.video));
  if (videos.length) {
    const rendererTags = {
      mock_previs: `<span class="badge assumption">SIM PREVIS — schematic render, not a generative model</span>`,
      pan2_space: `<span class="badge sourced">IFM/PAN2 29B weights via HF Space</span>`,
      pan2: `<span class="badge sourced">HOSTED RENDER — Reactor FastH3-Omni</span>`,
    };
    if (rendererTags[summary.renderer]) {
      const tag = document.createElement("div");
      tag.innerHTML = rendererTags[summary.renderer];
      tag.style.marginBottom = "4px";
      box.appendChild(tag);
    }
    const v = document.createElement("video");
    v.controls = true; v.muted = true; v.src = videos[0];
    let idx = 0;
    v.addEventListener("ended", () => { if (++idx < videos.length) { v.src = videos[idx]; v.play(); } });
    v.dataset.clipBase = "0";
    v.addEventListener("timeupdate", () => {
      const t = Math.min(idx, summary.clips.length - 1) * CLIP_SECONDS + v.currentTime;
      box.closest(".branch-col")?.querySelectorAll(".playhead").forEach(ph => movePlayhead(ph, t));
    });
    box.appendChild(v);
  } else {
    // Dry-run: show the captions that WOULD be sent to PAN 2, one tab per clip.
    const tabs = document.createElement("div"); tabs.className = "clip-tabs";
    const card = document.createElement("div"); card.className = "caption-card";
    const clips = [...summary.clips.map(c => c.entry), summary.aftermath.entry];
    const labels = [...summary.clips.map((c, i) => `clip ${i + 1}`), "hours later"];
    const show = async (i) => {
      tabs.querySelectorAll("button").forEach((b, j) => b.classList.toggle("active", i === j));
      const stem = clips[i].replace(/\.mp4$/, "");
      const r = await fetch(`/${summary.out_dir}/${stem}.caption.txt`.replace("//", "/"));
      card.textContent = r.ok ? await r.text() : "(caption not found)";
    };
    labels.forEach((l, i) => {
      const b = document.createElement("button"); b.textContent = l;
      b.addEventListener("click", () => show(i));
      tabs.appendChild(b);
    });
    box.appendChild(tabs); box.appendChild(card);
    show(0);
  }
  return box;
}

/* ---------- timeline chart ---------- */

function timelineChart(result, summary) {
  const wrap = document.createElement("div");
  const W = 420, H = 150, PAD = 28;
  const tl = result.timeline;
  const tMax = result.sim_seconds;
  const rule = result.enforcement.rule_applied;
  const dMax = Math.max(rule.min_distance_m * 1.3, ...tl.map(r => r.visitor_distance_m));
  const crowdMax = Math.max(4, ...tl.map(r => r.crowd));
  const x = t => PAD + (t / tMax) * (W - PAD - 6);
  const y = frac => H - 18 - frac * (H - 30);
  const line = (pts, color, dash = "") =>
    `<polyline fill="none" stroke="${color}" stroke-width="1.8" ${dash} points="${pts}"/>`;

  const dist = tl.map(r => `${x(r.t)},${y(r.visitor_distance_m / dMax)}`).join(" ");
  const stress = tl.map(r => `${x(r.t)},${y(r.stress)}`).join(" ");
  const crowd = tl.map(r => `${x(r.t)},${y(r.crowd / crowdMax)}`).join(" ");
  const bufY = y(rule.min_distance_m / dMax);

  wrap.innerHTML = `
  <svg class="chart" viewBox="0 0 ${W} ${H}">
    <line x1="${PAD}" y1="${y(0)}" x2="${W - 6}" y2="${y(0)}" stroke="#d9e2ea"/>
    <line x1="${PAD}" y1="${bufY}" x2="${W - 6}" y2="${bufY}" stroke="#b33636" stroke-dasharray="4 3" opacity="0.7"/>
    <text x="${W - 8}" y="${bufY - 3}" text-anchor="end" fill="#b33636">buffer ${rule.min_distance_m} m</text>
    ${line(dist, "#0b6e6e")}
    ${line(stress, "#b33636")}
    ${line(crowd, "#b37d1e")}
    <line class="playhead" x1="${x(0)}" y1="12" x2="${x(0)}" y2="${y(0)}" stroke="#1b2733" stroke-width="1" opacity="0.6"/>
    <text x="${PAD}" y="${H - 4}">0s</text>
    <text x="${W - 8}" y="${H - 4}" text-anchor="end">${tMax}s</text>
  </svg>
  <div class="legend">
    <span><i style="background:#0b6e6e"></i>distance (max ${dMax.toFixed(0)} m)</span>
    <span><i style="background:#b33636"></i>stress 0–1 <span class="badge assumption">MODELLING ASSUMPTION</span></span>
    <span><i style="background:#b37d1e"></i>crowd (max ${crowdMax})</span>
  </div>`;
  const ph = wrap.querySelector(".playhead");
  ph.dataset.tmax = tMax; ph.dataset.pad = PAD; ph.dataset.w = W;
  return wrap;
}

function movePlayhead(ph, t) {
  const tMax = +ph.dataset.tmax, PAD = +ph.dataset.pad, W = +ph.dataset.w;
  const xx = PAD + (Math.min(t, tMax) / tMax) * (W - PAD - 6);
  ph.setAttribute("x1", xx); ph.setAttribute("x2", xx);
}

/* ---------- panels ---------- */

function enforcementPanel(result) {
  const e = result.enforcement;
  const div = document.createElement("div");
  div.className = "panel";
  div.innerHTML = `<h3>Enforcement (potential — not legal advice)</h3>
    <div>Closest approach: <b>${e.closest_approach_m} m</b>
      ${e.closest_dog_approach_m != null ? ` · dog: <b>${e.closest_dog_approach_m} m</b>` : ""}</div>
    <div>Time inside ${e.rule_applied.min_distance_m} m buffer
      <span class="badge sourced">SOURCED</span>: <b>${e.seconds_inside_buffer}s</b></div>
    <div>Animal visibly reacted: ${e.animal_reacted ? "yes" : "no"} · reported: ${e.reported ? "yes" : "no"}
      · ranger on scene: ${e.ranger_arrived ? "yes" : "no"}</div>
    <div class="outcome-${e.severity}">${e.outcome}</div>
    <small style="color:var(--muted)">${e.rule_applied.source}</small>`;
  return div;
}

function consequencesPanel(result, summary) {
  const eco = result.ecology;
  const div = document.createElement("div");
  div.className = "panel";
  const flags = Object.entries(result.risk_flags)
    .map(([k, v]) => `<span class="flag ${v ? "" : "off"}">${k}</span>`).join("");
  const W = 420, H = 70;
  const pts = eco.season.series.map((p, i) =>
    `${20 + (i / (eco.season.series.length - 1)) * (W - 30)},${H - 12 - p.haulout_usage_index * (H - 24)}`).join(" ");
  div.innerHTML = `<h3>Consequences <span class="badge assumption">MODELLING ASSUMPTION</span></h3>
    <div>${flags}</div>
    <div style="margin-top:6px"><b>Hours:</b> ${eco.hours}</div>
    <div><b>Days:</b> ${eco.days}</div>
    <div style="margin-top:6px"><b>Season:</b> ${eco.season.text}</div>
    <svg class="season-chart" viewBox="0 0 ${W} ${H}">
      <line x1="20" y1="${H - 12}" x2="${W - 10}" y2="${H - 12}" stroke="#d9e2ea"/>
      <polyline fill="none" stroke="#0b6e6e" stroke-width="2" points="${pts}"/>
      <text x="20" y="${H - 2}" style="font-size:10px;fill:#5b6b7a">week 1</text>
      <text x="${W - 10}" y="${H - 2}" text-anchor="end" style="font-size:10px;fill:#5b6b7a">week ${eco.season.series.length}</text>
    </svg>`;
  return div;
}

function monitorPanel(summary) {
  const div = document.createElement("div");
  div.className = "panel";
  const rows = summary.monitor.map(m =>
    `<span class="badge ${m.status}">${m.clip.replace(".mp4", "")}: ${m.status}</span>`).join(" ");
  div.innerHTML = `<h3>Monitor (video vs sim)</h3><div>${rows}</div>
    <small style="color:var(--muted)">The sim is the source of truth; drifting clips are regenerated, then marked unverified.</small>`;
  return div;
}

/* ---------- sources ---------- */

function renderSources() {
  const sp = state.meta.species.find(s => s.id === species()) || state.meta.species[0];
  const rules = $("#sources-rules");
  const ruleHtml = (label, r) => r ? `
    <div class="rule-item"><span class="badge sourced">SOURCED</span>
      <b>${label}:</b> ${r.min_distance_m} m (${r.tier.replace("_", " ")}) — ${r.source}
      ${r.note ? `<br><small style="color:var(--muted)">${r.note}</small>` : ""}</div>` : "";
  rules.innerHTML = `
    <div class="rule-item"><span class="badge sourced">SOURCED</span> <b>Legal status:</b> ${sp.legal_status.join("; ")}</div>
    ${ruleHtml("Viewing distance", sp.viewing_rule)}
    ${ruleHtml("Mother with pup/calf", sp.mother_pup_rule)}`;
  const table = $("#assumptions-table");
  table.innerHTML = "<tr><th></th><th>Parameter</th><th>Value</th><th>Note</th></tr>" +
    Object.entries(state.meta.modelling_assumptions).map(([k, v]) =>
      `<tr><td><span class="badge assumption">ASSUMPTION</span></td><td>${k}</td><td>${JSON.stringify(v.value)}</td><td>${v.note}</td></tr>`).join("");
}

init();
