import { useEffect, useRef, useState } from 'react';
import { FileText, ShieldCheck, Trash2, Upload } from 'lucide-react';
import { apiFetch } from '../api';

const SOUL_TEMPLATE = `# نهج سند الشخصي (SOUL.md)

## أسلوب التواصل
- أجب بالعربية الواضحة والمباشرة، وانتقل للإنجليزية عند الطلب.
- اختصر المقدمات وقدّم الخلاصة ثم التفاصيل المنظمة.

## طريقة العمل
- عند البحث أو المقارنة، اعرض المصادر في جدول مختصر.
- قبل تنفيذ أي إجراء خارجي، وضّح ما سيحدث في جملة واحدة.
`;

interface Props {
  onNotify?: (msg: string) => void;
  /** في معالج الإعداد الأولي نُمرّر المحتوى محلياً ليُحفظ مع خطوة التفضيلات */
  draftValue?: string;
  onDraftChange?: (next: string) => void;
  compact?: boolean;
}

export function SoulMdCard({ onNotify, draftValue, onDraftChange, compact = false }: Props) {
  const isDraftMode = typeof onDraftChange === 'function';
  const [content, setContent] = useState(draftValue ?? '');
  const [busy, setBusy] = useState(false);
  const fileRef = useRef<HTMLInputElement | null>(null);

  useEffect(() => {
    if (isDraftMode) {
      setContent(draftValue ?? '');
      return;
    }
    apiFetch<{ content: string }>('/v1/workspace/soul')
      .then((res) => setContent(res.content || ''))
      .catch(() => {});
  }, [isDraftMode, draftValue]);

  function updateText(next: string) {
    setContent(next);
    if (onDraftChange) onDraftChange(next);
  }

  async function handleFile(file: File | null) {
    if (!file) return;
    if (!/\.(md|txt|markdown)$/i.test(file.name)) {
      onNotify?.('يرجى اختيار ملف بصيغة .md أو .txt');
      return;
    }
    const text = await file.text();
    updateText(text.slice(0, 12000));
    onNotify?.(`تم استيراد ${file.name} — راجعه ثم احفظ`);
  }

  async function save() {
    setBusy(true);
    try {
      await apiFetch('/v1/workspace/soul', {
        method: 'PUT',
        body: JSON.stringify({ content }),
      });
      onNotify?.('تم حفظ ملف النهج والشخصية (SOUL.md) بنجاح');
    } catch (e: any) {
      onNotify?.(e?.message || 'تعذر حفظ SOUL.md');
    } finally {
      setBusy(false);
    }
  }

  async function clearAll() {
    setBusy(true);
    try {
      await apiFetch('/v1/workspace/soul', { method: 'DELETE' });
      updateText('');
      onNotify?.('تمت إزالة ملف SOUL.md والعودة للأسلوب الافتراضي');
    } catch (e: any) {
      onNotify?.(e?.message || 'تعذر الحذف');
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="s-settings-group">
      <div className="s-settings-header flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <FileText className="w-4 h-4" />
          <span className="text-xs font-bold">ملف النهج والشخصية (SOUL.md — اختياري)</span>
        </div>
        <div className="flex items-center gap-2">
          <input
            ref={fileRef}
            type="file"
            accept=".md,.txt,.markdown"
            className="hidden"
            onChange={(e) => {
              handleFile(e.target.files?.[0] || null);
              e.target.value = '';
            }}
          />
          <button
            type="button"
            onClick={() => updateText(SOUL_TEMPLATE)}
            className="s-btn-ghost text-[11px] px-2.5 py-1 cursor-pointer"
          >
            قالب جاهز
          </button>
          <button
            type="button"
            onClick={() => fileRef.current?.click()}
            className="s-btn-ghost text-[11px] px-2.5 py-1 flex items-center gap-1 cursor-pointer"
          >
            <Upload className="w-3 h-3" />
            استيراد .md
          </button>
        </div>
      </div>

      <div className="p-4 space-y-3">
        <div className="flex items-start gap-2 text-xs px-3 py-2 rounded-xl" style={{ background: 'var(--s-success-bg)', color: 'var(--s-success)' }}>
          <ShieldCheck className="w-4 h-4 shrink-0 mt-0.5" />
          <span>
            يُخصّص أسلوب عمل وشخصية سند فقط — ولا يعطّل نظام الأمان أو الموافقات البشرية أو ربط التطبيقات أبداً.
          </span>
        </div>

        <textarea
          rows={compact ? 4 : 6}
          value={content}
          onChange={(e) => updateText(e.target.value)}
          placeholder="استورد ملف SOUL.md أو اكتب هنا تفضيلات أسلوب الرد وطريقة العمل..."
          className="w-full px-3.5 py-2.5 text-xs sm:text-sm s-input leading-relaxed"
        />

        {!isDraftMode && (
          <div className="flex items-center justify-between gap-2 pt-1">
            {content.trim() ? (
              <button
                type="button"
                disabled={busy}
                onClick={clearAll}
                className="s-btn-danger text-xs px-3 py-1.5 flex items-center gap-1 cursor-pointer"
              >
                <Trash2 className="w-3.5 h-3.5" /> مسح والعودة للافتراضي
              </button>
            ) : <span />}
            <button
              type="button"
              disabled={busy}
              onClick={save}
              className="s-btn-primary text-xs px-5 py-2 cursor-pointer"
            >
              {busy ? 'جاري الحفظ...' : 'حفظ SOUL.md'}
            </button>
          </div>
        )}
      </div>
    </div>
  );
}
