import { useCallback, useEffect, useState } from 'react';
import { Button } from '@/components/ui/button';
import { Badge } from '@/components/ui/badge';
import { Switch } from '@/components/ui/switch';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import {
  CheckCircle2,
  LogOut,
  MessageSquare,
  Plus,
  QrCode,
  RefreshCw,
  ShieldCheck,
  Smartphone,
  Trash2,
  X,
} from 'lucide-react';
import { apiFetch } from './api';

interface WaLiveStatus {
  bridge_running: boolean;
  state: string;
  connected: boolean;
  qr_data_url?: string | null;
  qr_updated_at?: string | null;
  self?: { id?: string; phone?: string; name?: string } | null;
  chats_count?: number;
  last_error?: string | null;
  node_available?: boolean;
  bridge_deps_installed?: boolean;
}

interface WaConfig {
  enabled: boolean;
  mode: 'bridge' | 'cloud_api';
  dm_policy: 'allowlist' | 'open' | 'disabled';
  allowed_users: string[];
  cloud_phone_number_id: string;
  cloud_graph_version: string;
  cloud_app_id: string;
  tos_warning_accepted: boolean;
  has_cloud_token?: boolean;
}

interface ChannelsOverview {
  android_remote_input?: { enabled: boolean; primary: boolean };
  telegram_business?: {
    enabled: boolean;
    connection_id?: string | null;
    has_bot_token?: boolean;
    dm_policy?: string;
    allowed_users?: string[];
  };
  whatsapp_direct?: WaConfig & { live?: WaLiveStatus };
}

interface Props {
  onNotify: (msg: string) => void;
  onAskSanad: (prompt: string) => void;
}

