import React from 'react';
import { ShieldAlert } from 'lucide-react';

export default function ConfirmationModal({ pending, onDecision, busy }) {
  if (!pending) return null;
  return (
    <div className="modal-backdrop" role="dialog" aria-modal="true">
      <div className="modal">
        <div className="row" style={{ marginBottom: 10 }}>
          <div style={{ padding: 8, borderRadius: 10, background: 'var(--warning-soft)', color: 'var(--warning)' }}>
            <ShieldAlert size={20} />
          </div>
          <div>
            <h3 style={{ fontSize: 16, fontWeight: 700 }}>Confirmation Required</h3>
            <div className="muted" style={{ fontSize: 12 }}>
              Action: <span className="mono">{pending.action_type}</span>
            </div>
          </div>
        </div>
        <p style={{ fontSize: 13.5, color: 'var(--text-secondary)', marginBottom: 14 }}>
          {pending.summary}
        </p>
        {pending.parameters && Object.keys(pending.parameters).length > 0 && (
          <pre
            className="mono"
            style={{
              background: 'var(--surface)',
              border: '1px solid var(--border)',
              borderRadius: 8,
              padding: 10,
              marginBottom: 16,
              overflowX: 'auto',
              fontSize: 11.5,
            }}
          >
            {JSON.stringify(pending.parameters, null, 2)}
          </pre>
        )}
        <div className="row" style={{ justifyContent: 'flex-end' }}>
          <button
            type="button"
            className="btn"
            disabled={busy}
            onClick={() => onDecision(pending.confirmation_id, false)}
          >
            Cancel
          </button>
          <button
            type="button"
            className="btn btn-primary"
            disabled={busy}
            onClick={() => onDecision(pending.confirmation_id, true)}
          >
            Approve & Execute
          </button>
        </div>
      </div>
    </div>
  );
}
