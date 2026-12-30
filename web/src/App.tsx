import { useCallback, useEffect, useRef, useState } from 'react';
import { Button } from '@/components/ui/button';
import { Badge } from '@/components/ui/badge';
import { Separator } from '@/components/ui/separator';
import { Spinner } from '@/components/ui/spinner';
import { Switch } from '@/components/ui/switch';
import {
  ArrowUp,
  Blocks,
  Bookmark,
  BriefcaseBusiness,
  CheckCircle2,
  CirclePlus,
  Code2,
  Cpu,
  Download,
  FolderKanban,
  FolderOpen,
  Globe,
  Home,
  LayoutGrid,
  Lock,
  LogOut,
  Mail,
  Menu,
  MessageCircleMore,
  Mic,
  Moon,
  PanelRight,
  Paperclip,
  Plus,
  RefreshCw,
  Search,
  Send,
  Settings,
  Shield,
  ShieldCheck,
  SlidersHorizontal,
  Square,
  Sun,
  User,
  UserCog,
  Volume2,
  WifiOff,
  X,
} from 'lucide-react';
import { apiFetch, loginPasskey } from './api';
import { ArtifactDrawer, type ArtifactPayload } from './components/ArtifactDrawer';
import { CommandPalette, type CommandItem } from './components/CommandPalette';
import { KnowledgePanel } from './components/KnowledgePanel';
import { ModelProviderPicker } from './components/ModelProviderPicker';
import { SearchEnginesCard } from './components/SearchEnginesCard';
import { SoulMdCard } from './components/SoulMdCard';
import { useTheme, type BackdropPreset, type GlassStyle } from './hooks/useTheme';
import ConversationsPanel from './ConversationsPanel';
import EmailHub from './EmailHub';
import JobsHub from './JobsHub';
import { MessageContent } from './MessageContent';
import { DesktopWindowBar, ProviderBrandIcon, ProviderCards } from './ProviderCards';
import { ProvidersCatalogPanel } from './ProvidersCatalogPanel';
import RoutinesAndSkillsPanel from './RoutinesAndSkillsPanel';
import ServicesHub from './ServicesHub';
import { SystemDoctorPanel } from './SystemDoctorPanel';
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
  | 'tasks'
  | 'files'
  | 'browser'
  | 'models'
  | 'search'
  | 'advanced_email'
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
  model?: string;
  tokensIn?: number;
  tokensOut?: number;
  costEst?: number;
  latencyMs?: number;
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

