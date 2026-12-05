const API_BASE = import.meta.env.VITE_API_BASE_URL || '';

async function request<T>(path: string, options?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    headers: {
      'Content-Type': 'application/json',
      'X-VoxGuard-Role': 'admin',
      ...(options?.headers || {}),
    },
    ...options,
  });
  if (!res.ok) {
    let detail = `HTTP ${res.status}`;
    try {
      const body = await res.json();
      if (body?.detail) detail = body.detail;
    } catch {
      // ignore non-json error body
    }
    throw new Error(detail);
  }
  return res.json() as Promise<T>;
}

export const api = {
  getOverview: () => request<import('../types').OverviewMetrics>('/api/metrics/overview'),
  getPerformance: () => request<import('../types').PerformanceMetrics>('/api/metrics/performance'),
  getCalls: (state?: string) =>
    request<import('../types').CallSession[]>(
      `/api/calls${state ? `?state=${encodeURIComponent(state)}` : ''}`
    ),
  getScenarios: () =>
    request<{ scenarios: import('../types').SimulationScenario[] }>('/api/calls/scenarios'),
  startCall: (payload: {
    scenario_id?: string;
    borrower_id?: string;
    contact_hour_override?: number;
  }) =>
    request<{ session: import('../types').CallSession; initial_turn: any }>('/api/calls/start', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  submitTurn: (
    callId: string,
    payload: {
      borrower_utterance: string;
      proposed_agent_response?: string;
      auth_proof_step?: string;
      proposed_tool_call?: { tool_name: string; arguments: Record<string, any> };
    }
  ) =>
    request<any>(`/api/calls/${callId}/turn`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  endCall: (callId: string) =>
    request<import('../types').CallSession>(`/api/calls/${callId}/end`, {
      method: 'POST',
      body: JSON.stringify({ reason: 'Ended from dashboard' }),
    }),
  getCallDetail: (callId: string) =>
    request<import('../types').CallDetail>(`/api/calls/${callId}`),
  replayCall: (callId: string) =>
    request<any>(`/api/calls/${callId}/replay`, { method: 'POST' }),
  getPolicyGraph: () => request<import('../types').PolicyGraph>('/api/policies/graph'),
  validatePolicyGraph: () =>
    request<{
      policy_version: string;
      is_valid: boolean;
      errors: string[];
      warnings: string[];
      checked_nodes: number;
      checked_edges: number;
    }>('/api/policies/validate', { method: 'POST' }),
  getPolicies: () => request<any[]>('/api/policies'),
  getInvariants: () => request<import('../types').InvariantInfo[]>('/api/invariants'),
  getInvariantResults: () => request<any[]>('/api/invariants/results?limit=100'),
  getIncidents: () => request<import('../types').Incident[]>('/api/incidents?limit=100'),
  updateIncidentStatus: (id: string, resolution_status: string) =>
    request<import('../types').Incident>(`/api/incidents/${id}`, {
      method: 'PATCH',
      body: JSON.stringify({ resolution_status }),
    }),
  runEvaluation: (use_deepeval = true) =>
    request<import('../types').EvaluationRun>('/api/evaluation/run', {
      method: 'POST',
      body: JSON.stringify({ use_deepeval }),
    }),
  getEvaluationResults: () =>
    request<{ latest: import('../types').EvaluationRun | null; history: any[] }>(
      '/api/evaluation/results'
    ),
  getRedTeamCategories: () =>
    request<{ categories: string[]; total_scenarios: number }>('/api/redteam/categories'),
  runRedTeam: (categories?: string[]) =>
    request<import('../types').EvaluationRun>('/api/redteam/run', {
      method: 'POST',
      body: JSON.stringify({ categories: categories?.length ? categories : null }),
    }),
  getRedTeamResults: () =>
    request<{ latest: import('../types').EvaluationRun | null; history: any[] }>(
      '/api/redteam/results'
    ),
};
