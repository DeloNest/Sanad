import { useMemo, useState } from 'react';
import { CheckCircle2, ChevronDown, ChevronUp, Loader2, RefreshCw, Search, ShieldCheck, XCircle } from 'lucide-react';
import { apiFetch } from '../api';
import { BrandLogo } from './BrandLogos';

export interface SavedModelEntry {
  provider: string;
  base_url: string;
  model: string;
  api_key?: string;
  timeout_s?: number;
}

export interface ProviderPreset {
  id: string;
  name: string;
  subtitle: string;
  provider: string;
  base_url: string;
  requires_key: boolean;
  is_local?: boolean;
  is_custom?: boolean;
  key_placeholder?: string;
  recommended: string[];
  curated: string[];
}

export const MODEL_GALLERY_PRESETS: ProviderPreset[] = [
  {
    id: 'deepseek',
    name: 'DeepSeek',
    subtitle: 'اقتصادي وقوي بالعربية',
    provider: 'openai_compat',
    base_url: 'https://api.deepseek.com/v1',
    requires_key: true,
    key_placeholder: 'sk-...',
    recommended: ['deepseek-chat', 'deepseek-reasoner'],
    curated: ['deepseek-chat', 'deepseek-reasoner'],
  },
  {
    id: 'anthropic',
    name: 'Claude',
    subtitle: 'أفضل صياغة وبرمجة',
    provider: 'anthropic',
    base_url: 'https://api.anthropic.com/v1',
    requires_key: true,
    key_placeholder: 'sk-ant-...',
    recommended: ['claude-sonnet-4-5', 'claude-haiku-4-5'],
    curated: ['claude-sonnet-4-5', 'claude-opus-4-1', 'claude-haiku-4-5'],
  },
  {
    id: 'openai',
    name: 'OpenAI',
    subtitle: 'GPT-4.1 و o3',
    provider: 'openai_compat',
    base_url: 'https://api.openai.com/v1',
    requires_key: true,
    key_placeholder: 'sk-...',
    recommended: ['gpt-4.1', 'gpt-4.1-mini'],
    curated: ['gpt-4.1', 'gpt-4.1-mini', 'gpt-4o', 'o3-mini'],
  },
  {
    id: 'gemini',
    name: 'Google Gemini',
    subtitle: 'سياق ضخم وسرعة عالية',
    provider: 'gemini',
    base_url: 'https://generativelanguage.googleapis.com/v1beta/openai/',
    requires_key: true,
    key_placeholder: 'AIza...',
    recommended: ['gemini-2.5-pro', 'gemini-2.5-flash'],
    curated: ['gemini-2.5-pro', 'gemini-2.5-flash', 'gemini-2.0-flash'],
  },
  {
    id: 'openrouter',
    name: 'OpenRouter',
    subtitle: 'بوابة موحّدة لمئات النماذج',
    provider: 'openai_compat',
    base_url: 'https://openrouter.ai/api/v1',
    requires_key: true,
    key_placeholder: 'sk-or-...',
    recommended: ['openrouter/auto'],
    curated: ['openrouter/auto', 'anthropic/claude-sonnet-4.5', 'google/gemini-2.5-flash', 'deepseek/deepseek-chat'],
  },
  {
    id: 'groq',
    name: 'Groq',
    subtitle: 'سرعة استجابة فائقة',
    provider: 'openai_compat',
    base_url: 'https://api.groq.com/openai/v1',
    requires_key: true,
    key_placeholder: 'gsk_...',
    recommended: ['llama-3.3-70b-versatile'],
    curated: ['llama-3.3-70b-versatile', 'llama-3.1-8b-instant', 'deepseek-r1-distill-llama-70b'],
  },
  {
    id: 'mistral',
    name: 'Mistral AI',
    subtitle: 'نماذج أوروبية متوازنة',
    provider: 'openai_compat',
    base_url: 'https://api.mistral.ai/v1',
    requires_key: true,
    key_placeholder: '...',
    recommended: ['mistral-large-latest', 'mistral-small-latest'],
    curated: ['mistral-large-latest', 'mistral-medium-latest', 'mistral-small-latest'],
  },
  {
    id: 'xai',
    name: 'xAI Grok',
    subtitle: 'تحليل ومعرفة لحظية',
    provider: 'openai_compat',
    base_url: 'https://api.x.ai/v1',
    requires_key: true,
    key_placeholder: 'xai-...',
    recommended: ['grok-3', 'grok-3-mini'],
    curated: ['grok-3', 'grok-3-mini'],
  },
  {
    id: 'ollama',
    name: 'Ollama (محلي)',
    subtitle: 'خصوصية 100% بدون مفتاح',
    provider: 'ollama',
    base_url: 'http://localhost:11434/v1',
    requires_key: false,
    is_local: true,
    recommended: ['qwen2.5:7b'],
    curated: ['qwen2.5:7b', 'llama3.2', 'gemma3:4b'],
  },
  {
    id: 'lmstudio',
    name: 'LM Studio (محلي)',
    subtitle: 'خادم محلي بدون مفتاح',
    provider: 'openai_compat',
    base_url: 'http://localhost:1234/v1',
    requires_key: false,
    is_local: true,
    recommended: ['local-model'],
    curated: ['local-model'],
  },
  {
    id: 'omniroute',
    name: 'OmniRoute',
    subtitle: 'بوابة اشتراكات محلية',
    provider: 'openai_compat',
    base_url: 'http://localhost:20128/v1',
    requires_key: false,
    is_local: true,
    recommended: ['auto'],
    curated: ['auto'],
  },
  {
    id: 'custom',
    name: 'مزود مخصص',
    subtitle: 'أي API متوافق مع OpenAI',
    provider: 'openai_compat',
    base_url: '',
    requires_key: true,
    is_custom: true,
    key_placeholder: 'API Key (اختياري للمحلي)',
    recommended: [],
    curated: [],
  },
];

