import { useEffect, useMemo, useRef, useState } from 'react';
import {
  Briefcase,
  Cpu,
  Download,
  FileText,
  Globe,
  Home,
  Lock,
  Mail,
  MessageSquare,
  Moon,
  Plus,
  Search,
  ShieldCheck,
  SlidersHorizontal,
  Stethoscope,
  Sun,
  UserCog,
  CalendarClock,
} from 'lucide-react';

export interface CommandItem {
  id: string;
  group: string;
  label: string;
  subtitle?: string;
  keywords?: string;
  icon: 'home' | 'chat' | 'email' | 'jobs' | 'tasks' | 'files' | 'browser' | 'models' | 'integrations' | 'permissions' | 'preferences' | 'security' | 'profile' | 'new' | 'theme' | 'backup' | 'doctor';
  onSelect: () => void;
}

interface CommandPaletteProps {
  open: boolean;
  onClose: () => void;
  items: CommandItem[];
  isDark: boolean;
}

function CommandIcon({ name, isDark }: { name: CommandItem['icon']; isDark: boolean }) {
  const cls = 'h-4 w-4 shrink-0 text-muted-foreground';
  switch (name) {
    case 'home': return <Home className={cls} />;
    case 'chat': return <MessageSquare className={cls} />;
    case 'email': return <Mail className={cls} />;
    case 'jobs': return <Briefcase className={cls} />;
    case 'tasks': return <CalendarClock className={cls} />;
    case 'files': return <FileText className={cls} />;
    case 'browser': return <Globe className={cls} />;
    case 'models': return <Cpu className={cls} />;
    case 'integrations': return <SlidersHorizontal className={cls} />;
    case 'permissions': return <ShieldCheck className={cls} />;
    case 'preferences': return <SlidersHorizontal className={cls} />;
    case 'security': return <Lock className={cls} />;
    case 'profile': return <UserCog className={cls} />;
    case 'new': return <Plus className={cls} />;
    case 'theme': return isDark ? <Sun className={cls} /> : <Moon className={cls} />;
    case 'backup': return <Download className={cls} />;
    case 'doctor': return <Stethoscope className={cls} />;
  }
}

export function CommandPalette({ open, onClose, items, isDark }: CommandPaletteProps) {
  const [query, setQuery] = useState('');
  const [activeIndex, setActiveIndex] = useState(0);
  const inputRef = useRef<HTMLInputElement | null>(null);

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return items;
    return items.filter(
      (item) =>
        item.label.toLowerCase().includes(q) ||
        (item.subtitle && item.subtitle.toLowerCase().includes(q)) ||
        (item.keywords && item.keywords.toLowerCase().includes(q)) ||
        item.group.toLowerCase().includes(q)
    );
  }, [items, query]);

  const grouped = useMemo(() => {
    const map = new Map<string, Array<{ item: CommandItem; flatIdx: number }>>();
    filtered.forEach((item, flatIdx) => {
      const list = map.get(item.group) ?? [];
      list.push({ item, flatIdx });
      map.set(item.group, list);
    });
    return Array.from(map.entries());
  }, [filtered]);

  useEffect(() => {
    if (open) {
      setQuery('');
      setActiveIndex(0);
      requestAnimationFrame(() => inputRef.current?.focus());
    }
  }, [open]);

  useEffect(() => {
    setActiveIndex(0);
  }, [query]);

  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        e.preventDefault();
        onClose();
      } else if (e.key === 'ArrowDown') {
        e.preventDefault();
        setActiveIndex((prev) => (filtered.length ? (prev + 1) % filtered.length : 0));
      } else if (e.key === 'ArrowUp') {
        e.preventDefault();
        setActiveIndex((prev) => (filtered.length ? (prev - 1 + filtered.length) % filtered.length : 0));
      } else if (e.key === 'Enter' && filtered[activeIndex]) {
        e.preventDefault();
        filtered[activeIndex].onSelect();
        onClose();
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [open, filtered, activeIndex, onClose]);

  if (!open) return null;

  return (
    <div
      className="s-cmdk-backdrop"
      role="dialog"
      aria-modal="true"
      aria-label="لوحة الأوامر السريعة"
      onMouseDown={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div className="s-cmdk-dialog">
        <div className="flex items-center gap-2.5 border-b border-border px-4 py-3">
          <Search className="h-4 w-4 shrink-0 text-muted-foreground" />
          <input
            ref={inputRef}
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="ابحث عن صفحة أو أمر سريع..."
            className="w-full bg-transparent text-[14px] text-foreground placeholder:text-muted-foreground focus:outline-none"
          />
          <kbd className="rounded border border-border bg-secondary px-1.5 py-0.5 font-mono text-[10px] text-muted-foreground">
            ESC
          </kbd>
        </div>

        <div className="max-h-[360px] overflow-y-auto p-2">
          {filtered.length === 0 ? (
            <div className="py-10 text-center text-[13px] text-muted-foreground">
              لا توجد نتائج مطابقة لـ «{query}».
            </div>
          ) : (
            grouped.map(([group, entries]) => (
              <div key={group} className="mb-2 last:mb-0">
                <div className="px-2.5 py-1.5 text-[11px] font-semibold text-muted-foreground">
                  {group}
                </div>
                {entries.map(({ item, flatIdx }) => {
                  const active = flatIdx === activeIndex;
                  return (
                    <button
                      key={item.id}
                      type="button"
                      onMouseEnter={() => setActiveIndex(flatIdx)}
                      onClick={() => {
                        item.onSelect();
                        onClose();
                      }}
                      className={`flex w-full items-center gap-3 rounded-lg px-2.5 py-2 text-right transition-colors ${
                        active
                          ? 'bg-secondary text-foreground'
                          : 'text-foreground/90 hover:bg-secondary/60'
                      }`}
                    >
                      <CommandIcon name={item.icon} isDark={isDark} />
                      <div className="min-w-0 flex-1">
                        <div className="truncate text-[13.5px] font-medium">{item.label}</div>
                        {item.subtitle && (
                          <div className="truncate text-[11.5px] text-muted-foreground">
                            {item.subtitle}
                          </div>
                        )}
                      </div>
                    </button>
                  );
                })}
              </div>
            ))
          )}
        </div>

        <div className="flex items-center justify-between border-t border-border bg-secondary/40 px-4 py-2 text-[11px] text-muted-foreground">
          <span>التنقل بالأسهم · Enter للتنفيذ</span>
          <span className="font-mono">Ctrl + K</span>
        </div>
      </div>
    </div>
  );
}
