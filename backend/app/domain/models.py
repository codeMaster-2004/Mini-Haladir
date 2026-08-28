from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Literal

from pydantic import BaseModel, Field


class TaskType(str, Enum):
    PICK = "pick"
    BULK_PICK = "bulk_pick"
    HIVEL_PICK = "hivel_pick"
    PACK = "pack"


class OrderPriority(str, Enum):
    STANDARD = "standard"
    HIGH = "high"
    CRITICAL = "critical"


class SystemStatus(str, Enum):
    NORMAL = "normal"
    MONITORING = "monitoring"
    DISRUPTION_DETECTED = "disruption_detected"
    REOPTIMIZING = "reoptimizing"


class DisruptionType(str, Enum):
    VOLUME_SPIKE = "volume_spike"
    WORKER_CALLOUT = "worker_callout"
    ZONE_CLOSURE = "zone_closure"
    PRIORITY_CHANGE = "priority_change"
    FORECAST_MISS = "forecast_miss"


class OverrideType(str, Enum):
    LOCK_WORKER_ZONE = "lock_worker_zone"
    NO_MOVE_FROM_ZONE = "no_move_from_zone"
    REJECT_REASSIGNMENT = "reject_reassignment"
    WAVE_PRIORITY = "wave_priority"
    CUSTOM_CONSTRAINT = "custom_constraint"


class DecisionAction(str, Enum):
    ACCEPTED = "accepted"
    OVERRIDDEN = "overridden"
    REJECTED = "rejected"


PRIORITY_WEIGHT: dict[OrderPriority, float] = {
    OrderPriority.STANDARD: 1.0,
    OrderPriority.HIGH: 2.5,
    OrderPriority.CRITICAL: 6.0,
}


class Skill(BaseModel):
    task_type: TaskType
    proficiency: float = Field(ge=0.4, le=1.6, description="Multiplier on base productivity")


class Shift(BaseModel):
    start_minute: int
    end_minute: int

    def remaining_minutes(self, now_minute: int) -> int:
        return max(0, self.end_minute - max(now_minute, self.start_minute))


class Zone(BaseModel):
    id: str
    name: str
    code: str
    primary_task: TaskType
    max_workers: int
    min_workers: int = 0
    square_feet: int
    description: str


class Worker(BaseModel):
    id: str
    name: str
    skills: list[Skill]
    shift: Shift
    current_zone_id: str | None
    available: bool = True
    callout: bool = False
    hourly_cost: float = 28.0
    overtime_hourly_cost: float = 42.0
    base_units_per_hour: int = 20

    def skill_for(self, task: TaskType) -> Skill | None:
        for skill in self.skills:
            if skill.task_type == task:
                return skill
        return None

    def qualified_for(self, task: TaskType) -> bool:
        return self.skill_for(task) is not None

    def productivity(self, zone: Zone) -> float:
        skill = self.skill_for(zone.primary_task)
        if skill is None:
            return 0.0
        return self.base_units_per_hour * skill.proficiency

    def is_on_shift(self, now_minute: int) -> bool:
        return self.shift.start_minute <= now_minute < self.shift.end_minute

    def assignable(self, now_minute: int) -> bool:
        return self.available and not self.callout and self.is_on_shift(now_minute)


class Order(BaseModel):
    id: str
    customer: str
    wave_id: str
    zone_id: str
    priority: OrderPriority
    sla_minute: int
    remaining_units: float = 1.0
    requires_pack: bool = True
    completed: bool = False
    forecasted: bool = True


class Wave(BaseModel):
    id: str
    name: str
    zone_id: str
    scheduled_minute: int
    delay_minutes: int = 0
    priority_boost: int = 0
    description: str = ""

    @property
    def effective_start(self) -> int:
        return self.scheduled_minute + self.delay_minutes


class Forecast(BaseModel):
    zone_id: str
    window_start: int
    window_end: int
    expected_order_count: int
    actual_order_count: int


class Disruption(BaseModel):
    id: str
    type: DisruptionType
    title: str
    description: str
    occurred_at_minute: int
    payload: dict[str, object] = Field(default_factory=dict)
    active: bool = True


