import { useCallback, useEffect, useState } from 'react';
import { Button } from '@/components/ui/button';
import { Badge } from '@/components/ui/badge';
import {
  CheckCircle2,
  ExternalLink,
  LogIn,
  MessageSquare,
  ShieldCheck,
  Unlink,
  X,
} from 'lucide-react';
import { apiFetch } from './api';
import MessagingChannelsHub from './MessagingChannelsHub';
import { McpServersPanel } from './components/McpServersPanel';
import { BrandLogo } from './components/BrandLogos';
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
  onOpenSettingsSection?: (section: 'search' | 'advanced_email') => void;
}

const SOCIAL_IDS = new Set(['instagram', 'facebook', 'tiktok', 'x', 'discord']);
const WORK_IDS = new Set(['notion', 'github', 'linkedin', 'adobe', 'canva', 'slack']);

function methodBadgeFor(id: string): string {
  switch (id) {
    case 'instagram':
    case 'facebook':
      return 'إشعارات / متصفح معزول';
    case 'tiktok':
    case 'x':
    case 'discord':
      return 'متصفح معزول بموافقة بشرية';
    default:
      return 'جلسة معزولة محلية';
  }
}

export default function ServicesHub({ onNotify, onAskSanad, onOpenSettingsSection }: Props) {
  const [subTab, setSubTab] = useState<'overview' | 'messaging' | 'mcp'>('overview');
  const [services, setServices] = useState<ServiceItem[]>([]);
  const [oauthStatus, setOauthStatus] = useState<
    Record<string, { name: string; configured: boolean; connected: boolean; email: string; redirect_uri: string }>
  >({});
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
        apiFetch<Record<string, { name: string; configured: boolean; connected: boolean; email: string; redirect_uri: string }>>('/v1/oauth/status').catch(() => ({})),
      ]);
      setServices(list);
      setOauthStatus(oa || {});
      setSelected((cur) => (cur ? list.find((s) => s.id === cur.id) || cur : null));
    } catch (e: any) {
      onNotify(e.message || 'تعذر تحميل التطبيقات');
    }
  }, [onNotify]);

  useEffect(() => {
    loadServices();
  }, [loadServices]);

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
      case 'linkedin':
        return 'افتح LinkedIn Jobs وابحث لي عن وظائف تناسب سيرتي الذاتية.';
      default:
        return `افتح ${svc.name} (${svc.home_url}) في متصفح سند وأخبرني بآخر التحديثات.`;
    }
  }

  const googleSvc = services.find((s) => s.id === 'google');
  const microsoftSvc = services.find((s) => s.id === 'microsoft');
  const socialSvcs = services.filter((s) => SOCIAL_IDS.has(s.id));
  const workSvcs = services.filter(
    (s) => WORK_IDS.has(s.id) || (!['google', 'microsoft', 'whatsapp', 'telegram'].includes(s.id) && !SOCIAL_IDS.has(s.id))
  );

  const googleConnected = Boolean(googleSvc?.connected || oauthStatus.google?.connected);
  const microsoftConnected = Boolean(microsoftSvc?.connected || oauthStatus.microsoft?.connected);

  return (
    <div className="flex-1 flex flex-col overflow-hidden">
      {/* Clean Top Sub-Navigation */}
      <div className="px-5 md:px-8 pt-6 pb-3 flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-extrabold tracking-tight">التطبيقات والربط</h1>
          <p className="text-xs sm:text-sm mt-0.5" style={{ color: 'var(--s-secondary)' }}>
            تسجيل دخول واحد بـ Google، قنوات التواصل المباشرة والاجتماعية، وأدوات الإنتاجية — كلها بموافقتك البشرية.
          </p>
        </div>
        <div className="s-tabs-track">
          <button
            type="button"
            data-active={subTab === 'overview'}
            onClick={() => setSubTab('overview')}
            className="s-tab"
          >
            الكل
          </button>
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
      ) : subTab === 'mcp' ? (
        <div className="flex-1 overflow-y-auto">
          <McpServersPanel onNotify={onNotify} />
        </div>
      ) : (
        <div className="flex-1 overflow-y-auto px-5 md:px-8 py-4">
          <div className="max-w-5xl mx-auto space-y-7 pb-8">
            {/* Section 1: Core Single Sign-On */}
            <section className="space-y-3">
              <div className="flex items-center justify-between gap-2">
                <div className="flex items-center gap-2 text-sm font-bold">
                  <span className="w-2 h-2 rounded-full" style={{ background: 'var(--s-accent)' }} />
                  ١. الحسابات الأساسية (تسجيل دخول واحد موحّد)
                </div>
                <span className="hidden sm:inline-flex items-center gap-1 text-xs" style={{ color: 'var(--s-success)' }}>
                  <ShieldCheck className="w-3.5 h-3.5" />
                  آمن بدون محاكي أندرويد ثقيل
                </span>
              </div>

              <div className="grid grid-cols-1 md:grid-cols-12 gap-4">
                {/* Featured Google Card */}
                {googleSvc && (
                  <button
                    type="button"
                    onClick={() => setSelected(googleSvc)}
                    className="md:col-span-7 s-card s-card-interactive p-5 text-right flex flex-col justify-between gap-4"
                  >
                    <div className="flex items-start justify-between gap-3">
                      <div className="flex items-start gap-3.5">
                        <div className="size-12 rounded-2xl flex items-center justify-center shrink-0 bg-white shadow-sm">
                          <BrandLogo id="google" size={26} />
                        </div>
                        <div>
                          <div className="text-base font-extrabold">تسجيل الدخول عبر Google</div>
                          <p className="text-xs mt-1 leading-relaxed" style={{ color: 'var(--s-secondary)' }}>
                            يربط <strong>Gmail والتقويم وGoogle Drive</strong> رسمياً عبر OAuth2، ويحفظ جلستك في المتصفح المعزول لتعمل ميزة «المتابعة عبر Google» في التطبيقات المربوطة.
                          </p>
                        </div>
                      </div>
                      <Badge variant={googleConnected ? 'default' : 'secondary'} className="shrink-0">
                        {googleConnected ? 'متصل' : 'غير متصل'}
                      </Badge>
                    </div>
                    <div className="flex items-center justify-between pt-3 border-t text-xs" style={{ borderColor: 'var(--s-border)' }}>
                      <span style={{ color: 'var(--s-muted)' }}>
                        {oauthStatus.google?.email ? `الحساب: ${oauthStatus.google.email}` : 'OAuth2 رسمي + جلسة متصفح مشتركة'}
                      </span>
                      <span className="font-bold flex items-center gap-1" style={{ color: googleConnected ? 'var(--s-success)' : 'var(--s-accent)' }}>
                        {googleConnected ? 'إدارة الحساب' : 'ربط الآن'}
                        <LogIn className="w-3.5 h-3.5" />
                      </span>
                    </div>
                  </button>
                )}

                {/* Microsoft 365 Card */}
                {microsoftSvc && (
                  <button
                    type="button"
                    onClick={() => setSelected(microsoftSvc)}
                    className="md:col-span-5 s-card s-card-interactive p-5 text-right flex flex-col justify-between gap-4"
                  >
                    <div className="flex items-start justify-between gap-3">
                      <div className="flex items-start gap-3">
                        <div className="size-12 rounded-2xl flex items-center justify-center shrink-0" style={{ background: 'rgba(255,255,255,0.08)', border: '1px solid var(--s-border)' }}>
                          <BrandLogo id="microsoft" size={26} />
                        </div>
                        <div>
                          <div className="text-base font-extrabold">Microsoft 365</div>
                          <p className="text-xs mt-1 leading-relaxed" style={{ color: 'var(--s-secondary)' }}>
                            Outlook · OneDrive · التقويم عبر OAuth2 الرسمي أو الجلسة المعزولة.
                          </p>
                        </div>
                      </div>
                      <Badge variant={microsoftConnected ? 'default' : 'secondary'} className="shrink-0">
                        {microsoftConnected ? 'متصل' : 'غير متصل'}
                      </Badge>
                    </div>
                    <div className="flex items-center justify-between pt-3 border-t text-xs" style={{ borderColor: 'var(--s-border)' }}>
                      <span style={{ color: 'var(--s-muted)' }}>OAuth2 / متصفح معزول</span>
                      <span className="font-bold flex items-center gap-1" style={{ color: microsoftConnected ? 'var(--s-success)' : 'var(--s-accent)' }}>
                        {microsoftConnected ? 'إدارة الحساب' : 'ربط الحساب'}
                        <LogIn className="w-3.5 h-3.5" />
                      </span>
                    </div>
                  </button>
                )}
              </div>
            </section>

            {/* Section 2: Messaging & Social */}
            <section className="space-y-3">
              <div className="flex items-center gap-2 text-sm font-bold">
                <span className="w-2 h-2 rounded-full" style={{ background: 'var(--s-success)' }} />
                ٢. المراسلة والتواصل الاجتماعي
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3.5">
                {/* Direct Messaging Shortcuts with Official Brand Logos */}
                {[
                  {
                    id: 'whatsapp',
                    name: 'WhatsApp',
                    desc: 'جسر بروتوكول مباشر خفيف (Baileys QR) أو Cloud API الرسمي بدون متصفح.',
                    method: 'بروتوكول مباشر',
                    badge: 'إدارة القناة',
                  },
                  {
                    id: 'telegram',
                    name: 'Telegram',
                    desc: 'ربط رسمي عبر Bot API و Business Bot بموافقة بشرية.',
                    method: 'API رسمي',
                    badge: 'إدارة البوت',
                  },
                  {
                    id: 'android',
                    name: 'إشعارات الجوال (RemoteInput)',
                    desc: 'التقاط إشعارات جوالك الحقيقي والرد الآمن على واتساب وInstagram وSMS.',
                    method: 'آمن 100%',
                    badge: 'نشط تلقائياً',
                  },
                ].map((ch) => (
                  <button
                    key={ch.id}
                    type="button"
                    onClick={() => setSubTab('messaging')}
                    className="s-card s-card-interactive p-4 text-right flex flex-col justify-between gap-3"
                  >
                    <div className="flex items-start justify-between gap-2">
                      <div className="size-11 rounded-2xl flex items-center justify-center shrink-0" style={{ background: 'rgba(255,255,255,0.08)', border: '1px solid var(--s-border)' }}>
                        <BrandLogo id={ch.id} size={26} />
                      </div>
                      <span className="s-chip" style={ch.id === 'android' ? { background: 'var(--s-success-bg)', color: 'var(--s-success)', borderColor: 'transparent' } : undefined}>
                        {ch.badge}
                      </span>
                    </div>
                    <div>
                      <div className="font-extrabold text-sm">{ch.name}</div>
                      <p className="text-xs mt-1 leading-relaxed" style={{ color: 'var(--s-secondary)' }}>{ch.desc}</p>
                    </div>
                    <div className="flex items-center justify-between pt-2 border-t text-xs" style={{ borderColor: 'var(--s-border)' }}>
                      <span className="s-chip">{ch.method}</span>
                      <span className="font-bold" style={{ color: 'var(--s-accent)' }}>فتح ←</span>
                    </div>
                  </button>
                ))}

                {/* Social Browser / Notification Services (Instagram, Facebook, TikTok, X, Discord) */}
                {socialSvcs.map((svc) => (
                  <button
                    key={svc.id}
                    type="button"
                    onClick={() => setSelected(svc)}
                    className="s-card s-card-interactive p-4 text-right flex flex-col justify-between gap-3"
                  >
                    <div className="flex items-start justify-between gap-2">
                      <div className="size-11 rounded-2xl flex items-center justify-center shrink-0" style={{ background: 'rgba(255,255,255,0.08)', border: '1px solid var(--s-border)' }}>
                        <BrandLogo id={svc.id} size={26} />
                      </div>
                      <Badge variant={svc.connected ? 'default' : 'secondary'}>
                        {svc.connected ? 'متصل' : 'متاح للربط'}
                      </Badge>
                    </div>
                    <div>
                      <div className="font-extrabold text-sm">{svc.name}</div>
                      <p className="text-xs mt-1 leading-relaxed" style={{ color: 'var(--s-secondary)' }}>{svc.subtitle}</p>
                    </div>
                    <div className="flex items-center justify-between pt-2 border-t text-xs" style={{ borderColor: 'var(--s-border)' }}>
                      <span className="s-chip">{methodBadgeFor(svc.id)}</span>
                      <span className="font-bold" style={{ color: svc.connected ? 'var(--s-success)' : 'var(--s-accent)' }}>
                        {svc.connected ? 'إدارة ←' : 'ربط ←'}
                      </span>
                    </div>
                  </button>
                ))}
              </div>
            </section>

            {/* Section 3: Productivity, Dev & Creative */}
            <section className="space-y-3">
              <div className="flex items-center gap-2 text-sm font-bold">
                <span className="w-2 h-2 rounded-full" style={{ background: 'var(--s-info)' }} />
                ٣. الإنتاجية والبرمجة والإبداع
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3.5">
                {workSvcs.map((svc) => (
                  <button
                    key={svc.id}
                    type="button"
                    onClick={() => setSelected(svc)}
                    className="s-card s-card-interactive p-4 text-right flex flex-col justify-between gap-3"
                  >
                    <div className="flex items-start justify-between gap-2">
                      <div className="size-11 rounded-2xl flex items-center justify-center shrink-0" style={{ background: 'rgba(255,255,255,0.08)', border: '1px solid var(--s-border)' }}>
                        <BrandLogo id={svc.id} size={24} />
                      </div>
                      <Badge variant={svc.connected ? 'default' : 'secondary'}>
                        {svc.connected ? 'متصل' : 'غير متصل'}
                      </Badge>
                    </div>
                    <div>
                      <div className="font-extrabold text-sm">{svc.name}</div>
                      <p className="text-xs mt-1 leading-relaxed" style={{ color: 'var(--s-secondary)' }}>{svc.subtitle}</p>
                    </div>
                    <div className="flex items-center justify-between pt-2 border-t text-xs" style={{ borderColor: 'var(--s-border)' }}>
                      <span style={{ color: svc.connected ? 'var(--s-success)' : 'var(--s-muted)' }} className="font-medium">
                        {svc.connected ? 'إدارة الحساب' : 'تسجيل الدخول'}
                      </span>
                      <LogIn className="w-3.5 h-3.5 opacity-70" />
                    </div>
                  </button>
                ))}
              </div>
            </section>

            {/* Clean Notice for Relocated Advanced Settings */}
            <div className="s-card p-4 flex flex-col md:flex-row md:items-center justify-between gap-3 text-xs" style={{ borderStyle: 'dashed' }}>
              <div className="space-y-1">
                <div className="font-bold">الإعدادات المتقدمة مفصولة لتبقى هذه الصفحة نظيفة وواضحة</div>
                <div style={{ color: 'var(--s-secondary)' }}>
                  • <strong>البريد المتعدد (IMAP / SMTP):</strong> لإدارة عدة حسابات بريد مخصصة (عمل / نطاق خاص).<br />
                  • <strong>محركات البحث في الويب:</strong> مفصولة بالكامل عن خوادم MCP (DuckDuckGo يعمل افتراضياً مجاناً).
                </div>
              </div>
              <div className="flex flex-wrap gap-2 shrink-0">
                <button
                  type="button"
                  onClick={() => onOpenSettingsSection?.('advanced_email')}
                  className="s-btn-ghost px-3.5 py-1.5 text-xs cursor-pointer"
                >
                  البريد المتعدد (IMAP) ←
                </button>
                <button
                  type="button"
                  onClick={() => onOpenSettingsSection?.('search')}
                  className="s-btn-ghost px-3.5 py-1.5 text-xs cursor-pointer"
                >
                  البحث في الويب ←
                </button>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Clean Sign-In Modal */}
      {selected && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center p-4"
          style={{ background: 'rgba(0, 0, 0, 0.52)', backdropFilter: 'blur(6px)' }}
          onClick={() => {
            if (!busy) setSelected(null);
          }}
        >
          <div
            className={`s-cmdk-dialog p-6 w-full space-y-5 max-h-[92vh] overflow-y-auto ${
              signinPending === selected.id && signinMode === 'embedded_stream' ? 'max-w-3xl' : 'max-w-md'
            }`}
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-start justify-between gap-3">
              <div className="flex items-center gap-3.5">
                <div
                  className="size-11 rounded-2xl flex items-center justify-center shrink-0"
                  style={{ background: 'rgba(255,255,255,0.10)', border: '1px solid var(--s-border)' }}
                >
                  <BrandLogo id={selected.id} size={26} />
                </div>
                <div>
                  <h3 className="text-base font-bold flex items-center gap-2">
                    {selected.name}
                    {selected.connected && <CheckCircle2 className="w-4 h-4" style={{ color: 'var(--s-success)' }} />}
                  </h3>
                  <p className="text-xs mt-0.5" style={{ color: 'var(--s-secondary)' }}>{selected.subtitle}</p>
                </div>
              </div>
              <button onClick={() => setSelected(null)} className="p-1.5 rounded-md s-row cursor-pointer" aria-label="إغلاق">
                <X className="w-4 h-4" />
              </button>
            </div>

            <div className="p-3.5 rounded-xl text-xs leading-relaxed space-y-1" style={{ background: 'var(--secondary)', color: 'var(--s-secondary)' }}>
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
                <Button className="w-full" disabled={busy} onClick={() => finishSignIn(selected)}>
                  {busy ? 'جاري الحفظ...' : `تم تسجيل الدخول — حفظ جلسة ${selected.name}`}
                </Button>
              </div>
            ) : (
              <div className="space-y-2.5">
                <Button className="w-full" disabled={busy} onClick={() => startSignIn(selected)}>
                  <LogIn data-icon="inline-start" />
                  {busy
                    ? 'جاري فتح صفحة تسجيل الدخول...'
                    : selected.connected
                    ? `تحديث تسجيل الدخول في ${selected.name}`
                    : `تسجيل الدخول في ${selected.name}`}
                </Button>

                {selected.connected && (
                  <div className="grid grid-cols-2 gap-2 pt-1">
                    <button
                      onClick={() => {
                        const prompt = smartPromptFor(selected);
                        setSelected(null);
                        onAskSanad(prompt);
                      }}
                      className="py-2 px-3 text-xs s-btn-ghost flex items-center justify-center gap-1.5 cursor-pointer"
                    >
                      <MessageSquare className="w-3.5 h-3.5" /> اسأل سند الآن
                    </button>
                    <button
                      onClick={() => disconnect(selected)}
                      className="py-2 px-3 text-xs s-btn-danger flex items-center justify-center gap-1.5 cursor-pointer"
                    >
                      <Unlink className="w-3.5 h-3.5" /> فصل الحساب
                    </button>
                  </div>
                )}

                {(selected.id === 'google' || selected.id === 'microsoft') && (
                  <div className="pt-3 border-t space-y-2.5" style={{ borderColor: 'var(--s-border)' }}>
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-xs font-semibold">الربط الرسمي السريع (OAuth2 API · 0.3 ثانية)</span>
                      {oauthStatus[selected.id]?.connected ? (
                        <span className="text-xs" style={{ color: 'var(--s-success)' }}>
                          متصل ({oauthStatus[selected.id].email})
                        </span>
                      ) : (
                        <button
                          onClick={() => setShowOauthConfig((v) => !v)}
                          className="text-xs underline cursor-pointer"
                          style={{ color: 'var(--s-secondary)' }}
                        >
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
                        className="text-xs s-btn-danger px-3 py-1 cursor-pointer"
                      >
                        فصل OAuth2
                      </button>
                    )}
                    {showOauthConfig && (
                      <div className="space-y-2 pt-1">
                        <div className="text-xs font-mono p-2 rounded-lg break-all" dir="ltr" style={{ background: 'var(--secondary)', color: 'var(--s-secondary)' }}>
                          Redirect URI: {oauthStatus[selected.id]?.redirect_uri}
                        </div>
                        <input value={oauthClientId} onChange={(e) => setOauthClientId(e.target.value)} placeholder="OAuth Client ID" dir="ltr" className="w-full px-3 py-2 text-xs s-input font-mono" />
                        <input type="password" value={oauthClientSecret} onChange={(e) => setOauthClientSecret(e.target.value)} placeholder="OAuth Client Secret" dir="ltr" className="w-full px-3 py-2 text-xs s-input font-mono" />
                        <button onClick={() => saveOauthConfig(selected.id)} className="w-full py-2 text-xs s-btn-primary cursor-pointer">حفظ إعدادات OAuth2</button>
                      </div>
                    )}
                  </div>
                )}

                <a
                  href={selected.login_url}
                  target="_blank"
                  rel="noreferrer"
                  className="w-full py-1.5 text-xs flex items-center justify-center gap-1 opacity-75 hover:opacity-100"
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
