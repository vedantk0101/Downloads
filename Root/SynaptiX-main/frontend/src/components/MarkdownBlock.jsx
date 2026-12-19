import React, { useState } from 'react';
import { Copy, Check } from 'lucide-react';

function CodeSnippet({ language, code }) {
  const [copied, setCopied] = useState(false);
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(code);
      setCopied(true);
      setTimeout(() => setCopied(false), 1600);
    } catch {
      // ignore clipboard denial
    }
  };
  return (
    <div className="code-block">
      <div className="code-header">
        <span>{language || 'code'}</span>
        <button
          type="button"
          className="btn btn-sm"
          style={{ background: 'transparent', borderColor: '#3f3f46', color: '#e4e4e7', padding: '2px 7px' }}
          onClick={copy}
        >
          {copied ? <Check size={12} /> : <Copy size={12} />}
          {copied ? 'Copied' : 'Copy'}
        </button>
      </div>
      <pre><code>{code}</code></pre>
    </div>
  );
}

export default function MarkdownBlock({ content }) {
  if (!content) return null;
  const parts = [];
  const regex = /```([a-zA-Z0-9_+-]*)\n([\s\S]*?)```/g;
  let lastIndex = 0;
  let match;
  let key = 0;
  while ((match = regex.exec(content)) !== null) {
    if (match.index > lastIndex) {
      parts.push(<span key={key++}>{content.slice(lastIndex, match.index)}</span>);
    }
    parts.push(<CodeSnippet key={key++} language={match[1]} code={match[2].replace(/\n$/, '')} />);
    lastIndex = regex.lastIndex;
  }
  if (lastIndex < content.length) {
    parts.push(<span key={key++}>{content.slice(lastIndex)}</span>);
  }
  return <div>{parts}</div>;
}
