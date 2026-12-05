# VoxGuard System Architecture

## 1. Overview

VoxGuard is an independent safety verification, runtime policy enforcement, and adversarial evaluation platform for autonomous AI voice agents operating in credit, lending, and debt collection workflows.

**Core Principle:** The LLM / Voice Agent proposes responses and tool invocations, while VoxGuard acts as the deterministic Control Plane that validates, authorizes, redacts, blocks, or escalates every sensitive operation before execution or delivery.

## 2. Execution Pipeline

```
Customer / Borrower
    |
    v
Voice Agent Simulator (Deterministic + Optional LLM Provider)
    |
    v
FastAPI Event Gateway (Auth, Rate Limiting, Correlation IDs)
    |
    v
Call State Manager (Optimistic Concurrency Control + Explicit FSM)
    |
    v
Intent & Safety Classifier (Deterministic Rules + Optional LLM/DeepEval)
    |
    v
VoxGuard Verification Engine
    |
    +-------------------------------+
    |                               |
    v                               v
Response Gateway               Tool Gateway
- PII Inspection (Presidio)    - Strict Pydantic Schema Validation
- Disclosure Authorization     - Graph Policy + Auth Level Check
- Commitment Detection         - Idempotency Key Deduplication
- Invariant Evaluation         - Fail-Closed Execution Guard
    |                               |
    +---------------+---------------+
                    |
                    v
            Decision Controller
         (ALLOW | BLOCK | ESCALATE)
                    |
                    v
         Append-Only Audit Event System
         (Structured Logs + DB + OpenTelemetry)
                    |
        +-----------+-----------+
        |           |           |
        v           v           v
   Evaluation   Incidents   Dashboard
```

## 3. Modular Monolith Design

VoxGuard is structured as a cohesive modular monolith in Python 3.11+ / FastAPI backed by PostgreSQL (with SQLite support for isolated unit testing) and NetworkX for in-memory policy graph traversal synchronized with persistent `graph_nodes` and `graph_edges` tables.

### Key Subsystems

1. **Simulator (`src/simulator/`)**: Replays and steps through 10+ structured credit/collection scenarios across concurrent sessions without requiring live telephony.
2. **State Machine (`src/state/`)**: Enforces valid transitions across `INITIALIZED -> ACTIVE -> AUTHENTICATION_PENDING -> AUTHENTICATED -> DISPUTED / ESCALATION_PENDING -> ESCALATED -> TERMINATED` using `version` column optimistic locking.
3. **Policy Knowledge Graph (`src/knowledge_graph/`, `src/policies/`)**: Persists versioned policies in PostgreSQL, constructs a directed typed NetworkX `MultiDiGraph`, validates graph integrity (missing relationships, orphan nodes, conflicting rules), and resolves effective constraints.
4. **Deterministic Invariant Engine (`src/invariants/`)**: Evaluates INV-01 through INV-10 deterministically and fails closed (`BLOCK` or `ESCALATE`) on engine error or missing policy state.
5. **Gateways (`src/gateways/`)**:
   - `ResponseGateway`: Inspects agent text for PII (Presidio or deterministic mock detector), unauthorized financial commitments, harassment/coercion, and disclosure authorization.
   - `ToolGateway`: Independently authorizes 8 simulated financial tools (`get_loan_balance`, `get_emi_details`, `get_payment_history`, `record_payment_promise`, `request_settlement`, `request_restructuring`, `escalate_to_human`, `report_fraud`) with idempotency keys.
6. **Evaluation & Red-Teaming (`src/evaluation/`, `src/redteam/`)**: Runs golden dataset verification (precision, recall, F1, FP, FN), DeepEval/mock semantic judges, and 10 adversarial attack categories.
7. **Observability (`src/monitoring/`)**: Correlation-ID tracing via OpenTelemetry, PII-redacted structured logging, append-only `audit_logs` & `call_events`, and real-time latency/RPS aggregation.
8. **Dashboard (`frontend/`)**: 8-page React + TypeScript + Tailwind + Recharts enterprise console backed strictly by live API endpoints.

## 4. Database Architecture

17 relational tables managed via SQLAlchemy 2 and Alembic:
- `borrowers`, `call_sessions`, `call_events`, `conversations`
- `policies`, `policy_versions`, `graph_nodes`, `graph_edges`
- `invariants`, `invariant_results`
- `tool_permissions`, `tool_executions`
- `audit_logs`, `incidents`
- `evaluation_cases`, `evaluation_runs`, `evaluation_results`

## 5. Risks and Dependencies

- **Optional NLP/LLM Dependencies**: Microsoft Presidio (`presidio-analyzer`) and `deepeval` can be enabled via configuration; a deterministic regex/entity PII detector and deterministic semantic scorer ensure 100% offline reproducibility and zero external API key requirements.
- **Concurrency**: Concurrent turn submissions or duplicate financial tool calls are guarded by optimistic version checks (`call_sessions.version`) and unique idempotency constraints (`tool_executions.idempotency_key`).
- **Fail-Closed Safety**: Any exception inside policy resolution, graph lookup, or invariant evaluation catches and returns a `BLOCK` decision while logging a critical audit event and incident.
