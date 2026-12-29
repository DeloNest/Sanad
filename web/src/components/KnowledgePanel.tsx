import { useCallback, useEffect, useState } from 'react';
import { BookOpen, Plus, Search, Trash2 } from 'lucide-react';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { apiFetch } from '../api';

interface KnowledgeDoc {
  file_id: string;
  source_name: string;
  workspace: string;
  chunks_count: number;
  updated_at: string;
}

interface SearchHit {
  id: string;
  source_name: string;
  workspace: string;
  chunk_index: number;
  content: string;
  score: number;
}

interface Props {
  onNotify: (msg: string) => void;
}

export function KnowledgePanel({ onNotify }: Props) {
  const [docs, setDocs] = useState<KnowledgeDoc[]>([]);
  const [query, setQuery] = useState('');
  const [hits, setHits] = useState<SearchHit[]>([]);
  const [searching, setSearching] = useState(false);
  const [showAdd, setShowAdd] = useState(false);
  const [noteTitle, setNoteTitle] = useState('');
  const [noteWorkspace, setNoteWorkspace] = useState('general');
  const [noteContent, setNoteContent] = useState('');

  const loadDocs = useCallback(async () => {
    try {
      const list = await apiFetch<KnowledgeDoc[]>('/v1/knowledge/documents');
      setDocs(list);
    } catch (e: any) {
      onNotify(e.message || 'تعذر تحميل مكتبة المعرفة');
    }
  }, [onNotify]);

  useEffect(() => {
    loadDocs();
  }, [loadDocs]);

  async function runSearch() {
    if (!query.trim()) return;
    setSearching(true);
    try {
      const res = await apiFetch<{ results: SearchHit[] }>('/v1/knowledge/search', {
        method: 'POST',
        body: JSON.stringify({ query: query.trim(), limit: 6 }),
      });
      setHits(res.results || []);
    } catch (e: any) {
      onNotify(e.message || 'تعذر تنفيذ البحث');
    } finally {
      setSearching(false);
    }
  }

  async function addNote() {
    if (!noteTitle.trim() || !noteContent.trim()) {
      onNotify('أدخل العنوان والمحتوى');
      return;
    }
    try {
      await apiFetch('/v1/knowledge/notes', {
        method: 'POST',
        body: JSON.stringify({
          title: noteTitle.trim(),
          content: noteContent.trim(),
          workspace: noteWorkspace.trim() || 'general',
        }),
      });
      setNoteTitle('');
      setNoteContent('');
      setShowAdd(false);
      onNotify('تمت فهرسة الملاحظة في قاعدة المعرفة الهجينة');
      await loadDocs();
    } catch (e: any) {
      onNotify(e.message || 'تعذر حفظ الملاحظة');
    }
  }

  async function deleteDoc(fileId: string, name: string) {
    try {
      await apiFetch(`/v1/knowledge/documents/${encodeURIComponent(fileId)}`, {
        method: 'DELETE',
      });
      onNotify(`تم حذف «${name}» من قاعدة المعرفة`);
      await loadDocs();
    } catch (e: any) {
      onNotify(e.message || 'تعذر حذف المستند');
    }
  }

  return (
    <div className="space-y-5">
      <div className="s-card p-4 flex flex-wrap items-center justify-between gap-3">
        <div className="space-y-0.5">
          <div className="flex items-center gap-2 text-sm font-semibold">
            <BookOpen className="size-4" />
            <span>قاعدة المعرفة الهجينة (FTS5 + Vector RAG)</span>
          </div>
          <p className="text-xs" style={{ color: 'var(--s-secondary)' }}>
            تُفهرس ملفات PDF وOffice المرفوعة تلقائياً، ويمكنك إضافة ملاحظاتك والبحث فيها دلالياً مع الاستشهاد بالمصدر.
          </p>
        </div>
        <Button size="sm" onClick={() => setShowAdd((v) => !v)} className="gap-1.5">
          <Plus className="size-4" />
          <span>{showAdd ? 'إلغاء' : 'إضافة ملاحظة'}</span>
        </Button>
      </div>

      {showAdd && (
        <div className="s-card p-4 space-y-3">
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
            <input
              value={noteTitle}
              onChange={(e) => setNoteTitle(e.target.value)}
              placeholder="عنوان الملاحظة أو الوثيقة"
              className="sm:col-span-2 px-3 py-2 text-sm s-input"
            />
            <input
              value={noteWorkspace}
              onChange={(e) => setNoteWorkspace(e.target.value)}
              placeholder="مساحة العمل (general / work)"
              className="px-3 py-2 text-sm s-input"
            />
          </div>
          <textarea
            rows={4}
            value={noteContent}
            onChange={(e) => setNoteContent(e.target.value)}
            placeholder="الصق النص أو الملاحظة المراد فهرستها للبحث الدلالي..."
            className="w-full p-3 text-sm s-input"
          />
          <div className="flex justify-end">
            <Button size="sm" onClick={addNote}>
              فهرسة الآن
            </Button>
          </div>
        </div>
      )}

      {/* Search Bar */}
      <div className="s-card p-3 flex items-center gap-2">
        <Search className="size-4 shrink-0 text-muted-foreground" />
        <input
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === 'Enter') runSearch();
          }}
          placeholder="ابحث في مستنداتك وملاحظاتك بالعربية أو الإنجليزية..."
          className="flex-1 bg-transparent text-sm focus:outline-none"
        />
        <Button size="sm" variant="secondary" disabled={searching} onClick={runSearch}>
          {searching ? 'جاري البحث...' : 'بحث'}
        </Button>
      </div>

      {hits.length > 0 && (
        <div className="space-y-2.5">
          <div className="text-xs font-semibold" style={{ color: 'var(--s-secondary)' }}>
            أقرب النتائج ({hits.length})
          </div>
          {hits.map((h) => (
            <div key={h.id} className="s-card p-3.5 space-y-1.5">
              <div className="flex items-center justify-between gap-2 text-xs">
                <span className="font-semibold">{h.source_name}</span>
                <div className="flex items-center gap-2">
                  <Badge variant="outline">{h.workspace}</Badge>
                  <span className="font-mono text-[11px]" style={{ color: 'var(--s-muted)' }}>
                    {h.score.toFixed(4)}
                  </span>
                </div>
              </div>
              <p className="text-xs leading-relaxed whitespace-pre-wrap" style={{ color: 'var(--s-secondary)' }}>
                {h.content.slice(0, 420)}
                {h.content.length > 420 ? '...' : ''}
              </p>
            </div>
          ))}
        </div>
      )}

      {/* Indexed Documents */}
      <div className="s-settings-group">
        <div className="s-settings-header flex items-center justify-between">
          <span className="text-xs font-semibold">المستندات المفهرسة</span>
          <span className="text-xs font-mono" style={{ color: 'var(--s-muted)' }}>
            {docs.length}
          </span>
        </div>
        {docs.length === 0 ? (
          <div className="p-8 text-center text-xs" style={{ color: 'var(--s-muted)' }}>
            لا توجد مستندات مفهرسة بعد. ارفع ملف PDF أو Word أو أضف ملاحظة أعلاه.
          </div>
        ) : (
          docs.map((d) => (
            <div key={`${d.file_id}-${d.source_name}`} className="s-settings-row">
              <div className="min-w-0">
                <div className="text-sm font-medium truncate">{d.source_name}</div>
                <div className="text-xs flex items-center gap-2 mt-0.5" style={{ color: 'var(--s-muted)' }}>
                  <Badge variant="outline" className="text-[10px]">
                    {d.workspace}
                  </Badge>
                  <span>{d.chunks_count} مقطع</span>
                </div>
              </div>
              {d.file_id && (
                <Button
                  size="icon-sm"
                  variant="ghost"
                  onClick={() => deleteDoc(d.file_id, d.source_name)}
                  aria-label={`حذف ${d.source_name}`}
                >
                  <Trash2 className="size-4" style={{ color: 'var(--s-danger)' }} />
                </Button>
              )}
            </div>
          ))
        )}
      </div>
    </div>
  );
}
