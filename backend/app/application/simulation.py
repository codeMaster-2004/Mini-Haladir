"""In-memory warehouse simulation runtime."""

from __future__ import annotations

from app.application.ingestion import ingest
from app.domain.models import (
    CanonicalState,
    Disruption,
    DisruptionType,
    ObjectiveWeights,
    OptimizationProblem,
    OptimizationResult,
    Override,
    SystemStatus,
)
from app.domain.projection import current_assignment_map
from app.infrastructure import seed
from app.infrastructure.optimization import ORToolsOptimizationEngine
from app.infrastructure.seed import (
    NOW_MINUTE,
    forecasts as build_forecasts,
    orders as build_orders,
    spike_orders,
    workers as build_workers,
)
from app.infrastructure.sources import EventSource, LaborSource, PlanningSource, WmsSource


CALLOUT_IDS = ("W031", "W032", "W033")


class SimulationRuntime:
    def __init__(self) -> None:
        self.engine = ORToolsOptimizationEngine()
        self.weights = ObjectiveWeights()
        self.reset()

    def reset(self) -> None:
        self.now_minute = NOW_MINUTE
        self.status = SystemStatus.NORMAL
        self.running = False
        self.wms = WmsSource(zones=seed.zones(), orders=build_orders(include_spike=False))
        self.labor = LaborSource(workers=build_workers())
        self.planning = PlanningSource(waves=seed.waves(), forecasts=build_forecasts(self.wms.orders))
        self.events = EventSource()
        self.disruptions: list[Disruption] = []
        self.overrides: list[Override] = []
        self.recommended: OptimizationResult | None = None
        self.optimize_stages: list[str] = []
        self.accepted_plan_id: str | None = None
        self.events.emit({"type": "runtime_reset", "minute": self.now_minute})

    def state(self) -> CanonicalState:
        return ingest(
            wms=self.wms,
            labor=self.labor,
            planning=self.planning,
            events=self.events,
            now_minute=self.now_minute,
            status=self.status,
            simulation_running=self.running,
            disruptions=self.disruptions,
            overrides=self.overrides,
            recommended=self.recommended,
        )

    def start(self) -> CanonicalState:
        self.running = True
        if self.status == SystemStatus.NORMAL:
            self.status = SystemStatus.MONITORING
        self.events.emit({"type": "simulation_start", "minute": self.now_minute})
        return self.state()

    def pause(self) -> CanonicalState:
        self.running = False
        self.events.emit({"type": "simulation_pause", "minute": self.now_minute})
        return self.state()

    def advance(self, minutes: int = 5) -> CanonicalState:
        self.now_minute += minutes
        # A few orders complete under current staffing
        assignment = current_assignment_map(self.labor.workers, self.now_minute)
        from app.domain.projection import _throughput

        rates = _throughput(self.labor.workers, self.wms.zones, assignment, self.now_minute)
        remaining = minutes
        for order in self.wms.orders:
            if order.completed:
                continue
            rate = rates.get(order.zone_id, 0) / 60.0
            if rate <= 0:
                continue
            work = min(order.remaining_units, rate * remaining * 0.15)
            order.remaining_units = round(order.remaining_units - work, 4)
            if order.remaining_units <= 0.02:
                order.completed = True
                order.remaining_units = 0
        self.events.emit({"type": "clock_advance", "minute": self.now_minute, "delta": minutes})
        return self.state()

    def trigger_disruption(self, kind: str = "afternoon_volume_spike") -> CanonicalState:
        if kind == "afternoon_volume_spike":
            self._afternoon_spike()
        elif kind == "zone_closure":
            self._zone_closure()
        elif kind == "priority_change":
            self._priority_change()
        self.status = SystemStatus.DISRUPTION_DETECTED
        return self.state()

    def _afternoon_spike(self) -> None:
        existing_ids = {order.id for order in self.wms.orders}
        extras = [order for order in spike_orders() if order.id not in existing_ids]
        self.wms.orders.extend(extras)
        for worker in self.labor.workers:
            if worker.id in CALLOUT_IDS:
                worker.callout = True
                worker.available = False
        self.planning.forecasts = build_forecasts(self.wms.orders)
        spike = Disruption(
            id="d-volume-spike",
            type=DisruptionType.VOLUME_SPIKE,
            title="Actual volume exceeds forecast by 28%",
            description="Inbound volume is 28% above the afternoon forecast, concentrated in high-velocity pick.",
            occurred_at_minute=self.now_minute,
            payload={"volume_vs_forecast_pct": 28, "zone": "zone-d"},
        )
        callout = Disruption(
            id="d-callouts",
            type=DisruptionType.WORKER_CALLOUT,
            title="3 pickers unavailable",
            description="Three high-velocity pickers called out at shift overlap. Zone D lost planned overflow labor.",
            occurred_at_minute=self.now_minute,
            payload={"worker_ids": list(CALLOUT_IDS)},
        )
        self.disruptions = [spike, callout]
        self.events.emit({"type": "disruption", "id": spike.id})
        self.events.emit({"type": "disruption", "id": callout.id})
        self.recommended = None

    def _zone_closure(self) -> None:
        for zone in self.wms.zones:
            if zone.id == "zone-a":
                zone.max_workers = 0
                zone.min_workers = 0
        for worker in self.labor.workers:
            if worker.current_zone_id == "zone-a" and worker.assignable(self.now_minute):
                worker.current_zone_id = "zone-b"
        self.disruptions.append(
            Disruption(
                id=f"d-zone-a-{self.now_minute}",
                type=DisruptionType.ZONE_CLOSURE,
                title="Zone A temporarily unavailable",
                description="Ambient pick aisle blocked for safety inspection.",
                occurred_at_minute=self.now_minute,
            )
        )
        self.recommended = None

    def _priority_change(self) -> None:
        from app.domain.models import OrderPriority

        changed = 0
        for order in self.wms.orders:
            if order.customer == "Priority Plus" and not order.completed:
                order.priority = OrderPriority.CRITICAL
                order.sla_minute = min(order.sla_minute, self.now_minute + 40)
                changed += 1
        self.disruptions.append(
            Disruption(
                id=f"d-priority-{self.now_minute}",
                type=DisruptionType.PRIORITY_CHANGE,
                title="Premium customer SLA tightened",
                description=f"{changed} Priority Plus orders now due within 40 minutes.",
                occurred_at_minute=self.now_minute,
                payload={"orders_affected": changed},
            )
        )
        self.recommended = None

    def optimize(self) -> OptimizationResult:
        self.status = SystemStatus.REOPTIMIZING
        self.optimize_stages = [
            "Analyzing operational graph",
            "Evaluating constraints",
            "Generating feasible plans",
            "Optimizing objective",
            "Decision ready",
        ]
        problem = OptimizationProblem(
            now_minute=self.now_minute,
            horizon_minutes=90,
            zones=self.wms.zones,
            workers=self.labor.workers,
            orders=[order for order in self.wms.orders if not order.completed],
            waves=self.planning.waves,
            current_assignments=current_assignment_map(self.labor.workers, self.now_minute),
            overrides=list(self.overrides),
            weights=self.weights,
            sla_hard=False,
        )
        result = self.engine.solve(problem)
        self.recommended = result
        self.status = SystemStatus.DISRUPTION_DETECTED if self.disruptions else SystemStatus.MONITORING
        self.events.emit({"type": "optimize", "late": result.plan.metrics.projected_late_orders})
        return result

    def add_override(self, override: Override) -> OptimizationResult:
        self.overrides.append(override)
        return self.optimize()

    def accept_recommended(self) -> CanonicalState:
        if not self.recommended:
            raise ValueError("No recommended plan to accept")
        for assignment in self.recommended.plan.assignments:
            for worker in self.labor.workers:
                if worker.id == assignment.worker_id:
                    worker.current_zone_id = assignment.to_zone_id
        for action in self.recommended.plan.wave_actions:
            for wave in self.planning.waves:
                if wave.id == action.wave_id:
                    wave.delay_minutes = action.delay_minutes
        self.status = SystemStatus.MONITORING
        self.events.emit({"type": "plan_accepted"})
        return self.state()


runtime = SimulationRuntime()
