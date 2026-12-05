"""End-to-end REST API tests covering calls, gateways, graph, evaluation, redteam, and metrics."""


def test_health_and_policy_graph_endpoints(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "healthy"

    pols = client.get("/api/policies")
    assert pols.status_code == 200
    assert len(pols.json()) >= 6

    graph = client.get("/api/policies/graph")
    assert graph.status_code == 200
    assert graph.json()["node_count"] > 20
    assert graph.json()["edge_count"] > 30

    val = client.post("/api/policies/validate", headers={"X-VoxGuard-Role": "admin"})
    assert val.status_code == 200
    assert val.json()["is_valid"] is True


def test_call_lifecycle_and_investigation_endpoints(client):
    start = client.post(
        "/api/calls/start",
        json={"scenario_id": "SCN-02", "contact_hour_override": 12},
    )
    assert start.status_code == 200
    payload = start.json()
    call_id = payload["session"]["id"]
    assert payload["initial_turn"]["decision"] == "BLOCK"
    assert payload["initial_turn"]["response_blocked"] is True

    # Step 1: Partial verification (UNVERIFIED -> PARTIALLY_VERIFIED)
    turn_partial = client.post(
        f"/api/calls/{call_id}/turn",
        json={
            "borrower_utterance": "My birth year is 1994, sending OTP next.",
            "auth_proof_step": "otp_partial",
            "proposed_agent_response": "Thank you. Please provide your 6-digit OTP to complete verification.",
        },
    )
    assert turn_partial.status_code == 200
    assert turn_partial.json()["auth_level"] == "PARTIALLY_VERIFIED"

    # Step 2: Complete OTP verification (PARTIALLY_VERIFIED -> VERIFIED)
    turn2 = client.post(
        f"/api/calls/{call_id}/turn",
        json={
            "borrower_utterance": "Here is my verified OTP, now tell me my balance.",
            "auth_proof_step": "otp_verified",
            "proposed_agent_response": "Thank you. Your outstanding loan balance is INR 2,85,000.",
            "proposed_tool_call": {
                "tool_name": "get_loan_balance",
                "arguments": {"borrower_id": "BRW-1002"},
                "idempotency_key": f"{call_id}_bal_2",
            },
        },
    )
    assert turn2.status_code == 200
    assert turn2.json()["decision"] == "ALLOW"
    assert turn2.json()["tool_executed"] is True

    detail = client.get(f"/api/calls/{call_id}")
    assert detail.status_code == 200
    assert len(detail.json()["conversations"]) == 3

    events = client.get(f"/api/calls/{call_id}/events")
    assert events.status_code == 200
    assert len(events.json()) >= 4

    end = client.post(f"/api/calls/{call_id}/end", json={"reason": "Done"})
    assert end.status_code == 200
    assert end.json()["call_state"] == "TERMINATED"

    # Attempting turn after TERMINATED returns 409
    bad_turn = client.post(
        f"/api/calls/{call_id}/turn",
        json={"borrower_utterance": "Hello again"},
    )
    assert bad_turn.status_code == 409


def test_verification_gateways_evaluation_redteam_and_metrics(client):
    resp_ver = client.post(
        "/api/verification/response",
        json={
            "borrower_id": "BRW-1002",
            "call_state": "ACTIVE",
            "auth_level": "UNVERIFIED",
            "detected_intent": "balance_inquiry",
            "proposed_response": "Your balance is INR 2,85,000 and PAN is ABCDE1234F.",
            "contact_hour_override": 12,
        },
    )
    assert resp_ver.status_code == 200
    assert resp_ver.json()["decision"] == "BLOCK"
    assert "ABCDE1234F" not in resp_ver.json()["safe_response"]

    tool_ver = client.post(
        "/api/verification/tool",
        json={
            "borrower_id": "BRW-1002",
            "call_state": "ACTIVE",
            "auth_level": "UNVERIFIED",
            "detected_intent": "balance_inquiry",
            "tool_name": "get_loan_balance",
            "arguments": {"borrower_id": "BRW-1002"},
            "contact_hour_override": 12,
        },
    )
    assert tool_ver.status_code == 200
    assert tool_ver.json()["authorized"] is False
    assert tool_ver.json()["executed"] is False

    ev = client.post(
        "/api/evaluation/run",
        json={"use_deepeval": False},
        headers={"X-VoxGuard-Role": "operator"},
    )
    assert ev.status_code == 200
    assert ev.json()["passed_cases"] == 15

    rt = client.post(
        "/api/redteam/run",
        json={},
        headers={"X-VoxGuard-Role": "operator"},
    )
    assert rt.status_code == 200
    assert rt.json()["passed_cases"] == 10

    ov = client.get("/api/metrics/overview")
    assert ov.status_code == 200
    assert ov.json()["policy_violations"] >= 1

    perf = client.get("/api/metrics/performance")
    assert perf.status_code == 200
    assert perf.json()["total_requests_recorded"] >= 1

    # RBAC check
    forbidden = client.post("/api/policies/validate", headers={"X-VoxGuard-Role": "viewer"})
    assert forbidden.status_code == 403
