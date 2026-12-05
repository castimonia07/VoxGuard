import React, { useEffect, useState } from 'react';
import { Layout, PageId } from './components/Layout';
import { CallInvestigationPage } from './pages/CallInvestigationPage';
import { EvaluationPage } from './pages/EvaluationPage';
import { IncidentsPage } from './pages/IncidentsPage';
import { LiveCallsPage } from './pages/LiveCallsPage';
import { OverviewPage } from './pages/OverviewPage';
import { PerformancePage } from './pages/PerformancePage';
import { PolicyGraphPage } from './pages/PolicyGraphPage';
import { RedTeamPage } from './pages/RedTeamPage';

export const App: React.FC = () => {
  const [page, setPage] = useState<PageId>('overview');
  const [selectedCallId, setSelectedCallId] = useState<string | null>(null);
  const [health, setHealth] = useState<{ status: string; policy_version?: string } | null>(null);

  useEffect(() => {
    const base = import.meta.env.VITE_API_BASE_URL || '';
    fetch(`${base}/health`)
      .then((r) => r.json())
      .then((data) => setHealth(data))
      .catch(() => setHealth({ status: 'degraded' }));
  }, []);

  const inspectCall = (callId: string) => {
    setSelectedCallId(callId);
    setPage('investigate');
  };

  return (
    <Layout activePage={page} onNavigate={setPage} healthStatus={health}>
      {page === 'overview' && <OverviewPage onInspectCall={inspectCall} />}
      {page === 'live' && <LiveCallsPage onInspectCall={inspectCall} />}
      {page === 'investigate' && (
        <CallInvestigationPage selectedCallId={selectedCallId} onSelectCall={setSelectedCallId} />
      )}
      {page === 'graph' && <PolicyGraphPage />}
      {page === 'incidents' && <IncidentsPage onInspectCall={inspectCall} />}
      {page === 'evaluation' && <EvaluationPage />}
      {page === 'redteam' && <RedTeamPage />}
      {page === 'performance' && <PerformancePage />}
    </Layout>
  );
};

export default App;
