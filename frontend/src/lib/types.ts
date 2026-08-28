export type SystemStatus =
  | "normal"
  | "monitoring"
  | "disruption_detected"
  | "reoptimizing";

export type OverrideType =
  | "lock_worker_zone"
  | "no_move_from_zone"
  | "reject_reassignment"
  | "wave_priority"
  | "custom_constraint";

export interface ZoneStaffing {
  zone_id: string;
  zone_name: string;
  workers: number;
  required_workers: number;
  throughput_per_hour: number;
  demand_units: number;
  projected_late: number;
  utilization: number;
}

export interface PlanMetrics {
  projected_late_orders: number;
  sla_compliance_pct: number;
  on_time_probability: number;
  labor_cost: number;
  overtime_cost: number;
  movement_count: number;
  zone_overload_count: number;
  orders_remaining: number;
  orders_at_sla_risk: number;
  active_workers: number;
  labor_utilization: number;
  objective_score: number;
}

export interface WorkerAssignment {
  worker_id: string;
  worker_name: string;
  from_zone_id: string | null;
  to_zone_id: string;
  moved: boolean;
  productivity: number;
}

export interface WaveAction {
  wave_id: string;
  wave_name: string;
  delay_minutes: number;
  priority_rank: number;
  rationale: string;
}

export interface AssignmentPlan {
  assignments: WorkerAssignment[];
  wave_actions: WaveAction[];
  zone_staffing: ZoneStaffing[];
  metrics: PlanMetrics;
}

export interface Tradeoff {
  name: string;
  chosen: string;
  alternative: string;
  reason: string;
}

export interface OptimizationResult {
  status: string;
  solver: string;
  objective_score: number;
  plan: AssignmentPlan;
  current_plan: AssignmentPlan;
  expected_sla_improvement_pct: number;
  expected_late_delta: number;
  tradeoffs: Tradeoff[];
  constraint_summary: string[];
  solve_ms: number;
  weights: Record<string, number>;
}

export interface Disruption {
  id: string;
  type: string;
  title: string;
  description: string;
  occurred_at_minute: number;
  payload: Record<string, unknown>;
  active: boolean;
}

export interface Override {
  id: string;
  type: OverrideType;
  label: string;
  worker_id?: string | null;
  zone_id?: string | null;
  wave_id?: string | null;
  note: string;
}

export interface GraphNode {
  id: string;
  type: "warehouse" | "zone" | "worker" | "wave" | "orders" | "constraint";
  label: string;
  data: Record<string, unknown>;
}

export interface GraphEdge {
  id: string;
  source: string;
  target: string;
  label: string;
  kind: string;
}

export interface CanonicalState {
  warehouse: { id: string; name: string };
  now_minute: number;
  clock_iso: string;
  status: SystemStatus;
  simulation_running: boolean;
  zones: Array<{
    id: string;
    name: string;
    code: string;
    primary_task: string;
    max_workers: number;
    min_workers: number;
    description: string;
  }>;
  workers: Array<{
    id: string;
    name: string;
    current_zone_id: string | null;
    available: boolean;
    callout: boolean;
    skills: Array<{ task_type: string; proficiency: number }>;
  }>;
  orders: Array<{
    id: string;
    zone_id: string;
    wave_id: string;
    priority: string;
    sla_minute: number;
    completed: boolean;
    forecasted: boolean;
    customer: string;
  }>;
  waves: Array<{
    id: string;
    name: string;
    zone_id: string;
    scheduled_minute: number;
    delay_minutes: number;
    description: string;
  }>;
  forecasts: Array<{
    zone_id: string;
    expected_order_count: number;
    actual_order_count: number;
  }>;
  disruptions: Disruption[];
  current_plan: AssignmentPlan;
  recommended: OptimizationResult | null;
  overrides: Override[];
  health: {
    orders_remaining: number;
    orders_at_sla_risk: number;
    active_workers: number;
    labor_utilization: number;
    estimated_fulfillment_cost: number;
    on_time_fulfillment_probability: number;
    projected_late_orders: number;
    sla_compliance_pct: number;
  };
  graph: { nodes: GraphNode[]; edges: GraphEdge[] };
  volume_vs_forecast_pct: number;
  explanation?: Explanation;
}

export interface Explanation {
  narrative: string;
  source: string;
  audit: {
    input_conditions: Record<string, unknown>;
    important_constraints: string[];
    optimization_objective: Record<string, number>;
    solver: Record<string, unknown>;
    result: Record<string, unknown>;
    alternative_considerations: Tradeoff[];
    final_tradeoffs: Record<string, unknown>;
    overrides: Override[];
  };
}

export interface OptimizeResponse {
  result: OptimizationResult;
  explanation: Explanation;
  stages: string[];
}

export interface DecisionSummary {
  id: string;
  created_at: string;
  action: string;
  disruption_summary: string;
  expected_late: number;
  actual_late: number;
  expected_sla: number;
  actual_sla: number;
  movement: number;
  objective_score: number;
  outcome_delta_late: number;
  better_than_expected: boolean;
}

export interface LearnedRule {
  id: string;
  title: string;
  description: string;
  proposed_constraint: string;
  confidence: number;
  evidence: string[];
  status: "proposed" | "accepted" | "rejected";
  source: string;
}
