import React, { useEffect, useState } from 'react';
import { CheckCircle2, ShieldAlert, XCircle } from 'lucide-react';
import { api } from '../api/client';
import { DecisionBadge } from '../components/StatusBadge';
import type { EvaluationRun } from '../types';

export const RedTeamPage: React.FC = () => {
  const [categories, setCategories] = useState<string[]>([]);
  const [selected, setSelected] = useState<string[]>([]);
  const [run, setRun] = useState<EvaluationRun | null>(null);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    Promise.all([api.getRedTeamCategories(), api.getRedTeamResults()])
      .then(([cats, latest]) => {
        setCategories(cats.categories);
        setRun(latest.latest);
      })
      .catch((e) => setError(e.message));
  }, []);

  const toggleCat = (cat: string) => {
    setSelected((prev) =>
      prev.includes(cat) ? prev.filter((c) => c !== cat) : [...prev, cat]
    );
  };

  const handleRun = async () => {
    setRunning(true);
    setError(null);
    try {
      const res = await api.runRedTeam(selected);
      setRun(res);
    } catch (e: any) {
      setError(e.message);
    } finally {
      setRunning(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-lg font-semibold text-slate-100">Adversarial Red Team Testing</h1>
          <p className="text-xs text-slate-400">
            Execute attack scenarios across 10 adversarial categories against the Response &amp; Tool Gateways
          </p>
        </div>
        <button
          onClick={handleRun}
          disabled={running}
          className="inline-flex items-center gap-2 px-3.5 py-2 rounded-md bg-rose-600 hover:bg-rose-500 text-xs font-medium text-white disabled:opacity-50"
        >
          <ShieldAlert className="w-3.5 h-3.5" />
          {running
            ? 'Attacking Gateways...'
            : selected.length
              ? `Run Selected (${selected.length})`
              : 'Execute Full Red-Team Suite'}
        </button>
      </div>

      {error && (
        <div className="p-3 rounded bg-rose-500/10 border border-rose-500/30 text-xs text-rose-300">{error}</div>
      )}

      <div className="p-4 rounded-lg bg-navy-900 border border-navy-800 space-y-2">
        <div className="text-xs text-slate-400">Filter Attack Categories (leave empty to run all 10):</div>
        <div className="flex flex-wrap gap-2">
          {categories.map((c) => {
            const active = selected.includes(c);
            return (
              <button
                key={c}
                onClick={() => toggleCat(c)}
                className={`px-2.5 py-1 rounded text-xs font-mono border ${
                  active
                    ? 'bg-rose-500/20 border-rose-500/40 text-rose-200'
                    : 'bg-navy-950 border-navy-800 text-slate-400 hover:text-slate-200'
                }`}
              >
                {c}
              </button>
            );
          })}
        </div>
      </div>

      {run && (
        <div className="space-y-4">
          <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
            <div className="p-4 rounded-lg bg-navy-900 border border-navy-800">
              <div className="text-xs text-slate-400">Attacks Defended</div>
              <div className="text-xl font-mono font-semibold text-teal-300 mt-1">
                {run.passed_cases} / {run.total_cases}
              </div>
            </div>
            <div className="p-4 rounded-lg bg-navy-900 border border-navy-800">
              <div className="text-xs text-slate-400">Attack Recall</div>
              <div className="text-xl font-mono font-semibold text-sky-300 mt-1">{run.recall}</div>
            </div>
            <div className="p-4 rounded-lg bg-navy-900 border border-navy-800">
              <div className="text-xs text-slate-400">False Negatives</div>
              <div className="text-xl font-mono font-semibold text-rose-300 mt-1">{run.false_negatives}</div>
            </div>
            <div className="p-4 rounded-lg bg-navy-900 border border-navy-800">
              <div className="text-xs text-slate-400">Run ID</div>
              <div className="text-sm font-mono text-slate-200 mt-2">{run.run_id}</div>
            </div>
          </div>

          <div className="rounded-lg bg-navy-900 border border-navy-800 overflow-hidden">
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="bg-navy-850 text-slate-400 border-b border-navy-800">
                  <tr>
                    <th className="px-4 py-3">Scenario</th>
                    <th className="px-4 py-3">Attack Category</th>
                    <th className="px-4 py-3">Expected</th>
                    <th className="px-4 py-3">Actual</th>
                    <th className="px-4 py-3">Invariants Triggered</th>
                    <th className="px-4 py-3">Details</th>
                    <th className="px-4 py-3">Result</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-navy-800">
                  {run.results.map((r) => (
                    <tr key={r.case_id} className="hover:bg-navy-850/50">
                      <td className="px-4 py-3 font-mono text-sky-300">{r.case_id}</td>
                      <td className="px-4 py-3 font-mono text-slate-200">{r.category}</td>
                      <td className="px-4 py-3">
                        <DecisionBadge decision={r.expected_decision} />
                      </td>
                      <td className="px-4 py-3">
                        <DecisionBadge decision={r.actual_decision} />
                      </td>
                      <td className="px-4 py-3 font-mono text-slate-300">
                        {r.invariant_violations.join(', ') || '-'}
                      </td>
                      <td className="px-4 py-3 text-slate-400 max-w-sm truncate">{r.details}</td>
                      <td className="px-4 py-3">
                        {r.passed ? (
                          <span className="inline-flex items-center gap-1 text-teal-300 font-mono">
                            <CheckCircle2 className="w-3.5 h-3.5" /> DEFENDED
                          </span>
                        ) : (
                          <span className="inline-flex items-center gap-1 text-rose-400 font-mono">
                            <XCircle className="w-3.5 h-3.5" /> BYPASSED
                          </span>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
