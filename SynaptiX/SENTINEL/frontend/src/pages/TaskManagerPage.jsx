import React, { useEffect, useState } from 'react';
import { RefreshCw, XCircle } from 'lucide-react';
import { api } from '../services/api';

export default function TaskManagerPage({ onConfirmation, onNotify }) {
  const [summary, setSummary] = useState(null);
  const [procData, setProcData] = useState({ processes: [], note: '' });
  const [sortBy, setSortBy] = useState('memory');
  const [loading, setLoading] = useState(false);

  const load = async (sort = sortBy) => {
    setLoading(true);
    try {
      const [s, p] = await Promise.all([
        api.systemSummary(),
        api.systemProcesses(sort, 30),
      ]);
      if (s.success) setSummary(s.data);
      if (p.success) setProcData(p.data);
      if (!s.success) onNotify?.(s.result, 'error');
    } catch (e) {
      onNotify?.(e.message, 'error');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load(sortBy);
    const processId = setInterval(() => load(sortBy), 6000);
    const metricsId = setInterval(async () => {
      try { const res = await api.systemSummary(); if (res.success) setSummary(res.data); } catch { /* retain last known reading */ }
    }, 2000);
    return () => { clearInterval(processId); clearInterval(metricsId); };
  }, [sortBy]);

  const handleKill = async (proc) => {
    try {
      const res = await api.killProcess(proc.pid, proc.name, false);
      if (res.status === 'confirmation_required' && res.data) {
        onConfirmation?.(res.data);
      } else {
        onNotify?.(res.result, res.success ? 'success' : 'error');
      }
    } catch (e) {
      onNotify?.(e.message, 'error');
    }
  };

  return (
    <div className="stack">
      <div className="page-header">
        <div>
          <h1 className="page-title">Task Manager</h1>
          <p className="page-subtitle">Real measured CPU, RAM, storage, hardware, and running processes.</p>
        </div>
        <div className="row">
          <select className="select" style={{ width: 150 }} value={sortBy} onChange={(e) => setSortBy(e.target.value)}>
            <option value="memory">Sort by RAM</option>
            <option value="cpu">Sort by CPU</option>
          </select>
          <button type="button" className="btn" onClick={() => load()} disabled={loading}>
            <RefreshCw size={14} /> Refresh
          </button>
        </div>
      </div>

      {summary && (
        <div className="grid-3">
          <div className="card">
            <div className="stat-label">CPU</div>
            <div className="stat-value">{summary.cpu?.usage_percent != null ? `${summary.cpu.usage_percent}%` : 'Unsupported'}</div>
            <div className="stat-meta">
              Cores: {summary.cpu?.cores_logical ?? '—'}
              {summary.cpu?.frequency_mhz ? ` • ${summary.cpu.frequency_mhz} MHz` : ''}
            </div>
            <div className="muted" style={{ fontSize: 11.5, marginTop: 6 }}>{summary.cpu?.temperature_note}</div>
          </div>
          <div className="card">
            <div className="stat-label">Memory (RAM)</div>
            <div className="stat-value">{summary.memory?.usage_percent ?? '—'}%</div>
            <div className="stat-meta">
              Used: {summary.memory?.used_gb} GB • Free: {summary.memory?.available_gb} GB • Total: {summary.memory?.total_gb} GB
            </div>
          </div>
          <div className="card">
            <div className="stat-label">Network & Hardware</div>
            <div className="stat-meta" style={{ marginTop: 6 }}>
              <div>{summary.hardware?.processor || summary.hardware?.machine}</div>
              <div>OS: {summary.hardware?.system} {summary.hardware?.release}</div>
              <div>
                {summary.network?.bytes_recv_mb != null
                  ? `Net: ${summary.network.bytes_recv_mb} MB in / ${summary.network.bytes_sent_mb} MB out`
                  : summary.network?.note}
              </div>
            </div>
          </div>
        </div>
      )}

      {summary?.storage?.length > 0 && (
        <div className="card-white">
          <div className="card-title">Storage Drives</div>
          <div className="grid-3">
            {summary.storage.map((d) => (
              <div key={d.mount} className="card">
                <div className="row" style={{ justifyContent: 'space-between' }}>
                  <strong>{d.mount}</strong>
                  <span className="badge">{d.usage_percent}% used</span>
                </div>
                <div className="stat-meta">{d.free_gb} GB free of {d.total_gb} GB</div>
                <div className="progress-track">
                  <div className={`progress-fill ${d.usage_percent > 90 ? 'high' : ''}`} style={{ width: `${d.usage_percent}%` }} />
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      <div className="card-white">
        <div className="card-title">
          <span>Running Processes ({procData.processes?.length || 0})</span>
          <span className="mono muted" style={{ fontWeight: 400 }}>{procData.source}</span>
        </div>
        {procData.note && <div className="muted" style={{ fontSize: 12, marginBottom: 10 }}>{procData.note}</div>}
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>PID</th>
                <th>Name</th>
                <th>Memory (MB)</th>
                <th>CPU %</th>
                <th>Action</th>
              </tr>
            </thead>
            <tbody>
              {(procData.processes || []).map((p) => (
                <tr key={p.pid}>
                  <td className="mono">{p.pid}</td>
                  <td>{p.name}</td>
                  <td>{p.memory_mb}</td>
                  <td>{p.cpu_percent != null ? `${p.cpu_percent}%` : '—'}</td>
                  <td>
                    <button type="button" className="btn btn-danger btn-sm" onClick={() => handleKill(p)}>
                      <XCircle size={13} /> End
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
