import { useCallback, useEffect, useRef, useState } from 'react';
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

const Svg = ({ d, size = 16 }: { d: string; size?: number }) => (
  <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden>
    <path d={d} />
  </svg>
);
const P = {
  plus: 'M12 5v14M5 12h14',
  dots: 'M12 6h.01M12 12h.01M12 18h.01',
  pin: 'M12 17v5M9 3h6l-1 7 4 3H6l4-3z',
  search: 'M11 19a8 8 0 1 0 0-16 8 8 0 0 0 0 16zM21 21l-4.3-4.3',
};

export default function ConversationsPanel({ activeId, refreshKey, onSelect }: Props) {
  const [items, setItems] = useState<ConversationItem[]>([]);
  const [categories, setCategories] = useState<{ name: string; count: number }[]>([]);
  const [q, setQ] = useState('');
  const [cat, setCat] = useState<string | null>(null);
  const [archived, setArchived] = useState(false);
  const [menuFor, setMenuFor] = useState<string | null>(null);
  const [editing, setEditing] = useState<{ id: string; field: 'title' | 'category'; value: string } | null>(null);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(true);
  const menuRef = useRef<HTMLDivElement>(null);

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
    const t = setTimeout(load, q ? 250 : 0);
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
    if (!confirm('حذف المحادثة وجميع رسائلها نهائياً؟')) return;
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
    <aside className="w-[280px] shrink-0 flex flex-col border-l" style={{ borderColor: 'var(--s-border)' }} aria-label="المحادثات">
      <div className="p-3 space-y-2">
        <button onClick={() => onSelect(null)} className="w-full flex items-center justify-center gap-2 px-3 py-2.5 text-sm s-btn-primary">
          <Svg d={P.plus} /> محادثة جديدة
        </button>
        <div className="flex items-center gap-2 px-3 py-2 s-input text-sm">
          <span style={{ color: 'var(--s-secondary)' }}><Svg d={P.search} size={14} /></span>
          <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="ابحث في المحادثات" className="flex-1 bg-transparent outline-none border-0" style={{ color: 'var(--s-text)' }} />
        </div>
        <div className="flex flex-wrap gap-1.5">
          <button onClick={() => { setCat(null); setArchived(false); }} className={`px-2.5 py-1 text-xs rounded-full ${!cat && !archived ? 's-btn-primary' : 's-btn-ghost'}`}>الكل</button>
          {categories.map((c) => (
            <button key={c.name} onClick={() => { setCat(c.name); setArchived(false); }} className={`px-2.5 py-1 text-xs rounded-full ${cat === c.name ? 's-btn-primary' : 's-btn-ghost'}`}>
              {c.name} <span style={{ opacity: 0.6 }}>{c.count}</span>
            </button>
          ))}
          <button onClick={() => { setArchived(true); setCat(null); }} className={`px-2.5 py-1 text-xs rounded-full ${archived ? 's-btn-primary' : 's-btn-ghost'}`}>المؤرشفة</button>
        </div>
      </div>

      {error && <div className="mx-3 mb-2 px-3 py-2 text-xs rounded-lg" style={{ color: 'var(--s-danger)', border: '1px solid var(--s-danger)' }}>{error}</div>}

      <div className="flex-1 overflow-y-auto px-2 pb-3 space-y-0.5">
        {loading ? (
          <div className="p-4 text-xs" style={{ color: 'var(--s-secondary)' }}>جاري التحميل…</div>
        ) : items.length === 0 ? (
          <div className="p-4 text-xs leading-6" style={{ color: 'var(--s-secondary)' }}>
            {q ? 'لا توجد نتائج مطابقة.' : archived ? 'لا توجد محادثات مؤرشفة.' : 'لا توجد محادثات بعد. ابدأ محادثة جديدة وستُحفظ هنا تلقائياً.'}
          </div>
        ) : (
          items.map((c) => {
            const active = c.id === activeId;
            const isEditing = editing?.id === c.id;
            return (
              <div key={c.id} className="group relative">
                {isEditing ? (
                  <div className="p-2 space-y-1">
                    <input
                      autoFocus
                      value={editing.value}
                      onChange={(e) => setEditing({ ...editing, value: e.target.value })}
                      onKeyDown={(e) => { if (e.key === 'Enter') commitEdit(); if (e.key === 'Escape') setEditing(null); }}
                      onBlur={commitEdit}
                      placeholder={editing.field === 'title' ? 'اسم المحادثة' : 'التصنيف (اتركه فارغاً للإزالة)'}
                      list={editing.field === 'category' ? 'conv-cats' : undefined}
                      className="w-full px-3 py-2 text-sm s-input"
                      maxLength={editing.field === 'title' ? 120 : 40}
                    />
                  </div>
                ) : (
                  <button
                    onClick={() => onSelect(c.id)}
                    className="w-full text-right px-3 py-2.5 rounded-xl flex flex-col gap-0.5 transition-colors"
                    style={{ background: active ? 'var(--s-surface-2, rgba(255,255,255,0.06))' : 'transparent' }}
                    aria-current={active ? 'true' : undefined}
                  >
                    <span className="flex items-center gap-1.5 text-sm truncate pl-6" style={{ color: 'var(--s-text)' }}>
                      {c.pinned && <span style={{ color: 'var(--s-secondary)' }}><Svg d={P.pin} size={12} /></span>}
                      <span className="truncate">{c.title}</span>
                    </span>
                    <span className="flex items-center gap-2 text-[11px]" style={{ color: 'var(--s-secondary)' }}>
                      <span>{relTime(c.updated_at)}</span>
                      {c.category && <span className="px-1.5 rounded" style={{ border: '1px solid var(--s-border)' }}>{c.category}</span>}
                    </span>
                  </button>
                )}
                {!isEditing && (
                  <button
                    onClick={(e) => { e.stopPropagation(); setMenuFor(menuFor === c.id ? null : c.id); }}
                    className={`absolute left-2 top-2.5 w-7 h-7 flex items-center justify-center rounded-lg ${menuFor === c.id ? '' : 'opacity-0 group-hover:opacity-100 focus:opacity-100'}`}
                    style={{ color: 'var(--s-secondary)' }}
                    aria-label="خيارات المحادثة"
                  >
                    <Svg d={P.dots} />
                  </button>
                )}
                {menuFor === c.id && (
                  <div ref={menuRef} className="absolute left-2 top-10 z-20 w-44 py-1 s-card shadow-lg text-sm" role="menu">
                    {[
                      ['إعادة التسمية', () => setEditing({ id: c.id, field: 'title', value: c.title })],
                      ['تعيين تصنيف', () => setEditing({ id: c.id, field: 'category', value: c.category || '' })],
                      [c.pinned ? 'إلغاء التثبيت' : 'تثبيت في الأعلى', () => patch(c.id, { pinned: !c.pinned })],
                      [c.archived ? 'إلغاء الأرشفة' : 'أرشفة', () => patch(c.id, { archived: !c.archived })],
                    ].map(([label, fn]) => (
                      <button key={label as string} role="menuitem" onClick={() => { setMenuFor(null); (fn as () => void)(); }} className="w-full text-right px-3 py-2 hover:opacity-80">
                        {label as string}
                      </button>
                    ))}
                    <button role="menuitem" onClick={() => { setMenuFor(null); remove(c.id); }} className="w-full text-right px-3 py-2" style={{ color: 'var(--s-danger)' }}>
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
          {['عمل', 'شخصي', 'مشاريع', 'سفر', 'مالية', 'دراسة'].filter((n) => !categories.some((c) => c.name === n)).map((n) => <option key={n} value={n} />)}
        </datalist>
      </div>
    </aside>
  );
}
