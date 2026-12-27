import { useEffect, useState } from 'react';
import { Button } from '@/components/ui/button';
import { Badge } from '@/components/ui/badge';
import { ProviderBrandIcon } from './ProviderCards';
import { RefreshCw, Search, Terminal, Server, Cloud, Plus } from 'lucide-react';

export interface CatalogProvider {
  id: string;
  name: string;
  category: 'local_gateway' | 'local_cli' | 'cloud';
  provider: string;
  base_url: string;
  default_model: string;
  requires_key: boolean;
  key_hint?: string;
  description?: string;
}

interface DiscoveredEntry {
  id: string;
  name: string;
  kind: 'local_gateway' | 'local_cli';
  provider: string;
  available: boolean;
  base_url: string;
  default_model: string;
  models: string[];
  binary_path?: string;
}

interface DiscoverResponse {
  in_docker: boolean;
  detected_count: number;
  gateways: DiscoveredEntry[];
  clis: DiscoveredEntry[];
}

interface Props {
  onSelectProvider: (p: CatalogProvider) => void;
  onQuickActivate: (entry: {
    provider: string;
    base_url: string;
    model: string;
    profile: 'reasoner' | 'fast';
  }) => Promise<void>;
  onNotify: (msg: string) => void;
}

export function ProvidersCatalogPanel({ onSelectProvider, onQuickActivate, onNotify }: Props) {
  const [catalog, setCatalog] = useState<CatalogProvider[]>([]);
  const [discovered, setDiscovered] = useState<DiscoverResponse | null>(null);
  const [scanning, setScanning] = useState(false);
  const [activatingId, setActivatingId] = useState<string | null>(null);
  const [tab, setTab] = useState<'all' | 'local_gateway' | 'local_cli' | 'cloud'>('all');
  const [query, setQuery] = useState('');

  async function loadCatalog() {
    try {
      const res = await fetch('/v1/web/providers/catalog', { credentials: 'include' });
      if (res.ok) {
        const data = await res.json();
        setCatalog(data.providers || []);
      }
    } catch {
      // ignore
    }
  }

  async function scanLocal() {
    setScanning(true);
    try {
      const res = await fetch('/v1/web/providers/discover', { credentials: 'include' });
      if (res.ok) {
        const data: DiscoverResponse = await res.json();
        setDiscovered(data);
        onNotify(
          data.detected_count > 0
            ? `تم اكتشاف ${data.detected_count} بوابة / أداة محلية جاهزة`
            : 'لم يُكتشف OmniRoute أو أدوات CLI تعمل حالياً على الخادم',
        );
      }
    } catch (e: any) {
      onNotify(e?.message || 'تعذر الفحص المحلي');
    } finally {
      setScanning(false);
    }
  }

  useEffect(() => {
    loadCatalog();
    // فحص صامت عند الفتح لاكتشاف البوابات المحلية تلقائياً
    fetch('/v1/web/providers/discover', { credentials: 'include' })
      .then((r) => (r.ok ? r.json() : null))
      .then((d) => {
        if (d) setDiscovered(d);
      })
      .catch(() => {});
  }, []);

  const availableDiscovered = [
    ...(discovered?.gateways || []).filter((g) => g.available),
    ...(discovered?.clis || []).filter((c) => c.available),
  ];

  const filtered = catalog.filter((p) => {
    if (tab !== 'all' && p.category !== tab) return false;
    if (!query.trim()) return true;
    const q = query.trim().toLowerCase();
    return (
      p.name.toLowerCase().includes(q) ||
      p.id.toLowerCase().includes(q) ||
      (p.description || '').toLowerCase().includes(q) ||
      p.base_url.toLowerCase().includes(q)
    );
  });

  return (
    <div className="space-y-4">
      {/* 1. الاكتشاف التلقائي لبوابات الاشتراكات ووكلاء CLI (OmniRoute / T3-Code style) */}
      <div className="s-settings-group">
        <div className="s-settings-header flex items-center justify-between gap-3">
          <div>
            <div className="text-sm font-semibold">الاكتشاف التلقائي (OmniRoute · Ollama · Claude Code · OpenCode)</div>
            <div className="text-xs mt-0.5" style={{ color: 'var(--s-secondary)' }}>
              اربط اشتراكك مباشرة عبر بوابة محلية مثل OmniRoute أو أدوات CLI المثبّتة على جهازك بدون مفتاح API.
            </div>
          </div>
          <Button size="sm" variant="outline" disabled={scanning} onClick={scanLocal}>
            <RefreshCw className={`w-3.5 h-3.5 ml-1.5 ${scanning ? 'animate-spin' : ''}`} />
            {scanning ? 'جاري الفحص...' : 'إعادة الفحص'}
          </Button>
        </div>

        <div className="p-4">
          {availableDiscovered.length === 0 ? (
            <div className="text-xs py-2" style={{ color: 'var(--s-muted)' }}>
              لم يُكتشف حالياً OmniRoute (المنفذ 20128) أو Ollama (11434) أو أدوات CLI (`claude` / `opencode` / `gemini` / `codex`) في بيئة الخادم. يمكنك اختيار أي مزود من الدليل أدناه وإدخال عنوانه يدوياً.
            </div>
          ) : (
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
              {availableDiscovered.map((item) => (
                <div
                  key={item.id}
                  className="p-3 rounded-lg flex items-center justify-between gap-2.5"
                  style={{ background: 'var(--s-canvas)', border: '1px solid var(--s-border)' }}
                >
                  <div className="flex items-center gap-2.5 min-w-0">
                    <div
                      className="w-8 h-8 rounded-md flex items-center justify-center shrink-0"
                      style={{ background: 'var(--s-surface)', border: '1px solid var(--s-border)' }}
                    >
                      <ProviderBrandIcon id={item.id} size={16} />
                    </div>
                    <div className="min-w-0">
                      <div className="flex items-center gap-1.5">
                        <span className="text-xs font-semibold truncate">{item.name}</span>
                        <Badge variant="secondary" style={{ color: 'var(--s-success)' }}>جاهز</Badge>
                      </div>
                      <div className="text-[11px] font-mono truncate mt-0.5" dir="ltr" style={{ color: 'var(--s-muted)' }}>
                        {item.kind === 'local_cli' ? item.base_url : `${item.base_url} (${item.models.length} نماذج)`}
                      </div>
                    </div>
                  </div>
                  <Button
                    size="sm"
                    disabled={activatingId === item.id}
                    onClick={async () => {
                      setActivatingId(item.id);
                      try {
                        await onQuickActivate({
                          provider: item.provider,
                          base_url: item.base_url,
                          model: item.default_model || 'auto',
                          profile: 'reasoner',
                        });
                      } finally {
                        setActivatingId(null);
                      }
                    }}
                  >
                    {activatingId === item.id ? 'جاري الربط...' : 'تفعيل'}
                  </Button>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      {/* 2. دليل المزودين الشامل (24+ مزود) */}
      <div className="s-settings-group">
        <div className="s-settings-header space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <div className="text-sm font-semibold">دليل المزودين الشامل ({catalog.length} مزود)</div>
              <div className="text-xs mt-0.5" style={{ color: 'var(--s-secondary)' }}>
                اختر أي مزود لتعبئة بياناته فوراً في نموذج الإضافة.
              </div>
            </div>
            <div className="relative w-full sm:w-56">
              <Search className="w-3.5 h-3.5 absolute right-3 top-1/2 -translate-y-1/2" style={{ color: 'var(--s-muted)' }} />
              <input
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="ابحث عن مزود..."
                className="w-full pr-8 pl-3 py-1.5 text-xs s-input"
              />
            </div>
          </div>

          <div className="flex flex-wrap gap-1.5">
            {[
              { id: 'all' as const, label: 'الكل', Icon: null },
              { id: 'local_gateway' as const, label: 'بوابات محلية واشتراكات (OmniRoute / Ollama)', Icon: Server },
              { id: 'local_cli' as const, label: 'وكلاء CLI (Claude Code / OpenCode)', Icon: Terminal },
              { id: 'cloud' as const, label: 'سحابي API', Icon: Cloud },
            ].map(({ id, label, Icon }) => (
              <button
                key={id}
                type="button"
                onClick={() => setTab(id)}
                className="px-3 py-1.5 text-xs rounded-md flex items-center gap-1.5 transition-colors"
                style={{
                  background: tab === id ? 'var(--s-active)' : 'var(--s-canvas)',
                  border: `1px solid ${tab === id ? 'var(--s-border-strong)' : 'var(--s-border)'}`,
                  color: tab === id ? 'var(--s-text)' : 'var(--s-secondary)',
                }}
              >
                {Icon && <Icon size={13} />}
                <span>{label}</span>
              </button>
            ))}
          </div>
        </div>

        <div className="p-4 grid grid-cols-1 sm:grid-cols-2 gap-2.5 max-h-[340px] overflow-y-auto">
          {filtered.map((p) => (
            <button
              key={p.id}
              type="button"
              onClick={() => onSelectProvider(p)}
              className="p-3 rounded-lg text-right flex items-start justify-between gap-2.5 transition-colors hover:bg-[var(--s-hover)]"
              style={{ background: 'var(--s-canvas)', border: '1px solid var(--s-border)' }}
            >
              <div className="flex items-start gap-2.5 min-w-0">
                <div
                  className="w-8 h-8 rounded-md flex items-center justify-center shrink-0 mt-0.5"
                  style={{ background: 'var(--s-surface)', border: '1px solid var(--s-border)' }}
                >
                  <ProviderBrandIcon id={p.id} size={16} />
                </div>
                <div className="min-w-0">
                  <div className="flex items-center gap-1.5 flex-wrap">
                    <span className="text-xs font-semibold">{p.name}</span>
                    {!p.requires_key && (
                      <Badge variant="secondary" className="text-[10px]">بدون مفتاح API</Badge>
                    )}
                  </div>
                  <div className="text-[11px] mt-0.5 line-clamp-2" style={{ color: 'var(--s-secondary)' }}>
                    {p.description}
                  </div>
                </div>
              </div>
              <Plus size={15} className="shrink-0 mt-1" style={{ color: 'var(--s-muted)' }} />
            </button>
          ))}
        </div>
      </div>
    </div>
  );
}
