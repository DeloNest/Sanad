import { useState } from 'react';
import { Check, Copy, Download, FileText, X } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { MessageContent } from '../MessageContent';

export interface ArtifactPayload {
  title: string;
  content: string;
  kind?: 'markdown' | 'code' | 'text';
  filename?: string;
}

interface ArtifactDrawerProps {
  artifact: ArtifactPayload | null;
  onClose: () => void;
}

export function ArtifactDrawer({ artifact, onClose }: ArtifactDrawerProps) {
  const [copied, setCopied] = useState(false);

  if (!artifact) return null;

  const handleCopy = async () => {
    try {
      await navigator.clipboard.writeText(artifact.content);
      setCopied(true);
      setTimeout(() => setCopied(false), 1600);
    } catch {
      // ignore clipboard errors
    }
  };

  const handleDownload = () => {
    const ext = artifact.kind === 'markdown' ? 'md' : 'txt';
    const name = artifact.filename || `sanad-artifact.${ext}`;
    const blob = new Blob([artifact.content], { type: 'text/plain;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = name;
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <aside className="s-artifact-drawer" aria-label="معاينة المحتوى">
      <div className="flex items-center justify-between gap-2 border-b border-border bg-secondary/40 px-4 py-3">
        <div className="flex min-w-0 items-center gap-2">
          <FileText className="h-4 w-4 shrink-0 text-muted-foreground" />
          <h3 className="truncate text-[14px] font-semibold text-foreground">{artifact.title}</h3>
        </div>
        <div className="flex items-center gap-1">
          <Button variant="ghost" size="sm" onClick={handleCopy} className="h-8 gap-1.5 text-[12px]">
            {copied ? <Check className="h-3.5 w-3.5" /> : <Copy className="h-3.5 w-3.5" />}
            {copied ? 'تم النسخ' : 'نسخ'}
          </Button>
          <Button variant="ghost" size="sm" onClick={handleDownload} className="h-8 gap-1.5 text-[12px]">
            <Download className="h-3.5 w-3.5" />
            تنزيل
          </Button>
          <Button variant="ghost" size="icon-sm" onClick={onClose} aria-label="إغلاق المعاينة">
            <X className="h-4 w-4" />
          </Button>
        </div>
      </div>

      <div className="flex-1 overflow-y-auto p-5">
        {artifact.kind === 'code' || artifact.kind === 'text' ? (
          <pre
            dir="auto"
            className="overflow-x-auto rounded-lg border border-border bg-secondary/50 p-4 font-mono text-[12.5px] leading-relaxed text-foreground"
          >
            {artifact.content}
          </pre>
        ) : (
          <MessageContent text={artifact.content} />
        )}
      </div>
    </aside>
  );
}
