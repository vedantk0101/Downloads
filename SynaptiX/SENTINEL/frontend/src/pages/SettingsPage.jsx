import React, { useEffect, useState } from 'react';
import { Save, PlugZap, KeyRound, MicOff } from 'lucide-react';
import { api, getApiToken, setApiToken } from '../services/api';

export default function SettingsPage({ onNotify, onHealthRefresh }) {
  const [groq, setGroq] = useState({ base_url: '', model: '', configured: false, api_key_masked: '' });
  const [apiKeyInput, setApiKeyInput] = useState('');
  const [persistEnv, setPersistEnv] = useState(true);
  const [localToken, setLocalToken] = useState(getApiToken());
  const [testing, setTesting] = useState(false);

  const load = async () => {
    try {
      const res = await api.getGroqConfig();
      if (res.success) setGroq(res.data);
    } catch (e) {
      onNotify?.(e.message, 'error');
    }
  };

  useEffect(() => { load(); }, []);

  const saveGroq = async (e) => {
    e.preventDefault();
    try {
      const res = await api.updateGroqConfig({
        api_key: apiKeyInput.trim() || undefined,
        base_url: groq.base_url,
        model: groq.model,
        persist_env: persistEnv,
      });
      if (res.success) {
        setGroq(res.data);
        setApiKeyInput('');
        onNotify?.('Groq configuration saved.', 'success');
        onHealthRefresh?.();
      }
    } catch (err) {
      onNotify?.(err.message, 'error');
    }
  };

  const testGroq = async () => {
    setTesting(true);
    try {
      const res = await api.testGroq();
      onNotify?.(res.result, res.success ? 'success' : 'error');
    } catch (err) {
      onNotify?.(err.message, 'error');
    } finally {
      setTesting(false);
    }
  };

  const saveToken = () => {
    setApiToken(localToken);
    onNotify?.('Local API token updated in browser storage.', 'success');
  };

  return (
    <div className="stack">
      <div className="page-header">
        <div>
          <h1 className="page-title">Settings</h1>
          <p className="page-subtitle">Configure Groq API, backend authentication, and voice preferences.</p>
        </div>
      </div>

      <form className="card-white stack" onSubmit={saveGroq}>
        <div className="card-title">
          <span className="row"><KeyRound size={16} color="var(--accent)" /> Groq Cloud API</span>
          <span className={`badge ${groq.configured ? 'badge-success' : 'badge-warning'}`}>
            {groq.configured ? `Configured (${groq.api_key_masked})` : 'Not Configured'}
          </span>
        </div>
        <div className="grid-2">
          <div>
            <label className="label">GROQ_API_KEY (kept strictly on backend)</label>
            <input type="password" className="input" placeholder="sk-..." value={apiKeyInput} onChange={(e) => setApiKeyInput(e.target.value)} />
          </div>
          <div>
            <label className="label">GROQ_MODEL</label>
            <input className="input" value={groq.model} onChange={(e) => setGroq({ ...groq, model: e.target.value })} placeholder="openai/gpt-oss-120b" />
          </div>
        </div>
        <div>
          <label className="label">GROQ_BASE_URL</label>
          <input className="input" value={groq.base_url} onChange={(e) => setGroq({ ...groq, base_url: e.target.value })} placeholder="https://api.groq.com/openai/v1" />
        </div>
        <div className="row" style={{ justifyContent: 'space-between' }}>
          <label className="row" style={{ fontSize: 13, gap: 6 }}>
            <input type="checkbox" checked={persistEnv} onChange={(e) => setPersistEnv(e.target.checked)} />
            Persist settings to backend `.env` file
          </label>
          <div className="row">
            <button type="button" className="btn" onClick={testGroq} disabled={testing}>
              <PlugZap size={14} /> {testing ? 'Testing...' : 'Test Connection'}
            </button>
            <button type="submit" className="btn btn-primary"><Save size={14} /> Save Groq Config</button>
          </div>
        </div>
      </form>

      <div className="grid-2">
        <div className="card-white stack">
          <div className="card-title">Backend API Token (Optional for Remote Clients)</div>
          <div className="row" style={{ flexWrap: 'nowrap' }}>
            <input type="password" className="input" placeholder="X-Sentinel-Token" value={localToken} onChange={(e) => setLocalToken(e.target.value)} />
            <button type="button" className="btn" onClick={saveToken}>Save</button>
          </div>
          <div className="muted" style={{ fontSize: 12 }}>
            Loopback access works automatically when <span className="mono">SENTINEL_REQUIRE_AUTH=false</span>. Set a token when enabling strict auth.
          </div>
        </div>

        <div className="card-white stack">
          <div className="card-title"><span className="row"><MicOff size={16} color="var(--accent)" /> Voice Behavior</span></div>
          <div className="row" style={{ justifyContent: 'space-between' }}>
            <span>Voice Input (Microphone)</span>
            <span className="badge badge-success">Enabled</span>
          </div>
          <div className="row" style={{ justifyContent: 'space-between' }}>
            <span>Automatic Speech Output / TTS</span>
            <span className="badge">Permanently Disabled</span>
          </div>
        </div>
      </div>
    </div>
  );
}
