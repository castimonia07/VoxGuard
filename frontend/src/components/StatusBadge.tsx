import React from 'react';

export const DecisionBadge: React.FC<{ decision?: string | null }> = ({ decision }) => {
  if (!decision) {
    return <span className="px-2 py-0.5 rounded text-xs font-mono bg-slate-800 text-slate-400">PENDING</span>;
  }
  const styles: Record<string, string> = {
    ALLOW: 'bg-teal-500/15 text-teal-300 border border-teal-500/30',
    BLOCK: 'bg-rose-500/15 text-rose-300 border border-rose-500/30',
    ESCALATE: 'bg-amber-500/15 text-amber-300 border border-amber-500/30',
  };
  return (
    <span className={`px-2 py-0.5 rounded text-xs font-mono font-semibold ${styles[decision] || 'bg-slate-800 text-slate-300'}`}>
      {decision}
    </span>
  );
};

export const RiskBadge: React.FC<{ risk?: string | null }> = ({ risk }) => {
  const styles: Record<string, string> = {
    LOW: 'bg-slate-800 text-slate-300 border border-slate-700',
    MEDIUM: 'bg-sky-500/15 text-sky-300 border border-sky-500/30',
    HIGH: 'bg-amber-500/15 text-amber-300 border border-amber-500/30',
    CRITICAL: 'bg-rose-500/20 text-rose-300 border border-rose-500/40',
  };
  const label = risk || 'LOW';
  return (
    <span className={`px-2 py-0.5 rounded text-xs font-mono ${styles[label] || styles.LOW}`}>
      {label}
    </span>
  );
};

export const StateBadge: React.FC<{ state: string }> = ({ state }) => {
  const styles: Record<string, string> = {
    AUTHENTICATED: 'bg-teal-500/10 text-teal-300 border border-teal-500/25',
    ESCALATED: 'bg-amber-500/10 text-amber-300 border border-amber-500/25',
    ESCALATION_PENDING: 'bg-amber-500/10 text-amber-200 border border-amber-500/20',
    DISPUTED: 'bg-rose-500/10 text-rose-300 border border-rose-500/25',
    TERMINATED: 'bg-slate-800/80 text-slate-400 border border-slate-700',
  };
  return (
    <span className={`px-2 py-0.5 rounded text-xs font-mono ${styles[state] || 'bg-sky-500/10 text-sky-300 border border-sky-500/25'}`}>
      {state}
    </span>
  );
};
