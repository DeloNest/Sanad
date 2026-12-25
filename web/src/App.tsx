import { useCallback, useEffect, useRef, useState } from 'react';
import { apiFetch, loginPasskey } from './api';
import ConversationsPanel from './ConversationsPanel';
import EmailHub from './EmailHub';
import JobsHub from './JobsHub';
import { MessageContent } from './MessageContent';
import { DesktopWindowBar, ProviderBrandIcon, ProviderCards } from './ProviderCards';
import { QrBox } from './QrBox';
import { SetupStatus, SetupWizard } from './SetupWizard';

declare global {
  interface Window {
    pywebview?: {
      api?: {
        minimize?: () => void;
        toggle_maximize?: () => Promise<boolean>;
        close?: () => void;
      };
    };
  }
}

type SectionId =
  | 'home'
  | 'chat'
  | 'email'
  | 'jobs'
  | 'approvals'
  | 'tasks'
  | 'files'
  | 'browser'
  | 'models'
  | 'integrations'
  | 'permissions'
  | 'preferences'
  | 'security'
  | 'profile';

interface ChatMsg {
  id: string;
  role: 'user' | 'assistant' | 'system';
  content: string;
  created_at: string;
  error?: boolean;
  retryText?: string;
}

interface ApprovalItem {
  id: string;
  version: number;
  kind: string;
  risk_tier: number;
  args_hash: string;
  status: string;
  expires_at?: string;
  result?: { ok?: boolean; error?: string; detail?: string } | null;
  preview: {
    title?: string;
    draft_text?: string;
    recipient?: { name?: string } | null;
  };
}

interface AgentTaskItem {
  id: string;
  kind: string;
  status: string;
  attempt_count: number;
  error: string | null;
  created_at: string;
}

interface ScheduledJobItem {
  id: string;
  kind: string;
  run_at: string;
  status: string;
  payload: { title?: string; summary_ar?: string; recurrence?: string };
}

interface SkillItem {
  id: string;
  name: string;
  description: string;
  status: string;
  source: string;
}

interface FileItem {
  id: string;
  filename: string;
  mime: string;
  size_bytes: number;
  created_at: string;
  download_url: string;
}

interface UsageSummary {
  today: { tokens_in: number; tokens_out: number; cost_usd: number; calls: number };
}

interface BrowserStatus {
  running: boolean;
  human_control: boolean;
  recording: boolean;
  recorded_steps_count: number;
  allowlist: string[];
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
}

interface IntegrationItem {
  id: string;
  name: string;
  subtitle: string;
  category: string;
  connected: boolean;
  account_hint: string;
  fields: Array<{ key: string; label: string; secret: boolean; placeholder: string }>;
}

interface UpdateCheck {
  current_version: string;
  latest_version?: string;
  update_available: boolean;
  release_url?: string;
  error?: string;
}

const PROVIDER_CATALOG = [
  { id: 'deepseek', name: 'DeepSeek', provider: 'openai_compat', base_url: 'https://api.deepseek.com/v1', models: ['deepseek-v3', 'deepseek-r1'] },
  { id: 'anthropic', name: 'Claude (Anthropic)', provider: 'anthropic', base_url: 'https://api.anthropic.com/v1', models: ['claude-sonnet-4-5', 'claude-haiku-4-5'] },
  { id: 'openai', name: 'OpenAI', provider: 'openai_compat', base_url: 'https://api.openai.com/v1', models: ['gpt-4.1', 'gpt-4.1-mini'] },
  { id: 'gemini', name: 'Gemini (Google)', provider: 'gemini', base_url: 'https://generativelanguage.googleapis.com/v1beta/openai/', models: ['gemini-2.5-pro', 'gemini-2.5-flash'] },
  { id: 'openrouter', name: 'OpenRouter', provider: 'openai_compat', base_url: 'https://openrouter.ai/api/v1', models: ['openrouter/auto'] },
  { id: 'groq', name: 'Groq', provider: 'openai_compat', base_url: 'https://api.groq.com/openai/v1', models: ['llama-3.3-70b-versatile'] },
  { id: 'ollama', name: 'Ollama (محلي)', provider: 'ollama', base_url: 'http://localhost:11434/v1', models: ['qwen2.5:7b', 'llama3.2'] },
];

function Icon({ name, size = 17 }: { name: string; size?: number }) {
  const p = { width: size, height: size, viewBox: '0 0 24 24', fill: 'none', stroke: 'currentColor', strokeWidth: 1.65, strokeLinecap: 'round' as const, strokeLinejoin: 'round' as const };
  switch (name) {
    case 'sidebar':
      return <svg {...p}><rect x="3" y="4" width="18" height="16" rx="3" /><line x1="15" y1="4" x2="15" y2="20" /></svg>;
    case 'home':
      return <svg {...p}><path d="M3 10.5L12 3l9 7.5" /><path d="M5 9.5V20a1 1 0 0 0 1 1h12a1 1 0 0 0 1-1V9.5" /></svg>;
    case 'chat':
      return <svg {...p}><path d="M21 12a8.5 8.5 0 0 1-8.5 8.5c-1.4 0-2.7-.3-3.9-.9L3 21l1.4-5.2A8.5 8.5 0 1 1 21 12z" /></svg>;
    case 'check':
      return <svg {...p}><circle cx="12" cy="12" r="9" /><path d="M8.5 12.5l2.3 2.3 4.7-5.3" /></svg>;
    case 'tasks':
      return <svg {...p}><rect x="3" y="5" width="18" height="16" rx="3" /><path d="M8 3v4M16 3v4M3 10h18" /></svg>;
    case 'files':
      return <svg {...p}><path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V7z" /></svg>;
    case 'browser':
      return <svg {...p}><rect x="3" y="4" width="18" height="16" rx="3" /><line x1="3" y1="9" x2="21" y2="9" /></svg>;
    case 'cpu':
      return <svg {...p}><rect x="6" y="6" width="12" height="12" rx="3" /><path d="M9 2v4M15 2v4M9 18v4M15 18v4M2 9h4M2 15h4M18 9h4M18 15h4" /></svg>;
    case 'plug':
      return <svg {...p}><path d="M12 22v-5" /><path d="M9 8V2M15 8V2" /><path d="M18 8v5a6 6 0 0 1-12 0V8z" /></svg>;
    case 'sliders':
      return <svg {...p}><line x1="4" y1="6" x2="20" y2="6" /><circle cx="9" cy="6" r="2" /><line x1="4" y1="12" x2="20" y2="12" /><circle cx="15" cy="12" r="2" /><line x1="4" y1="18" x2="20" y2="18" /><circle cx="10" cy="18" r="2" /></svg>;
    case 'bookmark':
      return <svg {...p}><path d="M6 4h12a1 1 0 0 1 1 1v16l-7-4-7 4V5a1 1 0 0 1 1-1z" /></svg>;
    case 'shield':
      return <svg {...p}><path d="M12 3l7 3v6c0 4.5-3 7.8-7 9-4-1.2-7-4.5-7-9V6l7-3z" /></svg>;
    case 'search':
      return <svg {...p}><circle cx="11" cy="11" r="7" /><path d="M20 20l-3.5-3.5" /></svg>;
    case 'send':
      return <svg {...p}><path d="M22 2L11 13" /><path d="M22 2l-7 20-4-9-9-4 20-7z" /></svg>;
    case 'mail':
      return <svg {...p}><rect x="3" y="5" width="18" height="14" rx="2" /><path d="M3 7l9 6 9-6" /></svg>;
    case 'globe':
      return <svg {...p}><circle cx="12" cy="12" r="9" /><path d="M3 12h18M12 3a14 14 0 0 1 0 18M12 3a14 14 0 0 0 0 18" /></svg>;
    case 'code':
      return <svg {...p}><polyline points="16 18 22 12 16 6" /><polyline points="8 6 2 12 8 18" /></svg>;
    case 'briefcase':
      return <svg {...p}><rect x="3" y="7" width="18" height="13" rx="2" /><path d="M8 7V5a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2" /></svg>;
    case 'grid':
      return <svg {...p}><rect x="3" y="3" width="7" height="7" rx="1.5" /><rect x="14" y="3" width="7" height="7" rx="1.5" /><rect x="3" y="14" width="7" height="7" rx="1.5" /><rect x="14" y="14" width="7" height="7" rx="1.5" /></svg>;
    case 'user':
      return <svg {...p}><circle cx="12" cy="8" r="4" /><path d="M4 20a8 8 0 0 1 16 0" /></svg>;
    default:
      return <svg {...p}><circle cx="12" cy="12" r="8" /></svg>;
  }
}

function integrationIconName(id: string): string {
  switch (id) {
    case 'google_workspace': return 'globe';
    case 'microsoft_365': return 'grid';
    case 'whatsapp': return 'chat';
    case 'telegram': return 'send';
    case 'email_imap': return 'mail';
    case 'linkedin': return 'briefcase';
    case 'notion': return 'bookmark';
    case 'github': return 'code';
    default: return 'plug';
  }
}

function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

