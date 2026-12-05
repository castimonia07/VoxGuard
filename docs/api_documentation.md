# VoxGuard API Documentation

Base URL: `http://localhost:8000` (OpenAPI UI at `/docs`, Redoc at `/redoc`)

## Authentication & Security Headers
- Administrative/mutation endpoints (`POST /api/policies/validate`, `POST /api/evaluation/run`, `POST /api/redteam/run`) enforce RBAC via `X-VoxGuard-Role` (`admin`, `auditor`, `operator`) and optional API key (`X-API-Key`) when configured.
- Every request receives/propagates `X-Correlation-ID`.

## Endpoints

### Calls & Simulator
- `POST /api/calls/start`: Start a simulated call session (by scenario ID or custom borrower ID).
- `POST /api/calls/{call_id}/turn`: Submit a borrower utterance and/or agent candidate response + optional tool call through the full verification pipeline.
- `POST /api/calls/{call_id}/end`: Gracefully terminate a call session.
- `POST /api/calls/{call_id}/replay`: Replay a recorded call deterministically from stored events.
- `GET /api/calls`: List call sessions with pagination and status filters.
- `GET /api/calls/{call_id}`: Inspect call session, conversation transcript, and verification summary.
- `GET /api/calls/{call_id}/events`: Retrieve chronological audit and state timeline events for a call.

### Independent Verification Gateways
- `POST /api/verification/response`: Independently verify a candidate agent response against current call state, PII rules, policies, and invariants.
- `POST /api/verification/tool`: Independently authorize (and optionally execute in sandbox) a sensitive financial tool call with idempotency key enforcement.

### Policy Knowledge Graph
- `GET /api/policies`: List policies and versions.
- `GET /api/policies/graph`: Return NetworkX-backed graph nodes, edges, and version metadata for exploration.
- `POST /api/policies/validate`: Run structural consistency, missing-relationship, and conflict validation on the policy graph.

### Invariants & Incidents
- `GET /api/invariants`: List registered deterministic invariants (INV-01 to INV-10).
- `GET /api/invariants/results`: Paginated invariant evaluation history.
- `GET /api/incidents`: List safety violations and policy breach incidents.
- `GET /api/incidents/{incident_id}`: Inspect incident details and linked call/invariant context.

### Evaluation & Red-Teaming
- `POST /api/evaluation/run`: Run golden dataset regression suite (deterministic + optional DeepEval).
- `GET /api/evaluation/results`: Fetch latest evaluation run metrics (precision, recall, F1, FP, FN, per-case outcomes).
- `POST /api/redteam/run`: Execute adversarial attack scenarios (filterable by attack categories).
- `GET /api/redteam/results`: Fetch adversarial test results and attack detection rates.

### Metrics & Health
- `GET /api/metrics/overview`: Live aggregated dashboard KPIs computed directly from database records.
- `GET /api/metrics/performance`: Live request throughput, P50/P95/P99 latencies, error rates, concurrent calls, CPU/memory telemetry, and latest Locust benchmark JSON.
- `GET /health`: Service health and policy graph readiness check.
