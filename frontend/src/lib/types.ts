export interface Evidence {
  file: string;
  line: number | null;
  snippet: string;
  kind: string;
  side?: string;
}

export interface DependencyRec {
  provider: string;
  consumer: string;
  source?: string;
  target?: string;
  type: string;
  confidence: string;
  confidence_score: number;
  description: string;
  channel: string | null;
  evidence: Evidence[];
}

export interface GraphNode {
  id: string;
  name: string;
  state: string;
  confidence?: string | null;
  criticality: string;
  owner?: string;
  description?: string;
  path?: string;
  /** Per-service risk for graph colours: high (red), medium (orange), low (green). */
  risk?: "high" | "medium" | "low";
}

export interface GraphEdge {
  id: string;
  source: string;
  target: string;
  confidence: string;
  types: string[];
  on_impact_path: boolean;
  dependencies: DependencyRec[];
}

export interface ImpactPath {
  path: string[];
  names: string[];
  change_id: string;
  kind: string;
  steps: { from: string; to: string; field: string | null; evidence: Evidence[]; propagation?: { file: string; line: number; snippet: string; from_field: string; to_field: string; channel: string } }[];
}

export interface GraphData {
  nodes: GraphNode[];
  edges: GraphEdge[];
  impact_paths: ImpactPath[];
  changed: string[];
}

export interface Service {
  key: string;
  name: string;
  path: string;
  criticality: string;
  owner: string;
  description: string;
  openapi_file: string | null;
}

export interface Project {
  id: number;
  name: string;
  description: string;
  source_type: string;
  is_git: boolean;
  github_repo: string | null;
  default_branch: string | null;
  file_count: number;
  created_at: string;
  scanned_at: string | null;
  service_count: number;
  dependency_count: number;
  analysis_count: number;
  last_risk_level: string | null;
}

export interface ProjectDetail extends Project {
  services: Service[];
  dependencies: DependencyRec[];
  branches: string[];
  scan_warnings: string[];
  architecture: { graph: GraphData; events: { name: string; file: string; producer: string | null; consumers: string[] }[]; cycles: string[][] } | null;
}

export interface Step {
  key: string;
  label: string;
  status: "pending" | "running" | "done" | "failed";
  detail: string | null;
  started_at: string | null;
  finished_at: string | null;
}

export interface Summary {
  changed_services: string[];
  changed_service_keys: string[];
  changed_files: number;
  contract_changes: number;
  breaking_changes: number;
  direct: string[];
  indirect: string[];
  potential: string[];
  unaffected: string[];
  risk_score: number;
  risk_level: string;
  headline: string;
}

export interface Analysis {
  id: string;
  project_id: number;
  project_name: string | null;
  status: "queued" | "running" | "completed" | "failed";
  mode: string;
  title: string;
  base_ref: string | null;
  head_ref: string | null;
  pr_number: number | null;
  source_service?: string | null;
  steps: Step[];
  risk_score: number | null;
  risk_level: string | null;
  summary: Summary | null;
  error: string | null;
  created_at: string;
  started_at: string | null;
  finished_at: string | null;
}

export interface Change {
  id: string;
  kind: string;
  service: string;
  channel: string | null;
  element: string;
  field: string | null;
  previous: string | null;
  new: string | null;
  breaking: boolean;
  confidence: string;
  description: string;
  evidence: Evidence[];
}

export interface Reason {
  change_id: string;
  type: string;
  confidence: string;
  explanation: string;
  evidence: Evidence[];
  path: string[];
}

export interface AffectedService {
  service: string;
  name: string;
  state: string;
  confidence: string | null;
  criticality: string;
  reasons: Reason[];
  paths: string[][];
  notes: string[];
}

export interface ChangedFile {
  path: string;
  status: string;
  old_path: string | null;
  additions: number;
  deletions: number;
  service: string | null;
  binary?: boolean;
  patch?: string | null;
  truncated?: boolean;
}

export interface ImpactRow {
  service: string;
  name: string;
  relation: "changed" | "direct" | "indirect" | "none";
  finding: "changed" | "confirmed" | "possible" | "compatible" | "none";
  state: string;
  confidence: string | null;
  risk: "high" | "medium" | "low";
  reason: string;
  evidence: Evidence | null;
  criticality: string;
}

export interface RecommendedTest {
  title: string;
  kind: string;
  label?: string;
  service: string;
  service_name: string;
  priority: string;
  reason: string;
  change_id: string | null;
}

export interface FunctionChange {
  service: string | null;
  file: string;
  function: string;
  kind: "added" | "removed" | "changed";
  before: string | null;
  after: string | null;
  line: number | null;
}

export interface DbTable {
  table: string;
  owner: string | null;
  file: string;
  line: number;
  columns: { name: string; type: string; line: number }[];
}

export interface AiExplanation {
  source: "rule-based" | "gemini";
  model: string | null;
  summary: string;
  impact_explanation: string[];
  evidence: { service: string; file: string; line: number | null; snippet: string }[];
  potential_failures: string[];
  recommended_tests: Record<string, string[]>;
  remediation: string[];
  disclaimer: string;
  note?: string;
}

export interface RiskFactor {
  key?: string;
  factor: string;
  points: number;
  max?: number;
  detail: string;
}

export interface Report {
  meta: Record<string, unknown>;
  summary: Summary;
  changed_files: ChangedFile[];
  changes: Change[];
  breaking_changes: Change[];
  affected_services: AffectedService[];
  dependency_paths: ImpactPath[];
  risk: { score: number; level: string; factors: RiskFactor[]; explanation: string; bands?: Record<string, [number, number]> };
  impact_table: ImpactRow[];
  recommended_tests: RecommendedTest[];
  tests_by_category: Record<string, RecommendedTest[]>;
  corrective_actions: { change_id: string; action: string; why: string; code?: string | null }[];
  code_changes: { functions: FunctionChange[] };
  database: { before: DbTable[]; after: DbTable[] };
  ai: AiExplanation;
  dependencies: DependencyRec[];
  cycles: string[][];
  services: (Service & { python_file_count: number })[];
  warnings: string[];
  limitations: string[];
  duration_ms: number;
  coverage?: Coverage;
}

export interface Coverage {
  languages: { language: string; files: number; services: string[]; how: string }[];
  not_read: { extension: string; files: number }[];
  services_without_code?: string[];
}

export interface Dashboard {
  projects: number;
  services: number;
  dependencies: number;
  analyses: number;
  completed_analyses: number;
  high_risk: number;
  changes_detected: number;
  affected_services: number;
  risk_distribution: { level: string; count: number }[];
  recent: Analysis[];
  timeline: { id: string; created_at: string; risk_score: number; risk_level: string; title: string }[];
}

export interface Scenario {
  branch: string;
  overlay: string;
  title: string;
  commit: string;
  expected: string;
  expected_level?: string;
}

export interface HistoryRow {
  analysis_id: string;
  title: string;
  project: string | null;
  project_id: number;
  status: string;
  mode: string;
  created_at: string | null;
  changed_services: string[];
  risk_level: string | null;
  risk_score: number | null;
  affected: number;
  breaking_changes: number;
  source_service: string | null;
}

export interface Comparison {
  a: HistoryRow & { headline: string };
  b: HistoryRow & { headline: string };
  risk_delta: number;
  services: { name: string; a: string; b: string; changed: boolean }[];
  factors: { factor: string; a: number; b: number }[];
}

export interface AuthUser {
  id: number;
  email: string;
  name: string;
  picture: string;
}

export interface AuthConfig {
  google_client_id: string;
  google_enabled: boolean;
  require_login: boolean;
}
