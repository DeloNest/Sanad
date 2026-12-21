import { useCallback, useEffect, useRef, useState } from 'react';
import { apiFetch, loginPasskey, registerPasskey } from './api';

type ViewId = 'chat' | 'approvals' | 'tasks' | 'memory' | 'files' | 'browser' | 'settings';

interface ChatMsg {
  id: string;
  role: 'user' | 'assistant' | 'system';
  content: string;
  created_at: string;
}

interface ApprovalItem {
  id: string;
  version: number;
  kind: string;
  executor: string;
  risk_tier: number;
  args_hash: string;
  status: string;
  preview: {
    title?: string;
    draft_text?: string;
    recipient?: { name?: string; phone?: string } | null;
    warnings?: string[];
  };
  expires_at: string;
}

interface MemoryItem {
  id: string;
  category: string;
  content: string;
  source: string;
  created_at: string;
}

interface FileItem {
  id: string;
  filename: string;
  mime: string;
  size_bytes: number;
  created_at: string;
  download_url: string;
}

interface TaskData {
  agent_tasks: Array<{
    id: string;
    kind: string;
    status: string;
    attempt_count: number;
    error: string | null;
    created_at: string;
  }>;
  scheduled_jobs: Array<{
    id: string;
    kind: string;
    run_at: string;
    status: string;
    payload: { title?: string; summary_ar?: string };
  }>;
}

interface UsageSummary {
  today: { tokens_in: number; tokens_out: number; cost_usd: number; calls: number };
}

interface SkillItem {
  id: string;
  name: string;
  description: string;
  status: string;
  source: string;
}

