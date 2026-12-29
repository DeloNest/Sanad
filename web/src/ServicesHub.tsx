import { useCallback, useEffect, useState } from 'react';
import { Button } from '@/components/ui/button';
import { Badge } from '@/components/ui/badge';
import { CheckCircle2, ExternalLink, LogIn, Mail, MessageSquare, Unlink, X } from 'lucide-react';
import { apiFetch } from './api';
import EmailHub from './EmailHub';
import MessagingChannelsHub from './MessagingChannelsHub';
import { McpServersPanel } from './components/McpServersPanel';
import { SearchEnginesCard } from './components/SearchEnginesCard';
import { InlineMiniBrowserCard } from './MessageContent';

interface ServiceItem {
  id: string;
  name: string;
  subtitle: string;
  login_url: string;
  home_url: string;
  category: string;
  connected: boolean;
  connected_at?: string | null;
  supports_native_window?: boolean;
}

interface Props {
  onNotify: (msg: string) => void;
  onAskSanad: (prompt: string) => void;
  onOpenBrowser: () => void;
}

function ServiceLogo({ id, size = 26 }: { id: string; size?: number }) {
  switch (id) {
    case 'google':
      return (
        <svg width={size} height={size} viewBox="0 0 24 24">
          <path fill="#4285F4" d="M22.56 12.25c0-.78-.07-1.53-.2-2.25H12v4.26h5.92c-.26 1.37-1.04 2.53-2.21 3.31v2.77h3.57c2.08-1.92 3.28-4.74 3.28-8.09z" />
          <path fill="#34A853" d="M12 23c2.97 0 5.46-.98 7.28-2.66l-3.57-2.77c-.98.66-2.23 1.06-3.71 1.06-2.86 0-5.29-1.93-6.16-4.53H2.18v2.84C3.99 20.53 7.7 23 12 23z" />
          <path fill="#FBBC05" d="M5.84 14.09c-.22-.66-.35-1.36-.35-2.09s.13-1.43.35-2.09V7.07H2.18C1.43 8.55 1 10.22 1 12s.43 3.45 1.18 4.93l2.85-2.22.81-.62z" />
          <path fill="#EA4335" d="M12 5.38c1.62 0 3.06.56 4.21 1.64l3.15-3.15C17.45 2.09 14.97 1 12 1 7.7 1 3.99 3.47 2.18 7.07l3.66 2.84c.87-2.6 3.3-4.53 6.16-4.53z" />
        </svg>
      );
    case 'microsoft':
      return (
        <svg width={size} height={size} viewBox="0 0 24 24">
          <rect x="2" y="2" width="9.2" height="9.2" fill="#F25022" rx="1" />
          <rect x="12.8" y="2" width="9.2" height="9.2" fill="#7FBA00" rx="1" />
          <rect x="2" y="12.8" width="9.2" height="9.2" fill="#00A4EF" rx="1" />
          <rect x="12.8" y="12.8" width="9.2" height="9.2" fill="#FFB900" rx="1" />
        </svg>
      );
    case 'whatsapp':
      return (
        <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="#25D366" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
          <path d="M21 11.5a8.38 8.38 0 0 1-.9 3.8 8.5 8.5 0 0 1-7.6 4.7 8.38 8.38 0 0 1-3.8-.9L3 21l1.9-5.7a8.38 8.38 0 0 1-.9-3.8 8.5 8.5 0 0 1 4.7-7.6 8.38 8.38 0 0 1 3.8-.9h.5a8.48 8.48 0 0 1 8 8v.5z" />
        </svg>
      );
    case 'telegram':
      return (
        <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="#29A9EB" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
          <path d="M22 2L11 13" />
          <path d="M22 2l-7 20-4-9-9-4 20-7z" />
        </svg>
      );
    case 'linkedin':
      return (
        <svg width={size} height={size} viewBox="0 0 24 24" fill="#0A66C2">
          <path d="M19 3a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h14m-.5 15.5v-5.3a3.26 3.26 0 0 0-3.26-3.26c-.85 0-1.84.52-2.28 1.3v-1.11h-2.79v8.37h2.79v-4.93c0-.77.62-1.4 1.39-1.4a1.4 1.4 0 0 1 1.4 1.4v4.93h2.75M6.88 8.56a1.68 1.68 0 0 0 1.68-1.68c0-.93-.75-1.69-1.68-1.69a1.69 1.69 0 0 0-1.69 1.69c0 .93.76 1.68 1.69 1.68m1.39 9.94v-8.37H5.5v8.37h2.77z" />
        </svg>
      );
    case 'adobe':
      return (
        <svg width={size} height={size} viewBox="0 0 24 24" fill="#FF0000">
          <path d="M14.58 3H22v18L14.58 3zM9.42 3H2v18L9.42 3zM12 9.6L16.75 21h-3.2l-1.45-3.6H9.4L12 9.6z" />
        </svg>
      );
    case 'notion':
      return (
        <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round">
          <rect x="4" y="3" width="16" height="18" rx="3" />
          <path d="M9 16V8l6 8V8" />
        </svg>
      );
    case 'github':
      return (
        <svg width={size} height={size} viewBox="0 0 24 24" fill="currentColor">
          <path d="M12 2A10 10 0 0 0 8.84 21.5c.5.08.66-.23.66-.5v-1.69c-2.77.6-3.36-1.34-3.36-1.34-.46-1.16-1.11-1.47-1.11-1.47-.91-.62.07-.6.07-.6 1 .07 1.53 1.03 1.53 1.03.87 1.52 2.34 1.07 2.91.83.09-.65.35-1.09.63-1.34-2.22-.25-4.55-1.11-4.55-4.92 0-1.11.38-2 1.03-2.71-.1-.25-.45-1.29.1-2.64 0 0 .84-.27 2.75 1.02.79-.22 1.65-.33 2.5-.33.85 0 1.71.11 2.5.33 1.91-1.29 2.75-1.02 2.75-1.02.55 1.35.2 2.39.1 2.64.65.71 1.03 1.6 1.03 2.71 0 3.82-2.34 4.66-4.57 4.91.36.31.69.92.69 1.85V21c0 .27.16.59.67.5A10 10 0 0 0 12 2z" />
        </svg>
      );
    default:
      return <Mail className="w-6 h-6" />;
  }
}

