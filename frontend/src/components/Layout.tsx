import React from 'react';
import {
  Activity,
  AlertTriangle,
  CheckCircle2,
  Cpu,
  FlaskConical,
  LayoutDashboard,
  Network,
  Radio,
  Search,
  ShieldAlert,
  ShieldCheck,
} from 'lucide-react';

export type PageId =
  | 'overview'
  | 'live'
  | 'investigate'
  | 'graph'
  | 'incidents'
  | 'evaluation'
  | 'redteam'
  | 'performance';

interface LayoutProps {
  activePage: PageId;
  onNavigate: (page: PageId) => void;
  healthStatus: { status: string; policy_version?: string } | null;
  children: React.ReactNode;
}

const NAV_ITEMS: { id: PageId; label: string; icon: React.FC<{ className?: string }> }[] = [
  { id: 'overview', label: 'Overview', icon: LayoutDashboard },
  { id: 'live', label: 'Live Call Monitoring', icon: Radio },
  { id: 'investigate', label: 'Call Investigation', icon: Search },
  { id: 'graph', label: 'Policy Graph Explorer', icon: Network },
  { id: 'incidents', label: 'Violations & Incidents', icon: AlertTriangle },
  { id: 'evaluation', label: 'Evaluation Center', icon: FlaskConical },
  { id: 'redteam', label: 'Red Team Testing', icon: ShieldAlert },
  { id: 'performance', label: 'Performance', icon: Cpu },
];

export const Layout: React.FC<LayoutProps> = ({
  activePage,
  onNavigate,
  healthStatus,
  children,
}) => {
  return (
    <div className="min-h-screen flex bg-navy-950 text-slate-100">
      <aside className="w-64 shrink-0 border-r border-navy-800 bg-navy-900 flex flex-col">
        <div className="px-5 py-4 border-b border-navy-800 flex items-center gap-3">
          <div className="p-2 rounded-lg bg-teal-500/10 border border-teal-500/30">
            <ShieldCheck className="w-5 h-5 text-teal-400" />
          </div>
          <div>
            <div className="text-sm font-semibold tracking-wide text-slate-100">VOXGUARD</div>
            <div className="text-[11px] text-slate-400">Runtime Safety Control Plane</div>
          </div>
        </div>

        <nav className="flex-1 p-3 space-y-1">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            const active = activePage === item.id;
            return (
              <button
                key={item.id}
                onClick={() => onNavigate(item.id)}
                className={`w-full flex items-center gap-3 px-3 py-2.5 rounded-md text-sm transition-colors text-left ${
                  active
                    ? 'bg-sky-500/15 text-sky-300 border border-sky-500/30 font-medium'
                    : 'text-slate-400 hover:text-slate-200 hover:bg-navy-850 border border-transparent'
                }`}
              >
                <Icon className="w-4 h-4 shrink-0" />
                <span>{item.label}</span>
              </button>
            );
          })}
        </nav>

        <div className="p-4 border-t border-navy-800 text-xs space-y-1.5">
          <div className="flex items-center justify-between text-slate-400">
            <span>Engine Status</span>
            <span className="flex items-center gap-1.5 font-mono text-teal-300">
              <CheckCircle2 className="w-3.5 h-3.5" />
              {healthStatus?.status === 'healthy' ? 'ONLINE' : 'CHECK'}
            </span>
          </div>
          <div className="flex items-center justify-between text-slate-400">
            <span>Policy Graph</span>
            <span className="font-mono text-sky-300">{healthStatus?.policy_version || 'v1.0.0'}</span>
          </div>
          <div className="flex items-center justify-between text-slate-500 pt-1">
            <span>Mode</span>
            <span className="font-mono">Deterministic</span>
          </div>
        </div>
      </aside>

      <div className="flex-1 flex flex-col min-w-0">
        <header className="h-14 border-b border-navy-800 bg-navy-900/70 px-6 flex items-center justify-between">
          <div className="flex items-center gap-2 text-sm text-slate-300">
            <Activity className="w-4 h-4 text-teal-400" />
            <span className="font-medium">
              {NAV_ITEMS.find((n) => n.id === activePage)?.label}
            </span>
          </div>
          <div className="text-xs text-slate-400 font-mono">
            Credit &amp; Collections Voice Agent Verification • Synthetic Sandbox
          </div>
        </header>

        <main className="flex-1 p-6 overflow-y-auto">{children}</main>
      </div>
    </div>
  );
};
