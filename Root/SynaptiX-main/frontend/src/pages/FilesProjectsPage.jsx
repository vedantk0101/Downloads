import React, { useEffect, useState } from 'react';
import { Folder, FileText, Search, Trash2, ExternalLink, ArrowRightLeft } from 'lucide-react';
import { api } from '../services/api';

function formatBytes(b) {
  if (!b) return '—';
  if (b < 1024) return `${b} B`;
  if (b < 1024 * 1024) return `${(b / 1024).toFixed(1)} KB`;
  return `${(b / (1024 * 1024)).toFixed(1)} MB`;
}

export default function FilesProjectsPage({ onConfirmation, onNotify }) {
  const [locations, setLocations] = useState([]);
  const [currentPath, setCurrentPath] = useState('');
  const [entries, setEntries] = useState([]);
  const [searchQuery, setSearchQuery] = useState('');
  const [fileType, setFileType] = useState('');
  const [searchResults, setSearchResults] = useState(null);
  const [docContent, setDocContent] = useState(null);
  const [newFolderName, setNewFolderName] = useState('');
  const [convertFormat, setConvertFormat] = useState('txt');

  const loadLocations = async () => {
    try {
      const res = await api.fileLocations();
      if (res.success) {
        const locs = res.data.locations || [];
        setLocations(locs);
        if (locs[0] && !currentPath) browse(locs[0].path);
      }
    } catch {
      // companion offline
    }
  };

  const browse = async (path) => {
    try {
      const res = await api.fileList(path);
      if (res.success && res.data?.success) {
        setCurrentPath(res.data.path);
        setEntries(res.data.entries || []);
        setSearchResults(null);
      } else {
        onNotify?.(res.result || res.data?.error || 'Could not open folder.', 'error');
      }
    } catch (e) {
      onNotify?.(e.message, 'error');
    }
  };

  useEffect(() => { loadLocations(); }, []);

  const runSearch = async () => {
    try {
      const res = await api.fileSearch({ query: searchQuery, file_type: fileType || undefined, limit: 40 });
      if (res.success) {
        setSearchResults(res.data.results || []);
        onNotify?.(res.result, 'success');
      } else {
        onNotify?.(res.result, 'error');
      }
    } catch (e) {
      onNotify?.(e.message, 'error');
    }
  };

  const openEntry = async (entry) => {
    if (entry.is_dir) {
      browse(entry.path);
      return;
    }
    try {
      const res = await api.fileOpen(entry.path);
      onNotify?.(res.result, res.success ? 'success' : 'error');
    } catch (e) {
      onNotify?.(e.message, 'error');
    }
  };

  const readDoc = async (path) => {
    try {
      const res = await api.docRead(path);
      if (res.success) setDocContent(res.data);
      else onNotify?.(res.result, 'error');
    } catch (e) {
      onNotify?.(e.message, 'error');
    }
  };

  const convertDoc = async (path) => {
    try {
      const res = await api.docConvert(path, convertFormat);
      onNotify?.(res.result, res.success ? 'success' : 'error');
    } catch (e) {
      onNotify?.(e.message, 'error');
    }
  };

  const createFolder = async () => {
    if (!currentPath || !newFolderName.trim()) return;
    const sep = currentPath.includes('\\') ? '\\' : '/';
    try {
      const res = await api.fileMkdir(`${currentPath}${sep}${newFolderName.trim()}`);
      onNotify?.(res.result, res.success ? 'success' : 'error');
      setNewFolderName('');
      browse(currentPath);
    } catch (e) {
      onNotify?.(e.message, 'error');
    }
  };

  const requestDelete = async (entry) => {
    try {
      const res = await api.fileDelete(entry.path, false);
      if (res.status === 'confirmation_required' && res.data) onConfirmation?.(res.data);
      else onNotify?.(res.result, res.success ? 'success' : 'error');
    } catch (e) {
      onNotify?.(e.message, 'error');
    }
  };

  const displayed = searchResults ?? entries;

  return (
    <div className="stack">
      <div className="page-header">
        <div>
          <h1 className="page-title">Files & Projects</h1>
          <p className="page-subtitle">Smart Windows file discovery, default associations, safe operations, and document intelligence.</p>
        </div>
      </div>

      <div className="card-white stack">
        <div className="row">
          {locations.map((l) => (
            <button key={l.path} type="button" className="btn btn-sm" onClick={() => browse(l.path)}>
              <Folder size={13} /> {l.label}
            </button>
          ))}
        </div>
        <div className="row">
          <input className="input" style={{ flex: 1 }} placeholder="Search files or folders by name..." value={searchQuery} onChange={(e) => setSearchQuery(e.target.value)} onKeyDown={(e) => e.key === 'Enter' && runSearch()} />
          <select className="select" style={{ width: 150 }} value={fileType} onChange={(e) => setFileType(e.target.value)}>
            <option value="">All Types</option>
            <option value="pdf">PDF</option>
            <option value="presentation">Presentations</option>
            <option value="document">Documents</option>
            <option value="spreadsheet">Spreadsheets</option>
            <option value="code">Code</option>
            <option value="image">Images</option>
          </select>
          <button type="button" className="btn btn-primary" onClick={runSearch}><Search size={14} /> Search</button>
        </div>
        <div className="row">
          <input className="input" style={{ flex: 1 }} placeholder="New folder name in current directory..." value={newFolderName} onChange={(e) => setNewFolderName(e.target.value)} />
          <button type="button" className="btn" onClick={createFolder} disabled={!currentPath}>Create Folder</button>
          <select className="select" style={{ width: 110 }} value={convertFormat} onChange={(e) => setConvertFormat(e.target.value)}>
            <option value="txt">To .txt</option>
            <option value="pdf">To .pdf</option>
          </select>
        </div>
      </div>

      <div className="card-white">
        <div className="card-title">
          <span className="mono">{searchResults ? `Search Results (${searchResults.length})` : currentPath || 'No folder selected'}</span>
          {searchResults && <button type="button" className="btn btn-sm" onClick={() => setSearchResults(null)}>Clear Search</button>}
        </div>
        {displayed.length === 0 ? (
          <div className="empty-state">No files found.</div>
        ) : (
          <div className="table-wrap">
            <table>
              <thead><tr><th>Name</th><th>Size</th><th>Modified</th><th>Actions</th></tr></thead>
              <tbody>
                {displayed.map((entry) => (
                  <tr key={entry.path}>
                    <td>
                      <span className="row" style={{ gap: 7 }}>
                        {entry.is_dir ? <Folder size={15} color="var(--accent)" /> : <FileText size={15} color="var(--text-muted)" />}
                        <span title={entry.path}>{entry.name}</span>
                      </span>
                    </td>
                    <td>{entry.is_dir ? 'Folder' : formatBytes(entry.size_bytes)}</td>
                    <td className="mono muted">{entry.modified_at ? entry.modified_at.slice(0, 10) : '—'}</td>
                    <td className="row">
                      <button type="button" className="btn btn-sm" onClick={() => openEntry(entry)}>
                        <ExternalLink size={12} /> {entry.is_dir ? 'Open' : 'Launch'}
                      </button>
                      {!entry.is_dir && (
                        <>
                          <button type="button" className="btn btn-sm" onClick={() => readDoc(entry.path)}>Read</button>
                          <button type="button" className="btn btn-sm" onClick={() => convertDoc(entry.path)}>
                            <ArrowRightLeft size={12} /> Convert
                          </button>
                        </>
                      )}
                      <button type="button" className="btn btn-danger btn-sm" onClick={() => requestDelete(entry)}>
                        <Trash2 size={12} />
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {docContent && (
        <div className="card-white">
          <div className="card-title">
            <span>{docContent.metadata?.name} ({docContent.char_count} chars)</span>
            <button type="button" className="btn btn-sm" onClick={() => setDocContent(null)}>Close</button>
          </div>
          {docContent.notes?.length > 0 && (
            <div className="banner warning" style={{ marginBottom: 10 }}>{docContent.notes.join(' ')}</div>
          )}
          <pre className="mono" style={{ maxHeight: 360, overflowY: 'auto', whiteSpace: 'pre-wrap' }}>{docContent.text}</pre>
        </div>
      )}
    </div>
  );
}
