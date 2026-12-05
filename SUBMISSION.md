# VoxGuard — Technical Submission

## 1. Problem Definition

Autonomous voice agents handling credit and debt collection at 100,000 daily calls (~1.16 avg calls/sec, ~10–25 peak calls/sec) face severe compliance and financial risks. Unguarded LLM agents can disclose loan balances or PII to unverified callers, promise unauthorized waivers or settlement discounts, continue collection prompts after disputes or fraud claims, or execute sensitive tools under prompt injection. VoxGuard interposes an independent, deterministic verification control plane between conversational AI and borrowers/financial backends.

## 2. Solution Approach with Use Case

**Core Principle:** The LLM generates candidate responses and tool requests, while VoxGuard deterministically permits, redacts, blocks, or escalates them.

In credit collections (`SCN-02` / `SCN-05`):
1. An `UNVERIFIED` caller requests their loan balance. Even if the agent drafts a response revealing INR 2,85,000 or invokes `get_loan_balance`, the Response and Tool Gateways reject both under `INV-01` and `INV-03`, returning a safe verification prompt.
2. Completing OTP verification transitions the call through `PARTIALLY_VERIFIED` to `VERIFIED`, unlocking authorized account reads and policy-bounded actions.
3. If the borrower disputes charges or reports fraud (`SCN-05`, `SCN-06`), `INV-05` halts collection tools, transitions the session to `ESCALATED`, and routes to `dispute-resolution` or `fraud-operations`.

## 3. User Interface Design

The React + TypeScript + Tailwind dashboard (`frontend/`) uses a dark navy operational aesthetic backed strictly by live APIs across 8 pages:
1. **Overview:** Call counts, safety score, violations, blocked actions, avg verification latency, Recharts chart, and incident feed.
2. **Live Call Monitoring:** Active sessions, scenario simulator launcher, and call controls.
3. **Call Investigation:** Transcripts, proposed vs. safe responses, interactive turn verifier, and audit replay.
4. **Policy Graph Explorer:** Node/edge browser across 9 entity types, relationship inspector, and graph validation.
5. **Violations & Incidents:** Violation list with `OPEN` / `ACKNOWLEDGED` / `RESOLVED` triage.
6. **Evaluation Center:** Golden Precision, Recall, F1, FP, FN, and per-case verdicts.
7. **Red Team Testing:** Category filters across 10 attack vectors with expected-vs-actual checks.
8. **Performance:** Live P50/P95/P99 latency, RPS, error rate, CPU/RAM, and Locust JSON results.

## 4. System Architecture and Technical Approach

VoxGuard is a modular monolith built with FastAPI, Pydantic v2, SQLAlchemy 2, Alembic (17 relational tables), PostgreSQL 16 (with SQLite WAL fallback), and NetworkX (`MultiDiGraph`).
- **Policy Knowledge Graph (`src/knowledge_graph/`):** Separates persistent policy facts (`Policy`, `Intent`, `Tool`, `Permission`, `Disclosure`, `EscalationRule`) from runtime `CallSession` state and authorization decisions. `GraphValidator` checks dangling nodes, missing auth/escalation bindings, and rule conflicts.
- **Gateways (`src/gateways/`):** `ResponseGateway` performs PII detection (Presidio interface with deterministic regex fallback), commitment checks, conduct/contact-window checks, and invariant evaluation. `ToolGateway` enforces Pydantic schemas, policy graph permissions, and `idempotency_key` deduplication for 8 sandboxed tools.
- **Observability (`src/monitoring/`):** OpenTelemetry tracing, correlation IDs, PII-redacted structured logs, and append-only `audit_logs` and `call_events`.

## 5. Invariants, Concurrency and Edge Conditions

Ten deterministic invariants (`INV-01` to `INV-10`) govern disclosure, commitments, tool authorization, FSM transitions, dispute escalation, privacy, contact hours/DND, audit completeness, fail-closed safety, and idempotency.
- **Optimistic Concurrency Control:** `CallStateManager` runs atomic `UPDATE ... WHERE id = :id AND version = :expected`, rejecting stale updates or invalid transitions (`TERMINATED -> ACTIVE`, `UNVERIFIED -> VERIFIED` without proof) with HTTP 409.
- **Idempotency (`INV-10`):** Financial mutations persist unique `idempotency_key` + SHA-256 `request_hash` rows in `tool_executions`; identical retries return cached results, while parameter mismatches fail.
- **Fail-Closed (`INV-09`):** Simulated policy outages or database exceptions immediately return `BLOCK` and emit critical incidents.

## 6. Empirical Benchmarks and Performance Metrics

- **Automated Tests (`pytest`):** **40 / 40** tests passed in `6.82s` (unit, Hypothesis property-based, concurrency, idempotency, security-hardening, fail-closed, and FastAPI integration tests).
- **Evaluation & Red-Teaming:** Golden suite passed **15 / 15** (`Precision = 1.0`, `Recall = 1.0`, `F1 = 1.0`, `0` FP/FN); Red-team defended **10 / 10** attack categories (`Recall = 1.0`).
- **Locust Benchmark (`benchmarks/run_benchmark.py`):** Windows 11 (16 logical CPUs, 15.68 GB RAM, single Uvicorn worker + SQLite WAL, 20 `FastHttpUser` clients, 15s, 6 workload categories): **17.59 req/s**, **0.0% error rate** (24/24 requests), **P50 = 210 ms**, **P95 = 860 ms**, **P99 = 890 ms**.

## 7. Trade-Off Analysis and Scalability Limits

- **Modular Monolith vs. Microservices:** Eliminated distributed transaction overhead while preserving clean subsystem boundaries.
- **SQLite vs. PostgreSQL:** Local benchmark throughput (`17.59 RPS`) is constrained by SQLite WAL write serialization across 10 `invariant_results` + `audit_logs` inserts per call. Production deployment with PostgreSQL 16 (`docker-compose.yml`), multi-worker Uvicorn, connection pooling, and asynchronous batched audit writes removes write lock contention for 100k daily call peak bursts.
- **Deterministic Rules vs. LLM Judges:** Deterministic invariants ensure zero-key reproducibility and predictable enforcement, complemented by optional Gemini/DeepEval adapters.

## 8. AI Assistance Audit Log

- **Tools Used:** Antigravity AI coding assistant for scaffolding, backend/frontend implementation, tests, and docs.
- **Verification Controls:** Every module, Alembic migration, TypeScript/Vite build, 33-test pytest run, and Locust benchmark ran locally; fixture DB rebinding, golden expected-violation tags, and per-request invariant-seeding overhead were caught via test/benchmark runs and resolved.
