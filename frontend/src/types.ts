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
