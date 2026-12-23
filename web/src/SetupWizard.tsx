import { useEffect, useState } from 'react';
import { apiFetch, registerPasskey } from './api';
import { QrBox } from './QrBox';

const PROVIDERS = [
  { id: 'deepseek', name: 'DeepSeek', provider: 'openai_compat', base_url: 'https://api.deepseek.com/v1', model: 'deepseek-v3' },
  { id: 'anthropic', name: 'Claude', provider: 'anthropic', base_url: 'https://api.anthropic.com/v1', model: 'claude-sonnet-4-5' },
  { id: 'openai', name: 'OpenAI', provider: 'openai_compat', base_url: 'https://api.openai.com/v1', model: 'gpt-4.1' },
  { id: 'gemini', name: 'Gemini', provider: 'gemini', base_url: 'https://generativelanguage.googleapis.com/v1beta/openai/', model: 'gemini-2.5-flash' },
  { id: 'openrouter', name: 'OpenRouter', provider: 'openai_compat', base_url: 'https://openrouter.ai/api/v1', model: 'openrouter/auto' },
  { id: 'ollama', name: 'Ollama (محلي)', provider: 'ollama', base_url: 'http://localhost:11434/v1', model: 'qwen2.5:7b' },
];

export interface SetupStatus {
  completed: boolean;
  has_admin: boolean;
  has_passkeys: boolean;
  authenticated: boolean;
  language: 'ar' | 'en';
  web_client_sharing: boolean;
  public_url: string;
  lan_url: string;
}

