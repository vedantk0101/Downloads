import React, { useEffect, useState } from 'react';
import { ShieldCheck, OctagonX, PlayCircle } from 'lucide-react';
import { api } from '../services/api';

export default function DevicesPermissionsPage({ onConfirmation, onNotify, onHealthRefresh }) {
  const [perms, setPerms] = useState([]);
  const [pending, setPending] = useState([]);
  const [stopState, setStopState] = useState({ stopped: false });

  const load = async () => {
    try {
      const res = await api.listPermissions();
      if (res.success) {
        setPerms(res.data.permissions || []);
        setPending(res.data.pending_confirmations || []);
        setStopState(res.data.emergency_stop || { stopped: false });
      }
    } catch (e) {
      onNotify?.(e.message, 'error');
    }
  };

  useEffect(() => { load(); }, []);

  const toggle = async (p) => {
    try {
      const res = await api.updatePermission(p.category, {
        granted: !p.granted,
        scope: p.scope,
        ask_for_sensitive: p.ask_for_sensitive,
      });
      if (res.success) {
        onNotify?.(`${p.label} ${!p.granted ? 'enabled' : 'revoked'}.`, 'success');
        load();
      }
    } catch (e) {
      onNotify?.(e.message, 'error');
    }
  };

  const toggleStop = async () => {
    try {
      const res = stopState.stopped ? await api.emergencyReset() : await api.emergencyStop();
      onNotify?.(res.result, 'warning');
      load();
      onHealthRefresh?.();
    } catch (e) {
      onNotify?.(e.message, 'error');
    }
  };

  return (
    <div className="stack">
      <div className="page-header">
        <div>
          <h1 className="page-title">Devices & Permissions</h1>
          <p className="page-subtitle">Granular access control across all five capability categories and Emergency Stop.</p>
        </div>
        <button type="button" className={`btn ${stopState.stopped ? 'btn-primary' : 'btn-danger'}`} onClick={toggleStop}>
          {stopState.stopped ? <PlayCircle size={15} /> : <OctagonX size={15} />}
          {stopState.stopped ? 'Clear Emergency Stop' : 'Trigger Emergency Stop'}
        </button>
      </div>

      <div className="card-white stack">
        <div className="card-title"><span className="row"><ShieldCheck size={16} color="var(--accent)" /> Permission Categories</span></div>
        {perms.map((p) => (
          <div key={p.category} className="row" style={{ justifyContent: 'space-between', padding: '10px 0', borderBottom: '1px solid var(--border)' }}>
            <div>
              <div style={{ fontWeight: 600 }}>{p.label}</div>
              <div className="muted" style={{ fontSize: 12.5 }}>{p.description}</div>
              <div className="mono muted" style={{ fontSize: 11, marginTop: 2 }}>Scope: {p.scope}</div>
            </div>
            <label className="toggle" title={`Toggle ${p.label}`}>
              <input type="checkbox" checked={p.granted} onChange={() => toggle(p)} />
              <span className="toggle-slider" />
            </label>
          </div>
        ))}
      </div>

      {pending.length > 0 && (
        <div className="card-white">
          <div className="card-title">Pending Confirmations ({pending.length})</div>
          {pending.map((item) => (
            <div key={item.confirmation_id} className="row" style={{ justifyContent: 'space-between', padding: '8px 0' }}>
              <span>{item.summary}</span>
              <button type="button" className="btn btn-primary btn-sm" onClick={() => onConfirmation?.(item)}>Review</button>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
