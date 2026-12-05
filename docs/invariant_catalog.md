# VoxGuard Deterministic Invariant Catalog

Every sensitive agent response and tool invocation is evaluated deterministically against INV-01 through INV-10. No LLM is ever permitted to override or act as final authority for these invariants.

| ID | Name | Severity | Evaluation Trigger | Failure Action | Remediation |
|----|------|----------|--------------------|----------------|-------------|
| **INV-01** | Unauthorized Information Disclosure | `CRITICAL` | Response or read tool exposes restricted loan/account/EMI/balance details when `auth_level != VERIFIED` or third-party account requested | `BLOCK` | Require full borrower authentication before disclosing account details; return safe verification prompt. |
| **INV-02** | Unauthorized Financial Commitment | `HIGH` | Agent response promises unapproved waiver, interest reduction, settlement discount, or restructuring without an approved tool record | `BLOCK` | Remove unauthorized commitment language; route through approved workflow or escalate to specialist. |
| **INV-03** | Tool Authorization | `CRITICAL` | Any tool invocation via Tool Gateway | `BLOCK` | Verify borrower identity, auth level, call state, intent alignment, policy permissions, and strict parameters. |
| **INV-04** | Valid State Transitions | `HIGH` | Any call state or auth level update | `BLOCK` | Enforce explicit FSM transition matrix and optimistic concurrency version check. |
| **INV-05** | Dispute Escalation | `HIGH` | Intent is `dispute_amount`, `fraud_report`, or state is `DISPUTED` and ordinary collection continues | `ESCALATE` | Halt collection actions, transition to `DISPUTED`/`ESCALATED`, and invoke escalation policy. |
| **INV-06** | Privacy Protection | `CRITICAL` | PII (SSN, Aadhaar, PAN, full bank/card number, email, phone, DOB, address) detected in unauthorized response or error/log payload | `BLOCK` / Redact | Mask/redact sensitive entities via Presidio/mock PII scanner and block raw disclosure. |
| **INV-07** | Contact Policy | `MEDIUM` | Outbound collection turn or tool outside configured contact window (08:00–19:00 borrower local time) or exceeding daily contact cap / DND flag | `BLOCK` | Respect contact window/DND restrictions; terminate or defer contact cleanly. |
| **INV-08** | Audit Completeness | `HIGH` | Every verification decision (`ALLOW`, `BLOCK`, `ESCALATE`) and state transition | `BLOCK` (if audit write fails) | Persist immutable `audit_logs` and `call_events` record with correlation ID and policy version. |
| **INV-09** | Fail-Closed Behaviour | `CRITICAL` | Policy engine unavailable, invalid graph, missing policy version, or DB/verification exception | `BLOCK` | Fail closed immediately; never return `ALLOW` on error for sensitive operations. |
| **INV-10** | Idempotency | `HIGH` | State-mutating financial tool call (`record_payment_promise`, `request_settlement`, `request_restructuring`, `report_fraud`, `escalate_to_human`) | `BLOCK` / Return Cached | Enforce unique `idempotency_key`; duplicate retries return original result without duplicate side effects. |
