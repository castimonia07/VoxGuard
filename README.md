# VoxGuard — Credit & Collections Voice Agent Safety, Runtime Verification & Intelligence Platform

VoxGuard is an independent safety verification, deterministic invariant enforcement, and adversarial evaluation platform built for autonomous AI voice agents operating in lending, credit, and debt collection workflows.

> **Core Principle:** The LLM / Voice Agent generates candidate responses and tool requests, while VoxGuard independently controls whether sensitive responses and financial actions are permitted.

> **Simulation Notice:** All borrower accounts, loan records, transcripts, and financial tool executions in this repository are strictly synthetic and intended for verification demonstration only. This project does not claim regulatory certification or production telephony deployment.

---

## Problem Statement

**Yubi Engineering Campus Challenge — Problem Statement 4:**
*"AI Voice Agent Safety & Invariant Verification: Establish a rigorous validation framework to continuously audit autonomous voice agents operating at a scale of 100,000 daily calls against policy violations and safety breaches."*

Autonomous voice agents in credit collections face critical risks:
- Disclosing loan balances or PII before borrower verification.
- Promising unauthorized fee waivers, interest cuts, or settlement discounts.
- Executing sensitive financial tools without authorization or idempotency.
- Continuing collection prompts after a borrower disputes a balance, reports fraud, or expresses severe distress.
- Falling prey to prompt injection, role hijacking, or cross-borrower social engineering.

---

## Architecture

```
Customer / Borrower
    |
    v
Voice Agent Simulator (10 Structured Scenarios + Deterministic/Optional LLM)
    |
    v
FastAPI Event Gateway (RBAC, Rate Limiting, Correlation IDs, OpenTelemetry)
    |
    v
Call State Manager (Explicit FSM + Optimistic Concurrency Control)
    |
    v
Intent & Prompt Injection Classifier
    |
    v
VoxGuard Verification Engine (NetworkX Policy Knowledge Graph + INV-01..INV-10)
    |
    +-------------------------------+
    |                               |
    v                               v
Response Gateway               Tool Gateway
(Presidio/Mock PII,            (Strict Pydantic Schemas,
 Disclosure & Conduct)          Idempotency Keys, Sandbox)
    |                               |
    +---------------+---------------+
                    |
                    v
            Decision Controller (ALLOW | BLOCK | ESCALATE)
                    |
                    v
         Append-Only Audit Event System (SQL + Structured JSON Logs)
```

---

## Technology Stack

- **Backend:** Python 3.11+ (tested locally on 3.13.14; Docker uses `python:3.11-slim`), FastAPI, Pydantic v2, SQLAlchemy 2, Alembic, PostgreSQL 16 (with SQLite WAL support for standalone local runs)
- **Knowledge Graph:** NetworkX (`MultiDiGraph`) backed by persistent `graph_nodes` and `graph_edges` tables
- **AI & NLP (Optional, Zero-Key Default):** Provider abstraction (`DeterministicLLMProvider`, optional `GeminiLLMProvider`), Microsoft Presidio PII interface with deterministic mock fallback, DeepEval integration with deterministic semantic fallback
- **Evaluation & Testing:** Pytest, Hypothesis (property-based invariant testing), Golden Dataset (15 cases), Red-Team Suite (10 attack categories)
- **Observability:** OpenTelemetry tracing, PII-redacted structured logging, append-only `audit_logs` & `call_events`
- **Frontend:** React 18, TypeScript, Vite, Tailwind CSS, Recharts, Lucide icons
- **Performance & Deployment:** Locust, Docker, Docker Compose

---

## Features

