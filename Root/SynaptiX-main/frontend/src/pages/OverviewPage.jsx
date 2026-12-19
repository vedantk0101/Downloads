import React, { useEffect, useState } from 'react';
import { RefreshCw, Cpu, HardDrive, Battery, Activity, ShieldCheck, Server } from 'lucide-react';
import { api } from '../services/api';

function formatUptime(sec) {
  if (sec == null) return 'Unavailable';
  const h = Math.floor(sec / 3600);
  const m = Math.floor((sec % 3600) / 60);
  return `${h}h ${m}m`;
}

export default function OverviewPage({ health, onNavigate, onNotify }) {
  const [sys, setSys] = useState(null);
  const [activity, setActivity] = useState([]);
  const [perms, setPerms] = useState([]);
  const [loading, setLoading] = useState(false);

  const load = async () => {
    setLoading(true);
    try {
      const [sysRes, actRes, permRes] = await Promise.all([
        api.systemSummary().catch(() => null),
        api.listActivity(8).catch(() => null),
        api.listPermissions().catch(() => null),
      ]);
      if (sysRes?.success) setSys(sysRes.data);
      if (actRes?.success) setActivity(actRes.data.activities || []);
      if (permRes?.success) setPerms(permRes.data.permissions || []);
    } catch (e) {
      onNotify?.(e.message, 'error');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
    const id = setInterval(load, 10000);
    const telemetryId = setInterval(async () => {
      try {
        const res = await api.systemSummary();
        if (res?.success) setSys(res.data);
      } catch { /* companion health is shown separately */ }
    }, 2000);
    return () => { clearInterval(id); clearInterval(telemetryId); };
  }, []);

  const cpuPct = sys?.cpu?.usage_percent;
  const ramPct = sys?.memory?.usage_percent;
  const primaryDrive = sys?.storage?.[0];
  const bat = sys?.battery;
  const compOk = health?.companion?.status === 'ok';
  const grantedCount = perms.filter((p) => p.granted).length;

  return (
    <div className="stack">
      <div className="page-header">
        <div>
          <h1 className="page-title">Overview</h1>
          <p className="page-subtitle">Real-time system health, companion status, permissions, and recent activity.</p>
        </div>
        <button type="button" className="btn" onClick={load} disabled={loading}>
          <RefreshCw size={14} /> Refresh
        </button>
      </div>

      <div className="grid-4">
        <div className="card">
          <div className="row" style={{ justifyContent: 'space-between', marginBottom: 6 }}>
            <span className="stat-label">CPU Usage</span>
            <Cpu size={16} color="var(--accent)" />
          </div>
          <div className="stat-value">{cpuPct != null ? `${cpuPct}%` : '—'}</div>
          <div className="stat-meta">{sys?.cpu?.cores_logical ? `${sys.cpu.cores_logical} logical cores` : (compOk ? 'Measuring...' : 'Companion offline')}</div>
          {cpuPct != null && (
            <div className="progress-track">
              <div className={`progress-fill ${cpuPct > 85 ? 'high' : ''}`} style={{ width: `${Math.min(100, cpuPct)}%` }} />
            </div>
          )}
        </div>

        <div className="card">
          <div className="row" style={{ justifyContent: 'space-between', marginBottom: 6 }}>
            <span className="stat-label">RAM Usage</span>
            <Activity size={16} color="var(--accent)" />
          </div>
          <div className="stat-value">{ramPct != null ? `${ramPct}%` : '—'}</div>
          <div className="stat-meta">
            {sys?.memory?.supported
              ? `${sys.memory.used_gb} / ${sys.memory.total_gb} GB`
              : 'Companion offline'}
          </div>
          {ramPct != null && (
            <div className="progress-track">
              <div className={`progress-fill ${ramPct > 85 ? 'high' : ''}`} style={{ width: `${Math.min(100, ramPct)}%` }} />
            </div>
          )}
        </div>

        <div className="card">
          <div className="row" style={{ justifyContent: 'space-between', marginBottom: 6 }}>
            <span className="stat-label">Primary Storage</span>
            <HardDrive size={16} color="var(--accent)" />
          </div>
          <div className="stat-value">{primaryDrive ? `${primaryDrive.free_gb} GB` : '—'}</div>
          <div className="stat-meta">
            {primaryDrive ? `free on ${primaryDrive.mount} (${primaryDrive.usage_percent}% used)` : 'Companion offline'}
          </div>
          {primaryDrive && (
            <div className="progress-track">
              <div className={`progress-fill ${primaryDrive.usage_percent > 90 ? 'high' : ''}`} style={{ width: `${primaryDrive.usage_percent}%` }} />
            </div>
          )}
        </div>

        <div className="card">
          <div className="row" style={{ justifyContent: 'space-between', marginBottom: 6 }}>
            <span className="stat-label">Battery & Power</span>
            <Battery size={16} color="var(--accent)" />
          </div>
          <div className="stat-value">
            {bat?.supported ? `${bat.percent}%` : 'N/A'}
          </div>
          <div className="stat-meta">
            {bat?.supported
              ? (bat.power_plugged ? 'Charging / AC power' : 'On battery')
              : (bat?.reason || 'No battery detected')}
          </div>
        </div>
      </div>

      <div className="grid-2">
        <div className="card-white">
          <div className="card-title">
            <span className="row"><Server size={16} color="var(--accent)" /> System & Services</span>
            <button type="button" className="btn btn-sm" onClick={() => onNavigate('settings')}>Configure</button>
          </div>
          <div className="stack" style={{ gap: 10 }}>
            <div className="row" style={{ justifyContent: 'space-between' }}>
              <span className="muted">Groq Cloud AI</span>
              <span className={`badge ${health?.groq?.configured ? 'badge-success' : 'badge-warning'}`}>
                {health?.groq?.configured ? health.groq.model : 'API Key Not Set'}
              </span>
            </div>
            <div className="row" style={{ justifyContent: 'space-between' }}>
              <span className="muted">Windows Companion</span>
              <span className={`badge ${compOk ? 'badge-success' : 'badge-danger'}`}>
                {compOk ? 'Connected' : 'Offline'}
              </span>
            </div>
            <div className="row" style={{ justifyContent: 'space-between' }}>
              <span className="muted">Host / OS</span>
              <span>{sys?.hardware ? `${sys.hardware.hostname} (${sys.hardware.system} ${sys.hardware.release})` : '—'}</span>
            </div>
            <div className="row" style={{ justifyContent: 'space-between' }}>
              <span className="muted">Uptime</span>
              <span>{formatUptime(sys?.uptime_seconds)}</span>
            </div>
            <div className="row" style={{ justifyContent: 'space-between' }}>
              <span className="muted">Metrics Source</span>
              <span className="mono">{sys?.source || '—'}</span>
            </div>
          </div>
        </div>

        <div className="card-white">
          <div className="card-title">
            <span className="row"><ShieldCheck size={16} color="var(--accent)" /> Permissions Status</span>
            <button type="button" className="btn btn-sm" onClick={() => onNavigate('permissions')}>Manage</button>
          </div>
          <div className="stack" style={{ gap: 8 }}>
            <div className="muted" style={{ fontSize: 12.5 }}>{grantedCount} of {perms.length || 5} categories enabled</div>
            {perms.map((p) => (
              <div key={p.category} className="row" style={{ justifyContent: 'space-between' }}>
                <span>{p.label}</span>
                <span className={`badge ${p.granted ? 'badge-success' : 'badge-danger'}`}>
                  {p.granted ? 'Granted' : 'Disabled'}
                </span>
              </div>
            ))}
          </div>
        </div>
      </div>

      <div className="card-white">
        <div className="card-title">
          <span>Recent Activity</span>
          <button type="button" className="btn btn-sm" onClick={() => onNavigate('activity')}>View All</button>
        </div>
        {activity.length === 0 ? (
          <div className="empty-state">No operations recorded yet.</div>
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Action</th>
                  <th>Source</th>
                  <th>Summary</th>
                  <th>Status</th>
                </tr>
              </thead>
              <tbody>
                {activity.map((a) => (
                  <tr key={a.id}>
                    <td className="mono">{a.action_type}</td>
                    <td>{a.source}</td>
                    <td>{a.summary}</td>
                    <td>
                      <span className={`badge ${a.status === 'completed' ? 'badge-success' : a.status === 'failed' ? 'badge-danger' : 'badge-warning'}`}>
                        {a.status}
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