export function SetupWizard({
  initialStatus,
  onFinished,
}: {
  initialStatus: SetupStatus;
  onFinished: () => void;
}) {
  const [step, setStep] = useState<number>(initialStatus.authenticated ? 2 : 1);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState('');

  // Step 1: Admin (create or resume login if admin already exists from interrupted setup)
  const isResumeLogin = initialStatus.has_admin && !initialStatus.authenticated;
  const [username, setUsername] = useState(isResumeLogin ? '' : 'admin');
  const [password, setPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');

  // Step 2: Model
  const [providerId, setProviderId] = useState('deepseek');
  const [baseUrl, setBaseUrl] = useState('https://api.deepseek.com/v1');
  const [modelName, setModelName] = useState('deepseek-v3');
  const [apiKey, setApiKey] = useState('');
  const [fetchedModels, setFetchedModels] = useState<string[]>([]);
  const [testNote, setTestNote] = useState('');

  // Step 3: Language & Web Client Sharing
  const [language, setLanguage] = useState<'ar' | 'en'>(initialStatus.language || 'ar');
  const [webClientSharing, setWebClientSharing] = useState<boolean>(initialStatus.web_client_sharing ?? true);
  const [publicUrl, setPublicUrl] = useState(initialStatus.public_url || '');
  const [assistantStyle, setAssistantStyle] = useState('');

  // Step 4: Pair Phone (QR) — prefer publicUrl, then real browser origin (avoids Docker 172.x IP), then lan_url
  const [pairingCode, setPairingCode] = useState<string | null>(null);
  const browserOrigin = window.location.origin;
  const isBrowserLocal = /^https?:\/\/(localhost|127\.0\.0\.1)(:\d+)?$/i.test(browserOrigin);
  const effectiveServerUrl = (
    publicUrl.trim() ||
    (!isBrowserLocal ? browserOrigin : initialStatus.lan_url) ||
    browserOrigin
  ).replace(/\/$/, '');

  useEffect(() => {
    if (step === 4 && !pairingCode) {
      apiFetch<{ code: string }>('/v1/web/pairing-code', { method: 'POST' })
        .then((r) => setPairingCode(r.code))
        .catch(() => {});
    }
  }, [step, pairingCode]);

  async function submitAdmin() {
    setErr('');
    if (isResumeLogin) {
      if (!username.trim() || !password) {
        setErr('أدخل اسم المستخدم وكلمة المرور لمتابعة الإعداد');
        return;
      }
      setBusy(true);
      try {
        await apiFetch('/v1/auth/login', {
          method: 'POST',
          body: JSON.stringify({ username: username.trim(), password }),
        });
        setStep(2);
      } catch (e: any) {
        setErr(e.message || 'اسم المستخدم أو كلمة المرور غير صحيحة');
      } finally {
        setBusy(false);
      }
      return;
    }

    if (username.trim().length < 3) {
      setErr('اسم المستخدم يجب أن يكون 3 أحرف على الأقل');
      return;
    }
    if (password.length < 8) {
      setErr('كلمة المرور يجب أن تكون 8 أحرف على الأقل');
      return;
    }
    if (password !== confirmPassword) {
      setErr('كلمتا المرور غير متطابقتين');
      return;
    }
    setBusy(true);
    try {
      await apiFetch('/v1/setup/admin', {
        method: 'POST',
        body: JSON.stringify({ username: username.trim(), password }),
      });
      setStep(2);
    } catch (e: any) {
      setErr(e.message || 'تعذر إنشاء حساب المدير');
    } finally {
      setBusy(false);
    }
  }

  async function submitPasskeyInstead() {
    setErr('');
    setBusy(true);
    try {
      await registerPasskey('جهازي الرئيسي');
      setStep(2);
    } catch (e: any) {
      setErr(e.message || 'تعذر إنشاء Passkey');
    } finally {
      setBusy(false);
    }
  }

  async function fetchLiveModels() {
    setTestNote('جاري جلب النماذج المتاحة من المزود...');
    try {
      const r = await apiFetch<{ ok: boolean; models: string[]; error?: string }>('/v1/web/models/fetch', {
        method: 'POST',
        body: JSON.stringify({ base_url: baseUrl.trim(), api_key: apiKey.trim() || undefined }),
      });
      if (r.ok && r.models.length > 0) {
        setFetchedModels(r.models);
        setModelName(r.models[0]);
        setTestNote(`تم جلب ${r.models.length} نموذج متاح من المزود`);
      } else {
        setTestNote(r.error ? `تعذر جلب النماذج: ${r.error}` : 'لم يُرجع المزود قائمة نماذج');
      }
    } catch (e: any) {
      setTestNote(e.message || 'فشل جلب النماذج');
    }
  }

  async function testModelConnection() {
    setTestNote('جاري الفحص...');
    try {
      const r = await apiFetch<{ ok: boolean; latency_ms?: number }>('/v1/web/models/test', {
        method: 'POST',
        body: JSON.stringify({ base_url: baseUrl.trim(), model: modelName.trim(), api_key: apiKey.trim() || undefined }),
      });
      setTestNote(r.ok ? `متصل بنجاح (${r.latency_ms}ms)` : 'تعذر الاتصال بالنموذج — تحقق من المفتاح والرابط');
    } catch (e: any) {
      setTestNote(e.message || 'فشل فحص الاتصال');
    }
  }

  async function saveModelAndNext() {
    setErr('');
    if (!modelName.trim() || !baseUrl.trim()) {
      setStep(3);
      return;
    }
    setBusy(true);
    try {
      const current = await apiFetch<{ config: { profiles: Record<string, any>; policy: any } }>('/v1/web/models');
      const profiles = structuredClone(current.config.profiles || {});
      const pObj = PROVIDERS.find((p) => p.id === providerId);
      const entry = {
        provider: pObj?.provider || 'openai_compat',
        base_url: baseUrl.trim(),
        model: modelName.trim(),
        api_key: apiKey.trim() || undefined,
        timeout_s: 60,
      };
      profiles.reasoner = { chain: [entry], tools: true, cloud: providerId !== 'ollama', enabled: true };
      profiles.fast = { chain: [entry], tools: false, cloud: providerId !== 'ollama', enabled: true };
      await apiFetch('/v1/web/models', {
        method: 'POST',
        body: JSON.stringify({ profiles, policy: current.config.policy }),
      });
      setStep(3);
    } catch (e: any) {
      setErr(e.message || 'تعذر حفظ النموذج');
    } finally {
      setBusy(false);
    }
  }

  async function savePreferencesAndNext() {
    setErr('');
    setBusy(true);
    try {
      await apiFetch('/v1/setup/preferences', {
        method: 'POST',
        body: JSON.stringify({
          language,
          web_client_sharing: webClientSharing,
          public_url: publicUrl.trim(),
          assistant_style: assistantStyle.trim(),
        }),
      });
      setStep(4);
    } catch (e: any) {
      setErr(e.message || 'تعذر حفظ التفضيلات');
    } finally {
      setBusy(false);
    }
  }

  async function finishSetup() {
    setBusy(true);
    try {
      await apiFetch('/v1/setup/complete', { method: 'POST' });
      onFinished();
    } catch (e: any) {
      setErr(e.message || 'تعذر إنهاء الإعداد');
    } finally {
      setBusy(false);
    }
  }

  const stepsMeta = [
    { n: 1, title: 'حساب المدير' },
    { n: 2, title: 'النماذج' },
    { n: 3, title: 'التفضيلات والمشاركة' },
    { n: 4, title: 'ربط الهاتف' },
  ];

  return (
    <div className="h-full flex items-center justify-center p-4 sm:p-8 overflow-y-auto" style={{ background: 'var(--s-bg)' }}>
      <div className="s-canvas p-7 sm:p-9 max-w-xl w-full space-y-7">
        {/* Progress Header */}
        <div className="space-y-4">
          <div className="flex items-center justify-between">
            <h1 className="text-xl font-semibold">الإعداد الأولي</h1>
            <span className="text-xs font-mono" style={{ color: 'var(--s-muted)' }}>{step} / 4</span>
          </div>
          <div className="grid grid-cols-4 gap-2">
            {stepsMeta.map((s) => (
              <div key={s.n} className="space-y-1.5">
                <div
                  className="h-1 rounded-full transition-all"
                  style={{ background: s.n <= step ? 'var(--s-text)' : 'var(--s-border)' }}
                />
                <div className="text-[11px] truncate" style={{ color: s.n === step ? 'var(--s-text)' : 'var(--s-muted)' }}>
                  {s.title}
                </div>
              </div>
            ))}
          </div>
        </div>

        {err && (
          <div className="text-xs px-4 py-2.5 rounded-xl" style={{ background: 'var(--s-danger-bg)', color: 'var(--s-danger)' }}>
            {err}
          </div>
        )}

        {/* STEP 1: ADMIN ACCOUNT */}
        {step === 1 && (
          <div className="space-y-5">
            <div>
              <h2 className="text-base font-semibold">
                {isResumeLogin ? 'تسجيل الدخول لمتابعة الإعداد' : 'إنشاء حساب المدير'}
              </h2>
              <p className="text-xs mt-1" style={{ color: 'var(--s-secondary)' }}>
                {isResumeLogin
                  ? 'تم إنشاء حساب المدير مسبقاً؛ سجّل الدخول لمتابعة باقي خطوات الإعداد'
                  : 'استخدم هذه البيانات لإدارة الخادم والدخول من أي متصفح'}
              </p>
            </div>
            <div className="space-y-3">
              <div className="space-y-1">
                <label className="block text-xs" style={{ color: 'var(--s-secondary)' }}>اسم المستخدم</label>
                <input
                  value={username}
                  onChange={(e) => setUsername(e.target.value)}
                  dir="ltr"
                  placeholder="admin"
                  className="w-full px-3.5 py-2.5 text-sm s-input font-mono"
                />
              </div>
              <div className="space-y-1">
                <label className="block text-xs" style={{ color: 'var(--s-secondary)' }}>كلمة المرور</label>
                <input
                  type="password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  onKeyDown={(e) => { if (e.key === 'Enter' && isResumeLogin) submitAdmin(); }}
                  dir="ltr"
                  placeholder="••••••••"
                  className="w-full px-3.5 py-2.5 text-sm s-input font-mono"
                />
              </div>
              {!isResumeLogin && (
                <div className="space-y-1">
                  <label className="block text-xs" style={{ color: 'var(--s-secondary)' }}>تأكيد كلمة المرور</label>
                  <input
                    type="password"
                    value={confirmPassword}
                    onChange={(e) => setConfirmPassword(e.target.value)}
                    onKeyDown={(e) => { if (e.key === 'Enter') submitAdmin(); }}
                    dir="ltr"
                    placeholder="••••••••"
                    className="w-full px-3.5 py-2.5 text-sm s-input font-mono"
                  />
                </div>
              )}
            </div>
            <div className="flex items-center justify-between gap-3 pt-2">
              {!isResumeLogin ? (
                <button disabled={busy} onClick={submitPasskeyInstead} className="px-4 py-2.5 text-xs s-btn-ghost">
                  أو استخدم Passkey
                </button>
              ) : <span />}
              <button disabled={busy} onClick={submitAdmin} className="px-6 py-2.5 text-sm s-btn-primary">
                {busy ? 'جاري التحقق...' : isResumeLogin ? 'دخول ومتابعة' : 'التالي'}
              </button>
            </div>
          </div>
        )}

        {/* STEP 2: MODELS */}
        {step === 2 && (
          <div className="space-y-5">
            <div>
              <h2 className="text-base font-semibold">إضافة النموذج الرئيسي</h2>
              <p className="text-xs mt-1" style={{ color: 'var(--s-secondary)' }}>
                اختر مزود النموذج وأدخل مفتاح API (يُحفظ مشفراً محلياً)
              </p>
            </div>
            <div className="flex flex-wrap gap-2">
              {PROVIDERS.map((p) => (
                <button
                  key={p.id}
                  onClick={() => {
                    setProviderId(p.id);
                    setBaseUrl(p.base_url);
                    setModelName(p.model);
                    setTestNote('');
                  }}
                  className={`px-3.5 py-1.5 text-xs ${providerId === p.id ? 's-btn-primary' : 's-btn-ghost'}`}
                >
                  {p.name}
                </button>
              ))}
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <input value={modelName} onChange={(e) => setModelName(e.target.value)} placeholder="معرف النموذج" dir="ltr" className="px-3.5 py-2.5 text-sm s-input font-mono" />
              <input value={baseUrl} onChange={(e) => setBaseUrl(e.target.value)} placeholder="Base URL" dir="ltr" className="px-3.5 py-2.5 text-sm s-input font-mono" />
              <input type="password" value={apiKey} onChange={(e) => setApiKey(e.target.value)} placeholder="API Key" dir="ltr" className="sm:col-span-2 px-3.5 py-2.5 text-sm s-input font-mono" />
            </div>
            {fetchedModels.length > 0 && (
              <select value={modelName} onChange={(e) => setModelName(e.target.value)} dir="ltr" className="w-full px-3.5 py-2 text-xs s-input font-mono">
                {fetchedModels.map((m) => (
                  <option key={m} value={m}>{m}</option>
                ))}
              </select>
            )}
            {testNote && <div className="text-xs" style={{ color: 'var(--s-secondary)' }}>{testNote}</div>}
            <div className="flex items-center justify-between gap-2 pt-2">
              <div className="flex items-center gap-2">
                <button disabled={busy} onClick={fetchLiveModels} className="px-3.5 py-2 text-xs s-btn-ghost">جلب النماذج</button>
                <button disabled={busy} onClick={testModelConnection} className="px-3.5 py-2 text-xs s-btn-ghost">فحص الاتصال</button>
                <button disabled={busy} onClick={() => setStep(3)} className="px-3 py-2 text-xs" style={{ color: 'var(--s-muted)' }}>تخطي</button>
              </div>
              <button disabled={busy} onClick={saveModelAndNext} className="px-6 py-2.5 text-sm s-btn-primary">
                {busy ? 'جاري الحفظ...' : 'حفظ والمتابعة'}
              </button>
            </div>
          </div>
        )}

        {/* STEP 3: LANGUAGE, PREFERENCES & WEB CLIENT SHARING */}
        {step === 3 && (
          <div className="space-y-5">
            <div>
              <h2 className="text-base font-semibold">اللغة والتفضيلات ومشاركة Web Client</h2>
              <p className="text-xs mt-1" style={{ color: 'var(--s-secondary)' }}>
                تحكم بلغة الواجهة ومشاركة نسخة العميل عبر المتصفح
              </p>
            </div>

            <div className="space-y-4">
              <div className="space-y-1.5">
                <label className="block text-xs" style={{ color: 'var(--s-secondary)' }}>اللغة الافتراضية</label>
                <div className="grid grid-cols-2 gap-2">
                  <button onClick={() => setLanguage('ar')} className={`py-2.5 text-sm ${language === 'ar' ? 's-btn-primary' : 's-btn-ghost'}`}>العربية</button>
                  <button onClick={() => setLanguage('en')} className={`py-2.5 text-sm ${language === 'en' ? 's-btn-primary' : 's-btn-ghost'}`}>English</button>
                </div>
              </div>

              <div className="s-card p-4 space-y-3">
                <label className="flex items-center justify-between gap-3 text-sm cursor-pointer">
                  <div>
                    <div className="font-medium">مشاركة نسخة Client عبر المتصفح</div>
                    <div className="text-xs mt-0.5" style={{ color: 'var(--s-secondary)' }}>
                      إتاحة الوصول لواجهة الويب من أجهزتك الأخرى عبر الشبكة أو رابط خارجي
                    </div>
                  </div>
                  <input
                    type="checkbox"
                    checked={webClientSharing}
                    onChange={(e) => setWebClientSharing(e.target.checked)}
                  />
                </label>
                {webClientSharing && (
                  <input
                    value={publicUrl}
                    onChange={(e) => setPublicUrl(e.target.value)}
                    placeholder="الرابط الخارجي الاختياري (مثال: https://sanad.yourdomain.com)"
                    dir="ltr"
                    className="w-full px-3.5 py-2 text-xs s-input font-mono"
                  />
                )}
              </div>

              <div className="space-y-1">
                <label className="block text-xs" style={{ color: 'var(--s-secondary)' }}>تفضيل عام لأسلوب الرد (اختياري)</label>
                <input
                  value={assistantStyle}
                  onChange={(e) => setAssistantStyle(e.target.value)}
                  placeholder="مثال: ردود مختصرة ومباشرة بالعربية"
                  className="w-full px-3.5 py-2.5 text-sm s-input"
                />
              </div>
            </div>

            <div className="flex items-center justify-between pt-2">
              <button onClick={() => setStep(2)} className="px-4 py-2 text-xs s-btn-ghost">السابق</button>
              <button disabled={busy} onClick={savePreferencesAndNext} className="px-6 py-2.5 text-sm s-btn-primary">
                {busy ? 'جاري الحفظ...' : 'التالي'}
              </button>
            </div>
          </div>
        )}

        {/* STEP 4: PAIR ANDROID CLIENT (QR CODE) */}
        {step === 4 && (
          <div className="space-y-5">
            <div>
              <h2 className="text-base font-semibold">ربط تطبيق الهاتف (Android Client)</h2>
              <p className="text-xs mt-1" style={{ color: 'var(--s-secondary)' }}>
                افتح تطبيق سند على أندرويد وامسح الباركود أدناه لتوثيق الدخول فوراً
              </p>
            </div>

            {pairingCode ? (
              <QrBox serverUrl={effectiveServerUrl} code={pairingCode} />
            ) : (
              <div className="s-card p-6 text-center text-xs" style={{ color: 'var(--s-muted)' }}>
                جاري توليد باركود الاقتران...
              </div>
            )}

            <div className="flex items-center justify-between pt-2">
              <button
                onClick={async () => {
                  const r = await apiFetch<{ code: string }>('/v1/web/pairing-code', { method: 'POST' });
                  setPairingCode(r.code);
                }}
                className="px-4 py-2 text-xs s-btn-ghost"
              >
                تجديد الباركود
              </button>
              <button disabled={busy} onClick={finishSetup} className="px-6 py-2.5 text-sm s-btn-primary">
                {busy ? 'جاري الدخول...' : 'إنهاء والدخول'}
              </button>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