export default function MessagingChannelsHub({ onNotify, onAskSanad }: Props) {
  const [overview, setOverview] = useState<ChannelsOverview | null>(null);
  const [waModalOpen, setWaModalOpen] = useState(false);
  const [tgModalOpen, setTgModalOpen] = useState(false);

  // WhatsApp state
  const [waEnabled, setWaEnabled] = useState(false);
  const [waMode, setWaMode] = useState<'bridge' | 'cloud_api'>('bridge');
  const [waDmPolicy, setWaDmPolicy] = useState<'allowlist' | 'open' | 'disabled'>('allowlist');
  const [waAllowed, setWaAllowed] = useState<string[]>([]);
  const [waNewUser, setWaNewUser] = useState('');
  const [waCloudToken, setWaCloudToken] = useState('');
  const [waCloudPhoneId, setWaCloudPhoneId] = useState('');
  const [waCloudVersion, setWaCloudVersion] = useState('v21.0');
  const [waCloudAppId, setWaCloudAppId] = useState('');
  const [waCloudSecret, setWaCloudSecret] = useState('');
  const [waLive, setWaLive] = useState<WaLiveStatus | null>(null);
  const [waBusy, setWaBusy] = useState(false);

  // Telegram state
  const [tgEnabled, setTgEnabled] = useState(false);
  const [tgToken, setTgToken] = useState('');
  const [tgWebhookSecret, setTgWebhookSecret] = useState('');
  const [tgDmPolicy, setTgDmPolicy] = useState<'allowlist' | 'open' | 'disabled'>('allowlist');
  const [tgAllowed, setTgAllowed] = useState<string[]>([]);
  const [tgNewUser, setTgNewUser] = useState('');
  const [tgBotInfo, setTgBotInfo] = useState<string | null>(null);
  const [tgBusy, setTgBusy] = useState(false);

  const loadAll = useCallback(async () => {
    try {
      const cfg = await apiFetch<ChannelsOverview>('/v1/channels/config');
      setOverview(cfg);
      const wa = cfg.whatsapp_direct;
      if (wa) {
        setWaEnabled(Boolean(wa.enabled));
        setWaMode(wa.mode === 'cloud_api' ? 'cloud_api' : 'bridge');
        setWaDmPolicy((wa.dm_policy as any) || 'allowlist');
        setWaAllowed(Array.isArray(wa.allowed_users) ? wa.allowed_users : []);
        setWaCloudPhoneId(wa.cloud_phone_number_id || '');
        setWaCloudVersion(wa.cloud_graph_version || 'v21.0');
        setWaCloudAppId(wa.cloud_app_id || '');
        setWaLive(wa.live || null);
      }
      const tg = cfg.telegram_business;
      if (tg) {
        setTgEnabled(Boolean(tg.enabled));
        setTgDmPolicy((tg.dm_policy as any) || 'allowlist');
        setTgAllowed(Array.isArray(tg.allowed_users) ? tg.allowed_users : []);
      }
    } catch (e: any) {
      onNotify(e.message || 'تعذر تحميل قنوات المراسلة');
    }
  }, [onNotify]);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  // Poll WhatsApp live QR / connection status smoothly while modal is open
  useEffect(() => {
    if (!waModalOpen || !waEnabled || waMode !== 'bridge') return;
    let active = true;
    const poll = async () => {
      try {
        const res = await apiFetch<{ live: WaLiveStatus }>('/v1/channels/whatsapp/status');
        if (active && res.live) {
          setWaLive(res.live);
        }
      } catch {
        // ignore transient poll errors
      }
    };
    const timer = setInterval(poll, 2500);
    return () => {
      active = false;
      clearInterval(timer);
    };
  }, [waModalOpen, waEnabled, waMode]);

  async function saveWhatsAppConfig(overrideEnabled?: boolean) {
    setWaBusy(true);
    try {
      const nextEnabled = overrideEnabled !== undefined ? overrideEnabled : waEnabled;
      const res = await apiFetch<{ config: WaConfig; live: WaLiveStatus }>('/v1/channels/whatsapp/config', {
        method: 'POST',
        body: JSON.stringify({
          enabled: nextEnabled,
          mode: waMode,
          dm_policy: waDmPolicy,
          allowed_users: waAllowed,
          tos_warning_accepted: true,
          cloud_access_token: waCloudToken.trim() || undefined,
          cloud_phone_number_id: waCloudPhoneId.trim(),
          cloud_graph_version: waCloudVersion.trim() || 'v21.0',
          cloud_app_id: waCloudAppId.trim(),
          cloud_app_secret: waCloudSecret.trim() || undefined,
        }),
      });
      setWaEnabled(nextEnabled);
      setWaLive(res.live);
      setWaCloudToken('');
      setWaCloudSecret('');
      onNotify(nextEnabled ? 'تم تفعيل وحفظ إعدادات واتساب المباشر' : 'تم إيقاف قناة واتساب');
      await loadAll();
    } catch (e: any) {
      onNotify(e.message || 'تعذر حفظ إعدادات واتساب');
    } finally {
      setWaBusy(false);
    }
  }

  async function triggerWhatsAppConnect() {
    setWaBusy(true);
    try {
      const res = await apiFetch<{ live: WaLiveStatus }>('/v1/channels/whatsapp/connect', {
        method: 'POST',
      });
      setWaEnabled(true);
      setWaLive(res.live);
      if (res.live.connected) {
        onNotify('واتساب متصل وجاهز!');
      } else if (res.live.qr_data_url) {
        onNotify('امسح رمز QR من تطبيق واتساب في جوالك الآن');
      } else {
        onNotify('جاري توليد رمز QR...');
      }
    } catch (e: any) {
      onNotify(e.message || 'تعذر تشغيل جسر واتساب');
    } finally {
      setWaBusy(false);
    }
  }

  async function logoutWhatsApp() {
    setWaBusy(true);
    try {
      const res = await apiFetch<{ live: WaLiveStatus }>('/v1/channels/whatsapp/logout', {
        method: 'POST',
      });
      setWaEnabled(false);
      setWaLive(res.live);
      onNotify('تم فصل حساب واتساب وحذف بيانات الجلسة');
      await loadAll();
    } catch (e: any) {
      onNotify(e.message || 'تعذر فصل واتساب');
    } finally {
      setWaBusy(false);
    }
  }

  async function saveTelegramConfig() {
    setTgBusy(true);
    try {
      await apiFetch('/v1/channels/telegram/config', {
        method: 'POST',
        body: JSON.stringify({
          enabled: tgEnabled,
          bot_token: tgToken.trim() || undefined,
          webhook_secret: tgWebhookSecret.trim() || undefined,
          dm_policy: tgDmPolicy,
          allowed_users: tgAllowed,
        }),
      });
      setTgToken('');
      onNotify('تم حفظ إعدادات بوت تيليجرام الرسمي بنجاح');
      await loadAll();
    } catch (e: any) {
      onNotify(e.message || 'تعذر حفظ إعدادات تيليجرام');
    } finally {
      setTgBusy(false);
    }
  }

  async function testTelegramBot() {
    setTgBusy(true);
    setTgBotInfo(null);
    try {
      const res = await apiFetch<{ ok: boolean; username?: string; first_name?: string; error?: string }>(
        '/v1/channels/telegram/test',
        { method: 'POST' }
      );
      if (res.ok) {
        const info = `متصل بنجاح: ${res.first_name || ''} (@${res.username || ''})`;
        setTgBotInfo(info);
        onNotify(info);
      } else {
        setTgBotInfo(`فشل الفحص: ${res.error || 'رمز غير صالح'}`);
        onNotify(res.error || 'فشل فحص بوت تيليجرام');
      }
    } catch (e: any) {
      setTgBotInfo(e.message || 'فشل فحص البوت');
      onNotify(e.message || 'فشل فحص البوت');
    } finally {
      setTgBusy(false);
    }
  }

  const waConnected = Boolean(waLive?.connected || (waEnabled && waMode === 'cloud_api' && overview?.whatsapp_direct?.has_cloud_token));
  const waStateLabel = waConnected
    ? 'متصل'
    : waLive?.state === 'qr_ready'
    ? 'بانتظار مسح QR'
    : waEnabled
    ? 'جاري الاتصال'
    : 'يحتاج إعداد';

  const tgConnected = Boolean(overview?.telegram_business?.enabled && overview?.telegram_business?.has_bot_token);

  return (
    <div className="flex-1 overflow-y-auto px-6 md:px-8 py-4">
      <div className="max-w-4xl mx-auto space-y-5">
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          {/* WhatsApp Direct Bridge + Official Cloud API */}
          <button
            type="button"
            onClick={() => setWaModalOpen(true)}
            className="s-card s-card-interactive p-5 text-right flex flex-col justify-between gap-4"
          >
            <div className="flex items-start justify-between gap-3">
              <div
                className="size-11 rounded-lg flex items-center justify-center shrink-0"
                style={{ background: 'var(--s-canvas)', border: '1px solid var(--s-border)' }}
              >
                <svg width={26} height={26} viewBox="0 0 24 24" fill="none" stroke="#25D366" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                  <path d="M21 11.5a8.38 8.38 0 0 1-.9 3.8 8.5 8.5 0 0 1-7.6 4.7 8.38 8.38 0 0 1-3.8-.9L3 21l1.9-5.7a8.38 8.38 0 0 1-.9-3.8 8.5 8.5 0 0 1 4.7-7.6 8.38 8.38 0 0 1 3.8-.9h.5a8.48 8.48 0 0 1 8 8v.5z" />
                </svg>
              </div>
              <Badge variant={waConnected ? 'default' : 'secondary'}>{waStateLabel}</Badge>
            </div>
            <div>
              <div className="font-semibold text-base">WhatsApp</div>
              <div className="text-xs mt-1 leading-relaxed" style={{ color: 'var(--s-secondary)' }}>
                {waConnected && waLive?.self?.phone
                  ? `متصل مباشرة (${waLive.self.phone} · ${waLive.chats_count || 0} محادثة) — بدون متصفح`
                  : 'جسر بروتوكول مباشر خفيف (Baileys v7 بمسح QR) أو WhatsApp Cloud API الرسمي بدون متصفح.'}
              </div>
            </div>
            <div className="flex items-center justify-between pt-2 border-t text-xs" style={{ borderColor: 'var(--s-border)' }}>
              <span style={{ color: waConnected ? 'var(--s-success)' : 'var(--s-text)' }} className="font-medium">
                {waConnected ? 'إدارة القناة والأرقام المسموحة' : 'إعداد ومسح QR'}
              </span>
              <QrCode className="w-3.5 h-3.5 opacity-70" />
            </div>
          </button>

          {/* Telegram Official Bot API / Business Bot */}
          <button
            type="button"
            onClick={() => setTgModalOpen(true)}
            className="s-card s-card-interactive p-5 text-right flex flex-col justify-between gap-4"
          >
            <div className="flex items-start justify-between gap-3">
              <div
                className="size-11 rounded-lg flex items-center justify-center shrink-0"
                style={{ background: 'var(--s-canvas)', border: '1px solid var(--s-border)' }}
              >
                <svg width={26} height={26} viewBox="0 0 24 24" fill="none" stroke="#29A9EB" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                  <path d="M22 2L11 13" />
                  <path d="M22 2l-7 20-4-9-9-4 20-7z" />
                </svg>
              </div>
              <Badge variant={tgConnected ? 'default' : 'secondary'}>
                {tgConnected ? 'متصل' : 'يحتاج إعداد'}
              </Badge>
            </div>
            <div>
              <div className="font-semibold text-base">Telegram</div>
              <div className="text-xs mt-1 leading-relaxed" style={{ color: 'var(--s-secondary)' }}>
                ربط رسمي عبر Telegram Bot API و Business Bot للمحادثات الخاصة بموافقة بشرية وبدون متصفح.
              </div>
            </div>
            <div className="flex items-center justify-between pt-2 border-t text-xs" style={{ borderColor: 'var(--s-border)' }}>
              <span style={{ color: tgConnected ? 'var(--s-success)' : 'var(--s-text)' }} className="font-medium">
                {tgConnected ? 'إدارة البوت والصلاحيات' : 'ربط رمز البوت'}
              </span>
              <ShieldCheck className="w-3.5 h-3.5 opacity-70" />
            </div>
          </button>

          {/* Android Native RemoteInput Channel */}
          <div className="s-card p-5 text-right flex flex-col justify-between gap-4">
            <div className="flex items-start justify-between gap-3">
              <div
                className="size-11 rounded-lg flex items-center justify-center shrink-0"
                style={{ background: 'var(--s-canvas)', border: '1px solid var(--s-border)' }}
              >
                <Smartphone className="w-5 h-5" />
              </div>
              <Badge variant="default">نشط تلقائياً</Badge>
            </div>
            <div>
              <div className="font-semibold text-base">إشعارات الجوال (RemoteInput)</div>
              <div className="text-xs mt-1 leading-relaxed" style={{ color: 'var(--s-secondary)' }}>
                رد رسمي وآمن 100% على إشعارات واتساب وSMS عبر تطبيق سند للأندرويد بدون أي مخالفة شروط.
              </div>
            </div>
            <div className="flex items-center justify-between pt-2 border-t text-xs" style={{ borderColor: 'var(--s-border)' }}>
              <span style={{ color: 'var(--s-success)' }} className="font-medium">
                مفعّل مع الأجهزة المقترنة
              </span>
              <CheckCircle2 className="w-3.5 h-3.5" style={{ color: 'var(--s-success)' }} />
            </div>
          </div>
        </div>
      </div>

      {/* WhatsApp Direct Bridge & Cloud API Drawer Modal */}
      {waModalOpen && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center p-4"
          style={{ background: 'color-mix(in oklch, var(--shadow-color) 65%, transparent)' }}
          onClick={() => { if (!waBusy) setWaModalOpen(false); }}
        >
          <div
            className="s-card p-6 w-full max-w-xl max-h-[92vh] overflow-y-auto space-y-5"
            style={{ boxShadow: 'var(--shadow-lg)' }}
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-start justify-between gap-3">
              <div>
                <div className="flex items-center gap-2">
                  <h3 className="text-lg font-semibold">WhatsApp</h3>
                  <Badge variant={waConnected ? 'default' : 'secondary'}>{waStateLabel}</Badge>
                </div>
                <p className="text-xs mt-1" style={{ color: 'var(--s-secondary)' }}>
                  اتصال بروتوكول مباشر خفيف بدون متصفح (~50MB RAM) مع موافقة بشرية إلزامية قبل أي إرسال.
                </p>
              </div>
              <button onClick={() => setWaModalOpen(false)} className="p-1.5 rounded-md s-row" aria-label="إغلاق">
                <X className="w-4 h-4" />
              </button>
            </div>

            {/* Enable Switch */}
            <div
              className="flex items-center justify-between p-3.5 rounded-lg"
              style={{ background: 'var(--s-canvas)', border: '1px solid var(--s-border)' }}
            >
              <div>
                <div className="text-sm font-medium">تفعيل قناة واتساب</div>
                <div className="text-xs" style={{ color: 'var(--s-secondary)' }}>
                  تشغيل الجسر المباشر ومزامنة الرسائل الواردة فورياً
                </div>
              </div>
              <Switch
                checked={waEnabled}
                disabled={waBusy}
                onCheckedChange={(val) => saveWhatsAppConfig(val)}
              />
            </div>

            {/* Connection Mode */}
            <div className="space-y-2">
              <Label className="text-xs font-semibold">طريقة الربط</Label>
              <div className="s-tabs-track w-full grid grid-cols-2">
                <button
                  type="button"
                  data-active={waMode === 'bridge'}
                  onClick={() => setWaMode('bridge')}
                  className="s-tab"
                >
                  جسر مباشر بمسح QR (شخصي)
                </button>
                <button
                  type="button"
                  data-active={waMode === 'cloud_api'}
                  onClick={() => setWaMode('cloud_api')}
                  className="s-tab"
                >
                  WhatsApp Cloud API (رسمي)
                </button>
              </div>
            </div>

            {waMode === 'bridge' ? (
              <div className="space-y-3 p-4 rounded-lg" style={{ background: 'var(--s-canvas)', border: '1px solid var(--s-border)' }}>
                {waLive?.connected ? (
                  <div className="space-y-3">
                    <div className="flex items-center justify-between gap-2">
                      <div className="flex items-center gap-2 text-sm font-medium" style={{ color: 'var(--s-success)' }}>
                        <CheckCircle2 className="w-4 h-4" />
                        <span>
                          متصل: {waLive.self?.name || 'حسابك'} {waLive.self?.phone ? `(+${waLive.self.phone})` : ''}
                        </span>
                      </div>
                      <span className="text-xs" style={{ color: 'var(--s-secondary)' }}>
                        {waLive.chats_count || 0} محادثة
                      </span>
                    </div>
                    <div className="flex flex-wrap gap-2">
                      <Button
                        size="sm"
                        onClick={() => {
                          setWaModalOpen(false);
                          onAskSanad('اعرض لي أحدث محادثات ورسائل واتساب الآن.');
                        }}
                      >
                        <MessageSquare className="w-3.5 h-3.5" />
                        اعرض محادثات واتساب الآن
                      </Button>
                      <Button size="sm" variant="outline" disabled={waBusy} onClick={logoutWhatsApp}>
                        <LogOut className="w-3.5 h-3.5" />
                        فصل الرقم
                      </Button>
                    </div>
                  </div>
                ) : (
                  <div className="space-y-3">
                    <div className="text-xs leading-relaxed" style={{ color: 'var(--s-secondary)' }}>
                      افتح واتساب على جوالك ← <strong>الأجهزة المرتبطة</strong> ← <strong>ربط جهاز</strong> وامسح الرمز أدناه.
                    </div>

                    {waLive?.qr_data_url ? (
                      <div className="flex flex-col items-center gap-2 py-2">
                        <div className="bg-white p-3 rounded-xl inline-block border border-border">
                          <img
                            src={waLive.qr_data_url}
                            alt="WhatsApp QR Code"
                            className="w-56 h-56 object-contain"
                          />
                        </div>
                        <span className="text-[11px]" style={{ color: 'var(--s-secondary)' }}>
                          يتحدث رمز QR تلقائياً حتى إتمام المسح
                        </span>
                      </div>
                    ) : (
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-xs" style={{ color: 'var(--s-secondary)' }}>
                          {waLive?.state === 'connecting' ? 'جاري الاتصال بخوادم واتساب وتوليد الرمز...' : 'اضغط لتوليد رمز QR والربط الآن'}
                        </span>
                        <Button size="sm" disabled={waBusy} onClick={triggerWhatsAppConnect}>
                          <RefreshCw className={`w-3.5 h-3.5 ${waBusy ? 'animate-spin' : ''}`} />
                          {waBusy ? 'جاري التحضير...' : 'توليد رمز QR'}
                        </Button>
                      </div>
                    )}

                    {waLive?.last_error && (
                      <div className="text-xs p-2.5 rounded-md" style={{ background: 'var(--s-danger-bg)', color: 'var(--s-danger)' }}>
                        {waLive.last_error}
                      </div>
                    )}
                  </div>
                )}
              </div>
            ) : (
              <div className="space-y-3 p-4 rounded-lg" style={{ background: 'var(--s-canvas)', border: '1px solid var(--s-border)' }}>
                <div className="text-xs" style={{ color: 'var(--s-secondary)' }}>
                  الربط الرسمي عبر Meta WhatsApp Cloud API (صفر خطر حظر؛ تُشفّر المفاتيح بـ AES-256-GCM داخل خزنة الأسرار).
                </div>
                <div className="space-y-2">
                  <Label className="text-xs">WhatsApp Cloud Access Token</Label>
                  <Input
                    type="password"
                    dir="ltr"
                    value={waCloudToken}
                    onChange={(e) => setWaCloudToken(e.target.value)}
                    placeholder={overview?.whatsapp_direct?.has_cloud_token ? '•••••••• (محفوظ ومشفّر)' : 'EAAG...'}
                  />
                </div>
                <div className="grid grid-cols-2 gap-2.5">
                  <div className="space-y-1.5">
                    <Label className="text-xs">Phone Number ID</Label>
                    <Input dir="ltr" value={waCloudPhoneId} onChange={(e) => setWaCloudPhoneId(e.target.value)} placeholder="1092837465..." />
                  </div>
                  <div className="space-y-1.5">
                    <Label className="text-xs">Graph API Version</Label>
                    <Input dir="ltr" value={waCloudVersion} onChange={(e) => setWaCloudVersion(e.target.value)} placeholder="v21.0" />
                  </div>
                </div>
                <div className="grid grid-cols-2 gap-2.5">
                  <div className="space-y-1.5">
                    <Label className="text-xs">App ID (اختياري)</Label>
                    <Input dir="ltr" value={waCloudAppId} onChange={(e) => setWaCloudAppId(e.target.value)} placeholder="Meta App ID" />
                  </div>
                  <div className="space-y-1.5">
                    <Label className="text-xs">App Secret (اختياري)</Label>
                    <Input type="password" dir="ltr" value={waCloudSecret} onChange={(e) => setWaCloudSecret(e.target.value)} placeholder="HMAC secret" />
                  </div>
                </div>
              </div>
            )}

            {/* Security Controls: DM Policy & Allowed Users */}
            <div className="space-y-3 pt-2 border-t" style={{ borderColor: 'var(--s-border)' }}>
              <div className="space-y-1.5">
                <Label className="text-xs font-semibold">سياسة الرسائل الواردة (DM Policy)</Label>
                <div className="s-tabs-track w-full grid grid-cols-3">
                  {(['allowlist', 'open', 'disabled'] as const).map((p) => (
                    <button
                      key={p}
                      type="button"
                      data-active={waDmPolicy === p}
                      onClick={() => setWaDmPolicy(p)}
                      className="s-tab text-xs"
                    >
                      {p === 'allowlist' ? 'قائمة مسموحة' : p === 'open' ? 'مفتوح' : 'معطّل'}
                    </button>
                  ))}
                </div>
              </div>

              <div className="space-y-2">
                <Label className="text-xs font-semibold">الأرقام المسموح لها (Allowed WhatsApp users)</Label>
                <div className="flex gap-2">
                  <Input
                    dir="ltr"
                    value={waNewUser}
                    onChange={(e) => setWaNewUser(e.target.value)}
                    placeholder="9665xxxxxxxx"
                    onKeyDown={(e) => {
                      if (e.key === 'Enter' && waNewUser.trim()) {
                        e.preventDefault();
                        setWaAllowed((prev) => Array.from(new Set([...prev, waNewUser.trim()])));
                        setWaNewUser('');
                      }
                    }}
                  />
                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    onClick={() => {
                      if (!waNewUser.trim()) return;
                      setWaAllowed((prev) => Array.from(new Set([...prev, waNewUser.trim()])));
                      setWaNewUser('');
                    }}
                  >
                    <Plus className="w-4 h-4" />
                    إضافة
                  </Button>
                </div>
                {waAllowed.length > 0 && (
                  <div className="flex flex-wrap gap-1.5 pt-1">
                    {waAllowed.map((u) => (
                      <span
                        key={u}
                        className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md text-xs font-mono"
                        style={{ background: 'var(--s-canvas)', border: '1px solid var(--s-border)' }}
                      >
                        <span dir="ltr">{u}</span>
                        <button
                          type="button"
                          onClick={() => setWaAllowed((prev) => prev.filter((x) => x !== u))}
                          aria-label="حذف"
                        >
                          <Trash2 className="w-3 h-3 opacity-60 hover:opacity-100" />
                        </button>
                      </span>
                    ))}
                  </div>
                )}
              </div>
            </div>

            <div className="flex justify-end gap-2 pt-2">
              <Button variant="outline" size="sm" onClick={() => setWaModalOpen(false)}>
                إغلاق
              </Button>
              <Button size="sm" disabled={waBusy} onClick={() => saveWhatsAppConfig()}>
                {waBusy ? 'جاري الحفظ...' : 'حفظ الإعدادات'}
              </Button>
            </div>
          </div>
        </div>
      )}

      {/* Telegram Official Bot API Drawer Modal */}
      {tgModalOpen && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center p-4"
          style={{ background: 'color-mix(in oklch, var(--shadow-color) 65%, transparent)' }}
          onClick={() => { if (!tgBusy) setTgModalOpen(false); }}
        >
          <div
            className="s-card p-6 w-full max-w-lg max-h-[92vh] overflow-y-auto space-y-5"
            style={{ boxShadow: 'var(--shadow-lg)' }}
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-start justify-between gap-3">
              <div>
                <h3 className="text-lg font-semibold">Telegram Bot API</h3>
                <p className="text-xs mt-1" style={{ color: 'var(--s-secondary)' }}>
                  ربط رسمي عبر BotFather Business Mode — يعمل بدون متصفح ويحفظ الرمز مشفّراً في خزنة الأسرار.
                </p>
              </div>
              <button onClick={() => setTgModalOpen(false)} className="p-1.5 rounded-md s-row" aria-label="إغلاق">
                <X className="w-4 h-4" />
              </button>
            </div>

            <div
              className="flex items-center justify-between p-3.5 rounded-lg"
              style={{ background: 'var(--s-canvas)', border: '1px solid var(--s-border)' }}
            >
              <div className="text-sm font-medium">تفعيل قناة تيليجرام</div>
              <Switch checked={tgEnabled} onCheckedChange={setTgEnabled} />
            </div>

            <div className="space-y-2">
              <Label className="text-xs">Bot Token (من @BotFather)</Label>
              <Input
                type="password"
                dir="ltr"
                value={tgToken}
                onChange={(e) => setTgToken(e.target.value)}
                placeholder={overview?.telegram_business?.has_bot_token ? '•••••••• (محفوظ ومشفّر)' : '123456:ABC-DEF...'}
              />
            </div>

            <div className="space-y-2">
              <Label className="text-xs">Webhook Secret (اختياري — يُولّد تلقائياً)</Label>
              <Input
                type="password"
                dir="ltr"
                value={tgWebhookSecret}
                onChange={(e) => setTgWebhookSecret(e.target.value)}
                placeholder="مفتاح التحقق من ترويسة Webhook"
              />
            </div>

            <div className="space-y-2">
              <Label className="text-xs font-semibold">المستخدمون المسموح لهم (Telegram IDs)</Label>
              <div className="flex gap-2">
                <Input
                  dir="ltr"
                  value={tgNewUser}
                  onChange={(e) => setTgNewUser(e.target.value)}
                  placeholder="@username أو chat_id"
                />
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  onClick={() => {
                    if (!tgNewUser.trim()) return;
                    setTgAllowed((prev) => Array.from(new Set([...prev, tgNewUser.trim()])));
                    setTgNewUser('');
                  }}
                >
                  <Plus className="w-4 h-4" />
                  إضافة
                </Button>
              </div>
              {tgAllowed.length > 0 && (
                <div className="flex flex-wrap gap-1.5">
                  {tgAllowed.map((u) => (
                    <span
                      key={u}
                      className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md text-xs font-mono"
                      style={{ background: 'var(--s-canvas)', border: '1px solid var(--s-border)' }}
                    >
                      <span dir="ltr">{u}</span>
                      <button type="button" onClick={() => setTgAllowed((prev) => prev.filter((x) => x !== u))}>
                        <Trash2 className="w-3 h-3 opacity-60 hover:opacity-100" />
                      </button>
                    </span>
                  ))}
                </div>
              )}
            </div>

            {tgBotInfo && (
              <div className="text-xs p-2.5 rounded-md" style={{ background: 'var(--s-canvas)', border: '1px solid var(--s-border)' }}>
                {tgBotInfo}
              </div>
            )}

            <div className="flex justify-between gap-2 pt-2">
              <Button variant="outline" size="sm" disabled={tgBusy} onClick={testTelegramBot}>
                فحص البوت (getMe)
              </Button>
              <div className="flex gap-2">
                <Button variant="outline" size="sm" onClick={() => setTgModalOpen(false)}>
                  إغلاق
                </Button>
                <Button size="sm" disabled={tgBusy} onClick={saveTelegramConfig}>
                  {tgBusy ? 'جاري الحفظ...' : 'حفظ الإعدادات'}
                </Button>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
