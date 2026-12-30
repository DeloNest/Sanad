import { useState } from 'react';
import { Button } from '@/components/ui/button';
import { Badge } from '@/components/ui/badge';
import { ChevronDown, ChevronUp } from 'lucide-react';
import { BrandLogo } from './components/BrandLogos';

export interface ConfiguredModelRow {
  profile: string;
  index: number;
  entry: {
    provider?: string;
    base_url: string;
    model: string;
    api_key?: string;
  };
}

export interface ModelHealthState {
  ok: boolean;
  latency_ms?: number;
  testing?: boolean;
  error?: string;
}

export function detectProviderMeta(baseUrl: string, model: string): { id: string; name: string; color: string } {
  const u = (baseUrl || '').toLowerCase();
  const m = (model || '').toLowerCase();
  if (u.startsWith('cli://claude')) return { id: 'cli_claude', name: 'Claude Code CLI', color: '#D97757' };
  if (u.startsWith('cli://opencode')) return { id: 'cli_opencode', name: 'OpenCode CLI', color: '#9CA3AF' };
  if (u.startsWith('cli://gemini')) return { id: 'cli_gemini', name: 'Gemini CLI', color: '#4285F4' };
  if (u.startsWith('cli://codex')) return { id: 'cli_codex', name: 'Codex CLI', color: '#10A37F' };
  if (u.includes('20128') || u.includes('omniroute')) return { id: 'omniroute', name: 'OmniRoute', color: '#D4A359' };
  if (u.includes('1234') || u.includes('lmstudio')) return { id: 'lmstudio', name: 'LM Studio (محلي)', color: '#9CA3AF' };
  if (u.includes(':4000') || u.includes('litellm')) return { id: 'litellm', name: 'LiteLLM Proxy', color: '#9CA3AF' };
  if (u.includes('deepseek') || m.includes('deepseek')) return { id: 'deepseek', name: 'DeepSeek', color: '#4D6BFE' };
  if (u.includes('anthropic') || m.includes('claude')) return { id: 'anthropic', name: 'Anthropic Claude', color: '#D97757' };
  if (u.includes('generativelanguage') || u.includes('gemini') || m.includes('gemini')) return { id: 'gemini', name: 'Google Gemini', color: '#4285F4' };
  if (u.includes('openai.com') || m.startsWith('gpt-') || m.startsWith('o1') || m.startsWith('o3') || m.startsWith('o4')) return { id: 'openai', name: 'OpenAI', color: '#10A37F' };
  if (u.includes('openrouter')) return { id: 'openrouter', name: 'OpenRouter', color: '#8E8A83' };
  if (u.includes('groq')) return { id: 'groq', name: 'Groq', color: '#F55036' };
  if (u.includes('x.ai') || m.includes('grok')) return { id: 'xai', name: 'xAI Grok', color: '#9CA3AF' };
  if (u.includes('mistral') || m.includes('mistral')) return { id: 'mistral', name: 'Mistral AI', color: '#F59E0B' };
  if (u.includes('together.xyz')) return { id: 'together', name: 'Together AI', color: '#9CA3AF' };
  if (u.includes('fireworks.ai')) return { id: 'fireworks', name: 'Fireworks AI', color: '#F26A4B' };
  if (u.includes('perplexity.ai')) return { id: 'perplexity', name: 'Perplexity', color: '#5CB88A' };
  if (u.includes('cerebras.ai')) return { id: 'cerebras', name: 'Cerebras', color: '#D4A359' };
  if (u.includes('dashscope') || m.startsWith('qwen-')) return { id: 'qwen', name: 'Qwen (DashScope)', color: '#9CA3AF' };
  if (u.includes('moonshot') || m.includes('kimi')) return { id: 'moonshot', name: 'Moonshot (Kimi)', color: '#9CA3AF' };
  if (u.includes('bigmodel.cn') || m.startsWith('glm-')) return { id: 'zhipu', name: 'Zhipu AI (GLM)', color: '#9CA3AF' };
  if (u.includes('11434') || u.includes('ollama') || m.includes('qwen') || m.includes('llama')) return { id: 'ollama', name: 'Ollama (محلي)', color: '#E5E7EB' };
  return { id: 'custom', name: 'مزود مخصص', color: '#9CA3AF' };
}

