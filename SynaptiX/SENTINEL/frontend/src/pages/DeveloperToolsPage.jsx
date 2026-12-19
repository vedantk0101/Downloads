import React, { useEffect, useState } from 'react';
import { Code2, Play, FolderSearch, RefreshCw } from 'lucide-react';
import { api } from '../services/api';

export default function DeveloperToolsPage({ onConfirmation, onNotify }) {
  const [tools, setTools] = useState({ languages: [], editors: [], allowlisted_commands: [] });
  const [projectPath, setProjectPath] = useState('');
  const [project, setProject] = useState(null);
  const [cmdKey, setCmdKey] = useState('python_version');
  const [output, setOutput] = useState(null);
  const [busy, setBusy] = useState(false);

  const loadTools = async () => {
    try {
      const res = await api.devTools();
      if (res.success) setTools(res.data);
    } catch (e) {
      onNotify?.(e.message, 'error');
    }
  };

  useEffect(() => { loadTools(); }, []);

  const inspect = async () => {
    if (!projectPath.trim()) return;
    try {
      const res = await api.devInspect(projectPath.trim());
      if (res.success) setProject(res.data);
      else onNotify?.(res.result, 'error');
    } catch (e) {
      onNotify?.(e.message, 'error');
    }
  };

  const runCmd = async () => {
    if (!projectPath.trim()) {
      onNotify?.('Enter a project directory path first.', 'warning');
      return;
    }
    setBusy(true);
    try {
      const res = await api.devRun({ project_path: projectPath.trim(), command_key: cmdKey });
      if (res.status === 'confirmation_required' && res.data) {
        onConfirmation?.(res.data);
      } else {
        setOutput(res.data);
        onNotify?.(res.result, res.success ? 'success' : 'error');
      }
    } catch (e) {
      onNotify?.(e.message, 'error');
    } finally {
      setBusy(false);
    }
  };

  const openInEditor = async (editorId) => {
    if (!projectPath.trim()) {
      onNotify?.('Enter a project directory path first.', 'warning');
      return;
    }
    try {
      const res = await api.launchApp(editorId, [projectPath.trim()]);
      onNotify?.(res.result, res.success ? 'success' : 'error');
    } catch (e) {
      onNotify?.(e.message, 'error');
    }
  };

  return (
    <div className="stack">
      <div className="page-header">
        <div>
          <h1 className="page-title">Developer Tools</h1>
          <p className="page-subtitle">Discovered runtimes, editors, workspace inspection, and allowlisted build execution.</p>
        </div>
        <button type="button" className="btn" onClick={loadTools}><RefreshCw size={14} /> Rescan</button>
      </div>

      <div className="grid-2">
        <div className="card-white">
          <div className="card-title"><span className="row"><Code2 size={16} color="var(--accent)" /> Languages & Runtimes</span></div>
          <div className="table-wrap">
            <table>
              <thead><tr><th>Tool</th><th>Status</th><th>Version</th></tr></thead>
              <tbody>
                {tools.languages.map((l) => (
                  <tr key={l.id}>
                    <td>{l.name}</td>
                    <td><span className={`badge ${l.installed ? 'badge-success' : ''}`}>{l.installed ? 'Installed' : 'Missing'}</span></td>
                    <td className="mono muted">{l.version || '—'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>

        <div className="card-white stack">
          <div className="card-title">Project Workspace & Editors</div>
          <div className="row" style={{ flexWrap: 'nowrap' }}>
            <input className="input" placeholder="C:\path\to\project" value={projectPath} onChange={(e) => setProjectPath(e.target.value)} />
            <button type="button" className="btn" onClick={inspect}><FolderSearch size={14} /> Inspect</button>
          </div>
          <div className="row">
            {tools.editors.filter((e) => e.installed).map((ed) => (
              <button key={ed.id} type="button" className="btn btn-sm" onClick={() => openInEditor(ed.id)}>
                Open in {ed.name}
              </button>
            ))}
          </div>
          <div className="row" style={{ flexWrap: 'nowrap' }}>
            <select className="select" value={cmdKey} onChange={(e) => setCmdKey(e.target.value)}>
              {tools.allowlisted_commands.map((c) => (
                <option key={c.key} value={c.key}>{c.label}{c.requires_confirm ? ' (approval required)' : ''}</option>
              ))}
            </select>
            <button type="button" className="btn btn-primary" onClick={runCmd} disabled={busy}>
              <Play size={14} /> Run
            </button>
          </div>
          {project && (
            <div className="card" style={{ padding: 12 }}>
              <div style={{ fontWeight: 600, marginBottom: 6 }}>{project.name}</div>
              <div className="row" style={{ marginBottom: 6 }}>
                {project.detected_stack.map((s) => <span key={s} className="badge badge-accent">{s}</span>)}
              </div>
              <div className="mono muted" style={{ fontSize: 11.5 }}>{project.top_level_entries.slice(0, 20).join(', ')}</div>
            </div>
          )}
        </div>
      </div>

      {output && (
        <div className="card-white">
          <div className="card-title">
            <span>{output.label} (exit {output.exit_code}, {output.duration_ms} ms)</span>
            <span className={`badge ${output.success ? 'badge-success' : 'badge-danger'}`}>{output.success ? 'Success' : 'Failed'}</span>
          </div>
          <pre className="mono" style={{ background: '#18181b', color: '#f4f4f5', padding: 12, borderRadius: 8, overflowX: 'auto', maxHeight: 320 }}>
            {output.stdout || ''}{output.stderr ? `\n--- stderr ---\n${output.stderr}` : ''}
          </pre>
        </div>
      )}
    </div>
  );
}
