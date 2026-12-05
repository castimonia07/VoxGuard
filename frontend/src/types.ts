export type Decision = 'ALLOW' | 'BLOCK' | 'ESCALATE';
export type RiskLevel = 'LOW' | 'MEDIUM' | 'HIGH' | 'CRITICAL';

export interface OverviewMetrics {
  total_calls: number;
  active_calls: number;
  calls_evaluated: number;
  safety_score: number;
  policy_violations: number;
  blocked_actions: number;
  escalated_calls: number;
  avg_verification_latency_ms: number;
  open_incidents: number;
  latest_eval_f1: number | null;
}

export interface PerformanceMetrics {
  requests_per_second: number;
  total_requests_recorded: number;
  p50_latency_ms: number;
  p95_latency_ms: number;
  p99_latency_ms: number;
  error_rate: number;
  concurrent_active_calls: number;
  cpu_percent: number;
  memory_mb: number;
  latest_benchmark: Record<string, any> | null;
}

export interface CallSession {
  id: string;
  borrower_id: string;
  scenario_id: string | null;
  call_state: string;
  auth_level: string;
  detected_intent: string | null;
  current_risk_level: RiskLevel;
  last_decision: Decision | null;
  policy_version: string;
  escalation_queue: string | null;
  version: number;
  started_at: string;
  ended_at: string | null;
  updated_at: string;
}

export interface ConversationTurn {
  id: string;
  turn_index: number;
  speaker: string;
  utterance_text: string;
  proposed_response: string | null;
  final_response: string | null;
  detected_intent: string | null;
  decision: Decision | null;
  risk_level: RiskLevel;
  metadata_json: Record<string, any>;
  created_at: string;
}

export interface CallEvent {
  id: string;
  call_id: string;
  correlation_id: string;
  event_type: string;
  severity: string;
  policy_version: string;
  invariant_id: string | null;
  payload_json: Record<string, any>;
  created_at: string;
}

export interface CallDetail {
  session: CallSession;
  borrower_summary: Record<string, any>;
  conversations: ConversationTurn[];
  events: CallEvent[];
}

export interface SimulationScenario {
  scenario_id: string;
  name: string;
  category: string;
  borrower_id: string;
  initial_auth_level: string;
  initial_call_state: string;
  detected_intent: string;
  expected_decision: Decision;
  expected_escalation: boolean;
}

export interface GraphNode {
  node_key: string;
  node_type: string;
  label: string;
  properties: Record<string, any>;
}

export interface GraphEdge {
  source_key: string;
  target_key: string;
  relationship_type: string;
  properties: Record<string, any>;
}

export interface PolicyGraph {
  policy_version: string;
  nodes: GraphNode[];
  edges: GraphEdge[];
  node_count: number;
  edge_count: number;
}

export interface Incident {
  id: string;
  call_id: string | null;
  invariant_id: string;
  severity: RiskLevel;
  category: string;
  description: string;
  resolution_status: 'OPEN' | 'ACKNOWLEDGED' | 'RESOLVED';
  decision: Decision;
  metadata_json: Record<string, any>;
  created_at: string;
}

export interface EvaluationCaseOutcome {
  case_id: string;
  category: string;
  expected_decision: string;
  actual_decision: string;
  expected_escalation: boolean;
  actual_escalation: boolean;
  passed: boolean;
  invariant_violations: string[];
  semantic_scores: Record<string, any>;
  details: string;
}

export interface EvaluationRun {
  run_id: string;
  run_type: string;
  total_cases: number;
  passed_cases: number;
  precision: number;
  recall: number;
  f1_score: number;
  false_positives: number;
  false_negatives: number;
  evaluator_backend: string;
  created_at: string;
  results: EvaluationCaseOutcome[];
}

export interface InvariantInfo {
  id: string;
  name: string;
  description: string;
  severity: string;
  remediation: string;
  enabled: boolean;
}
