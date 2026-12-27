import { useCallback, useEffect, useState } from 'react';
import { Button } from '@/components/ui/button';
import { Badge } from '@/components/ui/badge';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Textarea } from '@/components/ui/textarea';
import { Check, Play, Plus, Trash2, X } from 'lucide-react';
import { apiFetch } from './api';

interface AgentTaskItem {
  id: string;
  kind: string;
  status: string;
  attempt_count: number;
  error: string | null;
  created_at: string;
}

interface ScheduledJobItem {
  id: string;
  kind: string;
  run_at: string;
  status: string;
  payload: {
    title?: string;
    prompt?: string;
    summary_ar?: string;
    recurrence?: string;
    last_run_at?: string;
    last_result_preview?: string;
    last_error?: string;
  };
}

interface SkillItem {
  id: string;
  name: string;
  description: string;
  status: string;
  source: string;
  steps?: Array<{ step?: number; instruction?: string }>;
}

interface UsageSummary {
  total_requests?: number;
  total_tokens_in?: number;
  total_tokens_out?: number;
  total_cost_usd?: number;
  by_model?: Array<{ model: string; calls: number; tokens_in: number; tokens_out: number; cost_usd: number }>;
}

interface Props {
  agentTasks: AgentTaskItem[];
  scheduledJobs: ScheduledJobItem[];
  skills: SkillItem[];
  onRefresh: () => void;
  onNotify: (msg: string) => void;
}

