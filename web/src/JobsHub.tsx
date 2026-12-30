import { useCallback, useEffect, useRef, useState } from 'react';
import { Button } from '@/components/ui/button';
import { Badge } from '@/components/ui/badge';
import {
  Award,
  Bookmark,
  Briefcase,
  Edit3,
  ExternalLink,
  EyeOff,
  FileText,
  GraduationCap,
  Languages,
  Loader2,
  Mail,
  MapPin,
  MessageSquare,
  Newspaper,
  Phone,
  RotateCcw,
  Search,
  Send,
  Star,
  Trash2,
  Upload,
} from 'lucide-react';
import { apiFetch } from './api';

interface CvProfile {
  full_name: string;
  target_titles: string[];
  skills: string[];
  locations: string[];
  experience_years: number;
  cv_text: string;
  email?: string;
  phone?: string;
  summary?: string;
  experience?: string[];
  education?: string[];
  certifications?: string[];
  languages?: string[];
  source_filename?: string;
}

interface JobItem {
  id?: string;
  title: string;
  company: string;
  location: string;
  source: string;
  url: string;
  match_score: number;
  matched_skills?: string[];
  published_at?: string;
  status?: string;
  is_favorite_news?: boolean;
  is_favorite_source?: boolean;
}

interface NewsPrefs {
  favorite_news: Array<{ title: string; source: string; url: string; published_at?: string }>;
  favorite_sources: string[];
  hidden_sources: string[];
}

interface Props {
  onNotify: (msg: string) => void;
  onAskSanad: (prompt: string) => void;
}

