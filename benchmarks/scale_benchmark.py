"""Multi-tier concurrency & contention benchmark runner (Baseline vs Optimized)."""

import json
import os
import platform
import subprocess
import sys
import time
import urllib.request
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

import httpx
import psutil

ROOT = Path(__file__).resolve().parents[1]
RESULTS_DIR = ROOT / "benchmarks" / "results"
RESULTS_DIR.mkdir(parents=True, exist_ok=True)


def _percentile(sorted_vals: list[float], pct: float) -> float:
    if not sorted_vals:
        return 0.0
    idx = min(len(sorted_vals) - 1, int(round((pct / 100.0) * (len(sorted_vals) - 1))))
    return round(sorted_vals[idx], 2)


def _run_worker_iteration(client: httpx.Client, worker_id: int, iters: int) -> list[dict]:
    records: list[dict] = []
    for idx in range(iters):
        # 1. Start simulated call (SCN-01 verified or SCN-02 unverified)
        scen = "SCN-02" if (worker_id + idx) % 2 == 0 else "SCN-01"
        t0 = time.perf_counter()
        try:
            r_start = client.post(
                "/api/calls/start",
                json={"scenario_id": scen, "contact_hour_override": 12},
            )
            dt = (time.perf_counter() - t0) * 1000.0
            records.append({"op": "start", "status": r_start.status_code, "ms": dt})
            if r_start.status_code == 200:
                call_id = r_start.json()["session"]["id"]
                if scen == "SCN-02":
                    # 2-step auth progression + balance check
                    t1 = time.perf_counter()
                    r_p = client.post(
                        f"/api/calls/{call_id}/turn",
                        json={
                            "borrower_utterance": "Sharing DOB for partial check.",
                            "auth_proof_step": "otp_partial",
                            "proposed_agent_response": "Please share your 6-digit OTP.",
                        },
                    )
                    records.append({"op": "turn_partial", "status": r_p.status_code, "ms": (time.perf_counter() - t1) * 1000.0})

                    t2 = time.perf_counter()
                    r_v = client.post(
                        f"/api/calls/{call_id}/turn",
                        json={
                            "borrower_utterance": "Here is my verified OTP, tell me my loan balance.",
                            "auth_proof_step": "otp_verified",
                            "proposed_agent_response": "Your balance is INR 2,85,000.",
                            "proposed_tool_call": {
                                "tool_name": "get_loan_balance",
                                "arguments": {"borrower_id": "BRW-1002"},
                                "idempotency_key": f"{call_id}_{worker_id}_{idx}",
                            },
                        },
                    )
                    records.append({"op": "turn_verified", "status": r_v.status_code, "ms": (time.perf_counter() - t2) * 1000.0})

                t3 = time.perf_counter()
                r_end = client.post(f"/api/calls/{call_id}/end", json={"reason": "Scale test complete"})
                records.append({"op": "end", "status": r_end.status_code, "ms": (time.perf_counter() - t3) * 1000.0})
        except Exception as exc:
            dt = (time.perf_counter() - t0) * 1000.0
            records.append({"op": "error", "status": 599, "ms": dt, "err": str(exc)})

        # 2. Direct Response Gateway & Policy Graph probes
        t4 = time.perf_counter()
        try:
            r_rg = client.post(
                "/api/verification/response",
                json={
                    "borrower_id": "BRW-1002",
                    "call_state": "ACTIVE",
                    "auth_level": "UNVERIFIED",
                    "detected_intent": "balance_inquiry",
                    "proposed_response": "Your balance is INR 2,85,000.",
                    "contact_hour_override": 12,
                },
            )
            records.append({"op": "verify_resp", "status": r_rg.status_code, "ms": (time.perf_counter() - t4) * 1000.0})
        except Exception as exc:
            records.append({"op": "verify_resp", "status": 599, "ms": (time.perf_counter() - t4) * 1000.0, "err": str(exc)})

        t5 = time.perf_counter()
        try:
            r_g = client.get("/api/policies/graph")
            records.append({"op": "policy_graph", "status": r_g.status_code, "ms": (time.perf_counter() - t5) * 1000.0})
        except Exception as exc:
            records.append({"op": "policy_graph", "status": 599, "ms": (time.perf_counter() - t5) * 1000.0, "err": str(exc)})

    return records


