import React from 'react';
import {
  LayoutDashboard,
  MessageSquare,
  Cpu,
  Monitor,
  Globe,
  FolderOpen,
  Code2,
  Brain,
  Activity,
  Gauge,
  ShieldCheck,
  Settings,
  Shield,
  Laptop,
} from 'lucide-react';

export const NAV_ITEMS = [
  { id: 'overview', label: 'Overview', icon: LayoutDashboard },
  { id: 'workspace', label: 'AI Workspace', icon: MessageSquare },
  { id: 'task-manager', label: 'Task Manager', icon: Cpu },
  { id: 'control', label: 'Computer Control', icon: Monitor },
  { id: 'browser', label: 'Browser Automation', icon: Globe },
  { id: 'files', label: 'Files & Projects', icon: FolderOpen },
  { id: 'developer', label: 'Developer Tools', icon: Code2 },
  { id: 'brain', label: 'Brain', icon: Brain },
  { id: 'auth-pc', label: 'Auth PC', icon: Laptop },
  { id: 'memory', label: 'Memory Center', icon: Brain },
  { id: 'activity', label: 'Live Activity', icon: Activity },
  { id: 'benchmark', label: 'Benchmark Lab', icon: Gauge },
  { id: 'permissions', label: 'Devices & Permissions', icon: ShieldCheck },
  { id: 'settings', label: 'Settings', icon: Settings },
];

export default function Sidebar({ activePage, onSelect, health, onSignOut, user }) {
  const compOk = health?.companion?.status === 'ok';
  const groqOk = health?.groq?.configured;
  return (
    <aside className="sidebar">
      <div className="brand">
        <div className="brand-mark">
          <span className="brand-monogram">SH</span>
        </div>
        <div className="brand-text">
          <div className="brand-title">SynaptiX Harness</div>
          <div className="brand-sub">Intelligent execution system</div>
        </div>
      </div>

      <nav className="nav-list" aria-label="Primary navigation">
        {NAV_ITEMS.map(({ id, label, icon: Icon }) => (
          <button
            key={id}
            type="button"
            className={`nav-item ${activePage === id ? 'active' : ''}`}
            onClick={() => onSelect(id)}
          >
            <Icon size={17} strokeWidth={activePage === id ? 2.2 : 1.9} />
            <span className="nav-label">{label}</span>
          </button>
        ))}
      </nav>

      <div className="sidebar-footer">
        {user && <div className="sidebar-account"><span>{(user.displayName || user.email || 'S').slice(0,1).toUpperCase()}</span><div><b>{user.displayName || 'Signed in'}</b><small>{user.email}</small></div><button type="button" onClick={onSignOut} title="Sign out">↗</button></div>}
        <div className="row" style={{ justifyContent: 'space-between' }}>
          <span>Groq Cloud</span>
          <span className={`badge ${groqOk ? 'badge-success' : 'badge-warning'}`}>
            {groqOk ? 'Ready' : 'Key Needed'}
          </span>
        </div>
        <div className="row" style={{ justifyContent: 'space-between' }}>
          <span>Companion</span>
          <span className={`badge ${compOk ? 'badge-success' : 'badge-danger'}`}>
            {compOk ? 'Online' : 'Offline'}
          </span>
        </div>
      </div>
    </aside>
  );
}