function Icon({ name, size = 18 }: { name: string; size?: number }) {
  const sw = 1.85;
  switch (name) {
    case 'sidebar':
      return <PanelRight size={size} strokeWidth={sw} />;
    case 'home':
      return <Home size={size} strokeWidth={sw} />;
    case 'chat':
      return <MessageCircleMore size={size} strokeWidth={sw} />;
    case 'check':
      return <CheckCircle2 size={size} strokeWidth={sw} />;
    case 'tasks':
      return <FolderKanban size={size} strokeWidth={sw} />;
    case 'files':
      return <FolderOpen size={size} strokeWidth={sw} />;
    case 'browser':
      return <Globe size={size} strokeWidth={sw} />;
    case 'cpu':
      return <Cpu size={size} strokeWidth={sw} />;
    case 'plug':
      return <Blocks size={size} strokeWidth={sw} />;
    case 'sliders':
      return <Settings size={size} strokeWidth={sw} />;
    case 'bookmark':
      return <Bookmark size={size} strokeWidth={sw} />;
    case 'shield':
      return <Shield size={size} strokeWidth={sw} />;
    case 'search':
      return <Search size={size} strokeWidth={sw} />;
    case 'send':
      return <Send size={size} strokeWidth={sw} />;
    case 'mail':
      return <Mail size={size} strokeWidth={sw} />;
    case 'globe':
      return <Globe size={size} strokeWidth={sw} />;
    case 'code':
      return <Code2 size={size} strokeWidth={sw} />;
    case 'briefcase':
      return <BriefcaseBusiness size={size} strokeWidth={sw} />;
    case 'grid':
      return <LayoutGrid size={size} strokeWidth={sw} />;
    case 'user':
      return <User size={size} strokeWidth={sw} />;
    default:
      return <LayoutGrid size={size} strokeWidth={sw} />;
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
  const [section, setSection] = useState<SectionId>('chat');
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [hostOffline, setHostOffline] = useState(false);
  const {
    theme,
    toggleTheme,
    glassStyle,
    setGlassStyle,
    backdrop,
    setBackdrop,
    glassBlur,
    setGlassBlur,
    fontPref,
    setFontPref,
    densityPref,
    setDensityPref,
  } = useTheme();
  const [cmdkOpen, setCmdkOpen] = useState(false);
  const [activeArtifact, setActiveArtifact] = useState<ArtifactPayload | null>(null);
  const [speakingMsgId, setSpeakingMsgId] = useState<string | null>(null);
  const [filesSubTab, setFilesSubTab] = useState<'files' | 'knowledge'>('files');
  const [toast, setToast] = useState('');

  const toggleSpeak = useCallback((msgId: string, text: string) => {
    if (typeof window === 'undefined' || !('speechSynthesis' in window)) return;
    window.speechSynthesis.cancel();
    if (speakingMsgId === msgId) {
      setSpeakingMsgId(null);
      return;
    }
    const clean = text.replace(/[#*`_~>\[\]()]/g, ' ').replace(/\s+/g, ' ').trim();
    if (!clean) return;
    const utter = new SpeechSynthesisUtterance(clean.slice(0, 1200));
    utter.lang = /[\u0600-\u06FF]/.test(clean) ? 'ar-SA' : 'en-US';
    utter.onend = () => setSpeakingMsgId(null);
    utter.onerror = () => setSpeakingMsgId(null);
    setSpeakingMsgId(msgId);
    window.speechSynthesis.speak(utter);
  }, [speakingMsgId]);

  useEffect(() => {
    return () => {
      if (typeof window !== 'undefined' && 'speechSynthesis' in window) {
        window.speechSynthesis.cancel();
      }
    };
  }, []);
  const [isDesktopApp, setIsDesktopApp] = useState<boolean>(() => Boolean(window.pywebview?.api));

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault();
        setCmdkOpen((open) => !open);
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, []);

  useEffect(() => {
    const onOffline = () => setHostOffline(true);
    const onOnline = () => {
      setHostOffline(false);
    };
    window.addEventListener('offline', onOffline);
    window.addEventListener('online', onOnline);
    return () => {
      window.removeEventListener('offline', onOffline);
      window.removeEventListener('online', onOnline);
    };
  }, []);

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
  const [chatStage, setChatStage] = useState<string>('');
  const [chatAttachment, setChatAttachment] = useState<{ file_id: string; filename: string; extracted_text?: string } | null>(null);
  const [uploadingChatFile, setUploadingChatFile] = useState(false);
  const [recordingVoice, setRecordingVoice] = useState(false);
  const [transcribingVoice, setTranscribingVoice] = useState(false);
  const mediaRecorderRef = useRef<MediaRecorder | null>(null);
  const voiceChunksRef = useRef<Blob[]>([]);
  const [fetchedModels, setFetchedModels] = useState<string[]>([]);
  const [fetchingModels, setFetchingModels] = useState(false);
  const [approvingId, setApprovingId] = useState<string | null>(null);
  const [connectedServices, setConnectedServices] = useState<Set<string>>(new Set());
  const chatEndRef = useRef<HTMLDivElement | null>(null);
  const chatFileRef = useRef<HTMLInputElement | null>(null);
  const chatAbortRef = useRef<AbortController | null>(null);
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
  const [modelHealth, setModelHealth] = useState<Record<string, { ok: boolean; latency_ms?: number; testing?: boolean; error?: string }>>({});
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
      setHostOffline(false);
      setSetupStatus(st);
      setWebClientSharing(st.web_client_sharing);
      setPublicUrl(st.public_url || '');
      if (!st.completed) setAuthState('setup');
      else if (st.authenticated) setAuthState('ready');
      else setAuthState('login');
    } catch {
      setHostOffline(true);
      setAuthState('login');
    }
  }, []);

  useEffect(() => {
    checkAuth();
  }, [checkAuth]);

  const loadAll = useCallback(async () => {
    if (authState !== 'ready') return;
    try {
      const [h, a, t, sk, fl, us, m, ints, mems, devs, ks, br, brAudit, prof, brServices] = await Promise.all([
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
        apiFetch<Array<{ id: string; connected?: boolean }>>('/v1/browser/services').catch(() => []),
      ]);
      setConnectedServices(new Set((brServices || []).filter((s) => s.connected).map((s) => s.id)));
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
      setHostOffline(false);
      setAdminUsername(prof.username || 'admin');
      setAdminDisplayName(prof.display_name || '');
      setAdminVersion(prof.version || '2.2.0');
    } catch (e: any) {
      if (String(e.message || '').includes('401')) setAuthState('login');
      else setHostOffline(true);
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

  async function uploadChatAttachment(file: File) {
    setUploadingChatFile(true);
    try {
      const fd = new FormData();
      fd.append('file', file);
      const res = await fetch('/v1/files/upload', { method: 'POST', credentials: 'include', body: fd });
      if (!res.ok) throw new Error(`فشل رفع الملف (${res.status})`);
      const meta = await res.json();
      setChatAttachment({
        file_id: meta.file_id || meta.id,
        filename: meta.filename || file.name,
        extracted_text: meta.extracted_text || '',
      });
      notify(`تم إرفاق ${file.name}`);
    } catch (e: any) {
      notify(e.message || 'فشل رفع المرفق');
    } finally {
      setUploadingChatFile(false);
    }
  }

  async function fetchAvailableModels() {
    if (!formBaseUrl.trim()) return;
    setFetchingModels(true);
    try {
      const res = await apiFetch<{ models?: string[] }>('/v1/web/models/fetch', {
        method: 'POST',
        body: JSON.stringify({ base_url: formBaseUrl.trim(), api_key: formApiKey.trim() || undefined }),
      });
      const list = res.models || [];
      setFetchedModels(list);
      if (list.length > 0) {
        setFormModel(list[0]);
        notify(`تم جلب ${list.length} نموذج متاح`);
      } else {
        notify('لم يُرجع المزود قائمة نماذج');
      }
    } catch (e: any) {
      notify(e.message || 'تعذر جلب النماذج');
    } finally {
      setFetchingModels(false);
    }
  }

  function stopChat() {
    if (chatAbortRef.current) {
      chatAbortRef.current.abort();
      chatAbortRef.current = null;
    }
  }

  async function toggleVoiceRecording() {
    if (recordingVoice) {
      mediaRecorderRef.current?.stop();
      setRecordingVoice(false);
      return;
    }
    if (!navigator.mediaDevices?.getUserMedia) {
      notify('المتصفح لا يدعم التسجيل الصوتي أو يلزم فتح سند عبر HTTPS/localhost');
      return;
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const rec = new MediaRecorder(stream);
      voiceChunksRef.current = [];
      rec.ondataavailable = (ev) => {
        if (ev.data.size > 0) voiceChunksRef.current.push(ev.data);
      };
      rec.onstop = async () => {
        stream.getTracks().forEach((t) => t.stop());
        const blob = new Blob(voiceChunksRef.current, { type: rec.mimeType || 'audio/webm' });
        if (blob.size < 200) return;
        setTranscribingVoice(true);
        try {
          const fd = new FormData();
          fd.append('file', blob, 'voice.webm');
          const res = await fetch('/v1/audio/transcribe', {
            method: 'POST',
            body: fd,
            credentials: 'same-origin',
          });
          const data = await res.json();
          if (!res.ok) throw new Error(data?.detail || `HTTP ${res.status}`);
          const txt = String(data.text || '').trim();
          if (txt) {
            setChatInput((prev) => (prev.trim() ? `${prev.trim()} ${txt}` : txt));
          } else {
            notify('لم يتم التقاط كلام واضح');
          }
        } catch (e: any) {
          notify(e.message || 'تعذر تحويل الصوت إلى نص');
        } finally {
          setTranscribingVoice(false);
        }
      };
      mediaRecorderRef.current = rec;
      rec.start();
      setRecordingVoice(true);
    } catch (e: any) {
      notify(e.message || 'تعذر الوصول إلى الميكروفون');
    }
  }

  async function sendChat(overrideText?: string) {
    const text = (overrideText ?? chatInput).trim();
    const att = overrideText ? null : chatAttachment;
    if ((!text && !att) || chatBusy) return;
    if (!overrideText) {
      setChatInput('');
      setChatAttachment(null);
    }
    const displayUser = att ? (text ? `${text}\n[مرفق: ${att.filename}]` : `[مرفق: ${att.filename}]`) : text;
    const streamMsgId = `a_${Date.now()}`;
    const ctrl = new AbortController();
    chatAbortRef.current = ctrl;
    setChatBusy(true);
    setChatStage('جاري التفكير...');
    setMessages((prev) => [
      ...prev,
      { id: `u_${Date.now()}`, role: 'user', content: displayUser, created_at: new Date().toISOString() },
      { id: streamMsgId, role: 'assistant', content: '', created_at: new Date().toISOString() },
    ]);

    try {
      const res = await fetch('/v1/web/chat/stream', {
        method: 'POST',
        credentials: 'include',
        headers: { 'Content-Type': 'application/json' },
        signal: ctrl.signal,
        body: JSON.stringify({
          message: text,
          conversation_id: activeConv,
          attachments: att ? [att] : [],
        }),
      });
      if (!res.ok || !res.body) {
        const errBody = await res.text().catch(() => '');
        throw new Error(errBody || `HTTP ${res.status}`);
      }

      const reader = res.body.getReader();
      const decoder = new TextDecoder('utf-8');
      let buffer = '';
      let accumulated = '';
      let finalConvId = activeConv;

      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });
        const chunks = buffer.split('\n\n');
        buffer = chunks.pop() || '';
        for (const chunk of chunks) {
          const line = chunk.trim();
          if (!line.startsWith('data:')) continue;
          try {
            const ev = JSON.parse(line.slice(5).trim());
            if (ev.type === 'stage' && ev.label) {
              setChatStage(ev.label);
            } else if (ev.type === 'delta' && ev.text) {
              setChatStage('');
              accumulated += ev.text;
              const snap = accumulated;
              setMessages((prev) => prev.map((m) => (m.id === streamMsgId ? { ...m, content: snap } : m)));
            } else if (ev.type === 'done') {
              if (ev.conversation_id) finalConvId = ev.conversation_id;
              const finalReply = ev.reply || accumulated;
              setMessages((prev) =>
                prev.map((m) =>
                  m.id === streamMsgId
                    ? {
                        ...m,
                        content: finalReply,
                        model: ev.model || undefined,
                        tokensIn: typeof ev.tokens_in === 'number' ? ev.tokens_in : undefined,
                        tokensOut: typeof ev.tokens_out === 'number' ? ev.tokens_out : undefined,
                        costEst: typeof ev.cost_est === 'number' ? ev.cost_est : undefined,
                        latencyMs: typeof ev.latency_ms === 'number' ? ev.latency_ms : undefined,
                      }
                    : m
                )
              );
            } else if (ev.type === 'error') {
              throw new Error(ev.message || 'تعذر إكمال الطلب');
            }
          } catch (parseErr: any) {
            if (parseErr?.message && !String(parseErr.message).includes('JSON')) throw parseErr;
          }
        }
      }

      if (finalConvId && finalConvId !== activeConv) setActiveConv(finalConvId);
      setConvRefresh((n) => n + 1);
      await loadAll();
    } catch (e: any) {
      if (e?.name === 'AbortError') {
        setMessages((prev) =>
          prev
            .map((m) => (m.id === streamMsgId ? { ...m, content: m.content ? `${m.content}\n\n*(تم إيقاف الرد)*` : '' } : m))
            .filter((m) => !(m.id === streamMsgId && !m.content))
        );
        notify('تم إيقاف الرد');
      } else {
        const errMsg = e.message || 'تعذر الاتصال بالنواة';
        setMessages((prev) => [
          ...prev.filter((m) => !(m.id === streamMsgId && !m.content)),
          { id: `e_${Date.now()}`, role: 'system', content: `تعذر إكمال الطلب: ${errMsg}`, created_at: new Date().toISOString(), error: true, retryText: text },
        ]);
      }
    } finally {
      if (chatAbortRef.current === ctrl) chatAbortRef.current = null;
      setChatBusy(false);
      setChatStage('');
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
      const r = await apiFetch<{ ok: boolean; latency_ms?: number; error?: string }>('/v1/web/models/test', {
        method: 'POST',
        body: JSON.stringify({ base_url: entry.base_url, model: entry.model, api_key: entry.api_key || undefined }),
      });
      setModelHealth((p) => ({ ...p, [key]: { ok: r.ok, latency_ms: r.latency_ms, error: r.error, testing: false } }));
      notify(r.ok ? `${entry.model}: متصل بنجاح (${r.latency_ms}ms)` : `${entry.model}: ${r.error || 'فشل الاتصال'}`);
    } catch (e: any) {
      const msg = e?.message || 'فشل الاتصال';
      setModelHealth((p) => ({ ...p, [key]: { ok: false, error: msg, testing: false } }));
      notify(`${entry.model}: ${msg}`);
    }
  }

  async function addModel(override?: {
    provider?: string;
    base_url?: string;
    model?: string;
    profile?: 'reasoner' | 'fast';
  }) {
    if (!modelsData) return;
    const targetModel = (override?.model ?? formModel).trim();
    const targetUrl = (override?.base_url ?? formBaseUrl).trim();
    const targetProfile = override?.profile ?? formProfile;
    if (!targetModel || !targetUrl) return;

    const profiles = structuredClone(modelsData.config.profiles);
    const presetObj = PROVIDER_CATALOG.find((p) => p.id === formProvider);
    const resolvedProvider =
      override?.provider ||
      (targetUrl.startsWith('cli://')
        ? `cli_${targetUrl.slice(6)}`
        : targetUrl.includes('api.anthropic.com')
          ? 'anthropic'
          : targetUrl.includes('11434')
            ? 'ollama'
            : presetObj?.provider || 'openai_compat');
    const isLocal =
      resolvedProvider === 'ollama' ||
      resolvedProvider.startsWith('cli_') ||
      targetUrl.includes('127.0.0.1') ||
      targetUrl.includes('localhost');
    const target = profiles[targetProfile] || {
      chain: [],
      tools: targetProfile === 'reasoner',
      cloud: !isLocal,
      enabled: true,
    };
    const cleanUrl = targetUrl.replace(/\/$/, '');
    target.chain = target.chain.filter((e) => !(e.base_url.replace(/\/$/, '') === cleanUrl && e.model === targetModel));
    target.chain.unshift({
      provider: resolvedProvider,
      base_url: cleanUrl,
      model: targetModel,
      api_key: override ? undefined : formApiKey.trim() || undefined,
      timeout_s: resolvedProvider.startsWith('cli_') ? 120 : 60,
    });
    profiles[targetProfile] = target;
    await apiFetch('/v1/web/models', {
      method: 'POST',
      body: JSON.stringify({ profiles, policy: modelsData.config.policy }),
    });
    setFormApiKey('');
    setShowAddModel(false);
    notify(`تم حفظ وتفعيل ${targetModel} بنجاح`);
    loadAll();
  }

  async function removeModel(profileName: string, entryIdx: number) {
    if (!modelsData) return;
    const profiles = structuredClone(modelsData.config.profiles);
    const prof = profiles[profileName];
    if (!prof) return;
    const totalModels = Object.values(profiles).reduce((acc, p) => acc + (p.chain?.length || 0), 0);
    if (totalModels <= 1) {
      notify('يجب إبقاء نموذج واحد على الأقل في النظام');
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

  const lastMsgLen = messages.length > 0 ? messages[messages.length - 1].content.length : 0;
  useEffect(() => {
    if (section === 'chat') {
      chatEndRef.current?.scrollIntoView({ behavior: 'smooth', block: 'end' });
    }
  }, [messages.length, lastMsgLen, chatBusy, chatStage, approvals.length, section]);

  async function decideApproval(item: ApprovalItem, decision: 'APPROVE' | 'REJECT') {
    const edited = editDrafts[item.id];
    setApprovingId(item.id);
    try {
      const res = await apiFetch<{ status: string; result?: { ok?: boolean; error?: string; to?: string } }>(
        `/v1/workspace/approvals/${item.id}/decide`,
        {
          method: 'POST',
          body: JSON.stringify({
            version: item.version,
            args_hash: item.args_hash,
            decision,
            edited_text: edited && edited.trim() && edited !== item.preview.draft_text ? edited.trim() : null,
            biometric_ok: item.risk_tier === 3,
          }),
        }
      );
      if (decision === 'REJECT') {
        notify('تم رفض الإجراء');
      } else if (res.status === 'EXECUTED' || res.result?.ok) {
        const msg = res.result?.to
          ? `تم إرسال البريد بنجاح إلى ${res.result.to}`
          : 'تم اعتماد وتنفيذ الإجراء بنجاح';
        notify(msg);
        setMessages((prev) => [
          ...prev,
          { id: `ok_${Date.now()}`, role: 'assistant', content: msg, created_at: new Date().toISOString() },
        ]);
      } else if (res.status === 'FAILED') {
        const err = res.result?.error || 'تعذر تنفيذ الإجراء';
        notify(`فشل التنفيذ: ${err}`);
        setMessages((prev) => [
          ...prev,
          { id: `err_${Date.now()}`, role: 'system', content: `فشل التنفيذ: ${err}`, created_at: new Date().toISOString(), error: true },
        ]);
      } else {
        notify('تم الاعتماد وجاري التنفيذ...');
      }
      await loadAll();
    } catch (e: any) {
      notify(e.message || 'تعذر تنفيذ القرار — ربما انتهت صلاحية الطلب');
      loadAll();
    } finally {
      setApprovingId(null);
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
      <div className="h-full flex items-center justify-center p-6 relative overflow-hidden">
        <div className="sanad-ambient-stage" aria-hidden="true" />
        <div className="text-sm relative z-10" style={{ color: 'var(--s-secondary)' }}>جاري التحميل...</div>
      </div>
    );
  }

  if (authState === 'setup' && setupStatus) {
    return (
      <div className="h-full flex flex-col relative overflow-hidden">
        <div className="sanad-ambient-stage" aria-hidden="true" />
        <div className="relative z-10">{isDesktopApp && <DesktopWindowBar />}</div>
        <div className="flex-1 min-h-0 overflow-hidden relative z-10">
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
      <div className="h-full flex flex-col relative overflow-hidden">
        <div className="sanad-ambient-stage" aria-hidden="true" />
        <div className="relative z-10">{isDesktopApp && <DesktopWindowBar />}</div>
        <div className="flex-1 flex items-center justify-center p-6 relative z-10">
          <div className="s-inset-panel rounded-[26px] p-7 max-w-sm w-full space-y-5">
            <div className="space-y-1.5 text-center">
              <div className="inline-flex items-center justify-center w-10 h-10 rounded-2xl s-btn-primary text-base font-extrabold mb-1">س</div>
              <h1 className="text-lg font-extrabold">تسجيل الدخول</h1>
              <p className="text-xs" style={{ color: 'var(--s-secondary)' }}>أدخل بيانات المدير أو استخدم مفتاح المرور</p>
            </div>
            {authErr && <div className="text-xs px-3 py-2 rounded-xl text-center" style={{ background: 'var(--s-danger-bg)', color: 'var(--s-danger)' }}>{authErr}</div>}
            <div className="space-y-3">
              <input
                value={loginUser}
                onChange={(e) => setLoginUser(e.target.value)}
                placeholder="اسم المستخدم"
                className="w-full px-4 py-2.5 text-sm s-input text-center"
              />
              <input
                type="password"
                value={loginPass}
                onChange={(e) => setLoginPass(e.target.value)}
                onKeyDown={(e) => { if (e.key === 'Enter') handlePasswordLogin(); }}
                placeholder="كلمة المرور"
                className="w-full px-4 py-2.5 text-sm s-input text-center"
              />
              <button onClick={handlePasswordLogin} className="w-full py-2.5 text-sm s-btn-primary cursor-pointer">دخول</button>
            </div>
            {setupStatus?.has_passkeys && (
              <button onClick={handlePasskey} className="w-full py-2.5 text-xs s-btn-ghost cursor-pointer">دخول عبر Passkey</button>
            )}
          </div>
        </div>
      </div>
    );
  }

  const isWorkSection = section === 'tasks' || section === 'files';
  const isSettingsSection =
    section === 'models' ||
    section === 'browser' ||
    section === 'search' ||
    section === 'advanced_email' ||
    section === 'preferences' ||
    section === 'permissions' ||
    section === 'security' ||
    section === 'profile';

  const mainNav: Array<{ id: SectionId; label: string; icon: string; count?: number; active: boolean }> = [
    { id: 'chat', label: 'المحادثة', icon: 'chat', count: pendingApprovals.length || convCount || undefined, active: section === 'chat' || section === 'home' },
    { id: 'integrations', label: 'التطبيقات والربط', icon: 'plug', active: section === 'integrations' || section === 'email' },
    { id: 'tasks', label: 'المهام والملفات', icon: 'tasks', count: scheduledJobs.length || undefined, active: isWorkSection },
    { id: 'jobs', label: 'الوظائف والسيرة', icon: 'briefcase', active: section === 'jobs' },
    { id: 'models', label: 'الإعدادات', icon: 'sliders', active: isSettingsSection },
  ];

  const filteredMainNav = mainNav;
  const activeNavLabel = mainNav.find((n) => n.active)?.label || 'سند';
  const adminInitials = (adminDisplayName || adminUsername || 'SN').trim().slice(0, 2).toUpperCase();

  const renderSidebarBody = (isMobileDrawer: boolean) => (
    <>
      {/* Signature Zen "Quick Create" Primary CTA (matches screenshot 100%) */}
      <div className={`flex items-center gap-1.5 mb-4 w-full ${!isMobileDrawer && sidebarCollapsed ? 'justify-center' : ''}`}>
        {(isMobileDrawer || !sidebarCollapsed) ? (
          <Button
            size="sm"
            onClick={() => {
              setSection('chat');
              openConversation(null);
              setMobileMenuOpen(false);
            }}
            className="flex-1 min-w-0 justify-start gap-2.5 h-9 rounded-lg text-[13.5px] font-semibold shadow-2xs"
          >
            <CirclePlus data-icon="inline-start" />
            <span>محادثة جديدة</span>
          </Button>
        ) : (
          <button
            type="button"
            onClick={() => {
              setSection('chat');
              openConversation(null);
            }}
            title="محادثة جديدة"
            aria-label="محادثة جديدة"
            className="size-10 rounded-[14px] s-btn-primary flex items-center justify-center cursor-pointer"
          >
            <Plus size={19} strokeWidth={2.2} />
          </button>
        )}
        {isMobileDrawer && (
          <button
            type="button"
            onClick={() => setMobileMenuOpen(false)}
            aria-label="إغلاق القائمة"
            className="size-9 rounded-lg flex items-center justify-center shrink-0 s-row"
            style={{ color: 'var(--s-secondary)' }}
          >
            <X size={16} />
          </button>
        )}
      </div>

      {/* Clean 5-Item Navigation */}
      {(isMobileDrawer || !sidebarCollapsed) && (
        <button
          type="button"
          onClick={() => {
            setCmdkOpen(true);
            setMobileMenuOpen(false);
          }}
          className="mb-2.5 w-full flex items-center justify-between gap-2 px-2.5 py-1.5 rounded-lg border border-border/80 bg-card/70 text-[12.5px] text-muted-foreground hover:bg-secondary/70 hover:text-foreground transition-colors"
        >
          <span className="flex items-center gap-2">
            <Search size={13.5} />
            <span>أمر سريع...</span>
          </span>
          <kbd className="font-mono text-[10px] rounded border border-border bg-secondary px-1.5 py-0.5">
            Ctrl+K
          </kbd>
        </button>
      )}
      <nav
        className={!isMobileDrawer && sidebarCollapsed ? 'flex flex-col items-center gap-1.5 w-full shrink-0' : 'space-y-1 w-full shrink-0'}
        aria-label="التنقل الرئيسي"
      >
        {filteredMainNav.map((item) =>
          !isMobileDrawer && sidebarCollapsed ? (
            <button
              key={item.id}
              type="button"
              title={item.label}
              aria-label={item.label}
              data-active={item.active}
              onClick={() => {
                setSection(item.id);
                setMobileMenuOpen(false);
              }}
              className="s-nav-rail-btn cursor-pointer"
            >
              <Icon name={item.icon} size={19} />
              {item.count ? (
                <span
                  className="absolute top-1.5 left-1.5 w-2 h-2 rounded-full"
                  style={{ background: 'var(--primary)' }}
                />
              ) : null}
            </button>
          ) : (
            <button
              key={item.id}
              type="button"
              title={item.label}
              data-active={item.active}
              onClick={() => {
                setSection(item.id);
                setMobileMenuOpen(false);
              }}
              className="w-full flex items-center justify-between px-2.5 py-2 text-[13.5px] s-nav-item cursor-pointer"
            >
              <span className="flex items-center gap-2.5">
                <span className="s-nav-icon-wrap">
                  <Icon name={item.icon} size={17} />
                </span>
                <span>{item.label}</span>
              </span>
              {item.count ? (
                <span className="text-xs font-mono px-2 py-0.5 rounded-full" style={{ background: 'var(--secondary)', color: 'var(--s-muted)' }}>
                  {item.count}
                </span>
              ) : null}
            </button>
          )
        )}
      </nav>

      {/* Integrated Conversations History */}
      {(isMobileDrawer || !sidebarCollapsed) && (
        <>
          <Separator className="my-3.5" />
          <ConversationsPanel
            activeId={activeConv}
            refreshKey={convRefresh}
            onSelect={(id) => {
              setSection('chat');
              openConversation(id);
              setMobileMenuOpen(false);
            }}
          />
        </>
      )}

      {/* Sidebar Footer Account Identity + Theme Toggle (matches dashboard-01 footer) */}
      <div className={`mt-auto pt-3 border-t border-sidebar-border w-full flex items-center gap-2 ${!isMobileDrawer && sidebarCollapsed ? 'flex-col justify-center' : 'justify-between'}`}>
        {(isMobileDrawer || !sidebarCollapsed) && (
          <button
            type="button"
            onClick={() => {
              setSection('profile');
              setMobileMenuOpen(false);
            }}
            className="flex items-center gap-2.5 min-w-0 flex-1 px-1.5 py-1.5 rounded-lg s-row text-right"
          >
            <div className="size-8 rounded-lg bg-secondary text-secondary-foreground border border-border/70 flex items-center justify-center text-xs font-semibold shrink-0 font-mono">
              {adminInitials}
            </div>
            <div className="min-w-0 flex-1">
              <div className="text-[13px] font-semibold truncate leading-tight">
                {adminDisplayName || adminUsername}
              </div>
              <div className="text-xs truncate leading-tight mt-0.5 font-mono" style={{ color: 'var(--s-muted)' }}>
                @{adminUsername}
              </div>
            </div>
          </button>
        )}
        <button
          type="button"
          onClick={toggleTheme}
          title={theme === 'dark' ? 'التبديل إلى الوضع الفاتح' : 'التبديل إلى الوضع الداكن'}
          aria-label={theme === 'dark' ? 'التبديل إلى الوضع الفاتح' : 'التبديل إلى الوضع الداكن'}
          className={!isMobileDrawer && sidebarCollapsed ? 's-nav-rail-btn cursor-pointer' : 'size-9 rounded-xl flex items-center justify-center shrink-0 s-row cursor-pointer'}
          style={{ color: 'var(--s-secondary)' }}
        >
          {theme === 'dark' ? <Sun size={17} strokeWidth={1.85} /> : <Moon size={17} strokeWidth={1.85} />}
        </button>
      </div>
    </>
  );

  return (
    <div className="h-full flex md:p-3 md:gap-3 overflow-hidden relative">
      {/* Ambient Backdrop Layer (Smoked Glass refracts real light & depth) */}
      <div className="sanad-ambient-stage" aria-hidden="true" />

      {/* LAYER 0 — FLOATING GLASS SIDEBAR SHELL */}
      <aside
        className={`hidden md:flex relative z-10 shrink-0 flex-col py-3 px-2.5 select-none rounded-2xl s-sidebar-glass transition-[width] duration-150 ease-out ${
          sidebarCollapsed ? 'w-[60px] items-center' : 'w-[252px]'
        }`}
      >
        {renderSidebarBody(false)}
      </aside>

      {/* MOBILE DRAWER SIDEBAR */}
      {mobileMenuOpen && (
        <div
          className="fixed inset-0 z-50 flex md:hidden"
          style={{ background: 'rgba(0, 0, 0, 0.50)', backdropFilter: 'blur(6px)' }}
          onClick={() => setMobileMenuOpen(false)}
        >
          <aside
            className="w-[276px] max-w-[82vw] h-full flex flex-col py-3 px-3 s-sidebar-glass"
            onClick={(e) => e.stopPropagation()}
          >
            {renderSidebarBody(true)}
          </aside>
        </div>
      )}

      {/* LAYER 1 — FLOATING SMOKED GLASS MAIN PANEL */}
      <main className="flex-1 s-inset-panel md:rounded-[24px] flex flex-col overflow-hidden min-w-0 relative z-10">
        {/* Frameless Windows Desktop In-App Window Controls */}
        {isDesktopApp && <DesktopWindowBar />}

        {/* Unified 48px Integrated Top Header Bar (matches screenshot header 100%) */}
        <header className="h-12 shrink-0 border-b border-border/75 px-4 flex items-center justify-between gap-3">
          <div className="flex items-center gap-2 min-w-0">
            <button
              type="button"
              onClick={() => setMobileMenuOpen(true)}
              aria-label="فتح القائمة"
              className="flex md:hidden size-8 rounded-md items-center justify-center s-row"
              style={{ color: 'var(--s-secondary)' }}
            >
              <Menu size={17} />
            </button>
            <button
              type="button"
              onClick={() => setSidebarCollapsed((c) => !c)}
              title={sidebarCollapsed ? 'توسيع الشريط الجانبي' : 'تصغير الشريط الجانبي'}
              aria-label={sidebarCollapsed ? 'توسيع الشريط الجانبي' : 'تصغير الشريط الجانبي'}
              className="hidden md:flex size-8 rounded-md items-center justify-center s-row"
              style={{ color: 'var(--s-secondary)' }}
            >
              <Icon name="sidebar" size={16} />
            </button>
            <Separator orientation="vertical" className="h-4 mx-0.5" />
            <span className="text-sm font-semibold truncate">{activeNavLabel}</span>
          </div>

          <div className="flex items-center gap-2 shrink-0">
            {isWorkSection && (
              <div className="s-tabs-track">
                <button
                  type="button"
                  data-active={section === 'tasks'}
                  onClick={() => setSection('tasks')}
                  className="s-tab"
                >
                  المهام ({scheduledJobs.length})
                </button>
                <button
                  type="button"
                  data-active={section === 'files'}
                  onClick={() => setSection('files')}
                  className="s-tab"
                >
                  الملفات ({files.length})
                </button>
              </div>
            )}
            <button
              type="button"
              onClick={toggleTheme}
              aria-label={theme === 'dark' ? 'الوضع الفاتح' : 'الوضع الداكن'}
              className="flex md:hidden size-8 rounded-md items-center justify-center s-row"
              style={{ color: 'var(--s-secondary)' }}
            >
              {theme === 'dark' ? <Sun size={16} /> : <Moon size={16} />}
            </button>
          </div>
        </header>

        {/* Host Offline Banner */}
        {hostOffline && (
          <div
            role="alert"
            className="px-4 py-2.5 border-b flex items-center justify-between gap-3 text-xs"
            style={{ background: 'var(--s-danger-bg)', borderColor: 'color-mix(in oklch, var(--destructive) 30%, transparent)', color: 'var(--s-danger)' }}
          >
            <span className="flex items-center gap-2 font-medium">
              <WifiOff size={14} />
              <span>تعذر الاتصال بالخادم المحلي — تأكد من تشغيل نواة سند</span>
            </span>
            <Button size="xs" variant="outline" onClick={() => { checkAuth(); loadAll(); }}>
              إعادة الاتصال
            </Button>
          </div>
        )}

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
                <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
                  <div className="s-card p-4">
                    <div className="text-xs" style={{ color: 'var(--s-secondary)' }}>طلبات اليوم</div>
                    <div className="text-lg font-semibold mt-1 font-mono">{usage.today.calls.toLocaleString()}</div>
                  </div>
                  <div className="s-card p-4">
                    <div className="text-xs" style={{ color: 'var(--s-secondary)' }}>استهلاك الرموز</div>
                    <div className="text-lg font-semibold mt-1 font-mono">{(usage.today.tokens_in + usage.today.tokens_out).toLocaleString()}</div>
                  </div>
                  <div className="s-card p-4">
                    <div className="text-xs" style={{ color: 'var(--s-secondary)' }}>التكلفة التقديرية</div>
                    <div className="text-lg font-semibold mt-1 font-mono" dir="ltr">${usage.today.cost_usd.toFixed(4)}</div>
                  </div>
                  <div className="s-card p-4">
                    <div className="text-xs" style={{ color: 'var(--s-secondary)' }}>موافقات معلّقة / منفّذة</div>
                    <div className="text-lg font-semibold mt-1 font-mono">
                      {pendingApprovals.length} / {approvals.filter((a) => a.status === 'EXECUTED').length}
                    </div>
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

        {/* CHAT — Claude Code / Antigravity Reading & Composing Experience */}
        {section === 'chat' && (
          <div className="flex-1 flex flex-col overflow-hidden min-w-0">
            <div className="flex-1 overflow-y-auto px-5 sm:px-8 pt-8 pb-6">
              <div className="max-w-[760px] mx-auto w-full min-w-0 space-y-6">
                {convLoading ? (
                  <div className="py-24 flex items-center justify-center gap-2 text-sm" style={{ color: 'var(--s-secondary)' }}>
                    <Spinner />
                    <span>جاري فتح المحادثة...</span>
                  </div>
                ) : messages.length === 0 ? (
                  <div className="py-20 text-center space-y-7">
                    <div className="space-y-2">
                      <h1 className="text-2xl font-semibold tracking-tight">بماذا أساعدك اليوم؟</h1>
                      <p className="text-sm" style={{ color: 'var(--s-secondary)' }}>
                        بريدك، رسائلك، وظائفك، بحث الويب، وملفاتك في مكان واحد.
                      </p>
                    </div>
                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-right max-w-xl mx-auto">
                      {[
                        { title: 'ملخص البريد', prompt: 'وش آخر الإيميلات المهمة اللي وصلتني اليوم؟' },
                        { title: 'الوظائف والأخبار', prompt: 'ابحث لي عن أفضل الوظائف المناسبة لسيرتي وأحدث أخبار التوظيف اليوم' },
                        { title: 'الرسائل والإشعارات', prompt: 'وش آخر الرسائل والإشعارات اللي وصلتني؟' },
                        { title: 'بحث حي في الويب', prompt: 'عطني أهم أخبار التقنية والذكاء الاصطناعي اليوم باختصار' },
                      ].map((s) => (
                        <button
                          key={s.title}
                          type="button"
                          onClick={() => sendChat(s.prompt)}
                          className="s-card s-card-interactive px-4 py-3.5 text-right"
                        >
                          <div className="text-[13.5px] font-semibold">{s.title}</div>
                          <div className="text-xs mt-1 line-clamp-1" style={{ color: 'var(--s-muted)' }}>{s.prompt}</div>
                        </button>
                      ))}
                    </div>
                  </div>
                ) : (
                  messages.map((m) =>
                    m.role === 'user' ? (
                      <div key={m.id} className="flex justify-start">
                        <div
                          className="px-4 py-2.5 rounded-lg max-w-[85%] whitespace-pre-wrap text-[15px] leading-relaxed"
                          style={{ background: 'var(--s-surface-2)', border: '1px solid var(--s-border)', color: 'var(--s-text)' }}
                        >
                          {m.content}
                        </div>
                      </div>
                    ) : m.error ? (
                      <div
                        key={m.id}
                        className="px-4 py-3 flex items-center justify-between gap-3"
                        style={{
                          background: 'var(--s-danger-bg)',
                          border: '1px solid color-mix(in oklch, var(--destructive) 32%, transparent)',
                          borderRadius: 'var(--radius)',
                        }}
                      >
                        <span className="text-[13.5px] leading-relaxed min-w-0 break-words" style={{ color: 'var(--s-danger)' }}>
                          {m.content}
                        </span>
                        {m.retryText && (
                          <Button size="sm" variant="secondary" onClick={() => sendChat(m.retryText)}>
                            إعادة المحاولة
                          </Button>
                        )}
                      </div>
                    ) : (
                      <div key={m.id} className="min-w-0 max-w-full">
                        <MessageContent
                          text={m.content}
                          connectedServices={connectedServices}
                          onResumePrompt={(p) => sendChat(p)}
                          onNotify={notify}
                        />
                        <div
                          className="mt-1.5 flex flex-wrap items-center gap-2 text-[11px] font-mono"
                          style={{ color: 'var(--s-muted)' }}
                          dir="ltr"
                        >
                          {m.model && <span>{m.model}</span>}
                          {(m.tokensIn || m.tokensOut) ? (
                            <span>· {((m.tokensIn || 0) + (m.tokensOut || 0)).toLocaleString()} tok</span>
                          ) : null}
                          {typeof m.costEst === 'number' && m.costEst > 0 && (
                            <span>· ${m.costEst.toFixed(4)}</span>
                          )}
                          {typeof m.latencyMs === 'number' && m.latencyMs > 0 && (
                            <span>· {(m.latencyMs / 1000).toFixed(1)}s</span>
                          )}
                          <button
                            type="button"
                            dir="rtl"
                            onClick={() => toggleSpeak(m.id, m.content)}
                            className="ms-auto inline-flex items-center gap-1 rounded border border-border/80 bg-secondary/60 px-2 py-0.5 font-sans text-[11px] text-muted-foreground hover:bg-secondary hover:text-foreground transition-colors"
                          >
                            {speakingMsgId === m.id ? <Square className="size-2.5" /> : <Volume2 className="size-3" />}
                            <span>{speakingMsgId === m.id ? 'إيقاف' : 'استماع'}</span>
                          </button>
                          {m.content.length >= 280 && (
                            <button
                              type="button"
                              dir="rtl"
                              onClick={() =>
                                setActiveArtifact({
                                  title: 'معاينة الرد',
                                  content: m.content,
                                  kind: 'markdown',
                                })
                              }
                              className="rounded border border-border/80 bg-secondary/60 px-2 py-0.5 font-sans text-[11px] text-muted-foreground hover:bg-secondary hover:text-foreground transition-colors"
                            >
                              معاينة جانبية
                            </button>
                          )}
                        </div>
                      </div>
                    )
                  )
                )}

                {chatBusy && chatStage && (
                  <div className="flex items-center gap-2.5 py-1 text-[13px]" style={{ color: 'var(--s-secondary)' }}>
                    <Spinner />
                    <span>{chatStage}</span>
                  </div>
                )}

                {/* بطاقات الموافقة البشرية (HITL) تظهر مباشرة داخل المحادثة */}
                {(() => {
                  const scopedApprovals = pendingApprovals.filter((a) => {
                    const cid = (a.preview as any)?.conversation_id;
                    if (!cid) return true;
                    return !activeConv || cid === activeConv;
                  });
                  if (scopedApprovals.length === 0) return null;
                  return (
                    <div className="space-y-3 pt-2">
                      {scopedApprovals.slice(0, 3).map((a) => (
                        <div
                          key={a.id}
                          className={`s-card p-4 space-y-3 ${a.risk_tier >= 3 ? 's-approval-t3' : 's-approval-t2'}`}
                          style={{ borderColor: 'var(--s-border-strong)' }}
                        >
                          <div className="flex items-start justify-between gap-2">
                            <div>
                              <div className="text-sm font-semibold">{a.preview?.title || a.kind}</div>
                              {a.preview?.recipient?.name && (
                                <div className="text-xs mt-0.5" style={{ color: 'var(--s-secondary)' }}>
                                  إلى: {a.preview.recipient.name} {(a.preview.recipient as any).phone ? `(${(a.preview.recipient as any).phone})` : ''}
                                </div>
                              )}
                            </div>
                            <Badge
                              variant="outline"
                              style={{
                                color: a.risk_tier >= 3 ? 'var(--s-danger)' : 'var(--s-warning)',
                                borderColor: a.risk_tier >= 3 ? 'var(--s-danger)' : 'var(--s-warning)',
                              }}
                            >
                              {a.risk_tier >= 3 ? 'مستوى 3 · بصمة' : 'مستوى 2 · اعتماد'}
                            </Badge>
                          </div>
                          <textarea
                            rows={3}
                            value={editDrafts[a.id] ?? a.preview?.draft_text ?? ''}
                            onChange={(e) => setEditDrafts((p) => ({ ...p, [a.id]: e.target.value }))}
                            className="w-full p-3 text-sm s-input"
                          />
                          <div className="flex flex-wrap items-center justify-between gap-2">
                            <div className="flex items-center gap-1.5">
                              <Button size="sm" variant="ghost" onClick={() => requestRewriteInChat(a, 'مختصر جداً')}>مختصر</Button>
                              <Button size="sm" variant="ghost" onClick={() => requestRewriteInChat(a, 'رسمي ومهني')}>رسمي</Button>
                              <Button size="sm" variant="ghost" onClick={() => requestRewriteInChat(a, 'ودي ولطيف')}>ودي</Button>
                            </div>
                            <div className="flex items-center gap-2">
                              <Button
                                size="sm"
                                disabled={approvingId === a.id}
                                onClick={() => decideApproval(a, 'APPROVE')}
                              >
                                {approvingId === a.id ? 'جاري الإرسال...' : 'اعتماد وإرسال'}
                              </Button>
                              <Button
                                size="sm"
                                variant="destructive"
                                disabled={approvingId === a.id}
                                onClick={() => decideApproval(a, 'REJECT')}
                              >
                                رفض
                              </Button>
                            </div>
                          </div>
                        </div>
                      ))}
                    </div>
                  );
                })()}
                <div ref={chatEndRef} />
              </div>
            </div>

            {/* Claude / Antigravity Stacked Clean Composer */}
            <div className="px-5 sm:px-8 pb-5 pt-2">
              <div className="max-w-[760px] mx-auto w-full space-y-2">
                {(chatAttachment || uploadingChatFile) && (
                  <div className="flex items-center justify-between px-3.5 py-2 text-xs s-card">
                    <span>{uploadingChatFile ? 'جاري رفع الملف...' : `مرفق جاهز: ${chatAttachment?.filename}`}</span>
                    {!uploadingChatFile && (
                      <Button size="sm" variant="ghost" onClick={() => setChatAttachment(null)}>إزالة</Button>
                    )}
                  </div>
                )}
                <div
                  className="s-card px-4 pt-3 pb-2.5 space-y-2"
                  style={{ boxShadow: 'var(--shadow-sm)' }}
                >
                  <input
                    ref={chatFileRef}
                    type="file"
                    className="hidden"
                    onChange={(e) => {
                      const f = e.target.files?.[0];
                      if (f) uploadChatAttachment(f);
                      e.target.value = '';
                    }}
                  />
                  <textarea
                    rows={2}
                    value={chatInput}
                    onChange={(e) => setChatInput(e.target.value)}
                    onKeyDown={(e) => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); sendChat(); } }}
                    placeholder="اكتب رسالتك لسند..."
                    className="w-full bg-transparent resize-none border-0 outline-none px-1 text-[15px] leading-relaxed max-h-44"
                    style={{ color: 'var(--s-text)' }}
                  />
                  <div className="flex items-center justify-between pt-0.5">
                    <div className="flex items-center gap-1">
                      <button
                        type="button"
                        onClick={() => chatFileRef.current?.click()}
                        disabled={uploadingChatFile || chatBusy}
                        title="إرفاق مستند أو صورة"
                        aria-label="إرفاق ملف"
                        className="w-8 h-8 flex items-center justify-center rounded-lg s-row"
                        style={{ color: 'var(--s-secondary)' }}
                      >
                        <Paperclip size={16} />
                      </button>
                      <button
                        type="button"
                        onClick={toggleVoiceRecording}
                        disabled={chatBusy || transcribingVoice}
                        title={recordingVoice ? 'إيقاف التسجيل الصوتي' : 'إملاء صوتي'}
                        aria-label="إملاء صوتي"
                        className="w-8 h-8 flex items-center justify-center rounded-lg s-row"
                        style={{ color: recordingVoice ? 'var(--s-danger)' : 'var(--s-secondary)' }}
                      >
                        {recordingVoice ? <Square size={14} fill="currentColor" /> : <Mic size={16} />}
                      </button>
                      {transcribingVoice && (
                        <span className="text-[11px] px-1" style={{ color: 'var(--s-secondary)' }}>
                          جاري تحويل الصوت...
                        </span>
                      )}
                    </div>

                    {chatBusy ? (
                      <Button
                        size="icon-sm"
                        variant="destructive"
                        onClick={stopChat}
                        aria-label="إيقاف الرد"
                      >
                        <Square fill="currentColor" />
                      </Button>
                    ) : (
                      <Button
                        size="icon-sm"
                        disabled={!chatInput.trim() && !chatAttachment}
                        onClick={() => sendChat()}
                        aria-label="إرسال"
                      >
                        <ArrowUp />
                      </Button>
                    )}
                  </div>
                </div>
              </div>
            </div>
          </div>
        )}

        {/* TASKS, AUTONOMOUS ROUTINES, SKILLS & USAGE TELEMETRY */}
        {section === 'tasks' && (
          <RoutinesAndSkillsPanel
            agentTasks={agentTasks}
            scheduledJobs={scheduledJobs}
            skills={skills}
            onRefresh={loadAll}
            onNotify={notify}
          />
        )}

        {/* FILES & HYBRID KNOWLEDGE RAG */}
        {section === 'files' && (
          <div className="flex-1 overflow-y-auto p-6 md:p-8">
            <div className="max-w-3xl mx-auto space-y-6">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <h1 className="text-2xl font-semibold">الملفات وقاعدة المعرفة</h1>
                <div className="s-tabs-track">
                  <button
                    type="button"
                    data-active={filesSubTab === 'files'}
                    onClick={() => setFilesSubTab('files')}
                    className="s-tab"
                  >
                    الملفات ({files.length})
                  </button>
                  <button
                    type="button"
                    data-active={filesSubTab === 'knowledge'}
                    onClick={() => setFilesSubTab('knowledge')}
                    className="s-tab"
                  >
                    قاعدة المعرفة (RAG)
                  </button>
                </div>
              </div>
              {filesSubTab === 'knowledge' ? (
                <KnowledgePanel onNotify={notify} />
              ) : (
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
              )}
            </div>
          </div>
        )}

        {/* SERVICES & ACCOUNTS HUB (Google, Microsoft, WhatsApp, Telegram, LinkedIn, Adobe + Direct Sign-In & Multi-Account Email) */}
        {(section === 'integrations' || section === 'email') && (
          <ServicesHub
            onNotify={notify}
            onAskSanad={(prompt) => {
              setSection('chat');
              sendChat(prompt);
            }}
            onOpenBrowser={() => setSection('browser')}
            onOpenSettingsSection={(sec) => setSection(sec)}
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

        {/* EXECUTIVE 2-COLUMN SETTINGS WORKSPACE */}
        {isSettingsSection && (
          <div className="flex-1 flex flex-col md:flex-row overflow-hidden min-h-0">
            {/* Settings Secondary Navigation Rail */}
            <aside
              className="md:w-[224px] shrink-0 border-b md:border-b-0 md:border-l p-3 md:py-5 md:px-3.5 overflow-x-auto md:overflow-y-auto"
              style={{ borderColor: 'var(--s-border)', background: 'color-mix(in oklch, var(--sidebar) 45%, var(--background) 55%)' }}
            >
              <div className="hidden md:block px-2.5 pb-4">
                <h2 className="text-sm font-semibold tracking-tight">إعدادات النظام</h2>
                <p className="text-xs mt-0.5" style={{ color: 'var(--s-muted)' }}>التحكم بالمحرك والأمان والحساب</p>
              </div>

              <div className="flex md:flex-col gap-1 md:gap-5">
                <div className="flex md:flex-col gap-1">
                  <div className="hidden md:block px-2.5 pb-1 text-[11px] font-medium" style={{ color: 'var(--s-muted)' }}>
                    الذكاء والنظام
                  </div>
                  {[
                    { id: 'models' as SectionId, label: 'النماذج والمزودون', IconComp: Cpu },
                    { id: 'browser' as SectionId, label: 'المتصفح المعزول', IconComp: Globe },
                    { id: 'search' as SectionId, label: 'البحث في الويب', IconComp: Search },
                    { id: 'preferences' as SectionId, label: 'المظهر والذاكرة', IconComp: SlidersHorizontal },
                  ].map(({ id, label, IconComp }) => (
                    <button
                      key={id}
                      type="button"
                      data-active={section === id}
                      onClick={() => setSection(id)}
                      className="s-nav-item flex items-center gap-2.5 px-3 py-2 text-[13px] whitespace-nowrap text-right"
                    >
                      <IconComp size={15} />
                      <span>{label}</span>
                    </button>
                  ))}
                </div>

                <div className="flex md:flex-col gap-1">
                  <div className="hidden md:block px-2.5 pb-1 text-[11px] font-medium" style={{ color: 'var(--s-muted)' }}>
                    الأمان والإدارة
                  </div>
                  {[
                    { id: 'permissions' as SectionId, label: 'القيود والصلاحيات', IconComp: ShieldCheck },
                    { id: 'advanced_email' as SectionId, label: 'البريد المتعدد (IMAP)', IconComp: Mail },
                    { id: 'security' as SectionId, label: 'الأمان والأجهزة', IconComp: Lock },
                    { id: 'profile' as SectionId, label: 'الحساب والتحديثات', IconComp: UserCog },
                  ].map(({ id, label, IconComp }) => (
                    <button
                      key={id}
                      type="button"
                      data-active={section === id}
                      onClick={() => setSection(id)}
                      className="s-nav-item flex items-center gap-2.5 px-3 py-2 text-[13px] whitespace-nowrap text-right"
                    >
                      <IconComp size={15} />
                      <span>{label}</span>
                    </button>
                  ))}
                </div>
              </div>
            </aside>

            {/* Settings Content Pane */}
            <div className="flex-1 overflow-y-auto px-6 md:px-10 py-8 min-w-0">
              <div className="max-w-[740px] mx-auto space-y-6">
                {/* 1. MODELS */}
                {section === 'models' && (
                  <>
                    <div className="flex items-start justify-between gap-4 pb-5 border-b" style={{ borderColor: 'var(--s-border)' }}>
                      <div>
                        <h1 className="text-xl font-semibold tracking-tight">النماذج والمزودون</h1>
                        <p className="text-xs mt-1" style={{ color: 'var(--s-secondary)' }}>
                          إدارة مزودي الذكاء الاصطناعي وسلاسل التراجع الآلي. المفاتيح تُحفظ مشفرة محلياً.
                        </p>
                      </div>
                      <Button size="sm" variant={showAddModel ? 'secondary' : 'default'} onClick={() => setShowAddModel((v) => !v)}>
                        {showAddModel ? 'إغلاق النموذج' : 'إضافة نموذج'}
                      </Button>
                    </div>

                    {showAddModel && (
                      <div className="s-settings-group">
                        <div className="s-settings-header">
                          <div className="text-sm font-bold">ربط مزود ذكاء اصطناعي جديد</div>
                          <div className="text-xs mt-0.5" style={{ color: 'var(--s-secondary)' }}>
                            اختر البطاقة المناسبة، أدخل مفتاح API، واضغط «اختبار الاتصال وجلب النماذج».
                          </div>
                        </div>
                        <div className="p-4">
                          <ModelProviderPicker
                            mode="settings"
                            initialProviderId={formProvider && formProvider !== 'deepseek' ? formProvider : undefined}
                            onCancel={() => setShowAddModel(false)}
                            onSave={async (entries, isCloud) => {
                              try {
                                const current = await apiFetch<{ config: { profiles: Record<string, any>; policy: any } }>('/v1/web/models');
                                const profiles = structuredClone(current.config.profiles || {});
                                const rChain = [...(profiles.reasoner?.chain || [])];
                                const fChain = [...(profiles.fast?.chain || [])];
                                for (const entry of entries) {
                                  if (!rChain.some((x: any) => x.base_url === entry.base_url && x.model === entry.model)) {
                                    rChain.push(entry);
                                  }
                                }
                                const fastPick = entries.length > 1 ? entries[1] : entries[0];
                                if (!fChain.some((x: any) => x.base_url === fastPick.base_url && x.model === fastPick.model)) {
                                  fChain.push(fastPick);
                                }
                                profiles.reasoner = {
                                  ...(profiles.reasoner || {}),
                                  chain: rChain,
                                  tools: true,
                                  cloud: isCloud || Boolean(profiles.reasoner?.cloud),
                                  enabled: true,
                                };
                                profiles.fast = {
                                  ...(profiles.fast || {}),
                                  chain: fChain,
                                  tools: false,
                                  cloud: isCloud || Boolean(profiles.fast?.cloud),
                                  enabled: true,
                                };
                                await apiFetch('/v1/web/models', {
                                  method: 'POST',
                                  body: JSON.stringify({ profiles, policy: current.config.policy }),
                                });
                                setShowAddModel(false);
                                notify(`تمت إضافة ${entries.length} نموذج بنجاح!`);
                                await loadAll();
                              } catch (e: any) {
                                notify(e?.message || 'تعذر حفظ النماذج');
                              }
                            }}
                          />
                        </div>
                      </div>
                    )}

                    <ProvidersCatalogPanel
                      onSelectProvider={(p) => {
                        setFormProvider(p.id);
                        setFormBaseUrl(p.base_url);
                        setFormModel(p.default_model);
                        setFetchedModels([]);
                        setShowAddModel(true);
                        notify(`تم تجهيز إعدادات ${p.name}`);
                      }}
                      onQuickActivate={async (entry) => {
                        await addModel(entry);
                      }}
                      onNotify={notify}
                    />

                    <ProviderCards
                      models={configuredModels}
                      health={modelHealth}
                      onTest={(entry) => testEntry(entry as any)}
                      onRemove={removeModel}
                    />
                  </>
                )}

                {/* 2. PRIVATE BROWSER */}
                {section === 'browser' && (
                  <>
                    <div className="flex items-start justify-between gap-4 pb-5 border-b" style={{ borderColor: 'var(--s-border)' }}>
                      <div>
                        <div className="flex items-center gap-2.5">
                          <h1 className="text-xl font-semibold tracking-tight">المتصفح المعزول الدائم</h1>
                          <Badge variant={browserStatus.running ? 'default' : 'secondary'}>
                            {browserStatus.running ? 'نشط' : 'متوقف'}
                          </Badge>
                        </div>
                        <p className="text-xs mt-1" style={{ color: 'var(--s-secondary)' }}>
                          ملف تصفح مستقل تماماً عن متصفحك الشخصي، يحتفظ بجلسات تسجيل الدخول مع عزل الشبكة الداخلية وسجل تدقيق كامل.
                        </p>
                      </div>
                      <div className="flex items-center gap-2 shrink-0">
                        {browserStatus.running && (
                          <Button
                            size="sm"
                            variant="secondary"
                            onClick={async () => {
                              const r = await apiFetch<{ ok: boolean }>('/v1/browser/save-state', { method: 'POST' });
                              notify(r.ok ? 'تم حفظ الجلسات بنجاح' : 'تعذر حفظ الجلسة');
                            }}
                          >
                            حفظ الجلسات
                          </Button>
                        )}
                        {browserStatus.running ? (
                          <Button
                            size="sm"
                            variant="destructive"
                            onClick={async () => {
                              await apiFetch('/v1/browser/stop', { method: 'POST' });
                              setBrowserFrame(null);
                              notify('تم إيقاف المتصفح وحفظ الجلسة');
                              loadAll();
                            }}
                          >
                            إيقاف
                          </Button>
                        ) : (
                          <Button
                            size="sm"
                            onClick={async () => {
                              await apiFetch('/v1/browser/start', { method: 'POST' });
                              notify('تم تشغيل المتصفح المعزول');
                              loadAll();
                              refreshBrowserFrame();
                            }}
                          >
                            تشغيل المتصفح
                          </Button>
                        )}
                      </div>
                    </div>

                    <div className="s-settings-group">
                      <div className="s-settings-header flex flex-wrap items-center justify-between gap-2">
                        <span className="text-xs font-semibold">التحكم المباشر والمعاينة</span>
                        <div className="flex flex-wrap gap-1.5">
                          {[
                            { label: 'WhatsApp', url: 'https://web.whatsapp.com' },
                            { label: 'Telegram', url: 'https://web.telegram.org/k/' },
                            { label: 'LinkedIn', url: 'https://www.linkedin.com/jobs/' },
                            { label: 'Gmail', url: 'https://mail.google.com' },
                            { label: 'Outlook', url: 'https://outlook.live.com/mail/' },
                          ].map((qLink) => (
                            <button
                              key={qLink.label}
                              type="button"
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
                              className="px-2.5 py-1 text-[11.5px] rounded-md s-btn-ghost"
                            >
                              {qLink.label}
                            </button>
                          ))}
                        </div>
                      </div>

                      <div className="p-5 space-y-4">
                        <div className="flex items-center gap-2">
                          <input
                            value={browserUrl}
                            onChange={(e) => setBrowserUrl(e.target.value)}
                            placeholder="https://example.com"
                            dir="ltr"
                            className="flex-1 px-3 py-2 text-sm s-input font-mono"
                          />
                          <Button
                            size="sm"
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
                          >
                            انتقال
                          </Button>
                        </div>

                        <div className="flex flex-wrap items-center gap-2">
                          <Button
                            size="sm"
                            variant={browserStatus.human_control ? 'default' : 'secondary'}
                            onClick={async () => {
                              const next = !browserStatus.human_control;
                              await apiFetch('/v1/browser/takeover', { method: 'POST', body: JSON.stringify({ enabled: next, record_skill: false }) });
                              notify(next ? 'تم استلام التحكم اليدوي' : 'تمت إعادة التحكم للمساعد');
                              loadAll();
                            }}
                          >
                            {browserStatus.human_control ? 'إنهاء التحكم اليدوي' : 'استلام التحكم (تسجيل دخول / QR)'}
                          </Button>
                          <Button size="sm" variant="ghost" onClick={refreshBrowserFrame}>
                            تحديث اللقطة
                          </Button>
                        </div>

                        {browserFrame ? (
                          <img src={`data:image/png;base64,${browserFrame}`} alt="معاينة المتصفح" className="w-full rounded-lg border" style={{ borderColor: 'var(--s-border)' }} />
                        ) : (
                          <div className="h-44 rounded-lg flex items-center justify-center text-xs" style={{ background: 'var(--s-canvas)', color: 'var(--s-muted)', border: '1px solid var(--s-border)' }}>
                            {browserStatus.running ? 'اضغط «تحديث اللقطة» لمعاينة الصفحة الحالية' : 'المتصفح متوقف حالياً — اضغط «تشغيل المتصفح» للبدء'}
                          </div>
                        )}
                      </div>
                    </div>

                    {browserAudit.length > 0 && (
                      <div className="s-settings-group">
                        <div className="s-settings-header">
                          <div className="text-xs font-semibold">سجل تدقيق خطوات المتصفح</div>
                        </div>
                        <div>
                          {browserAudit.slice(0, 10).map((b) => (
                            <div key={b.id} className="s-settings-row py-2.5 text-xs">
                              <span className="truncate font-mono" dir="ltr">{b.action} · {b.url}</span>
                              <Badge variant="secondary">{b.actor}</Badge>
                            </div>
                          ))}
                        </div>
                      </div>
                    )}
                  </>
                )}

                {/* 3. WEB SEARCH (Separated from MCP) */}
                {section === 'search' && (
                  <>
                    <div className="pb-5 border-b" style={{ borderColor: 'var(--s-border)' }}>
                      <h1 className="text-xl font-bold tracking-tight">البحث في الويب</h1>
                      <p className="text-xs mt-1" style={{ color: 'var(--s-secondary)' }}>
                        محركات البحث الحي مفصولة بالكامل عن خوادم MCP. الافتراضي المجاني (DuckDuckGo + Google News) يعمل فوراً بدون أي مفتاح.
                      </p>
                    </div>
                    <SearchEnginesCard onNotify={notify} />
                  </>
                )}

                {/* 4. ADVANCED MULTI-ACCOUNT EMAIL (IMAP/SMTP) */}
                {section === 'advanced_email' && (
                  <>
                    <div className="pb-5 border-b" style={{ borderColor: 'var(--s-border)' }}>
                      <h1 className="text-xl font-bold tracking-tight">البريد المتعدد (IMAP / SMTP) — إعداد متقدم</h1>
                      <p className="text-xs mt-1 leading-relaxed" style={{ color: 'var(--s-secondary)' }}>
                        هذا الخيار مخصّص فقط لمن يرغب في ربط <strong>عدة حسابات بريد مخصصة</strong> (مثل بريد العمل أو النطاق الخاص).
                        البريد الرئيسي (Gmail / Outlook) يُربط بسهولة عبر تسجيل الدخول في <strong>التطبيقات والربط</strong>.
                      </p>
                    </div>
                    <div className="s-settings-group">
                      <EmailHub
                        onNotify={notify}
                        onAskSanad={(prompt) => {
                          setSection('chat');
                          sendChat(prompt);
                        }}
                      />
                    </div>
                  </>
                )}

                {/* 5. MEMORY & GLASS APPEARANCE PREFERENCES */}
                {section === 'preferences' && (
                  <>
                    <div className="pb-5 border-b" style={{ borderColor: 'var(--s-border)' }}>
                      <h1 className="text-xl font-bold tracking-tight">المظهر والذاكرة</h1>
                      <p className="text-xs mt-1" style={{ color: 'var(--s-secondary)' }}>
                        تحكم بالثيم الزجاجي، الخلفية، شدة الضبابية، الخط العربي، والمعلومات الدائمة التي يتذكرها سند.
                      </p>
                    </div>

                    <div className="s-settings-group">
                      <div className="s-settings-header">
                        <div className="text-xs font-bold">المظهر الزجاجي (Smoked Glass & Bento)</div>
                      </div>
                      <div className="s-settings-row flex-wrap">
                        <div>
                          <div className="text-sm font-medium">نمط الزجاج</div>
                          <div className="text-xs mt-0.5" style={{ color: 'var(--s-secondary)' }}>اختر بين الزجاجي المدخّن وأوبسيديان بينتو والزجاجي النهاري</div>
                        </div>
                        <div className="s-tabs-track flex-wrap">
                          {([
                            { id: 'vision' as GlassStyle, label: 'زجاجي مدخّن' },
                            { id: 'bento' as GlassStyle, label: 'أوبسيديان بينتو' },
                            { id: 'light' as GlassStyle, label: 'زجاجي نهاري' },
                          ]).map((m) => (
                            <button
                              key={m.id}
                              type="button"
                              data-active={glassStyle === m.id}
                              onClick={() => setGlassStyle(m.id)}
                              className="s-tab"
                            >
                              {m.label}
                            </button>
                          ))}
                        </div>
                      </div>
                      <div className="s-settings-row flex-wrap">
                        <div>
                          <div className="text-sm font-medium">خلفية انكسار الزجاج</div>
                          <div className="text-xs mt-0.5" style={{ color: 'var(--s-secondary)' }}>ألوان هادئة خلف النافذة الزجاجية</div>
                        </div>
                        <div className="flex flex-wrap gap-2">
                          {([
                            { id: 'studio' as BackdropPreset, label: 'استوديو دافئ', swatch: 'linear-gradient(135deg,#8d694b,#24201f)' },
                            { id: 'obsidian' as BackdropPreset, label: 'أوبسيديان ليلي', swatch: 'linear-gradient(135deg,#0f2027,#2c5364)' },
                            { id: 'aurora' as BackdropPreset, label: 'شفق زمردي', swatch: 'linear-gradient(135deg,#10b981,#0284c7)' },
                            { id: 'daylight' as BackdropPreset, label: 'إضاءة نهارية', swatch: 'linear-gradient(135deg,#ccfbf1,#fed7aa)' },
                          ]).map((bg) => (
                            <button
                              key={bg.id}
                              type="button"
                              onClick={() => setBackdrop(bg.id)}
                              className="px-3 py-1.5 rounded-full text-xs flex items-center gap-2 cursor-pointer transition-all"
                              style={{
                                background: backdrop === bg.id ? 'var(--s-active)' : 'var(--secondary)',
                                border: `1px solid ${backdrop === bg.id ? 'var(--ring)' : 'var(--s-border)'}`,
                              }}
                            >
                              <span className="w-3.5 h-3.5 rounded-full shrink-0 border border-white/40" style={{ background: bg.swatch }} />
                              <span>{bg.label}</span>
                            </button>
                          ))}
                        </div>
                      </div>
                      <div className="s-settings-row flex-wrap">
                        <div>
                          <div className="text-sm font-medium">شدة التعتيم الزجاجي</div>
                          <div className="text-xs mt-0.5" style={{ color: 'var(--s-secondary)' }}>تحكم بمقدار الضبابية ({glassBlur}px)</div>
                        </div>
                        <div className="flex items-center gap-3">
                          <input
                            type="range"
                            min={10}
                            max={48}
                            value={glassBlur}
                            onChange={(e) => setGlassBlur(Number(e.target.value))}
                            className="w-36 accent-[var(--primary)] cursor-pointer"
                          />
                          <span className="text-xs font-mono w-10 text-left">{glassBlur}px</span>
                        </div>
                      </div>
                      <div className="s-settings-row flex-wrap">
                        <div>
                          <div className="text-sm font-medium">الخط العربي</div>
                          <div className="text-xs mt-0.5" style={{ color: 'var(--s-secondary)' }}>خطوط محلية مدمجة بدون تتبع خارجي (Cairo الافتراضي)</div>
                        </div>
                        <div className="s-tabs-track">
                          <button type="button" data-active={fontPref === 'cairo'} onClick={() => setFontPref('cairo')} className="s-tab">
                            Cairo
                          </button>
                          <button type="button" data-active={fontPref === 'ibm'} onClick={() => setFontPref('ibm')} className="s-tab">
                            IBM Plex Arabic
                          </button>
                        </div>
                      </div>
                      <div className="s-settings-row flex-wrap">
                        <div>
                          <div className="text-sm font-medium">كثافة العرض</div>
                          <div className="text-xs mt-0.5" style={{ color: 'var(--s-secondary)' }}>مريح للقراءة أو مدمج لعرض معلومات أكثر</div>
                        </div>
                        <div className="s-tabs-track">
                          <button type="button" data-active={densityPref === 'comfortable'} onClick={() => setDensityPref('comfortable')} className="s-tab">
                            مريح
                          </button>
                          <button type="button" data-active={densityPref === 'compact'} onClick={() => setDensityPref('compact')} className="s-tab">
                            مدمج
                          </button>
                        </div>
                      </div>
                    </div>

                    <SoulMdCard onNotify={notify} />

                    <div className="s-settings-group">
                      <div className="s-settings-header">
                        <div className="text-xs font-semibold">إضافة عنصر ذاكرة جديد</div>
                      </div>
                      <div className="p-4 flex flex-wrap gap-2.5">
                        <select value={newMemCat} onChange={(e) => setNewMemCat(e.target.value as any)} className="px-3 py-2 text-sm s-input">
                          <option value="preference">تفضيل</option>
                          <option value="style">أسلوب رد</option>
                          <option value="fact">معلومة</option>
                          <option value="project">مشروع</option>
                        </select>
                        <input
                          value={newMem}
                          onChange={(e) => setNewMem(e.target.value)}
                          onKeyDown={async (e) => {
                            if (e.key === 'Enter' && newMem.trim()) {
                              await apiFetch('/v1/workspace/memories', { method: 'POST', body: JSON.stringify({ category: newMemCat, content: newMem.trim() }) });
                              setNewMem('');
                              notify('تم الحفظ في الذاكرة');
                              loadAll();
                            }
                          }}
                          placeholder="مثال: أفضّل الردود المختصرة والرسمية في رسائل العمل..."
                          className="flex-1 min-w-[200px] px-3 py-2 text-sm s-input"
                        />
                        <Button
                          size="sm"
                          onClick={async () => {
                            if (!newMem.trim()) return;
                            await apiFetch('/v1/workspace/memories', { method: 'POST', body: JSON.stringify({ category: newMemCat, content: newMem.trim() }) });
                            setNewMem('');
                            notify('تم الحفظ في الذاكرة');
                            loadAll();
                          }}
                        >
                          حفظ
                        </Button>
                      </div>
                    </div>

                    <div className="s-settings-group">
                      <div className="s-settings-header flex items-center justify-between">
                        <span className="text-xs font-semibold">العناصر المحفوظة</span>
                        <span className="text-xs font-mono" style={{ color: 'var(--s-muted)' }}>{memories.length}</span>
                      </div>
                      {memories.length === 0 ? (
                        <div className="p-8 text-center text-xs" style={{ color: 'var(--s-muted)' }}>
                          لا توجد عناصر محفوظة في الذاكرة حتى الآن.
                        </div>
                      ) : (
                        <div>
                          {memories.map((m) => (
                            <div key={m.id} className="s-settings-row">
                              {editingMemId === m.id ? (
                                <div className="flex-1 flex items-center gap-2">
                                  <input value={editingMemText} onChange={(e) => setEditingMemText(e.target.value)} className="flex-1 px-3 py-1.5 text-sm s-input" />
                                  <Button
                                    size="sm"
                                    onClick={async () => {
                                      await apiFetch(`/v1/workspace/memories/${m.id}`, { method: 'PUT', body: JSON.stringify({ content: editingMemText }) });
                                      setEditingMemId(null);
                                      notify('تم التحديث');
                                      loadAll();
                                    }}
                                  >
                                    حفظ
                                  </Button>
                                  <Button size="sm" variant="ghost" onClick={() => setEditingMemId(null)}>إلغاء</Button>
                                </div>
                              ) : (
                                <>
                                  <div className="min-w-0 flex-1 space-y-1">
                                    <div className="text-sm leading-relaxed">{m.content}</div>
                                    <Badge variant="secondary">{m.category}</Badge>
                                  </div>
                                  <div className="flex items-center gap-1.5 shrink-0">
                                    <Button size="sm" variant="secondary" onClick={() => { setEditingMemId(m.id); setEditingMemText(m.content); }}>تعديل</Button>
                                    <Button size="sm" variant="destructive" onClick={async () => { await apiFetch(`/v1/workspace/memories/${m.id}`, { method: 'DELETE' }); loadAll(); }}>حذف</Button>
                                  </div>
                                </>
                              )}
                            </div>
                          ))}
                        </div>
                      )}
                    </div>
                  </>
                )}

                {/* 4. PERMISSIONS & CONSTRAINTS */}
                {section === 'permissions' && (
                  <>
                    <div className="pb-5 border-b" style={{ borderColor: 'var(--s-border)' }}>
                      <h1 className="text-xl font-semibold tracking-tight">القيود والصلاحيات</h1>
                      <p className="text-xs mt-1" style={{ color: 'var(--s-secondary)' }}>
                        ضبط حدود الخصوصية وتوجيه البيانات الحساسة والنطاقات المسموحة للمتصفح المعزول.
                      </p>
                    </div>

                    {modelsData && (
                      <div className="s-settings-group">
                        <div className="s-settings-header">
                          <div className="text-xs font-semibold">سياسات البيانات والنماذج</div>
                        </div>
                        <div className="s-settings-row">
                          <div>
                            <div className="text-sm font-medium">السماح بالنماذج السحابية للبيانات الحساسة</div>
                            <div className="text-xs mt-0.5" style={{ color: 'var(--s-secondary)' }}>
                              عند الإيقاف، تُقتصر الطلبات الحساسة على النماذج المحلية فقط.
                            </div>
                          </div>
                          <Switch
                            checked={modelsData.config.policy.allow_cloud_for_sensitive}
                            onCheckedChange={(v) => savePolicy({ allow_cloud_for_sensitive: v })}
                          />
                        </div>
                        <div className="s-settings-row">
                          <div>
                            <div className="text-sm font-medium">حظر النماذج المجانية</div>
                            <div className="text-xs mt-0.5" style={{ color: 'var(--s-secondary)' }}>
                              منع التوجيه إلى طبقات مجانية قد تستخدم محادثاتك في التدريب.
                            </div>
                          </div>
                          <Switch
                            checked={modelsData.config.policy.forbid_free_tier}
                            onCheckedChange={(v) => savePolicy({ forbid_free_tier: v })}
                          />
                        </div>
                      </div>
                    )}

                    <div className="s-settings-group">
                      <div className="s-settings-header">
                        <div className="text-xs font-semibold">قائمة النطاقات المسموحة للمتصفح</div>
                        <div className="text-xs mt-0.5" style={{ color: 'var(--s-secondary)' }}>
                          أدخل نطاقاً واحداً في كل سطر (يظل الوصول للشبكة الداخلية محظوراً دائماً).
                        </div>
                      </div>
                      <div className="p-5 space-y-3">
                        <textarea
                          rows={5}
                          value={allowlistText}
                          onChange={(e) => setAllowlistText(e.target.value)}
                          placeholder={'google.com\nlinkedin.com\nwhatsapp.com'}
                          dir="ltr"
                          className="w-full p-3 text-sm s-input font-mono"
                        />
                        <div className="flex justify-end">
                          <Button
                            size="sm"
                            onClick={async () => {
                              await apiFetch('/v1/browser/allowlist', { method: 'POST', body: JSON.stringify({ domains: allowlistText.split('\n').filter(Boolean) }) });
                              notify('تم حفظ قائمة النطاقات المسموحة');
                            }}
                          >
                            حفظ القائمة
                          </Button>
                        </div>
                      </div>
                    </div>
                  </>
                )}

                {/* 5. SECURITY & DEVICES */}
                {section === 'security' && (
                  <>
                    <div className="pb-5 border-b" style={{ borderColor: 'var(--s-border)' }}>
                      <h1 className="text-xl font-semibold tracking-tight">الأمان والأجهزة</h1>
                      <p className="text-xs mt-1" style={{ color: 'var(--s-secondary)' }}>
                        إدارة الإيقاف الطارئ، الأجهزة المقترنة بتطبيق الجوال، وصلاحيات الوصول عبر المتصفح.
                      </p>
                    </div>

                    {/* Emergency Kill Switch */}
                    <div
                      className="s-settings-group"
                      style={killActive ? { borderColor: 'color-mix(in oklch, var(--destructive) 45%, transparent)' } : undefined}
                    >
                      <div className="s-settings-row">
                        <div>
                          <div className="flex items-center gap-2">
                            <span className="text-sm font-semibold">الإيقاف الطارئ (Kill Switch)</span>
                            <Badge variant={killActive ? 'destructive' : 'secondary'}>
                              {killActive ? 'مُوقَف' : 'يعمل بشكل طبيعي'}
                            </Badge>
                          </div>
                          <div className="text-xs mt-1" style={{ color: 'var(--s-secondary)' }}>
                            يوقف جميع عمليات الوكيل فوراً ويلغي المهام والموافقات المعلّقة.
                          </div>
                        </div>
                        <Button
                          size="sm"
                          variant={killActive ? 'default' : 'destructive'}
                          onClick={async () => {
                            const next = !killActive;
                            await apiFetch('/v1/security/kill-switch', { method: 'POST', body: JSON.stringify({ active: next }) });
                            setKillActive(next);
                            notify(next ? 'تم تفعيل الإيقاف الفوري' : 'تمت إعادة تشغيل الوكيل');
                          }}
                        >
                          {killActive ? 'إعادة التفعيل' : 'إيقاف فوري'}
                        </Button>
                      </div>
                    </div>

                    {/* One-Click Database & Config Backup */}
                    <div className="s-settings-group">
                      <div className="s-settings-row">
                        <div>
                          <div className="text-sm font-semibold">النسخ الاحتياطي الفوري (Backup ZIP)</div>
                          <div className="text-xs mt-1" style={{ color: 'var(--s-secondary)' }}>
                            تنزيل نسخة متسقة وآمنة من قاعدة البيانات والذاكرة والروتين وإعدادات النماذج قبل أي تحديث.
                          </div>
                        </div>
                        <a
                          href="/v1/system/backup"
                          className="inline-flex items-center gap-1.5 px-3.5 py-2 text-xs font-medium rounded-md border"
                          style={{ borderColor: 'var(--s-border)', background: 'var(--s-canvas)' }}
                        >
                          <Download className="w-3.5 h-3.5" />
                          تنزيل النسخة
                        </a>
                      </div>
                    </div>

                    {/* Paired Devices */}
                    <div className="s-settings-group">
                      <div className="s-settings-header flex items-center justify-between">
                        <div>
                          <div className="text-xs font-semibold">الأجهزة المقترنة (Android Client)</div>
                          <div className="text-xs mt-0.5" style={{ color: 'var(--s-secondary)' }}>اربط جوالك عبر رمز QR أو ألغِ صلاحية أي جهاز فوراً.</div>
                        </div>
                        <Button
                          size="sm"
                          variant="secondary"
                          onClick={async () => {
                            const r = await apiFetch<{ code: string }>('/v1/web/pairing-code', { method: 'POST' });
                            setPairingCode(r.code);
                          }}
                        >
                          ربط جهاز جديد
                        </Button>
                      </div>
                      {pairingCode && (
                        <div className="p-5 border-b" style={{ borderColor: 'var(--s-border)' }}>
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
                        </div>
                      )}
                      {devices.length === 0 ? (
                        <div className="p-6 text-center text-xs" style={{ color: 'var(--s-muted)' }}>
                          لا توجد أجهزة مقترنة حالياً.
                        </div>
                      ) : (
                        <div>
                          {devices.map((d) => (
                            <div key={d.id} className="s-settings-row">
                              <div>
                                <div className="text-sm font-medium">{d.name}</div>
                                <div className="text-xs mt-0.5" style={{ color: 'var(--s-muted)' }}>
                                  {d.revoked_at ? 'تم إلغاء الوصول' : 'متصل ومصرّح له'}
                                </div>
                              </div>
                              {!d.revoked_at ? (
                                <Button
                                  size="sm"
                                  variant="destructive"
                                  onClick={async () => {
                                    await apiFetch(`/v1/security/devices/${d.id}/revoke`, { method: 'POST' });
                                    notify('تم إلغاء صلاحية الجهاز');
                                    loadAll();
                                  }}
                                >
                                  إلغاء الوصول
                                </Button>
                              ) : (
                                <Badge variant="secondary">ملغى</Badge>
                              )}
                            </div>
                          ))}
                        </div>
                      )}
                    </div>

                    {/* Web Client Sharing */}
                    <div className="s-settings-group">
                      <div className="s-settings-header">
                        <div className="text-xs font-semibold">الوصول عن بُعد (Web Client)</div>
                      </div>
                      <div className="s-settings-row">
                        <div>
                          <div className="text-sm font-medium">إتاحة واجهة الويب لأجهزتك</div>
                          <div className="text-xs mt-0.5" style={{ color: 'var(--s-secondary)' }}>
                            السماح بالدخول لنسخة Client عبر الشبكة المحلية أو نفق Cloudflare.
                          </div>
                        </div>
                        <Switch
                          checked={webClientSharing}
                          onCheckedChange={setWebClientSharing}
                        />
                      </div>
                      <div className="s-settings-row">
                        <input
                          value={publicUrl}
                          onChange={(e) => setPublicUrl(e.target.value)}
                          placeholder="https://sanad.yourdomain.com (اختياري)"
                          dir="ltr"
                          className="flex-1 px-3 py-2 text-xs s-input font-mono"
                        />
                        <Button
                          size="sm"
                          onClick={async () => {
                            await apiFetch('/v1/setup/preferences', {
                              method: 'POST',
                              body: JSON.stringify({
                                language: setupStatus?.language || 'ar',
                                web_client_sharing: webClientSharing,
                                public_url: publicUrl.trim(),
                              }),
                            });
                            notify('تم حفظ إعدادات الوصول');
                          }}
                        >
                          حفظ
                        </Button>
                      </div>
                    </div>
                  </>
                )}

                {/* 6. ACCOUNT & UPDATES */}
                {section === 'profile' && (
                  <>
                    <div className="flex items-start justify-between gap-4 pb-5 border-b" style={{ borderColor: 'var(--s-border)' }}>
                      <div>
                        <h1 className="text-xl font-semibold tracking-tight">الحساب والتحديثات</h1>
                        <p className="text-xs mt-1" style={{ color: 'var(--s-secondary)' }}>
                          إدارة حساب المدير، كلمة المرور، وإصدار النظام والتحديثات.
                        </p>
                      </div>
                      <Button
                        size="sm"
                        variant="destructive"
                        onClick={async () => {
                          await apiFetch('/v1/auth/logout', { method: 'POST' });
                          setAuthState('login');
                        }}
                      >
                        <LogOut data-icon="inline-start" />
                        <span>تسجيل الخروج</span>
                      </Button>
                    </div>

                    {/* System Doctor Diagnostics */}
                    <SystemDoctorPanel
                      onNavigateTab={(actionTab) => {
                        if (actionTab === 'settings:models') setSection('models');
                        else if (actionTab === 'settings:devices') setSection('security');
                        else if (actionTab === 'accounts') setSection('integrations');
                      }}
                    />

                    {/* Admin Profile */}
                    <div className="s-settings-group">
                      <div className="s-settings-header">
                        <div className="text-xs font-semibold">بيانات حساب المدير</div>
                      </div>
                      <div className="p-5 space-y-4">
                        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                          <div className="space-y-1.5">
                            <label className="block text-xs font-medium" style={{ color: 'var(--s-secondary)' }}>الاسم الظاهر</label>
                            <input value={adminDisplayName} onChange={(e) => setAdminDisplayName(e.target.value)} placeholder="اسمك الشخصي" className="w-full px-3 py-2 text-sm s-input" />
                          </div>
                          <div className="space-y-1.5">
                            <label className="block text-xs font-medium" style={{ color: 'var(--s-secondary)' }}>اسم المستخدم</label>
                            <input value={adminUsername} onChange={(e) => setAdminUsername(e.target.value)} dir="ltr" className="w-full px-3 py-2 text-sm s-input font-mono" />
                          </div>
                        </div>
                        <div className="flex justify-end">
                          <Button
                            size="sm"
                            onClick={async () => {
                              await apiFetch('/v1/admin/profile', {
                                method: 'PUT',
                                body: JSON.stringify({ display_name: adminDisplayName, username: adminUsername }),
                              });
                              notify('تم تحديث بيانات الحساب');
                            }}
                          >
                            حفظ التغييرات
                          </Button>
                        </div>
                      </div>
                    </div>

                    {/* Change Password */}
                    <div className="s-settings-group">
                      <div className="s-settings-header">
                        <div className="text-xs font-semibold">تغيير كلمة المرور</div>
                      </div>
                      <div className="p-5 space-y-4">
                        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                          <div className="space-y-1.5">
                            <label className="block text-xs font-medium" style={{ color: 'var(--s-secondary)' }}>كلمة المرور الحالية</label>
                            <input type="password" value={currentPw} onChange={(e) => setCurrentPw(e.target.value)} dir="ltr" className="w-full px-3 py-2 text-sm s-input font-mono" />
                          </div>
                          <div className="space-y-1.5">
                            <label className="block text-xs font-medium" style={{ color: 'var(--s-secondary)' }}>كلمة المرور الجديدة (8 أحرف فأكثر)</label>
                            <input type="password" value={newPw} onChange={(e) => setNewPw(e.target.value)} dir="ltr" className="w-full px-3 py-2 text-sm s-input font-mono" />
                          </div>
                        </div>
                        <div className="flex justify-end">
                          <Button
                            size="sm"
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
                          >
                            تحديث كلمة المرور
                          </Button>
                        </div>
                      </div>
                    </div>

                    {/* System Version & Direct Updates */}
                    <div className="s-settings-group">
                      <div className="s-settings-row">
                        <div>
                          <div className="text-sm font-semibold">إصدار النظام والتحديثات</div>
                          <div className="text-xs mt-0.5 font-mono" dir="ltr" style={{ color: 'var(--s-secondary)' }}>
                            Sanad v{adminVersion} · DeloNest/Sanad
                          </div>
                        </div>
                        <Button
                          size="sm"
                          variant="secondary"
                          onClick={async () => {
                            try {
                              const info = await apiFetch<any>('/v1/system/update-check');
                              setUpdateInfo(info);
                              notify(info.update_available ? `يتوفر تحديث جديد v${info.latest_version}` : 'النظام على أحدث إصدار');
                            } catch (e: any) {
                              notify(e.message || 'تعذر فحص التحديثات');
                            }
                          }}
                        >
                          <RefreshCw data-icon="inline-start" />
                          <span>فحص التحديثات</span>
                        </Button>
                      </div>

                      {updateInfo?.update_available && (
                        <div className="s-settings-row" style={{ background: 'var(--s-success-bg)' }}>
                          <div>
                            <div className="text-sm font-semibold" style={{ color: 'var(--s-success)' }}>
                              يتوفر إصدار جديد: v{updateInfo.latest_version}
                            </div>
                            <div className="text-xs mt-0.5" style={{ color: 'var(--s-secondary)' }}>
                              {(updateInfo as any).can_direct_update
                                ? 'يمكنك التحديث المباشر الآن دون الحاجة لتحميل يدوي.'
                                : 'يمكنك التحديث عبر سحب أحدث صورة Docker أو من صفحة الإصدارات.'}
                            </div>
                          </div>
                          {(updateInfo as any).can_direct_update ? (
                            <Button
                              size="sm"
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
                            >
                              تحديث الآن
                            </Button>
                          ) : (
                            <a href={updateInfo.release_url} target="_blank" rel="noreferrer" className="px-3.5 py-1.5 text-xs s-btn-primary shrink-0">
                              عرض الإصدار
                            </a>
                          )}
                        </div>
                      )}

                      {!((updateInfo as any)?.can_direct_update) && (
                        <div className="px-5 py-3 border-t text-xs font-mono" dir="ltr" style={{ borderColor: 'var(--s-border)', color: 'var(--s-muted)', background: 'var(--s-canvas)' }}>
                          docker compose pull &amp;&amp; docker compose up -d
                        </div>
                      )}
                    </div>
                  </>
                )}
              </div>
            </div>
          </div>
        )}
      </main>

      {/* INTEGRATION CONFIGURATION MODAL */}
      {activeIntegration && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center p-4"
          style={{ background: 'color-mix(in oklch, var(--shadow-color) 65%, transparent)' }}
        >
          <div className="s-card p-6 max-w-md w-full space-y-5" style={{ boxShadow: 'var(--shadow-lg)' }}>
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

      <CommandPalette
        open={cmdkOpen}
        onClose={() => setCmdkOpen(false)}
        isDark={theme === 'dark'}
        items={[
          { id: 'act-new', group: 'إجراءات سريعة', label: 'محادثة جديدة', keywords: 'new chat', icon: 'new', onSelect: () => { setSection('chat'); openConversation(null); } },
          { id: 'act-theme', group: 'إجراءات سريعة', label: theme === 'dark' ? 'التبديل إلى الوضع الفاتح' : 'التبديل إلى الوضع الداكن', keywords: 'theme dark light', icon: 'theme', onSelect: toggleTheme },
          { id: 'act-doctor', group: 'إجراءات سريعة', label: 'فحص النظام (System Doctor)', keywords: 'doctor health diagnostics', icon: 'doctor', onSelect: () => setSection('security') },
          { id: 'act-backup', group: 'إجراءات سريعة', label: 'تصدير نسخة احتياطية ZIP', keywords: 'backup export sqlite', icon: 'backup', onSelect: () => { window.open('/v1/system/backup', '_blank'); } },
          { id: 'nav-home', group: 'الأقسام', label: 'الرئيسية', keywords: 'home dashboard', icon: 'home', onSelect: () => setSection('home') },
          { id: 'nav-chat', group: 'الأقسام', label: 'المحادثة', keywords: 'chat', icon: 'chat', onSelect: () => setSection('chat') },
          { id: 'nav-email', group: 'الأقسام', label: 'البريد الإلكتروني', keywords: 'email gmail outlook', icon: 'email', onSelect: () => setSection('email') },
          { id: 'nav-jobs', group: 'الأقسام', label: 'الوظائف والسيرة الذاتية', keywords: 'jobs linkedin cv', icon: 'jobs', onSelect: () => setSection('jobs') },
          { id: 'nav-tasks', group: 'الأقسام', label: 'المهام والروتين والمهارات', keywords: 'tasks routines skills', icon: 'tasks', onSelect: () => setSection('tasks') },
          { id: 'nav-files', group: 'الأقسام', label: 'الملفات والمستندات', keywords: 'files pdf office', icon: 'files', onSelect: () => setSection('files') },
          { id: 'nav-browser', group: 'الأقسام', label: 'المتصفح المعزول', keywords: 'browser playwright', icon: 'browser', onSelect: () => setSection('browser') },
          { id: 'nav-models', group: 'الإعدادات', label: 'مزودو النماذج', keywords: 'models llm ollama omniroute', icon: 'models', onSelect: () => setSection('models') },
          { id: 'nav-integrations', group: 'الأقسام', label: 'التطبيقات والربط', keywords: 'apps integrations whatsapp telegram instagram facebook tiktok oauth', icon: 'integrations', onSelect: () => setSection('integrations') },
          { id: 'nav-search', group: 'الإعدادات', label: 'البحث في الويب', keywords: 'search searxng tavily brave duckduckgo', icon: 'browser', onSelect: () => setSection('search') },
          { id: 'nav-imap', group: 'الإعدادات', label: 'البريد المتعدد (IMAP)', keywords: 'email imap smtp advanced', icon: 'email', onSelect: () => setSection('advanced_email') },
          { id: 'nav-permissions', group: 'الإعدادات', label: 'الصلاحيات والموافقات', keywords: 'permissions hitl', icon: 'permissions', onSelect: () => setSection('permissions') },
          { id: 'nav-preferences', group: 'الإعدادات', label: 'المظهر والذاكرة والتفضيلات', keywords: 'glass theme bento font cairo memory preferences', icon: 'preferences', onSelect: () => setSection('preferences') },
          { id: 'nav-security', group: 'الإعدادات', label: 'الأمان وإقران أندرويد', keywords: 'security passkey qr android', icon: 'security', onSelect: () => setSection('security') },
          { id: 'nav-profile', group: 'الإعدادات', label: 'الملف الشخصي', keywords: 'profile password', icon: 'profile', onSelect: () => setSection('profile') },
        ] satisfies CommandItem[]}
      />

      <ArtifactDrawer artifact={activeArtifact} onClose={() => setActiveArtifact(null)} />

      {toast && (
        <div className="fixed bottom-6 left-1/2 -translate-x-1/2 px-5 py-2.5 text-sm s-btn-primary z-50">
          {toast}
        </div>
      )}
    </div>
  );
}
