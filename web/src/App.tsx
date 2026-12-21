import { useCallback, useEffect, useRef, useState } from 'react';
import { apiFetch, loginPasskey, registerPasskey } from './api';

type SectionId =
  | 'home'
  | 'chat'
  | 'approvals'
  | 'models'
  | 'permissions'
  | 'preferences'
  | 'security';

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
  risk_tier: number;
  args_hash: string;
  status: string;
  preview: {
    title?: string;
    draft_text?: string;
    recipient?: { name?: string } | null;
  };
}

interface MemoryItem {
  id: string;
  category: string;
  content: string;
  source: string;
}

interface ModelEntry {
  provider?: string;
  base_url: string;
  model: string;
  api_key?: string;
  api_key_masked?: string;
  api_key_env?: string;
  timeout_s?: number;
}

interface ModelsPayload {
  config: {
    profiles: Record<string, { chain: ModelEntry[]; cloud?: boolean; tools?: boolean; enabled?: boolean }>;
    policy: { allow_cloud_for_sensitive: boolean; forbid_free_tier: boolean; daily_token_budget: number; daily_cost_limit_usd?: number };
  };
  presets: Array<{ id: string; name: string; provider: string; base_url: string; reasoner_model: string; fast_model: string }>;
}

const PROVIDER_CATALOG = [
  { id: 'deepseek', name: 'DeepSeek', provider: 'openai_compat', base_url: 'https://api.deepseek.com/v1', model: 'deepseek-chat' },
  { id: 'anthropic', name: 'Claude (Anthropic)', provider: 'anthropic', base_url: 'https://api.anthropic.com/v1', model: 'claude-sonnet-4-20250514' },
  { id: 'gemini', name: 'Gemini (Google)', provider: 'gemini', base_url: 'https://generativelanguage.googleapis.com/v1beta/openai/', model: 'gemini-2.5-flash' },
  { id: 'openai', name: 'OpenAI', provider: 'openai_compat', base_url: 'https://api.openai.com/v1', model: 'gpt-4o' },
  { id: 'ollama', name: 'Ollama (محلي)', provider: 'ollama', base_url: 'http://localhost:11434/v1', model: 'qwen2.5:7b' },
];

/* Crisp minimalist 1.6px monochrome icons */
function Icon({ name }: { name: string }) {
  const props = { width: 17, height: 17, viewBox: '0 0 24 24', fill: 'none', stroke: 'currentColor', strokeWidth: 1.65, strokeLinecap: 'round' as const, strokeLinejoin: 'round' as const };
  switch (name) {
    case 'home':
      return <svg {...props}><path d="M3 10.5L12 3l9 7.5" /><path d="M5 9.5V20a1 1 0 0 0 1 1h12a1 1 0 0 0 1-1V9.5" /></svg>;
    case 'chat':
      return <svg {...props}><path d="M21 12a8.5 8.5 0 0 1-8.5 8.5c-1.4 0-2.7-.3-3.9-.9L3 21l1.4-5.2A8.5 8.5 0 1 1 21 12z" /></svg>;
    case 'check':
      return <svg {...props}><circle cx="12" cy="12" r="9" /><path d="M8.5 12.5l2.3 2.3 4.7-5.3" /></svg>;
    case 'cpu':
      return <svg {...props}><rect x="6" y="6" width="12" height="12" rx="3" /><path d="M9 2v4M15 2v4M9 18v4M15 18v4M2 9h4M2 15h4M18 9h4M18 15h4" /></svg>;
    case 'sliders':
      return <svg {...props}><line x1="4" y1="6" x2="20" y2="6" /><circle cx="9" cy="6" r="2" /><line x1="4" y1="12" x2="20" y2="12" /><circle cx="15" cy="12" r="2" /><line x1="4" y1="18" x2="20" y2="18" /><circle cx="10" cy="18" r="2" /></svg>;
    case 'bookmark':
      return <svg {...props}><path d="M6 4h12a1 1 0 0 1 1 1v16l-7-4-7 4V5a1 1 0 0 1 1-1z" /></svg>;
    case 'shield':
      return <svg {...props}><path d="M12 3l7 3v6c0 4.5-3 7.8-7 9-4-1.2-7-4.5-7-9V6l7-3z" /></svg>;
    case 'search':
      return <svg {...props}><circle cx="11" cy="11" r="7" /><path d="M20 20l-3.5-3.5" /></svg>;
    case 'plus':
      return <svg {...props}><path d="M12 5v14M5 12h14" /></svg>;
    case 'send':
      return <svg {...props}><path d="M22 2L11 13" /><path d="M22 2l-7 20-4-9-9-4 20-7z" /></svg>;
    default:
      return null;
  }
}

