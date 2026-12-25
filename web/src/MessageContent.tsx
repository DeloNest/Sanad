import { useCallback, useEffect, useRef, useState, type MouseEvent, type ReactNode } from 'react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import hljs from 'highlight.js';
import { Button } from '@/components/ui/button';
import { Badge } from '@/components/ui/badge';
import {
  ArrowDown,
  ArrowRight,
  ArrowUp,
  Check,
  Copy,
  ExternalLink,
  Globe,
  RefreshCw,
  Save,
  X,
} from 'lucide-react';
import { apiFetch } from './api';

interface InlineSignInPayload {
  service_id: string;
  service_name: string;
  reason: string;
  resume_prompt: string;
}

interface InlineBrowserPayload {
  url: string;
  title?: string;
  reason?: string;
}

function extractInlineMarkers(raw: string): {
  cleanText: string;
  signIn: InlineSignInPayload | null;
  miniBrowser: InlineBrowserPayload | null;
} {
  let clean = raw;
  let signIn: InlineSignInPayload | null = null;
  let miniBrowser: InlineBrowserPayload | null = null;

  const sm = clean.match(/\[\[SANAD_SIGNIN:(\{[\s\S]*?\})\]\]/);
  if (sm) {
    try {
      signIn = JSON.parse(sm[1]) as InlineSignInPayload;
      clean = clean.replace(sm[0], '').trim();
    } catch {
      /* ignore */
    }
  }

  const bm = clean.match(/\[\[SANAD_BROWSER:(\{[\s\S]*?\})\]\]/);
  if (bm) {
    try {
      miniBrowser = JSON.parse(bm[1]) as InlineBrowserPayload;
      clean = clean.replace(bm[0], '').trim();
    } catch {
      /* ignore */
    }
  }

  return { cleanText: clean, signIn, miniBrowser };
}

function formatLinkLabel(href: string, children: ReactNode): ReactNode {
  if (typeof children === 'string') {
    const trimmed = children.trim();
    if (/^https?:\/\//i.test(trimmed) && trimmed.length > 44) {
      try {
        const u = new URL(trimmed);
        return u.hostname.replace(/^www\./, '');
      } catch {
        return `${trimmed.slice(0, 38)}…`;
      }
    }
  }
  if (!children && href) {
    try {
      return new URL(href).hostname.replace(/^www\./, '');
    } catch {
      return 'رابط';
    }
  }
  return children;
}

