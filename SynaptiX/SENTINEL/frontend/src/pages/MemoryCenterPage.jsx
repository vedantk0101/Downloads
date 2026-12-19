import React, { useEffect, useState } from 'react';
import { Brain, Plus, Trash2, Search } from 'lucide-react';
import { api } from '../services/api';

export default function MemoryCenterPage({ onNotify }) {
  const [memories, setMemories] = useState([]);
  const [query, setQuery] = useState('');
  const [form, setForm] = useState({ key: '', value: '', category: 'project' });

  const load = async (q = query) => {
    try {
      const res = await api.listMemories(q);
      if (res.success) setMemories(res.data.memories || []);
    } catch (e) {
      onNotify?.(e.message, 'error');
    }
  };

  useEffect(() => { load(''); }, []);

  const save = async (e) => {
    e.preventDefault();
    if (!form.key.trim() || !form.value.trim()) return;
    try {
      const res = await api.saveMemory(form);
      if (res.success) {
        setForm({ key: '', value: '', category: 'project' });
        onNotify?.(res.result, 'success');
        load();
      }
    } catch (err) {
      onNotify?.(err.message, 'error');
    }
  };

  const remove = async (id) => {
    try {
      const res = await api.deleteMemory(id);
      if (res.success) {
        onNotify?.('Memory deleted.', 'success');
        load();
      }
    } catch (err) {
      onNotify?.(err.message, 'error');
    }
  };

  return (
    <div className="stack">
      <div className="page-header">
        <div>
          <h1 className="page-title">Memory Center</h1>
          <p className="page-subtitle">User-approved persistent facts, project directories, and preferences used for contextual reasoning.</p>
        </div>
      </div>

      <form className="card-white grid-4" onSubmit={save} style={{ alignItems: 'end' }}>
        <div>
          <label className="label">Key / Name</label>
          <input className="input" placeholder="e.g. SENTINEL project" value={form.key} onChange={(e) => setForm({ ...form, key: e.target.value })} />
        </div>
        <div style={{ gridColumn: 'span 2' }}>
          <label className="label">Value</label>
          <input className="input" placeholder="e.g. C:\Users\You\Projects\SENTINEL" value={form.value} onChange={(e) => setForm({ ...form, value: e.target.value })} />
        </div>
        <div className="row" style={{ flexWrap: 'nowrap' }}>
          <select className="select" value={form.category} onChange={(e) => setForm({ ...form, category: e.target.value })}>
            <option value="project">Project</option>
            <option value="preference">Preference</option>
            <option value="app">Frequent App</option>
            <option value="task">Ongoing Task</option>
            <option value="general">General</option>
          </select>
          <button type="submit" className="btn btn-primary"><Plus size={14} /> Save</button>
        </div>
      </form>

      <div className="card-white">
        <div className="card-title">
          <span className="row"><Brain size={16} color="var(--accent)" /> Stored Memories ({memories.length})</span>
          <div className="row" style={{ flexWrap: 'nowrap' }}>
            <input className="input" style={{ width: 220 }} placeholder="Filter memories..." value={query} onChange={(e) => setQuery(e.target.value)} onKeyDown={(e) => e.key === 'Enter' && load(query)} />
            <button type="button" className="btn btn-sm" onClick={() => load(query)}><Search size={13} /></button>
          </div>
        </div>
        {memories.length === 0 ? (
          <div className="empty-state">No stored memories yet.</div>
        ) : (
          <div className="table-wrap">
            <table>
              <thead><tr><th>Key</th><th>Value</th><th>Category</th><th>Updated</th><th></th></tr></thead>
              <tbody>
                {memories.map((m) => (
                  <tr key={m.id}>
                    <td style={{ fontWeight: 600 }}>{m.key}</td>
                    <td className="mono">{m.value}</td>
                    <td><span className="badge badge-accent">{m.category}</span></td>
                    <td className="mono muted">{m.updated_at?.slice(0, 10)}</td>
                    <td style={{ textAlign: 'right' }}>
                      <button type="button" className="btn btn-danger btn-sm" onClick={() => remove(m.id)}><Trash2 size={12} /></button>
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