export default function JobsHub({ onNotify, onAskSanad }: Props) {
  const [tab, setTab] = useState<'search' | 'news' | 'saved' | 'cv'>('search');
  const [cv, setCv] = useState<CvProfile>({
    full_name: '',
    target_titles: [],
    skills: [],
    locations: ['الرياض', 'جدة', 'عن بُعد'],
    experience_years: 0,
    cv_text: '',
  });
  const [titlesRaw, setTitlesRaw] = useState('');
  const [skillsRaw, setSkillsRaw] = useState('');
  const [locsRaw, setLocsRaw] = useState('الرياض، جدة، عن بُعد');
  const [editingCv, setEditingCv] = useState(false);
  const [importingCv, setImportingCv] = useState(false);
  const cvFileRef = useRef<HTMLInputElement | null>(null);

  const [query, setQuery] = useState('');
  const [location, setLocation] = useState('');
  const [results, setResults] = useState<JobItem[]>([]);
  const [news, setNews] = useState<JobItem[]>([]);
  const [newsPrefs, setNewsPrefs] = useState<NewsPrefs>({
    favorite_news: [],
    favorite_sources: [],
    hidden_sources: [],
  });
  const [newsFilter, setNewsFilter] = useState<'all' | 'fav_news' | 'fav_sources'>('all');
  const [saved, setSaved] = useState<JobItem[]>([]);
  const [busy, setBusy] = useState(false);

  const syncFormFields = (p: CvProfile) => {
    setTitlesRaw((p.target_titles || []).join('، '));
    setSkillsRaw((p.skills || []).join('، '));
    setLocsRaw((p.locations || []).join('، '));
  };

  const loadBase = useCallback(async () => {
    try {
      const [p, s, np] = await Promise.all([
        apiFetch<CvProfile>('/v1/jobs/profile'),
        apiFetch<JobItem[]>('/v1/jobs/saved'),
        apiFetch<NewsPrefs>('/v1/jobs/news/prefs').catch(() => ({
          favorite_news: [],
          favorite_sources: [],
          hidden_sources: [],
        })),
      ]);
      setCv(p);
      syncFormFields(p);
      setSaved(s);
      setNewsPrefs(np);
      if (!p.full_name && !p.cv_text && (p.skills || []).length === 0) {
        setEditingCv(false);
      }
    } catch {
      /* ignore */
    }
  }, []);

  useEffect(() => {
    loadBase();
  }, [loadBase]);

  async function handleImportCvFile(file: File | null) {
    if (!file) return;
    setImportingCv(true);
    try {
      const fd = new FormData();
      fd.append('file', file);
      const res = await fetch('/v1/jobs/profile/import-cv', {
        method: 'POST',
        credentials: 'include',
        body: fd,
      });
      const data = await res.json();
      if (!res.ok) {
        throw new Error(data.detail || 'تعذر تحليل ملف السيرة الذاتية');
      }
      setCv(data.profile);
      syncFormFields(data.profile);
      setEditingCv(false);
      onNotify(`تم استيراد وتحليل السيرة الذاتية (${file.name}) بنجاح!`);
    } catch (e: any) {
      onNotify(e?.message || 'تعذر استيراد السيرة الذاتية');
    } finally {
      setImportingCv(false);
    }
  }

  async function saveProfile() {
    const splitList = (raw: string) =>
      raw
        .split(/[,،\n]+/)
        .map((x) => x.trim())
        .filter(Boolean);
    const payload: CvProfile = {
      ...cv,
      target_titles: splitList(titlesRaw),
      skills: splitList(skillsRaw),
      locations: splitList(locsRaw),
    };
    try {
      await apiFetch('/v1/jobs/profile', { method: 'PUT', body: JSON.stringify(payload) });
      setCv(payload);
      setEditingCv(false);
      onNotify('تم حفظ ملفك المهني وسيرتك الذاتية بنجاح');
    } catch (e: any) {
      onNotify(e.message || 'تعذر حفظ الملف المهني');
    }
  }

  async function runSearch() {
    setBusy(true);
    try {
      const res = await apiFetch<{ results: JobItem[] }>('/v1/jobs/search', {
        method: 'POST',
        body: JSON.stringify({ query, location, use_cv: true, limit: 15 }),
      });
      setResults(res.results);
      if (res.results.length === 0) onNotify('لم يتم العثور على وظائف مطابقة، جرّب كلمة بحث أوسع.');
    } catch (e: any) {
      onNotify(e.message || 'تعذر البحث عن الوظائف');
    } finally {
      setBusy(false);
    }
  }

  async function loadNews() {
    setBusy(true);
    try {
      const res = await apiFetch<{ results: JobItem[]; prefs?: NewsPrefs }>(
        `/v1/jobs/news?q=${encodeURIComponent(query)}`
      );
      setNews(res.results);
      if (res.prefs) setNewsPrefs(res.prefs);
    } catch (e: any) {
      onNotify(e.message || 'تعذر جلب أخبار الوظائف');
    } finally {
      setBusy(false);
    }
  }

  async function toggleFavoriteNews(item: { title: string; source: string; url: string; published_at?: string }) {
    try {
      const res = await apiFetch<{ favorited: boolean; prefs: NewsPrefs }>('/v1/jobs/news/favorites', {
        method: 'POST',
        body: JSON.stringify({
          title: item.title,
          source: item.source,
          url: item.url,
          published_at: item.published_at || '',
        }),
      });
      setNewsPrefs(res.prefs);
      setNews((prev) =>
        prev.map((n) => (n.url === item.url ? { ...n, is_favorite_news: res.favorited } : n))
      );
      onNotify(res.favorited ? 'أُضيف الخبر إلى المفضلة ⭐' : 'أُزيل الخبر من المفضلة');
    } catch (e: any) {
      onNotify(e?.message || 'تعذر تحديث المفضلة');
    }
  }

  async function sourceAction(source: string, action: 'favorite' | 'unfavorite' | 'hide' | 'unhide') {
    try {
      const res = await apiFetch<{ prefs: NewsPrefs }>('/v1/jobs/news/sources', {
        method: 'POST',
        body: JSON.stringify({ source, action }),
      });
      setNewsPrefs(res.prefs);
      if (action === 'hide') {
        setNews((prev) => prev.filter((n) => n.source !== source));
        onNotify(`تم إخفاء المصدر: ${source}`);
      } else if (action === 'unhide') {
        onNotify(`تمت استعادة المصدر: ${source} — اضغط تحديث لعرض أخباره`);
      } else {
        const isFav = action === 'favorite';
        setNews((prev) =>
          prev
            .map((n) => (n.source === source ? { ...n, is_favorite_source: isFav } : n))
            .sort((a, b) => Number(Boolean(b.is_favorite_source)) - Number(Boolean(a.is_favorite_source)))
        );
        onNotify(isFav ? `تم تفضيل المصدر: ${source}` : `أُلغي تفضيل المصدر: ${source}`);
      }
    } catch (e: any) {
      onNotify(e?.message || 'تعذر تحديث المصدر');
    }
  }

  async function saveJob(job: JobItem) {
    try {
      await apiFetch('/v1/jobs/saved', { method: 'POST', body: JSON.stringify(job) });
      onNotify('تم حفظ الوظيفة');
      loadBase();
    } catch (e: any) {
      onNotify(e.message || 'تعذر الحفظ');
    }
  }

  async function removeSaved(id?: string) {
    if (!id) return;
    await apiFetch(`/v1/jobs/saved/${id}`, { method: 'DELETE' });
    loadBase();
  }

  const hasStructuredCv = Boolean(
    cv.full_name || cv.summary || (cv.skills || []).length > 0 || (cv.experience || []).length > 0 || cv.cv_text
  );

  const visibleNews =
    newsFilter === 'fav_news'
      ? newsPrefs.favorite_news.map((f) => ({
          title: f.title,
          company: f.source,
          location: '',
          source: f.source,
          url: f.url,
          match_score: 0,
          published_at: f.published_at,
          is_favorite_news: true,
          is_favorite_source: newsPrefs.favorite_sources.includes(f.source),
        }))
      : newsFilter === 'fav_sources'
      ? news.filter((n) => newsPrefs.favorite_sources.includes(n.source))
      : news;

  return (
    <div className="flex-1 overflow-y-auto p-5 md:p-8">
      <div className="max-w-5xl mx-auto space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h1 className="text-2xl font-extrabold flex items-center gap-2.5">
              <Briefcase className="w-6 h-6" /> صيّاد الوظائف وLinkedIn
            </h1>
            <p className="text-xs sm:text-sm mt-1" style={{ color: 'var(--s-secondary)' }}>
              مطابقة ذكية مع سيرتك الذاتية، أخبار توظيف مصفّاة ومخصّصة بمصادرك المفضلة، وتقديم بموافقتك.
            </p>
          </div>
          <Button
            variant="outline"
            size="sm"
            onClick={() => onAskSanad('ابحث لي الآن عن أفضل الوظائف المناسبة لسيرتي الذاتية وأحدث أخبار الوظائف مع روابطها ومصادرها.')}
          >
            <MessageSquare data-icon="inline-start" /> بحث عبر سند
          </Button>
        </div>

        {/* Segmented Glass Tabs */}
        <div className="s-tabs-track flex-wrap">
          {[
            { id: 'search', label: 'البحث والمطابقة', icon: <Search className="w-3.5 h-3.5" /> },
            { id: 'news', label: 'أخبار ومصادر الوظائف', icon: <Newspaper className="w-3.5 h-3.5" /> },
            { id: 'saved', label: `المحفوظة (${saved.length})`, icon: <Bookmark className="w-3.5 h-3.5" /> },
            { id: 'cv', label: 'سيرتي الذاتية', icon: <FileText className="w-3.5 h-3.5" /> },
          ].map((t) => (
            <button
              key={t.id}
              type="button"
              data-active={tab === t.id}
              onClick={() => {
                setTab(t.id as any);
                if (t.id === 'news' && news.length === 0) loadNews();
              }}
              className="s-tab cursor-pointer"
            >
              {t.icon} {t.label}
            </button>
          ))}
        </div>

        {/* SEARCH TAB */}
        {tab === 'search' && (
          <div className="space-y-4">
            <div className="s-card p-4 flex flex-wrap gap-3">
              <input value={query} onChange={(e) => setQuery(e.target.value)} onKeyDown={(e) => { if (e.key === 'Enter') runSearch(); }} placeholder="المسمى الوظيفي (اتركه فارغاً لاستخدام سيرتك الذاتية)" className="flex-1 min-w-[200px] px-4 py-2.5 text-sm s-input text-center" />
              <input value={location} onChange={(e) => setLocation(e.target.value)} placeholder="المدينة (مثل الرياض)" className="w-40 px-4 py-2.5 text-sm s-input text-center" />
              <Button disabled={busy} onClick={runSearch}>
                {busy ? 'جاري البحث...' : 'بحث حي'}
              </Button>
            </div>

            <div className="space-y-2.5">
              {results.map((j, idx) => (
                <div key={`${j.url}_${idx}`} className="s-card p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-4">
                  <div className="space-y-1 min-w-0">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-bold text-sm">{j.title}</span>
                      <Badge variant={j.match_score >= 70 ? 'default' : 'secondary'}>
                        تطابق {j.match_score}%
                      </Badge>
                      <span className="s-chip">{j.source}</span>
                    </div>
                    <div className="text-xs" style={{ color: 'var(--s-secondary)' }}>
                      {j.company} {j.location ? `· ${j.location}` : ''}
                    </div>
                    {j.matched_skills && j.matched_skills.length > 0 && (
                      <div className="flex flex-wrap gap-1 pt-1">
                        {j.matched_skills.map((s) => (
                          <span key={s} className="text-[11px] px-2.5 py-0.5 rounded-full" style={{ background: 'var(--s-success-bg)', color: 'var(--s-success)' }}>{s}</span>
                        ))}
                      </div>
                    )}
                  </div>
                  <div className="flex flex-wrap items-center gap-2 shrink-0">
                    {j.url && (
                      <a href={j.url} target="_blank" rel="noreferrer" className="px-3 py-1.5 text-xs s-btn-ghost flex items-center gap-1">
                        <ExternalLink className="w-3.5 h-3.5" /> المصدر
                      </a>
                    )}
                    <button onClick={() => saveJob(j)} className="px-3 py-1.5 text-xs s-btn-ghost cursor-pointer">حفظ</button>
                    {j.url && (
                      <button
                        onClick={() => onAskSanad(`جهّز لي التقديم على وظيفة "${j.title}" في "${j.company}" عبر الرابط: ${j.url} اعتماداً على سيرتي الذاتية واطلب موافقتي قبل الإرسال.`)}
                        className="px-3 py-1.5 text-xs s-btn-primary flex items-center gap-1 cursor-pointer"
                      >
                        <Send className="w-3.5 h-3.5" /> قدّم بموافقتي
                      </button>
                    )}
                  </div>
                </div>
              ))}
              {!busy && results.length === 0 && (
                <div className="s-card p-10 text-center text-sm" style={{ color: 'var(--s-secondary)' }}>
                  اضغط «بحث حي» لجلب الوظائف المتاحة من LinkedIn ومصادر التوظيف ومطابقتها مع سيرتك الذاتية.
                </div>
              )}
            </div>
          </div>
        )}

        {/* NEWS TAB (Filtered + Favorite News + Favorite/Hidden Sources) */}
        {tab === 'news' && (
          <div className="space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div className="s-tabs-track flex-wrap">
                <button type="button" data-active={newsFilter === 'all'} onClick={() => setNewsFilter('all')} className="s-tab text-xs cursor-pointer">
                  الكل ({news.length})
                </button>
                <button type="button" data-active={newsFilter === 'fav_news'} onClick={() => setNewsFilter('fav_news')} className="s-tab text-xs cursor-pointer">
                  الأخبار المفضلة ({newsPrefs.favorite_news.length})
                </button>
                <button type="button" data-active={newsFilter === 'fav_sources'} onClick={() => setNewsFilter('fav_sources')} className="s-tab text-xs cursor-pointer">
                  مصادري المفضلة ({newsPrefs.favorite_sources.length})
                </button>
              </div>
              <Button variant="outline" size="sm" disabled={busy} onClick={loadNews}>
                {busy ? 'جاري التحديث...' : 'تحديث الأخبار المصفّاة'}
              </Button>
            </div>

            {newsPrefs.hidden_sources.length > 0 && (
              <div className="s-card p-3 flex flex-wrap items-center gap-2 text-xs">
                <span style={{ color: 'var(--s-muted)' }}>مصادر مخفية:</span>
                {newsPrefs.hidden_sources.map((src) => (
                  <button
                    key={src}
                    type="button"
                    onClick={() => sourceAction(src, 'unhide')}
                    className="s-chip cursor-pointer hover:brightness-125 inline-flex items-center gap-1"
                    title="استعادة المصدر"
                  >
                    <RotateCcw className="w-3 h-3" /> {src}
                  </button>
                ))}
              </div>
            )}

            <div className="grid grid-cols-1 md:grid-cols-2 gap-3.5">
              {visibleNews.map((n, idx) => (
                <article
                  key={`${n.url}_${idx}`}
                  className="s-card p-4 flex flex-col justify-between gap-3.5"
                  style={n.is_favorite_source ? { borderColor: 'var(--s-warning)' } : undefined}
                >
                  <div className="space-y-2">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <button
                        type="button"
                        onClick={() => sourceAction(n.source, n.is_favorite_source ? 'unfavorite' : 'favorite')}
                        className="s-chip cursor-pointer inline-flex items-center gap-1 transition-all"
                        style={
                          n.is_favorite_source
                            ? { background: 'var(--s-warning-bg)', color: 'var(--s-warning)', borderColor: 'transparent' }
                            : undefined
                        }
                        title={n.is_favorite_source ? 'إزالة من المصادر المفضلة' : 'تفضيل هذا المصدر'}
                      >
                        <Star className={`w-3 h-3 ${n.is_favorite_source ? 'fill-current' : ''}`} />
                        {n.source}
                      </button>

                      <div className="flex items-center gap-1">
                        {n.match_score > 0 && (
                          <span className="text-[11px] px-2 py-0.5 rounded-full" style={{ background: 'var(--s-success-bg)', color: 'var(--s-success)' }}>
                            تطابق {n.match_score}%
                          </span>
                        )}
                        <button
                          type="button"
                          onClick={() => toggleFavoriteNews(n)}
                          className="p-1.5 rounded-lg s-row cursor-pointer"
                          title={n.is_favorite_news ? 'إزالة من المفضلة' : 'حفظ الخبر في المفضلة'}
                          aria-label="تفضيل الخبر"
                        >
                          <Bookmark className={`w-4 h-4 ${n.is_favorite_news ? 'fill-current' : ''}`} style={{ color: n.is_favorite_news ? 'var(--s-accent)' : 'var(--s-muted)' }} />
                        </button>
                        <button
                          type="button"
                          onClick={() => sourceAction(n.source, 'hide')}
                          className="p-1.5 rounded-lg s-row cursor-pointer"
                          title="إخفاء أخبار هذا المصدر"
                          aria-label="إخفاء المصدر"
                        >
                          <EyeOff className="w-3.5 h-3.5" style={{ color: 'var(--s-muted)' }} />
                        </button>
                      </div>
                    </div>

                    <h3 className="font-bold text-sm leading-relaxed">{n.title}</h3>
                  </div>

                  <div className="flex items-center justify-between gap-2 pt-2.5 border-t text-xs" style={{ borderColor: 'var(--s-border)' }}>
                    <span className="text-[11px]" style={{ color: 'var(--s-muted)' }}>
                      {n.published_at ? n.published_at.slice(0, 16) : 'إعلان توظيف حديث'}
                    </span>
                    {n.url && (
                      <a href={n.url} target="_blank" rel="noreferrer" className="font-bold flex items-center gap-1 hover:underline" style={{ color: 'var(--s-accent)' }}>
                        فتح الخبر <ExternalLink className="w-3 h-3" />
                      </a>
                    )}
                  </div>
                </article>
              ))}
            </div>

            {!busy && visibleNews.length === 0 && (
              <div className="s-card p-10 text-center text-sm" style={{ color: 'var(--s-secondary)' }}>
                {newsFilter === 'fav_news'
                  ? 'لم تُضف أخباراً إلى المفضلة بعد — اضغط أيقونة الحفظ على أي خبر.'
                  : newsFilter === 'fav_sources'
                  ? 'لم تفضّل مصدراً بعد — اضغط النجمة بجانب اسم المصدر لتمييزه.'
                  : 'اضغط «تحديث الأخبار المصفّاة» لجلب أحدث إعلانات التوظيف الموثّقة فقط.'}
              </div>
            )}
          </div>
        )}

        {/* SAVED TAB */}
        {tab === 'saved' && (
          <div className="space-y-2.5">
            {saved.length === 0 ? (
              <div className="s-card p-10 text-center text-sm" style={{ color: 'var(--s-secondary)' }}>لا توجد وظائف محفوظة بعد.</div>
            ) : (
              saved.map((j) => (
                <div key={j.id} className="s-card p-4 flex items-center justify-between gap-3">
                  <div>
                    <div className="font-bold text-sm">{j.title}</div>
                    <div className="text-xs" style={{ color: 'var(--s-secondary)' }}>{j.company} · {j.source} · تطابق {j.match_score}%</div>
                  </div>
                  <div className="flex items-center gap-2">
                    {j.url && <a href={j.url} target="_blank" rel="noreferrer" className="px-3 py-1.5 text-xs s-btn-ghost">فتح</a>}
                    <button onClick={() => removeSaved(j.id)} className="p-2 s-btn-danger cursor-pointer" aria-label="حذف"><Trash2 className="w-3.5 h-3.5" /></button>
                  </div>
                </div>
              ))
            )}
          </div>
        )}

        {/* CV PROFILE TAB (PDF Import + Structured Showcase + Manual Editor) */}
        {tab === 'cv' && (
          <div className="space-y-5">
            {/* Upload / Import Card */}
            <div className="s-card p-5 flex flex-col sm:flex-row sm:items-center justify-between gap-4" style={{ borderStyle: 'dashed' }}>
              <div className="flex items-center gap-3.5">
                <div className="size-12 rounded-2xl flex items-center justify-center shrink-0" style={{ background: 'var(--accent)', color: 'var(--primary)' }}>
                  <Upload className="w-5 h-5" />
                </div>
                <div>
                  <div className="text-sm font-extrabold">استيراد السيرة الذاتية من ملف PDF</div>
                  <div className="text-xs mt-0.5" style={{ color: 'var(--s-secondary)' }}>
                    يستخرج سند الاسم، التواصل، الملخص، المهارات، الخبرات، التعليم والشهادات تلقائياً (PDF / TXT / MD).
                  </div>
                </div>
              </div>
              <div className="flex items-center gap-2 shrink-0">
                <input
                  ref={cvFileRef}
                  type="file"
                  accept=".pdf,.txt,.md"
                  className="hidden"
                  onChange={(e) => {
                    handleImportCvFile(e.target.files?.[0] || null);
                    e.target.value = '';
                  }}
                />
                <button
                  type="button"
                  disabled={importingCv}
                  onClick={() => cvFileRef.current?.click()}
                  className="s-btn-primary px-5 py-2.5 text-xs sm:text-sm flex items-center gap-2 cursor-pointer"
                >
                  {importingCv ? <Loader2 className="w-4 h-4 animate-spin" /> : <Upload className="w-4 h-4" />}
                  <span>{importingCv ? 'جاري التحليل...' : 'رفع واستيراد PDF'}</span>
                </button>
                {hasStructuredCv && (
                  <button
                    type="button"
                    onClick={() => setEditingCv((v) => !v)}
                    className="s-btn-ghost px-3.5 py-2.5 text-xs flex items-center gap-1.5 cursor-pointer"
                  >
                    <Edit3 className="w-3.5 h-3.5" />
                    {editingCv ? 'عرض البطاقة' : 'تعديل'}
                  </button>
                )}
              </div>
            </div>

            {/* Structured Professional CV View */}
            {hasStructuredCv && !editingCv && (
              <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
                {/* Identity & Summary */}
                <div className="lg:col-span-8 space-y-4">
                  <div className="s-card p-5 space-y-3">
                    <div className="flex flex-wrap items-start justify-between gap-3">
                      <div>
                        <h2 className="text-xl font-extrabold">{cv.full_name || 'ملفك المهني'}</h2>
                        {(cv.target_titles || []).length > 0 && (
                          <div className="flex flex-wrap gap-1.5 mt-2">
                            {cv.target_titles.map((t) => (
                              <Badge key={t} variant="default">{t}</Badge>
                            ))}
                          </div>
                        )}
                      </div>
                      <span className="s-chip font-bold">
                        {cv.experience_years > 0 ? `${cv.experience_years} سنوات خبرة` : 'ملف جاهز'}
                      </span>
                    </div>

                    <div className="flex flex-wrap gap-3 text-xs pt-1" style={{ color: 'var(--s-secondary)' }}>
                      {cv.email && <span className="inline-flex items-center gap-1"><Mail className="w-3.5 h-3.5" /> {cv.email}</span>}
                      {cv.phone && <span className="inline-flex items-center gap-1"><Phone className="w-3.5 h-3.5" /> {cv.phone}</span>}
                      {(cv.locations || []).length > 0 && <span className="inline-flex items-center gap-1"><MapPin className="w-3.5 h-3.5" /> {cv.locations.join('، ')}</span>}
                    </div>

                    {cv.source_filename && (
                      <div className="text-[11px]" style={{ color: 'var(--s-muted)' }}>
                        المصدر المستورد: {cv.source_filename}
                      </div>
                    )}
                  </div>

                  {cv.summary && (
                    <div className="s-card p-5 space-y-2">
                      <div className="text-sm font-bold">الملخص المهني</div>
                      <p className="text-xs sm:text-sm leading-relaxed" style={{ color: 'var(--s-secondary)' }}>{cv.summary}</p>
                    </div>
                  )}

                  {(cv.experience || []).length > 0 && (
                    <div className="s-card p-5 space-y-3">
                      <div className="text-sm font-bold flex items-center gap-2"><Briefcase className="w-4 h-4" /> الخبرات العملية</div>
                      <ul className="space-y-2 text-xs sm:text-sm">
                        {cv.experience!.map((item, i) => (
                          <li key={i} className="p-3 rounded-xl" style={{ background: 'var(--secondary)', border: '1px solid var(--s-border)' }}>
                            {item}
                          </li>
                        ))}
                      </ul>
                    </div>
                  )}
                </div>

                {/* Side Rail: Skills, Education, Certs, Languages */}
                <div className="lg:col-span-4 space-y-4">
                  {(cv.skills || []).length > 0 && (
                    <div className="s-card p-5 space-y-2.5">
                      <div className="text-sm font-bold">المهارات ({cv.skills.length})</div>
                      <div className="flex flex-wrap gap-1.5">
                        {cv.skills.map((sk) => (
                          <span key={sk} className="px-2.5 py-1 rounded-full text-xs font-medium" style={{ background: 'var(--s-success-bg)', color: 'var(--s-success)' }}>
                            {sk}
                          </span>
                        ))}
                      </div>
                    </div>
                  )}

                  {(cv.education || []).length > 0 && (
                    <div className="s-card p-5 space-y-2.5">
                      <div className="text-sm font-bold flex items-center gap-2"><GraduationCap className="w-4 h-4" /> التعليم</div>
                      <ul className="space-y-1.5 text-xs" style={{ color: 'var(--s-secondary)' }}>
                        {cv.education!.map((ed, i) => <li key={i}>• {ed}</li>)}
                      </ul>
                    </div>
                  )}

                  {(cv.certifications || []).length > 0 && (
                    <div className="s-card p-5 space-y-2.5">
                      <div className="text-sm font-bold flex items-center gap-2"><Award className="w-4 h-4" /> الشهادات والدورات</div>
                      <ul className="space-y-1.5 text-xs" style={{ color: 'var(--s-secondary)' }}>
                        {cv.certifications!.map((c, i) => <li key={i}>• {c}</li>)}
                      </ul>
                    </div>
                  )}

                  {(cv.languages || []).length > 0 && (
                    <div className="s-card p-5 space-y-2.5">
                      <div className="text-sm font-bold flex items-center gap-2"><Languages className="w-4 h-4" /> اللغات</div>
                      <div className="flex flex-wrap gap-1.5">
                        {cv.languages!.map((l) => <span key={l} className="s-chip">{l}</span>)}
                      </div>
                    </div>
                  )}
                </div>
              </div>
            )}

            {/* Manual Editor Form (shown if editing or no CV yet) */}
            {(editingCv || !hasStructuredCv) && (
              <div className="s-card p-5 space-y-4">
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                  <div className="space-y-1">
                    <label className="text-xs" style={{ color: 'var(--s-secondary)' }}>الاسم الكامل</label>
                    <input value={cv.full_name} onChange={(e) => setCv({ ...cv, full_name: e.target.value })} placeholder="اسمك المهني" className="w-full px-4 py-2.5 text-sm s-input text-center" />
                  </div>
                  <div className="space-y-1">
                    <label className="text-xs" style={{ color: 'var(--s-secondary)' }}>سنوات الخبرة</label>
                    <input type="number" min={0} max={50} value={cv.experience_years} onChange={(e) => setCv({ ...cv, experience_years: Number(e.target.value) || 0 })} className="w-full px-4 py-2.5 text-sm s-input text-center" />
                  </div>
                  <div className="space-y-1 sm:col-span-2">
                    <label className="text-xs" style={{ color: 'var(--s-secondary)' }}>المسميات الوظيفية المستهدفة (افصل بينها بفاصلة)</label>
                    <input value={titlesRaw} onChange={(e) => setTitlesRaw(e.target.value)} placeholder="مهندس برمجيات، مطور Python، مدير منتج" className="w-full px-4 py-2.5 text-sm s-input text-center" />
                  </div>
                  <div className="space-y-1 sm:col-span-2">
                    <label className="text-xs" style={{ color: 'var(--s-secondary)' }}>المهارات الأساسية (افصل بينها بفاصلة)</label>
                    <input value={skillsRaw} onChange={(e) => setSkillsRaw(e.target.value)} placeholder="Python, FastAPI, React, Docker, Kotlin, SQL" className="w-full px-4 py-2.5 text-sm s-input text-center" />
                  </div>
                  <div className="space-y-1 sm:col-span-2">
                    <label className="text-xs" style={{ color: 'var(--s-secondary)' }}>المدن المفضلة</label>
                    <input value={locsRaw} onChange={(e) => setLocsRaw(e.target.value)} placeholder="الرياض، جدة، عن بُعد" className="w-full px-4 py-2.5 text-sm s-input text-center" />
                  </div>
                  <div className="space-y-1 sm:col-span-2">
                    <label className="text-xs" style={{ color: 'var(--s-secondary)' }}>نص السيرة الذاتية الكامل</label>
                    <textarea rows={6} value={cv.cv_text} onChange={(e) => setCv({ ...cv, cv_text: e.target.value })} placeholder="أو الصق نص سيرتك الذاتية هنا مباشرة..." className="w-full px-4 py-2.5 text-sm s-input" />
                  </div>
                </div>
                <div className="flex justify-end gap-2">
                  {hasStructuredCv && (
                    <button type="button" onClick={() => setEditingCv(false)} className="s-btn-ghost px-4 py-2 text-xs cursor-pointer">
                      إلغاء
                    </button>
                  )}
                  <Button onClick={saveProfile}>حفظ السيرة الذاتية</Button>
                </div>
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