export default function ServicesHub({ onNotify, onAskSanad }: Props) {
  const [subTab, setSubTab] = useState<'messaging' | 'email_direct' | 'services' | 'mcp'>('messaging');
  const [services, setServices] = useState<ServiceItem[]>([]);
  const [oauthStatus, setOauthStatus] = useState<Record<string, { name: string; configured: boolean; connected: boolean; email: string; redirect_uri: string }>>({});
  const [showOauthConfig, setShowOauthConfig] = useState(false);
  const [oauthClientId, setOauthClientId] = useState('');
  const [oauthClientSecret, setOauthClientSecret] = useState('');
  const [selected, setSelected] = useState<ServiceItem | null>(null);
  const [signinPending, setSigninPending] = useState<string | null>(null);
  const [signinMode, setSigninMode] = useState<string>('');
  const [busy, setBusy] = useState(false);

  const loadServices = useCallback(async () => {
    try {
      const [list, oa] = await Promise.all([
        apiFetch<ServiceItem[]>('/v1/browser/services'),
        apiFetch<any>('/v1/oauth/status').catch(() => ({})),
      ]);
      setServices(list);
      setOauthStatus(oa || {});
      setSelected((cur) => (cur ? list.find((s) => s.id === cur.id) || cur : null));
    } catch (e: any) {
      onNotify(e.message || 'تعذر تحميل الخدمات');
    }
  }, [onNotify]);

  async function saveOauthConfig(provider: string) {
    if (!oauthClientId.trim() || !oauthClientSecret.trim()) {
      onNotify('أدخل Client ID و Client Secret');
      return;
    }
    try {
      await apiFetch(`/v1/oauth/${provider}/config`, {
        method: 'POST',
        body: JSON.stringify({ client_id: oauthClientId.trim(), client_secret: oauthClientSecret.trim() }),
      });
      setOauthClientId('');
      setOauthClientSecret('');
      setShowOauthConfig(false);
      onNotify('تم حفظ إعدادات OAuth2 — اضغط الآن «تسجيل الدخول الرسمي OAuth2»');
      await loadServices();
    } catch (e: any) {
      onNotify(e.message || 'فشل حفظ إعدادات OAuth2');
    }
  }

  useEffect(() => {
    loadServices();
  }, [loadServices]);

  async function startSignIn(svc: ServiceItem) {
    setBusy(true);
    try {
      const res = await apiFetch<{ ok: boolean; mode: string; message: string }>(
        `/v1/browser/services/${svc.id}/signin`,
        { method: 'POST' }
      );
      setSigninMode(res.mode || '');
      setSigninPending(svc.id);
      onNotify(res.message);
    } catch (e: any) {
      onNotify(e.message || `تعذر فتح صفحة تسجيل الدخول لـ ${svc.name}`);
    } finally {
      setBusy(false);
    }
  }

  async function finishSignIn(svc: ServiceItem) {
    setBusy(true);
    try {
      await apiFetch(`/v1/browser/services/${svc.id}/complete`, { method: 'POST' });
      setSigninPending(null);
      setSigninMode('');
      onNotify(`تم ربط وحفظ جلسة ${svc.name} بنجاح!`);
      await loadServices();
    } catch (e: any) {
      onNotify(e.message || 'تعذر حفظ الجلسة');
    } finally {
      setBusy(false);
    }
  }

  async function disconnect(svc: ServiceItem) {
    await apiFetch(`/v1/browser/services/${svc.id}`, { method: 'DELETE' });
    onNotify(`تم فصل ${svc.name}`);
    await loadServices();
  }

  function smartPromptFor(svc: ServiceItem): string {
    switch (svc.id) {
      case 'google':
        return 'افتح Gmail في متصفح سند الدائم وعطني ملخص آخر الإيميلات المهمة اليوم.';
      case 'microsoft':
        return 'افتح Outlook في متصفح سند الدائم وعطني ملخص أحدث الرسائل.';
      case 'whatsapp':
        return 'افتح واتساب ويب واقرأ لي أحدث الرسائل غير المقروءة.';
      case 'telegram':
        return 'افتح تيليجرام ويب واقرأ لي أحدث الرسائل.';
      case 'linkedin':
        return 'افتح LinkedIn Jobs وابحث لي عن وظائف تناسب سيرتي الذاتية.';
      default:
        return `افتح ${svc.name} (${svc.home_url}) في متصفح سند وأخبرني بآخر التحديثات.`;
    }
  }

  const webOnlyServices = services.filter((s) => s.id !== 'whatsapp' && s.id !== 'telegram');
  const connectedCount = webOnlyServices.filter((s) => s.connected).length;

  return (
    <div className="flex-1 flex flex-col overflow-hidden">
      {/* Clean Top Sub-Navigation */}
      <div className="px-6 md:px-8 pt-6 pb-2 flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold">الحسابات والخدمات</h1>
          <p className="text-sm mt-0.5" style={{ color: 'var(--s-secondary)' }}>
            اربط قنوات المراسلة المباشرة (واتساب وتيليجرام والبريد) بدون متصفح، أو خدمات الويب والوظائف
          </p>
        </div>
        <div className="s-tabs-track">
          <button
            type="button"
            data-active={subTab === 'messaging'}
            onClick={() => setSubTab('messaging')}
            className="s-tab"
          >
            المراسلة المباشرة
          </button>
          <button
            type="button"
            data-active={subTab === 'email_direct'}
            onClick={() => setSubTab('email_direct')}
            className="s-tab"
          >
            البريد المتعدد (IMAP)
          </button>
          <button
            type="button"
            data-active={subTab === 'services'}
            onClick={() => setSubTab('services')}
            className="s-tab"
          >
            خدمات الويب ({connectedCount})
          </button>
          <button
            type="button"
            data-active={subTab === 'mcp'}
            onClick={() => setSubTab('mcp')}
            className="s-tab"
          >
            خوادم MCP
          </button>
        </div>
      </div>

      {subTab === 'messaging' ? (
        <MessagingChannelsHub onNotify={onNotify} onAskSanad={onAskSanad} />
      ) : subTab === 'email_direct' ? (
        <EmailHub onNotify={onNotify} onAskSanad={onAskSanad} />
      ) : subTab === 'mcp' ? (
        <div className="flex-1 overflow-y-auto">
          <McpServersPanel onNotify={onNotify} />
          <div className="px-6 md:px-8 pb-8">
            <div className="max-w-4xl mx-auto">
              <SearchEnginesCard onNotify={onNotify} />
            </div>
          </div>
        </div>
      ) : (
        <div className="flex-1 overflow-y-auto px-6 md:px-8 py-4">
          <div className="max-w-4xl mx-auto grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
            {webOnlyServices.map((svc) => (
              <button
                key={svc.id}
                onClick={() => setSelected(svc)}
                className="s-card s-card-interactive p-5 text-right flex flex-col justify-between gap-4 group"
              >
                <div className="flex items-start justify-between gap-3">
                  <div
                    className="size-11 rounded-lg flex items-center justify-center shrink-0"
                    style={{ background: 'var(--s-canvas)', border: '1px solid var(--s-border)' }}
                  >
                    <ServiceLogo id={svc.id} size={26} />
                  </div>
                  <Badge
                    variant={svc.connected ? 'default' : 'secondary'}
                  >
                    {svc.connected ? 'متصل' : 'غير متصل'}
                  </Badge>
                </div>
                <div>
                  <div className="font-semibold text-base">{svc.name}</div>
                  <div className="text-xs mt-1 leading-relaxed" style={{ color: 'var(--s-secondary)' }}>
                    {svc.subtitle}
                  </div>
                </div>
                <div className="flex items-center justify-between pt-2 border-t text-xs" style={{ borderColor: 'var(--s-border)' }}>
                  <span style={{ color: svc.connected ? 'var(--s-success)' : 'var(--s-text)' }} className="font-medium">
                    {svc.connected ? 'إدارة الحساب' : 'Sign in · تسجيل الدخول'}
                  </span>
                  <LogIn className="w-3.5 h-3.5 opacity-60 group-hover:opacity-100" />
                </div>
              </button>
            ))}
          </div>
        </div>
      )}

      {/* Clean Sign-In Modal */}
      {selected && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center p-4"
          style={{ background: 'color-mix(in oklch, var(--shadow-color) 65%, transparent)' }}
          onClick={() => { if (!busy) setSelected(null); }}
        >
          <div
            className={`s-card p-6 w-full space-y-5 max-h-[92vh] overflow-y-auto ${
              signinPending === selected.id && signinMode === 'embedded_stream' ? 'max-w-3xl' : 'max-w-md'
            }`}
            style={{ boxShadow: 'var(--shadow-lg)' }}
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-start justify-between gap-3">
              <div className="flex items-center gap-3.5">
                <div
                  className="size-11 rounded-lg flex items-center justify-center"
                  style={{ background: 'var(--s-surface-2)' }}
                >
                  <ServiceLogo id={selected.id} size={24} />
                </div>
                <div>
                  <h3 className="text-base font-semibold flex items-center gap-2">
                    {selected.name}
                    {selected.connected && <CheckCircle2 className="w-4 h-4" style={{ color: 'var(--s-success)' }} />}
                  </h3>
                  <p className="text-xs mt-0.5" style={{ color: 'var(--s-secondary)' }}>{selected.subtitle}</p>
                </div>
              </div>
              <button onClick={() => setSelected(null)} className="p-1.5 rounded-md s-row" aria-label="إغلاق">
                <X className="w-4 h-4" />
              </button>
            </div>

            <div className="p-3.5 rounded-lg text-xs leading-relaxed space-y-1 bg-secondary/60" style={{ color: 'var(--s-secondary)' }}>
              <div>• ينقلك سند مباشرة إلى صفحة تسجيل الدخول الرسمية لـ <strong>{selected.name}</strong> عبر متصفح معزول خاص بسند.</div>
              <div>• كلمة مرورك لا تُخزَّن ولا تُرسل لأي نموذج ذكاء اصطناعي؛ تُحفظ جلسة الدخول محلياً فقط على جهازك.</div>
            </div>

            {signinPending === selected.id ? (
              <div className="space-y-3">
                {signinMode === 'embedded_stream' && (
                  <InlineMiniBrowserCard
                    payload={{
                      url: selected.login_url,
                      title: `تسجيل الدخول — ${selected.name}`,
                      reason: 'انقر أو اكتب أو امسح رمز QR داخل هذه النافذة ثم اضغط «تم تسجيل الدخول — حفظ الجلسة»',
                    }}
                    onNotify={onNotify}
                  />
                )}
                <div className="p-3 rounded-xl text-xs" style={{ background: 'var(--s-success-bg)', color: 'var(--s-success)' }}>
                  بعد إكمال تسجيل الدخول، اضغط الزر أدناه لحفظ الجلسة وتفعيلها للوكيل.
                </div>
                <Button
                  className="w-full"
                  disabled={busy}
                  onClick={() => finishSignIn(selected)}
                >
                  {busy ? 'جاري الحفظ...' : `تم تسجيل الدخول — حفظ جلسة ${selected.name}`}
                </Button>
              </div>
            ) : (
              <div className="space-y-2.5">
                <Button
                  className="w-full"
                  disabled={busy}
                  onClick={() => startSignIn(selected)}
                >
                  <LogIn data-icon="inline-start" />
                  {busy
                    ? 'جاري فتح صفحة تسجيل الدخول...'
                    : selected.connected
                    ? `تحديث تسجيل الدخول في ${selected.name}`
                    : `Sign in with ${selected.name}`}
                </Button>

                {selected.connected && (
                  <div className="grid grid-cols-2 gap-2 pt-1">
                    <button
                      onClick={() => {
                        const prompt = smartPromptFor(selected);
                        setSelected(null);
                        onAskSanad(prompt);
                      }}
                      className="py-2 px-3 text-xs s-btn-ghost flex items-center justify-center gap-1.5"
                    >
                      <MessageSquare className="w-3.5 h-3.5" /> اسأل سند الآن
                    </button>
                    <button
                      onClick={() => disconnect(selected)}
                      className="py-2 px-3 text-xs s-btn-danger flex items-center justify-center gap-1.5"
                    >
                      <Unlink className="w-3.5 h-3.5" /> فصل الحساب
                    </button>
                  </div>
                )}

                {(selected.id === 'google' || selected.id === 'microsoft') && (
                  <div className="pt-3 border-t border-border space-y-2.5">
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-xs font-semibold">الربط الرسمي السريع (OAuth2 API · 0.3 ثانية)</span>
                      {oauthStatus[selected.id]?.connected ? (
                        <span className="text-[11px]" style={{ color: 'var(--s-success)' }}>
                          متصل ({oauthStatus[selected.id].email})
                        </span>
                      ) : (
                        <button onClick={() => setShowOauthConfig((v) => !v)} className="text-[11px] underline" style={{ color: 'var(--s-secondary)' }}>
                          {showOauthConfig ? 'إخفاء' : 'إعداد OAuth2'}
                        </button>
                      )}
                    </div>
                    {oauthStatus[selected.id]?.configured && !oauthStatus[selected.id]?.connected && (
                      <a
                        href={`/v1/oauth/${selected.id}/start`}
                        className="w-full py-2 text-xs s-btn-primary flex items-center justify-center gap-1.5"
                      >
                        <LogIn className="w-3.5 h-3.5" /> تسجيل الدخول الرسمي OAuth2 لـ {selected.name}
                      </a>
                    )}
                    {oauthStatus[selected.id]?.connected && (
                      <button
                        onClick={async () => {
                          await apiFetch(`/v1/oauth/${selected.id}`, { method: 'DELETE' });
                          onNotify(`تم فصل OAuth2 لـ ${selected.name}`);
                          loadServices();
                        }}
                        className="text-xs s-btn-danger px-3 py-1"
                      >
                        فصل OAuth2
                      </button>
                    )}
                    {showOauthConfig && (
                      <div className="space-y-2 pt-1">
                        <div className="text-[11px] font-mono p-2 rounded-lg break-all" dir="ltr" style={{ background: 'var(--s-canvas)', color: 'var(--s-secondary)' }}>
                          Redirect URI: {oauthStatus[selected.id]?.redirect_uri}
                        </div>
                        <input value={oauthClientId} onChange={(e) => setOauthClientId(e.target.value)} placeholder="OAuth Client ID" dir="ltr" className="w-full px-3 py-2 text-xs s-input font-mono" />
                        <input type="password" value={oauthClientSecret} onChange={(e) => setOauthClientSecret(e.target.value)} placeholder="OAuth Client Secret" dir="ltr" className="w-full px-3 py-2 text-xs s-input font-mono" />
                        <button onClick={() => saveOauthConfig(selected.id)} className="w-full py-2 text-xs s-btn-primary">حفظ إعدادات OAuth2</button>
                      </div>
                    )}
                  </div>
                )}

                <a
                  href={selected.login_url}
                  target="_blank"
                  rel="noreferrer"
                  className="w-full py-1.5 text-[11px] flex items-center justify-center gap-1 opacity-70 hover:opacity-100"
                  style={{ color: 'var(--s-secondary)' }}
                >
                  <ExternalLink className="w-3 h-3" /> {selected.login_url}
                </a>
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
