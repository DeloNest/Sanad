import { useCallback, useEffect, useState } from 'react';
import { Button, Chip } from '@heroui/react';
import { Briefcase, Newspaper, Bookmark, FileText, Search, ExternalLink, Send, Trash2, Sparkles } from 'lucide-react';
import { apiFetch } from './api';

interface CvProfile {
  full_name: string;
  target_titles: string[];
  skills: string[];
  locations: string[];
  experience_years: number;
  cv_text: string;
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

  const [query, setQuery] = useState('');
  const [location, setLocation] = useState('');
  const [results, setResults] = useState<JobItem[]>([]);
  const [news, setNews] = useState<JobItem[]>([]);
  const [saved, setSaved] = useState<JobItem[]>([]);
  const [busy, setBusy] = useState(false);

  const loadBase = useCallback(async () => {
    try {
      const [p, s] = await Promise.all([
        apiFetch<CvProfile>('/v1/jobs/profile'),
        apiFetch<JobItem[]>('/v1/jobs/saved'),
      ]);
      setCv(p);
      setTitlesRaw((p.target_titles || []).join('، '));
      setSkillsRaw((p.skills || []).join('، '));
      setLocsRaw((p.locations || []).join('، '));
      setSaved(s);
    } catch {
      /* ignore */
    }
  }, []);