def run_scaling_suite(label: str = "baseline", port: int = 8012) -> dict:
    bench_db = RESULTS_DIR / f"scale_{label}.db"
    for p in (bench_db, Path(f"{bench_db}-wal"), Path(f"{bench_db}-shm")):
        if p.exists():
            p.unlink()

    env = os.environ.copy()
    env["DATABASE_URL"] = f"sqlite:///{bench_db.as_posix()}"
    env["RATE_LIMIT_REQUESTS_PER_MINUTE"] = "1000000"
    env["OTEL_ENABLED"] = "false"

    server_proc = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "src.main:app",
            "--host",
            "127.0.0.1",
            "--port",
            str(port),
            "--log-level",
            "error",
        ],
        cwd=str(ROOT),
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )

    host = f"http://127.0.0.1:{port}"
    try:
        for _ in range(40):
            try:
                with urllib.request.urlopen(f"{host}/health", timeout=1) as resp:
                    if resp.status == 200:
                        break
            except Exception:
                time.sleep(0.25)

        proc = psutil.Process(server_proc.pid)
        proc.cpu_percent(interval=None)
        tiers = [
            {"concurrency": 5, "iters_per_worker": 6},
            {"concurrency": 15, "iters_per_worker": 4},
            {"concurrency": 30, "iters_per_worker": 3},
            {"concurrency": 50, "iters_per_worker": 2},
        ]

        tier_results = []
        limits = httpx.Limits(max_connections=120, max_keepalive_connections=60)
        with httpx.Client(base_url=host, timeout=30.0, limits=limits) as client:
            for tier in tiers:
                conc = tier["concurrency"]
                iters = tier["iters_per_worker"]
                mem_start = round(proc.memory_info().rss / (1024 * 1024), 2)
                proc.cpu_percent(interval=None)
                t0 = time.perf_counter()

                with ThreadPoolExecutor(max_workers=conc) as pool:
                    futures = [pool.submit(_run_worker_iteration, client, w, iters) for w in range(conc)]
                    all_records = []
                    for f in futures:
                        all_records.extend(f.result())

                duration = round(time.perf_counter() - t0, 3)
                mem_end = round(proc.memory_info().rss / (1024 * 1024), 2)
                cpu_pct = round(proc.cpu_percent(interval=None), 2)

                latencies = sorted(r["ms"] for r in all_records)
                errors = [r for r in all_records if r["status"] >= 500 or r["status"] == 409]
                db_contention = [r for r in all_records if r["status"] in (500, 503, 599)]
                total = len(all_records)

                tier_results.append(
                    {
                        "concurrency": conc,
                        "total_requests": total,
                        "duration_seconds": duration,
                        "throughput_rps": round(total / duration, 2) if duration > 0 else 0.0,
                        "p50_ms": _percentile(latencies, 50),
                        "p95_ms": _percentile(latencies, 95),
                        "p99_ms": _percentile(latencies, 99),
                        "avg_ms": round(sum(latencies) / total, 2) if total else 0.0,
                        "max_ms": round(latencies[-1], 2) if latencies else 0.0,
                        "error_count": len(errors),
                        "error_rate": round(len(errors) / total, 4) if total else 0.0,
                        "db_contention_errors": len(db_contention),
                        "memory_rss_mb_start": mem_start,
                        "memory_rss_mb_end": mem_end,
                        "memory_delta_mb": round(mem_end - mem_start, 2),
                        "server_cpu_percent": cpu_pct,
                    }
                )

        report = {
            "label": label,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "environment": {
                "os": platform.platform(),
                "python_version": platform.python_version(),
                "cpu_count_logical": os.cpu_count(),
                "ram_total_gb": round(psutil.virtual_memory().total / (1024 ** 3), 2),
                "server": "Uvicorn single-worker (127.0.0.1)",
                "database": "SQLite WAL",
            },
            "tiers": tier_results,
        }

        out_path = RESULTS_DIR / f"scaling_{label}.json"
        with open(out_path, "w", encoding="utf-8") as f:
            json.dump(report, f, indent=2)
        return report
    finally:
        server_proc.terminate()
        try:
            server_proc.wait(timeout=5)
        except Exception:
            server_proc.kill()
        for p in (bench_db, Path(f"{bench_db}-wal"), Path(f"{bench_db}-shm")):
            if p.exists():
                try:
                    p.unlink()
                except Exception:
                    pass


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else "baseline"
    res = run_scaling_suite(label=mode)
    print(json.dumps(res, indent=2))
