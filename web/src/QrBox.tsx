import { useEffect, useState } from 'react';
import QRCode from 'qrcode';

export function QrBox({ serverUrl, code }: { serverUrl: string; code: string }) {
  const [dataUrl, setDataUrl] = useState<string>('');

  useEffect(() => {
    const payload = JSON.stringify({ server_url: serverUrl, code });
    QRCode.toDataURL(payload, {
      width: 220,
      margin: 2,
      color: { dark: '#0D0D0F', light: '#FFFFFF' },
    })
      .then(setDataUrl)
      .catch(() => setDataUrl(''));
  }, [serverUrl, code]);

  return (
    <div className="flex flex-col items-center gap-3 p-5 rounded-2xl" style={{ background: 'var(--s-canvas)', border: '1px solid var(--s-border)' }}>
      {dataUrl ? (
        <img src={dataUrl} alt="رمز QR لربط تطبيق الهاتف" className="w-48 h-48 rounded-xl bg-white p-2" />
      ) : (
        <div className="w-48 h-48 rounded-xl flex items-center justify-center text-xs" style={{ background: 'var(--s-surface)', color: 'var(--s-muted)' }}>
          جاري التوليد...
        </div>
      )}
      <div className="text-center space-y-1">
        <div className="text-sm font-mono tracking-widest font-semibold" dir="ltr">{code}</div>
        <div className="text-xs font-mono" dir="ltr" style={{ color: 'var(--s-muted)' }}>{serverUrl}</div>
      </div>
    </div>
  );
}
