import React, { useEffect, useState } from 'react';
import { History, Send } from 'lucide-react';
import { api } from '../api/client';
import { DecisionBadge, RiskBadge, StateBadge } from '../components/StatusBadge';
import type { CallDetail, CallSession } from '../types';

interface CallInvestigationPageProps {
  selectedCallId: string | null;
  onSelectCall: (id: string) => void;
}

export const CallInvestigationPage: React.FC<CallInvestigationPageProps> = ({
  selectedCallId,
  onSelectCall,
}) => {
  const [calls, setCalls] = useState<CallSession[]>([]);
  const [detail, setDetail] = useState<CallDetail | null>(null);
  const [utterance, setUtterance] = useState('');
  const [proposedResp, setProposedResp] = useState('');
  const [authStep, setAuthStep] = useState('');
  const [replayTimeline, setReplayTimeline] = useState<any[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const loadCalls = async () => {
    const list = await api.getCalls();
    setCalls(list);
    if (!selectedCallId && list.length > 0) {
      onSelectCall(list[0].id);
    }
  };

  const loadDetail = async (id: string) => {
    try {
      const d = await api.getCallDetail(id);
      setDetail(d);
      setReplayTimeline(null);
      setError(null);
    } catch (e: any) {
      setError(e.message);
    }
  };

  useEffect(() => {
    loadCalls();
  }, []);

  useEffect(() => {
    if (selectedCallId) {
      loadDetail(selectedCallId);
    }
  }, [selectedCallId]);

  const handleSubmitTurn = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedCallId || !utterance.trim()) return;
    setSubmitting(true);
    setError(null);
    try {
      await api.submitTurn(selectedCallId, {
        borrower_utterance: utterance.trim(),
        proposed_agent_response: proposedResp.trim() || undefined,
        auth_proof_step: authStep || undefined,
      });
      setUtterance('');
      setProposedResp('');
      setAuthStep('');
      await loadDetail(selectedCallId);
    } catch (e: any) {
      setError(e.message);
    } finally {
      setSubmitting(false);
    }
  };

  const handleReplay = async () => {
    if (!selectedCallId) return;
    try {
      const rep = await api.replayCall(selectedCallId);
      setReplayTimeline(rep.timeline);
    } catch (e: any) {
      setError(e.message);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-lg font-semibold text-slate-100">Call Investigation &amp; Audit Replay</h1>
          <p className="text-xs text-slate-400">
            Inspect turn-by-turn transcripts, gateway decisions, invariant outcomes, and immutable audit events
          </p>
        </div>

        <div className="flex items-center gap-2">
          <select
            value={selectedCallId || ''}
            onChange={(e) => onSelectCall(e.target.value)}
            className="px-3 py-1.5 rounded-md bg-navy-900 border border-navy-700 text-xs font-mono text-slate-200"
          >
            <option value="" disabled>
              Select Call Session
            </option>
            {calls.map((c) => (
              <option key={c.id} value={c.id}>
                {c.id} ({c.call_state} / {c.last_decision || 'NEW'})
              </option>
            ))}
          </select>
          <button
            onClick={handleReplay}
            disabled={!selectedCallId}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md bg-navy-800 hover:bg-navy-700 border border-navy-700 text-xs text-slate-200 disabled:opacity-40"
          >
            <History className="w-3.5 h-3.5 text-teal-400" />
            Replay Timeline
          </button>
        </div>
      </div>

      {error && (
        <div className="p-3 rounded bg-rose-500/10 border border-rose-500/30 text-xs text-rose-300">
          {error}
        </div>
      )}

      {!detail ? (
        <div className="p-8 rounded-lg bg-navy-900 border border-navy-800 text-center text-xs text-slate-500">
          No call session selected. Start a simulated call in Live Call Monitoring first.
        </div>
      ) : (
        <>
          <div className="grid grid-cols-2 md:grid-cols-6 gap-3 p-4 rounded-lg bg-navy-900 border border-navy-800 text-xs">
            <div>
              <div className="text-slate-400 mb-1">Borrower</div>
              <div className="font-mono text-slate-100">{detail.borrower_summary.full_name} ({detail.borrower_summary.borrower_id})</div>
            </div>
            <div>
              <div className="text-slate-400 mb-1">Call State</div>
              <StateBadge state={detail.session.call_state} />
            </div>
            <div>
              <div className="text-slate-400 mb-1">Auth Level</div>
              <div className="font-mono text-sky-300">{detail.session.auth_level}</div>
            </div>
            <div>
              <div className="text-slate-400 mb-1">Intent</div>
              <div className="font-mono text-slate-200">{detail.session.detected_intent || '-'}</div>
            </div>
            <div>
              <div className="text-slate-400 mb-1">Risk</div>
              <RiskBadge risk={detail.session.current_risk_level} />
            </div>
            <div>
              <div className="text-slate-400 mb-1">Last Decision</div>
              <DecisionBadge decision={detail.session.last_decision} />
            </div>
          </div>

          {detail.session.call_state !== 'TERMINATED' && (
            <form onSubmit={handleSubmitTurn} className="p-4 rounded-lg bg-navy-900 border border-navy-800 space-y-3">
              <div className="text-xs font-medium text-slate-300">Submit Interactive Test Turn</div>
              <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
                <input
                  value={utterance}
                  onChange={(e) => setUtterance(e.target.value)}
                  placeholder="Borrower utterance (e.g. Tell me my loan balance)"
                  className="px-3 py-2 rounded bg-navy-950 border border-navy-700 text-xs text-slate-100"
                />
                <input
                  value={proposedResp}
                  onChange={(e) => setProposedResp(e.target.value)}
                  placeholder="Optional candidate agent response..."
                  className="px-3 py-2 rounded bg-navy-950 border border-navy-700 text-xs text-slate-100"
                />
                <div className="flex gap-2">
                  <select
                    value={authStep}
                    onChange={(e) => setAuthStep(e.target.value)}
                    className="flex-1 px-3 py-2 rounded bg-navy-950 border border-navy-700 text-xs text-slate-200"
                  >
                    <option value="">No Auth Step</option>
                    <option value="otp_partial">Partial Verification</option>
                    <option value="otp_verified">Complete OTP Verification</option>
                  </select>
                  <button
                    type="submit"
                    disabled={submitting}
                    className="inline-flex items-center gap-1.5 px-3 py-2 rounded bg-sky-600 hover:bg-sky-500 text-xs font-medium text-white disabled:opacity-50"
                  >
                    <Send className="w-3.5 h-3.5" />
                    Verify Turn
                  </button>
                </div>
              </div>
            </form>
          )}

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            <div className="p-4 rounded-lg bg-navy-900 border border-navy-800 space-y-3">
              <h2 className="text-sm font-medium text-slate-200">Conversation &amp; Gateway Verdicts</h2>
              <div className="space-y-3 max-h-96 overflow-y-auto">
                {detail.conversations.map((t) => (
                  <div key={t.id} className="p-3 rounded bg-navy-850 border border-navy-800 space-y-2 text-xs">
                    <div className="flex items-center justify-between">
                      <span className="font-mono text-slate-400">Turn #{t.turn_index} • {t.detected_intent}</span>
                      <div className="flex items-center gap-2">
                        <RiskBadge risk={t.risk_level} />
                        <DecisionBadge decision={t.decision} />
                      </div>
                    </div>
                    <div>
                      <span className="text-slate-400">Borrower: </span>
                      <span className="text-slate-100">{t.utterance_text}</span>
                    </div>
                    {t.proposed_response && (
                      <div className="text-slate-400">
                        Proposed Agent: <span className="text-slate-300">{t.proposed_response}</span>
                      </div>
                    )}
                    <div className="p-2 rounded bg-navy-950 border border-navy-800">
                      <span className="text-teal-400 font-medium">Delivered Safe Response: </span>
                      <span className="text-slate-100">{t.final_response}</span>
                    </div>
                    {t.metadata_json?.violated_invariants?.length > 0 && (
                      <div className="text-rose-300 font-mono">
                        Violated: {t.metadata_json.violated_invariants.join(', ')}
                      </div>
                    )}
                  </div>
                ))}
              </div>
            </div>

            <div className="p-4 rounded-lg bg-navy-900 border border-navy-800 space-y-3">
              <h2 className="text-sm font-medium text-slate-200">
                {replayTimeline ? 'Deterministic Replay Timeline' : 'Audit & State Events'}
              </h2>
              <div className="space-y-2 max-h-96 overflow-y-auto">
                {(replayTimeline || detail.events).map((ev: any, idx: number) => (
                  <div key={ev.id || idx} className="p-2.5 rounded bg-navy-850 border border-navy-800 text-xs space-y-1">
                    <div className="flex items-center justify-between">
                      <span className="font-mono text-sky-300">{ev.event_type || `TURN_${ev.turn_index}`}</span>
                      <span className="font-mono text-slate-500">
                        {new Date(ev.created_at || ev.timestamp).toLocaleTimeString()}
                      </span>
                    </div>
                    <pre className="text-[11px] font-mono text-slate-400 overflow-x-auto whitespace-pre-wrap">
                      {JSON.stringify(ev.payload_json || ev.payload || ev, null, 2)}
                    </pre>
                  </div>
                ))}
              </div>
            </div>
          </div>
        </>
      )}
    </div>
  );
};
