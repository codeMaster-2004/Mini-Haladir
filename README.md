# Mini Haladir

**Operational Decision Intelligence for Warehouses**

An independent technical demonstration. It is not affiliated with, endorsed by, or derived from any commercial logistics product. The goal is to show a category of system that commercial operations platforms only hint at: unifying fragmented operational data, detecting disruption, formulating a real constrained optimization problem, recommending an action, explaining that action, and learning from human overrides.

---

## The problem

Warehouse operations generate data across disconnected systems — WMS, labor management, planning, and event streams. Dashboards display that data. They do not decide.

When volume spikes and three pickers call out, the question is not “what do the charts say?” It is:

**What should operations do now?**

Mini Haladir answers with a concrete, constraint-backed plan such as:

> Move 4 cross-trained pickers from Zone B to Zone D, move 1 specialist from Zone A, delay Wave 14 by 20 minutes, and keep high-SLA work first. Projected late orders fall from ~148 to 21.

An LLM never generates that plan. OR-Tools does. The language model (or a deterministic explainer if no API key is present) only translates the solver result into an auditable narrative.

---

## Architecture

```
┌─────────────┐  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐
│     WMS     │  │    Labor    │  │  Planning   │  │ Event stream│
└──────┬──────┘  └──────┬──────┘  └──────┬──────┘  └──────┬──────┘
       └─────────────┬──────────────┴──────────────┘
                     ▼
              Ingestion layer
                     ▼
        Canonical operational model
         (zones, workers, waves,
          orders, constraints, graph)
                     ▼
           OptimizationEngine
           (ORToolsOptimizationEngine)
                     ▼
          Decision recommendation
                     ▼
             Human override ──► re-solve
                     ▼
              Decision record
                     ▼
         Feedback / learned rules
```

```
Mini-Haladir/
├── backend/          FastAPI, OR-Tools, SQLAlchemy
│   ├── app/domain/
│   ├── app/application/
│   ├── app/infrastructure/
│   └── app/api/
├── frontend/         Next.js, React Flow, Recharts, TanStack Query
├── docker-compose.yml
└── docs/ARCHITECTURE.md
```

---

## Data flow

```
Source Systems
    ↓
Ingestion Layer
    ↓
Canonical Operational Model
    ↓
Optimization Engine
    ↓
Decision Recommendation
    ↓
Human Override
    ↓
Feedback Loop
```

---

## How to run locally

### Option A — Docker Compose

```bash
cp .env.example .env
docker compose up --build
```

- UI: http://localhost:3000
- API: http://localhost:8000
- OpenAPI: http://localhost:8000/docs

PostgreSQL is required in this mode. The backend writes decision history and learned-rule status there.

### Option B — native (SQLite + Next.js)

**Backend**

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
uvicorn app.main:app --reload --port 8000
```

**Frontend**

```bash
cd frontend
cp .env.example .env.local
npm install
npm run dev
```

Optional: set `OPENAI_API_KEY` to have the explainer call an LLM. Without it, a deterministic explainer is used and the product is fully functional.

**Tests**

```bash
cd backend
source .venv/bin/activate
pytest
```

---

## Demo scenario walkthrough

1. Open the Operations dashboard. The Chicago Fulfillment Center is healthy: SLA 100%, incumbent staffing A8 / B12 / C6 / D8.
2. Click **Afternoon volume spike**.
3. The system injects 28% more volume than forecast and three Zone D picker callouts.
4. Operational health degrades. Projected late orders rise to ~148. Status becomes **Disruption detected**.
5. Click **Generate new plan**. Watch the stages: analyzing graph → constraints → feasible plans → objective → decision ready.
6. Open **Decision Center**. Compare current vs recommended staffing (A7 / B8 / C6 / D10). Late orders ~148 → 21.
7. Expand **Why did the system decide this?** The audit lists inputs, constraints, objective weights, and tradeoffs.
8. Click **Do not move Zone B**. The override is added as a hard constraint and the solver re-runs. Late orders increase; the UI explains the cost of your constraint.
9. **Accept decision**. The assignment is applied, a decision record is stored, and a simulated actual outcome is generated.
10. Open **Decision History** and **Feedback Loop**. Accept or reject the proposed learned constraint about protecting Zone B in the afternoon.

---

## Optimization formulation

**Variables**

- \(x_{w,z} \in \{0,1\}\) assign worker \(w\) to zone \(z\)
- \(d_v \in \{0,1,2,3\}\) delay wave \(v\) in 10-minute buckets

**Constraints**

1. A worker occupies at most one zone.
2. Skill qualification is required.
3. Zone headcount ≤ capacity (and ≥ minimum).
4. Unavailable, callout, and off-shift workers are excluded.
5. High-priority orders inflate the unmet-work penalty.
6. Operator overrides (lock, no-move, reject reassignment) are hard constraints.
7. SLA deadlines are soft with a heavy penalty (hard mode is available).
8. Reassignment is penalized.
9. A stability term prefers the incumbent plan among near-equivalent solutions.

**Objective (weights configurable)**

```
minimize  ω_sla · unmet SLA-weighted work
        + ω_late · unmet work
        + ω_move · worker moves
        + ω_labor · labor cost
        + ω_overload · zone overload
        + ω_delay · wave delay
        + ω_stab · extra disruption
```

After CBC returns a feasible assignment, an **exact discrete projector** computes late orders, SLA %, utilization, and cost. Those KPIs are not hardcoded in the UI.

`OptimizationEngine.solve(problem) -> OptimizationResult` is the extension point. `ORToolsOptimizationEngine` is the current implementation.

---

## Tradeoffs and future work

- The MIP uses a linear unmet-work surrogate; late-order counts come from the projector. A column-generation or CP-SAT model over individual orders would close that gap.
- The feedback loop is a documented heuristic (`HeuristicRuleLearner`). A contextual bandit or inverse optimization layer could replace it without changing the UI.
- Pack is modeled as its own zone rather than a second step on every order.
- Auth is intentionally a single-operator mock.
- Multi-warehouse, rolling-horizon, and live WMS connectors are the natural next product steps.

This repository exists to demonstrate the *shape* of AI-assisted operational decision-making: unify, detect, optimize, explain, override, learn.
