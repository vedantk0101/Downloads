import React, { useEffect, useState } from 'react';
import { Globe, Search, ArrowLeft, ArrowRight, RotateCw, Plus, FileText } from 'lucide-react';
import { api } from '../services/api';

export default function BrowserAutomationPage({ onNotify }) {
  const [status, setStatus] = useState(null);
  const [url, setUrl] = useState('');
  const [query, setQuery] = useState('');
  const [pageOutput, setPageOutput] = useState('');
  const [selector, setSelector] = useState('');
  const [findText, setFindText] = useState('');

  const refresh = async () => {
    try {
      const res = await api.browserStatus();
      if (res.success) setStatus(res.data);
    } catch {
      // ignore
    }
  };

  useEffect(() => { refresh(); }, []);

  const act = async (payload) => {
    try {
      const res = await api.browserAction(payload);
      onNotify?.(res.result, res.success ? 'success' : 'error');
      if (res.data?.text) setPageOutput(res.data.text);
      else if (res.data?.matches) setPageOutput(res.data.matches.join('\n') || 'No matches found.');
      else if (res.data?.tabs) setPageOutput(JSON.stringify(res.data.tabs, null, 2));
      refresh();
    } catch (e) {
      onNotify?.(e.message, 'error');
    }
  };

  return (
    <div className="stack">
      <div className="page-header">
        <div>
          <h1 className="page-title">Browser Automation</h1>
          <p className="page-subtitle">Open websites, perform Google searches, navigate tabs, and inspect page content.</p>
        </div>
        <span className={`badge ${status?.playwright_available ? 'badge-success' : 'badge-warning'}`}>
          {status?.playwright_available ? 'Playwright Ready' : 'System Browser Mode'}
        </span>
      </div>

      <div className="card-white stack">
        <div className="card-title">Quick Links</div>
        <div className="row">
          {[['GitHub', 'https://github.com'], ['WhatsApp', 'https://web.whatsapp.com/'], ['Google Drive', 'https://drive.google.com/'], ['Gmail', 'https://mail.google.com/']].map(([label, link]) => (
            <button key={label} type="button" className="btn btn-sm" onClick={() => act({ action: 'open_url', url: link })}>{label}</button>
          ))}
        </div>
      </div>

      <div className="grid-2">
        <div className="card-white stack">
          <div className="card-title"><span className="row"><Globe size={16} color="var(--accent)" /> Open Website</span></div>
          <div className="row" style={{ flexWrap: 'nowrap' }}>
            <input className="input" placeholder="https://github.com" value={url} onChange={(e) => setUrl(e.target.value)} onKeyDown={(e) => e.key === 'Enter' && act({ action: 'open_url', url })} />
            <button type="button" className="btn btn-primary" onClick={() => act({ action: 'open_url', url })}>Open</button>
          </div>
          <div className="row">
            <button type="button" className="btn btn-sm" onClick={() => act({ action: 'back' })}><ArrowLeft size={13} /> Back</button>
            <button type="button" className="btn btn-sm" onClick={() => act({ action: 'forward' })}><ArrowRight size={13} /> Forward</button>
            <button type="button" className="btn btn-sm" onClick={() => act({ action: 'refresh' })}><RotateCw size={13} /> Refresh</button>
            <button type="button" className="btn btn-sm" onClick={() => act({ action: 'new_tab', url: url || undefined })}><Plus size={13} /> New Tab</button>
            <button type="button" className="btn btn-sm" onClick={() => act({ action: 'list_tabs' })}>List Tabs</button>
            <button type="button" className="btn btn-sm" onClick={() => act({ action: 'read_page' })}><FileText size={13} /> Read Page</button>
          </div>
        </div>

        <div className="card-white stack">
          <div className="card-title"><span className="row"><Search size={16} color="var(--accent)" /> Google Search</span></div>
          <div className="row" style={{ flexWrap: 'nowrap' }}>
            <input className="input" placeholder="Search query..." value={query} onChange={(e) => setQuery(e.target.value)} onKeyDown={(e) => e.key === 'Enter' && act({ action: 'search', query })} />
            <button type="button" className="btn btn-primary" onClick={() => act({ action: 'search', query })}>Search</button>
          </div>
          <div className="row" style={{ flexWrap: 'nowrap' }}>
            <input className="input" placeholder="Find text on current Playwright page..." value={findText} onChange={(e) => setFindText(e.target.value)} />
            <button type="button" className="btn" onClick={() => act({ action: 'find_in_page', query: findText })}>Find</button>
          </div>
        </div>
      </div>

      <div className="card-white stack">
        <div className="card-title">Playwright Element Controls</div>
        <div className="row">
          <input className="input" style={{ flex: 1 }} placeholder="CSS Selector (e.g. input[name='q'])" value={selector} onChange={(e) => setSelector(e.target.value)} />
          <button type="button" className="btn" onClick={() => act({ action: 'click', selector })}>Click Element</button>
        </div>
      </div>

      {pageOutput && (
        <div className="card-white">
          <div className="card-title">Extracted Page Output</div>
          <pre className="mono" style={{ maxHeight: 320, overflowY: 'auto', whiteSpace: 'pre-wrap' }}>{pageOutput}</pre>
        </div>
      )}
    </div>
  );
}
