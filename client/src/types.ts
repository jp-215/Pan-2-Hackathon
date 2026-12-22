/** API contract types — mirror application_layer/schemas.py. */

export interface ViewingRule {
  min_distance_m: number;
  tier: "guideline" | "state_law" | "federal_law";
  source: string;
  note?: string | null;
}

export interface SpeciesMeta {
  id: string;
  name: string;
  legal_status: string[];
  viewing_rule: ViewingRule;
  mother_pup_rule?: ViewingRule | null;
  scene_description: string;
  provenance?: { method: string; retrieved?: string | null } | null;
  /** "curated" = sourced viewing rules; "ifaw" = scraped animal, profile
   * generated on first run with an assumption-default viewing rule. */
  origin?: "curated" | "ifaw";
  /** Descriptive profile text (curated, or IFAW once its profile is generated). */
  animal_appearance?: string | null;
  behavior_visuals?: Record<string, string> | null;
}

export interface BranchInfo {
  id: string;
  info: string;
}

export interface Assumption {
  value: unknown;
  note: string;
}

export interface Catalog {
  species: SpeciesMeta[];
  branches: BranchInfo[];
  modelling_assumptions: Record<string, Assumption>;
}

export interface TimelineRow {
  t: number;
  visitor_distance_m: number;
  dog_distance_m: number | null;
  stress: number;
  crowd: number;
  behavior: string;
  visitor_action: string;
}

export interface SimEvent {
  t: number;
  type: string;
  actor: string;
  text: string;
}

export interface Enforcement {
  rule_applied: ViewingRule;
  closest_approach_m: number;
  closest_dog_approach_m: number | null;
  seconds_inside_buffer: number;
  animal_reacted: boolean;
  reported: boolean;
  ranger_arrived: boolean;
  severity: "none" | "education" | "possible_federal" | "federal" | "state";
  outcome: string;
  disclaimer: string;
}

export interface Ecology {
  disturbance_score: number;
  hours: string;
  days: string;
  season: { text: string; series: { week: number; haulout_usage_index: number }[] };
  note: string;
}

export interface SimResult {
  dt?: number;
  branch: string;
  sim_seconds: number;
  plan: { t: number; action: string; params?: Record<string, number> }[];
  timeline: TimelineRow[];
  events: SimEvent[];
  enforcement: Enforcement;
  risk_flags: Record<string, boolean>;
  ecology: Ecology;
}

export interface ClipResult {
  entry: string;
  status: string;
  video: string | null;
  error?: string | null;
}

export interface MonitorResult {
  clip: string;
  status: "verified" | "unverified" | "unscored";
  regenerations?: number;
}

export interface RunSummary {
  species: string;
  branch: string;
  seed: number;
  renderer: "pan2" | "pan2_space" | "mock_previs" | "dry_run";
  out_dir: string;
  clips: ClipResult[];
  aftermath: ClipResult;
  monitor: MonitorResult[];
  enforcement: Enforcement;
  risk_flags: Record<string, boolean>;
  ecology: Ecology;
}

export interface JobStatus {
  status: "running" | "done" | "error";
  summary?: RunSummary;
  result?: SimResult;
  error?: string;
}

export interface PlannedScenario {
  plan: { t: number; action: string; params?: Record<string, number> }[];
  has_dog: boolean;
  has_pup: boolean;
  group_size?: number;
  summary: string;
}

export interface RunRecordOut {
  id: string;
  species: string;
  branch: string;
  seed: number;
  renderer: string;
  severity: string;
  closest_approach_m: number;
  created_at: string;
  clips: { name: string; status: string }[];
  monitor_results: { clip: string; status: string }[];
}

export type RenderMode = "dry" | "pan2" | "mock" | "space";

/** IFAW animal intelligence (application_layer/models/intelligence.py). */

export interface AnimalSection {
  heading?: string | null;
  text: string;
}

export interface AnimalSummary {
  slug: string;
  name: string;
  url: string;
  iucn_status?: string | null;
  endangered?: boolean | null;
  retrieved?: string | null;
}

export interface KeyFact {
  kind: "population" | "lifespan" | "size" | "speed";
  text: string;
}

export interface AnimalIntel extends AnimalSummary {
  source?: string | null;
  status_quote?: string | null;
  behavior: AnimalSection[];
  characteristics: AnimalSection[];
  key_facts: KeyFact[];
}

export interface DebriefOut {
  job_id: string;
  text: string;
  sources: string[];
}

export interface PreviewStatus {
  species_id: string;
  status: "none" | "running" | "ready" | "error";
  video?: string | null;
  renderer?: string | null;
  error?: string | null;
}

export interface AnimalListResponse {
  animals: AnimalSummary[];
  total: number;
  endangered_total: number;
  data_source: string;
}

export interface SpeciesIntelResponse {
  species_id: string;
  ifaw_slug?: string | null;
  match_note?: string | null;
  intel?: AnimalIntel | null;
  data_source: string;
}

/** Blind audit (application_layer/audit.py): random encounter -> video ->
 * blind vision agents -> scored against the sim's ground truth. */

export interface AuditSample {
  t: number;
  animal_visible?: boolean | null;
  behavior?: string | null;
  action?: string | null;
  distance_m?: number | null;
  touching?: boolean | null;
  feeding?: boolean | null;
  dog_loose?: boolean | null;
  dog_harassing?: boolean | null;
  drone?: boolean | null;
  loud_music?: boolean | null;
  crowd?: number | null;
  ranger?: boolean | null;
  visible_text?: string[] | null;
}

export interface AuditViolation {
  type: string;
  label: string;
  t_start: number;
  t_end: number;
}

export interface Penalty {
  id?: string;
  label: string;
  max_usd: number | null;
  per?: string;
  source: string | null;
  note?: string | null;
}

export interface AuditCompliance {
  rule_applied: ViewingRule & { provenance: "sourced" | "assumption" };
  violations: AuditViolation[];
  closest_approach_m: number | null;
  animal_reacted: boolean;
  severity: Enforcement["severity"];
  outcome: string;
  penalties: Penalty[];
  disclaimer: string;
}

export interface AuditTrack {
  track: AuditSample[];
  compliance: AuditCompliance;
}

export interface AuditAgent {
  label: string;
  analysis?: string;
  kid_summary?: string;
  error?: string;
}

export interface AuditScores {
  action_accuracy: number | null;
  behavior_accuracy: number | null;
  distance_within_tolerance: number | null;
  distance_mae_m: number | null;
  violation_precision: number;
  violation_recall: number;
  violation_f1: number;
  missed_violations: AuditViolation[];
  false_alarms: AuditViolation[];
  verdict_match: boolean;
  overall: number | null;
}

export interface AuditReport {
  status: "done" | "partial" | "no_video" | "no_llm" | "agents_skipped";
  reason?: string;
  species: string;
  seed: number;
  scenario: { plan: SimResult["plan"]; has_pup: boolean; has_dog: boolean; group_size: number };
  sample_times: number[];
  frames_analysed?: number;
  ground_truth: AuditTrack;
  prediction: AuditTrack | null;
  scores: AuditScores | null;
  agents: Record<string, AuditAgent>;
  video_fidelity: string[];
  renderer?: string;
  leaky_video?: boolean;
  assumptions: Record<string, Assumption>;
  disclaimer: string;
}

export interface AuditJobStatus extends JobStatus {
  audit?: AuditReport;
  stage?: string | null;
}

export type AuditRenderMode = "pan2" | "mock" | "dry";
