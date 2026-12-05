import React, { useEffect, useState } from 'react';
import { RefreshCw } from 'lucide-react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { api } from '../api/client';
import type { PerformanceMetrics } from '../types';

export const PerformancePage: React.FC = () => {
  const [perf, setPerf] = useState<PerformanceMetrics | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = async () => {
    try {
      const data = await api.getPerformance();
      setPerf(data);
      setError(null);
    } catch (e: any) {
      setError(e.message);
    }
  };

  useEffect(() => {
    load();
  }, []);

  if (error) {
    return <div className="p-4 rounded bg-rose-500/10 border border-rose-500/30 text-xs text-rose-300">{error}</div>;
  }

  const latencyChart = perf
    ? [
        { percentile: 'P50', ms: perf.p50_latency_ms },
        { percentile: 'P95', ms: perf.p95_latency_ms },
        { percentile: 'P99', ms: perf.p99_latency_ms },
      ]
    : [];

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-lg font-semibold text-slate-100">Performance &amp; Load Benchmarks</h1>
          <p className="text-xs text-slate-400">
            Real-time gateway latency percentiles, throughput, resource utilization, and Locust benchmark outputs
          </p>
        </div>
        <button
          onClick={load}
          className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md bg-navy-800 hover:bg-navy-700 border border-navy-700 text-xs text-slate-200"
        >
          <RefreshCw className="w-3.5 h-3.5" />
          Refresh
        </button>
      </div>

      {!perf ? (
        <div className="text-xs text-slate-400">Loading performance telemetry...</div>
      ) : (
        <>
          <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
            <div className="p-4 rounded-lg bg-navy-900 border border-navy-800">
              <div className="text-xs text-slate-400">Requests / Sec (60s)</div>
              <div className="text-2xl font-mono font-semibold text-teal-300 mt-1">
                {perf.requests_per_second}
              </div>
            </div>
            <div className="p-4 rounded-lg bg-navy-900 border border-navy-800">
              <div className="text-xs text-slate-400">P50 / P95 / P99 (ms)</div>
              <div className="text-lg font-mono font-semibold text-sky-300 mt-2">
                {perf.p50_latency_ms} / {perf.p95_latency_ms} / {perf.p99_latency_ms}
              </div>
            </div>
            <div className="p-4 rounded-lg bg-navy-900 border border-navy-800">
              <div className="text-xs text-slate-400">Error Rate</div>
              <div className="text-2xl font-mono font-semibold text-slate-100 mt-1">
                {(perf.error_rate * 100).toFixed(2)}%
              </div>
            </div>
            <div className="p-4 rounded-lg bg-navy-900 border border-navy-800">
              <div className="text-xs text-slate-400">Memory / CPU</div>
              <div className="text-lg font-mono font-semibold text-slate-200 mt-2">
                {perf.memory_mb} MB • {perf.cpu_percent}%
              </div>
            </div>
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            <div className="p-4 rounded-lg bg-navy-900 border border-navy-800">
              <h2 className="text-sm font-medium text-slate-200 mb-3">
                Live Request Latency Percentiles (ms) • {perf.total_requests_recorded} requests
              </h2>
              <div className="h-60">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={latencyChart}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#1e2e4e" />
                    <XAxis dataKey="percentile" tick={{ fill: '#94a3b8', fontSize: 12 }} />
                    <YAxis tick={{ fill: '#94a3b8', fontSize: 12 }} />
                    <Tooltip
                      contentStyle={{ backgroundColor: '#0b1222', borderColor: '#1e2e4e', fontSize: 12 }}
                    />
                    <Bar dataKey="ms" fill="#38bdf8" name="Latency (ms)" />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>

            <div className="p-4 rounded-lg bg-navy-900 border border-navy-800">
              <h2 className="text-sm font-medium text-slate-200 mb-3">Latest Recorded Locust Benchmark</h2>
              {!perf.latest_benchmark ? (
                <div className="h-60 flex items-center justify-center text-xs text-slate-500">
                  No benchmark file recorded yet. Run <code className="mx-1 text-sky-300">make benchmark</code> to generate empirical measurements.
                </div>
              ) : (
                <pre className="p-3 rounded bg-navy-950 border border-navy-800 text-[11px] font-mono text-slate-300 max-h-60 overflow-y-auto">
                  {JSON.stringify(perf.latest_benchmark, null, 2)}
                </pre>
              )}
            </div>
          </div>
        </>
      )}
    </div>
  );
};
