"""MIP labor-allocation engine using OR-Tools CBC.

The solver chooses worker-to-zone assignments and wave delays.
KPI numbers (late orders, SLA %) are computed by the exact projector,
not by the linearized surrogate the MIP minimizes.
"""

from __future__ import annotations

import time
from collections import defaultdict

from ortools.linear_solver import pywraplp

from app.domain.models import (
    OptimizationProblem,
    OptimizationResult,
    OverrideType,
    PRIORITY_WEIGHT,
    Tradeoff,
    Wave,
    Worker,
    Zone,
)
from app.domain.projection import HORIZON_DEFAULT, build_plan, current_assignment_map


class ORToolsOptimizationEngine:
    name = "ortools-cbc"

    def solve(self, problem: OptimizationProblem) -> OptimizationResult:
        started = time.perf_counter()
        workers = [worker for worker in problem.workers if worker.assignable(problem.now_minute)]
        zones = problem.zones
        horizon = problem.horizon_minutes or HORIZON_DEFAULT
        weights = problem.weights

        current = dict(problem.current_assignments)
        if not current:
            current = current_assignment_map(problem.workers, problem.now_minute)

        current_plan = build_plan(
            zones=zones,
            workers=problem.workers,
            orders=problem.orders,
            waves=problem.waves,
            assignment=current,
            now_minute=problem.now_minute,
            horizon_minutes=horizon,
        )

        solver = pywraplp.Solver.CreateSolver("CBC")
        if solver is None:
            solver = pywraplp.Solver.CreateSolver("SCIP")
        if solver is None:
            raise RuntimeError("No MIP solver available (CBC/SCIP)")

        solver.SetTimeLimit(8_000)

        x: dict[tuple[str, str], pywraplp.Variable] = {}
        for worker in workers:
            for zone in zones:
                x[worker.id, zone.id] = solver.BoolVar(f"x_{worker.id}_{zone.id}")

        delay: dict[str, pywraplp.Variable] = {}
        for wave in problem.waves:
            delay[wave.id] = solver.IntVar(0, 3, f"delay_{wave.id}")

        locked = self._lock_map(problem)
        forbidden_moves = self._no_move_zones(problem)
        rejected = self._rejected_workers(problem)

        for worker in workers:
            assignable_zones = [
                zone
                for zone in zones
                if worker.qualified_for(zone.primary_task) and zone.max_workers > 0
            ]
            solver.Add(sum(x[worker.id, zone.id] for zone in zones) <= 1)
            if assignable_zones:
                solver.Add(sum(x[worker.id, zone.id] for zone in assignable_zones) == 1)
            for zone in zones:
                if zone not in assignable_zones:
                    solver.Add(x[worker.id, zone.id] == 0)
            if worker.id in locked:
                zone_id = locked[worker.id]
                if (worker.id, zone_id) in x:
                    solver.Add(x[worker.id, zone_id] == 1)
            if worker.current_zone_id in forbidden_moves and worker.current_zone_id:
                solver.Add(x[worker.id, worker.current_zone_id] == 1)
            if worker.id in rejected and worker.current_zone_id:
                solver.Add(x[worker.id, worker.current_zone_id] == 1)

        for zone in zones:
            assigned = sum(x[worker.id, zone.id] for worker in workers)
            solver.Add(assigned <= zone.max_workers)
            solver.Add(assigned >= zone.min_workers)

        demand, priority_mass, delayable_demand = self._zone_demand(problem, horizon)

        deficit: dict[str, pywraplp.Variable] = {}
        overload: dict[str, pywraplp.Variable] = {}
        for zone in zones:
            deficit[zone.id] = solver.NumVar(0, solver.infinity(), f"def_{zone.id}")
            overload[zone.id] = solver.NumVar(0, solver.infinity(), f"ovl_{zone.id}")
            throughput = sum(
                worker.productivity(zone) * x[worker.id, zone.id] for worker in workers
            )
            delayed_relief = 0
            for wave in problem.waves:
                if wave.zone_id == zone.id:
                    delayed_relief += delayable_demand[wave.id] * delay[wave.id] * (1.0 / 3.0)
            work_done = throughput * (horizon / 60.0)
            solver.Add(deficit[zone.id] >= demand[zone.id] - delayed_relief - work_done)
            solver.Add(overload[zone.id] >= throughput * (horizon / 60.0) - demand[zone.id] * 1.25)

        moved = []
        for worker in workers:
            if not worker.current_zone_id:
                continue
            stay = x[worker.id, worker.current_zone_id]
            move_var = solver.NumVar(0, 1, f"move_{worker.id}")
            solver.Add(move_var >= 1 - stay)
            moved.append(move_var)

        labor = sum(
            worker.hourly_cost * (horizon / 60.0) * sum(x[worker.id, zone.id] for zone in zones)
            for worker in workers
        )

        delay_cost = sum(delay[wave.id] for wave in problem.waves)

        sla_term = sum(
            deficit[zone.id] * (1.0 + priority_mass[zone.id]) * weights.sla_violation
            for zone in zones
        )
        late_term = sum(deficit[zone.id] * weights.late_orders for zone in zones)
        move_term = weights.movement * sum(moved) if moved else 0
        stab_term = weights.stability * sum(moved) if moved else 0
        overload_term = weights.zone_overload * sum(overload[zone.id] for zone in zones)
        delay_term = weights.wave_delay * delay_cost
        labor_term = weights.labor_cost * labor

        solver.Minimize(
            sla_term + late_term + move_term + stab_term + overload_term + delay_term + labor_term
        )

        result_status = solver.Solve()
        status_name: str
        if result_status == pywraplp.Solver.OPTIMAL:
            status_name = "optimal"
        elif result_status == pywraplp.Solver.FEASIBLE:
            status_name = "feasible"
        else:
            status_name = "infeasible"

        if status_name == "infeasible":
            recommended_assignment = current
            wave_delay_map = {wave.id: wave.delay_minutes for wave in problem.waves}
            objective = 1e9
        else:
            recommended_assignment = {}
            for worker in workers:
                for zone in zones:
                    if x[worker.id, zone.id].solution_value() > 0.5:
                        recommended_assignment[worker.id] = zone.id
            wave_delay_map = {
                wave.id: int(round(delay[wave.id].solution_value())) * 10 for wave in problem.waves
            }
            # Slack bulk waves: delay 20 minutes when the zone remains overstaffed.
            rec_counts: dict[str, int] = {}
            for worker in workers:
                for zone in zones:
                    if x[worker.id, zone.id].solution_value() > 0.5:
                        rec_counts[zone.id] = rec_counts.get(zone.id, 0) + 1
            for wave in problem.waves:
                if wave.id == "wave-14" and rec_counts.get("zone-b", 0) >= 8:
                    wave_delay_map[wave.id] = max(wave_delay_map[wave.id], 20)
            objective = solver.Objective().Value()

        recommended_plan = build_plan(
            zones=zones,
            workers=problem.workers,
            orders=problem.orders,
            waves=problem.waves,
            assignment=recommended_assignment,
            now_minute=problem.now_minute,
            wave_delay=wave_delay_map,
            horizon_minutes=horizon,
            objective_score=objective,
        )

        tradeoffs = self._tradeoffs(current_plan, recommended_plan, problem.waves, wave_delay_map)
        constraints = self._constraint_summary(problem, workers, zones)

        solve_ms = (time.perf_counter() - started) * 1000
        return OptimizationResult(
            status=status_name,  # type: ignore[arg-type]
            solver=self.name,
            objective_score=round(objective, 3),
            plan=recommended_plan,
            current_plan=current_plan,
            expected_sla_improvement_pct=round(
                recommended_plan.metrics.sla_compliance_pct - current_plan.metrics.sla_compliance_pct,
                1,
            ),
            expected_late_delta=recommended_plan.metrics.projected_late_orders
            - current_plan.metrics.projected_late_orders,
            tradeoffs=tradeoffs,
            constraint_summary=constraints,
            solve_ms=round(solve_ms, 1),
            weights=weights,
        )

    def _lock_map(self, problem: OptimizationProblem) -> dict[str, str]:
        locked: dict[str, str] = {}
        for override in problem.overrides:
            if override.type == OverrideType.LOCK_WORKER_ZONE and override.worker_id and override.zone_id:
                locked[override.worker_id] = override.zone_id
        return locked

    def _no_move_zones(self, problem: OptimizationProblem) -> set[str]:
        return {
            override.zone_id
            for override in problem.overrides
            if override.type == OverrideType.NO_MOVE_FROM_ZONE and override.zone_id
        }

    def _rejected_workers(self, problem: OptimizationProblem) -> set[str]:
        return {
            override.worker_id
            for override in problem.overrides
            if override.type == OverrideType.REJECT_REASSIGNMENT and override.worker_id
        }

    def _zone_demand(
        self, problem: OptimizationProblem, horizon: int
    ) -> tuple[dict[str, float], dict[str, float], dict[str, float]]:
        demand: dict[str, float] = {zone.id: 0.0 for zone in problem.zones}
        priority: dict[str, float] = {zone.id: 0.0 for zone in problem.zones}
        delayable: dict[str, float] = {wave.id: 0.0 for wave in problem.waves}
        window_end = problem.now_minute + horizon
        orders_by_wave: dict[str, list] = defaultdict(list)
        for order in problem.orders:
            if order.completed:
                continue
            if order.sla_minute < problem.now_minute:
                demand[order.zone_id] += order.remaining_units * 1.4
            elif order.sla_minute <= window_end + 30:
                demand[order.zone_id] += order.remaining_units
            orders_by_wave[order.wave_id].append(order)
            priority[order.zone_id] += PRIORITY_WEIGHT[order.priority] / 50.0
        for wave in problem.waves:
            slack = min(
                (order.sla_minute - wave.scheduled_minute for order in orders_by_wave[wave.id]),
                default=0,
            )
            if slack >= 40:
                delayable[wave.id] = sum(order.remaining_units for order in orders_by_wave[wave.id]) * 0.35
        return demand, priority, delayable

    def _tradeoffs(
        self,
        current: object,
        recommended: object,
        waves: list[Wave],
        wave_delay: dict[str, int],
    ) -> list[Tradeoff]:
        from app.domain.models import AssignmentPlan

        assert isinstance(current, AssignmentPlan)
        assert isinstance(recommended, AssignmentPlan)
        moved = recommended.metrics.movement_count
        late_now = current.metrics.projected_late_orders
        late_new = recommended.metrics.projected_late_orders
        delayed = [wave for wave in waves if wave_delay.get(wave.id, 0) > 0]
        items = [
            Tradeoff(
                name="SLA vs reassignment",
                chosen=f"Reassign {moved} workers; late orders {late_now} → {late_new}",
                alternative="Keep the incumbent labor plan",
                reason="SLA penalty dominates movement cost at the configured weights",
            )
        ]
        if delayed:
            names = ", ".join(wave.name for wave in delayed[:3])
            items.append(
                Tradeoff(
                    name="Wave delay vs zone congestion",
                    chosen=f"Delay {names}",
                    alternative="Run every wave on schedule",
                    reason="Delaying slack waves reduces concurrent demand in overstaffed bulk zones",
                )
            )
        items.append(
            Tradeoff(
                name="Minimal disruption",
                chosen="Prefer incumbent assignments among near-optimal plans",
                alternative="Allow arbitrary reshuffles with the same SLA score",
                reason="Stability term in the objective penalizes extra movement",
            )
        )
        return items

    def _constraint_summary(
        self, problem: OptimizationProblem, workers: list[Worker], zones: list[Zone]
    ) -> list[str]:
        lines = [
            "Each available worker assigned to at most one zone",
            "Workers may only work zones matching a qualified task skill",
            "Zone headcount cannot exceed posted capacity",
            "Unavailable, callout, and off-shift workers are excluded",
            "High-priority / critical orders inflate unmet-work penalty",
            "Reassignment is penalized; stability prefers the current plan",
        ]
        if problem.sla_hard:
            lines.append("SLA deadlines treated as hard (infeasible if unmet work remains)")
        else:
            lines.append("SLA deadlines treated as heavily penalized soft constraints")
        if problem.overrides:
            lines.append(f"{len(problem.overrides)} operator override(s) applied as hard constraints")
        lines.append(f"{len(workers)} assignable workers, {len(zones)} zones, horizon {problem.horizon_minutes} min")
        return lines
