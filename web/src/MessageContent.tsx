import { useState } from 'react';
import hljs from 'highlight.js';

interface Segment {
  kind: 'text' | 'code';
  content: string;
  lang?: string;
}

function parseSegments(raw: string): Segment[] {
  const segments: Segment[] = [];
  const regex = /```([a-zA-Z0-9_+-]*)\n([\s\S]*?)```/g;
  let lastIdx = 0;
  let match: RegExpExecArray | null;
  while ((match = regex.exec(raw)) !== null) {
    if (match.index > lastIdx) {
      segments.push({ kind: 'text', content: raw.slice(lastIdx, match.index) });
    }
    segments.push({
      kind: 'code',
      lang: match[1] || 'text',
      content: match[2].replace(/\n$/, ''),
    });
    lastIdx = regex.lastIndex;
  }
  if (lastIdx < raw.length) {
    segments.push({ kind: 'text', content: raw.slice(lastIdx) });
  }
  return segments;
}

function CodeBlock({ code, lang }: { code: string; lang: string }) {
  const [copied, setCopied] = useState(false);

  let highlighted = '';
  try {
    if (lang && lang !== 'text' && hljs.getLanguage(lang)) {
      highlighted = hljs.highlight(code, { language: lang }).value;
    } else {
      highlighted = hljs.highlightAuto(code).value;
    }
  } catch {
    highlighted = code.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
  }

  return (
    <div
      className="my-3 rounded-2xl overflow-hidden text-left"
      dir="ltr"
      style={{ background: '#111114', border: '1px solid var(--s-border)' }}
    >
      <div
        className="flex items-center justify-between px-4 py-2 text-xs"
        style={{ background: '#16161A', borderBottom: '1px solid var(--s-border)', color: 'var(--s-secondary)' }}
      >
        <span className="font-mono uppercase tracking-wide">{lang || 'code'}</span>
        <button
          onClick={() => {
            navigator.clipboard.writeText(code).catch(() => {});
            setCopied(true);
            setTimeout(() => setCopied(false), 1600);
          }}
          className="px-2.5 py-0.5 rounded-full text-[11px] s-btn-ghost"
        >
          {copied ? 'تم النسخ' : 'نسخ'}
        </button>
      </div>
      <pre className="p-4 overflow-x-auto text-[13px] leading-relaxed m-0 font-mono">
        <code className="hljs font-mono" dangerouslySetInnerHTML={{ __html: highlighted }} />
      </pre>
    </div>
  );
}

function renderInlineText(text: string) {
  const parts = text.split(/(`[^`]+`)/g);
  return parts.map((p, idx) =>
    p.startsWith('`') && p.endsWith('`') && p.length > 2 ? (
      <code
        key={idx}
        dir="ltr"
        className="px-1.5 py-0.5 mx-0.5 rounded-md text-[13px] font-mono inline-block"
        style={{ background: 'var(--s-surface)', border: '1px solid var(--s-border)' }}
      >
        {p.slice(1, -1)}
      </code>
    ) : (
      <span key={idx}>{p}</span>
    )
  );
}

export function MessageContent({ text }: { text: string }) {
  const segments = parseSegments(text);
  return (
    <div className="space-y-1">
      {segments.map((seg, i) =>
        seg.kind === 'code' ? (
          <CodeBlock key={i} code={seg.content} lang={seg.lang || 'text'} />
        ) : (
          <div key={i} className="whitespace-pre-wrap text-[15px] leading-[1.8]">
            {renderInlineText(seg.content)}
          </div>
        )
      )}
    </div>
  );
}