  useEffect(() => {
    loadBase();
  }, [loadBase]);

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
      const res = await apiFetch<{ results: JobItem[] }>(`/v1/jobs/news?q=${encodeURIComponent(query)}`);
      setNews(res.results);
    } catch (e: any) {
      onNotify(e.message || 'تعذر جلب أخبار الوظائف');
    } finally {
      setBusy(false);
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

  return (
    <div className="flex-1 overflow-y-auto p-6 md:p-8">
      <div className="max-w-4xl mx-auto space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h1 className="text-2xl font-bold flex items-center gap-2.5">
              <Briefcase className="w-6 h-6" /> صيّاد الوظائف وLinkedIn
            </h1>
            <p className="text-sm mt-1" style={{ color: 'var(--s-secondary)' }}>
              مطابقة الوظائف مع سيرتك الذاتية، أخبار التوظيف ومصادرها، وتجهيز التقديم على LinkedIn بموافقتك.
            </p>
          </div>
          <Button
            className="s-btn-ghost px-4 py-2 text-sm flex items-center gap-2"
            onPress={() => onAskSanad('ابحث لي الآن عن أفضل الوظائف المناسبة لسيرتي الذاتية وأحدث أخبار الوظائف مع روابطها ومصادرها.')}
          >
            <Sparkles className="w-4 h-4" /> بحث ذكي عبر سند
          </Button>
        </div>

        {/* HeroUI-styled Tabs */}
        <div className="flex flex-wrap gap-2">
          {[
            { id: 'search', label: 'البحث والمطابقة', icon: <Search className="w-4 h-4" /> },
            { id: 'news', label: 'أخبار ومصادر الوظائف', icon: <Newspaper className="w-4 h-4" /> },
            { id: 'saved', label: `المحفوظة (${saved.length})`, icon: <Bookmark className="w-4 h-4" /> },
            { id: 'cv', label: 'سيرتي الذاتية', icon: <FileText className="w-4 h-4" /> },
          ].map((t) => (
            <button
              key={t.id}
              onClick={() => {
                setTab(t.id as any);
                if (t.id === 'news' && news.length === 0) loadNews();
              }}
              className={`px-4 py-2 text-sm flex items-center gap-2 ${tab === t.id ? 's-btn-primary' : 's-btn-ghost'}`}
            >
              {t.icon} {t.label}
            </button>
          ))}
        </div>

        {/* SEARCH TAB */}
        {tab === 'search' && (
          <div className="space-y-4">
            <div className="s-card p-4 flex flex-wrap gap-3">
              <input value={query} onChange={(e) => setQuery(e.target.value)} onKeyDown={(e) => { if (e.key === 'Enter') runSearch(); }} placeholder="المسمى الوظيفي (اتركه فارغاً لاستخدام سيرتك الذاتية)" className="flex-1 min-w-[200px] px-3.5 py-2.5 text-sm s-input" />
              <input value={location} onChange={(e) => setLocation(e.target.value)} placeholder="المدينة (مثل الرياض)" className="w-40 px-3.5 py-2.5 text-sm s-input" />
              <Button className="s-btn-primary px-5 py-2.5 text-sm" isDisabled={busy} onPress={runSearch}>
                {busy ? 'جاري البحث...' : 'بحث حي'}
              </Button>
            </div>

            <div className="space-y-2.5">
              {results.map((j, idx) => (
                <div key={`${j.url}_${idx}`} className="s-card p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-4">
                  <div className="space-y-1 min-w-0">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-semibold text-sm">{j.title}</span>
                      <Chip
                        size="sm"
                        className="s-chip"
                        style={{ color: j.match_score >= 70 ? 'var(--s-success)' : 'var(--s-secondary)' }}
                      >
                        تطابق {j.match_score}%
                      </Chip>
                      <span className="s-chip">{j.source}</span>
                    </div>
                    <div className="text-xs" style={{ color: 'var(--s-secondary)' }}>
                      {j.company} {j.location ? `· ${j.location}` : ''}
                    </div>
                    {j.matched_skills && j.matched_skills.length > 0 && (
                      <div className="flex flex-wrap gap-1 pt-1">
                        {j.matched_skills.map((s) => (
                          <span key={s} className="text-[11px] px-2 py-0.5 rounded-md" style={{ background: 'var(--s-canvas)', color: 'var(--s-secondary)' }}>{s}</span>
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
                    <button onClick={() => saveJob(j)} className="px-3 py-1.5 text-xs s-btn-ghost">حفظ</button>
                    {j.url && (
                      <button
                        onClick={() => onAskSanad(`جهّز لي التقديم على وظيفة "${j.title}" في "${j.company}" عبر الرابط: ${j.url} اعتماداً على سيرتي الذاتية واطلب موافقتي قبل الإرسال.`)}
                        className="px-3 py-1.5 text-xs s-btn-primary flex items-center gap-1"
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

        {/* NEWS TAB */}
        {tab === 'news' && (
          <div className="space-y-3">
            <div className="flex justify-end">
              <Button className="s-btn-ghost px-4 py-2 text-xs" isDisabled={busy} onPress={loadNews}>
                {busy ? 'جاري التحديث...' : 'تحديث أخبار الوظائف'}
              </Button>
            </div>
            {news.map((n, idx) => (
              <div key={`${n.url}_${idx}`} className="s-card p-4 flex items-center justify-between gap-3">
                <div className="space-y-1 min-w-0">
                  <div className="font-semibold text-sm">{n.title}</div>
                  <div className="text-xs flex items-center gap-2" style={{ color: 'var(--s-secondary)' }}>
                    <span className="s-chip">{n.source}</span>
                    {n.published_at && <span className="font-mono text-[11px]">{n.published_at.slice(0, 22)}</span>}
                  </div>
                </div>
                {n.url && (
                  <a href={n.url} target="_blank" rel="noreferrer" className="px-3.5 py-1.5 text-xs s-btn-ghost shrink-0 flex items-center gap-1">
                    <ExternalLink className="w-3.5 h-3.5" /> فتح الخبر
                  </a>
                )}
              </div>
            ))}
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
                    <div className="font-semibold text-sm">{j.title}</div>
                    <div className="text-xs" style={{ color: 'var(--s-secondary)' }}>{j.company} · {j.source} · تطابق {j.match_score}%</div>
                  </div>
                  <div className="flex items-center gap-2">
                    {j.url && <a href={j.url} target="_blank" rel="noreferrer" className="px-3 py-1.5 text-xs s-btn-ghost">فتح</a>}
                    <button onClick={() => removeSaved(j.id)} className="p-2 s-btn-danger" aria-label="حذف"><Trash2 className="w-3.5 h-3.5" /></button>
                  </div>
                </div>
              ))
            )}
          </div>
        )}

        {/* CV PROFILE TAB */}
        {tab === 'cv' && (
          <div className="s-card p-5 space-y-4">
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div className="space-y-1">
                <label className="text-xs" style={{ color: 'var(--s-secondary)' }}>الاسم الكامل</label>
                <input value={cv.full_name} onChange={(e) => setCv({ ...cv, full_name: e.target.value })} placeholder="اسمك المهني" className="w-full px-3.5 py-2.5 text-sm s-input" />
              </div>
              <div className="space-y-1">
                <label className="text-xs" style={{ color: 'var(--s-secondary)' }}>سنوات الخبرة</label>
                <input type="number" min={0} max={50} value={cv.experience_years} onChange={(e) => setCv({ ...cv, experience_years: Number(e.target.value) || 0 })} className="w-full px-3.5 py-2.5 text-sm s-input" />
              </div>
              <div className="space-y-1 sm:col-span-2">
                <label className="text-xs" style={{ color: 'var(--s-secondary)' }}>المسميات الوظيفية المستهدفة (افصل بينها بفاصلة)</label>
                <input value={titlesRaw} onChange={(e) => setTitlesRaw(e.target.value)} placeholder="مهندس برمجيات، مطور Python، مدير منتج" className="w-full px-3.5 py-2.5 text-sm s-input" />
              </div>
              <div className="space-y-1 sm:col-span-2">
                <label className="text-xs" style={{ color: 'var(--s-secondary)' }}>المهارات الأساسية (افصل بينها بفاصلة)</label>
                <input value={skillsRaw} onChange={(e) => setSkillsRaw(e.target.value)} placeholder="Python, FastAPI, React, Docker, Kotlin, SQL" className="w-full px-3.5 py-2.5 text-sm s-input" />
              </div>
              <div className="space-y-1 sm:col-span-2">
                <label className="text-xs" style={{ color: 'var(--s-secondary)' }}>المدن المفضلة</label>
                <input value={locsRaw} onChange={(e) => setLocsRaw(e.target.value)} placeholder="الرياض، جدة، عن بُعد" className="w-full px-3.5 py-2.5 text-sm s-input" />
              </div>
              <div className="space-y-1 sm:col-span-2">
                <label className="text-xs" style={{ color: 'var(--s-secondary)' }}>نص السيرة الذاتية الكامل (يستخدمه سند في المطابقة وصياغة رسائل التقديم)</label>
                <textarea rows={7} value={cv.cv_text} onChange={(e) => setCv({ ...cv, cv_text: e.target.value })} placeholder="الصق ملخص سيرتك الذاتية وخبراتك ومشاريعك وشهاداتك هنا..." className="w-full px-3.5 py-2.5 text-sm s-input" />
              </div>
            </div>
            <div className="flex justify-end">
              <Button className="s-btn-primary px-6 py-2.5 text-sm" onPress={saveProfile}>حفظ السيرة الذاتية</Button>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
