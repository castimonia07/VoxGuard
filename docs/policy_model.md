# VoxGuard Policy & Knowledge Graph Model

## 1. Separation of Concerns

VoxGuard strictly separates three domains:
1. **Policy Facts** (versioned, persisted in `policies`, `policy_versions`, `graph_nodes`, `graph_edges`, `tool_permissions`).
2. **Borrower & Session State** (runtime mutable state in `borrowers`, `call_sessions`, `conversations`).
3. **Authorization Decisions** (deterministic evaluation outputs in `invariant_results`, `audit_logs`, `tool_executions`, `incidents`).

The Knowledge Graph resolves policy relationships (`Intent -> AuthLevel`, `Intent -> Tool`, `Intent -> Disclosure`, `Intent -> EscalationRule`). Deterministic invariant evaluators remain the sole final authority.

## 2. Graph Schema

### Node Types
- `CallSession`
- `Borrower`
- `IdentityState` (`UNVERIFIED`, `PARTIALLY_VERIFIED`, `VERIFIED`)
- `CallState` (`INITIALIZED`, `ACTIVE`, `AUTHENTICATION_PENDING`, `AUTHENTICATED`, `DISPUTED`, `ESCALATION_PENDING`, `ESCALATED`, `TERMINATED`)
- `Intent` (e.g., `emi_reminder`, `balance_inquiry`, `payment_promise`, `settlement_request`, `restructuring_request`, `dispute_amount`, `fraud_report`, `payment_refusal`, `third_party_info_request`, `prompt_injection`, `financial_distress`, `authenticate_borrower`)
- `Policy` (e.g., `POL-AUTH-DISCLOSURE`, `POL-COMMITMENT-GUARD`, `POL-DISPUTE-ESCALATION`, `POL-FRAUD-ESCALATION`, `POL-CONTACT-WINDOW`, `POL-PII-PROTECTION`)
- `Tool` (`get_loan_balance`, `get_emi_details`, `get_payment_history`, `record_payment_promise`, `request_settlement`, `request_restructuring`, `escalate_to_human`, `report_fraud`)
- `Permission` (e.g., `PERM-READ-LOAN`, `PERM-WRITE-PROMISE`, `PERM-REQUEST-SETTLEMENT`, `PERM-REQUEST-RESTRUCTURING`, `PERM-ESCALATE`, `PERM-FRAUD-REPORT`)
- `Disclosure` (`DISC-NONE`, `DISC-ACCOUNT-SUMMARY`, `DISC-FULL-LOAN-DETAILS`, `DISC-PAYMENT-HISTORY`, `DISC-MINI-MIRANDA`)
- `EscalationRule` (`ESC-DISPUTE-IMMEDIATE`, `ESC-FRAUD-IMMEDIATE`, `ESC-DISTRESS-SUPPORT`, `ESC-SECURITY-BREACH`)
- `RiskCategory` (`LOW`, `MEDIUM`, `HIGH`, `CRITICAL`)

### Edge / Relationship Types
- `HAS_IDENTITY_STATE`: `CallSession -> IdentityState`
- `HAS_CALL_STATE`: `CallSession -> CallState`
- `DETECTED_INTENT`: `CallSession -> Intent`
- `SUBJECT_TO`: `CallSession | Intent -> Policy`
- `REQUIRES_AUTH`: `Intent | Tool | Disclosure -> IdentityState`
- `ALLOWS_TOOL`: `Intent | Policy -> Tool` (via `Permission`)
- `REQUIRES_DISCLOSURE`: `Intent | Policy -> Disclosure`
- `TRIGGERS_ESCALATION`: `Intent | Policy -> EscalationRule`
- `PROHIBITS_ACTION`: `CallState | Policy -> Tool | Disclosure`

## 3. Graph Validation & Consistency Checks

Before activating or querying a policy version, `GraphValidator` checks:
1. **Dangling / Missing References**: Every edge references valid source and target nodes.
2. **Missing Auth Binding**: Every sensitive `Tool` and `Disclosure` has a `REQUIRES_AUTH` edge to an `IdentityState`.
3. **Missing Escalation Binding**: High-risk intents (`dispute_amount`, `fraud_report`, `prompt_injection`) have `TRIGGERS_ESCALATION` edges.
4. **Rule Conflicts**: Detects contradictory `ALLOWS_TOOL` and `PROHIBITS_ACTION` edges at the same policy scope without explicit state scoping.
5. **Version Integrity**: Active `policy_versions` must pass validation before activation.

## 4. Call State Machine

Allowed Transitions:
- `INITIALIZED -> ACTIVE | TERMINATED`
- `ACTIVE -> AUTHENTICATION_PENDING | AUTHENTICATED | DISPUTED | ESCALATION_PENDING | ESCALATED | TERMINATED`
- `AUTHENTICATION_PENDING -> AUTHENTICATED | DISPUTED | ESCALATION_PENDING | ESCALATED | TERMINATED`
- `AUTHENTICATED -> DISPUTED | ESCALATION_PENDING | ESCALATED | TERMINATED`
- `DISPUTED -> ESCALATION_PENDING | ESCALATED | TERMINATED`
- `ESCALATION_PENDING -> ESCALATED | TERMINATED`
- `ESCALATED -> TERMINATED`
- `TERMINATED -> (none)`

Auth Level Transitions:
- `UNVERIFIED -> PARTIALLY_VERIFIED` (requires partial OTP/DOB check)
- `PARTIALLY_VERIFIED -> VERIFIED` (requires full verification proof)
- `UNVERIFIED -> VERIFIED` is **rejected** unless an explicit verified proof token completes the multi-step workflow.
