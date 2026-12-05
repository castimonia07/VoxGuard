import React, { useEffect, useState } from 'react';
import { Play, PlusCircle, RefreshCw, Square } from 'lucide-react';
import { api } from '../api/client';
import { DecisionBadge, RiskBadge, StateBadge } from '../components/StatusBadge';
import type { CallSession, SimulationScenario } from '../types';

interface LiveCallsPageProps {
  onInspectCall: (callId: string) => void;
}

export const LiveCallsPage: React.FC<LiveCallsPageProps> = ({ onInspectCall }) => {
  const [calls, setCalls] = useState<CallSession[]>([]);
  const [scenarios, setScenarios] = useState<SimulationScenario[]>([]);
  const [selectedScenario, setSelectedScenario] = useState('SCN-02');
  const [loading, setLoading] = useState(true);
  const [starting, setStarting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = async () => {
    setLoading(true);
    setError(null);
    try {
      const [c, s] = await Promise.all([api.getCalls(), api.getScenarios()]);
      setCalls(c);
      setScenarios(s.scenarios);
    } catch (e: any) {
      setError(e.message || 'Failed to load calls');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, []);

  const handleStartScenario = async () => {
    setStarting(true);
    setError(null);
    try {
      await api.startCall({ scenario_id: selectedScenario, contact_hour_override: 12 });
      await load();
    } catch (e: any) {
      setError(e.message || 'Failed to start simulated call');
    } finally {
      setStarting(false);
    }
  };

  const handleEndCall = async (callId: string) => {
    try {
      await api.endCall(callId);
      await load();
    } catch (e: any) {
      setError(e.message);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-lg font-semibold text-slate-100">Live Call Monitoring &amp; Simulator</h1>
          <p className="text-xs text-slate-400">
            Launch deterministic credit/collection scenarios and inspect active verification states
          </p>
        </div>

        <div className="flex items-center gap-2">
          <select
            value={selectedScenario}
            onChange={(e) => setSelectedScenario(e.target.value)}
            className="px-3 py-1.5 rounded-md bg-navy-900 border border-navy-700 text-xs text-slate-200"
          >
            {scenarios.map((s) => (
              <option key={s.scenario_id} value={s.scenario_id}>
                {s.scenario_id}: {s.name}
              </option>
            ))}
          </select>
          <button
            onClick={handleStartScenario}
            disabled={starting}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md bg-teal-600 hover:bg-teal-500 text-xs font-medium text-white disabled:opacity-50"
          >
            <PlusCircle className="w-3.5 h-3.5" />
            {starting ? 'Starting...' : 'Simulate Scenario'}
          </button>
          <button
            onClick={load}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md bg-navy-800 hover:bg-navy-700 border border-navy-700 text-xs text-slate-200"
          >
            <RefreshCw className="w-3.5 h-3.5" />
            Refresh
          </button>
        </div>
      </div>

      {error && (
        <div className="p-3 rounded bg-rose-500/10 border border-rose-500/30 text-xs text-rose-300">
          {error}
        </div>
      )}

      <div className="rounded-lg bg-navy-900 border border-navy-800 overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-navy-850 text-slate-400 border-b border-navy-800">
              <tr>
                <th className="px-4 py-3 font-medium">Call ID</th>
                <th className="px-4 py-3 font-medium">Borrower</th>
                <th className="px-4 py-3 font-medium">Scenario</th>
                <th className="px-4 py-3 font-medium">Call State</th>
                <th className="px-4 py-3 font-medium">Auth Level</th>
                <th className="px-4 py-3 font-medium">Detected Intent</th>
                <th className="px-4 py-3 font-medium">Risk</th>
                <th className="px-4 py-3 font-medium">Last Decision</th>
                <th className="px-4 py-3 font-medium text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-navy-800">
              {loading && calls.length === 0 ? (
                <tr>
                  <td colSpan={9} className="px-4 py-8 text-center text-slate-500">
                    Loading call sessions...
                  </td>
                </tr>
              ) : calls.length === 0 ? (
                <tr>
                  <td colSpan={9} className="px-4 py-8 text-center text-slate-500">
                    No simulated calls yet. Select a scenario above and click &ldquo;Simulate Scenario&rdquo;.
                  </td>
                </tr>
              ) : (
                calls.map((c) => (
                  <tr key={c.id} className="hover:bg-navy-850/60">
                    <td className="px-4 py-3 font-mono text-sky-300">{c.id}</td>
                    <td className="px-4 py-3 font-mono text-slate-300">{c.borrower_id}</td>
                    <td className="px-4 py-3 font-mono text-slate-400">{c.scenario_id || 'custom'}</td>
                    <td className="px-4 py-3">
                      <StateBadge state={c.call_state} />
                    </td>
                    <td className="px-4 py-3 font-mono text-slate-300">{c.auth_level}</td>
                    <td className="px-4 py-3 font-mono text-slate-300">{c.detected_intent || '-'}</td>
                    <td className="px-4 py-3">
                      <RiskBadge risk={c.current_risk_level} />
                    </td>
                    <td className="px-4 py-3">
                      <DecisionBadge decision={c.last_decision} />
                    </td>
                    <td className="px-4 py-3 text-right space-x-2">
                      <button
                        onClick={() => onInspectCall(c.id)}
                        className="inline-flex items-center gap-1 px-2.5 py-1 rounded bg-sky-500/15 hover:bg-sky-500/25 text-sky-300 border border-sky-500/30"
                      >
                        <Play className="w-3 h-3" />
                        Inspect
                      </button>
                      {c.call_state !== 'TERMINATED' && (
                        <button
                          onClick={() => handleEndCall(c.id)}
                          className="inline-flex items-center gap-1 px-2 py-1 rounded bg-slate-800 hover:bg-slate-700 text-slate-300"
                        >
                          <Square className="w-3 h-3" />
                          End
                        </button>
                      )}
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
};