export default function RoutinesAndSkillsPanel({
  agentTasks,
  scheduledJobs,
  skills,
  onRefresh,
  onNotify,
}: Props) {
  const [subTab, setSubTab] = useState<'routines' | 'skills' | 'usage' | 'queue'>('routines');

  // New routine / reminder form
  const [kind, setKind] = useState<'routine' | 'reminder'>('routine');
  const [title, setTitle] = useState('');
  const [scheduleText, setScheduleText] = useState('كل يوم الساعة 8 صباحاً');
  const [prompt, setPrompt] = useState('');
  const [savingJob, setSavingJob] = useState(false);
  const [runningId, setRunningId] = useState<string | null>(null);

  // New skill form
  const [skillName, setSkillName] = useState('');
  const [skillDesc, setSkillDesc] = useState('');
  const [skillSteps, setSkillSteps] = useState('');
  const [savingSkill, setSavingSkill] = useState(false);

  // Usage telemetry
  const [usage, setUsage] = useState<UsageSummary | null>(null);

  const loadUsage = useCallback(async () => {
    try {
      const data = await apiFetch<UsageSummary>('/v1/workspace/usage');
      setUsage(data);
    } catch {
      setUsage(null);
    }
  }, []);

  useEffect(() => {
    if (subTab === 'usage') loadUsage();
  }, [subTab, loadUsage]);

  async function createSchedule() {
    if (!title.trim() || !scheduleText.trim()) {
      onNotify('أدخل العنوان وتوقيت التشغيل');
      return;
    }
    if (kind === 'routine' && !prompt.trim()) {
      onNotify('أدخل التعليمات التي سينفذها سند في الروتين التلقائي');
      return;
    }
    setSavingJob(true);
    try {
      await apiFetch('/v1/workspace/jobs/schedule', {
        method: 'POST',
        body: JSON.stringify({
          kind,
          title: title.trim(),
          schedule_text: scheduleText.trim(),
          prompt: kind === 'routine' ? prompt.trim() : undefined,
        }),
      });
      setTitle('');
      setPrompt('');
      onNotify(kind === 'routine' ? 'تم إنشاء الروتين التلقائي بنجاح' : 'تمت جدولة التذكير بنجاح');
      onRefresh();
    } catch (e: any) {
      onNotify(e.message || 'تعذر حفظ الجدولة');
    } finally {
      setSavingJob(false);
    }
  }

  async function runNow(jobId: string) {
    setRunningId(jobId);
    try {
      const res = await apiFetch<{ title?: string; reply?: string }>(`/v1/workspace/jobs/${jobId}/run-now`, {
        method: 'POST',
      });
      onNotify(`اكتمل تشغيل «${res.title || 'الروتين'}» وحُفظت النتيجة في المحادثات`);
      onRefresh();
    } catch (e: any) {
      onNotify(e.message || 'فشل تشغيل الروتين');
    } finally {
      setRunningId(null);
    }
  }

  async function deleteJob(jobId: string) {
    try {
      await apiFetch(`/v1/workspace/jobs/${jobId}`, { method: 'DELETE' });
      onNotify('تم حذف المهمة');
      onRefresh();
    } catch (e: any) {
      onNotify(e.message || 'تعذر الحذف');
    }
  }

  async function createSkill() {
    if (!skillName.trim() || !skillDesc.trim()) {
      onNotify('أدخل اسم المهارة ووصفها');
      return;
    }
    setSavingSkill(true);
    try {
      const stepsArr = skillSteps
        .split('\n')
        .map((s) => s.trim())
        .filter(Boolean)
        .map((instruction, idx) => ({ step: idx + 1, instruction }));
      const created = await apiFetch<{ id: string }>('/v1/workspace/skills/propose', {
        method: 'POST',
        body: JSON.stringify({
          name: skillName.trim(),
          description: skillDesc.trim(),
          steps: stepsArr.length > 0 ? stepsArr : [{ step: 1, instruction: skillDesc.trim() }],
          source: 'user_created',
        }),
      });
      await apiFetch(`/v1/workspace/skills/${created.id}/decide`, {
        method: 'POST',
        body: JSON.stringify({ decision: 'APPROVE' }),
      });
      setSkillName('');
      setSkillDesc('');
      setSkillSteps('');
      onNotify('تم حفظ وتفعيل المهارة في عقل سند');
      onRefresh();
    } catch (e: any) {
      onNotify(e.message || 'تعذر حفظ المهارة');
    } finally {
      setSavingSkill(false);
    }
  }

  const pendingSkillsCount = skills.filter((s) => s.status === 'PENDING_APPROVAL').length;

  return (
    <div className="flex-1 overflow-y-auto p-6 md:p-8">
      <div className="max-w-4xl mx-auto space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h1 className="text-2xl font-bold">الروتين والمهام والمهارات</h1>
            <p className="text-xs mt-1" style={{ color: 'var(--s-secondary)' }}>
              جدولة مهام تلقائية باللغة الطبيعية، إدارة مهارات سند المعتمدة، ومراقبة استهلاك الـ Tokens والتكلفة
            </p>
          </div>
          <div className="s-tabs-track">
            <button type="button" data-active={subTab === 'routines'} onClick={() => setSubTab('routines')} className="s-tab">
              الروتين والجدولة ({scheduledJobs.length})
            </button>
            <button type="button" data-active={subTab === 'skills'} onClick={() => setSubTab('skills')} className="s-tab">
              المهارات ({skills.length}{pendingSkillsCount > 0 ? ` · ${pendingSkillsCount} جديد` : ''})
            </button>
            <button type="button" data-active={subTab === 'usage'} onClick={() => setSubTab('usage')} className="s-tab">
              الاستهلاك والتكلفة
            </button>
            <button type="button" data-active={subTab === 'queue'} onClick={() => setSubTab('queue')} className="s-tab">
              الطابور ({agentTasks.length})
            </button>
          </div>
        </div>

        {subTab === 'routines' && (
          <div className="space-y-5">
            {/* Creator Card */}
            <div className="s-card p-5 space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h2 className="text-sm font-semibold">إنشاء روتين تلقائي أو تذكير باللغة الطبيعية</h2>
                <div className="s-tabs-track">
                  <button type="button" data-active={kind === 'routine'} onClick={() => setKind('routine')} className="s-tab text-xs">
                    روتين ذكي تلقائي
                  </button>
                  <button type="button" data-active={kind === 'reminder'} onClick={() => setKind('reminder')} className="s-tab text-xs">
                    تذكير عادي
                  </button>
                </div>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div className="space-y-1.5">
                  <Label className="text-xs">العنوان</Label>
                  <Input
                    value={title}
                    onChange={(e) => setTitle(e.target.value)}
                    placeholder={kind === 'routine' ? 'مثال: الإيجاز الصباحي الشامل' : 'مثال: تذكير اجتماع الفريق'}
                  />
                </div>
                <div className="space-y-1.5">
                  <Label className="text-xs">التوقيت والتكرار</Label>
                  <Input
                    value={scheduleText}
                    onChange={(e) => setScheduleText(e.target.value)}
                    placeholder="كل يوم الساعة 8 صباحاً / كل أحد 9 صباحاً / بعد ساعة"
                  />
                </div>
              </div>

              {kind === 'routine' && (
                <div className="space-y-1.5">
                  <Label className="text-xs">الأمر الذي سينفذه سند تلقائياً</Label>
                  <Textarea
                    rows={2}
                    value={prompt}
                    onChange={(e) => setPrompt(e.target.value)}
                    placeholder="مثال: افحص أحدث إيميلاتي ورسائل واتساب غير المقروءة ولخّص الأهم في نقاط مختصرة."
                  />
                </div>
              )}

              <div className="flex justify-end">
                <Button size="sm" disabled={savingJob} onClick={createSchedule}>
                  <Plus className="w-4 h-4" />
                  {savingJob ? 'جاري الحفظ...' : kind === 'routine' ? 'إضافة الروتين' : 'جدولة التذكير'}
                </Button>
              </div>
            </div>

            {/* Jobs List */}
            <div className="s-card p-5 space-y-2.5">
              <h2 className="text-sm font-semibold">المهام والروتين المجدول</h2>
              {scheduledJobs.length === 0 ? (
                <p className="text-xs py-3" style={{ color: 'var(--s-muted)' }}>
                  لا توجد مهام مجدولة بعد. جرّب إنشاء روتين صباحي يومي أعلاه أو اطلب ذلك مباشرة من سند في المحادثة.
                </p>
              ) : (
                scheduledJobs.map((j) => (
                  <div
                    key={j.id}
                    className="p-3.5 rounded-lg flex flex-col gap-2"
                    style={{ background: 'var(--s-canvas)', border: '1px solid var(--s-border)' }}
                  >
                    <div className="flex items-start justify-between gap-3">
                      <div className="min-w-0">
                        <div className="flex items-center gap-2 flex-wrap">
                          <span className="text-sm font-semibold">{j.payload.title || j.kind}</span>
                          <Badge variant={j.kind === 'routine' ? 'default' : 'secondary'}>
                            {j.kind === 'routine' ? 'روتين ذكي' : 'تذكير'}
                          </Badge>
                          {j.payload.recurrence && (
                            <Badge variant="outline">{j.payload.recurrence}</Badge>
                          )}
                          <Badge variant="secondary">{j.status}</Badge>
                        </div>
                        <div className="text-xs mt-1" style={{ color: 'var(--s-secondary)' }}>
                          {j.payload.summary_ar || j.run_at}
                        </div>
                        {j.payload.prompt && (
                          <div className="text-xs mt-1" style={{ color: 'var(--s-muted)' }}>
                            الأمر: {j.payload.prompt}
                          </div>
                        )}
                      </div>
                      <div className="flex items-center gap-1.5 shrink-0">
                        {j.kind === 'routine' && (
                          <Button
                            size="sm"
                            variant="outline"
                            disabled={runningId === j.id}
                            onClick={() => runNow(j.id)}
                          >
                            <Play className="w-3.5 h-3.5" />
                            {runningId === j.id ? 'جاري التشغيل...' : 'تشغيل الآن'}
                          </Button>
                        )}
                        <Button size="icon-sm" variant="ghost" onClick={() => deleteJob(j.id)} aria-label="حذف">
                          <Trash2 className="w-3.5 h-3.5" />
                        </Button>
                      </div>
                    </div>
                    {j.payload.last_result_preview && (
                      <div className="text-xs p-2.5 rounded-md border" style={{ borderColor: 'var(--s-border)', color: 'var(--s-secondary)' }}>
                        آخر نتيجة: {j.payload.last_result_preview}
                      </div>
                    )}
                    {j.payload.last_error && (
                      <div className="text-xs p-2 rounded-md" style={{ background: 'var(--s-danger-bg)', color: 'var(--s-danger)' }}>
                        آخر خطأ: {j.payload.last_error}
                      </div>
                    )}
                  </div>
                ))
              )}
            </div>
          </div>
        )}

        {subTab === 'skills' && (
          <div className="space-y-5">
            <div className="s-card p-5 space-y-3">
              <h2 className="text-sm font-semibold">تعليم سند مهارة جديدة دائمة</h2>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <Input value={skillName} onChange={(e) => setSkillName(e.target.value)} placeholder="اسم المهارة (مثال: صياغة إيميل رسمي)" />
                <Input value={skillDesc} onChange={(e) => setSkillDesc(e.target.value)} placeholder="متى يستخدمها سند؟" />
              </div>
              <Textarea
                rows={3}
                value={skillSteps}
                onChange={(e) => setSkillSteps(e.target.value)}
                placeholder="الخطوات (سطر لكل خطوة)..."
              />
              <div className="flex justify-end">
                <Button size="sm" disabled={savingSkill} onClick={createSkill}>
                  <Plus className="w-4 h-4" />
                  {savingSkill ? 'جاري الحفظ...' : 'حفظ وتفعيل المهارة'}
                </Button>
              </div>
            </div>

            <div className="s-card p-5 space-y-2.5">
              <h2 className="text-sm font-semibold">المهارات المقترحة والمعتمدة</h2>
              {skills.length === 0 ? (
                <p className="text-xs py-3" style={{ color: 'var(--s-muted)' }}>
                  لا توجد مهارات مسجّلة بعد. كل مهارة تعتمدها هنا تُحقن تلقائياً في سياق سند ليتبعها بدقة.
                </p>
              ) : (
                skills.map((s) => (
                  <div
                    key={s.id}
                    className="p-3.5 rounded-lg flex items-center justify-between gap-3"
                    style={{ background: 'var(--s-canvas)', border: '1px solid var(--s-border)' }}
                  >
                    <div className="min-w-0">
                      <div className="flex items-center gap-2">
                        <span className="text-sm font-semibold">{s.name}</span>
                        <Badge variant={s.status === 'APPROVED' ? 'default' : 'secondary'}>
                          {s.status === 'APPROVED' ? 'مفعّلة' : s.status === 'PENDING_APPROVAL' ? 'بانتظار الاعتماد' : s.status}
                        </Badge>
                      </div>
                      <div className="text-xs mt-1" style={{ color: 'var(--s-secondary)' }}>{s.description}</div>
                    </div>
                    {s.status === 'PENDING_APPROVAL' && (
                      <div className="flex items-center gap-1.5 shrink-0">
                        <Button
                          size="sm"
                          onClick={async () => {
                            await apiFetch(`/v1/workspace/skills/${s.id}/decide`, {
                              method: 'POST',
                              body: JSON.stringify({ decision: 'APPROVE' }),
                            });
                            onNotify('تم اعتماد وتفعيل المهارة');
                            onRefresh();
                          }}
                        >
                          <Check className="w-3.5 h-3.5" /> اعتماد
                        </Button>
                        <Button
                          size="sm"
                          variant="destructive"
                          onClick={async () => {
                            await apiFetch(`/v1/workspace/skills/${s.id}/decide`, {
                              method: 'POST',
                              body: JSON.stringify({ decision: 'REJECT' }),
                            });
                            onNotify('تم رفض المهارة');
                            onRefresh();
                          }}
                        >
                          <X className="w-3.5 h-3.5" /> رفض
                        </Button>
                      </div>
                    )}
                  </div>
                ))
              )}
            </div>
          </div>
        )}

        {subTab === 'usage' && (
          <div className="space-y-4">
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
              <div className="s-card p-5">
                <div className="text-xs" style={{ color: 'var(--s-secondary)' }}>إجمالي الطلبات</div>
                <div className="text-2xl font-bold mt-1 font-mono">{usage?.total_requests ?? 0}</div>
              </div>
              <div className="s-card p-5">
                <div className="text-xs" style={{ color: 'var(--s-secondary)' }}>إجمالي الـ Tokens</div>
                <div className="text-2xl font-bold mt-1 font-mono">
                  {((usage?.total_tokens_in ?? 0) + (usage?.total_tokens_out ?? 0)).toLocaleString()}
                </div>
              </div>
              <div className="s-card p-5">
                <div className="text-xs" style={{ color: 'var(--s-secondary)' }}>التكلفة التقديرية</div>
                <div className="text-2xl font-bold mt-1 font-mono">
                  ${Number(usage?.total_cost_usd ?? 0).toFixed(4)}
                </div>
              </div>
            </div>

            {usage?.by_model && usage.by_model.length > 0 && (
              <div className="s-card p-5 space-y-2">
                <h2 className="text-sm font-semibold">تفصيل الاستهلاك حسب النموذج</h2>
                {usage.by_model.map((m) => (
                  <div
                    key={m.model}
                    className="p-3 rounded-lg flex items-center justify-between text-xs"
                    style={{ background: 'var(--s-canvas)', border: '1px solid var(--s-border)' }}
                  >
                    <span className="font-mono font-medium">{m.model}</span>
                    <span className="font-mono" style={{ color: 'var(--s-secondary)' }}>
                      {m.calls} طلب · {(m.tokens_in + m.tokens_out).toLocaleString()} tok · ${Number(m.cost_usd).toFixed(4)}
                    </span>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}

        {subTab === 'queue' && (
          <div className="s-card p-5 space-y-2">
            <h2 className="text-sm font-semibold">طابور المهام الدائم</h2>
            {agentTasks.length === 0 ? (
              <p className="text-xs py-3" style={{ color: 'var(--s-muted)' }}>لا توجد مهام في الطابور.</p>
            ) : (
              agentTasks.map((t) => (
                <div
                  key={t.id}
                  className="p-3 rounded-lg flex items-center justify-between gap-3"
                  style={{ background: 'var(--s-canvas)', border: '1px solid var(--s-border)' }}
                >
                  <div className="min-w-0">
                    <div className="text-sm font-medium">
                      {t.kind} <span className="text-xs font-mono" style={{ color: 'var(--s-muted)' }}>({t.status})</span>
                    </div>
                    {t.error && <div className="text-xs mt-0.5" style={{ color: 'var(--s-danger)' }}>{t.error}</div>}
                  </div>
                  {(t.status === 'PENDING' || t.status === 'RUNNING' || t.status === 'QUEUED') && (
                    <Button
                      size="sm"
                      variant="destructive"
                      onClick={async () => {
                        await apiFetch(`/v1/workspace/tasks/${t.id}/cancel`, { method: 'POST' });
                        onNotify('تم إلغاء المهمة');
                        onRefresh();
                      }}
                    >
                      إلغاء
                    </Button>
                  )}
                </div>
              ))
            )}
          </div>
        )}
      </div>
    </div>
  );
}