function InlineSignInCard({
  payload,
  connected,
  onResume,
  onNotify,
}: {
  payload: InlineSignInPayload;
  connected?: boolean;
  onResume?: (prompt: string) => void;
  onNotify?: (msg: string) => void;
}) {
  const [stage, setStage] = useState<'idle' | 'waiting' | 'done'>(connected ? 'done' : 'idle');
  const [signinMode, setSigninMode] = useState<string>('');
  const [busy, setBusy] = useState(false);
  const effectiveStage = stage === 'done' || connected ? 'done' : stage;

  async function start() {
    setBusy(true);
    try {
      const res = await apiFetch<{ message?: string; mode?: string }>(`/v1/browser/services/${payload.service_id}/signin`, {
        method: 'POST',
      });
      setSigninMode(res.mode || '');
      setStage('waiting');
      onNotify?.(res.message || `تم فتح صفحة تسجيل الدخول لـ ${payload.service_name}`);
    } catch (e: any) {
      onNotify?.(e.message || `تعذر فتح صفحة ${payload.service_name}`);
    } finally {
      setBusy(false);
    }
  }

  async function completeAndResume() {
    setBusy(true);
    try {
      await apiFetch(`/v1/browser/services/${payload.service_id}/complete`, { method: 'POST' });
      setStage('done');
      onNotify?.(`تم حفظ جلسة ${payload.service_name} — جاري إكمال طلبك تلقائياً...`);
      if (onResume && payload.resume_prompt) {
        onResume(payload.resume_prompt);
      }
    } catch (e: any) {
      onNotify?.(e.message || 'تعذر حفظ الجلسة');
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="s-card p-4 mt-3 space-y-3" style={{ borderColor: 'var(--s-border-strong)' }}>
      <div className="flex items-center justify-between gap-2">
        <div>
          <div className="text-sm font-semibold">يلزم تسجيل الدخول في {payload.service_name}</div>
          <div className="text-xs mt-0.5" style={{ color: 'var(--s-secondary)' }}>{payload.reason}</div>
        </div>
        <Badge variant={effectiveStage === 'done' ? 'default' : 'secondary'}>
          {effectiveStage === 'done' ? 'متصل' : 'إجراء مطلوب'}
        </Badge>
      </div>
      {effectiveStage === 'idle' && (
        <Button disabled={busy} onClick={start} className="w-full" size="sm">
          {busy ? 'جاري فتح صفحة تسجيل الدخول...' : `Sign in with ${payload.service_name}`}
        </Button>
      )}
      {effectiveStage === 'waiting' && (
        <div className="space-y-3">
          {signinMode === 'embedded_stream' && (
            <InlineMiniBrowserCard
              payload={{
                url: '',
                title: `تسجيل الدخول — ${payload.service_name}`,
                reason: 'سجّل دخولك أو امسح رمز QR هنا ثم اضغط حفظ وإكمال الطلب',
              }}
              onNotify={onNotify}
            />
          )}
          <Button disabled={busy} onClick={completeAndResume} className="w-full" size="sm">
            {busy ? 'جاري الحفظ والإكمال...' : 'تم تسجيل الدخول — أكمل طلبي تلقائياً'}
          </Button>
        </div>
      )}
      {effectiveStage === 'done' && (
        <div className="text-xs" style={{ color: 'var(--s-success)' }}>
          {stage === 'done' && !connected
            ? 'تم الربط بنجاح وجاري إكمال طلبك.'
            : `حساب ${payload.service_name} متصل وجاهز.`}
        </div>
      )}
    </div>
  );
}

export function InlineMiniBrowserCard({
  payload,
  onNotify,
}: {
  payload: InlineBrowserPayload;
  onNotify?: (msg: string) => void;
}) {
  const [open, setOpen] = useState(true);
  const [live, setLive] = useState(true);
  const [busy, setBusy] = useState(false);
  const [frame, setFrame] = useState<string | null>(null);
  const [curUrl, setCurUrl] = useState(payload.url || '');
  const [curTitle, setCurTitle] = useState(payload.title || 'المتصفح المصغّر');
  const [typeText, setTypeText] = useState('');
  const imgRef = useRef<HTMLImageElement | null>(null);

  const fetchFrame = useCallback(async () => {
    try {
      const r = await apiFetch<{ running: boolean; url?: string; title?: string; image_b64: string | null }>(
        '/v1/browser/frame'
      );
      if (r.image_b64) setFrame(r.image_b64);
      if (r.url) setCurUrl(r.url);
      if (r.title) setCurTitle(r.title);
    } catch {
      /* ignore polling error */
    }
  }, []);

  useEffect(() => {
    if (!open) return;
    fetchFrame();
    if (!live) return;
    const id = window.setInterval(fetchFrame, 1800);
    return () => window.clearInterval(id);
  }, [open, live, fetchFrame]);

  async function interact(body: Record<string, unknown>) {
    setBusy(true);
    try {
      const r = await apiFetch<{ url?: string; title?: string; image_b64?: string | null }>(
        '/v1/browser/live-interact',
        { method: 'POST', body: JSON.stringify(body) }
      );
      if (r.image_b64) setFrame(r.image_b64);
      if (r.url) setCurUrl(r.url);
      if (r.title) setCurTitle(r.title);
    } catch (e: any) {
      onNotify?.(e.message || 'تعذر تنفيذ التفاعل في المتصفح');
    } finally {
      setBusy(false);
    }
  }

  function handleImageClick(e: MouseEvent<HTMLImageElement>) {
    if (busy || !imgRef.current) return;
    const rect = imgRef.current.getBoundingClientRect();
    const x_ratio = (e.clientX - rect.left) / rect.width;
    const y_ratio = (e.clientY - rect.top) / rect.height;
    interact({ action: 'click_xy', x_ratio, y_ratio });
  }

  async function saveSession() {
    setBusy(true);
    try {
      const r = await apiFetch<{ ok: boolean }>('/v1/browser/save-state', { method: 'POST' });
      onNotify?.(r.ok ? 'تم حفظ جلسة المتصفح بنجاح' : 'تعذر حفظ الجلسة');
    } catch (e: any) {
      onNotify?.(e.message || 'تعذر حفظ الجلسة');
    } finally {
      setBusy(false);
    }
  }

  if (!open) {
    return (
      <div className="s-card px-4 py-3 mt-3 flex items-center justify-between gap-3">
        <div className="flex items-center gap-2.5 min-w-0">
          <Globe size={15} style={{ color: 'var(--s-secondary)' }} />
          <span className="text-xs font-medium truncate">{curTitle}</span>
        </div>
        <Button size="xs" variant="secondary" onClick={() => setOpen(true)}>
          فتح المتصفح المصغّر
        </Button>
      </div>
    );
  }

  return (
    <div className="s-card mt-3 overflow-hidden" style={{ boxShadow: 'var(--shadow-sm)' }}>
      {/* Header Bar */}
      <div className="px-3.5 py-2.5 border-b border-border/80 flex items-center justify-between gap-2 bg-secondary/45">
        <div className="flex items-center gap-2 min-w-0">
          <Globe size={15} style={{ color: 'var(--s-secondary)' }} className="shrink-0" />
          <div className="min-w-0">
            <div className="text-xs font-semibold truncate">{curTitle}</div>
            {payload.reason && (
              <div className="text-xs truncate" style={{ color: 'var(--s-muted)' }}>{payload.reason}</div>
            )}
          </div>
        </div>
        <div className="flex items-center gap-1 shrink-0">
          <Button size="xs" variant={live ? 'default' : 'outline'} onClick={() => setLive((v) => !v)}>
            {live ? 'بث حي' : 'متوقف'}
          </Button>
          <Button size="xs" variant="outline" disabled={busy} onClick={saveSession} title="حفظ جلسة تسجيل الدخول">
            <Save data-icon="inline-start" />
            <span>حفظ</span>
          </Button>
          <button
            type="button"
            onClick={() => setOpen(false)}
            title="إخفاء المتصفح المصغّر"
            aria-label="إخفاء المتصفح المصغّر"
            className="size-7 rounded-md flex items-center justify-center s-row"
            style={{ color: 'var(--s-secondary)' }}
          >
            <X size={14} />
          </button>
        </div>
      </div>

      {/* Navigation & Scroll Strip */}
      <div className="px-3 py-2 border-b border-border/60 flex items-center gap-1.5">
        <button
          type="button"
          disabled={busy}
          onClick={() => interact({ action: 'back' })}
          title="رجوع"
          className="size-7 rounded-md flex items-center justify-center s-row shrink-0"
          style={{ color: 'var(--s-secondary)' }}
        >
          <ArrowRight size={14} />
        </button>
        <button
          type="button"
          disabled={busy}
          onClick={() => interact({ action: 'reload' })}
          title="تحديث"
          className="size-7 rounded-md flex items-center justify-center s-row shrink-0"
          style={{ color: 'var(--s-secondary)' }}
        >
          <RefreshCw size={13} />
        </button>
        <input
          value={curUrl}
          onChange={(e) => setCurUrl(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === 'Enter' && curUrl.trim()) interact({ action: 'navigate', url: curUrl.trim() });
          }}
          dir="ltr"
          placeholder="https://..."
          className="flex-1 min-w-0 px-2.5 py-1 text-xs s-input font-mono"
        />
        <button
          type="button"
          disabled={busy}
          onClick={() => interact({ action: 'scroll', delta_y: -420 })}
          title="تمرير لأعلى"
          className="size-7 rounded-md flex items-center justify-center s-row shrink-0"
          style={{ color: 'var(--s-secondary)' }}
        >
          <ArrowUp size={13} />
        </button>
        <button
          type="button"
          disabled={busy}
          onClick={() => interact({ action: 'scroll', delta_y: 420 })}
          title="تمرير لأسفل"
          className="size-7 rounded-md flex items-center justify-center s-row shrink-0"
          style={{ color: 'var(--s-secondary)' }}
        >
          <ArrowDown size={13} />
        </button>
      </div>

      {/* Interactive Live Viewport (Click directly on the page!) */}
      <div className="relative bg-background">
        {frame ? (
          <img
            ref={imgRef}
            src={`data:image/png;base64,${frame}`}
            alt="المتصفح المصغّر التفاعلي"
            onClick={handleImageClick}
            className={`w-full block select-none ${busy ? 'opacity-80 cursor-wait' : 'cursor-pointer'}`}
          />
        ) : (
          <div className="h-56 flex items-center justify-center text-xs" style={{ color: 'var(--s-muted)' }}>
            جاري تحميل العرض الحي للمتصفح...
          </div>
        )}
      </div>

      {/* Quick Type Bar */}
      <div className="px-3 py-2 border-t border-border/60 flex items-center gap-2 bg-secondary/30">
        <input
          value={typeText}
          onChange={(e) => setTypeText(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === 'Enter' && typeText.trim()) {
              const t = typeText;
              setTypeText('');
              interact({ action: 'type', text: t, key: 'Enter' });
            }
          }}
          placeholder="انقر على أي حقل بالأعلى ثم اكتب هنا واضغط Enter..."
          className="flex-1 px-2.5 py-1.5 text-xs s-input"
        />
        <Button
          size="xs"
          variant="secondary"
          disabled={busy || !typeText.trim()}
          onClick={() => {
            const t = typeText;
            setTypeText('');
            interact({ action: 'type', text: t, key: 'Enter' });
          }}
        >
          إدخال
        </Button>
      </div>
    </div>
  );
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
      className="my-3.5 overflow-hidden text-left"
      dir="ltr"
      style={{
        background: 'var(--sidebar)',
        border: '1px solid var(--border)',
        borderRadius: 'var(--radius)',
        boxShadow: 'var(--shadow-xs)',
      }}
    >
      <div
        className="flex items-center justify-between px-3.5 py-2 text-xs"
        style={{ background: 'var(--card)', borderBottom: '1px solid var(--border)', color: 'var(--muted-foreground)' }}
      >
        <span className="font-mono text-xs uppercase tracking-wider">{lang || 'code'}</span>
        <button
          type="button"
          onClick={() => {
            navigator.clipboard.writeText(code).catch(() => {});
            setCopied(true);
            setTimeout(() => setCopied(false), 1600);
          }}
          className="inline-flex items-center gap-1 px-2 py-0.5 rounded-md text-xs hover:text-foreground transition-colors"
          style={{ color: 'var(--muted-foreground)' }}
        >
          {copied ? <Check size={12} /> : <Copy size={12} />}
          <span>{copied ? 'تم النسخ' : 'نسخ'}</span>
        </button>
      </div>
      <pre className="p-3.5 overflow-x-auto text-[13px] leading-relaxed m-0 font-mono">
        <code className="hljs font-mono" dangerouslySetInnerHTML={{ __html: highlighted }} />
      </pre>
    </div>
  );
}

