# Mini Haladir — Architecture

Independent technical demonstration. Not affiliated with any commercial logistics platform.

## Repository

```
Mini-Haladir/
├── backend/                 FastAPI + OR-Tools
│   ├── app/
│   │   ├── domain/          Canonical operational model
│   │   ├── application/     Use-cases (simulate, optimize, override, learn)
│   │   ├── infrastructure/  Sources, solver, DB, explainers
│   │   └── api/             HTTP contracts
│   └── tests/
├── frontend/                Next.js + React Flow + Recharts
├── docker-compose.yml
└── README.md
```

## Domain model

| Entity | Role |
|---|---|
| Warehouse | Site (Chicago Fulfillment Center) |
| Zone | Physical work area with capacity and primary task |
| Worker | Person with skills, shift window, availability, current zone |
| Skill / TaskType | pick, bulk_pick, hivel_pick, pack |
| Shift | Start/end, remaining minutes |
| Order | Priority, SLA, remaining work, zone, wave |
| Wave | Scheduled batch of orders processed in a zone |
| Constraint | Capacity, skill, exclusivity, SLA, lock, no-move |
| Disruption | Volume spike, callout, zone closure, priority change |
| AssignmentPlan | Worker → zone mapping + wave delays/priorities |
| Decision | Optimizer result + overrides + expected/actual outcome |
| LearnedRule | Heuristic candidate constraint from operator behavior |

## Optimization formulation

**Decision variables**

- \(x_{w,z} \in \{0,1\}\): assign worker \(w\) to zone \(z\)
- \(d_v \in \{0,1,2,3\}\): delay wave \(v\) in 10-minute buckets

**Constraints**

1. \(\sum_z x_{w,z} \le 1\); \(= 1\) if the worker is available
2. \(x_{w,z} = 0\) if \(w\) lacks the zone's required skill
3. \(\sum_w x_{w,z} \le \mathrm{cap}_z\)
4. Unavailable / off-shift workers cannot be assigned
5. Override locks: \(x_{w,z^*} = 1\)
6. No-move overrides: \(x_{w,z_{\text{current}}} = 1\)
7. Wave delay cannot exceed remaining SLA slack

**Throughput**

\[
T_z = \sum_w p_{w,z}\, x_{w,z}
\]

Demand \(D_z\) is remaining work in the zone, reduced when a wave is delayed out of the current window.

**Late-order projection (used for KPIs, not faked)**

Orders in a zone are processed in (priority, SLA) order at rate \(T_z\). Order \(i\) with unit work completes at

\[
t_i = W_{\le i} / T_z
\]

and is late if \(t_i\) exceeds remaining minutes until SLA.

The MIP minimizes a linear surrogate of that projection:

\[
\min\ \omega_{\text{sla}}\sum_z \pi_z\,\delta_z
   + \omega_{\text{move}}\sum_w m_w
   + \omega_{\text{labor}} L
   + \omega_{\text{overload}}\sum_z o_z
   + \omega_{\text{delay}}\sum_v d_v
   + \omega_{\text{stab}}\sum_w m_w
\]

where \(\delta_z \ge D_z - T_z \cdot H\) is unmet work, \(m_w\) is a reassignment, and \(\omega_{\text{stab}}\) prefers the incumbent plan among near-equivalent solutions.

After the solver returns \(x, d\), the **exact projector** computes late orders, SLA %, labor cost, and movement.

## Decision vs explanation

```
Source systems → ingestion → canonical model
        → OptimizationEngine.solve(problem)
        → OptimizationResult
        → Explainer (deterministic or LLM)  # never generates the plan
        → operator override → re-solve
        → persist decision → simulated actuals → feedback heuristics
```