export function App() {
  const [authState, setAuthState] = useState<'checking' | 'setup' | 'login' | 'ready'>('checking');
  const [setupStatus, setSetupStatus] = useState<SetupStatus | null>(null);
  const [loginUser, setLoginUser] = useState('');
  const [loginPass, setLoginPass] = useState('');
  const [webClientSharing, setWebClientSharing] = useState(true);
  const [publicUrl, setPublicUrl] = useState('');
  const [authErr, setAuthErr] = useState('');
  const [section, setSection] = useState<SectionId>('home');
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const [sidebarSearch, setSidebarSearch] = useState('');
  const [toast, setToast] = useState('');
  const [isDesktopApp, setIsDesktopApp] = useState<boolean>(() => Boolean(window.pywebview?.api));

  // Admin profile & management
  const [adminUsername, setAdminUsername] = useState('admin');
  const [adminDisplayName, setAdminDisplayName] = useState('');
  const [adminVersion, setAdminVersion] = useState('2.2.0');
  const [currentPw, setCurrentPw] = useState('');
  const [newPw, setNewPw] = useState('');

  useEffect(() => {
    const onReady = () => setIsDesktopApp(Boolean(window.pywebview?.api));
    window.addEventListener('pywebviewready', onReady);
    if (window.pywebview?.api) setIsDesktopApp(true);
    return () => window.removeEventListener('pywebviewready', onReady);
  }, []);

  // Core data
  const [messages, setMessages] = useState<ChatMsg[]>([]);
  const [chatInput, setChatInput] = useState('');
  const [chatBusy, setChatBusy] = useState(false);
  const [activeConv, setActiveConv] = useState<string | null>(null);
  const [convRefresh, setConvRefresh] = useState(0);
  const [convCount, setConvCount] = useState(0);
  const [convLoading, setConvLoading] = useState(false);
  const [approvals, setApprovals] = useState<ApprovalItem[]>([]);
  const [editDrafts, setEditDrafts] = useState<Record<string, string>>({});
  const [agentTasks, setAgentTasks] = useState<AgentTaskItem[]>([]);
  const [scheduledJobs, setScheduledJobs] = useState<ScheduledJobItem[]>([]);
  const [skills, setSkills] = useState<SkillItem[]>([]);
  const [files, setFiles] = useState<FileItem[]>([]);
  const [usage, setUsage] = useState<UsageSummary | null>(null);
  const [modelsData, setModelsData] = useState<ModelsPayload | null>(null);
  const [modelHealth, setModelHealth] = useState<Record<string, { ok: boolean; latency_ms?: number; testing?: boolean }>>({});
  const [integrations, setIntegrations] = useState<IntegrationItem[]>([]);
  const [activeIntegration, setActiveIntegration] = useState<IntegrationItem | null>(null);
  const [intValues, setIntValues] = useState<Record<string, string>>({});
  const [memories, setMemories] = useState<MemoryItem[]>([]);
  const [newMem, setNewMem] = useState('');
  const [newMemCat, setNewMemCat] = useState<'preference' | 'style' | 'fact' | 'project'>('preference');
  const [editingMemId, setEditingMemId] = useState<string | null>(null);
  const [editingMemText, setEditingMemText] = useState('');
  const [devices, setDevices] = useState<Array<{ id: string; name: string; revoked_at: string | null; last_seen_at: string | null }>>([]);
  const [pairingCode, setPairingCode] = useState<string | null>(null);
  const [killActive, setKillActive] = useState(false);
  const [updateInfo, setUpdateInfo] = useState<UpdateCheck | null>(null);

  // Tasks NL schedule form
  const [jobTitle, setJobTitle] = useState('');
  const [jobScheduleText, setJobScheduleText] = useState('');

  // Browser state
  const [browserStatus, setBrowserStatus] = useState<BrowserStatus>({ running: false, human_control: false, recording: false, recorded_steps_count: 0, allowlist: [] });
  const [browserUrl, setBrowserUrl] = useState('');
  const [browserFrame, setBrowserFrame] = useState<string | null>(null);
  const [browserAudit, setBrowserAudit] = useState<Array<{ id: number; actor: string; action: string; url: string; ts: string }>>([]);
  const [allowlistText, setAllowlistText] = useState('');

  // Add model form
  const [showAddModel, setShowAddModel] = useState(false);
  const [formProfile, setFormProfile] = useState<'reasoner' | 'fast'>('reasoner');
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
      const st = await apiFetch<SetupStatus>('/v1/setup/status');
      setSetupStatus(st);
      setWebClientSharing(st.web_client_sharing);
      setPublicUrl(st.public_url || '');
      if (!st.completed) setAuthState('setup');
      else if (st.authenticated) setAuthState('ready');
      else setAuthState('login');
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
      const [h, a, t, sk, fl, us, m, ints, mems, devs, ks, br, brAudit, prof] = await Promise.all([
        apiFetch<any[]>('/v1/conversations'),
        apiFetch<ApprovalItem[]>('/v1/workspace/approvals'),
        apiFetch<{ agent_tasks: AgentTaskItem[]; scheduled_jobs: ScheduledJobItem[] }>('/v1/workspace/tasks'),
        apiFetch<SkillItem[]>('/v1/workspace/skills'),
        apiFetch<FileItem[]>('/v1/workspace/files'),
        apiFetch<UsageSummary>('/v1/workspace/usage'),
        apiFetch<ModelsPayload>('/v1/web/models'),
        apiFetch<IntegrationItem[]>('/v1/integrations'),
        apiFetch<MemoryItem[]>('/v1/workspace/memories'),
        apiFetch<any[]>('/v1/web/devices'),
        apiFetch<{ active: boolean }>('/v1/security/kill-switch'),
        apiFetch<BrowserStatus>('/v1/browser/status'),
        apiFetch<any[]>('/v1/browser/audit'),
        apiFetch<{ username: string; display_name: string; version: string }>('/v1/admin/profile'),
      ]);
      setConvCount(h.length);
      setApprovals(a);
      setAgentTasks(t.agent_tasks || []);
      setScheduledJobs(t.scheduled_jobs || []);
      setSkills(sk || []);
      setFiles(fl || []);
      setUsage(us);
      setModelsData(m);
      setIntegrations(ints);
      setMemories(mems);
      setDevices(devs);
      setKillActive(ks.active);
      setBrowserStatus(br);
      setAllowlistText((br.allowlist || []).join('\n'));
      setBrowserAudit(brAudit || []);
      setAdminUsername(prof.username || 'admin');
      setAdminDisplayName(prof.display_name || '');
      setAdminVersion(prof.version || '2.2.0');
    } catch (e: any) {
      if (String(e.message || '').includes('401')) setAuthState('login');
    }
  }, [authState]);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  async function handlePasswordLogin() {
    setAuthErr('');
    try {
      await apiFetch('/v1/auth/login', {
        method: 'POST',
        body: JSON.stringify({ username: loginUser.trim(), password: loginPass }),
      });
      setLoginPass('');
      setAuthState('ready');
    } catch (e: any) {
      setAuthErr(e.message || 'بيانات الدخول غير صحيحة');
    }
  }

  async function handlePasskey() {
    setAuthErr('');
    try {
      await loginPasskey();
      setAuthState('ready');
    } catch (e: any) {
      setAuthErr(e.message || 'تعذرت المصادقة');
    }
  }

  async function sendChat(overrideText?: string) {
    const text = (overrideText ?? chatInput).trim();
    if (!text || chatBusy) return;
    if (!overrideText) setChatInput('');
    setChatBusy(true);
    setMessages((prev) => [...prev, { id: `u_${Date.now()}`, role: 'user', content: text, created_at: new Date().toISOString() }]);
    try {
      const resp = await apiFetch<{ reply: string; conversation_id?: string }>('/v1/web/chat', {
        method: 'POST',
        body: JSON.stringify({ message: text, conversation_id: activeConv }),
      });
      if (resp.conversation_id && resp.conversation_id !== activeConv) setActiveConv(resp.conversation_id);
      setConvRefresh((n) => n + 1);
      setMessages((prev) => [...prev, { id: `a_${Date.now()}`, role: 'assistant', content: resp.reply, created_at: new Date().toISOString() }]);
      loadAll();
    } catch (e: any) {
      const errMsg = e.message || 'تعذر الاتصال بالنواة';
      setMessages((prev) => [
        ...prev,
        { id: `e_${Date.now()}`, role: 'system', content: `تعذر إكمال الطلب: ${errMsg}`, created_at: new Date().toISOString(), error: true, retryText: text },
      ]);
    } finally {
      setChatBusy(false);
    }
  }

  async function openConversation(id: string | null) {
    setActiveConv(id);
    if (!id) {
      setMessages([]);
      return;
    }
    setConvLoading(true);
    try {
      const rows = await apiFetch<ChatMsg[]>(`/v1/conversations/${id}/messages`);
      setMessages(rows);
    } catch (e: any) {
      setMessages([{ id: `e_${Date.now()}`, role: 'system', content: `تعذر فتح المحادثة: ${e.message || ''}`, created_at: new Date().toISOString(), error: true }]);
    } finally {
      setConvLoading(false);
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

  async function addModel() {
    if (!modelsData || !formModel.trim() || !formBaseUrl.trim()) return;
    const profiles = structuredClone(modelsData.config.profiles);
    const target = profiles[formProfile] || { chain: [], tools: formProfile === 'reasoner', cloud: formProvider !== 'ollama', enabled: true };
    const presetObj = PROVIDER_CATALOG.find((p) => p.id === formProvider);
    target.chain.push({
      provider: presetObj?.provider || 'openai_compat',
      base_url: formBaseUrl.trim(),
      model: formModel.trim(),
      api_key: formApiKey.trim() || undefined,
      timeout_s: 60,
    });
    profiles[formProfile] = target;
    await apiFetch('/v1/web/models', {
      method: 'POST',
      body: JSON.stringify({ profiles, policy: modelsData.config.policy }),
    });
    setFormApiKey('');
    setShowAddModel(false);
    notify('تمت إضافة النموذج بنجاح');
    loadAll();
  }

  async function removeModel(profileName: string, entryIdx: number) {
    if (!modelsData) return;
    const profiles = structuredClone(modelsData.config.profiles);
    const prof = profiles[profileName];
    if (!prof || prof.chain.length <= 1) {
      notify('يجب إبقاء نموذج واحد على الأقل');
      return;
    }
    prof.chain.splice(entryIdx, 1);
    await apiFetch('/v1/web/models', {
      method: 'POST',
      body: JSON.stringify({ profiles, policy: modelsData.config.policy }),
    });
    notify('تم حذف النموذج');
    loadAll();
  }

  async function savePolicy(patch: Partial<ModelsPayload['config']['policy']>) {
    if (!modelsData) return;
    const nextPolicy = { ...modelsData.config.policy, ...patch };
    await apiFetch('/v1/web/models', {
      method: 'POST',
      body: JSON.stringify({ profiles: modelsData.config.profiles, policy: nextPolicy }),
    });
    notify('تم حفظ السياسة');
    loadAll();
  }

  async function saveIntegration() {
    if (!activeIntegration) return;
    await apiFetch(`/v1/integrations/${activeIntegration.id}/configure`, {
      method: 'POST',
      body: JSON.stringify({ enabled: true, values: intValues }),
    });
    notify(`تم ربط ${activeIntegration.name} بنجاح`);
    setActiveIntegration(null);
    setIntValues({});
    loadAll();
  }

  async function disconnectIntegration(id: string) {
    await apiFetch(`/v1/integrations/${id}`, { method: 'DELETE' });
    notify('تم فصل الإضافة');
    setActiveIntegration(null);
    loadAll();
  }

  async function decideApproval(item: ApprovalItem, decision: 'APPROVE' | 'REJECT') {
    const edited = editDrafts[item.id];
    try {
      await apiFetch(`/v1/workspace/approvals/${item.id}/decide`, {
        method: 'POST',
        body: JSON.stringify({
          version: item.version,
          args_hash: item.args_hash,
          decision,
          edited_text: edited && edited.trim() && edited !== item.preview.draft_text ? edited.trim() : null,
          biometric_ok: item.risk_tier === 3,
        }),
      });
      notify(decision === 'APPROVE' ? 'تم الاعتماد وإرسال الأمر للتنفيذ' : 'تم الرفض');
      loadAll();
    } catch (e: any) {
      notify(e.message || 'تعذر تنفيذ القرار — ربما انتهت صلاحية الطلب');
      loadAll();
    }
  }

  function requestRewriteInChat(item: ApprovalItem, tone: string) {
    const recipient = item.preview.recipient?.name || 'المرسل';
    const currentText = editDrafts[item.id] ?? item.preview.draft_text ?? '';
    setSection('chat');
    setChatInput(`أعد صياغة هذا الرد إلى ${recipient} بأسلوب ${tone}: "${currentText}"`);
  }

  async function refreshBrowserFrame() {
    try {
      const f = await apiFetch<{ running: boolean; image_b64: string | null }>('/v1/browser/frame');
      setBrowserFrame(f.image_b64);
    } catch {
      setBrowserFrame(null);
    }
  }

  const pendingApprovals = approvals.filter((a) => a.status === 'PENDING_APPROVAL');
  const configuredModels: Array<{ profile: string; index: number; entry: ModelEntry }> = [];
  if (modelsData) {
    for (const [pName, pVal] of Object.entries(modelsData.config.profiles)) {
      if (pName === 'stt') continue;
      (pVal.chain || []).forEach((e, idx) => configuredModels.push({ profile: pName, index: idx, entry: e }));
    }
  }
  const connectedIntegrationsCount = integrations.filter((i) => i.connected).length;

  if (authState === 'checking') {
    return (
      <div className="h-full flex items-center justify-center p-6" style={{ background: 'var(--s-bg)' }}>
        <div className="text-sm" style={{ color: 'var(--s-secondary)' }}>جاري التحميل...</div>
      </div>
    );
  }

  if (authState === 'setup' && setupStatus) {
    return (
      <div className="h-full flex flex-col" style={{ background: 'var(--s-bg)' }}>
        {isDesktopApp && <DesktopWindowBar />}
        <div className="flex-1 min-h-0 overflow-hidden">
          <SetupWizard
            initialStatus={setupStatus}
            onFinished={() => {
              setAuthState('ready');
              checkAuth();
            }}
          />
        </div>
      </div>
    );
  }

  if (authState !== 'ready') {
    return (
      <div className="h-full flex flex-col" style={{ background: 'var(--s-bg)' }}>
        {isDesktopApp && <DesktopWindowBar />}
        <div className="flex-1 flex items-center justify-center p-6">
          <div className="s-canvas p-8 max-w-sm w-full space-y-5">
            <div className="space-y-1 text-center">
              <h1 className="text-lg font-semibold">تسجيل الدخول</h1>
              <p className="text-xs" style={{ color: 'var(--s-secondary)' }}>أدخل بيانات المدير أو استخدم مفتاح المرور</p>
            </div>
            {authErr && <div className="text-xs px-3 py-2 rounded-xl" style={{ background: 'var(--s-danger-bg)', color: 'var(--s-danger)' }}>{authErr}</div>}
            <div className="space-y-3">
              <input
                value={loginUser}
                onChange={(e) => setLoginUser(e.target.value)}
                placeholder="اسم المستخدم"
                dir="ltr"
                className="w-full px-3.5 py-2.5 text-sm s-input font-mono"
              />
              <input
                type="password"
                value={loginPass}
                onChange={(e) => setLoginPass(e.target.value)}
                onKeyDown={(e) => { if (e.key === 'Enter') handlePasswordLogin(); }}
                placeholder="كلمة المرور"
                dir="ltr"
                className="w-full px-3.5 py-2.5 text-sm s-input font-mono"
              />
              <button onClick={handlePasswordLogin} className="w-full py-2.5 text-sm s-btn-primary">دخول</button>
            </div>
            {setupStatus?.has_passkeys && (
              <button onClick={handlePasskey} className="w-full py-2.5 text-xs s-btn-ghost">دخول عبر Passkey</button>
            )}
          </div>
        </div>
      </div>
    );
  }

  const mainNav: Array<{ id: SectionId; label: string; icon: string; count?: number }> = [
    { id: 'home', label: 'الرئيسية', icon: 'home' },
    { id: 'chat', label: 'المحادثات', icon: 'chat', count: convCount || undefined },
    { id: 'email', label: 'البريد الموحّد', icon: 'mail' },
    { id: 'jobs', label: 'الوظائف والسيرة', icon: 'briefcase' },
    { id: 'approvals', label: 'الموافقات', icon: 'check', count: pendingApprovals.length || undefined },
    { id: 'tasks', label: 'المهام', icon: 'tasks', count: scheduledJobs.length || undefined },
    { id: 'files', label: 'الملفات', icon: 'files', count: files.length || undefined },
    { id: 'browser', label: 'المتصفح الدائم', icon: 'browser' },
  ];

  const settingsNav: Array<{ id: SectionId; label: string; icon: string; count?: number }> = [
    { id: 'models', label: 'النماذج', icon: 'cpu', count: configuredModels.length || undefined },
    { id: 'integrations', label: 'الإضافات', icon: 'plug', count: connectedIntegrationsCount || undefined },
    { id: 'permissions', label: 'القيود والصلاحيات', icon: 'sliders' },
    { id: 'preferences', label: 'التفضيلات والذاكرة', icon: 'bookmark', count: memories.length || undefined },
    { id: 'security', label: 'الأمان والخصوصية', icon: 'shield' },
    { id: 'profile', label: 'الملف الشخصي والإدارة', icon: 'user' },
  ];

  const q = sidebarSearch.trim().toLowerCase();
  const filterNav = <T extends { label: string }>(items: T[]) =>
    q ? items.filter((i) => i.label.toLowerCase().includes(q)) : items;

  const filteredMainNav = filterNav(mainNav);
  const filteredSettingsNav = filterNav(settingsNav);

  return (
    <div className="h-full flex p-3 gap-3 overflow-hidden" style={{ background: 'var(--s-bg)' }}>
      {/* COLLAPSIBLE RIGHT SIDEBAR — Clean, no brand logo/text, no bottom status pill */}
      <aside
        className={`shrink-0 flex flex-col py-3 px-2 select-none transition-all duration-150 ${
          sidebarCollapsed ? 'w-[68px] items-center' : 'w-64'
        }`}
      >
        {/* Top Row: Search + Collapse Toggle */}
        <div className={`flex items-center gap-2 mb-5 w-full ${sidebarCollapsed ? 'justify-center' : 'px-1'}`}>
          {!sidebarCollapsed && (
            <div className="relative flex-1">
              <span className="absolute right-3 top-1/2 -translate-y-1/2" style={{ color: 'var(--s-muted)' }}>
                <Icon name="search" size={15} />
              </span>
              <input
                value={sidebarSearch}
                onChange={(e) => setSidebarSearch(e.target.value)}
                placeholder="بحث..."
                className="w-full pr-8 pl-3 py-2 text-sm s-input"
              />
            </div>
          )}
          <button
            onClick={() => setSidebarCollapsed((c) => !c)}
            title={sidebarCollapsed ? 'توسيع الشريط الجانبي' : 'تصغير الشريط الجانبي'}
            aria-label={sidebarCollapsed ? 'توسيع الشريط الجانبي' : 'تصغير الشريط الجانبي'}
            className="w-9 h-9 rounded-xl flex items-center justify-center shrink-0 s-row"
            style={{ color: 'var(--s-secondary)', border: '1px solid var(--s-border)', background: 'var(--s-surface)' }}
          >
            <Icon name="sidebar" size={16} />
          </button>
        </div>

        {/* Main Navigation */}
        <nav className="space-y-1 w-full overflow-y-auto flex-1">
          {filteredMainNav.map((item) => (
            <button
              key={item.id}
              title={item.label}
              data-active={section === item.id}
              onClick={() => setSection(item.id)}
              className={`w-full flex items-center s-nav-item ${
                sidebarCollapsed ? 'justify-center p-2.5' : 'justify-between px-3.5 py-2.5 text-sm'
              }`}
            >
              <span className="flex items-center gap-3">
                <Icon name={item.icon} />
                {!sidebarCollapsed && <span>{item.label}</span>}
              </span>
              {!sidebarCollapsed && item.count ? (
                <span className="text-xs px-2 py-0.5 rounded-full" style={{ background: 'var(--s-surface)', color: 'var(--s-secondary)' }}>
                  {item.count}
                </span>
              ) : null}
            </button>
          ))}

          {/* Settings Group */}
          {filteredSettingsNav.length > 0 && (
            <>
              {!sidebarCollapsed ? (
                <div className="mt-6 mb-2 px-3.5 text-xs font-medium" style={{ color: 'var(--s-muted)' }}>الإعدادات</div>
              ) : (
                <div className="my-4 w-7 mx-auto" style={{ borderTop: '1px solid var(--s-border)' }} />
              )}
              <div className="space-y-1">
                {filteredSettingsNav.map((item) => (
                  <button
                    key={item.id}
                    title={item.label}
                    data-active={section === item.id}
                    onClick={() => setSection(item.id)}
                    className={`w-full flex items-center s-nav-item ${
                      sidebarCollapsed ? 'justify-center p-2.5' : 'justify-between px-3.5 py-2.5 text-sm'
                    }`}
                  >
                    <span className="flex items-center gap-3">
                      <Icon name={item.icon} />
                      {!sidebarCollapsed && <span>{item.label}</span>}
                    </span>
                    {!sidebarCollapsed && item.count ? (
                      <span className="text-xs" style={{ color: 'var(--s-muted)' }}>{item.count}</span>
                    ) : null}
                  </button>
                ))}
              </div>
            </>
          )}
        </nav>
      </aside>

      {/* INSET ROUNDED MAIN CANVAS */}
      <main className="flex-1 s-canvas flex flex-col overflow-hidden min-w-0 relative">
        {/* Frameless Windows Desktop In-App Window Controls (Far-left in RTL, Far-right in LTR) */}
        {isDesktopApp && <DesktopWindowBar />}
        {/* HOME */}
        {section === 'home' && (
          <div className="flex-1 overflow-y-auto p-8">
            <div className="max-w-3xl mx-auto space-y-7">
              <div className="flex items-center justify-between">
                <div>
                  <h1 className="text-2xl font-semibold">الرئيسية</h1>
                  <p className="text-sm mt-0.5" style={{ color: 'var(--s-secondary)' }}>النماذج والإضافات والموافقات المعلقة</p>
                </div>
                <button onClick={() => setSection('chat')} className="px-5 py-2.5 text-sm s-btn-primary">محادثة جديدة</button>
              </div>

              {usage && (
                <div className="grid grid-cols-3 gap-3">
                  <div className="s-card p-4">
                    <div className="text-xs" style={{ color: 'var(--s-secondary)' }}>استهلاك اليوم</div>
                    <div className="text-lg font-semibold mt-1 font-mono">{(usage.today.tokens_in + usage.today.tokens_out).toLocaleString()}</div>
                  </div>
                  <div className="s-card p-4">
                    <div className="text-xs" style={{ color: 'var(--s-secondary)' }}>التكلفة التقديرية</div>
                    <div className="text-lg font-semibold mt-1 font-mono" dir="ltr">${usage.today.cost_usd.toFixed(4)}</div>
                  </div>
                  <div className="s-card p-4">
                    <div className="text-xs" style={{ color: 'var(--s-secondary)' }}>الموافقات المعلقة</div>
                    <div className="text-lg font-semibold mt-1 font-mono">{pendingApprovals.length}</div>
                  </div>
                </div>
              )}

              <div className="s-card p-5 space-y-2">
                <div className="flex items-center justify-between px-2 pb-1">
                  <h2 className="text-sm font-semibold">النماذج المضافة</h2>
                  <div className="flex items-center gap-3">
                    <button
                      onClick={() => configuredModels.forEach(({ entry }) => testEntry(entry))}
                      className="text-xs px-2.5 py-1 s-btn-ghost"
                    >
                      فحص الكل
                    </button>
                    <button onClick={() => setSection('models')} className="text-xs" style={{ color: 'var(--s-secondary)' }}>إدارة</button>
                  </div>
                </div>
                {configuredModels.map(({ profile, entry }, idx) => {
                  const key = `${entry.base_url}::${entry.model}`;
                  const st = modelHealth[key];
                  return (
                    <div key={`${key}_${idx}`} className="s-row px-3.5 py-2.5 flex items-center justify-between gap-3">
                      <div className="flex items-center gap-3 min-w-0">
                        <span
                          className="w-2.5 h-2.5 rounded-full shrink-0"
                          title={st ? (st.ok ? 'متصل' : 'غير متصل') : 'لم يُفحص بعد'}
                          style={{ background: st ? (st.ok ? 'var(--s-success)' : 'var(--s-danger)') : 'var(--s-muted)' }}
                        />
                        <span className="text-sm font-medium truncate">{entry.model}</span>
                        <span className="text-xs px-2 py-0.5 rounded-md" style={{ background: 'var(--s-canvas)', color: 'var(--s-muted)' }}>{profile}</span>
                      </div>
                      <button
                        onClick={() => testEntry(entry)}
                        className="px-3 py-1 text-xs s-btn-ghost shrink-0"
                        style={st ? { color: st.ok ? 'var(--s-success)' : 'var(--s-danger)', borderColor: st.ok ? 'var(--s-success)' : 'var(--s-danger)' } : undefined}
                      >
                        {st?.testing ? 'جاري الفحص...' : st ? (st.ok ? `متصل · ${st.latency_ms}ms` : 'غير متصل · أعد الفحص') : 'فحص الاتصال'}
                      </button>
                    </div>
                  );
                })}
              </div>

              <div className="s-card p-5 space-y-2">
                <div className="flex items-center justify-between px-2 pb-1">
                  <h2 className="text-sm font-semibold">الإضافات المربوطة ({connectedIntegrationsCount})</h2>
                  <button onClick={() => setSection('integrations')} className="text-xs" style={{ color: 'var(--s-secondary)' }}>إضافة تطبيق</button>
                </div>
                <div className="flex flex-wrap gap-2 px-2 pt-1">
                  {integrations.slice(0, 6).map((item) => (
                    <button
                      key={item.id}
                      onClick={() => { setActiveIntegration(item); setSection('integrations'); }}
                      className="flex items-center gap-2 px-3.5 py-2 rounded-full text-xs s-btn-ghost"
                    >
                      <span className="w-1.5 h-1.5 rounded-full" style={{ background: item.connected ? 'var(--s-success)' : 'var(--s-muted)' }} />
                      {item.name}
                    </button>
                  ))}
                </div>
              </div>
            </div>
          </div>
        )}

        {/* CHAT */}
        {section === 'chat' && (
          <div className="flex-1 flex overflow-hidden">
          <ConversationsPanel activeId={activeConv} refreshKey={convRefresh} onSelect={openConversation} />
          <div className="flex-1 flex flex-col overflow-hidden">
            <div className="flex-1 overflow-y-auto px-6 py-8">
              <div className="max-w-[740px] mx-auto space-y-6">
                {convLoading ? (
                  <div className="py-24 text-center text-sm" style={{ color: 'var(--s-secondary)' }}>جاري فتح المحادثة…</div>
                ) : messages.length === 0 ? (
                  <div className="py-24 text-center space-y-2">
                    <h1 className="text-xl font-semibold">بماذا أساعدك اليوم؟</h1>
                    <p className="text-sm" style={{ color: 'var(--s-secondary)' }}>اكتب طلبك بالأسفل وسأبدأ فوراً.</p>
                  </div>
                ) : (
                  messages.map((m) =>
                    m.role === 'user' ? (
                      <div key={m.id} className="flex justify-start">
                        <div className="px-4 py-2.5 rounded-2xl max-w-[82%] whitespace-pre-wrap text-[15px] s-card">{m.content}</div>
                      </div>
                    ) : m.error ? (
                      <div key={m.id} className="s-card p-4 flex items-center justify-between gap-3" style={{ borderColor: 'var(--s-danger)' }}>
                        <span className="text-sm" style={{ color: 'var(--s-danger)' }}>{m.content}</span>
                        {m.retryText && (
                          <button onClick={() => sendChat(m.retryText)} className="px-3.5 py-1.5 text-xs s-btn-ghost shrink-0">إعادة المحاولة</button>
                        )}
                      </div>
                    ) : (
                      <div key={m.id} className="px-1">
                        <MessageContent text={m.content} />
                      </div>
                    )
                  )
                )}
                {chatBusy && <div className="text-sm px-1" style={{ color: 'var(--s-secondary)' }}>جاري الكتابة...</div>}
              </div>
            </div>
            <div className="p-4">
              <div className="max-w-[740px] mx-auto flex items-end gap-2 p-2 rounded-2xl s-card">
                <textarea
                  rows={1}
                  value={chatInput}
                  onChange={(e) => setChatInput(e.target.value)}
                  onKeyDown={(e) => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); sendChat(); } }}
                  placeholder="اكتب رسالتك..."
                  className="flex-1 bg-transparent resize-none border-0 outline-none px-3 py-2 text-[15px]"
                  style={{ color: 'var(--s-text)' }}
                />
                <button disabled={chatBusy || !chatInput.trim()} onClick={() => sendChat()} className="w-10 h-10 flex items-center justify-center s-btn-primary shrink-0" aria-label="إرسال">
                  <Icon name="send" />
                </button>
              </div>
            </div>
          </div>
          </div>
        )}

        {/* APPROVALS */}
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
                        {a.preview.recipient?.name && <div className="text-xs mt-0.5" style={{ color: 'var(--s-secondary)' }}>إلى: {a.preview.recipient.name}</div>}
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
                    {a.result?.error && (
                      <div className="text-xs px-3 py-2 rounded-xl" style={{ background: 'var(--s-danger-bg)', color: 'var(--s-danger)' }}>
                        {a.result.error}
                      </div>
                    )}
                    {a.status === 'PENDING_APPROVAL' && (
                      <div className="space-y-3">
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="text-xs" style={{ color: 'var(--s-muted)' }}>إعادة صياغة:</span>
                          <button onClick={() => requestRewriteInChat(a, 'مختصر جداً')} className="px-3 py-1 text-xs s-btn-ghost">مختصر</button>
                          <button onClick={() => requestRewriteInChat(a, 'رسمي ومهني')} className="px-3 py-1 text-xs s-btn-ghost">رسمي</button>
                          <button onClick={() => requestRewriteInChat(a, 'ودي ولطيف')} className="px-3 py-1 text-xs s-btn-ghost">ودي</button>
                        </div>
                        <div className="flex items-center gap-2">
                          <button onClick={() => decideApproval(a, 'APPROVE')} className="px-5 py-2 text-sm s-btn-primary">اعتماد وإرسال</button>
                          <button onClick={() => decideApproval(a, 'REJECT')} className="px-4 py-2 text-sm s-btn-danger mr-auto">رفض</button>
                        </div>
                      </div>
                    )}
                  </div>
                ))
              )}
            </div>
          </div>
        )}

        {/* TASKS, NL SCHEDULER & SKILLS */}
        {section === 'tasks' && (
          <div className="flex-1 overflow-y-auto p-8">
            <div className="max-w-3xl mx-auto space-y-6">
              <h1 className="text-2xl font-semibold">المهام والجدولة</h1>

              {/* Natural Language Schedule */}
              <div className="s-card p-5 space-y-3">
                <h2 className="text-sm font-semibold">جدولة مهمة باللغة الطبيعية</h2>
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                  <input value={jobTitle} onChange={(e) => setJobTitle(e.target.value)} placeholder="عنوان المهمة (مثال: إيجاز الصباح)" className="px-3.5 py-2.5 text-sm s-input" />
                  <input value={jobScheduleText} onChange={(e) => setJobScheduleText(e.target.value)} placeholder="الوقت (مثال: كل يوم الساعة 8 صباحاً)" className="px-3.5 py-2.5 text-sm s-input" />
                </div>
                <button
                  onClick={async () => {
                    if (!jobTitle.trim() || !jobScheduleText.trim()) return;
                    await apiFetch('/v1/workspace/jobs/schedule', {
                      method: 'POST',
                      body: JSON.stringify({ title: jobTitle.trim(), schedule_text: jobScheduleText.trim() }),
                    });
                    setJobTitle('');
                    setJobScheduleText('');
                    notify('تمت جدولة المهمة');
                    loadAll();
                  }}
                  className="px-5 py-2 text-sm s-btn-primary"
                >
                  جدولة
                </button>
              </div>

              {/* Active Queue Tasks */}
              <div className="s-card p-5 space-y-2">
                <h2 className="text-sm font-semibold px-2">طابور المهام</h2>
                {agentTasks.length === 0 ? (
                  <p className="text-xs px-2" style={{ color: 'var(--s-muted)' }}>لا توجد مهام في الطابور.</p>
                ) : (
                  agentTasks.map((t) => (
                    <div key={t.id} className="s-row px-3.5 py-2.5 flex items-center justify-between gap-3">
                      <div className="min-w-0">
                        <div className="text-sm font-medium">{t.kind} <span className="text-xs font-mono" style={{ color: 'var(--s-muted)' }}>({t.status})</span></div>
                        {t.error && <div className="text-xs mt-0.5" style={{ color: 'var(--s-danger)' }}>{t.error}</div>}
                      </div>
                      {(t.status === 'PENDING' || t.status === 'RUNNING') && (
                        <button
                          onClick={async () => {
                            await apiFetch(`/v1/workspace/tasks/${t.id}/cancel`, { method: 'POST' });
                            notify('تم إلغاء المهمة');
                            loadAll();
                          }}
                          className="px-3 py-1 text-xs s-btn-danger shrink-0"
                        >
                          إلغاء
                        </button>
                      )}
                    </div>
                  ))
                )}
              </div>

              {/* Scheduled Jobs */}
              <div className="s-card p-5 space-y-2">
                <h2 className="text-sm font-semibold px-2">المهام المجدولة</h2>
                {scheduledJobs.length === 0 ? (
                  <p className="text-xs px-2" style={{ color: 'var(--s-muted)' }}>لا توجد مهام مجدولة.</p>
                ) : (
                  scheduledJobs.map((j) => (
                    <div key={j.id} className="s-row px-3.5 py-2.5 flex items-center justify-between gap-3">
                      <div>
                        <div className="text-sm font-medium">{j.payload.title || j.kind}</div>
                        <div className="text-xs" style={{ color: 'var(--s-secondary)' }}>{j.payload.summary_ar || j.run_at}</div>
                      </div>
                      <span className="text-xs px-2.5 py-0.5 rounded-full" style={{ background: 'var(--s-canvas)', color: 'var(--s-secondary)' }}>{j.status}</span>
                    </div>
                  ))
                )}
              </div>

              {/* Skill Proposals */}
              {skills.length > 0 && (
                <div className="s-card p-5 space-y-2">
                  <h2 className="text-sm font-semibold px-2">المهارات المقترحة</h2>
                  {skills.map((s) => (
                    <div key={s.id} className="s-row px-3.5 py-3 flex items-center justify-between gap-3">
                      <div>
                        <div className="text-sm font-medium">{s.name}</div>
                        <div className="text-xs" style={{ color: 'var(--s-secondary)' }}>{s.description}</div>
                      </div>
                      {s.status === 'PENDING_APPROVAL' ? (
                        <div className="flex items-center gap-2 shrink-0">
                          <button onClick={async () => { await apiFetch(`/v1/workspace/skills/${s.id}/decide`, { method: 'POST', body: JSON.stringify({ decision: 'APPROVE' }) }); notify('تم اعتماد المهارة'); loadAll(); }} className="px-3.5 py-1 text-xs s-btn-primary">اعتماد</button>
                          <button onClick={async () => { await apiFetch(`/v1/workspace/skills/${s.id}/decide`, { method: 'POST', body: JSON.stringify({ decision: 'REJECT' }) }); notify('تم رفض المهارة'); loadAll(); }} className="px-3 py-1 text-xs s-btn-danger">رفض</button>
                        </div>
                      ) : (
                        <span className="text-xs" style={{ color: 'var(--s-muted)' }}>{s.status}</span>
                      )}
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>
        )}

        {/* FILES */}
        {section === 'files' && (
          <div className="flex-1 overflow-y-auto p-8">
            <div className="max-w-3xl mx-auto space-y-6">
              <h1 className="text-2xl font-semibold">الملفات</h1>
              <div className="s-card p-4 space-y-1">
                {files.length === 0 ? (
                  <p className="text-sm p-3" style={{ color: 'var(--s-muted)' }}>لا توجد ملفات محفوظة حالياً.</p>
                ) : (
                  files.map((f) => (
                    <div key={f.id} className="s-row px-4 py-3 flex items-center justify-between gap-3">
                      <div className="min-w-0">
                        <div className="text-sm font-medium truncate">{f.filename}</div>
                        <div className="text-xs" style={{ color: 'var(--s-muted)' }}>{f.mime} · {formatBytes(f.size_bytes)}</div>
                      </div>
                      <a href={f.download_url} target="_blank" rel="noreferrer" className="px-3.5 py-1.5 text-xs s-btn-ghost shrink-0">تنزيل</a>
                    </div>
                  ))
                )}
              </div>
            </div>
          </div>
        )}

        {/* EMAIL HUB (MULTI-ACCOUNT) */}
        {section === 'email' && (
          <EmailHub
            onNotify={notify}
            onAskSanad={(prompt) => {
              setSection('chat');
              sendChat(prompt);
            }}
          />
        )}

        {/* JOBS & CV HUB */}
        {section === 'jobs' && (
          <JobsHub
            onNotify={notify}
            onAskSanad={(prompt) => {
              setSection('chat');
              sendChat(prompt);
            }}
          />
        )}

        {/* PRIVATE BROWSER */}
        {section === 'browser' && (
          <div className="flex-1 overflow-y-auto p-8">
            <div className="max-w-3xl mx-auto space-y-6">
              <div className="flex items-center justify-between">
                <div>
                  <h1 className="text-2xl font-semibold">المتصفح الدائم المعزول</h1>
                  <p className="text-sm mt-0.5" style={{ color: 'var(--s-secondary)' }}>سجّل الدخول مرة واحدة عبر «استلام التحكم» لتبقى جلسات واتساب ويب وتيليجرام وLinkedIn محفوظة للوكيل.</p>
                </div>
                <div className="flex items-center gap-2">
                  {browserStatus.running && (
                    <button
                      onClick={async () => {
                        const r = await apiFetch<{ ok: boolean }>('/v1/browser/save-state', { method: 'POST' });
                        notify(r.ok ? 'تم حفظ جلسات تسجيل الدخول بنجاح' : 'تعذر حفظ الجلسة');
                      }}
                      className="px-4 py-2 text-xs s-btn-ghost"
                    >
                      حفظ الجلسة
                    </button>
                  )}
                  {browserStatus.running ? (
                    <button onClick={async () => { await apiFetch('/v1/browser/stop', { method: 'POST' }); setBrowserFrame(null); notify('تم إيقاف المتصفح وحفظ الجلسة'); loadAll(); }} className="px-4 py-2 text-xs s-btn-danger">إيقاف</button>
                  ) : (
                    <button onClick={async () => { await apiFetch('/v1/browser/start', { method: 'POST' }); notify('تم تشغيل المتصفح الدائم'); loadAll(); refreshBrowserFrame(); }} className="px-4 py-2 text-xs s-btn-primary">تشغيل المتصفح</button>
                  )}
                </div>
              </div>

              {/* Quick-Connect Services Bar */}
              <div className="flex flex-wrap gap-2">
                {[
                  { label: 'WhatsApp Web', url: 'https://web.whatsapp.com' },
                  { label: 'Telegram Web', url: 'https://web.telegram.org/k/' },
                  { label: 'LinkedIn', url: 'https://www.linkedin.com/jobs/' },
                  { label: 'Gmail', url: 'https://mail.google.com' },
                  { label: 'Outlook', url: 'https://outlook.live.com/mail/' },
                  { label: 'جدارات', url: 'https://jadarat.sa' },
                ].map((qLink) => (
                  <button
                    key={qLink.label}
                    onClick={async () => {
                      setBrowserUrl(qLink.url);
                      try {
                        await apiFetch('/v1/browser/navigate', { method: 'POST', body: JSON.stringify({ url: qLink.url }) });
                        notify(`تم فتح ${qLink.label}`);
                        refreshBrowserFrame();
                        loadAll();
                      } catch (e: any) {
                        notify(e.message || `تعذر فتح ${qLink.label}`);
                      }
                    }}
                    className="px-3.5 py-1.5 text-xs s-btn-ghost"
                  >
                    {qLink.label}
                  </button>
                ))}
              </div>

              <div className="s-card p-5 space-y-4">
                <div className="flex items-center gap-2">
                  <input
                    value={browserUrl}
                    onChange={(e) => setBrowserUrl(e.target.value)}
                    placeholder="https://example.com"
                    dir="ltr"
                    className="flex-1 px-3.5 py-2 text-sm s-input font-mono"
                  />
                  <button
                    onClick={async () => {
                      if (!browserUrl.trim()) return;
                      try {
                        await apiFetch('/v1/browser/navigate', { method: 'POST', body: JSON.stringify({ url: browserUrl.trim() }) });
                        notify('تم الانتقال للرابط');
                        refreshBrowserFrame();
                        loadAll();
                      } catch (e: any) {
                        notify(e.message || 'تعذر فتح الرابط');
                      }
                    }}
                    className="px-4 py-2 text-sm s-btn-primary shrink-0"
                  >
                    انتقال
                  </button>
                </div>

                <div className="flex flex-wrap items-center gap-2">
                  <button
                    onClick={async () => {
                      const next = !browserStatus.human_control;
                      await apiFetch('/v1/browser/takeover', { method: 'POST', body: JSON.stringify({ enabled: next, record_skill: false }) });
                      notify(next ? 'تم استلام التحكم اليدوي' : 'تمت إعادة التحكم للمساعد');
                      loadAll();
                    }}
                    className={browserStatus.human_control ? 'px-4 py-1.5 text-xs s-btn-primary' : 'px-4 py-1.5 text-xs s-btn-ghost'}
                  >
                    {browserStatus.human_control ? 'إنهاء استلام التحكم' : 'استلام التحكم (QR / تسجيل دخول)'}
                  </button>
                  <button onClick={refreshBrowserFrame} className="px-4 py-1.5 text-xs s-btn-ghost">تحديث العرض</button>
                </div>

                {browserFrame ? (
                  <img src={`data:image/png;base64,${browserFrame}`} alt="بث المتصفح" className="w-full rounded-xl border" style={{ borderColor: 'var(--s-border)' }} />
                ) : (
                  <div className="h-48 rounded-xl flex items-center justify-center text-xs" style={{ background: 'var(--s-canvas)', color: 'var(--s-muted)', border: '1px solid var(--s-border)' }}>
                    {browserStatus.running ? 'اضغط "تحديث العرض" لعرض الصفحة الحالية' : 'شغّل المتصفح المعزول للبدء'}
                  </div>
                )}
              </div>

              {browserAudit.length > 0 && (
                <div className="s-card p-5 space-y-2">
                  <h2 className="text-sm font-semibold px-2">سجل خطوات المتصفح</h2>
                  {browserAudit.slice(0, 10).map((b) => (
                    <div key={b.id} className="s-row px-3.5 py-2 flex items-center justify-between text-xs">
                      <span className="truncate font-mono" dir="ltr">{b.action} · {b.url}</span>
                      <span style={{ color: 'var(--s-muted)' }}>{b.actor}</span>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>
        )}

        {/* MODELS */}
        {section === 'models' && (
          <div className="flex-1 overflow-y-auto p-8">
            <div className="max-w-3xl mx-auto space-y-6">
              <div className="flex items-center justify-between">
                <div>
                  <h1 className="text-2xl font-semibold">النماذج</h1>
                  <p className="text-sm mt-0.5" style={{ color: 'var(--s-secondary)' }}>DeepSeek · Claude · OpenAI · Gemini · OpenRouter · Groq · Ollama</p>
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
                          setFormModel(p.models[0]);
                        }}
                        className={`px-3.5 py-2 text-xs flex items-center gap-2 ${formProvider === p.id ? 's-btn-primary' : 's-btn-ghost'}`}
                      >
                        <ProviderBrandIcon id={p.id} size={15} />
                        <span>{p.name}</span>
                      </button>
                    ))}
                  </div>
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                    <select value={formProfile} onChange={(e) => setFormProfile(e.target.value as 'reasoner' | 'fast')} className="px-3.5 py-2.5 text-sm s-input">
                      <option value="reasoner">نموذج المهام الرئيسي (Reasoner)</option>
                      <option value="fast">النموذج السريع (Fast)</option>
                    </select>
                    <input value={formModel} onChange={(e) => setFormModel(e.target.value)} placeholder="معرف النموذج (مثل deepseek-chat)" dir="ltr" className="px-3.5 py-2.5 text-sm s-input font-mono" />
                    <input value={formBaseUrl} onChange={(e) => setFormBaseUrl(e.target.value)} placeholder="Base URL" dir="ltr" className="sm:col-span-2 px-3.5 py-2.5 text-sm s-input font-mono" />
                    <input type="password" value={formApiKey} onChange={(e) => setFormApiKey(e.target.value)} placeholder="API Key (يحفظ مشفراً)" dir="ltr" className="sm:col-span-2 px-3.5 py-2.5 text-sm s-input font-mono" />
                  </div>
                  <button onClick={addModel} className="px-5 py-2 text-sm s-btn-primary">حفظ النموذج</button>
                </div>
              )}

              <ProviderCards
                models={configuredModels}
                health={modelHealth}
                onTest={(entry) => testEntry(entry as any)}
                onRemove={removeModel}
              />
            </div>
          </div>
        )}

        {/* INTEGRATIONS (الإضافات) */}
        {section === 'integrations' && (
          <div className="flex-1 overflow-y-auto p-8">
            <div className="max-w-3xl mx-auto space-y-6">
              <div>
                <h1 className="text-2xl font-semibold">الإضافات</h1>
                <p className="text-sm mt-0.5" style={{ color: 'var(--s-secondary)' }}>اربط التطبيقات والمنصات التي تريد المساعد الوصول لها بضوابطك</p>
              </div>

              <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                {integrations.map((item) => (
                  <div key={item.id} className="s-card p-5 flex flex-col justify-between gap-4">
                    <div className="flex items-start justify-between gap-3">
                      <div className="flex items-start gap-3">
                        <div className="w-10 h-10 rounded-2xl flex items-center justify-center shrink-0" style={{ background: 'var(--s-canvas)', border: '1px solid var(--s-border)' }}>
                          <Icon name={integrationIconName(item.id)} size={19} />
                        </div>
                        <div>
                          <div className="text-sm font-semibold">{item.name}</div>
                          <div className="text-xs mt-0.5" style={{ color: 'var(--s-secondary)' }}>{item.subtitle}</div>
                          {item.account_hint && (
                            <div className="text-xs mt-1 font-mono" style={{ color: 'var(--s-muted)' }}>{item.account_hint}</div>
                          )}
                        </div>
                      </div>
                    </div>
                    <div className="flex items-center justify-between pt-2" style={{ borderTop: '1px solid var(--s-border)' }}>
                      <span className="flex items-center gap-1.5 text-xs" style={{ color: item.connected ? 'var(--s-success)' : 'var(--s-muted)' }}>
                        <span className="w-2 h-2 rounded-full" style={{ background: item.connected ? 'var(--s-success)' : 'var(--s-muted)' }} />
                        {item.connected ? 'مربوط' : 'غير مربوط'}
                      </span>
                      <button
                        onClick={() => { setActiveIntegration(item); setIntValues({}); }}
                        className={item.connected ? 'px-4 py-1.5 text-xs s-btn-ghost' : 'px-4 py-1.5 text-xs s-btn-primary'}
                      >
                        {item.connected ? 'إعداد' : 'إضافة'}
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          </div>
        )}

        {/* PERMISSIONS */}
        {section === 'permissions' && (
          <div className="flex-1 overflow-y-auto p-8">
            <div className="max-w-3xl mx-auto space-y-6">
              <h1 className="text-2xl font-semibold">القيود والصلاحيات</h1>

              {modelsData && (
                <div className="s-card p-5 space-y-4">
                  <h2 className="text-sm font-semibold">سياسات الخصوصية والتكلفة</h2>
                  <label className="flex items-center justify-between gap-3 text-sm cursor-pointer">
                    <span>السماح بالنماذج السحابية للبيانات الحساسة</span>
                    <input
                      type="checkbox"
                      checked={modelsData.config.policy.allow_cloud_for_sensitive}
                      onChange={(e) => savePolicy({ allow_cloud_for_sensitive: e.target.checked })}
                    />
                  </label>
                  <label className="flex items-center justify-between gap-3 text-sm cursor-pointer">
                    <span>منع النماذج المجانية (التي قد تدرّب على بياناتك)</span>
                    <input
                      type="checkbox"
                      checked={modelsData.config.policy.forbid_free_tier}
                      onChange={(e) => savePolicy({ forbid_free_tier: e.target.checked })}
                    />
                  </label>
                </div>
              )}

              <div className="s-card p-5 space-y-3">
                <h2 className="text-sm font-semibold">المواقع المسموحة للمتصفح</h2>
                <textarea rows={4} value={allowlistText} onChange={(e) => setAllowlistText(e.target.value)} placeholder="نطاق واحد في كل سطر (مثال: google.com)" dir="ltr" className="w-full p-3.5 text-sm s-input font-mono" />
                <button
                  onClick={async () => {
                    await apiFetch('/v1/browser/allowlist', { method: 'POST', body: JSON.stringify({ domains: allowlistText.split('\n').filter(Boolean) }) });
                    notify('تم حفظ القائمة المسموحة');
                  }}
                  className="px-5 py-2 text-sm s-btn-primary"
                >
                  حفظ القائمة
                </button>
              </div>
            </div>
          </div>
        )}

        {/* PREFERENCES & MEMORY */}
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
                <input value={newMem} onChange={(e) => setNewMem(e.target.value)} placeholder="أضف تفضيلاً أو معلومة..." className="flex-1 px-3.5 py-2 text-sm s-input" />
                <button onClick={async () => { if (!newMem.trim()) return; await apiFetch('/v1/workspace/memories', { method: 'POST', body: JSON.stringify({ category: newMemCat, content: newMem.trim() }) }); setNewMem(''); notify('تم الحفظ'); loadAll(); }} className="px-5 py-2 text-sm s-btn-primary">حفظ</button>
              </div>
              <div className="s-card p-4 space-y-1">
                {memories.map((m) => (
                  <div key={m.id} className="s-row px-4 py-3 flex items-center justify-between gap-3">
                    {editingMemId === m.id ? (
                      <div className="flex-1 flex items-center gap-2">
                        <input value={editingMemText} onChange={(e) => setEditingMemText(e.target.value)} className="flex-1 px-3 py-1.5 text-sm s-input" />
                        <button
                          onClick={async () => {
                            await apiFetch(`/v1/workspace/memories/${m.id}`, { method: 'PUT', body: JSON.stringify({ content: editingMemText }) });
                            setEditingMemId(null);
                            notify('تم التحديث');
                            loadAll();
                          }}
                          className="px-3 py-1 text-xs s-btn-primary"
                        >
                          حفظ
                        </button>
                        <button onClick={() => setEditingMemId(null)} className="px-3 py-1 text-xs s-btn-ghost">إلغاء</button>
                      </div>
                    ) : (
                      <>
                        <div>
                          <div className="text-sm">{m.content}</div>
                          <div className="text-xs mt-0.5" style={{ color: 'var(--s-muted)' }}>{m.category}</div>
                        </div>
                        <div className="flex items-center gap-2 shrink-0">
                          <button onClick={() => { setEditingMemId(m.id); setEditingMemText(m.content); }} className="px-3 py-1 text-xs s-btn-ghost">تعديل</button>
                          <button onClick={async () => { await apiFetch(`/v1/workspace/memories/${m.id}`, { method: 'DELETE' }); loadAll(); }} className="px-3 py-1 text-xs s-btn-danger">حذف</button>
                        </div>
                      </>
                    )}
                  </div>
                ))}
              </div>
            </div>
          </div>
        )}

        {/* SECURITY */}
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
                  <button onClick={async () => { const r = await apiFetch<{ code: string }>('/v1/web/pairing-code', { method: 'POST' }); setPairingCode(r.code); }} className="px-4 py-1.5 text-xs s-btn-ghost">ربط جهاز جديد</button>
                </div>
                {pairingCode && (
                  <QrBox
                    serverUrl={(
                      publicUrl.trim() ||
                      (!/^https?:\/\/(localhost|127\.0\.0\.1)(:\d+)?$/i.test(window.location.origin)
                        ? window.location.origin
                        : setupStatus?.lan_url) ||
                      window.location.origin
                    ).replace(/\/$/, '')}
                    code={pairingCode}
                  />
                )}
                <div className="space-y-1">
                  {devices.map((d) => (
                    <div key={d.id} className="s-row px-3.5 py-3 flex items-center justify-between gap-3">
                      <div>
                        <div className="text-sm font-medium">{d.name}</div>
                        <div className="text-xs" style={{ color: 'var(--s-muted)' }}>{d.revoked_at ? 'ملغى' : 'نشط'}</div>
                      </div>
                      {!d.revoked_at && <button onClick={async () => { await apiFetch(`/v1/security/devices/${d.id}/revoke`, { method: 'POST' }); notify('تم إلغاء الجهاز'); loadAll(); }} className="px-3.5 py-1 text-xs s-btn-danger">إلغاء</button>}
                    </div>
                  ))}
                </div>
              </div>

              <div className="s-card p-5 space-y-4">
                <label className="flex items-center justify-between gap-3 text-sm cursor-pointer">
                  <div>
                    <div className="font-semibold">مشاركة نسخة Client عبر المتصفح</div>
                    <div className="text-xs mt-0.5" style={{ color: 'var(--s-secondary)' }}>إتاحة الوصول لواجهة الويب من أجهزتك عبر الشبكة أو رابط خارجي</div>
                  </div>
                  <input
                    type="checkbox"
                    checked={webClientSharing}
                    onChange={(e) => setWebClientSharing(e.target.checked)}
                  />
                </label>
                <div className="flex items-center gap-2">
                  <input
                    value={publicUrl}
                    onChange={(e) => setPublicUrl(e.target.value)}
                    placeholder="رابط الوصول الخارجي (اختياري)"
                    dir="ltr"
                    className="flex-1 px-3.5 py-2 text-xs s-input font-mono"
                  />
                  <button
                    onClick={async () => {
                      await apiFetch('/v1/setup/preferences', {
                        method: 'POST',
                        body: JSON.stringify({
                          language: setupStatus?.language || 'ar',
                          web_client_sharing: webClientSharing,
                          public_url: publicUrl.trim(),
                        }),
                      });
                      notify('تم حفظ إعدادات المشاركة');
                    }}
                    className="px-4 py-2 text-xs s-btn-primary shrink-0"
                  >
                    حفظ
                  </button>
                </div>
              </div>

              <div className="s-card p-5 flex items-center justify-between gap-4">
                <div>
                  <div className="text-sm font-semibold">التحديثات</div>
                  <div className="text-xs mt-0.5" style={{ color: 'var(--s-secondary)' }}>
                    {updateInfo
                      ? updateInfo.update_available
                        ? `يتوفر إصدار جديد: v${updateInfo.latest_version}`
                        : `النظام محدّث (v${updateInfo.current_version})`
                      : 'التحقق من توفر تحديثات جديدة'}
                  </div>
                </div>
                <button
                  onClick={async () => {
                    const info = await apiFetch<UpdateCheck>('/v1/system/update-check');
                    setUpdateInfo(info);
                    notify(info.update_available ? `يتوفر إصدار v${info.latest_version}` : 'النظام على أحدث إصدار');
                  }}
                  className="px-4 py-2 text-xs s-btn-ghost"
                >
                  فحص التحديثات
                </button>
              </div>
            </div>
          </div>
        )}
        {/* PROFILE & ADMIN */}
        {section === 'profile' && (
          <div className="flex-1 overflow-y-auto p-8">
            <div className="max-w-3xl mx-auto space-y-6">
              <div className="flex items-center justify-between">
                <div>
                  <h1 className="text-2xl font-semibold">الملف الشخصي والإدارة</h1>
                  <p className="text-sm mt-0.5" style={{ color: 'var(--s-secondary)' }}>إدارة حساب المدير وكلمة المرور وتحديثات الخادم</p>
                </div>
                <button
                  onClick={async () => {
                    await apiFetch('/v1/auth/logout', { method: 'POST' });
                    setAuthState('login');
                  }}
                  className="px-4 py-2 text-xs s-btn-danger"
                >
                  تسجيل الخروج
                </button>
              </div>

              {/* Admin Profile */}
              <div className="s-card p-5 space-y-4">
                <h2 className="text-sm font-semibold">بيانات المدير</h2>
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                  <div className="space-y-1">
                    <label className="block text-xs" style={{ color: 'var(--s-secondary)' }}>الاسم الظاهر</label>
                    <input
                      value={adminDisplayName}
                      onChange={(e) => setAdminDisplayName(e.target.value)}
                      placeholder="اسمك الشخصي"
                      className="w-full px-3.5 py-2.5 text-sm s-input"
                    />
                  </div>
                  <div className="space-y-1">
                    <label className="block text-xs" style={{ color: 'var(--s-secondary)' }}>اسم المستخدم</label>
                    <input
                      value={adminUsername}
                      onChange={(e) => setAdminUsername(e.target.value)}
                      dir="ltr"
                      className="w-full px-3.5 py-2.5 text-sm s-input font-mono"
                    />
                  </div>
                </div>
                <button
                  onClick={async () => {
                    await apiFetch('/v1/admin/profile', {
                      method: 'PUT',
                      body: JSON.stringify({ display_name: adminDisplayName, username: adminUsername }),
                    });
                    notify('تم تحديث بيانات الملف الشخصي');
                  }}
                  className="px-5 py-2 text-sm s-btn-primary"
                >
                  حفظ التغييرات
                </button>
              </div>

              {/* Change Password */}
              <div className="s-card p-5 space-y-4">
                <h2 className="text-sm font-semibold">تغيير كلمة المرور</h2>
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                  <input
                    type="password"
                    value={currentPw}
                    onChange={(e) => setCurrentPw(e.target.value)}
                    placeholder="كلمة المرور الحالية"
                    dir="ltr"
                    className="px-3.5 py-2.5 text-sm s-input font-mono"
                  />
                  <input
                    type="password"
                    value={newPw}
                    onChange={(e) => setNewPw(e.target.value)}
                    placeholder="كلمة المرور الجديدة (8 أحرف فأكثر)"
                    dir="ltr"
                    className="px-3.5 py-2.5 text-sm s-input font-mono"
                  />
                </div>
                <button
                  onClick={async () => {
                    if (newPw.length < 8) {
                      notify('كلمة المرور الجديدة يجب أن تكون 8 أحرف على الأقل');
                      return;
                    }
                    try {
                      await apiFetch('/v1/admin/password', {
                        method: 'POST',
                        body: JSON.stringify({ current_password: currentPw, new_password: newPw }),
                      });
                      setCurrentPw('');
                      setNewPw('');
                      notify('تم تغيير كلمة المرور بنجاح');
                    } catch (e: any) {
                      notify(e.message || 'تعذر تغيير كلمة المرور');
                    }
                  }}
                  className="px-5 py-2 text-sm s-btn-primary"
                >
                  تحديث كلمة المرور
                </button>
              </div>

              {/* System, Windows Direct Update & Docker Updates */}
              <div className="s-card p-5 space-y-4">
                <div className="flex items-center justify-between gap-3">
                  <div>
                    <div className="text-sm font-semibold">إصدار النظام والتحديثات</div>
                    <div className="text-xs mt-0.5 font-mono" dir="ltr" style={{ color: 'var(--s-secondary)' }}>
                      v{adminVersion} · DeloNest/Sanad
                    </div>
                  </div>
                  <div className="flex items-center gap-2">
                    <button
                      onClick={async () => {
                        try {
                          const info = await apiFetch<any>('/v1/system/update-check');
                          setUpdateInfo(info);
                          notify(info.update_available ? `يتوفر تحديث جديد v${info.latest_version}` : 'النظام على أحدث إصدار');
                        } catch (e: any) {
                          notify(e.message || 'تعذر فحص التحديثات');
                        }
                      }}
                      className="px-4 py-2 text-xs s-btn-ghost"
                    >
                      فحص التحديثات
                    </button>
                  </div>
                </div>

                {updateInfo?.update_available && (
                  <div className="p-4 rounded-xl flex items-center justify-between gap-3" style={{ background: 'var(--s-canvas)', border: '1px solid var(--s-ok)' }}>
                    <div className="space-y-1">
                      <div className="text-sm font-semibold" style={{ color: 'var(--s-ok)' }}>
                        يتوفر إصدار جديد: v{updateInfo.latest_version}
                      </div>
                      <div className="text-xs" style={{ color: 'var(--s-secondary)' }}>
                        {(updateInfo as any).can_direct_update
                          ? 'يمكنك التحديث مباشرة الآن دون الحاجة لتحميل يدوي.'
                          : 'يمكنك التحديث عبر سحب أحدث صورة Docker أو من صفحة الإصدارات.'}
                      </div>
                    </div>
                    {(updateInfo as any).can_direct_update ? (
                      <button
                        onClick={async () => {
                          notify('جاري تنزيل التحديث وتجهيز التثبيت التلقائي...');
                          try {
                            const res = await apiFetch<{ message?: string }>(
                              `/v1/system/update-windows?variant=${isDesktopApp ? 'desktop' : 'server'}`,
                              { method: 'POST' }
                            );
                            notify(res.message || 'بدأ التثبيت التلقائي للتحديث');
                          } catch (e: any) {
                            notify(e.message || 'فشل التحديث المباشر');
                          }
                        }}
                        className="px-4 py-2 text-xs s-btn-primary shrink-0"
                      >
                        تحديث الآن
                      </button>
                    ) : (
                      <a href={updateInfo.release_url} target="_blank" rel="noreferrer" className="px-4 py-2 text-xs s-btn-primary shrink-0">
                        عرض الإصدار
                      </a>
                    )}
                  </div>
                )}

                {!((updateInfo as any)?.can_direct_update) && (
                  <div className="p-3 rounded-xl text-xs font-mono" dir="ltr" style={{ background: 'var(--s-canvas)', border: '1px solid var(--s-border)', color: 'var(--s-secondary)' }}>
                    docker compose pull && docker compose up -d
                  </div>
                )}
              </div>
            </div>
          </div>
        )}
      </main>

      {/* INTEGRATION CONFIGURATION MODAL */}
      {activeIntegration && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4" style={{ background: 'rgba(0,0,0,0.65)' }}>
          <div className="s-canvas p-6 max-w-md w-full space-y-5">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-3">
                <div className="w-9 h-9 rounded-xl flex items-center justify-center s-card">
                  <Icon name={integrationIconName(activeIntegration.id)} size={18} />
                </div>
                <div>
                  <h3 className="text-base font-semibold">{activeIntegration.name}</h3>
                  <p className="text-xs" style={{ color: 'var(--s-secondary)' }}>{activeIntegration.subtitle}</p>
                </div>
              </div>
              <button onClick={() => setActiveIntegration(null)} className="text-xs px-2.5 py-1 s-btn-ghost">إغلاق</button>
            </div>

            <div className="space-y-3">
              {activeIntegration.fields.map((f) => (
                <div key={f.key} className="space-y-1">
                  <label className="block text-xs" style={{ color: 'var(--s-secondary)' }}>{f.label}</label>
                  <input
                    type={f.secret ? 'password' : 'text'}
                    dir="ltr"
                    value={intValues[f.key] || ''}
                    onChange={(e) => setIntValues((p) => ({ ...p, [f.key]: e.target.value }))}
                    placeholder={f.placeholder}
                    className="w-full px-3.5 py-2.5 text-sm s-input font-mono"
                  />
                </div>
              ))}
            </div>

            <div className="flex items-center justify-between pt-2">
              {activeIntegration.connected ? (
                <button onClick={() => disconnectIntegration(activeIntegration.id)} className="px-4 py-2 text-xs s-btn-danger">فصل الحساب</button>
              ) : <span />}
              <button onClick={saveIntegration} className="px-5 py-2 text-sm s-btn-primary">حفظ وربط</button>
            </div>
          </div>
        </div>
      )}

      {toast && (
        <div className="fixed bottom-6 left-1/2 -translate-x-1/2 px-5 py-2.5 text-sm s-btn-primary z-50">
          {toast}
        </div>
      )}
    </div>
  );
}
