import React, { useEffect, useMemo, useState } from 'react';
import { Activity, Brain, ChevronDown, ChevronRight, Clock3, Code2, Database, MessageSquare, RefreshCw, Search, Server, MousePointer2 } from 'lucide-react';
import { api } from '../services/api';

const timeLabel = (value) => {
  if (!value) return '—';
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString();
};

export default function BrainPage({ onNotify }) {
  const [data, setData] = useState({ conversations: [], activity: [], counts: {} });
  const [query, setQuery] = useState('');
  const [filter, setFilter] = useState('all');
  const [selected, setSelected] = useState(null);
  const [messages, setMessages] = useState([]);
  const [loading, setLoading] = useState(true);

  const load = async () => {
    setLoading(true);
    try {
      const res = await api.brainOverview(250, query);
      setData(res.data || { conversations: [], activity: [], counts: {} });
    } catch (error) {
      onNotify?.(`Brain could not load: ${error.message}`, 'error');
    } finally { setLoading(false); }
  };

  useEffect(() => {
    const timer = window.setTimeout(load, 280);
    return () => window.clearTimeout(timer);
  }, [query]);

  const openConversation = async (conversation) => {
    if (selected?.id === conversation.id) { setSelected(null); setMessages([]); return; }
    setSelected(conversation);
    try {
      const res = await api.getConversation(conversation.id);
      setMessages(res.data?.messages || []);
    } catch (error) { onNotify?.(error.message, 'error'); }
  };

  const activity = useMemo(() => data.activity.filter((item) => {
    if (filter === 'api') return item.action_type === 'api_request';
    if (filter === 'clicks') return item.action_type === 'ui_click';
    if (filter === 'actions') return !['api_request', 'ui_click'].includes(item.action_type);
    return true;
  }), [data.activity, filter]);

  const counts = data.counts || {};
  return (
    <div className="brain-page">
      <div className="page-header brain-header">
        <div>
          <div className="brain-kicker"><Brain size={14} /> SYNAPTIX MEMORY CORE</div>
          <h1 className="page-title">Brain</h1>
          <p className="page-subtitle">A persistent, searchable record of conversations, interactions, API traffic, and execution activity.</p>
        </div>
        <button className="btn btn-sm brain-refresh" onClick={load} disabled={loading}><RefreshCw size={14} className={loading ? 'spin' : ''} /> Refresh</button>
      </div>

      <section className="brain-galaxy-panel">
        <div className="brain-galaxy-copy"><span className="brain-galaxy-kicker"><span/> NEURAL NETWORK · LIVE OVERVIEW</span><h2>Your intelligence, connected.</h2><p>Explore the memory core as a constellation of conversations, system events, and connected services.</p><div className="brain-galaxy-legend"><span><i className="conversation-dot"/> Conversations</span><span><i className="activity-dot"/> Activity</span><span><i className="system-dot"/> System nodes</span></div><div className="brain-galaxy-metrics"><div><b>{counts.conversations ?? 0}</b><small>MEMORIES</small></div><div><b>{counts.messages ?? 0}</b><small>MESSAGE NODES</small></div><div><b>{counts.api_calls ?? 0}</b><small>CONNECTIONS</small></div></div></div>
        <div className="brain-galaxy-visual" aria-label="Decorative galaxy visualization of the SynaptiX memory network"><div className="galaxy-nebula nebula-a"/><div className="galaxy-nebula nebula-b"/><div className="galaxy-orbit orbit-a"/><div className="galaxy-orbit orbit-b"/><div className="galaxy-orbit orbit-c"/><svg className="galaxy-links" viewBox="0 0 620 390" role="presentation"><g>{[[310,190,120,85],[310,190,490,90],[310,190,510,285],[310,190,130,300],[310,190,310,45],[120,85,225,45],[490,90,555,170],[510,285,390,350],[130,300,65,205],[225,45,390,350],[120,85,65,205],[490,90,390,350]].map((p,i)=><line key={i} x1={p[0]} y1={p[1]} x2={p[2]} y2={p[3]}/>)}</g></svg><div className="galaxy-core"><Brain size={30}/><span>CORE</span></div>{[[120,85,'CONVERSATIONS','node-blue'],[490,90,'API STREAM','node-violet'],[510,285,'ACTIVITY','node-cyan'],[130,300,'MEMORY','node-blue'],[310,45,'AI ENGINE','node-violet'],[225,45,'TOOLS','node-cyan'],[555,170,'EVENTS','node-blue'],[390,350,'SYSTEM','node-violet'],[65,205,'CONTEXT','node-cyan']].map(([x,y,label,cls],i)=><div key={label} className={`galaxy-node ${cls}`} style={{left:`${x/620*100}%`,top:`${y/390*100}%`,animationDelay:`${i*.19}s`}}><i/><span>{label}</span></div>)}<div className="galaxy-stars"/></div>
      </section>

      <div className="brain-stats">
        <div className="brain-stat"><span className="brain-stat-icon"><MessageSquare size={17}/></span><div><strong>{counts.conversations ?? 0}</strong><small>Conversations</small></div></div>
        <div className="brain-stat"><span className="brain-stat-icon"><Database size={17}/></span><div><strong>{counts.messages ?? 0}</strong><small>Stored messages</small></div></div>
        <div className="brain-stat"><span className="brain-stat-icon"><Server size={17}/></span><div><strong>{counts.api_calls ?? 0}</strong><small>API requests</small></div></div>
        <div className="brain-stat"><span className="brain-stat-icon"><MousePointer2 size={17}/></span><div><strong>{counts.ui_interactions ?? 0}</strong><small>UI interactions</small></div></div>
      </div>

      <div className="brain-layout">
        <section className="brain-panel brain-conversations">
          <div className="brain-panel-heading"><div><MessageSquare size={16}/><h2>Conversation archive</h2></div><span>{data.conversations.length}</span></div>
          <div className="brain-search"><Search size={15}/><input value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Search Brain activity..." /></div>
          <div className="brain-conversation-list">
            {data.conversations.length === 0 ? <div className="brain-empty">No conversations found yet.</div> : data.conversations.map((conversation) => (
              <div key={conversation.id} className={`brain-conversation ${selected?.id === conversation.id ? 'selected' : ''}`}>
                <button className="brain-conversation-button" onClick={() => openConversation(conversation)}>
                  {selected?.id === conversation.id ? <ChevronDown size={15}/> : <ChevronRight size={15}/>}
                  <span className="brain-conversation-copy"><strong>{conversation.title || 'Untitled conversation'}</strong><small>{conversation.message_count || 0} messages · {timeLabel(conversation.updated_at)}</small></span>
                </button>
                {selected?.id === conversation.id && <div className="brain-message-list">{messages.length ? messages.map((message) => <div className={`brain-message ${message.role}`} key={message.id}><small>{message.role}</small><p>{message.content}</p><time>{timeLabel(message.created_at)}</time></div>) : <div className="brain-empty">No messages in this conversation.</div>}</div>}
              </div>
            ))}
          </div>
        </section>

        <section className="brain-panel brain-timeline">
          <div className="brain-panel-heading"><div><Activity size={16}/><h2>System memory stream</h2></div><span>{activity.length} events</span></div>
          <div className="brain-filter-row">
            {[['all','All'],['api','API calls'],['clicks','UI clicks'],['actions','Actions']].map(([key,label]) => <button key={key} className={`brain-filter ${filter === key ? 'active' : ''}`} onClick={() => setFilter(key)}>{label}</button>)}
          </div>
          <div className="brain-event-list">
            {activity.length === 0 ? <div className="brain-empty">{loading ? 'Loading Brain records…' : 'No events match this filter.'}</div> : activity.map((item) => {
              const apiEvent = item.action_type === 'api_request';
              const clickEvent = item.action_type === 'ui_click';
              const Icon = apiEvent ? Code2 : clickEvent ? MousePointer2 : Activity;
              return <article className="brain-event" key={item.id}><div className={`brain-event-icon ${apiEvent ? 'api' : clickEvent ? 'click' : ''}`}><Icon size={14}/></div><div className="brain-event-body"><div className="brain-event-title"><strong>{item.summary}</strong><span className={`brain-status ${item.status}`}>{item.status}</span></div><div className="brain-event-meta"><span>{item.source}</span><span><Clock3 size={11}/>{timeLabel(item.created_at)}</span>{item.data?.duration_ms != null && <span>{item.data.duration_ms} ms</span>}</div>{item.data?.path && <code className="brain-endpoint">{item.data.method} {item.data.path} · HTTP {item.data.status_code}</code>}</div></article>;
            })}
          </div>
        </section>
      </div>
      <div className="brain-privacy"><span className="brain-privacy-dot"/><span>Privacy guard active</span><p>API records store endpoint, status, and timing metadata — never API keys, authorization headers, or raw request bodies.</p></div>
    </div>
  );
}