export function App() {
  const [authState, setAuthState] = useState<'checking' | 'setup' | 'login' | 'ready'>('checking');
  const [authErr, setAuthErr] = useState('');
  const [section, setSection] = useState<SectionId>('home');
  const [sidebarSearch, setSidebarSearch] = useState('');
  const [toast, setToast] = useState('');

  // Core data
  const [messages, setMessages] = useState<ChatMsg[]>([]);
  const [chatInput, setChatInput] = useState('');
  const [chatBusy, setChatBusy] = useState(false);
  const [approvals, setApprovals] = useState<ApprovalItem[]>([]);
  const [editDrafts, setEditDrafts] = useState<Record<string, string>>({});
  const [modelsData, setModelsData] = useState<ModelsPayload | null>(null);
  const [modelHealth, setModelHealth] = useState<Record<string, { ok: boolean; latency_ms?: number; testing?: boolean }>>({});
  const [memories, setMemories] = useState<MemoryItem[]>([]);
  const [newMem, setNewMem] = useState('');
  const [newMemCat, setNewMemCat] = useState<'preference' | 'style' | 'fact' | 'project'>('preference');
  const [devices, setDevices] = useState<Array<{ id: string; name: string; revoked_at: string | null; last_seen_at: string | null }>>([]);
  const [pairingCode, setPairingCode] = useState<string | null>(null);
  const [killActive, setKillActive] = useState(false);
  const [channels, setChannels] = useState<Record<string, any> | null>(null);
  const [tgToken, setTgToken] = useState('');
  const [waAck, setWaAck] = useState(false);
  const [allowlistText, setAllowlistText] = useState('');

  // Add model form
  const [showAddModel, setShowAddModel] = useState(false);
  const [formProvider, setFormProvider] = useState('deepseek');
  const [formBaseUrl, setFormBaseUrl] = useState('https://api.deepseek.com/v1');
  const [formModel, setFormModel] = useState('deepseek-chat');
  const [formApiKey, setFormApiKey] = useState('');

  const toastTimer = useRef<number | null>(null);
  const notify = useCallback((msg: string) => {
    setToast(msg);
    if (toastTimer.current) window.clearTimeout(toastTimer.current);
    toastTimer.current = window.setTimeout(() => setToast(''), 2800);
  }, []);

  const checkAuth = useCallback(async () => {
    try {
      const st = await apiFetch<{ has_passkeys: boolean; authenticated: boolean }>('/v1/auth/passkey/status');
      if (st.authenticated) setAuthState('ready');
      else setAuthState(st.has_passkeys ? 'login' : 'setup');
    } catch {
      setAuthState('login');
    }
  }, []);

  useEffect(() => {
    checkAuth();
  }, [checkAuth]);

  const loadAll = useCallback(async () => {
    if (authState !== 'ready') return;
    try {
      const [h, a, m, mems, devs, ks, ch, br] = await Promise.all([
        apiFetch<ChatMsg[]>('/v1/workspace/chat/history'),
        apiFetch<ApprovalItem[]>('/v1/workspace/approvals'),
        apiFetch<ModelsPayload>('/v1/web/models'),
        apiFetch<MemoryItem[]>('/v1/workspace/memories'),
        apiFetch<any[]>('/v1/web/devices'),
        apiFetch<{ active: boolean }>('/v1/security/kill-switch'),
        apiFetch<Record<string, any>>('/v1/channels/config'),
        apiFetch<{ allowlist: string[] }>('/v1/browser/status'),
      ]);
      setMessages(h);
      setApprovals(a);
      setModelsData(m);
      setMemories(mems);
      setDevices(devs);
      setKillActive(ks.active);
      setChannels(ch);
      setAllowlistText((br.allowlist || []).join('\n'));
    } catch (e: any) {
      if (String(e.message || '').includes('401')) setAuthState('login');
    }
  }, [authState]);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  async function handlePasskey() {
    setAuthErr('');
    try {
      if (authState === 'setup') await registerPasskey('جهازي الرئيسي');
      else await loginPasskey();
      setAuthState('ready');
    } catch (e: any) {
      setAuthErr(e.message || 'تعذرت المصادقة');
    }
  }

  async function sendChat() {
    const text = chatInput.trim();
    if (!text || chatBusy) return;
    setChatInput('');
    setChatBusy(true);
    setMessages((prev) => [...prev, { id: `u_${Date.now()}`, role: 'user', content: text, created_at: new Date().toISOString() }]);
    try {
      const resp = await apiFetch<{ reply: string }>('/v1/web/chat', {
        method: 'POST',
        body: JSON.stringify({ message: text }),
      });
      setMessages((prev) => [...prev, { id: `a_${Date.now()}`, role: 'assistant', content: resp.reply, created_at: new Date().toISOString() }]);
      loadAll();
    } catch (e: any) {
      notify(e.message || 'تعذر إرسال الرسالة');
    } finally {
      setChatBusy(false);
    }
  }

  async function testEntry(entry: ModelEntry) {
    const key = `${entry.base_url}::${entry.model}`;
    setModelHealth((p) => ({ ...p, [key]: { ok: false, testing: true } }));
    try {
      const r = await apiFetch<{ ok: boolean; latency_ms?: number }>('/v1/web/models/test', {
        method: 'POST',
        body: JSON.stringify({ base_url: entry.base_url, model: entry.model, api_key: entry.api_key || undefined }),
      });
      setModelHealth((p) => ({ ...p, [key]: { ok: r.ok, latency_ms: r.latency_ms, testing: false } }));
      notify(r.ok ? `${entry.model}: يعمل (${r.latency_ms}ms)` : `${entry.model}: غير متصل`);
    } catch {
      setModelHealth((p) => ({ ...p, [key]: { ok: false, testing: false } }));
    }
  }

  async function addModelToReasoner() {
    if (!modelsData || !formModel.trim() || !formBaseUrl.trim()) return;
    const profiles = structuredClone(modelsData.config.profiles);
    const reasoner = profiles.reasoner || { chain: [], tools: true, cloud: true, enabled: true };
    const presetObj = PROVIDER_CATALOG.find((p) => p.id === formProvider);
    reasoner.chain.push({
      provider: presetObj?.provider || 'openai_compat',
      base_url: formBaseUrl.trim(),
      model: formModel.trim(),
      api_key: formApiKey.trim() || undefined,
      timeout_s: 60,
    });
    profiles.reasoner = reasoner;
    await apiFetch('/v1/web/models', {
      method: 'POST',
      body: JSON.stringify({ profiles, policy: modelsData.config.policy }),
    });
    setFormApiKey('');
    setShowAddModel(false);
    notify('تمت إضافة النموذج بنجاح');
    loadAll();
  }

  async function decideApproval(item: ApprovalItem, decision: 'APPROVE' | 'REJECT') {
    const edited = editDrafts[item.id];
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
    notify(decision === 'APPROVE' ? 'تم الاعتماد' : 'تم الرفض');
    loadAll();
  }

  const pendingApprovals = approvals.filter((a) => a.status === 'PENDING_APPROVAL');
  const configuredModels: Array<{ profile: string; entry: ModelEntry }> = [];
  if (modelsData) {
    for (const [pName, pVal] of Object.entries(modelsData.config.profiles)) {
      if (pName === 'stt') continue;
      for (const e of pVal.chain || []) configuredModels.push({ profile: pName, entry: e });
    }
  }

  // ==================== PASSKEY LOGIN SCREEN ====================
  if (authState !== 'ready') {
    return (
      <div className="h-full flex items-center justify-center p-6" style={{ background: 'var(--s-bg)' }}>
        <div className="s-canvas p-8 max-w-sm w-full space-y-6 text-center">
          <div className="w-12 h-12 rounded-2xl mx-auto flex items-center justify-center text-lg font-semibold" style={{ background: 'var(--s-surface)', border: '1px solid var(--s-border)' }}>
            س
          </div>
          <div className="space-y-1">
            <h1 className="text-lg font-semibold">سند</h1>
            <p className="text-sm" style={{ color: 'var(--s-secondary)' }}>
              {authState === 'setup' ? 'أنشئ مفتاح مرور لتأمين حسابك' : 'سجّل الدخول بمفتاح المرور'}
            </p>
          </div>
          {authErr && <div className="text-xs px-3 py-2 rounded-xl" style={{ background: 'var(--s-danger-bg)', color: 'var(--s-danger)' }}>{authErr}</div>}
          <button onClick={handlePasskey} className="w-full py-2.5 text-sm s-btn-primary">
            {authState === 'setup' ? 'إنشاء Passkey' : 'دخول بـ Passkey'}
          </button>
        </div>
      </div>
    );
  }

  // ==================== MAIN OBSIDIAN SHELL ====================
  const mainNav: Array<{ id: SectionId; label: string; icon: string; count?: number }> = [
    { id: 'home', label: 'الرئيسية', icon: 'home' },
    { id: 'chat', label: 'المحادثات', icon: 'chat', count: messages.length || undefined },
    { id: 'approvals', label: 'الموافقات', icon: 'check', count: pendingApprovals.length || undefined },
  ];

  const settingsNav: Array<{ id: SectionId; label: string; icon: string; count?: number }> = [
    { id: 'models', label: 'النماذج', icon: 'cpu', count: configuredModels.length || undefined },
    { id: 'permissions', label: 'القيود والصلاحيات', icon: 'sliders' },
    { id: 'preferences', label: 'التفضيلات والذاكرة', icon: 'bookmark', count: memories.length || undefined },
    { id: 'security', label: 'الأمان والخصوصية', icon: 'shield', count: devices.filter((d) => !d.revoked_at).length || undefined },
  ];

  return (
    <div className="h-full flex p-3 gap-3 overflow-hidden" style={{ background: 'var(--s-bg)' }}>
      {/* RIGHT SIDEBAR (RTL — matches Pinterest references) */}
      <aside className="w-64 shrink-0 flex flex-col py-3 px-2.5 select-none">
        {/* Brand Header */}
        <div className="flex items-center justify-between px-2.5 mb-4">
          <div className="flex items-center gap-2.5">
            <div className="w-8 h-8 rounded-xl flex items-center justify-center font-semibold text-sm" style={{ background: 'var(--s-surface)', border: '1px solid var(--s-border)' }}>
              س
            </div>
            <span className="font-semibold text-[15px]">سند</span>
          </div>
          <button
            onClick={() => setSection('chat')}
            title="محادثة جديدة"
            className="w-8 h-8 rounded-full flex items-center justify-center s-row"
            style={{ color: 'var(--s-secondary)' }}
          >
            <Icon name="plus" />
          </button>
        </div>

        {/* Search Input */}
        <div className="relative mb-5 px-1">
          <span className="absolute right-3.5 top-1/2 -translate-y-1/2" style={{ color: 'var(--s-muted)' }}>
            <Icon name="search" />
          </span>
          <input
            value={sidebarSearch}
            onChange={(e) => setSidebarSearch(e.target.value)}
            placeholder="بحث..."
            className="w-full pr-9 pl-3 py-2 text-sm s-input"
          />
        </div>

        {/* Main Navigation */}
        <nav className="space-y-1">
          {mainNav.map((item) => (
            <button
              key={item.id}
              data-active={section === item.id}
              onClick={() => setSection(item.id)}
              className="w-full flex items-center justify-between px-3.5 py-2.5 text-sm s-nav-item"
            >
              <span className="flex items-center gap-3">
                <Icon name={item.icon} />
                <span>{item.label}</span>
              </span>
              {item.count ? (
                <span className="text-xs px-2 py-0.5 rounded-full" style={{ background: 'var(--s-surface)', color: 'var(--s-secondary)' }}>
                  {item.count}
                </span>
              ) : null}
            </button>
          ))}
        </nav>

        {/* Settings Group */}
        <div className="mt-6 mb-2 px-3.5 text-xs font-medium" style={{ color: 'var(--s-muted)' }}>
          الإعدادات
        </div>
        <nav className="space-y-1">
          {settingsNav.map((item) => (
            <button
              key={item.id}
              data-active={section === item.id}
              onClick={() => setSection(item.id)}
              className="w-full flex items-center justify-between px-3.5 py-2.5 text-sm s-nav-item"
            >
              <span className="flex items-center gap-3">
                <Icon name={item.icon} />
                <span>{item.label}</span>
              </span>
              {item.count ? (
                <span className="text-xs" style={{ color: 'var(--s-muted)' }}>
                  {item.count}
                </span>
              ) : null}
            </button>
          ))}
        </nav>

        {/* Quiet Bottom Server Indicator */}
        <div className="mt-auto pt-4 px-2">
          <div className="flex items-center justify-between px-3.5 py-2.5 rounded-2xl" style={{ background: 'var(--s-surface)', border: '1px solid var(--s-border)' }}>
            <span className="flex items-center gap-2 text-xs" style={{ color: 'var(--s-secondary)' }}>
              <span className="w-2 h-2 rounded-full" style={{ background: killActive ? 'var(--s-danger)' : 'var(--s-success)' }} />
              {killActive ? 'متوقف' : 'يعمل'}
            </span>
            <span className="text-xs font-mono" style={{ color: 'var(--s-muted)' }}>v2.0</span>
          </div>
        </div>
      </aside>

      {/* INSET ROUNDED MAIN CANVAS */}
      <main className="flex-1 s-canvas flex flex-col overflow-hidden">
        {/* ==================== HOME ==================== */}
        {section === 'home' && (
          <div className="flex-1 overflow-y-auto p-8">
            <div className="max-w-3xl mx-auto space-y-8">
              <div className="flex items-center justify-between">
                <div>
                  <h1 className="text-2xl font-semibold">الرئيسية</h1>
                  <p className="text-sm mt-0.5" style={{ color: 'var(--s-secondary)' }}>نظرة سريعة على النماذج والموافقات والمحادثات</p>
                </div>
                <button onClick={() => setSection('chat')} className="px-5 py-2.5 text-sm s-btn-primary">
                  محادثة جديدة
                </button>
              </div>

              {/* Models Status List (clean rows like Pinterest ref 3 & 4) */}
              <div className="s-card p-5 space-y-3">
                <div className="flex items-center justify-between px-2">
                  <h2 className="text-sm font-semibold">النماذج المضافة</h2>
                  <button onClick={() => setSection('models')} className="text-xs" style={{ color: 'var(--s-secondary)' }}>إدارة الكل</button>
                </div>
                <div className="space-y-1">
                  {configuredModels.map(({ profile, entry }, idx) => {
                    const key = `${entry.base_url}::${entry.model}`;
                    const st = modelHealth[key];
                    return (
                      <div key={`${key}_${idx}`} className="s-row px-3 py-2.5 flex items-center justify-between gap-3">
                        <div className="flex items-center gap-3 min-w-0">
                          <span
                            className="w-2 h-2 rounded-full shrink-0"
                            style={{
                              background: st?.testing
                                ? 'var(--s-warning)'
                                : st
                                ? st.ok
                                  ? 'var(--s-success)'
                                  : 'var(--s-danger)'
                                : 'var(--s-muted)',
                            }}
                          />
                          <div className="truncate">
                            <span className="text-sm font-medium">{entry.model}</span>
                            <span className="text-xs mr-2" style={{ color: 'var(--s-muted)' }}>{profile}</span>
                          </div>
                        </div>
                        <div className="flex items-center gap-3 shrink-0">
                          {st && !st.testing && (
                            <span className="text-xs" style={{ color: st.ok ? 'var(--s-success)' : 'var(--s-danger)' }}>
                              {st.ok ? `يعمل · ${st.latency_ms}ms` : 'غير متصل'}
                            </span>
                          )}
                          <button onClick={() => testEntry(entry)} className="px-3 py-1 text-xs s-btn-ghost">
                            {st?.testing ? 'جاري الفحص...' : 'فحص'}
                          </button>
                        </div>
                      </div>
                    );
                  })}
                </div>
              </div>

              {/* Pending Approvals */}
              <div className="s-card p-5 space-y-3">
                <div className="flex items-center justify-between px-2">
                  <h2 className="text-sm font-semibold">بانتظار موافقتك ({pendingApprovals.length})</h2>
                  <button onClick={() => setSection('approvals')} className="text-xs" style={{ color: 'var(--s-secondary)' }}>عرض الكل</button>
                </div>
                {pendingApprovals.length === 0 ? (
                  <p className="text-sm px-2 py-3" style={{ color: 'var(--s-muted)' }}>لا توجد طلبات معلّقة حالياً.</p>
                ) : (
                  pendingApprovals.slice(0, 3).map((a) => (
                    <div key={a.id} className="s-row px-3 py-3 flex items-center justify-between gap-3">
                      <div className="min-w-0">
                        <div className="text-sm font-medium truncate">{a.preview.title || a.kind}</div>
                        <div className="text-xs truncate" style={{ color: 'var(--s-secondary)' }}>{a.preview.draft_text}</div>
                      </div>
                      <button onClick={() => setSection('approvals')} className="px-3.5 py-1.5 text-xs s-btn-primary shrink-0">مراجعة</button>
                    </div>
                  ))
                )}
              </div>
            </div>
          </div>
        )}

        {/* ==================== CHAT ==================== */}
        {section === 'chat' && (
          <div className="flex-1 flex flex-col overflow-hidden">
            <div className="flex-1 overflow-y-auto px-6 py-8">
              <div className="max-w-[740px] mx-auto space-y-6">
                {messages.length === 0 ? (
                  <div className="py-24 text-center space-y-2">
                    <h1 className="text-xl font-semibold">بماذا أساعدك اليوم؟</h1>
                    <p className="text-sm" style={{ color: 'var(--s-secondary)' }}>اكتب طلبك بالأسفل وسأبدأ فوراً.</p>
                  </div>
                ) : (
                  messages.map((m) =>
                    m.role === 'user' ? (
                      <div key={m.id} className="flex justify-start">
                        <div className="px-4 py-2.5 rounded-2xl max-w-[82%] whitespace-pre-wrap text-[15px]" style={{ background: 'var(--s-surface)', border: '1px solid var(--s-border)' }}>
                          {m.content}
                        </div>
                      </div>
                    ) : (
                      <div key={m.id} className="whitespace-pre-wrap text-[15px] leading-[1.75] px-1">
                        {m.content}
                      </div>
                    )
                  )
                )}
                {chatBusy && <div className="text-sm px-1" style={{ color: 'var(--s-secondary)' }}>جاري الكتابة...</div>}
              </div>
            </div>

            <div className="p-4">
              <div className="max-w-[740px] mx-auto flex items-end gap-2 p-2 rounded-2xl" style={{ background: 'var(--s-surface)', border: '1px solid var(--s-border)' }}>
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
                  className="flex-1 bg-transparent resize-none border-0 outline-none px-3 py-2 text-[15px]"
                  style={{ color: 'var(--s-text)' }}
                />
                <button disabled={chatBusy || !chatInput.trim()} onClick={sendChat} className="w-10 h-10 flex items-center justify-center s-btn-primary shrink-0" aria-label="إرسال">
                  <Icon name="send" />
                </button>
              </div>
            </div>
          </div>
        )}

        {/* ==================== APPROVALS ==================== */}
        {section === 'approvals' && (
          <div className="flex-1 overflow-y-auto p-8">
            <div className="max-w-3xl mx-auto space-y-5">
              <h1 className="text-2xl font-semibold">الموافقات</h1>
              {approvals.length === 0 ? (
                <p className="text-sm" style={{ color: 'var(--s-muted)' }}>لا توجد طلبات موافقة.</p>
              ) : (
                approvals.map((a) => (
                  <div key={a.id} className="s-card p-5 space-y-4">
                    <div className="flex items-center justify-between gap-3">
                      <div>
                        <div className="text-sm font-semibold">{a.preview.title || a.kind}</div>
                        {a.preview.recipient?.name && (
                          <div className="text-xs mt-0.5" style={{ color: 'var(--s-secondary)' }}>إلى: {a.preview.recipient.name}</div>
                        )}
                      </div>
                      <span className="text-xs px-3 py-1 rounded-full" style={{ background: 'var(--s-canvas)', color: 'var(--s-secondary)' }}>{a.status}</span>
                    </div>
                    <textarea
                      rows={3}
                      value={editDrafts[a.id] ?? a.preview.draft_text ?? ''}
                      onChange={(e) => setEditDrafts((p) => ({ ...p, [a.id]: e.target.value }))}
                      readOnly={a.status !== 'PENDING_APPROVAL'}
                      className="w-full p-3.5 text-sm s-input"
                    />
                    {a.status === 'PENDING_APPROVAL' && (
                      <div className="flex items-center gap-2">
                        <button onClick={() => decideApproval(a, 'APPROVE')} className="px-5 py-2 text-sm s-btn-primary">اعتماد</button>
                        <button onClick={() => decideApproval(a, 'REJECT')} className="px-4 py-2 text-sm s-btn-danger mr-auto">رفض</button>
                      </div>
                    )}
                  </div>
                ))
              )}
            </div>
          </div>
        )}

        {/* ==================== MODELS ==================== */}
        {section === 'models' && (
          <div className="flex-1 overflow-y-auto p-8">
            <div className="max-w-3xl mx-auto space-y-6">
              <div className="flex items-center justify-between">
                <div>
                  <h1 className="text-2xl font-semibold">النماذج</h1>
                  <p className="text-sm mt-0.5" style={{ color: 'var(--s-secondary)' }}>DeepSeek · Claude · Gemini · OpenAI · Ollama</p>
                </div>
                <button onClick={() => setShowAddModel((v) => !v)} className="px-4 py-2 text-sm s-btn-primary">
                  {showAddModel ? 'إغلاق' : 'إضافة نموذج'}
                </button>
              </div>

              {showAddModel && (
                <div className="s-card p-5 space-y-4">
                  <div className="flex flex-wrap gap-2">
                    {PROVIDER_CATALOG.map((p) => (
                      <button
                        key={p.id}
                        onClick={() => {
                          setFormProvider(p.id);
                          setFormBaseUrl(p.base_url);
                          setFormModel(p.model);
                        }}
                        className={`px-3.5 py-1.5 text-xs rounded-full transition-colors ${formProvider === p.id ? 's-btn-primary' : 's-btn-ghost'}`}
                      >
                        {p.name}
                      </button>
                    ))}
                  </div>
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                    <input value={formModel} onChange={(e) => setFormModel(e.target.value)} placeholder="اسم النموذج" dir="ltr" className="px-3.5 py-2.5 text-sm s-input font-mono" />
                    <input value={formBaseUrl} onChange={(e) => setFormBaseUrl(e.target.value)} placeholder="Base URL" dir="ltr" className="px-3.5 py-2.5 text-sm s-input font-mono" />
                    <input type="password" value={formApiKey} onChange={(e) => setFormApiKey(e.target.value)} placeholder="API Key (يحفظ مشفراً)" dir="ltr" className="sm:col-span-2 px-3.5 py-2.5 text-sm s-input font-mono" />
                  </div>
                  <button onClick={addModelToReasoner} className="px-5 py-2 text-sm s-btn-primary">حفظ النموذج</button>
                </div>
              )}

              <div className="s-card p-4 space-y-1">
                {configuredModels.map(({ profile, entry }, idx) => {
                  const key = `${entry.base_url}::${entry.model}`;
                  const st = modelHealth[key];
                  return (
                    <div key={`${key}_${idx}`} className="s-row px-4 py-3 flex items-center justify-between gap-3">
                      <div className="min-w-0">
                        <div className="flex items-center gap-2.5">
                          <span className="w-2 h-2 rounded-full" style={{ background: st ? (st.ok ? 'var(--s-success)' : 'var(--s-danger)') : 'var(--s-muted)' }} />
                          <span className="text-sm font-medium">{entry.model}</span>
                          <span className="text-xs px-2 py-0.5 rounded-full" style={{ background: 'var(--s-canvas)', color: 'var(--s-secondary)' }}>{profile}</span>
                        </div>
                        <div className="text-xs mt-1 font-mono truncate" dir="ltr" style={{ color: 'var(--s-muted)' }}>{entry.base_url}</div>
                      </div>
                      <button onClick={() => testEntry(entry)} className="px-3.5 py-1.5 text-xs s-btn-ghost shrink-0">
                        {st?.testing ? 'جاري الفحص...' : st ? (st.ok ? `يعمل · ${st.latency_ms}ms` : 'إعادة الفحص') : 'فحص الحالة'}
                      </button>
                    </div>
                  );
                })}
              </div>
            </div>
          </div>
        )}

        {/* ==================== PERMISSIONS & CHANNELS ==================== */}
        {section === 'permissions' && (
          <div className="flex-1 overflow-y-auto p-8">
            <div className="max-w-3xl mx-auto space-y-6">
              <h1 className="text-2xl font-semibold">القيود والصلاحيات</h1>

              <div className="s-card p-5 space-y-4">
                <h2 className="text-sm font-semibold">قنوات المراسلة</h2>
                <div className="space-y-3 pt-1">
                  <div className="flex items-center justify-between py-2">
                    <div>
                      <div className="text-sm font-medium">واتساب وSMS (Android RemoteInput)</div>
                      <div className="text-xs" style={{ color: 'var(--s-secondary)' }}>القناة الأساسية — كل رد بموافقتك</div>
                    </div>
                    <span className="text-xs px-3 py-1 rounded-full" style={{ background: 'var(--s-success-bg)', color: 'var(--s-success)' }}>مفعل</span>
                  </div>

                  <div className="pt-3 space-y-2" style={{ borderTop: '1px solid var(--s-border)' }}>
                    <div className="text-sm font-medium">Telegram Business Bot</div>
                    <div className="flex gap-2">
                      <input type="password" value={tgToken} onChange={(e) => setTgToken(e.target.value)} placeholder="Bot Token" dir="ltr" className="flex-1 px-3.5 py-2 text-sm s-input font-mono" />
                      <button onClick={async () => { await apiFetch('/v1/channels/telegram/config', { method: 'POST', body: JSON.stringify({ enabled: true, bot_token: tgToken }) }); setTgToken(''); notify('تم تفعيل تيليجرام'); loadAll(); }} className="px-4 py-2 text-sm s-btn-primary">تفعيل</button>
                    </div>
                  </div>

                  <div className="pt-3 space-y-2" style={{ borderTop: '1px solid var(--s-border)' }}>
                    <div className="text-sm font-medium">WhatsApp Web (اختياري)</div>
                    <p className="text-xs" style={{ color: 'var(--s-warning)' }}>{channels?.whatsapp_web?.warning}</p>
                    <label className="flex items-center gap-2 text-xs" style={{ color: 'var(--s-secondary)' }}>
                      <input type="checkbox" checked={waAck} onChange={(e) => setWaAck(e.target.checked)} />
                      أقرّ بتحذير شروط واتساب واحتمال الحظر
                    </label>
                    <button disabled={!waAck} onClick={async () => { await apiFetch('/v1/channels/whatsapp-web/config', { method: 'POST', body: JSON.stringify({ enabled: true, tos_ban_warning_accepted: true }) }); notify('تم التفعيل'); loadAll(); }} className="px-4 py-1.5 text-xs s-btn-ghost">تفعيل</button>
                  </div>
                </div>
              </div>

              <div className="s-card p-5 space-y-3">
                <h2 className="text-sm font-semibold">المواقع المسموحة لمتصفح سند</h2>
                <textarea
                  rows={3}
                  value={allowlistText}
                  onChange={(e) => setAllowlistText(e.target.value)}
                  placeholder="نطاق واحد في كل سطر (مثال: google.com)"
                  dir="ltr"
                  className="w-full p-3.5 text-sm s-input font-mono"
                />
                <button
                  onClick={async () => {
                    await apiFetch('/v1/browser/allowlist', { method: 'POST', body: JSON.stringify({ domains: allowlistText.split('\n').filter(Boolean) }) });
                    notify('تم حفظ القائمة المسموحة');
                  }}
                  className="px-4 py-2 text-sm s-btn-primary"
                >
                  حفظ القائمة
                </button>
              </div>
            </div>
          </div>
        )}

        {/* ==================== PREFERENCES & MEMORY ==================== */}
        {section === 'preferences' && (
          <div className="flex-1 overflow-y-auto p-8">
            <div className="max-w-3xl mx-auto space-y-6">
              <h1 className="text-2xl font-semibold">التفضيلات والذاكرة</h1>
              <div className="s-card p-5 flex flex-wrap gap-2">
                <select value={newMemCat} onChange={(e) => setNewMemCat(e.target.value as any)} className="px-3.5 py-2 text-sm s-input">
                  <option value="preference">تفضيل</option>
                  <option value="style">أسلوب رد</option>
                  <option value="fact">معلومة</option>
                  <option value="project">مشروع</option>
                </select>
                <input value={newMem} onChange={(e) => setNewMem(e.target.value)} placeholder="أضف تفضيلاً أو معلومة يتذكرها سند..." className="flex-1 px-3.5 py-2 text-sm s-input" />
                <button onClick={async () => { if (!newMem.trim()) return; await apiFetch('/v1/workspace/memories', { method: 'POST', body: JSON.stringify({ category: newMemCat, content: newMem.trim() }) }); setNewMem(''); notify('تم الحفظ'); loadAll(); }} className="px-5 py-2 text-sm s-btn-primary">حفظ</button>
              </div>

              <div className="s-card p-4 space-y-1">
                {memories.length === 0 ? (
                  <p className="text-sm px-2 py-4" style={{ color: 'var(--s-muted)' }}>لا توجد تفضيلات محفوظة بعد.</p>
                ) : (
                  memories.map((m) => (
                    <div key={m.id} className="s-row px-4 py-3 flex items-center justify-between gap-3">
                      <div>
                        <div className="text-sm">{m.content}</div>
                        <div className="text-xs mt-0.5" style={{ color: 'var(--s-muted)' }}>{m.category}</div>
                      </div>
                      <button onClick={async () => { await apiFetch(`/v1/workspace/memories/${m.id}`, { method: 'DELETE' }); loadAll(); }} className="px-3 py-1 text-xs s-btn-danger">حذف</button>
                    </div>
                  ))
                )}
              </div>
            </div>
          </div>
        )}

        {/* ==================== SECURITY & PRIVACY ==================== */}
        {section === 'security' && (
          <div className="flex-1 overflow-y-auto p-8">
            <div className="max-w-3xl mx-auto space-y-6">
              <h1 className="text-2xl font-semibold">الأمان والخصوصية</h1>

              <div className="s-card p-5 flex items-center justify-between gap-4">
                <div>
                  <div className="text-sm font-semibold">الإيقاف الطارئ</div>
                  <div className="text-xs mt-0.5" style={{ color: 'var(--s-secondary)' }}>يوقف الوكيل فوراً ويلغي المهام والموافقات المعلقة</div>
                </div>
                <button
                  onClick={async () => {
                    const next = !killActive;
                    await apiFetch('/v1/security/kill-switch', { method: 'POST', body: JSON.stringify({ active: next }) });
                    setKillActive(next);
                    notify(next ? 'تم الإيقاف الفوري' : 'تمت إعادة التشغيل');
                  }}
                  className={killActive ? 'px-5 py-2 text-sm s-btn-primary' : 'px-5 py-2 text-sm s-btn-danger'}
                >
                  {killActive ? 'إعادة التفعيل' : 'إيقاف فوري'}
                </button>
              </div>

              <div className="s-card p-5 space-y-4">
                <div className="flex items-center justify-between">
                  <h2 className="text-sm font-semibold">الأجهزة المقترنة</h2>
                  <button
                    onClick={async () => {
                      const r = await apiFetch<{ code: string }>('/v1/web/pairing-code', { method: 'POST' });
                      setPairingCode(r.code);
                    }}
                    className="px-4 py-1.5 text-xs s-btn-ghost"
                  >
                    ربط جهاز جديد
                  </button>
                </div>
                {pairingCode && (
                  <div className="p-3.5 rounded-2xl font-mono text-sm text-center" dir="ltr" style={{ background: 'var(--s-canvas)', border: '1px solid var(--s-border)' }}>
                    {pairingCode}
                  </div>
                )}
                <div className="space-y-1">
                  {devices.map((d) => (
                    <div key={d.id} className="s-row px-3.5 py-3 flex items-center justify-between gap-3">
                      <div>
                        <div className="text-sm font-medium">{d.name}</div>
                        <div className="text-xs" style={{ color: 'var(--s-muted)' }}>{d.revoked_at ? 'ملغى' : 'نشط'}</div>
                      </div>
                      {!d.revoked_at && (
                        <button onClick={async () => { await apiFetch(`/v1/security/devices/${d.id}/revoke`, { method: 'POST' }); notify('تم إلغاء الجهاز'); loadAll(); }} className="px-3.5 py-1 text-xs s-btn-danger">إلغاء</button>
                      )}
                    </div>
                  ))}
                </div>
              </div>
            </div>
          </div>
        )}
      </main>

      {toast && (
        <div className="fixed bottom-6 left-1/2 -translate-x-1/2 px-5 py-2.5 text-sm s-btn-primary z-50">
          {toast}
        </div>
      )}
    </div>
  );
}
