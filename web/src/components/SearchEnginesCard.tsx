import { useCallback, useEffect, useState } from 'react';
import { Globe } from 'lucide-react';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { apiFetch } from '../api';

interface SearchConfig {
  searxng_url: string;
  has_tavily_key: boolean;
  has_brave_key: boolean;
}

interface Props {
  onNotify: (msg: string) => void;
}

export function SearchEnginesCard({ onNotify }: Props) {
  const [cfg, setCfg] = useState<SearchConfig>({
    searxng_url: '',
    has_tavily_key: false,
    has_brave_key: false,
  });
  const [searxngUrl, setSearxngUrl] = useState('');
  const [tavilyKey, setTavilyKey] = useState('');
  const [braveKey, setBraveKey] = useState('');
  const [saving, setSaving] = useState(false);

  const load = useCallback(async () => {
    try {
      const data = await apiFetch<SearchConfig>('/v1/workspace/search-config');
      setCfg(data);
      setSearxngUrl(data.searxng_url || '');
    } catch {
      // ignore if unauthenticated
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  async function save() {
    setSaving(true);
    try {
      await apiFetch('/v1/workspace/search-config', {
        method: 'POST',
        body: JSON.stringify({
          searxng_url: searxngUrl.trim(),
          tavily_api_key: tavilyKey.trim() || undefined,
          brave_api_key: braveKey.trim() || undefined,
        }),
      });
      setTavilyKey('');
      setBraveKey('');
      onNotify('تم حفظ إعدادات محركات البحث الحي بنجاح');
      await load();
    } catch (e: any) {
      onNotify(e.message || 'تعذر حفظ إعدادات البحث');
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="s-card p-5 space-y-4">
      <div className="space-y-1">
        <div className="flex items-center gap-2 text-sm font-bold">
          <Globe className="size-4" />
          <span>محركات البحث في الويب</span>
        </div>
        <p className="text-xs leading-relaxed" style={{ color: 'var(--s-secondary)' }}>
          الافتراضي المجاني يعمل تلقائياً عبر <strong>DuckDuckGo وGoogle News</strong> بدون أي مفتاح أو إعداد.
          الخيارات أدناه <strong>اختيارية تماماً</strong> لمن يرغب بنتائج إضافية عبر خادم <strong>SearXNG</strong> ذاتي الاستضافة أو <strong>Tavily</strong> أو <strong>Brave Search</strong> — وBrave ليس إجبارياً ولا الوحيد، كما أن محركات البحث منفصلة تماماً عن خوادم MCP.
        </p>
      </div>

      <div className="space-y-3">
        <div className="space-y-1">
          <label className="text-xs font-medium">رابط SearXNG ذاتي الاستضافة (اختياري)</label>
          <input
            dir="ltr"
            value={searxngUrl}
            onChange={(e) => setSearxngUrl(e.target.value)}
            placeholder="http://192.168.100.28:8080"
            className="w-full px-3 py-2 text-sm s-input font-mono"
          />
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
          <div className="space-y-1">
            <div className="flex items-center justify-between">
              <label className="text-xs font-medium">Tavily API Key</label>
              {cfg.has_tavily_key && <Badge variant="secondary" className="text-[10px]">محفوظ ومشفّر</Badge>}
            </div>
            <input
              type="password"
              dir="ltr"
              value={tavilyKey}
              onChange={(e) => setTavilyKey(e.target.value)}
              placeholder="tvly-..."
              className="w-full px-3 py-2 text-sm s-input font-mono"
            />
          </div>
          <div className="space-y-1">
            <div className="flex items-center justify-between">
              <label className="text-xs font-medium">Brave Search API Key</label>
              {cfg.has_brave_key && <Badge variant="secondary" className="text-[10px]">محفوظ ومشفّر</Badge>}
            </div>
            <input
              type="password"
              dir="ltr"
              value={braveKey}
              onChange={(e) => setBraveKey(e.target.value)}
              placeholder="BSA..."
              className="w-full px-3 py-2 text-sm s-input font-mono"
            />
          </div>
        </div>
      </div>

      <div className="flex justify-end">
        <Button size="sm" disabled={saving} onClick={save}>
          {saving ? 'جاري الحفظ...' : 'حفظ إعدادات البحث'}
        </Button>
      </div>
    </div>
  );
}
