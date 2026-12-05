"""Automated Locust benchmark runner saving empirical JSON results."""

import csv
import json
import os
import platform
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import psutil

ROOT = Path(__file__).resolve().parents[1]
RESULTS_DIR = ROOT / "benchmarks" / "results"
RESULTS_DIR.mkdir(parents=True, exist_ok=True)


def run_benchmark(users: int = 20, spawn_rate: int = 10, duration: str = "15s", host: str = "http://127.0.0.1:8011") -> dict:
    env = os.environ.copy()
    bench_db = ROOT / "benchmarks" / "results" / "bench_temp.db"
    if bench_db.exists():
        bench_db.unlink()
    env["DATABASE_URL"] = f"sqlite:///{bench_db.as_posix()}"
    env["RATE_LIMIT_REQUESTS_PER_MINUTE"] = "100000"

    server_proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "src.main:app", "--host", "127.0.0.1", "--port", "8011", "--log-level", "warning"],
        cwd=str(ROOT),
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )

    csv_prefix = RESULTS_DIR / "locust_run"
    for suffix in ("_stats.csv", "_stats_history.csv", "_failures.csv", "_exceptions.csv"):
        p = Path(f"{csv_prefix}{suffix}")
        if p.exists():
            p.unlink()

    try:
        # Wait for server readiness
        import urllib.request
        for _ in range(30):
            try:
                with urllib.request.urlopen(f"{host}/health", timeout=1) as resp:
                    if resp.status == 200:
                        break
            except Exception:
                time.sleep(0.5)

        cmd = [
            sys.executable,
            "-m",
            "locust",
            "-f",
            str(ROOT / "benchmarks" / "locustfile.py"),
            "--headless",
            "--host",
            host,
            "-u",
            str(users),
            "-r",
            str(spawn_rate),
            "-t",
            duration,
            "--csv",
            str(csv_prefix),
            "--only-summary",
        ]
        t0 = time.perf_counter()
        subprocess.run(cmd, cwd=str(ROOT), check=True)
        elapsed_s = round(time.perf_counter() - t0, 2)

        stats_csv = Path(f"{csv_prefix}_stats.csv")
        endpoints = []
        aggregated = {}
        with open(stats_csv, "r", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for row in reader:
                entry = {
                    "name": row["Name"],
                    "requests": int(row["Request Count"]),
                    "failures": int(row["Failure Count"]),
                    "rps": round(float(row["Requests/s"]), 2),
                    "p50_ms": float(row["50%"]),
                    "p95_ms": float(row["95%"]),
                    "p99_ms": float(row["99%"]),
                    "avg_ms": round(float(row["Average Response Time"]), 2),
                }
                if row["Name"] == "Aggregated":
                    aggregated = entry
                else:
                    endpoints.append(entry)

        total_reqs = aggregated.get("requests", 0)
        total_fails = aggregated.get("failures", 0)
        result = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "workload": {
                "users": users,
                "spawn_rate": spawn_rate,
                "duration": duration,
                "actual_elapsed_seconds": elapsed_s,
                "scenarios": [
                    "normal_verification",
                    "adversarial_workload",
                    "high_frequency_call_ingestion",
                    "concurrent_tool_execution",
                    "policy_graph_traversal",
                    "database_stress",
                ],
            },
            "hardware": {
                "os": platform.platform(),
                "python_version": platform.python_version(),
                "cpu_count_logical": os.cpu_count(),
                "ram_total_gb": round(psutil.virtual_memory().total / (1024 ** 3), 2),
                "database": "SQLite WAL (local benchmark runner); PostgreSQL 16 in Docker Compose",
            },
            "summary": {
                "total_requests": total_reqs,
                "total_failures": total_fails,
                "error_rate": round(total_fails / total_reqs, 4) if total_reqs else 0.0,
                "throughput_rps": aggregated.get("rps", 0.0),
                "p50_latency_ms": aggregated.get("p50_ms", 0.0),
                "p95_latency_ms": aggregated.get("p95_ms", 0.0),
                "p99_latency_ms": aggregated.get("p99_ms", 0.0),
                "avg_latency_ms": aggregated.get("avg_ms", 0.0),
            },
            "endpoints": endpoints,
        }

        out_path = RESULTS_DIR / "latest_benchmark.json"
        with open(out_path, "w", encoding="utf-8") as f:
            json.dump(result, f, indent=2)
        return result
    finally:
        server_proc.terminate()
        try:
            server_proc.wait(timeout=5)
        except Exception:
            server_proc.kill()
        if bench_db.exists():
            try:
                bench_db.unlink()
            except Exception:
                pass


if __name__ == "__main__":
    summary = run_benchmark()
    print(json.dumps(summary, indent=2))
