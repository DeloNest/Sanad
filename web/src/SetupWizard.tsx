import { useEffect, useState } from 'react';
import { Switch } from '@/components/ui/switch';
import { apiFetch, registerPasskey } from './api';
import { ModelProviderPicker, type SavedModelEntry } from './components/ModelProviderPicker';
import { SoulMdCard } from './components/SoulMdCard';
import { QrBox } from './QrBox';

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

  // Language sits prominently at the very top of Step 1+
  const [language, setLanguage] = useState<'ar' | 'en'>(initialStatus.language || 'ar');

  // Step 1: Admin (create or resume login if admin already exists from interrupted setup)
  const isResumeLogin = initialStatus.has_admin && !initialStatus.authenticated;
  const [username, setUsername] = useState(isResumeLogin ? '' : 'admin');
  const [password, setPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');

  // Step 3: Preferences, SOUL.md & Web Client Sharing
  const [webClientSharing, setWebClientSharing] = useState<boolean>(initialStatus.web_client_sharing ?? true);
  const [publicUrl, setPublicUrl] = useState(initialStatus.public_url || '');
  const [assistantStyle, setAssistantStyle] = useState('');
  const [soulMd, setSoulMd] = useState('');

  // Step 4: Pair Phone (QR)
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

  async function handleSaveModels(entries: SavedModelEntry[], isCloud: boolean) {
    setErr('');
    setBusy(true);
    try {
      const current = await apiFetch<{ config: { profiles: Record<string, any>; policy: any } }>('/v1/web/models');
      const profiles = structuredClone(current.config.profiles || {});
      profiles.reasoner = { chain: entries, tools: true, cloud: isCloud, enabled: true };
      const fastChain = entries.length > 1 ? [entries[1], entries[0]] : [entries[0]];
      profiles.fast = { chain: fastChain, tools: false, cloud: isCloud, enabled: true };
      await apiFetch('/v1/web/models', {
        method: 'POST',
        body: JSON.stringify({ profiles, policy: current.config.policy }),
      });
      setStep(3);
    } catch (e: any) {
      setErr(e.message || 'تعذر حفظ النماذج');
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
          soul_md: soulMd.trim(),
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
    { n: 2, title: 'معرض النماذج' },
    { n: 3, title: 'التفضيلات والمشاركة' },
    { n: 4, title: 'ربط الهاتف' },
  ];

  return (
    <div className="h-full flex items-center justify-center p-4 sm:p-8 overflow-y-auto relative z-10">
      <div className="s-inset-panel rounded-[26px] p-6 sm:p-8 max-w-2xl w-full space-y-6 my-auto">
        {/* Progress Header + Prominent Language Switcher at the Start */}
        <div className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-3">
              <span className="inline-flex items-center justify-center w-9 h-9 rounded-2xl s-btn-primary text-base font-extrabold">س</span>
              <div>
                <h1 className="text-xl font-extrabold leading-tight">الإعداد الأولي لسند</h1>
                <div className="text-xs mt-0.5" style={{ color: 'var(--s-muted)' }}>الخطوة {step} من 4</div>
              </div>
            </div>

            <div className="s-tabs-track">
              <button type="button" data-active={language === 'ar'} onClick={() => setLanguage('ar')} className="s-tab text-xs px-3 py-1 cursor-pointer">
                العربية
              </button>
              <button type="button" data-active={language === 'en'} onClick={() => setLanguage('en')} className="s-tab text-xs px-3 py-1 cursor-pointer">
                English
              </button>
            </div>
          </div>

          <div className="grid grid-cols-4 gap-2">
            {stepsMeta.map((s) => (
              <div key={s.n} className="space-y-1.5 text-center">
                <div
                  className="h-1.5 rounded-full transition-all"
                  style={{ background: s.n <= step ? 'var(--primary)' : 'var(--glass-border)' }}
                />
                <div className="text-[11px] truncate font-medium" style={{ color: s.n === step ? 'var(--s-text)' : 'var(--s-muted)' }}>
                  {s.title}
                </div>
              </div>
            ))}
          </div>
        </div>

        {err && (
          <div className="text-xs px-4 py-2.5 rounded-xl text-center" style={{ background: 'var(--s-danger-bg)', color: 'var(--s-danger)' }}>
            {err}
          </div>
        )}

        {/* STEP 1: ADMIN ACCOUNT (centered Cairo inputs) */}
        {step === 1 && (
          <div className="space-y-5">
            <div className="text-center">
              <h2 className="text-base font-bold">
                {isResumeLogin ? 'تسجيل الدخول لمتابعة الإعداد' : 'إنشاء حساب المدير'}
              </h2>
              <p className="text-xs mt-1" style={{ color: 'var(--s-secondary)' }}>
                {isResumeLogin
                  ? 'تم إنشاء حساب المدير مسبقاً؛ سجّل الدخول لمتابعة باقي خطوات الإعداد'
                  : 'استخدم هذه البيانات لإدارة الخادم والدخول من أي متصفح'}
              </p>
            </div>
            <div className="space-y-3.5 max-w-md mx-auto">
              <div className="space-y-1.5">
                <label className="block text-xs text-center font-medium" style={{ color: 'var(--s-secondary)' }}>اسم المستخدم</label>
                <input
                  value={username}
                  onChange={(e) => setUsername(e.target.value)}
                  placeholder="admin"
                  className="w-full px-4 py-2.5 text-sm s-input text-center"
                />
              </div>
              <div className="space-y-1.5">
                <label className="block text-xs text-center font-medium" style={{ color: 'var(--s-secondary)' }}>كلمة المرور</label>
                <input
                  type="password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  onKeyDown={(e) => { if (e.key === 'Enter' && isResumeLogin) submitAdmin(); }}
                  placeholder="••••••••"
                  className="w-full px-4 py-2.5 text-sm s-input text-center"
                />
              </div>
              {!isResumeLogin && (
                <div className="space-y-1.5">
                  <label className="block text-xs text-center font-medium" style={{ color: 'var(--s-secondary)' }}>تأكيد كلمة المرور</label>
                  <input
                    type="password"
                    value={confirmPassword}
                    onChange={(e) => setConfirmPassword(e.target.value)}
                    onKeyDown={(e) => { if (e.key === 'Enter') submitAdmin(); }}
                    placeholder="••••••••"
                    className="w-full px-4 py-2.5 text-sm s-input text-center"
                  />
                </div>
              )}
            </div>
            <div className="flex items-center justify-between gap-3 pt-2 max-w-md mx-auto">
              {!isResumeLogin ? (
                <button disabled={busy} onClick={submitPasskeyInstead} className="px-4 py-2.5 text-xs s-btn-ghost cursor-pointer">
                  أو استخدم Passkey
                </button>
              ) : <span />}
              <button disabled={busy} onClick={submitAdmin} className="px-7 py-2.5 text-sm s-btn-primary cursor-pointer">
                {busy ? 'جاري التحقق...' : isResumeLogin ? 'دخول ومتابعة' : 'التالي'}
              </button>
            </div>
          </div>
        )}

        {/* STEP 2: VISUAL MODEL GALLERY */}
        {step === 2 && (
          <div className="space-y-4">
            <div className="text-center">
              <h2 className="text-base font-bold">اختر مزود الذكاء الاصطناعي</h2>
              <p className="text-xs mt-1" style={{ color: 'var(--s-secondary)' }}>
                اختر البطاقة المناسبة، أدخل مفتاح API، واضغط «اختبار الاتصال وجلب النماذج» — سنختار لك الأفضل تلقائياً.
              </p>
            </div>
            <ModelProviderPicker
              mode="wizard"
              busy={busy}
              onSave={handleSaveModels}
              onSkip={() => setStep(3)}
            />
          </div>
        )}

        {/* STEP 3: PREFERENCES, OPTIONAL SOUL.md & WEB CLIENT SHARING */}
        {step === 3 && (
          <div className="space-y-5">
            <div className="text-center">
              <h2 className="text-base font-bold">التفضيلات ومشاركة Web Client</h2>
              <p className="text-xs mt-1" style={{ color: 'var(--s-secondary)' }}>
                تحكم بمشاركة نسخة المتصفح، أسلوب الرد، واستيراد ملف SOUL.md إن رغبت.
              </p>
            </div>

            <div className="space-y-4">
              <div className="s-card p-4 space-y-3">
                <div className="flex items-center justify-between gap-3 text-sm">
                  <div>
                    <div className="font-bold">مشاركة نسخة Client عبر المتصفح</div>
                    <div className="text-xs mt-0.5" style={{ color: 'var(--s-secondary)' }}>
                      إتاحة الوصول لواجهة الويب من أجهزتك الأخرى عبر الشبكة أو رابط خارجي
                    </div>
                  </div>
                  <Switch checked={webClientSharing} onCheckedChange={setWebClientSharing} />
                </div>
                {webClientSharing && (
                  <input
                    value={publicUrl}
                    onChange={(e) => setPublicUrl(e.target.value)}
                    placeholder="الرابط الخارجي الاختياري (مثال: https://sanad.yourdomain.com)"
                    className="w-full px-4 py-2 text-xs s-input text-center"
                  />
                )}
              </div>

              <div className="space-y-1.5">
                <label className="block text-xs text-center font-medium" style={{ color: 'var(--s-secondary)' }}>تفضيل مختصر لأسلوب الرد (اختياري)</label>
                <input
                  value={assistantStyle}
                  onChange={(e) => setAssistantStyle(e.target.value)}
                  placeholder="مثال: ردود مختصرة ومباشرة بالعربية"
                  className="w-full px-4 py-2.5 text-sm s-input text-center"
                />
              </div>

              <SoulMdCard draftValue={soulMd} onDraftChange={setSoulMd} compact />
            </div>

            <div className="flex items-center justify-between pt-2">
              <button onClick={() => setStep(2)} className="px-5 py-2 text-xs s-btn-ghost cursor-pointer">السابق</button>
              <button disabled={busy} onClick={savePreferencesAndNext} className="px-7 py-2.5 text-sm s-btn-primary cursor-pointer">
                {busy ? 'جاري الحفظ...' : 'التالي'}
              </button>
            </div>
          </div>
        )}

        {/* STEP 4: PAIR ANDROID CLIENT (QR CODE) */}
        {step === 4 && (
          <div className="space-y-5">
            <div className="text-center">
              <h2 className="text-base font-bold">ربط تطبيق الهاتف (Android Client)</h2>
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
                className="px-4 py-2 text-xs s-btn-ghost cursor-pointer"
              >
                تجديد الباركود
              </button>
              <button disabled={busy} onClick={finishSetup} className="px-7 py-2.5 text-sm s-btn-primary cursor-pointer">
                {busy ? 'جاري الدخول...' : 'إنهاء والدخول'}
              </button>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