export function ProviderBrandIcon({ id, size = 20 }: { id: string; size?: number }) {
  return <BrandLogo id={id} size={size} />;
}

export function DesktopWindowBar() {
  return (
    <div className="pywebview-drag-region h-11 shrink-0 flex items-center justify-end px-3 gap-1.5 select-none">
      <button
        onClick={() => (window as any).pywebview?.api?.minimize?.()}
        title="تصغير"
        aria-label="تصغير"
        className="w-11 h-9 rounded-xl flex items-center justify-center s-row"
        style={{ color: 'var(--s-secondary)' }}
      >
        <svg width="14" height="14" viewBox="0 0 12 12" fill="none" stroke="currentColor" strokeWidth="1.6">
          <line x1="2" y1="6" x2="10" y2="6" />
        </svg>
      </button>
      <button
        onClick={() => (window as any).pywebview?.api?.toggle_maximize?.()}
        title="تكبير / استعادة"
        aria-label="تكبير"
        className="w-11 h-9 rounded-xl flex items-center justify-center s-row"
        style={{ color: 'var(--s-secondary)' }}
      >
        <svg width="13" height="13" viewBox="0 0 12 12" fill="none" stroke="currentColor" strokeWidth="1.5">
          <rect x="2" y="2" width="8" height="8" rx="1.5" />
        </svg>
      </button>
      <button
        onClick={() => (window as any).pywebview?.api?.close?.()}
        title="إغلاق"
        aria-label="إغلاق"
        className="w-11 h-9 rounded-xl flex items-center justify-center transition-colors hover:bg-red-500/20 hover:text-red-400"
        style={{ color: 'var(--s-secondary)' }}
      >
        <svg width="14" height="14" viewBox="0 0 12 12" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round">
          <line x1="2.5" y1="2.5" x2="9.5" y2="9.5" />
          <line x1="9.5" y1="2.5" x2="2.5" y2="9.5" />
        </svg>
      </button>
    </div>
  );
}

interface ProviderCardsProps {
  models: ConfiguredModelRow[];
  health: Record<string, ModelHealthState>;
  onTest: (entry: ConfiguredModelRow['entry']) => void;
  onRemove: (profile: string, index: number) => void;
}

