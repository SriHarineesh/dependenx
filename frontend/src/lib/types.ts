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

export interface Report {
  meta: Record<string, unknown>;
  summary: Summary;
  changed_files: { path: string; status: string; old_path: string | null; additions: number; deletions: number; service: string | null }[];
  changes: Change[];
  breaking_changes: Change[];
  affected_services: AffectedService[];
  dependency_paths: ImpactPath[];
  risk: { score: number; level: string; factors: { factor: string; points: number; detail: string }[]; explanation: string };
  recommended_tests: { title: string; kind: string; service: string; service_name: string; priority: string; reason: string; change_id: string | null }[];
  corrective_actions: { change_id: string; action: string; why: string }[];
  dependencies: DependencyRec[];
  cycles: string[][];
  services: (Service & { python_file_count: number })[];
  warnings: string[];
  limitations: string[];
  duration_ms: number;
}

export interface Dashboard {
  projects: number;
  services: number;
  dependencies: number;
  analyses: number;
  completed_analyses: number;
  high_risk: number;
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
}
