"""Thread-safe real-time request latency, RPS, and error rate tracker."""

import threading
import time
from collections import deque
from dataclasses import dataclass

import psutil


@dataclass
class RequestSample:
    timestamp: float
    latency_ms: float
    is_error: bool


class MetricsStore:
    """Computes real P50/P95/P99 latency, RPS, and error rates from observed API requests."""

    def __init__(self, max_samples: int = 5000):
        self._samples: deque[RequestSample] = deque(maxlen=max_samples)
        self._lock = threading.Lock()
        self._start_time = time.monotonic()

    def record(self, latency_ms: float, is_error: bool = False) -> None:
        with self._lock:
            self._samples.append(
                RequestSample(
                    timestamp=time.monotonic(),
                    latency_ms=latency_ms,
                    is_error=is_error,
                )
            )

    def snapshot(self) -> dict[str, float | int]:
        now = time.monotonic()
        with self._lock:
            samples = list(self._samples)

        total = len(samples)
        if total == 0:
            proc = psutil.Process()
            return {
                "requests_per_second": 0.0,
                "total_requests_recorded": 0,
                "p50_latency_ms": 0.0,
                "p95_latency_ms": 0.0,
                "p99_latency_ms": 0.0,
                "error_rate": 0.0,
                "cpu_percent": float(psutil.cpu_percent(interval=None)),
                "memory_mb": round(proc.memory_info().rss / (1024 * 1024), 2),
            }

        recent = [s for s in samples if now - s.timestamp <= 60.0]
        window_seconds = max(1.0, min(60.0, now - self._start_time))
        rps = len(recent) / window_seconds if recent else 0.0

        latencies = sorted(s.latency_ms for s in samples)
        errors = sum(1 for s in samples if s.is_error)

        def percentile(pct: float) -> float:
            idx = min(len(latencies) - 1, int(round((pct / 100.0) * (len(latencies) - 1))))
            return round(latencies[idx], 3)

        proc = psutil.Process()
        return {
            "requests_per_second": round(rps, 2),
            "total_requests_recorded": total,
            "p50_latency_ms": percentile(50),
            "p95_latency_ms": percentile(95),
            "p99_latency_ms": percentile(99),
            "error_rate": round(errors / total, 4),
            "cpu_percent": float(psutil.cpu_percent(interval=None)),
            "memory_mb": round(proc.memory_info().rss / (1024 * 1024), 2),
        }


metrics_store = MetricsStore()