class Override(BaseModel):
    id: str
    type: OverrideType
    label: str
    worker_id: str | None = None
    zone_id: str | None = None
    wave_id: str | None = None
    note: str = ""


class ObjectiveWeights(BaseModel):
    sla_violation: float = 12.0
    late_orders: float = 8.0
    labor_cost: float = 0.02
    movement: float = 4.5
    zone_overload: float = 6.0
    wave_delay: float = 1.8
    stability: float = 1.2


class WorkerAssignment(BaseModel):
    worker_id: str
    worker_name: str
    from_zone_id: str | None
    to_zone_id: str
    moved: bool
    productivity: float


class WaveAction(BaseModel):
    wave_id: str
    wave_name: str
    delay_minutes: int
    priority_rank: int
    rationale: str = ""


class ZoneStaffing(BaseModel):
    zone_id: str
    zone_name: str
    workers: int
    required_workers: float
    throughput_per_hour: float
    demand_units: float
    projected_late: int
    utilization: float


class PlanMetrics(BaseModel):
    projected_late_orders: int
    sla_compliance_pct: float
    on_time_probability: float
    labor_cost: float
    overtime_cost: float
    movement_count: int
    zone_overload_count: int
    orders_remaining: int
    orders_at_sla_risk: int
    active_workers: int
    labor_utilization: float
    objective_score: float


class AssignmentPlan(BaseModel):
    assignments: list[WorkerAssignment]
    wave_actions: list[WaveAction]
    zone_staffing: list[ZoneStaffing]
    metrics: PlanMetrics
    locked: bool = False

    def workers_by_zone(self) -> dict[str, int]:
        counts: dict[str, int] = {}
        for item in self.assignments:
            counts[item.to_zone_id] = counts.get(item.to_zone_id, 0) + 1
        return counts


class OptimizationProblem(BaseModel):
    now_minute: int
    horizon_minutes: int
    zones: list[Zone]
    workers: list[Worker]
    orders: list[Order]
    waves: list[Wave]
    current_assignments: dict[str, str]
    overrides: list[Override]
    weights: ObjectiveWeights
    sla_hard: bool = False


class Tradeoff(BaseModel):
    name: str
    chosen: str
    alternative: str
    reason: str


class OptimizationResult(BaseModel):
    status: Literal["optimal", "feasible", "infeasible"]
    solver: str
    objective_score: float
    plan: AssignmentPlan
    current_plan: AssignmentPlan
    expected_sla_improvement_pct: float
    expected_late_delta: int
    tradeoffs: list[Tradeoff]
    constraint_summary: list[str]
    solve_ms: float
    weights: ObjectiveWeights


class Warehouse(BaseModel):
    id: str
    name: str
    timezone: str = "America/Chicago"


class OperationalHealth(BaseModel):
    orders_remaining: int
    orders_at_sla_risk: int
    active_workers: int
    labor_utilization: float
    estimated_fulfillment_cost: float
    on_time_fulfillment_probability: float
    projected_late_orders: int
    sla_compliance_pct: float


class GraphNode(BaseModel):
    id: str
    type: Literal["warehouse", "zone", "worker", "wave", "orders", "constraint"]
    label: str
    data: dict[str, object] = Field(default_factory=dict)


class GraphEdge(BaseModel):
    id: str
    source: str
    target: str
    label: str
    kind: str


class OperationalGraph(BaseModel):
    nodes: list[GraphNode]
    edges: list[GraphEdge]


class CanonicalState(BaseModel):
    warehouse: Warehouse
    now_minute: int
    clock_iso: datetime
    status: SystemStatus
    simulation_running: bool
    zones: list[Zone]
    workers: list[Worker]
    orders: list[Order]
    waves: list[Wave]
    forecasts: list[Forecast]
    disruptions: list[Disruption]
    current_plan: AssignmentPlan
    recommended: OptimizationResult | None = None
    overrides: list[Override] = Field(default_factory=list)
    health: OperationalHealth
    graph: OperationalGraph
    volume_vs_forecast_pct: float


class LearnedRule(BaseModel):
    id: str
    title: str
    description: str
    proposed_constraint: str
    confidence: float
    evidence: list[str]
    status: Literal["proposed", "accepted", "rejected"] = "proposed"
    source: str = "heuristic_v1"
