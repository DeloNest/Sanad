import { useEffect, useState } from 'react';
import { Button } from '@/components/ui/button';
import { Badge } from '@/components/ui/badge';
import { RefreshCw, ArrowLeft } from 'lucide-react';

interface DoctorCheck {
  id: string;
  name: string;
  status: 'ok' | 'warn' | 'error';
  detail: string;
  action_tab?: string | null;
}

interface DoctorReport {
  version: string;
  overall: 'ok' | 'warn' | 'error';
  errors: number;
  warnings: number;
  checked_at: string;
  checks: DoctorCheck[];
}

interface Props {
  onNavigateTab: (actionTab: string) => void;
}

export function SystemDoctorPanel({ onNavigateTab }: Props) {
  const [report, setReport] = useState<DoctorReport | null>(null);
  const [loading, setLoading] = useState(false);

  async function runDoctor() {
    setLoading(true);
    try {
      const res = await fetch('/v1/system/doctor', { credentials: 'include' });
      if (res.ok) {
        setReport(await res.json());
      }
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    runDoctor();
  }, []);

  const overallColor =
    report?.overall === 'ok'
      ? 'var(--s-success)'
      : report?.overall === 'error'
        ? 'var(--s-danger)'
        : 'var(--s-warning)';

  const overallLabel =
    report?.overall === 'ok'
      ? 'النظام سليم بالكامل'
      : report?.overall === 'error'
        ? `${report?.errors || 0} مشكلة تتطلب إصلاحاً`
        : `${report?.warnings || 0} توصية لتحسين الاتصال`;

  return (
    <div className="s-settings-group">
      <div className="s-settings-header flex items-center justify-between gap-3">
        <div>
          <div className="flex items-center gap-2">
            <span className="text-sm font-semibold">تشخيص النظام الشامل (System Doctor)</span>
            {report && (
              <Badge variant="secondary" style={{ color: overallColor }}>
                {overallLabel}
              </Badge>
            )}
          </div>
          <div className="text-xs mt-0.5" style={{ color: 'var(--s-secondary)' }}>
            فحص حي لقاعدة البيانات، النماذج، OmniRoute وأدوات CLI، واتساب، البريد، والأجهزة المقترنة.
          </div>
        </div>
        <Button size="sm" variant="outline" disabled={loading} onClick={runDoctor}>
          <RefreshCw className={`w-3.5 h-3.5 ml-1.5 ${loading ? 'animate-spin' : ''}`} />
          {loading ? 'جاري الفحص...' : 'فحص الآن'}
        </Button>
      </div>

      {!report ? (
        <div className="p-6 text-center text-xs" style={{ color: 'var(--s-muted)' }}>
          جاري فحص مكونات سند...
        </div>
      ) : (
        <div>
          {report.checks.map((c) => {
            const dotColor =
              c.status === 'ok'
                ? 'var(--s-success)'
                : c.status === 'error'
                  ? 'var(--s-danger)'
                  : 'var(--s-warning)';
            return (
              <div key={c.id} className="s-settings-row">
                <div className="flex items-start gap-2.5 min-w-0 flex-1">
                  <span
                    className="w-2 h-2 rounded-full mt-1.5 shrink-0"
                    style={{ background: dotColor }}
                  />
                  <div className="min-w-0">
                    <div className="text-sm font-medium">{c.name}</div>
                    <div className="text-xs mt-0.5" style={{ color: 'var(--s-secondary)' }}>
                      {c.detail}
                    </div>
                  </div>
                </div>
                {c.action_tab && c.status !== 'ok' && (
                  <Button
                    size="sm"
                    variant="ghost"
                    onClick={() => onNavigateTab(c.action_tab!)}
                  >
                    إعداد
                    <ArrowLeft className="w-3.5 h-3.5 mr-1" />
                  </Button>
                )}
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
