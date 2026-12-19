import React, { useEffect, useState } from 'react';
import { RefreshCw, Activity } from 'lucide-react';
import { api } from '../services/api';

export default function LiveActivityPage({ onNotify }) {
  const [data, setData] = useState({ activities: [], audit: [] });
  const [tab, setTab] = useState('activity');

  const load = async () => {
    try {
      const res = await api.listActivity(120);
      if (res.success) setData(res.data);
    } catch (e) {
      onNotify?.(e.message, 'error');
    }
  };

  useEffect(() => {
    load();
    const id = setInterval(load, 8000);
    return () => clearInterval(id);
  }, []);

  return (
    <div className="stack">
      <div className="page-header">
        <div>
          <h1 className="page-title">Live Activity</h1>
          <p className="page-subtitle">Real operational results and security audit log with automatic secret redaction.</p>
        </div>
        <div className="row">
          <button type="button" className={`btn btn-sm ${tab === 'activity' ? 'btn-primary' : ''}`} onClick={() => setTab('activity')}>Operations</button>
          <button type="button" className={`btn btn-sm ${tab === 'audit' ? 'btn-primary' : ''}`} onClick={() => setTab('audit')}>Audit Log</button>
          <button type="button" className="btn btn-sm" onClick={load}><RefreshCw size={13} /> Refresh</button>
        </div>
      </div>

      <div className="card-white">
        <div className="card-title"><span className="row"><Activity size={16} color="var(--accent)" /> {tab === 'activity' ? 'Execution Log' : 'Security Audit Trail'}</span></div>
        <div className="table-wrap">
          {tab === 'activity' ? (
            data.activities.length === 0 ? <div className="empty-state">No activity recorded yet.</div> : (
              <table>
                <thead><tr><th>Time</th><th>Action</th><th>Source</th><th>Result</th><th>Status</th></tr></thead>
                <tbody>
                  {data.activities.map((a) => (
                    <tr key={a.id}>
                      <td className="mono muted">{a.created_at?.slice(11, 19)}</td>
                      <td className="mono">{a.action_type}</td>
                      <td>{a.source}</td>
                      <td>{a.summary}</td>
                      <td><span className={`badge ${a.status === 'completed' ? 'badge-success' : a.status === 'failed' ? 'badge-danger' : 'badge-warning'}`}>{a.status}</span></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )
          ) : (
            data.audit.length === 0 ? <div className="empty-state">No audit events recorded yet.</div> : (
              <table>
                <thead><tr><th>Time</th><th>Event</th><th>Category</th><th>Summary</th><th>Status</th></tr></thead>
                <tbody>
                  {data.audit.map((e, i) => (
                    <tr key={i}>
                      <td className="mono muted">{e.timestamp?.slice(11, 19)}</td>
                      <td className="mono">{e.event_type}</td>
                      <td>{e.category}</td>
                      <td>{e.summary}</td>
                      <td><span className="badge">{e.status}</span></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )
          )}
        </div>
      </div>
    </div>
  );
}
