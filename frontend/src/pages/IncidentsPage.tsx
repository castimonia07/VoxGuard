import React, { useEffect, useState } from 'react';
import { CheckCircle2, RefreshCw } from 'lucide-react';
import { api } from '../api/client';
import { DecisionBadge, RiskBadge } from '../components/StatusBadge';
import type { Incident } from '../types';

interface IncidentsPageProps {
  onInspectCall: (callId: string) => void;
}

export const IncidentsPage: React.FC<IncidentsPageProps> = ({ onInspectCall }) => {
  const [incidents, setIncidents] = useState<Incident[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await api.getIncidents();
      setIncidents(data);
    } catch (e: any) {
      setError(e.message);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, []);

  const handleStatus = async (id: string, status: string) => {
    try {
      await api.updateIncidentStatus(id, status);
      await load();
    } catch (e: any) {
      setError(e.message);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-lg font-semibold text-slate-100">Violations &amp; Incidents</h1>
          <p className="text-xs text-slate-400">
            Safety breaches, blocked tool invocations, and invariant violations recorded across calls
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

      {error && (
        <div className="p-3 rounded bg-rose-500/10 border border-rose-500/30 text-xs text-rose-300">{error}</div>
      )}

      <div className="rounded-lg bg-navy-900 border border-navy-800 overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-navy-850 text-slate-400 border-b border-navy-800">
              <tr>
                <th className="px-4 py-3 font-medium">Violation ID</th>
                <th className="px-4 py-3 font-medium">Severity</th>
                <th className="px-4 py-3 font-medium">Invariant</th>
                <th className="px-4 py-3 font-medium">Call ID</th>
                <th className="px-4 py-3 font-medium">Description</th>
                <th className="px-4 py-3 font-medium">Decision</th>
                <th className="px-4 py-3 font-medium">Timestamp</th>
                <th className="px-4 py-3 font-medium">Status</th>
                <th className="px-4 py-3 font-medium text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-navy-800">
              {loading && incidents.length === 0 ? (
                <tr>
                  <td colSpan={9} className="px-4 py-8 text-center text-slate-500">
                    Loading incidents...
                  </td>
                </tr>
              ) : incidents.length === 0 ? (
                <tr>
                  <td colSpan={9} className="px-4 py-8 text-center text-slate-500">
                    No policy violations or incidents recorded.
                  </td>
                </tr>
              ) : (
                incidents.map((inc) => (
                  <tr key={inc.id} className="hover:bg-navy-850/60">
                    <td className="px-4 py-3 font-mono text-slate-300">{inc.id}</td>
                    <td className="px-4 py-3">
                      <RiskBadge risk={inc.severity} />
                    </td>
                    <td className="px-4 py-3 font-mono text-sky-300">{inc.invariant_id}</td>
                    <td className="px-4 py-3 font-mono">
                      {inc.call_id ? (
                        <button
                          onClick={() => onInspectCall(inc.call_id!)}
                          className="text-sky-400 hover:underline"
                        >
                          {inc.call_id}
                        </button>
                      ) : (
                        <span className="text-slate-500">gateway</span>
                      )}
                    </td>
                    <td className="px-4 py-3 text-slate-300 max-w-md truncate">{inc.description}</td>
                    <td className="px-4 py-3">
                      <DecisionBadge decision={inc.decision} />
                    </td>
                    <td className="px-4 py-3 font-mono text-slate-400">
                      {new Date(inc.created_at).toLocaleString()}
                    </td>
                    <td className="px-4 py-3 font-mono text-slate-200">{inc.resolution_status}</td>
                    <td className="px-4 py-3 text-right space-x-1.5">
                      {inc.resolution_status === 'OPEN' && (
                        <button
                          onClick={() => handleStatus(inc.id, 'ACKNOWLEDGED')}
                          className="px-2 py-1 rounded bg-sky-500/15 text-sky-300 hover:bg-sky-500/25"
                        >
                          Ack
                        </button>
                      )}
                      {inc.resolution_status !== 'RESOLVED' && (
                        <button
                          onClick={() => handleStatus(inc.id, 'RESOLVED')}
                          className="inline-flex items-center gap-1 px-2 py-1 rounded bg-teal-500/15 text-teal-300 hover:bg-teal-500/25"
                        >
                          <CheckCircle2 className="w-3 h-3" />
                          Resolve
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
