import { useCallback, useEffect, useState } from 'react';
import { Button, Chip } from '@heroui/react';
import { Mail, Plus, RefreshCw, Search, Trash2, CheckCircle2, AlertCircle, Sparkles } from 'lucide-react';
import { apiFetch } from './api';

interface EmailAccount {
  id: string;
  label: string;
  provider: string;
  email: string;
  imap_host: string;
  imap_port: number;
  smtp_host: string;
  smtp_port: number;
}

interface EmailPreset {
  name: string;
  imap_host: string;
  imap_port: number;
  smtp_host: string;
  smtp_port: number;
  smtp_ssl: boolean;
  help: string;
}

interface EmailMsg {
  account_id: string;
  account_label: string;
  account_email: string;
  uid: string;
  subject: string;
  from: string;
  date: string;
  snippet: string;
}

interface Props {
  onNotify: (msg: string) => void;
  onAskSanad: (prompt: string) => void;
}

export default function EmailHub({ onNotify, onAskSanad }: Props) {
  const [accounts, setAccounts] = useState<EmailAccount[]>([]);
  const [presets, setPresets] = useState<Record<string, EmailPreset>>({});
  const [messages, setMessages] = useState<EmailMsg[]>([]);
  const [loadingMsgs, setLoadingMsgs] = useState(false);
  const [unreadOnly, setUnreadOnly] = useState(false);
  const [searchQ, setSearchQ] = useState('');
  const [selectedAcc, setSelectedAcc] = useState<string>('');
  const [showAdd, setShowAdd] = useState(false);
  const [health, setHealth] = useState<Record<string, { ok: boolean; unread?: number; error?: string; testing?: boolean }>>({});

  // Form state
  const [provider, setProvider] = useState('gmail');
  const [label, setLabel] = useState('');
  const [emailAddr, setEmailAddr] = useState('');
  const [password, setPassword] = useState('');
  const [imapHost, setImapHost] = useState('imap.gmail.com');
  const [smtpHost, setSmtpHost] = useState('smtp.gmail.com');

  const loadAccounts = useCallback(async () => {
    try {
      const res = await apiFetch<{ accounts: EmailAccount[]; presets: Record<string, EmailPreset> }>('/v1/email/accounts');
      setAccounts(res.accounts);
      setPresets(res.presets);
    } catch (e: any) {
      onNotify(e.message || 'تعذر تحميل حسابات البريد');
    }
  }, [onNotify]);

  const loadMessages = useCallback(async () => {
    setLoadingMsgs(true);
    try {
      const params = new URLSearchParams();
      if (selectedAcc) params.set('account_id', selectedAcc);
      if (unreadOnly) params.set('unread_only', 'true');
      if (searchQ.trim()) params.set('q', searchQ.trim());
      params.set('limit', '20');
      const res = await apiFetch<{ messages: EmailMsg[]; errors: { account: string; error: string }[] }>(`/v1/email/messages?${params}`);
      setMessages(res.messages);
      if (res.errors?.length) {
        onNotify(`ملاحظة في ${res.errors[0].account}: ${res.errors[0].error}`);
      }
    } catch (e: any) {
      onNotify(e.message || 'تعذر جلب الرسائل');
    } finally {
      setLoadingMsgs(false);
    }
  }, [selectedAcc, unreadOnly, searchQ, onNotify]);

  useEffect(() => {
    loadAccounts();
  }, [loadAccounts]);

  useEffect(() => {
    if (accounts.length > 0) loadMessages();
  }, [accounts.length, selectedAcc, unreadOnly]);

  function pickProvider(key: string) {
    setProvider(key);
    const p = presets[key];
    if (p) {
      setImapHost(p.imap_host);
      setSmtpHost(p.smtp_host);
    }
  }

  async function addAccount() {
    if (!emailAddr.trim() || !password.trim()) {
      onNotify('أدخل عنوان البريد وكلمة مرور التطبيق');
      return;
    }
    try {
      await apiFetch('/v1/email/accounts', {
        method: 'POST',
        body: JSON.stringify({
          label: label.trim() || emailAddr.split('@')[0],
          provider,
          email: emailAddr.trim(),
          password: password.trim(),
          imap_host: imapHost.trim(),
          smtp_host: smtpHost.trim(),
        }),
      });
      setLabel('');
      setEmailAddr('');
      setPassword('');
      setShowAdd(false);
      onNotify('تم حفظ حساب البريد بنجاح');
      await loadAccounts();
    } catch (e: any) {
      onNotify(e.message || 'فشل إضافة الحساب');
    }
  }

  async function testAccount(id: string) {
    setHealth((h) => ({ ...h, [id]: { ok: false, testing: true } }));
    try {
      const r = await apiFetch<{ ok: boolean; unread_count?: number; error?: string }>(`/v1/email/accounts/${id}/test`, { method: 'POST' });
      setHealth((h) => ({ ...h, [id]: { ok: r.ok, unread: r.unread_count, error: r.error } }));
      onNotify(r.ok ? `الاتصال ناجح (${r.unread_count ?? 0} غير مقروءة)` : `فشل الاتصال: ${r.error || ''}`);
    } catch (e: any) {
      setHealth((h) => ({ ...h, [id]: { ok: false, error: e.message } }));
    }
  }

  async function removeAccount(id: string) {
    if (!confirm('حذف حساب البريد هذا من سند؟')) return;
    await apiFetch(`/v1/email/accounts/${id}`, { method: 'DELETE' });
    onNotify('تم حذف الحساب');
    await loadAccounts();
  }

  return (
    <div className="flex-1 overflow-y-auto p-6 md:p-8">
      <div className="max-w-4xl mx-auto space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h1 className="text-2xl font-bold flex items-center gap-2.5">
              <Mail className="w-6 h-6" /> البريد الموحّد (متعدد الحسابات)
            </h1>
            <p className="text-sm mt-1" style={{ color: 'var(--s-secondary)' }}>
              اربط حسابات Gmail وOutlook والبريد الخاص؛ يقرأها سند ويلخّصها ويرد عليها بموافقتك.
            </p>
          </div>
          <div className="flex items-center gap-2">
            {accounts.length > 0 && (
              <Button
                variant="secondary"
                className="s-btn-ghost px-4 py-2 text-sm flex items-center gap-2"
                onPress={() => onAskSanad('عطني ملخص شامل لأهم الإيميلات الأخيرة من جميع حساباتي وهل فيه شيء عاجل يحتاج رد؟')}
              >
                <Sparkles className="w-4 h-4" /> ملخص ذكي بالمحادثة
              </Button>
            )}
            <Button
              className="s-btn-primary px-4 py-2 text-sm flex items-center gap-2"
              onPress={() => setShowAdd((v) => !v)}
            >
              <Plus className="w-4 h-4" /> {showAdd ? 'إغلاق' : 'إضافة بريد'}
            </Button>
          </div>
        </div>

        {/* Add Account Card */}
        {showAdd && (
          <div className="s-card p-5 space-y-4">
            <div className="flex flex-wrap gap-2">
              {Object.entries(presets).map(([key, p]) => (
                <button
                  key={key}
                  onClick={() => pickProvider(key)}
                  className={`px-3.5 py-1.5 text-xs ${provider === key ? 's-btn-primary' : 's-btn-ghost'}`}
                >
                  {p.name}
                </button>
              ))}
            </div>
            {presets[provider]?.help && (
              <div className="text-xs px-3.5 py-2.5 rounded-xl" style={{ background: 'var(--s-canvas)', color: 'var(--s-secondary)', border: '1px solid var(--s-border)' }}>
                {presets[provider].help}
              </div>
            )}
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <input value={label} onChange={(e) => setLabel(e.target.value)} placeholder="اسم مميز (مثل: بريد العمل، Gmail الشخصي)" className="px-3.5 py-2.5 text-sm s-input" />
              <input value={emailAddr} onChange={(e) => setEmailAddr(e.target.value)} placeholder="name@gmail.com" dir="ltr" className="px-3.5 py-2.5 text-sm s-input font-mono" />
              <input type="password" value={password} onChange={(e) => setPassword(e.target.value)} placeholder="كلمة مرور التطبيق (App Password)" dir="ltr" className="sm:col-span-2 px-3.5 py-2.5 text-sm s-input font-mono" />
              <input value={imapHost} onChange={(e) => setImapHost(e.target.value)} placeholder="IMAP Host" dir="ltr" className="px-3.5 py-2.5 text-sm s-input font-mono" />
              <input value={smtpHost} onChange={(e) => setSmtpHost(e.target.value)} placeholder="SMTP Host" dir="ltr" className="px-3.5 py-2.5 text-sm s-input font-mono" />
            </div>
            <div className="flex justify-end">
              <Button className="s-btn-primary px-5 py-2 text-sm" onPress={addAccount}>حفظ الحساب مشفّراً</Button>
            </div>
          </div>
        )}

        {/* Connected Accounts */}
        <div className="s-card p-4 space-y-2">
          <div className="text-xs font-semibold px-2 pb-1" style={{ color: 'var(--s-secondary)' }}>
            الحسابات المرتبطة ({accounts.length})
          </div>
          {accounts.length === 0 ? (
            <div className="p-6 text-center text-sm" style={{ color: 'var(--s-secondary)' }}>
              لم يتم ربط أي بريد بعد. اضغط «إضافة بريد» لربط Gmail أو Outlook أو بريدك الخاص خلال ثوانٍ.
            </div>
          ) : (
            accounts.map((acc) => {
              const st = health[acc.id];
              return (
                <div key={acc.id} className="s-row px-3.5 py-3 flex flex-wrap items-center justify-between gap-3">
                  <div className="min-w-0">
                    <div className="flex items-center gap-2">
                      <span className="text-sm font-semibold">{acc.label}</span>
                      <Chip size="sm" className="s-chip">{acc.provider}</Chip>
                      {st && !st.testing && (
                        st.ok ? (
                          <span className="text-xs flex items-center gap-1" style={{ color: 'var(--s-success)' }}>
                            <CheckCircle2 className="w-3.5 h-3.5" /> متصل · {st.unread ?? 0} غير مقروءة
                          </span>
                        ) : (
                          <span className="text-xs flex items-center gap-1" style={{ color: 'var(--s-danger)' }}>
                            <AlertCircle className="w-3.5 h-3.5" /> فشل الاتصال
                          </span>
                        )
                      )}
                    </div>
                    <div className="text-xs font-mono mt-0.5" dir="ltr" style={{ color: 'var(--s-muted)' }}>{acc.email}</div>
                  </div>
                  <div className="flex items-center gap-2">
                    <button onClick={() => testAccount(acc.id)} className="px-3 py-1.5 text-xs s-btn-ghost">
                      {st?.testing ? 'جاري الفحص...' : 'فحص الاتصال'}
                    </button>
                    <button onClick={() => removeAccount(acc.id)} className="p-2 s-btn-danger" aria-label="حذف">
                      <Trash2 className="w-3.5 h-3.5" />
                    </button>
                  </div>
                </div>
              );
            })
          )}
        </div>

        {/* Unified Live Inbox */}
        {accounts.length > 0 && (
          <div className="s-card p-5 space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div className="flex flex-wrap items-center gap-2">
                <button onClick={() => setSelectedAcc('')} className={`px-3 py-1.5 text-xs ${!selectedAcc ? 's-btn-primary' : 's-btn-ghost'}`}>الكل</button>
                {accounts.map((a) => (
                  <button key={a.id} onClick={() => setSelectedAcc(a.id)} className={`px-3 py-1.5 text-xs ${selectedAcc === a.id ? 's-btn-primary' : 's-btn-ghost'}`}>{a.label}</button>
                ))}
                <button onClick={() => setUnreadOnly((v) => !v)} className={`px-3 py-1.5 text-xs ${unreadOnly ? 's-btn-primary' : 's-btn-ghost'}`}>غير المقروءة فقط</button>
              </div>
              <div className="flex items-center gap-2">
                <div className="flex items-center gap-2 px-3 py-1.5 s-input text-xs">
                  <Search className="w-3.5 h-3.5" style={{ color: 'var(--s-secondary)' }} />
                  <input value={searchQ} onChange={(e) => setSearchQ(e.target.value)} onKeyDown={(e) => { if (e.key === 'Enter') loadMessages(); }} placeholder="بحث في البريد..." className="bg-transparent outline-none w-36" />
                </div>
                <button onClick={loadMessages} disabled={loadingMsgs} className="px-3 py-1.5 text-xs s-btn-ghost flex items-center gap-1.5">
                  <RefreshCw className={`w-3.5 h-3.5 ${loadingMsgs ? 'animate-spin' : ''}`} /> تحديث
                </button>
              </div>
            </div>

            {loadingMsgs ? (
              <div className="py-10 text-center text-sm" style={{ color: 'var(--s-secondary)' }}>جاري جلب الإيميلات الحية...</div>
            ) : messages.length === 0 ? (
              <div className="py-10 text-center text-sm" style={{ color: 'var(--s-secondary)' }}>لا توجد رسائل مطابقة.</div>
            ) : (
              <div className="space-y-2">
                {messages.map((m) => (
                  <div key={`${m.account_id}_${m.uid}`} className="s-row p-3.5 border rounded-xl space-y-1.5" style={{ borderColor: 'var(--s-border)' }}>
                    <div className="flex items-center justify-between gap-2">
                      <div className="font-semibold text-sm truncate">{m.subject}</div>
                      <span className="s-chip shrink-0">{m.account_label}</span>
                    </div>
                    <div className="text-xs flex items-center justify-between gap-2" style={{ color: 'var(--s-secondary)' }}>
                      <span className="truncate">{m.from}</span>
                      <span className="shrink-0 font-mono text-[11px]">{m.date.slice(0, 22)}</span>
                    </div>
                    {m.snippet && <p className="text-xs line-clamp-2" style={{ color: 'var(--s-muted)' }}>{m.snippet}</p>}
                    <div className="flex items-center gap-2 pt-1">
                      <button
                        onClick={() => onAskSanad(`اقرأ الإيميل رقم ${m.uid} من حساب ${m.account_id} بعنوان "${m.subject}" ولخّصه لي واقترح رداً مناسباً إن لزم.`)}
                        className="px-3 py-1 text-xs s-btn-ghost"
                      >
                        تلخيص / اقتراح رد
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
