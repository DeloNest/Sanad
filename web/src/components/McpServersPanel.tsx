import { useCallback, useEffect, useState } from 'react';
import { Plug, Plus, RefreshCw, Trash2 } from 'lucide-react';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Switch } from '@/components/ui/switch';
import { apiFetch } from '../api';

interface McpToolMeta {
  name: string;
  description: string;
  risk_tier: number;
}

interface McpServerItem {
  id: string;
  name: string;
  transport: 'http' | 'stdio';
  url: string;
  command: string;
  args: string[];
  allow_local: boolean;
  enabled: boolean;
  has_token: boolean;
  discovered_tools: McpToolMeta[];
  last_sync_at?: string | null;
}

interface Props {
  onNotify: (msg: string) => void;
}

export function McpServersPanel({ onNotify }: Props) {
  const [servers, setServers] = useState<McpServerItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [showForm, setShowForm] = useState(false);

  const [name, setName] = useState('');
  const [transport, setTransport] = useState<'http' | 'stdio'>('http');
  const [url, setUrl] = useState('');
  const [token, setToken] = useState('');
  const [command, setCommand] = useState('');
  const [argsText, setArgsText] = useState('');
  const [allowLocal, setAllowLocal] = useState(false);

  const load = useCallback(async () => {
    try {
      const list = await apiFetch<McpServerItem[]>('/v1/mcp/servers');
      setServers(list);
    } catch (e: any) {
      onNotify(e.message || 'تعذر تحميل خوادم MCP');
    } finally {
      setLoading(false);
    }
  }, [onNotify]);

  useEffect(() => {
    load();
  }, [load]);

  async function saveServer() {
    if (!name.trim()) {
      onNotify('أدخل اسم الخادم');
      return;
    }
    setBusyId('new');
    try {
      await apiFetch('/v1/mcp/servers', {
        method: 'POST',
        body: JSON.stringify({
          name: name.trim(),
          transport,
          url: transport === 'http' ? url.trim() : '',
          token: transport === 'http' && token.trim() ? token.trim() : undefined,
          command: transport === 'stdio' ? command.trim() : '',
          args:
            transport === 'stdio'
              ? argsText
                  .split(/\s+/)
                  .map((s) => s.trim())
                  .filter(Boolean)
              : [],
          allow_local: allowLocal,
          enabled: true,
        }),
      });
      setName('');
      setUrl('');
      setToken('');
      setCommand('');
      setArgsText('');
      setAllowLocal(false);
      setShowForm(false);
      onNotify('تم حفظ خادم MCP بنجاح');
      await load();
    } catch (e: any) {
      onNotify(e.message || 'تعذر حفظ الخادم');
    } finally {
      setBusyId(null);
    }
  }

  async function discover(srv: McpServerItem) {
    setBusyId(srv.id);
    try {
      const res = await apiFetch<{ count: number }>(`/v1/mcp/servers/${srv.id}/discover`, {
        method: 'POST',
      });
      onNotify(`تم اكتشاف ${res.count} أداة من ${srv.name}`);
      await load();
    } catch (e: any) {
      onNotify(e.message || 'تعذر اكتشاف الأدوات');
    } finally {
      setBusyId(null);
    }
  }

  async function toggleEnabled(srv: McpServerItem, enabled: boolean) {
    try {
      await apiFetch('/v1/mcp/servers', {
        method: 'POST',
        body: JSON.stringify({
          id: srv.id,
          name: srv.name,
          transport: srv.transport,
          url: srv.url,
          command: srv.command,
          args: srv.args,
          allow_local: srv.allow_local,
          enabled,
        }),
      });
      await load();
    } catch (e: any) {
      onNotify(e.message || 'تعذر تحديث الحالة');
    }
  }

  async function remove(srv: McpServerItem) {
    setBusyId(srv.id);
    try {
      await apiFetch(`/v1/mcp/servers/${srv.id}`, { method: 'DELETE' });
      onNotify(`تم حذف ${srv.name}`);
      await load();
    } catch (e: any) {
      onNotify(e.message || 'تعذر الحذف');
    } finally {
      setBusyId(null);
    }
  }

  const tierLabel = (tier: number) =>
    tier >= 3 ? 'مستوى 3 · بصمة' : tier === 2 ? 'مستوى 2 · اعتماد HITL' : 'مستوى 1 · قراءة';

  const tierColor = (tier: number) =>
    tier >= 3 ? 'var(--s-danger)' : tier === 2 ? 'var(--s-warning)' : 'var(--s-success)';

  return (
    <div className="flex-1 overflow-y-auto px-6 md:px-8 py-4">
      <div className="max-w-4xl mx-auto space-y-5">
        <div className="s-card p-4 flex flex-wrap items-center justify-between gap-3">
          <div className="space-y-0.5">
            <div className="flex items-center gap-2 text-sm font-semibold">
              <Plug className="size-4" />
              <span>خوادم Model Context Protocol (MCP) الآمنة</span>
            </div>
            <p className="text-xs" style={{ color: 'var(--s-secondary)' }}>
              اربط أي أداة خارجية (Notion، GitHub، Obsidian، Home Assistant). أدوات القراءة فقط تعمل مباشرة، وأي تعديل أو حذف يمر إجبارياً عبر بطاقة موافقتك (HITL).
            </p>
          </div>
          <Button size="sm" onClick={() => setShowForm((v) => !v)} className="gap-1.5">
            <Plus className="size-4" />
            <span>{showForm ? 'إلغاء' : 'إضافة خادم MCP'}</span>
          </Button>
        </div>

        {showForm && (
          <div className="s-card p-5 space-y-4">
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div className="space-y-1">
                <label className="text-xs font-medium">اسم الخادم</label>
                <input
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  placeholder="مثال: GitHub MCP"
                  className="w-full px-3 py-2 text-sm s-input"
                />
              </div>
              <div className="space-y-1">
                <label className="text-xs font-medium">نوع الاتصال</label>
                <div className="s-tabs-track w-full">
                  <button
                    type="button"
                    data-active={transport === 'http'}
                    onClick={() => setTransport('http')}
                    className="s-tab flex-1 justify-center"
                  >
                    HTTP / SSE
                  </button>
                  <button
                    type="button"
                    data-active={transport === 'stdio'}
                    onClick={() => setTransport('stdio')}
                    className="s-tab flex-1 justify-center"
                  >
                    Stdio محلي
                  </button>
                </div>
              </div>
            </div>

            {transport === 'http' ? (
              <div className="space-y-3">
                <div className="space-y-1">
                  <label className="text-xs font-medium">رابط الخادم (URL)</label>
                  <input
                    dir="ltr"
                    value={url}
                    onChange={(e) => setUrl(e.target.value)}
                    placeholder="https://mcp.example.com/mcp"
                    className="w-full px-3 py-2 text-sm s-input font-mono"
                  />
                </div>
                <div className="space-y-1">
                  <label className="text-xs font-medium">رمز المصادقة Bearer Token (اختياري — يُشفّر في الخزنة)</label>
                  <input
                    type="password"
                    dir="ltr"
                    value={token}
                    onChange={(e) => setToken(e.target.value)}
                    placeholder="••••••••"
                    className="w-full px-3 py-2 text-sm s-input font-mono"
                  />
                </div>
                <label className="flex items-center gap-2 text-xs" style={{ color: 'var(--s-secondary)' }}>
                  <Switch checked={allowLocal} onCheckedChange={setAllowLocal} />
                  <span>السماح بعنوان شبكة محلية (مثل Home Assistant على 192.168.x.x أو localhost)</span>
                </label>
              </div>
            ) : (
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div className="space-y-1">
                  <label className="text-xs font-medium">الأمر التنفيذي</label>
                  <input
                    dir="ltr"
                    value={command}
                    onChange={(e) => setCommand(e.target.value)}
                    placeholder="npx"
                    className="w-full px-3 py-2 text-sm s-input font-mono"
                  />
                </div>
                <div className="space-y-1">
                  <label className="text-xs font-medium">الوسائط (مفصولة بمسافة)</label>
                  <input
                    dir="ltr"
                    value={argsText}
                    onChange={(e) => setArgsText(e.target.value)}
                    placeholder="-y @modelcontextprotocol/server-filesystem /data"
                    className="w-full px-3 py-2 text-sm s-input font-mono"
                  />
                </div>
              </div>
            )}

            <div className="flex justify-end gap-2">
              <Button size="sm" disabled={busyId === 'new'} onClick={saveServer}>
                {busyId === 'new' ? 'جاري الحفظ...' : 'حفظ الخادم'}
              </Button>
            </div>
          </div>
        )}

        {loading ? (
          <div className="py-12 text-center text-sm" style={{ color: 'var(--s-muted)' }}>
            جاري تحميل خوادم MCP...
          </div>
        ) : servers.length === 0 ? (
          <div className="s-card p-10 text-center text-sm" style={{ color: 'var(--s-muted)' }}>
            لا توجد خوادم MCP مضافة بعد. اضغط «إضافة خادم MCP» لربط أدواتك الخارجية بأمان.
          </div>
        ) : (
          <div className="space-y-3">
            {servers.map((srv) => (
              <div key={srv.id} className="s-card p-4 space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <div className="min-w-0">
                    <div className="flex items-center gap-2">
                      <span className="text-sm font-semibold">{srv.name}</span>
                      <Badge variant="outline" className="font-mono text-[10px]">
                        {srv.transport.toUpperCase()}
                      </Badge>
                      {srv.has_token && <Badge variant="secondary">Token مشفّر</Badge>}
                    </div>
                    <div className="text-xs font-mono truncate mt-0.5" dir="ltr" style={{ color: 'var(--s-muted)' }}>
                      {srv.transport === 'http' ? srv.url : `${srv.command} ${srv.args.join(' ')}`}
                    </div>
                  </div>
                  <div className="flex items-center gap-2">
                    <Switch checked={srv.enabled} onCheckedChange={(v) => toggleEnabled(srv, v)} />
                    <Button
                      size="sm"
                      variant="outline"
                      disabled={busyId === srv.id}
                      onClick={() => discover(srv)}
                      className="gap-1.5"
                    >
                      <RefreshCw className={`size-3.5 ${busyId === srv.id ? 'animate-spin' : ''}`} />
                      اكتشاف الأدوات
                    </Button>
                    <Button
                      size="icon-sm"
                      variant="ghost"
                      disabled={busyId === srv.id}
                      onClick={() => remove(srv)}
                      aria-label={`حذف ${srv.name}`}
                    >
                      <Trash2 className="size-4" style={{ color: 'var(--s-danger)' }} />
                    </Button>
                  </div>
                </div>

                {srv.discovered_tools.length > 0 && (
                  <div className="pt-2 border-t border-border/70 flex flex-wrap gap-2">
                    {srv.discovered_tools.map((t) => (
                      <div
                        key={t.name}
                        title={t.description}
                        className="rounded-md border border-border/80 bg-secondary/45 px-2.5 py-1 text-xs flex items-center gap-2"
                      >
                        <span className="font-mono font-medium">{t.name}</span>
                        <span
                          className="text-[10px] font-semibold"
                          style={{ color: tierColor(t.risk_tier) }}
                        >
                          {tierLabel(t.risk_tier)}
                        </span>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
