import React, { useState } from 'react';
import { Mic, MicOff, Send, OctagonX, PlayCircle, Loader2 } from 'lucide-react';

export default function TopBar({
  health,
  listening,
  interimText,
  onToggleMic,
  onRunCommand,
  runningCommand,
  onEmergencyToggle,
}) {
  const [text, setText] = useState('');
  const stopped = !!health?.emergency_stop?.stopped;
  const groqReady = !!health?.groq?.configured;
  const compOnline = health?.companion?.status === 'ok';

  const submit = async (e) => {
    e.preventDefault();
    const cleaned = text.trim();
    if (!cleaned || runningCommand) return;
    setText('');
    await onRunCommand(cleaned, 'typed');
  };

  return (
    <header className="topbar">
      <form className="command-bar" onSubmit={submit}>
        <input
          type="text"
          value={text}
          onChange={(e) => setText(e.target.value)}
          placeholder={listening ? (interimText || 'Listening...') : 'Ask SENTINEL to do anything...'}
          aria-label="Natural language command bar"
          disabled={runningCommand}
        />
        <button
          type="submit"
          className="btn btn-primary btn-sm"
          disabled={!text.trim() || runningCommand}
          title="Execute instruction"
        >
          {runningCommand ? <Loader2 size={14} className="spin" /> : <Send size={14} />}
          Run
        </button>
      </form>

      <button
        type="button"
        className={`mic-btn ${listening ? 'listening' : ''}`}
        onClick={onToggleMic}
        title={listening ? 'Stop listening' : 'Start voice input (no speech output)'}
        aria-label={listening ? 'Stop listening' : 'Start listening'}
      >
        {listening ? <Mic size={17} /> : <MicOff size={17} />}
      </button>

      <div className="status-pills">
        <span className={`pill ${groqReady ? 'ok' : 'warn'}`} title={health?.groq?.model || 'Groq'}>
          <span className="pill-dot" />
          {groqReady ? health.groq.model : 'Groq Unconfigured'}
        </span>
        <span className={`pill ${compOnline ? 'ok' : 'err'}`}>
          <span className="pill-dot" />
          {compOnline ? 'Companion' : 'Offline'}
        </span>
      </div>

      <button
        type="button"
        className={`btn btn-sm ${stopped ? 'btn-primary' : 'btn-danger'}`}
        onClick={onEmergencyToggle}
        title={stopped ? 'Resume SENTINEL' : 'Emergency Stop'}
      >
        {stopped ? <PlayCircle size={15} /> : <OctagonX size={15} />}
        {stopped ? 'Resume' : 'Stop'}
      </button>
    </header>
  );
}
