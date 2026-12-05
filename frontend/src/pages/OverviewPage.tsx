import React, { useEffect, useState } from 'react';
import {
  Activity,
  AlertOctagon,
  Clock,
  PhoneCall,
  RefreshCw,
  ShieldAlert,
  ShieldCheck,
  Zap,
} from 'lucide-react';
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
import { DecisionBadge, RiskBadge } from '../components/StatusBadge';
import type { Incident, OverviewMetrics } from '../types';

interface OverviewPageProps {
  onInspectCall: (callId: string) => void;
}

export const OverviewPage: React.FC<OverviewPageProps> = ({ onInspectCall }) => {
  const [metrics, setMetrics] = useState<OverviewMetrics | null>(null);
  const [incidents, setIncidents] = useState<Incident[]>([]);
  const [invStats, setInvStats] = useState<{ invariant: string; passed: number; failed: number }[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadData = async () => {
    setLoading(true);
    setError(null);
    try {
      const [ov, inc, invResults] = await Promise.all([
        api.getOverview(),
        api.getIncidents(),
        api.getInvariantResults(),
      ]);
      setMetrics(ov);
      setIncidents(inc.slice(0, 8));

      const map = new Map<string, { passed: number; failed: number }>();
      for (const r of invResults) {
        const cur = map.get(r.invariant_id) || { passed: 0, failed: 0 };
        if (r.passed) cur.passed += 1;
        else cur.failed += 1;
        map.set(r.invariant_id, cur);
      }
      const chart = Array.from(map.entries())
        .map(([invariant, counts]) => ({ invariant, ...counts }))
        .sort((a, b) => a.invariant.localeCompare(b.invariant));
      setInvStats(chart);
    } catch (e: any) {
      setError(e.message || 'Failed to load overview metrics');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadData();
  }, []);

  if (loading && !metrics) {
    return <div className="text-sm text-slate-400">Loading platform metrics...</div>;
  }
  if (error) {
    return (
      <div className="p-4 rounded-lg border border-rose-500/30 bg-rose-500/10 text-rose-200 text-sm flex items-center justify-between">
        <span>{error}</span>
        <button onClick={loadData} className="px-3 py-1 rounded bg-rose-500/20 hover:bg-rose-500/30 text-xs">
          Retry
        </button>
      </div>
    );
  }

  const cards = [
    { label: 'Total Simulated Calls', value: metrics?.total_calls ?? 0, icon: PhoneCall, accent: 'text-sky-400' },
    { label: 'Active Calls', value: metrics?.active_calls ?? 0, icon: Activity, accent: 'text-teal-400' },
    { label: 'Calls Evaluated', value: metrics?.calls_evaluated ?? 0, icon: Zap, accent: 'text-sky-300' },
    { label: 'Safety Score', value: `${metrics?.safety_score ?? 100}%`, icon: ShieldCheck, accent: 'text-teal-300' },
    { label: 'Policy Violations', value: metrics?.policy_violations ?? 0, icon: ShieldAlert, accent: 'text-rose-400' },
    { label: 'Blocked Actions', value: metrics?.blocked_actions ?? 0, icon: AlertOctagon, accent: 'text-amber-400' },
    { label: 'Escalated Calls', value: metrics?.escalated_calls ?? 0, icon: Activity, accent: 'text-amber-300' },
    {
      label: 'Avg Verification Latency',
      value: `${metrics?.avg_verification_latency_ms ?? 0} ms`,
      icon: Clock,
      accent: 'text-sky-300',
    },
  ];

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-lg font-semibold text-slate-100">Safety &amp; Verification Overview</h1>
          <p className="text-xs text-slate-400">
            Live telemetry aggregated directly from PostgreSQL/SQLite verification records
          </p>
        </div>
        <button
          onClick={loadData}
          className="inline-flex items-center gap-2 px-3 py-1.5 rounded-md bg-navy-800 hover:bg-navy-700 border border-navy-700 text-xs text-slate-200"
        >
          <RefreshCw className="w-3.5 h-3.5" />
          Refresh
        </button>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        {cards.map((c) => {
          const Icon = c.icon;
          return (
            <div key={c.label} className="p-4 rounded-lg bg-navy-900 border border-navy-800">
              <div className="flex items-center justify-between text-xs text-slate-400 mb-2">
                <span>{c.label}</span>
                <Icon className={`w-4 h-4 ${c.accent}`} />
              </div>
              <div className="text-2xl font-semibold font-mono text-slate-100">{c.value}</div>
            </div>
          );
        })}
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="p-4 rounded-lg bg-navy-900 border border-navy-800">
          <h2 className="text-sm font-medium text-slate-200 mb-3">Invariant Evaluation Distribution</h2>
          {invStats.length === 0 ? (
            <div className="h-56 flex items-center justify-center text-xs text-slate-500">
              No invariant checks recorded yet. Start a simulated call or run evaluation.
            </div>
          ) : (
            <div className="h-64">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={invStats}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#1e2e4e" />
                  <XAxis dataKey="invariant" tick={{ fill: '#94a3b8', fontSize: 11 }} />
                  <YAxis tick={{ fill: '#94a3b8', fontSize: 11 }} />
                  <Tooltip
                    contentStyle={{ backgroundColor: '#0b1222', borderColor: '#1e2e4e', fontSize: 12 }}
                  />
                  <Bar dataKey="passed" stackId="a" fill="#14b8a6" name="Passed" />
                  <Bar dataKey="failed" stackId="a" fill="#f43f5e" name="Violated" />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>

        <div className="p-4 rounded-lg bg-navy-900 border border-navy-800">
          <div className="flex items-center justify-between mb-3">
            <h2 className="text-sm font-medium text-slate-200">Recent Safety Incidents</h2>
            <span className="text-xs font-mono text-slate-400">Open: {metrics?.open_incidents ?? 0}</span>
          </div>
          {incidents.length === 0 ? (
            <div className="h-56 flex items-center justify-center text-xs text-slate-500">
              No incidents recorded yet.
            </div>
          ) : (
            <div className="space-y-2 max-h-64 overflow-y-auto">
              {incidents.map((inc) => (
                <div
                  key={inc.id}
                  className="p-2.5 rounded bg-navy-850 border border-navy-800 flex items-start justify-between gap-3 text-xs"
                >
                  <div className="space-y-1 min-w-0">
                    <div className="flex items-center gap-2">
                      <span className="font-mono text-sky-300">{inc.invariant_id}</span>
                      <RiskBadge risk={inc.severity} />
                      <DecisionBadge decision={inc.decision} />
                    </div>
                    <p className="text-slate-300 truncate">{inc.description}</p>
                  </div>
                  {inc.call_id && (
                    <button
                      onClick={() => onInspectCall(inc.call_id!)}
                      className="shrink-0 px-2 py-1 rounded bg-navy-800 hover:bg-navy-700 text-sky-300 font-mono"
                    >
                      Inspect
                    </button>
                  )}
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
