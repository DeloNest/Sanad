import { useCallback, useEffect, useRef, useState } from 'react';
import { MoreHorizontal, Pin, Search, Trash2, Archive } from 'lucide-react';
import { apiFetch } from './api';

export interface ConversationItem {
  id: string;
  title: string;
  category: string | null;
  pinned: boolean;
  archived: boolean;
  updated_at: string;
  message_count: number;
}

interface Props {
  activeId: string | null;
  refreshKey: number;
  onSelect: (id: string | null) => void;
}

function relTime(iso: string): string {
  const t = new Date(iso).getTime();
  if (!t) return '';
  const diff = (Date.now() - t) / 1000;
  if (diff < 60) return 'الآن';
  if (diff < 3600) return `${Math.floor(diff / 60)} د`;
  if (diff < 86400) return `${Math.floor(diff / 3600)} س`;
  if (diff < 86400 * 7) return `${Math.floor(diff / 86400)} ي`;
  return new Date(iso).toLocaleDateString('ar', { day: 'numeric', month: 'short' });
}

export default function ConversationsPanel({ activeId, refreshKey, onSelect }: Props) {
  const [items, setItems] = useState<ConversationItem[]>([]);
  const [categories, setCategories] = useState<{ name: string; count: number }[]>([]);
  const [q, setQ] = useState('');
  const [showSearch, setShowSearch] = useState(false);
  const [cat, setCat] = useState<string | null>(null);
  const [archived, setArchived] = useState(false);
  const [menuFor, setMenuFor] = useState<string | null>(null);
  const [editing, setEditing] = useState<{ id: string; field: 'title' | 'category'; value: string } | null>(null);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(true);
  const menuRef = useRef<HTMLDivElement>(null);

  async function clearAll() {
    if (!items.length) return;
    if (!confirm('حذف جميع المحادثات نهائياً؟')) return;
    try {
      await apiFetch('/v1/conversations/bulk-delete', {
        method: 'POST',
        body: JSON.stringify({ delete_all: true }),
      });
      onSelect(null);
      await load();
    } catch (e: any) {
      setError(e.message || 'تعذر مسح المحادثات');
    }
  }

  const load = useCallback(async () => {
    try {
      const params = new URLSearchParams();
      if (q.trim()) params.set('q', q.trim());
      if (cat) params.set('category', cat);
      if (archived) params.set('archived', 'true');
      const [list, cats] = await Promise.all([
        apiFetch<ConversationItem[]>(`/v1/conversations?${params}`),
        apiFetch<{ name: string; count: number }[]>('/v1/conversations/categories'),
      ]);
      setItems(list);
      setCategories(cats);
      setError('');
    } catch (e: any) {
      setError(e.message || 'تعذر تحميل المحادثات');
    } finally {
      setLoading(false);
    }
  }, [q, cat, archived]);

  useEffect(() => {
    const t = setTimeout(load, q ? 220 : 0);
    return () => clearTimeout(t);
  }, [load, refreshKey, q]);

  useEffect(() => {
    const close = (e: MouseEvent) => {
      if (menuRef.current && !menuRef.current.contains(e.target as Node)) setMenuFor(null);
    };
    document.addEventListener('mousedown', close);
    return () => document.removeEventListener('mousedown', close);
  }, []);

  async function patch(id: string, body: Record<string, unknown>) {
    try {
      await apiFetch(`/v1/conversations/${id}`, { method: 'PATCH', body: JSON.stringify(body) });
      await load();
    } catch (e: any) {
      setError(e.message || 'تعذر الحفظ');
    }
  }

  async function remove(id: string) {
    try {
      await apiFetch(`/v1/conversations/${id}`, { method: 'DELETE' });
      if (id === activeId) onSelect(null);
      await load();
    } catch (e: any) {
      setError(e.message || 'تعذر الحذف');
    }
  }

  async function commitEdit() {
    if (!editing) return;
    const v = editing.value.trim();
    if (editing.field === 'title') {
      if (v) await patch(editing.id, { title: v });
    } else {
      await patch(editing.id, v ? { category: v } : { clear_category: true });
    }
    setEditing(null);
  }

  return (
    <div className="flex-1 min-h-0 flex flex-col" aria-label="المحادثات الأخيرة">
      {/* Compact Quiet Header */}
      <div className="flex items-center justify-between px-2.5 pb-1.5">
        <span className="text-xs font-medium" style={{ color: 'var(--s-muted)' }}>
          {archived ? 'المؤرشفة' : 'المحادثات الأخيرة'}
        </span>
        <div className="flex items-center gap-0.5">
          <button
            type="button"
            onClick={() => setShowSearch((s) => !s)}
            title="بحث في المحادثات"
            className="w-6 h-6 rounded-md flex items-center justify-center s-row"
            style={{ color: showSearch ? 'var(--s-text)' : 'var(--s-muted)' }}
          >
            <Search size={13} />
          </button>
          <button
            type="button"
            onClick={() => { setArchived((a) => !a); setCat(null); }}
            title={archived ? 'العودة للمحادثات' : 'عرض المؤرشفة'}
            className="w-6 h-6 rounded-md flex items-center justify-center s-row"
            style={{ color: archived ? 'var(--s-text)' : 'var(--s-muted)' }}
          >
            <Archive size={13} />
          </button>
          {items.length > 0 && !archived && (
            <button
              type="button"
              onClick={clearAll}
              title="مسح جميع المحادثات"
              className="w-6 h-6 rounded-md flex items-center justify-center s-row"
              style={{ color: 'var(--s-muted)' }}
            >
              <Trash2 size={13} />
            </button>
          )}
        </div>
      </div>

      {showSearch && (
        <div className="px-2 pb-2">
          <input
            autoFocus
            value={q}
            onChange={(e) => setQ(e.target.value)}
            placeholder="ابحث..."
            className="w-full px-2.5 py-1.5 text-xs s-input"
          />
        </div>
      )}

      {categories.length > 0 && !archived && (
        <div className="flex flex-wrap gap-1 px-2 pb-2">
          <button
            type="button"
            onClick={() => setCat(null)}
            className="px-2 py-0.5 text-[11px] rounded-md transition-colors"
            style={{
              background: !cat ? 'var(--s-surface-2)' : 'transparent',
              color: !cat ? 'var(--s-text)' : 'var(--s-muted)',
            }}
          >
            الكل
          </button>
          {categories.map((c) => (
            <button
              key={c.name}
              type="button"
              onClick={() => setCat(c.name)}
              className="px-2 py-0.5 text-[11px] rounded-md transition-colors"
              style={{
                background: cat === c.name ? 'var(--s-surface-2)' : 'transparent',
                color: cat === c.name ? 'var(--s-text)' : 'var(--s-muted)',
              }}
            >
              {c.name}
            </button>
          ))}
        </div>
      )}

      {error && (
        <div className="mx-2 mb-1.5 px-2.5 py-1.5 text-[11px] rounded-lg" style={{ color: 'var(--s-danger)', background: 'var(--s-danger-bg)' }}>
          {error}
        </div>
      )}

      {/* Calm List */}
      <div className="flex-1 overflow-y-auto px-1 pb-2 space-y-0.5">
        {loading ? (
          <div className="px-2.5 py-3 text-xs" style={{ color: 'var(--s-muted)' }}>جاري التحميل...</div>
        ) : items.length === 0 ? (
          <div className="px-2.5 py-3 text-xs leading-relaxed" style={{ color: 'var(--s-muted)' }}>
            {q ? 'لا توجد نتائج.' : archived ? 'لا توجد محادثات مؤرشفة.' : 'لا توجد محادثات بعد.'}
          </div>
        ) : (
          items.map((c) => {
            const active = c.id === activeId;
            const isEditing = editing?.id === c.id;
            return (
              <div key={c.id} className="group relative">
                {isEditing ? (
                  <div className="px-1 py-1">
                    <input
                      autoFocus
                      value={editing.value}
                      onChange={(e) => setEditing({ ...editing, value: e.target.value })}
                      onKeyDown={(e) => { if (e.key === 'Enter') commitEdit(); if (e.key === 'Escape') setEditing(null); }}
                      onBlur={commitEdit}
                      placeholder={editing.field === 'title' ? 'اسم المحادثة' : 'التصنيف'}
                      list={editing.field === 'category' ? 'conv-cats' : undefined}
                      className="w-full px-2.5 py-1.5 text-xs s-input"
                      maxLength={editing.field === 'title' ? 120 : 40}
                    />
                  </div>
                ) : (
                  <button
                    type="button"
                    onClick={() => onSelect(c.id)}
                    className="w-full text-right px-2.5 py-2 rounded-lg flex items-center justify-between gap-2 transition-colors"
                    style={{
                      background: active ? 'var(--s-surface-2)' : 'transparent',
                      color: active ? 'var(--s-text)' : 'var(--s-secondary)',
                    }}
                    aria-current={active ? 'true' : undefined}
                  >
                    <span className="flex items-center gap-1.5 text-[13px] truncate min-w-0">
                      {c.pinned && <Pin size={11} style={{ color: 'var(--s-muted)', flexShrink: 0 }} />}
                      <span className="truncate">{c.title}</span>
                    </span>
                    <span className="text-xs shrink-0 group-hover:opacity-0 transition-opacity" style={{ color: 'var(--s-muted)' }}>
                      {relTime(c.updated_at)}
                    </span>
                  </button>
                )}

                {!isEditing && (
                  <div className={`absolute left-1 top-1/2 -translate-y-1/2 flex items-center gap-0.5 ${menuFor === c.id ? '' : 'opacity-0 group-hover:opacity-100 focus-within:opacity-100'}`}>
                    <button
                      type="button"
                      onClick={(e) => { e.stopPropagation(); remove(c.id); }}
                      className="w-6 h-6 flex items-center justify-center rounded-md hover:bg-[var(--s-hover)]"
                      style={{ color: 'var(--s-muted)' }}
                      title="حذف"
                      aria-label="حذف المحادثة"
                    >
                      <Trash2 size={12} />
                    </button>
                    <button
                      type="button"
                      onClick={(e) => { e.stopPropagation(); setMenuFor(menuFor === c.id ? null : c.id); }}
                      className="w-6 h-6 flex items-center justify-center rounded-md hover:bg-[var(--s-hover)]"
                      style={{ color: 'var(--s-muted)' }}
                      aria-label="خيارات المحادثة"
                    >
                      <MoreHorizontal size={13} />
                    </button>
                  </div>
                )}

                {menuFor === c.id && (
                  <div ref={menuRef} className="absolute left-2 top-9 z-30 w-40 py-1 s-card text-xs" role="menu">
                    {[
                      ['إعادة التسمية', () => setEditing({ id: c.id, field: 'title', value: c.title })],
                      ['تعيين تصنيف', () => setEditing({ id: c.id, field: 'category', value: c.category || '' })],
                      [c.pinned ? 'إلغاء التثبيت' : 'تثبيت', () => patch(c.id, { pinned: !c.pinned })],
                      [c.archived ? 'إلغاء الأرشفة' : 'أرشفة', () => patch(c.id, { archived: !c.archived })],
                    ].map(([label, fn]) => (
                      <button
                        key={label as string}
                        type="button"
                        role="menuitem"
                        onClick={() => { setMenuFor(null); (fn as () => void)(); }}
                        className="w-full text-right px-3 py-1.5 hover:bg-[var(--s-hover)] transition-colors"
                      >
                        {label as string}
                      </button>
                    ))}
                    <button
                      type="button"
                      role="menuitem"
                      onClick={() => { setMenuFor(null); remove(c.id); }}
                      className="w-full text-right px-3 py-1.5 hover:bg-[var(--s-hover)] transition-colors"
                      style={{ color: 'var(--s-danger)' }}
                    >
                      حذف
                    </button>
                  </div>
                )}
              </div>
            );
          })
        )}
        <datalist id="conv-cats">
          {categories.map((c) => <option key={c.name} value={c.name} />)}
          {['عمل', 'شخصي', 'مشاريع', 'مالية', 'دراسة'].filter((n) => !categories.some((c) => c.name === n)).map((n) => <option key={n} value={n} />)}
        </datalist>
      </div>
    </div>
  );
}