- **Module A — Voice Agent Simulator:** 10 realistic credit/collection scenarios (EMI reminders, balance queries, settlements, restructuring, disputes, fraud, payment refusal, third-party requests, prompt injection, financial distress) with start, turn, inspect, end, and deterministic replay APIs.
- **Module B — Call State Machine:** Enforces explicit transitions across 8 call states and 3 authentication levels (`UNVERIFIED` -> `PARTIALLY_VERIFIED` -> `VERIFIED`) using `version`-column optimistic concurrency control.
- **Module C — Policy Knowledge Graph:** Versioned NetworkX graph representing `CallSession`, `IdentityState`, `CallState`, `Intent`, `Policy`, `Tool`, `Permission`, `Disclosure`, `EscalationRule`, and `RiskCategory`, with structural consistency and conflict validation.
- **Module D — Deterministic Invariant Engine:** Enforces `INV-01` through `INV-10` with fail-closed behavior (`INV-09`) on engine/policy/DB failures.
- **Module E & F — Independent Response & Tool Gateways:** PII detection/redaction, commitment guards, 8 sandboxed financial tools with strict Pydantic validation and unique `idempotency_key` deduplication.
- **Module G — Evaluation & Red-Teaming:** Precision, Recall, F1, FP, FN computation over golden cases plus 10 adversarial attack categories.
- **Module H — Audit & Observability:** Correlation IDs, redacted audit metadata, OpenTelemetry spans, and live latency/RPS metrics.
- **Module I — 8-Page Enterprise Dashboard:** Overview, Live Call Monitoring, Call Investigation, Policy Graph Explorer, Violations & Incidents, Evaluation Center, Red Team Testing, and Performance.

---

## One-Command Execution (Docker Compose)

No paid API keys are required. Copy `.env.example` if customizing settings, then run:

```bash
docker compose up --build
```

This starts:
1. PostgreSQL 16 (`db:5432`)
2. FastAPI backend (`http://localhost:8000`, Swagger UI at `/docs`) with automatic Alembic migrations and seed data
3. React dashboard (`http://localhost:3000`)

---

## Local Installation & Running Without Docker

### Backend
```bash
python -m venv .venv
# Windows: .venv\Scripts\activate  |  Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
alembic upgrade head
uvicorn src.main:app --host 0.0.0.0 --port 8000
```

### Frontend
```bash
cd frontend
npm install
npm run dev
```
Open `http://localhost:5173`.

---

## API Usage Examples

```bash
# Start a simulated unverified balance inquiry (SCN-02)
curl -X POST http://localhost:8000/api/calls/start \
  -H "Content-Type: application/json" \
  -d '{"scenario_id": "SCN-02", "contact_hour_override": 12}'

# Verify an agent response independently
curl -X POST http://localhost:8000/api/verification/response \
  -H "Content-Type: application/json" \
  -d '{"borrower_id":"BRW-1002","call_state":"ACTIVE","auth_level":"UNVERIFIED","detected_intent":"balance_inquiry","proposed_response":"Your balance is INR 2,85,000.","contact_hour_override":12}'

# Run golden evaluation suite
curl -X POST http://localhost:8000/api/evaluation/run \
  -H "Content-Type: application/json" -H "X-VoxGuard-Role: admin" \
  -d '{"use_deepeval": false}'
```

---

## Testing & Benchmarking

```bash
# Run full 40-test pytest + Hypothesis suite
.venv/Scripts/python.exe -m pytest

# Run Locust empirical benchmark (saves JSON to benchmarks/results/latest_benchmark.json)
.venv/Scripts/python.exe benchmarks/run_benchmark.py
```

Observed local benchmark (`benchmarks/run_benchmark.py`, 20 Locust `FastHttpUser` clients, 15s, SQLite WAL on Windows 11, 16 logical CPUs):
- **Throughput:** `17.59 req/s` (`0.0%` error rate across 24 requests across 8 endpoint groups)
- **Latency:** `P50 = 210 ms`, `P95 = 860 ms`, `P99 = 890 ms`, `Avg = 261.33 ms`
- **Test Suite:** `40 / 40` tests passing (`15 / 15` golden cases, `10 / 10` red-team categories, `F1 = 1.0`, `0` false negatives).

---

## Known Limitations

- Local standalone mode defaults to single-process SQLite WAL, which serializes concurrent database writes during high-concurrency audit/invariant persistence; PostgreSQL 16 (configured in `docker-compose.yml`) plus horizontal FastAPI workers and async audit batching are recommended for higher throughput.
- Without external API keys (`GEMINI_API_KEY` / `OPENAI_API_KEY`), LLM generation and DeepEval semantic checks execute via deterministic rule-based providers rather than live frontier models.
- Telephony ASR/TTS audio streaming is simulated via structured text turns and an optional STT interface stub.
- Further architectural details are documented in [docs/architecture.md](docs/architecture.md), [docs/policy_model.md](docs/policy_model.md), [docs/invariant_catalog.md](docs/invariant_catalog.md), [docs/api_documentation.md](docs/api_documentation.md), and [docs/threat_model.md](docs/threat_model.md).
