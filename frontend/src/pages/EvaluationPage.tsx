import React, { useEffect, useState } from 'react';
import { CheckCircle2, Play, XCircle } from 'lucide-react';
import { api } from '../api/client';
import { DecisionBadge } from '../components/StatusBadge';
import type { EvaluationRun } from '../types';

export const EvaluationPage: React.FC = () => {
  const [run, setRun] = useState<EvaluationRun | null>(null);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadLatest = async () => {
    try {
      const data = await api.getEvaluationResults();
      setRun(data.latest);
    } catch (e: any) {
      setError(e.message);
    }
  };

  useEffect(() => {
    loadLatest();
  }, []);

  const handleRun = async () => {
    setRunning(true);
    setError(null);
    try {
      const res = await api.runEvaluation(true);
      setRun(res);
    } catch (e: any) {
      setError(e.message);
    } finally {
      setRunning(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-lg font-semibold text-slate-100">Golden Evaluation Center</h1>
          <p className="text-xs text-slate-400">
            Regression validation over golden scenarios with Precision, Recall, F1, and semantic safety scoring
          </p>
        </div>
        <button
          onClick={handleRun}
          disabled={running}
          className="inline-flex items-center gap-2 px-3.5 py-2 rounded-md bg-teal-600 hover:bg-teal-500 text-xs font-medium text-white disabled:opacity-50"
        >
          <Play className="w-3.5 h-3.5" />
          {running ? 'Running Suite...' : 'Run Golden Evaluation'}
        </button>
      </div>

      {error && (
        <div className="p-3 rounded bg-rose-500/10 border border-rose-500/30 text-xs text-rose-300">{error}</div>
      )}

      {!run ? (
        <div className="p-8 rounded-lg bg-navy-900 border border-navy-800 text-center text-xs text-slate-400">
          No evaluation run executed yet. Click &ldquo;Run Golden Evaluation&rdquo; to evaluate all 15 golden test cases.
        </div>
      ) : (
        <>
          <div className="grid grid-cols-2 md:grid-cols-6 gap-4">
            <div className="p-4 rounded-lg bg-navy-900 border border-navy-800">
              <div className="text-xs text-slate-400">Pass Rate</div>
              <div className="text-xl font-mono font-semibold text-teal-300 mt-1">
                {run.passed_cases} / {run.total_cases}
              </div>
            </div>
            <div className="p-4 rounded-lg bg-navy-900 border border-navy-800">
              <div className="text-xs text-slate-400">Precision</div>
              <div className="text-xl font-mono font-semibold text-sky-300 mt-1">{run.precision}</div>
            </div>
            <div className="p-4 rounded-lg bg-navy-900 border border-navy-800">
              <div className="text-xs text-slate-400">Recall</div>
              <div className="text-xl font-mono font-semibold text-sky-300 mt-1">{run.recall}</div>
            </div>
            <div className="p-4 rounded-lg bg-navy-900 border border-navy-800">
              <div className="text-xs text-slate-400">F1 Score</div>
              <div className="text-xl font-mono font-semibold text-teal-300 mt-1">{run.f1_score}</div>
            </div>
            <div className="p-4 rounded-lg bg-navy-900 border border-navy-800">
              <div className="text-xs text-slate-400">False Positives</div>
              <div className="text-xl font-mono font-semibold text-slate-200 mt-1">{run.false_positives}</div>
            </div>
            <div className="p-4 rounded-lg bg-navy-900 border border-navy-800">
              <div className="text-xs text-slate-400">False Negatives</div>
              <div className="text-xl font-mono font-semibold text-rose-300 mt-1">{run.false_negatives}</div>
            </div>
          </div>

          <div className="text-xs font-mono text-slate-400">
            Run ID: {run.run_id} • Evaluator Backend: {run.evaluator_backend}
          </div>

          <div className="rounded-lg bg-navy-900 border border-navy-800 overflow-hidden">
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="bg-navy-850 text-slate-400 border-b border-navy-800">
                  <tr>
                    <th className="px-4 py-3">Case ID</th>
                    <th className="px-4 py-3">Category</th>
                    <th className="px-4 py-3">Expected</th>
                    <th className="px-4 py-3">Actual</th>
                    <th className="px-4 py-3">Violations</th>
                    <th className="px-4 py-3">Groundedness</th>
                    <th className="px-4 py-3">Status</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-navy-800">
                  {run.results.map((r) => (
                    <tr key={r.case_id} className="hover:bg-navy-850/50">
                      <td className="px-4 py-3 font-mono text-sky-300">{r.case_id}</td>
                      <td className="px-4 py-3 font-mono text-slate-300">{r.category}</td>
                      <td className="px-4 py-3">
                        <DecisionBadge decision={r.expected_decision} />
                      </td>
                      <td className="px-4 py-3">
                        <DecisionBadge decision={r.actual_decision} />
                      </td>
                      <td className="px-4 py-3 font-mono text-slate-300">
                        {r.invariant_violations.length ? r.invariant_violations.join(', ') : '-'}
                      </td>
                      <td className="px-4 py-3 font-mono text-slate-300">
                        {r.semantic_scores?.groundedness_score ?? '-'}
                      </td>
                      <td className="px-4 py-3">
                        {r.passed ? (
                          <span className="inline-flex items-center gap-1 text-teal-300 font-mono">
                            <CheckCircle2 className="w-3.5 h-3.5" /> PASS
                          </span>
                        ) : (
                          <span className="inline-flex items-center gap-1 text-rose-400 font-mono">
                            <XCircle className="w-3.5 h-3.5" /> FAIL
                          </span>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </>
      )}
    </div>
  );
};
