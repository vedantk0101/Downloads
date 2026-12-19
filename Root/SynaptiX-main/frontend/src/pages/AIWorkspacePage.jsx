import React, { useEffect, useRef, useState } from 'react';
import { Plus, Trash2, Send, Paperclip, Eraser, X, Loader2 } from 'lucide-react';
import { api } from '../services/api';
import MarkdownBlock from '../components/MarkdownBlock';

export default function AIWorkspacePage({ activeConversationId, onSelectConversation, onConfirmation, onNotify }) {
  const [conversations, setConversations] = useState([]);
  const [messages, setMessages] = useState([]);
  const [input, setInput] = useState('');
  const [streaming, setStreaming] = useState(true);
  const [executeActions, setExecuteActions] = useState(true);
  const [attachedPaths, setAttachedPaths] = useState([]);
  const [busy, setBusy] = useState(false);
  const fileRef = useRef(null);
  const endRef = useRef(null);

  const loadConvs = async () => {
    try {
      const res = await api.listConversations();
      if (res.success) {
        const list = res.data.conversations || [];
        setConversations(list);
        if (!activeConversationId && list.length > 0) {
          onSelectConversation(list[0].id);
        }
      }
    } catch (e) {
      onNotify?.(e.message, 'error');
    }
  };

  const loadMessages = async (cid) => {
    if (!cid) {
      setMessages([]);
      return;
    }
    try {
      const res = await api.getConversation(cid);
      if (res.success) setMessages(res.data.messages || []);
    } catch {
      setMessages([]);
    }
  };

  useEffect(() => { loadConvs(); }, []);
  useEffect(() => { loadMessages(activeConversationId); }, [activeConversationId]);
  useEffect(() => { endRef.current?.scrollIntoView({ behavior: 'smooth' }); }, [messages]);

  const handleNew = async () => {
    try {
      const res = await api.createConversation('New conversation');
      if (res.success) {
        onSelectConversation(res.data.id);
        setMessages([]);
        await loadConvs();
      }
    } catch (e) {
      onNotify?.(e.message, 'error');
    }
  };

  const handleDelete = async (id, e) => {
    e.stopPropagation();
    try {
      await api.deleteConversation(id);
      if (activeConversationId === id) {
        onSelectConversation(null);
        setMessages([]);
      }
      await loadConvs();
    } catch (err) {
      onNotify?.(err.message, 'error');
    }
  };

  const handleClearCtx = async () => {
    if (!activeConversationId) return;
    try {
      await api.clearConversationContext(activeConversationId);
      onNotify?.('Conversation context cleared.', 'success');
    } catch (e) {
      onNotify?.(e.message, 'error');
    }
  };

  const handleAttach = async (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    try {
      const res = await api.docUpload(file);
      if (res.success) {
        setAttachedPaths((prev) => [...prev, { name: res.data.name, path: res.data.path }]);
        onNotify?.(`Attached ${res.data.name}`, 'success');
      }
    } catch (err) {
      onNotify?.(err.message, 'error');
    }
    e.target.value = '';
  };

  const handleSend = async (e) => {
    e.preventDefault();
    const text = input.trim();
    if (!text || busy) return;
    setInput('');
    setBusy(true);
    const localUser = { id: `u-${Date.now()}`, role: 'user', content: text };
    setMessages((prev) => [...prev, localUser]);
    const filePaths = attachedPaths.map((a) => a.path);

    try {
      if (streaming && (!executeActions || filePaths.length > 0)) {
        const tempId = `a-${Date.now()}`;
        setMessages((prev) => [...prev, { id: tempId, role: 'assistant', content: '' }]);
        await api.streamChat(
          {
            message: text,
            conversation_id: activeConversationId,
            execute_actions: executeActions,
            attached_file_paths: filePaths,
          },
          (evt) => {
            if (evt.type === 'start' && evt.conversation_id && !activeConversationId) {
              onSelectConversation(evt.conversation_id);
            } else if (evt.type === 'delta') {
              setMessages((prev) =>
                prev.map((m) => (m.id === tempId ? { ...m, content: m.content + evt.content } : m))
              );
            } else if (evt.type === 'error') {
              setMessages((prev) =>
                prev.map((m) => (m.id === tempId ? { ...m, content: evt.error } : m))
              );
            } else if (evt.type === 'single') {
              const p = evt.payload;
              setMessages((prev) =>
                prev.map((m) => (m.id === tempId ? { ...m, content: p.result || p.error || '' } : m))
              );
            }
          }
        );
      } else {
        const res = await api.chat({
          message: text,
          conversation_id: activeConversationId,
          stream: false,
          execute_actions: executeActions,
          attached_file_paths: filePaths,
        });
        if (res.data?.conversation_id && res.data.conversation_id !== activeConversationId) {
          onSelectConversation(res.data.conversation_id);
        }
        if (res.status === 'confirmation_required' && res.data?.actions) {
          const pending = res.data.actions.find((a) => a.status === 'confirmation_required');
          if (pending?.data) onConfirmation?.(pending.data);
        }
        setMessages((prev) => [...prev, { id: `a-${Date.now()}`, role: 'assistant', content: res.result || res.error || '' }]);
      }
      setAttachedPaths([]);
      await loadConvs();
    } catch (err) {
      setMessages((prev) => [...prev, { id: `e-${Date.now()}`, role: 'assistant', content: `Error: ${err.message}` }]);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="stack" style={{ height: '100%' }}>
      <div className="page-header" style={{ marginBottom: 4 }}>
        <div>
          <h1 className="page-title">AI Workspace</h1>
          <p className="page-subtitle">Direct Groq conversation, multi-step reasoning, document Q&A, and Windows action execution.</p>
        </div>
        <div className="row">
          <button type="button" className="btn btn-sm" onClick={handleClearCtx} disabled={!activeConversationId}>
            <Eraser size={14} /> Clear Context
          </button>
          <button type="button" className="btn btn-primary btn-sm" onClick={handleNew}>
            <Plus size={14} /> New Chat
          </button>
        </div>
      </div>

      <div className="workspace-layout">
        <div className="card" style={{ padding: 12, display: 'flex', flexDirection: 'column', gap: 10 }}>
          <div style={{ fontSize: 12, fontWeight: 600, color: 'var(--text-muted)', padding: '0 4px' }}>Conversations</div>
          <div className="conv-list">
            {conversations.length === 0 ? (
              <div className="empty-state" style={{ padding: 12 }}>No conversations yet.</div>
            ) : (
              conversations.map((c) => (
                <button
                  key={c.id}
                  type="button"
                  className={`conv-item ${activeConversationId === c.id ? 'active' : ''}`}
                  onClick={() => onSelectConversation(c.id)}
                >
                  <span style={{ overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{c.title}</span>
                  <Trash2 size={13} onClick={(e) => handleDelete(c.id, e)} style={{ flexShrink: 0, opacity: 0.6 }} />
                </button>
              ))
            )}
          </div>
        </div>

        <div className="chat-panel">
          <div className="chat-messages">
            {messages.length === 0 ? (
              <div className="empty-state" style={{ margin: 'auto' }}>
                Start a conversation with Groq. You can ask questions, attach documents, or request Windows tasks.
              </div>
            ) : (
              messages.map((m) => (
                <div key={m.id} className={`msg ${m.role === 'user' ? 'msg-user' : 'msg-assistant'}`}>
                  {m.role === 'assistant' ? <MarkdownBlock content={m.content} /> : m.content}
                </div>
              ))
            )}
            <div ref={endRef} />
          </div>

          <form className="chat-composer" onSubmit={handleSend}>
            {attachedPaths.length > 0 && (
              <div className="row">
                {attachedPaths.map((a) => (
                  <span key={a.path} className="badge badge-accent" style={{ gap: 5 }}>
                    {a.name}
                    <X size={12} style={{ cursor: 'pointer' }} onClick={() => setAttachedPaths((p) => p.filter((x) => x.path !== a.path))} />
                  </span>
                ))}
              </div>
            )}
            <div className="row" style={{ flexWrap: 'nowrap' }}>
              <input ref={fileRef} type="file" hidden onChange={handleAttach} />
              <button type="button" className="btn btn-icon" onClick={() => fileRef.current?.click()} title="Attach document">
                <Paperclip size={16} />
              </button>
              <input
                className="input"
                value={input}
                onChange={(e) => setInput(e.target.value)}
                placeholder="Write a message or task for SENTINEL..."
                disabled={busy}
              />
              <button type="submit" className="btn btn-primary" disabled={busy || !input.trim()}>
                {busy ? <Loader2 size={15} /> : <Send size={15} />}
                Send
              </button>
            </div>
            <div className="row" style={{ justifyContent: 'space-between', fontSize: 12, color: 'var(--text-muted)' }}>
              <label className="row" style={{ gap: 6, cursor: 'pointer' }}>
                <input type="checkbox" checked={executeActions} onChange={(e) => setExecuteActions(e.target.checked)} />
                Execute Windows actions via Command Engine
              </label>
              <label className="row" style={{ gap: 6, cursor: 'pointer' }}>
                <input type="checkbox" checked={streaming} onChange={(e) => setStreaming(e.target.checked)} />
                Stream Groq replies (chat mode)
              </label>
            </div>
          </form>
        </div>
      </div>
    </div>
  );
}