interface Props {
  mode?: 'wizard' | 'settings';
  initialProviderId?: string;
  submitLabel?: string;
  busy?: boolean;
  onSave: (entries: SavedModelEntry[], isCloud: boolean) => Promise<void>;
  onSkip?: () => void;
  onCancel?: () => void;
}

export function ModelProviderPicker({
  mode = 'settings',
  initialProviderId,
  submitLabel,
  busy = false,
  onSave,
  onSkip,
  onCancel,
}: Props) {
  const [selectedId, setSelectedId] = useState<string>(initialProviderId || '');
  const [apiKey, setApiKey] = useState('');
  const [baseUrl, setBaseUrl] = useState('');
  const [showAdvancedUrl, setShowAdvancedUrl] = useState(false);
  const [manualModel, setManualModel] = useState('');

  const [testing, setTesting] = useState(false);
  const [statusKind, setStatusKind] = useState<'idle' | 'ok' | 'err'>('idle');
  const [statusMsg, setStatusMsg] = useState('');
  const [availableModels, setAvailableModels] = useState<string[]>([]);
  const [selectedModels, setSelectedModels] = useState<string[]>([]);
  const [modelFilter, setModelFilter] = useState('');

  const preset = useMemo(
    () => MODEL_GALLERY_PRESETS.find((p) => p.id === selectedId) || null,
    [selectedId]
  );

  function pickProvider(p: ProviderPreset) {
    setSelectedId(p.id);
    setBaseUrl(p.base_url);
    setShowAdvancedUrl(Boolean(p.is_local || p.is_custom));
    setApiKey('');
    setAvailableModels(p.curated);
    setSelectedModels(p.recommended.slice(0, 2));
    setManualModel('');
    setModelFilter('');
    setStatusKind('idle');
    setStatusMsg('');
  }

  function pickBestDefaults(list: string[], p: ProviderPreset): string[] {
    const matched = p.recommended.filter((r) =>
      list.some((m) => m.toLowerCase() === r.toLowerCase() || m.toLowerCase().includes(r.toLowerCase()))
    );
    if (matched.length > 0) {
      return matched.map(
        (r) => list.find((m) => m.toLowerCase() === r.toLowerCase()) || list.find((m) => m.toLowerCase().includes(r.toLowerCase())) || r
      );
    }
    return list.slice(0, Math.min(2, list.length));
  }

  async function testAndFetch() {
    if (!preset) return;
    const effUrl = baseUrl.trim() || preset.base_url;
    if (!effUrl) {
      setStatusKind('err');
      setStatusMsg('أدخل رابط المزود (Base URL) أولاً');
      return;
    }
    if (preset.requires_key && !preset.is_local && !apiKey.trim()) {
      setStatusKind('err');
      setStatusMsg(`أدخل مفتاح API الخاص بـ ${preset.name} أولاً`);
      return;
    }

    setTesting(true);
    setStatusKind('idle');
    setStatusMsg('');
    try {
      // الخطوة 1: جلب النماذج المتاحة مباشرة من المزود
      let liveModels: string[] = [];
      let fetchError = '';
      try {
        const res = await apiFetch<{ ok: boolean; models: string[]; error?: string }>('/v1/web/models/fetch', {
          method: 'POST',
          body: JSON.stringify({ base_url: effUrl, api_key: apiKey.trim() || undefined }),
        });
        if (res.ok && Array.isArray(res.models) && res.models.length > 0) {
          liveModels = res.models;
        } else if (res.error) {
          fetchError = res.error;
        }
      } catch (e: any) {
        fetchError = e?.message || '';
      }

      if (liveModels.length > 0) {
        setAvailableModels(liveModels);
        const best = pickBestDefaults(liveModels, preset);
        setSelectedModels(best);
        setStatusKind('ok');
        setStatusMsg(`الاتصال ناجح ✓ — تم اكتشاف ${liveModels.length} نموذج متاح واخترنا لك الأفضل تلقائياً`);
        return;
      }

      // الخطوة 2: إذا لم يرجع المزود قائمة (مثل بعض بوابات Anthropic)، نفحص الاتصال بالنموذج الموصى به
      const probeModel = selectedModels[0] || manualModel.trim() || preset.recommended[0] || preset.curated[0] || '';
      if (!probeModel) {
        setStatusKind('err');
        setStatusMsg(fetchError || 'تعذر جلب النماذج — اكتب اسم النموذج يدوياً');
        return;
      }
      const testRes = await apiFetch<{ ok: boolean; latency_ms?: number; error?: string }>('/v1/web/models/test', {
        method: 'POST',
        body: JSON.stringify({
          base_url: effUrl,
          model: probeModel,
          api_key: apiKey.trim() || undefined,
        }),
      });
      if (testRes.ok) {
        const fallbackList = preset.curated.length > 0 ? preset.curated : [probeModel];
        setAvailableModels(fallbackList);
        if (selectedModels.length === 0) setSelectedModels(pickBestDefaults(fallbackList, preset));
        setStatusKind('ok');
        setStatusMsg(
          `الاتصال ناجح ✓${testRes.latency_ms ? ` (${testRes.latency_ms}ms)` : ''} — جاهز لحفظ النماذج المختارة`
        );
      } else {
        setStatusKind('err');
        setStatusMsg(testRes.error || fetchError || 'تعذر الاتصال — تأكد من صحة مفتاح API');
      }
    } catch (e: any) {
      setStatusKind('err');
      setStatusMsg(e?.message || 'فشل اختبار الاتصال');
    } finally {
      setTesting(false);
    }
  }

  function toggleModel(m: string) {
    setSelectedModels((prev) =>
      prev.includes(m) ? prev.filter((x) => x !== m) : prev.length < 8 ? [...prev, m] : prev
    );
  }

  async function handleSubmit() {
    if (!preset) return;
    const effUrl = baseUrl.trim() || preset.base_url;
    const chosen = [...selectedModels];
    if (manualModel.trim() && !chosen.includes(manualModel.trim())) {
      chosen.unshift(manualModel.trim());
    }
    if (chosen.length === 0 && preset.recommended.length > 0) {
      chosen.push(preset.recommended[0]);
    }
    if (!effUrl || chosen.length === 0) {
      setStatusKind('err');
      setStatusMsg('اختر نموذجاً واحداً على الأقل أو اكتبه يدوياً');
      return;
    }

    const entries: SavedModelEntry[] = chosen.map((m) => ({
      provider: preset.provider,
      base_url: effUrl,
      model: m,
      api_key: apiKey.trim() || undefined,
      timeout_s: 60,
    }));
    await onSave(entries, !preset.is_local);
  }

  const filteredModels = useMemo(() => {
    const q = modelFilter.trim().toLowerCase();
    if (!q) return availableModels;
    return availableModels.filter((m) => m.toLowerCase().includes(q));
  }, [availableModels, modelFilter]);

  return (
    <div className="space-y-4">
      {/* Gallery of Official Brand Provider Cards */}
      {!preset ? (
        <div className="space-y-3">
          <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 gap-2.5">
            {MODEL_GALLERY_PRESETS.map((p) => (
              <button
                key={p.id}
                type="button"
                onClick={() => pickProvider(p)}
                className="s-card s-card-interactive p-3.5 text-center flex flex-col items-center gap-2 cursor-pointer"
              >
                <div className="size-10 rounded-xl flex items-center justify-center shadow-sm">
                  <BrandLogo id={p.id} size={32} />
                </div>
                <div className="text-xs font-bold leading-tight">{p.name}</div>
                <div className="text-[11px] leading-tight" style={{ color: 'var(--s-muted)' }}>
                  {p.subtitle}
                </div>
              </button>
            ))}
          </div>

          <div className="flex items-center justify-between pt-2">
            {onSkip ? (
              <button type="button" onClick={onSkip} className="text-xs px-3 py-2 cursor-pointer" style={{ color: 'var(--s-muted)' }}>
                تخطي الآن والإعداد لاحقاً
              </button>
            ) : <span />}
            {onCancel && (
              <button type="button" onClick={onCancel} className="s-btn-ghost text-xs px-4 py-2 cursor-pointer">
                إلغاء
              </button>
            )}
          </div>
        </div>
      ) : (
        /* Clean Focused Connection View for Chosen Provider */
        <div className="s-card p-5 space-y-4">
          <div className="flex items-center justify-between gap-3">
            <div className="flex items-center gap-3">
              <div className="size-11 rounded-2xl flex items-center justify-center shrink-0">
                <BrandLogo id={preset.id} size={34} />
              </div>
              <div className="text-right">
                <div className="text-sm font-extrabold">{preset.name}</div>
                <div className="text-xs" style={{ color: 'var(--s-secondary)' }}>
                  {preset.subtitle}
                </div>
              </div>
            </div>
            <button
              type="button"
              onClick={() => setSelectedId('')}
              className="s-btn-ghost text-xs px-3 py-1.5 cursor-pointer"
            >
              تغيير المزود
            </button>
          </div>

          {/* API Key Input (centered, Cairo-friendly) */}
          <div className="space-y-1.5">
            <label className="block text-xs font-medium text-center" style={{ color: 'var(--s-secondary)' }}>
              {preset.is_local ? 'مفتاح API (اختياري للخوادم المحلية)' : `مفتاح API الخاص بـ ${preset.name}`}
            </label>
            <input
              type="password"
              value={apiKey}
              onChange={(e) => setApiKey(e.target.value)}
              placeholder={preset.key_placeholder || 'اختياري'}
              className="w-full px-4 py-2.5 text-sm s-input text-center"
            />
            <div className="flex items-center justify-center gap-1 text-[11px]" style={{ color: 'var(--s-muted)' }}>
              <ShieldCheck className="w-3.5 h-3.5" style={{ color: 'var(--s-success)' }} />
              <span>يُحفظ مشفّراً محلياً على جهازك فقط</span>
            </div>
          </div>

          {/* Base URL: hidden by default for cloud providers */}
          {preset.is_local || preset.is_custom || showAdvancedUrl ? (
            <div className="space-y-1.5">
              <div className="flex items-center justify-between">
                <span className="text-[11px]" style={{ color: 'var(--s-muted)' }}>نقطة الاتصال (Base URL)</span>
                {!preset.is_local && !preset.is_custom && (
                  <button
                    type="button"
                    onClick={() => setShowAdvancedUrl(false)}
                    className="text-[11px] flex items-center gap-0.5 cursor-pointer"
                    style={{ color: 'var(--s-secondary)' }}
                  >
                    إخفاء <ChevronUp className="w-3 h-3" />
                  </button>
                )}
              </div>
              <input
                value={baseUrl}
                onChange={(e) => setBaseUrl(e.target.value)}
                placeholder="https://api.example.com/v1"
                className="w-full px-4 py-2 text-xs s-input text-center"
              />
            </div>
          ) : (
            <div className="text-center">
              <button
                type="button"
                onClick={() => setShowAdvancedUrl(true)}
                className="text-[11px] inline-flex items-center gap-1 opacity-75 hover:opacity-100 cursor-pointer"
                style={{ color: 'var(--s-secondary)' }}
              >
                إعدادات متقدمة (تعديل Base URL) <ChevronDown className="w-3 h-3" />
              </button>
            </div>
          )}

          {/* Merged 1-Click Test & Fetch Button */}
          <button
            type="button"
            disabled={testing}
            onClick={testAndFetch}
            className="w-full py-2.5 px-4 text-xs sm:text-sm s-btn-ghost flex items-center justify-center gap-2 cursor-pointer"
          >
            {testing ? <Loader2 className="w-4 h-4 animate-spin" /> : <RefreshCw className="w-4 h-4" />}
            <span>{testing ? 'جاري اختبار الاتصال وجلب النماذج...' : 'اختبار الاتصال وجلب النماذج'}</span>
          </button>

          {/* Status Banner */}
          {statusKind !== 'idle' && (
            <div
              className="px-3.5 py-2.5 rounded-xl text-xs flex items-center justify-center gap-2 text-center font-medium"
              style={{
                background: statusKind === 'ok' ? 'var(--s-success-bg)' : 'var(--s-danger-bg)',
                color: statusKind === 'ok' ? 'var(--s-success)' : 'var(--s-danger)',
              }}
            >
              {statusKind === 'ok' ? <CheckCircle2 className="w-4 h-4 shrink-0" /> : <XCircle className="w-4 h-4 shrink-0" />}
              <span>{statusMsg}</span>
            </div>
          )}

          {/* Model Selection Pills (Smart Default + Multi-Select) */}
          {(availableModels.length > 0 || preset.is_custom) && (
            <div className="space-y-2.5 pt-2 border-t" style={{ borderColor: 'var(--s-border)' }}>
              <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                <span className="font-semibold">
                  النماذج المختارة ({selectedModels.length})
                </span>
                {availableModels.length > 1 && (
                  <div className="flex items-center gap-2">
                    <button
                      type="button"
                      onClick={() => setSelectedModels(pickBestDefaults(availableModels, preset))}
                      className="text-[11px] underline cursor-pointer"
                      style={{ color: 'var(--s-accent)' }}
                    >
                      الأفضل تلقائياً
                    </button>
                    <button
                      type="button"
                      onClick={() => setSelectedModels(availableModels.slice(0, 8))}
                      className="text-[11px] underline cursor-pointer"
                      style={{ color: 'var(--s-secondary)' }}
                    >
                      إضافة الكل (حتى 8)
                    </button>
                  </div>
                )}
              </div>

              {availableModels.length > 8 && (
                <div className="relative">
                  <Search className="w-3.5 h-3.5 absolute right-3 top-1/2 -translate-y-1/2" style={{ color: 'var(--s-muted)' }} />
                  <input
                    value={modelFilter}
                    onChange={(e) => setModelFilter(e.target.value)}
                    placeholder="ابحث داخل النماذج المتاحة..."
                    className="w-full pr-8 pl-3 py-1.5 text-xs s-input text-center"
                  />
                </div>
              )}

              {availableModels.length > 0 && (
                <div className="flex flex-wrap gap-1.5 max-h-36 overflow-y-auto py-0.5 justify-center">
                  {filteredModels.slice(0, 48).map((m) => {
                    const active = selectedModels.includes(m);
                    return (
                      <button
                        key={m}
                        type="button"
                        onClick={() => toggleModel(m)}
                        className="px-3 py-1 rounded-full text-xs cursor-pointer transition-all"
                        style={{
                          background: active ? 'var(--primary)' : 'var(--secondary)',
                          color: active ? 'var(--primary-foreground)' : 'var(--foreground)',
                          border: `1px solid ${active ? 'transparent' : 'var(--s-border)'}`,
                          fontWeight: active ? 700 : 500,
                        }}
                      >
                        {m}
                      </button>
                    );
                  })}
                </div>
              )}

              <input
                value={manualModel}
                onChange={(e) => setManualModel(e.target.value)}
                placeholder="أو اكتب اسم نموذج مخصص يدوياً (اختياري)"
                className="w-full px-4 py-2 text-xs s-input text-center"
              />
            </div>
          )}

          {/* Footer Actions */}
          <div className="flex flex-wrap items-center justify-between gap-2 pt-3 border-t" style={{ borderColor: 'var(--s-border)' }}>
            <div className="flex items-center gap-2">
              {onSkip && (
                <button type="button" onClick={onSkip} className="text-xs px-3 py-2 cursor-pointer" style={{ color: 'var(--s-muted)' }}>
                  تخطي
                </button>
              )}
              {onCancel && mode === 'settings' && (
                <button type="button" onClick={onCancel} className="s-btn-ghost text-xs px-4 py-2 cursor-pointer">
                  إغلاق
                </button>
              )}
            </div>
            <button
              type="button"
              disabled={busy}
              onClick={handleSubmit}
              className="s-btn-primary text-xs sm:text-sm px-6 py-2.5 cursor-pointer"
            >
              {busy ? 'جاري الحفظ...' : submitLabel || (mode === 'wizard' ? 'حفظ والمتابعة' : 'حفظ وتفعيل النماذج المختارة')}
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