export function App() {
  const [theme, setTheme] = useState<'light' | 'dark'>(() =>
    window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light'
  );
  const [authState, setAuthState] = useState<'checking' | 'setup' | 'login' | 'ready'>('checking');
  const [authErr, setAuthErr] = useState('');
  const [view, setView] = useState<ViewId>('chat');
  const [toast, setToast] = useState('');

  // Workspace data
  const [messages, setMessages] = useState<ChatMsg[]>([]);
  const [chatInput, setChatInput] = useState('');
  const [chatBusy, setChatBusy] = useState(false);
  const [chatErr, setChatErr] = useState('');
  const [approvals, setApprovals] = useState<ApprovalItem[]>([]);
  const [editingApproval, setEditingApproval] = useState<Record<string, string>>({});
  const [tasks, setTasks] = useState<TaskData>({ agent_tasks: [], scheduled_jobs: [] });
  const [memories, setMemories] = useState<MemoryItem[]>([]);
  const [newMem, setNewMem] = useState('');
  const [newMemCat, setNewMemCat] = useState<'fact' | 'preference' | 'style' | 'project' | 'person'>('fact');
  const [files, setFiles] = useState<FileItem[]>([]);
  const [usage, setUsage] = useState<UsageSummary | null>(null);
  const [skills, setSkills] = useState<SkillItem[]>([]);

  // Scheduling form
  const [jobTitle, setJobTitle] = useState('');
  const [jobWhen, setJobWhen] = useState('');

  // Settings & Security
  const [killActive, setKillActive] = useState(false);
  const [devices, setDevices] = useState<Array<{ id: string; name: string; last_seen_at: string | null; revoked_at: string | null }>>([]);
  const [pairingCode, setPairingCode] = useState<{ code: string; expires_at: string } | null>(null);
  const [channels, setChannels] = useState<Record<string, any> | null>(null);
  const [tgToken, setTgToken] = useState('');
  const [waAck, setWaAck] = useState(false);

  // Browser viewer
  const [browserStatus, setBrowserStatus] = useState<Record<string, any> | null>(null);
  const [browserUrl, setBrowserUrl] = useState('https://example.com');
  const [browserFrame, setBrowserFrame] = useState('');
  const [browserErr, setBrowserErr] = useState('');

  const toastTimer = useRef<number | null>(null);

  const notify = useCallback((msg: string) => {
    setToast(msg);
    if (toastTimer.current) window.clearTimeout(toastTimer.current);
    toastTimer.current = window.setTimeout(() => setToast(''), 3000);
  }, []);

  useEffect(() => {
    document.documentElement.setAttribute('data-theme', theme);
  }, [theme]);

  const checkAuth = useCallback(async () => {
    try {
      const st = await apiFetch<{ has_passkeys: boolean; authenticated: boolean }>(
        '/v1/auth/passkey/status'
      );
      if (st.authenticated) setAuthState('ready');
      else setAuthState(st.has_passkeys ? 'login' : 'setup');
    } catch {
      setAuthState('login');
    }
  }, []);

  useEffect(() => {
    checkAuth();
  }, [checkAuth]);

  const loadViewData = useCallback(async () => {
    if (authState !== 'ready') return;
    try {
      const [h, a, u] = await Promise.all([
        apiFetch<ChatMsg[]>('/v1/workspace/chat/history'),
        apiFetch<ApprovalItem[]>('/v1/workspace/approvals'),
        apiFetch<UsageSummary>('/v1/workspace/usage'),
      ]);
      setMessages(h);
      setApprovals(a);
      setUsage(u);

      if (view === 'tasks') {
        const [t, s] = await Promise.all([
          apiFetch<TaskData>('/v1/workspace/tasks'),
          apiFetch<SkillItem[]>('/v1/workspace/skills'),
        ]);
        setTasks(t);
        setSkills(s);
      } else if (view === 'memory') {
        setMemories(await apiFetch<MemoryItem[]>('/v1/workspace/memories'));
      } else if (view === 'files') {
        setFiles(await apiFetch<FileItem[]>('/v1/workspace/files'));
      } else if (view === 'browser') {
        const bs = await apiFetch<Record<string, any>>('/v1/browser/status');
        setBrowserStatus(bs);
        if (bs.running) {
          const fr = await apiFetch<{ image_b64: string }>('/v1/browser/frame');
          setBrowserFrame(fr.image_b64);
        }
      } else if (view === 'settings') {
        const [ks, devs, ch] = await Promise.all([
          apiFetch<{ active: boolean }>('/v1/security/kill-switch'),
          apiFetch<any[]>('/v1/web/devices'),
          apiFetch<Record<string, any>>('/v1/channels/config'),
        ]);
        setKillActive(ks.active);
        setDevices(devs);
        setChannels(ch);
      }
    } catch (e: any) {
      if (String(e.message || '').includes('401')) setAuthState('login');
    }
  }, [authState, view]);

  useEffect(() => {
    loadViewData();
  }, [loadViewData]);

  async function handlePasskeyAction() {
    setAuthErr('');
    try {
      if (authState === 'setup') {
        await registerPasskey('المتصفح الرئيسي');
        notify('تم تسجيل مفتاح المرور (Passkey) بنجاح');
      } else {
        await loginPasskey();
      }
      setAuthState('ready');
    } catch (e: any) {
      setAuthErr(e.message || 'تعذرت المصادقة بمفتاح المرور');
    }
  }

  async function sendChat() {
    const text = chatInput.trim();
    if (!text || chatBusy) return;
    setChatInput('');
    setChatErr('');
    setChatBusy(true);
    setMessages((prev) => [
      ...prev,
      { id: `local_${Date.now()}`, role: 'user', content: text, created_at: new Date().toISOString() },
    ]);
    try {
      const resp = await apiFetch<{ reply: string }>('/v1/web/chat', {
        method: 'POST',
        body: JSON.stringify({ message: text }),
      });
      setMessages((prev) => [
        ...prev,
        { id: `asst_${Date.now()}`, role: 'assistant', content: resp.reply, created_at: new Date().toISOString() },
      ]);
      loadViewData();
    } catch (e: any) {
      setChatErr(e.message || 'تعذر إرسال الرسالة');
    } finally {
      setChatBusy(false);
    }
  }

  async function decideApproval(item: ApprovalItem, decision: 'APPROVE' | 'REJECT') {
    try {
      const edited = editingApproval[item.id];
      await apiFetch(`/v1/workspace/approvals/${item.id}/decide`, {
        method: 'POST',
        body: JSON.stringify({
          version: item.version,
          args_hash: item.args_hash,
          decision,
          edited_text: edited && edited !== item.preview.draft_text ? edited : null,
          biometric_ok: item.risk_tier === 3,
        }),
      });
      notify(decision === 'APPROVE' ? 'تم اعتماد الإجراء' : 'تم رفض الإجراء');
      loadViewData();
    } catch (e: any) {
      notify(e.message);
    }
  }

  async function addMemory() {
    if (!newMem.trim()) return;
    await apiFetch('/v1/workspace/memories', {
      method: 'POST',
      body: JSON.stringify({ category: newMemCat, content: newMem.trim() }),
    });
    setNewMem('');
    notify('تم حفظ المعلومة في الذاكرة');
    loadViewData();
  }

  async function removeMemory(id: string) {
    await apiFetch(`/v1/workspace/memories/${id}`, { method: 'DELETE' });
    notify('تم حذف المعلومة');
    loadViewData();
  }

  async function scheduleJob() {
    if (!jobTitle.trim() || !jobWhen.trim()) return;
    const res = await apiFetch<{ summary_ar: string }>('/v1/workspace/jobs/schedule', {
      method: 'POST',
      body: JSON.stringify({ title: jobTitle.trim(), schedule_text: jobWhen.trim() }),
    });
    setJobTitle('');
    setJobWhen('');
    notify(`تمت الجدولة: ${res.summary_ar}`);
    loadViewData();
  }

  async function toggleKill() {
    const next = !killActive;
    await apiFetch('/v1/security/kill-switch', {
      method: 'POST',
      body: JSON.stringify({ active: next, reason: 'تحكم المستخدم من الويب' }),
    });
    setKillActive(next);
    notify(next ? 'تم تفعيل الإيقاف الطارئ فوراً' : 'تمت إعادة تفعيل الوكيل');
  }

  async function generatePairing() {
    const res = await apiFetch<{ code: string; expires_at: string }>('/v1/web/pairing-code', {
      method: 'POST',
    });
    setPairingCode(res);
    notify('تم توليد رمز اقتران جديد صالح لـ 10 دقائق');
  }

  async function revokeDevice(id: string) {
    await apiFetch(`/v1/security/devices/${id}/revoke`, { method: 'POST' });
    notify('تم إلغاء الجهاز وفصله فوراً');
    loadViewData();
  }

  const pendingCount = approvals.filter((a) => a.status === 'PENDING_APPROVAL').length;

  // ==================== AUTH GATE ====================
  if (authState !== 'ready') {
    return (
      <div className="min-h-screen flex items-center justify-center p-6">
        <div className="surface border border-s rounded-xl p-8 max-w-md w-full space-y-5">
          <div className="flex items-center gap-3">
            <div className="w-9 h-9 rounded-lg flex items-center justify-center font-semibold btn-primary">س</div>
            <div>
              <h1 className="text-lg font-semibold">سند — الدخول الآمن</h1>
              <p className="text-xs text-sec">مصادقة مفتاح المرور (Passkey / WebAuthn)</p>
            </div>
          </div>

          {authState === 'checking' ? (
            <p className="text-sm text-sec">جاري التحقق من الجلسة...</p>
          ) : (
            <>
              <p className="text-sm text-sec">
                {authState === 'setup'
                  ? 'أهلاً بك في سند. سجّل مفتاح مرور (Passkey) على جهازك لحماية لوحة التحكم.'
                  : 'سجّل الدخول باستخدام مفتاح المرور المسجل لديك.'}
              </p>
              {authErr && (
                <div className="p-3 rounded-lg text-xs border" style={{ background: 'var(--s-danger-bg)', color: 'var(--s-danger)', borderColor: 'var(--s-danger-border)' }}>
                  {authErr}
                </div>
              )}
              <button onClick={handlePasskeyAction} className="w-full py-2.5 rounded-lg text-sm font-medium btn-primary">
                {authState === 'setup' ? 'إنشاء مفتاح مرور (Passkey)' : 'تسجيل الدخول بـ Passkey'}
              </button>
            </>
          )}
        </div>
      </div>
    );
  }

  // ==================== MAIN SHELL ====================
  const navItems: Array<{ id: ViewId; label: string; badge?: number }> = [
    { id: 'chat', label: 'المحادثة' },
    { id: 'approvals', label: 'الموافقات', badge: pendingCount || undefined },
    { id: 'tasks', label: 'المهام والمهارات' },
    { id: 'memory', label: 'الذاكرة' },
    { id: 'files', label: 'الملفات' },
    { id: 'browser', label: 'المتصفح' },
    { id: 'settings', label: 'الإعدادات' },
  ];

  return (
    <div className="min-h-screen flex flex-col">
      <header className="sticky top-0 z-20 border-b border-s surface">
        <div className="max-w-6xl mx-auto px-4 py-2.5 flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2.5">
            <div className="w-8 h-8 rounded-lg flex items-center justify-center font-semibold text-sm btn-primary">س</div>
            <span className="font-semibold text-base">سند</span>
          </div>

          <nav className="flex items-center gap-1 overflow-x-auto" role="tablist">
            {navItems.map((item) => (
              <button
                key={item.id}
                role="tab"
                aria-selected={view === item.id}
                onClick={() => setView(item.id)}
                className={`px-3 py-1.5 rounded-lg text-sm whitespace-nowrap transition-colors ${
                  view === item.id ? 'subtle font-semibold' : 'text-sec hover:opacity-80'
                }`}
              >
                {item.label}
                {item.badge ? (
                  <span className="mr-1.5 px-1.5 py-0.5 text-xs rounded-full" style={{ background: 'var(--s-warning-bg)', color: 'var(--s-warning)' }}>
                    {item.badge}
                  </span>
                ) : null}
              </button>
            ))}
          </nav>

          <div className="flex items-center gap-2 text-xs">
            {usage && (
              <span className="text-sec font-mono hidden md:inline" dir="ltr">
                {(usage.today.tokens_in + usage.today.tokens_out).toLocaleString()} tok · ${usage.today.cost_usd.toFixed(4)}
              </span>
            )}
            <button onClick={() => setTheme((t) => (t === 'light' ? 'dark' : 'light'))} className="px-2.5 py-1.5 rounded-md btn-secondary">
              {theme === 'light' ? 'داكن' : 'فاتح'}
            </button>
          </div>
        </div>
      </header>

      <main className="flex-1 flex flex-col">
        {/* CHAT */}
        {view === 'chat' && (
          <div className="flex-1 flex flex-col justify-between">
            <div className="reading-col px-4 py-8 space-y-6">
              {messages.length === 0 ? (
                <div className="py-16 text-center space-y-3">
                  <h1 className="text-xl font-semibold">أهلاً بك، كيف أساعدك اليوم؟</h1>
                  <p className="text-sm text-sec">اسألني عن رسائلك، إيجاز اليوم، أو أي مهمة مجدولة.</p>
                </div>
              ) : (
                messages.map((m) =>
                  m.role === 'user' ? (
                    <div key={m.id} className="flex justify-start">
                      <div className="subtle border border-s rounded-2xl px-4 py-2.5 max-w-[85%] whitespace-pre-wrap">
                        {m.content}
                      </div>
                    </div>
                  ) : (
                    <div key={m.id} className="whitespace-pre-wrap leading-[1.7] text-[16px]">
                      {m.content}
                    </div>
                  )
                )
              )}

              {chatBusy && (
                <div className="text-sm text-sec flex items-center gap-2">
                  <span>جاري التفكير والتنفيذ...</span>
                </div>
              )}

              {chatErr && (
                <div className="p-4 rounded-xl border space-y-2" style={{ background: 'var(--s-danger-bg)', borderColor: 'var(--s-danger-border)' }}>
                  <div className="text-sm font-medium" style={{ color: 'var(--s-danger)' }}>{chatErr}</div>
                  <button onClick={sendChat} className="px-3 py-1.5 rounded-lg text-xs btn-secondary">إعادة المحاولة</button>
                </div>
              )}
            </div>

            <div className="sticky bottom-0 border-t border-s surface py-3 px-4">
              <div className="reading-col flex items-end gap-2 rounded-xl border border-s p-2" style={{ background: 'var(--s-bg)' }}>
                <textarea
                  rows={1}
                  value={chatInput}
                  onChange={(e) => setChatInput(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter' && !e.shiftKey) {
                      e.preventDefault();
                      sendChat();
                    }
                  }}
                  placeholder="اكتب لسند..."
                  className="flex-1 bg-transparent resize-none border-0 outline-none py-1.5 text-[16px]"
                  style={{ color: 'var(--s-text)' }}
                />
                <button disabled={chatBusy || !chatInput.trim()} onClick={sendChat} className="px-4 py-2 rounded-lg text-sm font-medium btn-primary">
                  إرسال
                </button>
              </div>
            </div>
          </div>
        )}

        {/* APPROVALS */}
        {view === 'approvals' && (
          <div className="reading-col px-4 py-8 space-y-5">
            <h1 className="text-xl font-semibold">طلبات الموافقة (HITL)</h1>
            {approvals.length === 0 ? (
              <p className="text-sm text-sec">لا توجد طلبات موافقة حالياً.</p>
            ) : (
              approvals.map((a) => (
                <article key={a.id} className="surface border border-s rounded-xl p-5 space-y-4">
                  <div className="flex justify-between items-start gap-2">
                    <div>
                      <div className="text-xs text-sec">ماذا سيحدث ({a.kind})</div>
                      <div className="font-semibold">{a.preview.title || a.kind}</div>
                    </div>
                    <span className="text-xs px-2 py-0.5 rounded subtle border border-s">{a.status}</span>
                  </div>
                  {a.preview.recipient?.name && (
                    <div className="text-sm"><span className="text-sec">لمن:</span> {a.preview.recipient.name}</div>
                  )}
                  <textarea
                    rows={3}
                    value={editingApproval[a.id] ?? a.preview.draft_text ?? ''}
                    onChange={(e) => setEditingApproval((p) => ({ ...p, [a.id]: e.target.value }))}
                    readOnly={a.status !== 'PENDING_APPROVAL'}
                    className="w-full rounded-lg p-3 text-sm border border-s subtle"
                    style={{ color: 'var(--s-text)' }}
                  />
                  {a.status === 'PENDING_APPROVAL' && (
                    <div className="flex items-center gap-2">
                      <button onClick={() => decideApproval(a, 'APPROVE')} className="px-4 py-2 rounded-lg text-sm font-medium btn-primary">اعتماد وتنفيذ</button>
                      <button onClick={() => decideApproval(a, 'REJECT')} className="px-4 py-2 rounded-lg text-sm font-medium btn-danger mr-auto">رفض</button>
                    </div>
                  )}
                </article>
              ))
            )}
          </div>
        )}

        {/* TASKS & SKILLS */}
        {view === 'tasks' && (
          <div className="reading-col px-4 py-8 space-y-6">
            <h1 className="text-xl font-semibold">المهام المجدولة والمهارات</h1>
            <div className="surface border border-s rounded-xl p-5 space-y-3">
              <div className="font-medium text-sm">جدولة مهمة باللغة الطبيعية</div>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <input value={jobTitle} onChange={(e) => setJobTitle(e.target.value)} placeholder="عنوان التذكير" className="px-3 py-2 rounded-lg text-sm surface border border-s" />
                <input value={jobWhen} onChange={(e) => setJobWhen(e.target.value)} placeholder="مثال: كل أحد 9 صباحاً أو بعد 30 دقيقة" className="px-3 py-2 rounded-lg text-sm surface border border-s" />
              </div>
              <button onClick={scheduleJob} className="px-4 py-2 rounded-lg text-sm font-medium btn-primary">جدولة</button>
            </div>

            <div className="surface border border-s rounded-xl p-5 space-y-3">
              <h2 className="font-semibold text-base">المهام المجدولة ({tasks.scheduled_jobs.length})</h2>
              {tasks.scheduled_jobs.map((j) => (
                <div key={j.id} className="flex justify-between text-sm py-2 border-t border-s">
                  <span>{j.payload.title || j.kind}</span>
                  <span className="text-xs text-sec">{j.payload.summary_ar || j.run_at} · {j.status}</span>
                </div>
              ))}
            </div>

            <div className="surface border border-s rounded-xl p-5 space-y-3">
              <h2 className="font-semibold text-base">المهارات المقترحة ({skills.length})</h2>
              {skills.length === 0 ? (
                <p className="text-xs text-sec">لا توجد مهارات مقترحة حالياً. أي مهارة مقترحة لا تُحفظ إلا بموافقتك.</p>
              ) : (
                skills.map((s) => (
                  <div key={s.id} className="py-3 border-t border-s flex items-center justify-between gap-3">
                    <div>
                      <div className="text-sm font-medium">{s.name}</div>
                      <div className="text-xs text-sec">{s.description} · {s.status}</div>
                    </div>
                    {s.status === 'PENDING_APPROVAL' && (
                      <div className="flex gap-2">
                        <button onClick={async () => { await apiFetch(`/v1/workspace/skills/${s.id}/decide`, { method: 'POST', body: JSON.stringify({ decision: 'APPROVE' }) }); loadViewData(); }} className="px-3 py-1 rounded text-xs btn-primary">اعتماد</button>
                        <button onClick={async () => { await apiFetch(`/v1/workspace/skills/${s.id}/decide`, { method: 'POST', body: JSON.stringify({ decision: 'REJECT' }) }); loadViewData(); }} className="px-3 py-1 rounded text-xs btn-danger">رفض</button>
                      </div>
                    )}
                  </div>
                ))
              )}
            </div>
          </div>
        )}

        {/* MEMORY */}
        {view === 'memory' && (
          <div className="reading-col px-4 py-8 space-y-6">
            <h1 className="text-xl font-semibold">الذاكرة الدائمة</h1>
            <div className="surface border border-s rounded-xl p-5 space-y-3">
              <div className="flex gap-2">
                <select value={newMemCat} onChange={(e) => setNewMemCat(e.target.value as any)} className="px-3 py-2 rounded-lg text-sm surface border border-s">
                  <option value="fact">حقيقة</option>
                  <option value="preference">تفضيل</option>
                  <option value="style">أسلوب رد</option>
                  <option value="project">مشروع</option>
                  <option value="person">شخص</option>
                </select>
                <input value={newMem} onChange={(e) => setNewMem(e.target.value)} placeholder="أضف معلومة يتذكرها سند..." className="flex-1 px-3 py-2 rounded-lg text-sm surface border border-s" />
                <button onClick={addMemory} className="px-4 py-2 rounded-lg text-sm btn-primary">حفظ</button>
              </div>
            </div>
            <div className="space-y-2">
              {memories.map((m) => (
                <div key={m.id} className="surface border border-s rounded-xl p-4 flex items-start justify-between gap-3">
                  <div>
                    <div className="text-xs text-sec">{m.category} · {m.source}</div>
                    <div className="text-sm mt-1">{m.content}</div>
                  </div>
                  <button onClick={() => removeMemory(m.id)} className="px-2.5 py-1 rounded text-xs btn-danger">حذف</button>
                </div>
              ))}
            </div>
          </div>
        )}

        {/* FILES */}
        {view === 'files' && (
          <div className="reading-col px-4 py-8 space-y-4">
            <h1 className="text-xl font-semibold">الملفات والمستندات</h1>
            {files.length === 0 ? (
              <p className="text-sm text-sec">لا توجد ملفات مرفوعة أو مولدة بعد.</p>
            ) : (
              files.map((f) => (
                <div key={f.id} className="surface border border-s rounded-xl p-4 flex items-center justify-between gap-3">
                  <div>
                    <div className="text-sm font-medium">{f.filename}</div>
                    <div className="text-xs text-sec">{(f.size_bytes / 1024).toFixed(1)} KB · {f.mime}</div>
                  </div>
                  <a href={f.download_url} className="px-3 py-1.5 rounded-lg text-xs btn-secondary">تنزيل</a>
                </div>
              ))
            )}
          </div>
        )}

        {/* BROWSER */}
        {view === 'browser' && (
          <div className="reading-col px-4 py-8 space-y-5">
            <h1 className="text-xl font-semibold">متصفح سند الخاص (معزول)</h1>
            {browserErr && <div className="p-3 rounded-lg text-xs border" style={{ background: 'var(--s-danger-bg)', color: 'var(--s-danger)', borderColor: 'var(--s-danger-border)' }}>{browserErr}</div>}
            <div className="surface border border-s rounded-xl p-5 space-y-4">
              <div className="flex flex-wrap gap-2">
                <input value={browserUrl} onChange={(e) => setBrowserUrl(e.target.value)} dir="ltr" className="flex-1 px-3 py-2 rounded-lg text-sm surface border border-s font-mono" />
                <button
                  onClick={async () => {
                    setBrowserErr('');
                    try {
                      await apiFetch('/v1/browser/navigate', { method: 'POST', body: JSON.stringify({ url: browserUrl }) });
                      const fr = await apiFetch<{ image_b64: string }>('/v1/browser/frame');
                      setBrowserFrame(fr.image_b64);
                      loadViewData();
                    } catch (e: any) {
                      setBrowserErr(e.message);
                    }
                  }}
                  className="px-4 py-2 rounded-lg text-sm btn-primary"
                >
                  فتح الرابط
                </button>
                <button
                  onClick={async () => {
                    const next = !browserStatus?.human_control;
                    await apiFetch('/v1/browser/takeover', { method: 'POST', body: JSON.stringify({ enabled: next, record_skill: next }) });
                    notify(next ? 'استلمت التحكم اليدوي بالمتصفح' : 'أعدت التحكم للوكيل');
                    loadViewData();
                  }}
                  className="px-4 py-2 rounded-lg text-sm btn-secondary"
                >
                  {browserStatus?.human_control ? 'إنهاء استلام التحكم' : 'استلام التحكم'}
                </button>
              </div>
              {browserFrame ? (
                <img src={`data:image/jpeg;base64,${browserFrame}`} alt="بث متصفح سند" className="w-full rounded-lg border border-s" />
              ) : (
                <div className="py-12 text-center text-sm text-sec subtle rounded-lg border border-s">
                  المتصفح المعزول متوقف حالياً. افتح رابطاً مسموحاً للبدء.
                </div>
              )}
            </div>
          </div>
        )}

        {/* SETTINGS */}
        {view === 'settings' && (
          <div className="reading-col px-4 py-8 space-y-6">
            <h1 className="text-xl font-semibold">الإعدادات والأمان</h1>

            <div className="rounded-xl p-5 border flex flex-wrap items-center justify-between gap-4" style={{ background: 'var(--s-danger-bg)', borderColor: 'var(--s-danger-border)' }}>
              <div>
                <div className="font-semibold text-sm" style={{ color: 'var(--s-danger)' }}>زر الإيقاف الطارئ (Kill Switch)</div>
                <div className="text-xs text-sec">يوقف الوكيل فوراً ويلغي المهام الجارية والموافقات المعلقة.</div>
              </div>
              <button onClick={toggleKill} className="px-4 py-2 rounded-lg text-sm font-medium" style={{ background: 'var(--s-danger)', color: '#FFF' }}>
                {killActive ? 'إعادة التفعيل' : 'إيقاف فوري'}
              </button>
            </div>

            <div className="surface border border-s rounded-xl p-5 space-y-4">
              <div className="flex items-center justify-between">
                <h2 className="font-semibold text-base">الأجهزة المقترنة (QR)</h2>
                <button onClick={generatePairing} className="px-3 py-1.5 rounded-lg text-xs btn-secondary">توليد رمز اقتران جديد</button>
              </div>
              {pairingCode && (
                <div className="p-3 rounded-lg subtle border border-s font-mono text-sm" dir="ltr">
                  {pairingCode.code}
                </div>
              )}
              {devices.map((d) => (
                <div key={d.id} className="flex items-center justify-between py-2 border-t border-s text-sm">
                  <div>
                    <div className="font-medium">{d.name}</div>
                    <div className="text-xs text-sec">{d.revoked_at ? 'ملغى' : 'نشط'} · {d.id}</div>
                  </div>
                  {!d.revoked_at && (
                    <button onClick={() => revokeDevice(d.id)} className="px-3 py-1 rounded text-xs btn-danger">إلغاء الجهاز</button>
                  )}
                </div>
              ))}
            </div>

            <div className="surface border border-s rounded-xl p-5 space-y-4">
              <h2 className="font-semibold text-base">قنوات المراسلة</h2>
              <div className="space-y-2 border-t border-s pt-3">
                <div className="text-sm font-medium">Telegram Connected Business Bot (رسمي)</div>
                <p className="text-xs text-sec">{channels?.telegram_business?.notes}</p>
                <div className="flex gap-2">
                  <input type="password" value={tgToken} onChange={(e) => setTgToken(e.target.value)} placeholder="Bot Token من BotFather" className="flex-1 px-3 py-2 rounded-lg text-sm surface border border-s" dir="ltr" />
                  <button onClick={async () => { await apiFetch('/v1/channels/telegram/config', { method: 'POST', body: JSON.stringify({ enabled: true, bot_token: tgToken }) }); setTgToken(''); notify('تم حفظ رمز بوت تيليجرام مشفراً'); loadViewData(); }} className="px-4 py-2 rounded-lg text-sm btn-primary">تفعيل</button>
                </div>
              </div>

              <div className="space-y-2 border-t border-s pt-3">
                <div className="text-sm font-medium">WhatsApp Web داخل المتصفح (اختياري ومغلق افتراضياً)</div>
                <p className="text-xs" style={{ color: 'var(--s-warning)' }}>{channels?.whatsapp_web?.warning}</p>
                <label className="flex items-center gap-2 text-xs text-sec">
                  <input type="checkbox" checked={waAck} onChange={(e) => setWaAck(e.target.checked)} />
                  أقرّ بتحذير مخالفة شروط واتساب واحتمال حظر الرقم
                </label>
                <button
                  disabled={!waAck}
                  onClick={async () => { await apiFetch('/v1/channels/whatsapp-web/config', { method: 'POST', body: JSON.stringify({ enabled: true, tos_ban_warning_accepted: true }) }); notify('تم تفعيل WhatsApp Web الاختياري بموافقة لكل إرسال'); loadViewData(); }}
                  className="px-3 py-1.5 rounded-lg text-xs btn-secondary"
                >
                  تفعيل WhatsApp Web
                </button>
              </div>
            </div>
          </div>
        )}
      </main>

      {toast && (
        <div className="fixed bottom-6 left-1/2 -translate-x-1/2 px-4 py-2 rounded-lg text-sm font-medium btn-primary z-30" role="status" aria-live="polite">
          {toast}
        </div>
      )}
    </div>
  );
}
