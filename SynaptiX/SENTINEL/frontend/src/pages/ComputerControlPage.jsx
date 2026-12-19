import React, { useEffect, useState } from 'react';
import { RefreshCw, Play, Camera, Settings, AppWindow } from 'lucide-react';
import { api } from '../services/api';

export default function ComputerControlPage({ onNotify }) {
  const [apps, setApps] = useState([]);
  const [appQuery, setAppQuery] = useState('');
  const [catalog, setCatalog] = useState([]);
  const [catFilter, setCatFilter] = useState('');
  const [windows, setWindows] = useState([]);
  const [busy, setBusy] = useState(false);

  const loadApps = async (refresh = false, q = appQuery) => {
    setBusy(true);
    try {
      const res = await api.listApps(q, refresh);
      if (res.success) setApps(res.data.apps || []);
      else onNotify?.(res.result, 'error');
    } catch (e) {
      onNotify?.(e.message, 'error');
    } finally {
      setBusy(false);
    }
  };

  const loadSettings = async () => {
    try {
      const res = await api.settingsCatalog();
      if (res.success) setCatalog(res.data.items || []);
    } catch {
      // companion may be offline
    }
  };

  const loadWindows = async () => {
    try {
      const res = await api.windowControl({ action: 'list' });
      if (res.success) setWindows(res.data.windows || []);
    } catch {
      // ignore
    }
  };

  useEffect(() => {
    loadApps(false, '');
    loadSettings();
    loadWindows();
  }, []);

  const launch = async (name) => {
    try {
      const res = await api.launchApp(name);
      onNotify?.(res.result, res.success ? 'success' : 'error');
    } catch (e) {
      onNotify?.(e.message, 'error');
    }
  };

  const openSetting = async (dest) => {
    try {
      const res = await api.openWindowsSetting(dest);
      onNotify?.(res.result, res.success ? 'success' : 'error');
    } catch (e) {
      onNotify?.(e.message, 'error');
    }
  };

  const winAct = async (action, hwnd = undefined) => {
    try {
      const res = await api.windowControl({ action, hwnd });
      onNotify?.(res.result, res.success ? 'success' : 'error');
      if (action === 'close') loadWindows();
    } catch (e) {
      onNotify?.(e.message, 'error');
    }
  };

  const categories = [...new Set(catalog.map((c) => c.category))];
  const visibleSettings = catFilter ? catalog.filter((c) => c.category === catFilter) : catalog;

  return (
    <div className="stack">
      <div className="page-header">
        <div>
          <h1 className="page-title">Computer Control</h1>
          <p className="page-subtitle">Dynamic Windows application discovery, ms-settings navigation, window control, and screenshots.</p>
        </div>
        <div className="row">
          <button type="button" className="btn" onClick={() => winAct('screenshot')}>
            <Camera size={14} /> Screenshot
          </button>
          <button type="button" className="btn" onClick={() => loadApps(true)} disabled={busy}>
            <RefreshCw size={14} /> Re-index Apps
          </button>
        </div>
      </div>

      <div className="grid-2">
        <div className="card-white">
          <div className="card-title">
            <span className="row"><AppWindow size={16} color="var(--accent)" /> Installed Applications ({apps.length})</span>
          </div>
          <div className="row" style={{ marginBottom: 12, flexWrap: 'nowrap' }}>
            <input
              className="input"
              placeholder="Search discovered apps..."
              value={appQuery}
              onChange={(e) => setAppQuery(e.target.value)}
              onKeyDown={(e) => e.key === 'Enter' && loadApps(false, appQuery)}
            />
            <button type="button" className="btn btn-primary" onClick={() => loadApps(false, appQuery)}>Search</button>
          </div>
          <div style={{ maxHeight: 340, overflowY: 'auto' }}>
            {apps.length === 0 ? (
              <div className="empty-state">No apps indexed or companion offline.</div>
            ) : (
              <table>
                <thead>
                  <tr><th>Name</th><th>Source</th><th></th></tr>
                </thead>
                <tbody>
                  {apps.slice(0, 60).map((a) => (
                    <tr key={`${a.name}-${a.target}`}>
                      <td title={a.target}>{a.name}</td>
                      <td><span className="badge">{a.source}</span></td>
                      <td style={{ textAlign: 'right' }}>
                        <button type="button" className="btn btn-sm" onClick={() => launch(a.name)}>
                          <Play size={12} /> Open
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </div>
        </div>

        <div className="card-white">
          <div className="card-title">
            <span className="row"><Settings size={16} color="var(--accent)" /> Windows Settings ({visibleSettings.length})</span>
            <select className="select" style={{ width: 175 }} value={catFilter} onChange={(e) => setCatFilter(e.target.value)}>
              <option value="">All Categories</option>
              {categories.map((c) => <option key={c} value={c}>{c}</option>)}
            </select>
          </div>
          <div style={{ maxHeight: 380, overflowY: 'auto', display: 'flex', flexWrap: 'wrap', gap: 8 }}>
            {visibleSettings.map((item) => (
              <button key={item.uri} type="button" className="btn btn-sm" onClick={() => openSetting(item.uri)} title={item.uri}>
                {item.name}
              </button>
            ))}
          </div>
        </div>
      </div>

      <div className="card-white">
        <div className="card-title">
          <span>Open Windows ({windows.length})</span>
          <button type="button" className="btn btn-sm" onClick={loadWindows}><RefreshCw size={13} /> Refresh</button>
        </div>
        {windows.length === 0 ? (
          <div className="empty-state">No open windows reported (or companion offline).</div>
        ) : (
          <div className="table-wrap">
            <table>
              <thead><tr><th>Window Title</th><th>PID</th><th>Controls</th></tr></thead>
              <tbody>
                {windows.slice(0, 20).map((w) => (
                  <tr key={w.hwnd}>
                    <td>{w.title}</td>
                    <td className="mono">{w.pid}</td>
                    <td className="row">
                      <button type="button" className="btn btn-sm" onClick={() => winAct('focus', w.hwnd)}>Focus</button>
                      <button type="button" className="btn btn-sm" onClick={() => winAct('minimize', w.hwnd)}>Minimize</button>
                      <button type="button" className="btn btn-sm" onClick={() => winAct('maximize', w.hwnd)}>Maximize</button>
                      <button type="button" className="btn btn-danger btn-sm" onClick={() => winAct('close', w.hwnd)}>Close</button>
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
