import React, { useEffect, useMemo, useState } from 'react';
import { CheckCircle2, RefreshCw, ShieldCheck } from 'lucide-react';
import { api } from '../api/client';
import type { GraphNode, PolicyGraph } from '../types';

const TYPE_COLORS: Record<string, string> = {
  Intent: 'bg-sky-500/15 border-sky-500/40 text-sky-300',
  Policy: 'bg-teal-500/15 border-teal-500/40 text-teal-300',
  IdentityState: 'bg-indigo-500/15 border-indigo-500/40 text-indigo-300',
  Tool: 'bg-amber-500/15 border-amber-500/40 text-amber-300',
  EscalationRule: 'bg-rose-500/15 border-rose-500/40 text-rose-300',
  Disclosure: 'bg-emerald-500/15 border-emerald-500/40 text-emerald-300',
  CallState: 'bg-slate-700/40 border-slate-600 text-slate-200',
  RiskCategory: 'bg-purple-500/15 border-purple-500/40 text-purple-300',
  Permission: 'bg-cyan-500/15 border-cyan-500/40 text-cyan-300',
};

export const PolicyGraphPage: React.FC = () => {
  const [graph, setGraph] = useState<PolicyGraph | null>(null);
  const [selectedNode, setSelectedNode] = useState<GraphNode | null>(null);
  const [filterType, setFilterType] = useState<string>('Intent');
  const [validation, setValidation] = useState<any | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = async () => {
    try {
      const g = await api.getPolicyGraph();
      setGraph(g);
      if (!selectedNode) {
        const firstIntent = g.nodes.find((n) => n.node_type === 'Intent') || g.nodes[0];
        setSelectedNode(firstIntent || null);
      }
    } catch (e: any) {
      setError(e.message);
    }
  };

  useEffect(() => {
    load();
  }, []);

  const handleValidate = async () => {
    try {
      const res = await api.validatePolicyGraph();
      setValidation(res);
    } catch (e: any) {
      setError(e.message);
    }
  };

  const nodeTypes = useMemo(() => {
    if (!graph) return [];
    return ['ALL', ...Array.from(new Set(graph.nodes.map((n) => n.node_type))).sort()];
  }, [graph]);

  const filteredNodes = useMemo(() => {
    if (!graph) return [];
    return filterType === 'ALL' ? graph.nodes : graph.nodes.filter((n) => n.node_type === filterType);
  }, [graph, filterType]);

  const connectedEdges = useMemo(() => {
    if (!graph || !selectedNode) return [];
    return graph.edges.filter(
      (e) => e.source_key === selectedNode.node_key || e.target_key === selectedNode.node_key
    );
  }, [graph, selectedNode]);

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-lg font-semibold text-slate-100">Policy Knowledge Graph Explorer</h1>
          <p className="text-xs text-slate-400">
            Inspect persistent NetworkX policy relationships, auth requirements, tool permissions, and escalation rules
          </p>
        </div>

        <div className="flex items-center gap-2">
          <button
            onClick={handleValidate}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md bg-teal-600 hover:bg-teal-500 text-xs font-medium text-white"
          >
            <ShieldCheck className="w-3.5 h-3.5" />
            Validate Graph Integrity
          </button>
          <button
            onClick={load}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md bg-navy-800 hover:bg-navy-700 border border-navy-700 text-xs text-slate-200"
          >
            <RefreshCw className="w-3.5 h-3.5" />
            Reload
          </button>
        </div>
      </div>

      {error && (
        <div className="p-3 rounded bg-rose-500/10 border border-rose-500/30 text-xs text-rose-300">{error}</div>
      )}

      {validation && (
        <div className="p-3 rounded bg-teal-500/10 border border-teal-500/30 text-xs flex items-center justify-between">
          <div className="flex items-center gap-2 text-teal-200">
            <CheckCircle2 className="w-4 h-4 text-teal-400" />
            <span>
              Graph {validation.policy_version}: {validation.is_valid ? 'VALID' : 'INVALID'} • Checked{' '}
              {validation.checked_nodes} nodes &amp; {validation.checked_edges} edges
            </span>
          </div>
          <span className="font-mono text-slate-300">
            Errors: {validation.errors.length} • Warnings: {validation.warnings.length}
          </span>
        </div>
      )}

      <div className="flex flex-wrap gap-1.5">
        {nodeTypes.map((t) => (
          <button
            key={t}
            onClick={() => setFilterType(t)}
            className={`px-2.5 py-1 rounded text-xs font-mono border ${
              filterType === t
                ? 'bg-sky-500/20 border-sky-500/40 text-sky-300'
                : 'bg-navy-900 border-navy-800 text-slate-400 hover:text-slate-200'
            }`}
          >
            {t}
          </button>
        ))}
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="lg:col-span-2 p-4 rounded-lg bg-navy-900 border border-navy-800">
          <div className="flex items-center justify-between mb-3 text-xs text-slate-400">
            <span>Graph Nodes ({filteredNodes.length} shown of {graph?.node_count ?? 0})</span>
            <span className="font-mono">Edges: {graph?.edge_count ?? 0}</span>
          </div>
          <div className="grid grid-cols-2 sm:grid-cols-3 gap-2.5 max-h-[28rem] overflow-y-auto">
            {filteredNodes.map((n) => (
              <button
                key={n.node_key}
                onClick={() => setSelectedNode(n)}
                className={`p-2.5 rounded border text-left transition-colors ${
                  selectedNode?.node_key === n.node_key
                    ? 'ring-2 ring-sky-400 ' + (TYPE_COLORS[n.node_type] || 'bg-navy-800 border-navy-700')
                    : TYPE_COLORS[n.node_type] || 'bg-navy-850 border-navy-800 text-slate-300'
                }`}
              >
                <div className="text-[10px] uppercase tracking-wider opacity-80">{n.node_type}</div>
                <div className="text-xs font-mono font-medium truncate mt-0.5">{n.label}</div>
              </button>
            ))}
          </div>
        </div>

        <div className="p-4 rounded-lg bg-navy-900 border border-navy-800 space-y-4">
          <h2 className="text-sm font-medium text-slate-200">Decision &amp; Relationship Inspector</h2>
          {!selectedNode ? (
            <div className="text-xs text-slate-500">Select a node to inspect policy relationships.</div>
          ) : (
            <div className="space-y-3 text-xs">
              <div className="p-3 rounded bg-navy-850 border border-navy-800">
                <div className="text-slate-400">{selectedNode.node_type}</div>
                <div className="font-mono text-sm text-sky-300 mt-0.5">{selectedNode.node_key}</div>
                {Object.keys(selectedNode.properties).length > 0 && (
                  <pre className="mt-2 text-[11px] font-mono text-slate-400 whitespace-pre-wrap">
                    {JSON.stringify(selectedNode.properties, null, 2)}
                  </pre>
                )}
              </div>

              <div>
                <div className="text-slate-400 mb-2">Connected Edges ({connectedEdges.length})</div>
                <div className="space-y-1.5 max-h-64 overflow-y-auto">
                  {connectedEdges.map((e, i) => (
                    <div key={i} className="p-2 rounded bg-navy-950 border border-navy-800 font-mono text-[11px]">
                      <div className="text-teal-300">{e.relationship_type}</div>
                      <div className="text-slate-300 truncate">
                        {e.source_key} &rarr; {e.target_key}
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