export function MessageContent({
  text,
  connectedServices,
  onResumePrompt,
  onNotify,
}: {
  text: string;
  connectedServices?: Set<string>;
  onResumePrompt?: (prompt: string) => void;
  onNotify?: (msg: string) => void;
}) {
  const [copiedMsg, setCopiedMsg] = useState(false);
  const { cleanText, signIn, miniBrowser } = extractInlineMarkers(text);

  return (
    <div className="group min-w-0 max-w-full">
      <div className="sanad-prose">
        <ReactMarkdown
          remarkPlugins={[remarkGfm]}
          components={{
            pre({ children }) {
              return <>{children}</>;
            },
            code({ className, children, ...props }) {
              const match = /language-([a-zA-Z0-9_+-]+)/.exec(className || '');
              const raw = String(children ?? '').replace(/\n$/, '');
              const isBlock = Boolean(match) || raw.includes('\n');
              if (isBlock) {
                return <CodeBlock code={raw} lang={match?.[1] || 'text'} />;
              }
              return (
                <code
                  dir="ltr"
                  className="px-1.5 py-0.5 mx-0.5 rounded-md text-[13px] font-mono inline-block align-baseline"
                  style={{
                    background: 'var(--secondary)',
                    border: '1px solid var(--border)',
                    color: 'var(--foreground)',
                  }}
                  {...props}
                >
                  {children}
                </code>
              );
            },
            a({ href, children }) {
              const safeHref = href || '#';
              const label = formatLinkLabel(safeHref, children);
              return (
                <a
                  href={safeHref}
                  target="_blank"
                  rel="noopener noreferrer"
                  title={safeHref}
                  className="inline-flex items-center gap-1 px-1.5 py-0.5 mx-0.5 rounded-md text-[13px] font-medium no-underline transition-colors align-baseline"
                  style={{
                    background: 'var(--secondary)',
                    border: '1px solid var(--border)',
                    color: 'var(--foreground)',
                  }}
                >
                  <span className="truncate max-w-[240px]">{label}</span>
                  <ExternalLink size={11} style={{ color: 'var(--muted-foreground)', flexShrink: 0 }} />
                </a>
              );
            },
            table({ children }) {
              return (
                <div
                  className="my-3.5 overflow-x-auto rounded-lg"
                  style={{ border: '1px solid var(--border)', background: 'var(--card)' }}
                >
                  <table>{children}</table>
                </div>
              );
            },
          }}
        >
          {cleanText}
        </ReactMarkdown>
      </div>

      {signIn && (
        <InlineSignInCard
          payload={signIn}
          connected={Boolean(connectedServices?.has(signIn.service_id))}
          onResume={onResumePrompt}
          onNotify={onNotify}
        />
      )}

      {miniBrowser && <InlineMiniBrowserCard payload={miniBrowser} onNotify={onNotify} />}

      {cleanText.trim().length > 0 && (
        <div className="mt-2 opacity-0 group-hover:opacity-100 transition-opacity flex items-center gap-1.5">
          <button
            type="button"
            onClick={() => {
              navigator.clipboard.writeText(cleanText).catch(() => {});
              setCopiedMsg(true);
              setTimeout(() => setCopiedMsg(false), 1500);
            }}
            className="inline-flex items-center gap-1 text-xs px-2 py-1 rounded-md hover:bg-muted transition-colors"
            style={{ color: 'var(--muted-foreground)' }}
          >
            {copiedMsg ? <Check size={12} /> : <Copy size={12} />}
            <span>{copiedMsg ? 'تم النسخ' : 'نسخ'}</span>
          </button>
        </div>
      )}
    </div>
  );
}