export function ProviderCards({ models, health, onTest, onRemove }: ProviderCardsProps) {
  const [expanded, setExpanded] = useState<Record<string, boolean>>(() => {
    const init: Record<string, boolean> = {};
    if (models.length > 0) {
      const first = detectProviderMeta(models[0].entry.base_url, models[0].entry.model);
      init[first.id] = true;
    }
    return init;
  });

  const groups = new Map<string, { meta: ReturnType<typeof detectProviderMeta>; rows: ConfiguredModelRow[] }>();
  for (const row of models) {
    const meta = detectProviderMeta(row.entry.base_url, row.entry.model);
    const existing = groups.get(meta.id);
    if (existing) existing.rows.push(row);
    else groups.set(meta.id, { meta, rows: [row] });
  }

  if (groups.size === 0) {
    return (
      <div className="s-settings-group p-8 text-center">
        <div className="text-sm font-medium">لا توجد نماذج مضافة بعد</div>
        <div className="text-xs mt-1" style={{ color: 'var(--s-secondary)' }}>
          اضغط «إضافة نموذج» بالأعلى لربط مزود ذكاء اصطناعي.
        </div>
      </div>
    );
  }

  return (
    <div className="space-y-3">
      {Array.from(groups.values()).map(({ meta, rows }) => {
        const isOpen = Boolean(expanded[meta.id]);
        const anyOk = rows.some((r) => health[`${r.entry.base_url}::${r.entry.model}`]?.ok);
        const anyFail = rows.some((r) => {
          const st = health[`${r.entry.base_url}::${r.entry.model}`];
          return st && !st.ok && !st.testing;
        });

        return (
          <div key={meta.id} className="s-settings-group">
            <button
              type="button"
              onClick={() => setExpanded((p) => ({ ...p, [meta.id]: !p[meta.id] }))}
              className="w-full px-5 py-4 flex items-center justify-between gap-3 text-right hover:bg-[var(--s-hover)] transition-colors"
            >
              <div className="flex items-center gap-3.5 min-w-0">
                <div
                  className="w-9 h-9 rounded-lg flex items-center justify-center shrink-0"
                  style={{ background: 'var(--s-canvas)', border: '1px solid var(--s-border)' }}
                >
                  <ProviderBrandIcon id={meta.id} size={18} />
                </div>
                <div className="min-w-0">
                  <div className="flex items-center gap-2">
                    <span className="text-sm font-semibold">{meta.name}</span>
                    {anyOk && <Badge variant="secondary" style={{ color: 'var(--s-success)' }}>متصل</Badge>}
                    {!anyOk && anyFail && <Badge variant="destructive">خطأ اتصال</Badge>}
                  </div>
                  <div className="text-xs mt-0.5" style={{ color: 'var(--s-secondary)' }}>
                    {rows.length} {rows.length === 1 ? 'نموذج مهيّأ' : 'نماذج مهيّأة'}
                  </div>
                </div>
              </div>
              <span style={{ color: 'var(--s-muted)' }}>
                {isOpen ? <ChevronUp size={16} /> : <ChevronDown size={16} />}
              </span>
            </button>

            {isOpen && (
              <div className="border-t" style={{ borderColor: 'var(--s-border)' }}>
                {rows.map(({ profile, index, entry }) => {
                  const key = `${entry.base_url}::${entry.model}`;
                  const st = health[key];
                  return (
                    <div key={`${key}_${index}`} className="s-settings-row">
                      <div className="min-w-0 flex-1">
                        <div className="flex items-center gap-2 flex-wrap">
                          <span
                            className="w-2 h-2 rounded-full shrink-0"
                            style={{ background: st ? (st.ok ? 'var(--s-success)' : 'var(--s-danger)') : 'var(--s-muted)' }}
                          />
                          <span className="text-sm font-medium font-mono truncate" dir="ltr">{entry.model}</span>
                          <Badge variant="secondary">
                            {profile === 'reasoner' ? 'المهام الرئيسية' : profile === 'fast' ? 'الرد السريع' : profile}
                          </Badge>
                        </div>
                        <div className="text-xs mt-1 font-mono truncate" dir="ltr" style={{ color: 'var(--s-muted)' }}>
                          {entry.base_url}
                        </div>
                        {st && !st.ok && !st.testing && st.error && (
                          <div className="text-xs mt-1 font-mono break-all" dir="ltr" style={{ color: 'var(--s-danger)' }}>
                            {st.error}
                          </div>
                        )}
                      </div>
                      <div className="flex items-center gap-2 shrink-0">
                        <Button
                          size="sm"
                          variant="outline"
                          disabled={Boolean(st?.testing)}
                          onClick={() => onTest(entry)}
                        >
                          {st?.testing ? 'جاري الفحص...' : st ? (st.ok ? `متصل · ${st.latency_ms}ms` : 'إعادة الفحص') : 'اختبار الاتصال'}
                        </Button>
                        <Button size="sm" variant="destructive" onClick={() => onRemove(profile, index)}>
                          حذف
                        </Button>
                      </div>
                    </div>
                  );
                })}
              </div>
            )}
          </div>
        );
      })}
    </div>
  );
}
