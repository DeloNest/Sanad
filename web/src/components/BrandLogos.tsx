import React from 'react';

interface BrandLogoProps {
  id: string;
  size?: number;
  className?: string;
}

/**
 * شعارات العلامات التجارية الأصلية المدمجة محلياً (Zero external CDN calls).
 * تغطي جميع حسابات التواصل والإنتاجية + جميع مزودي الذكاء الاصطناعي في الدليل.
 */
export function BrandLogo({ id, size = 22, className }: BrandLogoProps) {
  const key = (id || '').toLowerCase();
  const s = { width: size, height: size, display: 'inline-block', flexShrink: 0 } as React.CSSProperties;

  const renderSvg = () => {
    switch (key) {
      case 'google':
        return (
          <svg viewBox="0 0 24 24" style={s} className={className} aria-hidden="true">
            <path fill="#4285F4" d="M22.56 12.25c0-.78-.07-1.53-.2-2.25H12v4.26h5.92c-.26 1.37-1.04 2.53-2.21 3.31v2.77h3.57c2.08-1.92 3.28-4.74 3.28-8.09z" />
            <path fill="#34A853" d="M12 23c2.97 0 5.46-.98 7.28-2.66l-3.57-2.77c-.98.66-2.23 1.06-3.71 1.06-2.86 0-5.29-1.93-6.16-4.53H2.18v2.84C3.99 20.53 7.7 23 12 23z" />
            <path fill="#FBBC05" d="M5.84 14.09c-.22-.66-.35-1.36-.35-2.09s.13-1.43.35-2.09V7.07H2.18C1.43 8.55 1 10.22 1 12s.43 3.45 1.18 4.93l2.85-2.22.81-.62z" />
            <path fill="#EA4335" d="M12 5.38c1.62 0 3.06.56 4.21 1.64l3.15-3.15C17.45 2.09 14.97 1 12 1 7.7 1 3.99 3.47 2.18 7.07l3.66 2.84c.87-2.6 3.3-4.53 6.16-4.53z" />
          </svg>
        );
      case 'microsoft':
        return (
          <svg viewBox="0 0 24 24" style={s} className={className} aria-hidden="true">
            <rect x="1.5" y="1.5" width="9.8" height="9.8" fill="#F25022" rx="1" />
            <rect x="12.7" y="1.5" width="9.8" height="9.8" fill="#7FBA00" rx="1" />
            <rect x="1.5" y="12.7" width="9.8" height="9.8" fill="#00A4EF" rx="1" />
            <rect x="12.7" y="12.7" width="9.8" height="9.8" fill="#FFB900" rx="1" />
          </svg>
        );
      case 'whatsapp':
        return (
          <svg viewBox="0 0 24 24" style={s} className={className} aria-hidden="true">
            <path fill="#25D366" d="M12.04 2C6.58 2 2.13 6.45 2.13 11.91c0 1.75.46 3.45 1.32 4.95L2.05 22l5.25-1.38c1.45.79 3.08 1.21 4.74 1.21 5.46 0 9.91-4.45 9.91-9.91S17.5 2 12.04 2z" />
            <path fill="#FFFFFF" d="M17.47 14.38c-.3-.15-1.76-.87-2.03-.97-.27-.1-.47-.15-.67.15-.2.3-.77.97-.94 1.16-.17.2-.35.22-.64.07-.3-.15-1.26-.46-2.39-1.47-.88-.79-1.48-1.76-1.65-2.06-.17-.3-.02-.46.13-.6.13-.13.3-.35.45-.52.15-.17.2-.3.3-.5.1-.2.05-.37-.02-.52-.07-.15-.67-1.61-.92-2.2-.24-.58-.49-.5-.67-.51h-.57c-.2 0-.52.07-.79.37-.27.3-1.04 1.02-1.04 2.48s1.07 2.88 1.21 3.07c.15.2 2.1 3.2 5.08 4.49.71.3 1.26.49 1.69.62.71.23 1.36.2 1.87.12.57-.08 1.76-.72 2.01-1.41.25-.7.25-1.29.17-1.41-.07-.13-.27-.2-.57-.35z" />
          </svg>
        );
      case 'telegram':
        return (
          <svg viewBox="0 0 24 24" style={s} className={className} aria-hidden="true">
            <circle cx="12" cy="12" r="10.5" fill="#26A5E4" />
            <path fill="#FFFFFF" d="M16.95 7.42l-1.93 9.1c-.14.65-.53.81-1.07.5l-2.95-2.18-1.42 1.37c-.16.16-.29.29-.6.29l.21-3.01 5.47-4.94c.24-.21-.05-.33-.37-.12l-6.76 4.26-2.91-.91c-.63-.2-.65-.63.13-.94l11.38-4.39c.53-.19.99.13.82.97z" />
          </svg>
        );
      case 'android':
        return (
          <svg viewBox="0 0 24 24" style={s} className={className} aria-hidden="true">
            <path fill="#3DDC84" d="M17.6 9.48l1.84-3.18a.63.63 0 0 0-.23-.86.63.63 0 0 0-.86.23l-1.88 3.24a11.43 11.43 0 0 0-8.94 0L5.65 5.67a.63.63 0 0 0-.86-.23.63.63 0 0 0-.23.86L6.4 9.48A10.81 10.81 0 0 0 1 18h22a10.81 10.81 0 0 0-5.4-8.52zM7 15.25a1.25 1.25 0 1 1 0-2.5 1.25 1.25 0 0 1 0 2.5zm10 0a1.25 1.25 0 1 1 0-2.5 1.25 1.25 0 0 1 0 2.5z" />
          </svg>
        );
      case 'instagram':
        return (
          <svg viewBox="0 0 24 24" style={s} className={className} aria-hidden="true">
            <defs>
              <radialGradient id="sanad-ig-grad" cx="30%" cy="107%" r="150%">
                <stop offset="0%" stopColor="#fdf497" />
                <stop offset="5%" stopColor="#fdf497" />
                <stop offset="45%" stopColor="#fd5949" />
                <stop offset="60%" stopColor="#d6249f" />
                <stop offset="90%" stopColor="#285AEB" />
              </radialGradient>
            </defs>
            <rect x="2" y="2" width="20" height="20" rx="5.5" fill="url(#sanad-ig-grad)" />
            <rect x="5.5" y="5.5" width="13" height="13" rx="3.8" fill="none" stroke="#FFFFFF" strokeWidth="1.8" />
            <circle cx="12" cy="12" r="3.1" fill="none" stroke="#FFFFFF" strokeWidth="1.8" />
            <circle cx="16.1" cy="7.9" r="1.05" fill="#FFFFFF" />
          </svg>
        );
      case 'facebook':
        return (
          <svg viewBox="0 0 24 24" style={s} className={className} aria-hidden="true">
            <circle cx="12" cy="12" r="10.5" fill="#1877F2" />
            <path fill="#FFFFFF" d="M15.65 12.66l.44-2.88h-2.76V7.91c0-.79.39-1.56 1.62-1.56h1.26V3.9s-1.14-.2-2.23-.2c-2.28 0-3.77 1.38-3.77 3.88v2.2H7.68v2.88h2.53v6.96a10.2 10.2 0 0 0 3.12 0v-6.96h2.32z" />
          </svg>
        );
      case 'tiktok':
        return (
          <svg viewBox="0 0 24 24" style={s} className={className} aria-hidden="true">
            <rect x="1.5" y="1.5" width="21" height="21" rx="5" fill="#0A0A0D" stroke="rgba(255,255,255,0.16)" strokeWidth="0.6" />
            <path fill="#25F4EE" d="M15.9 8.75a3.7 3.7 0 0 1-1.95-2.9V5.4h-2.25v9.1a2.1 2.1 0 1 1-1.45-2v-2.3a4.38 4.38 0 1 0 3.7 4.3V9.68a5.9 5.9 0 0 0 3.45 1.1V8.6a3.7 3.7 0 0 1-1.5.15z" transform="translate(-0.55 -0.45)" />
            <path fill="#FE2C55" d="M15.9 8.75a3.7 3.7 0 0 1-1.95-2.9V5.4h-2.25v9.1a2.1 2.1 0 1 1-1.45-2v-2.3a4.38 4.38 0 1 0 3.7 4.3V9.68a5.9 5.9 0 0 0 3.45 1.1V8.6a3.7 3.7 0 0 1-1.5.15z" transform="translate(0.55 0.45)" />
            <path fill="#FFFFFF" d="M15.9 8.75a3.7 3.7 0 0 1-1.95-2.9V5.4h-2.25v9.1a2.1 2.1 0 1 1-1.45-2v-2.3a4.38 4.38 0 1 0 3.7 4.3V9.68a5.9 5.9 0 0 0 3.45 1.1V8.6a3.7 3.7 0 0 1-1.5.15z" />
          </svg>
        );
      case 'x':
      case 'xai':
      case 'grok':
        return (
          <svg viewBox="0 0 24 24" style={s} className={className} aria-hidden="true">
            <rect x="1.5" y="1.5" width="21" height="21" rx="5" fill="#111113" stroke="rgba(255,255,255,0.22)" strokeWidth="0.7" />
            <path fill="#FFFFFF" d="M16.77 6h2.15l-4.7 5.37L19.75 18h-4.33l-3.39-4.44L8.15 18H6l5.02-5.74L5.72 6h4.44l3.07 4.05L16.77 6zm-.75 10.7h1.19L9.47 7.22H8.19l7.83 9.48z" />
          </svg>
        );
      case 'discord':
        return (
          <svg viewBox="0 0 24 24" style={s} className={className} aria-hidden="true">
            <rect x="1.5" y="1.5" width="21" height="21" rx="5.5" fill="#5865F2" />
            <path fill="#FFFFFF" d="M17.3 8.1a12.3 12.3 0 0 0-3-.94l-.37.75a11.3 11.3 0 0 0-3.86 0l-.37-.75a12.2 12.2 0 0 0-3 .95C4.8 10.9 4.3 13.6 4.55 16.27a12.5 12.5 0 0 0 3.7 1.87l.75-1.02a8.2 8.2 0 0 1-1.2-.58l.29-.22a8.8 8.8 0 0 0 7.82 0l.29.22c-.38.23-.78.42-1.2.58l.75 1.02a12.4 12.4 0 0 0 3.7-1.87c.3-3.1-.5-5.78-2.15-8.17zM9.68 14.64c-.72 0-1.3-.66-1.3-1.47s.57-1.47 1.3-1.47 1.31.66 1.3 1.47c0 .8-.57 1.47-1.3 1.47zm4.64 0c-.72 0-1.3-.66-1.3-1.47s.57-1.47 1.3-1.47 1.31.66 1.3 1.47c0 .8-.57 1.47-1.3 1.47z" />
          </svg>
        );
      case 'slack':
        return (
          <svg viewBox="0 0 24 24" style={s} className={className} aria-hidden="true">
            <rect x="1.5" y="1.5" width="21" height="21" rx="5.5" fill="#4A154B" />
            <rect x="5.5" y="10.2" width="5.2" height="2" rx="1" fill="#36C5F0" />
            <circle cx="9.7" cy="7.8" r="1.2" fill="#36C5F0" />
            <rect x="11.8" y="5.5" width="2" height="5.2" rx="1" fill="#2EB67D" />
            <circle cx="16.2" cy="9.7" r="1.2" fill="#2EB67D" />
            <rect x="13.3" y="11.8" width="5.2" height="2" rx="1" fill="#ECB22E" />
            <circle cx="14.3" cy="16.2" r="1.2" fill="#ECB22E" />
            <rect x="10.2" y="13.3" width="2" height="5.2" rx="1" fill="#E01E5A" />
            <circle cx="7.8" cy="14.3" r="1.2" fill="#E01E5A" />
          </svg>
        );
      case 'canva':
        return (
          <svg viewBox="0 0 24 24" style={s} className={className} aria-hidden="true">
            <defs>
              <linearGradient id="sanad-canva-grad" x1="0%" y1="0%" x2="100%" y2="100%">
                <stop offset="0%" stopColor="#00C4CC" />
                <stop offset="100%" stopColor="#7D2AE8" />
              </linearGradient>
            </defs>
            <circle cx="12" cy="12" r="10.5" fill="url(#sanad-canva-grad)" />
            <text x="12" y="15.8" textAnchor="middle" fill="#FFFFFF" fontSize="11.5" fontWeight="800" fontFamily="Georgia, serif">C</text>
          </svg>
        );
      case 'notion':
        return (
          <svg viewBox="0 0 24 24" style={s} className={className} aria-hidden="true">
            <rect x="2" y="2" width="20" height="20" rx="4" fill="#FFFFFF" />
            <path fill="#111111" d="M6.7 6.8l9.8-.7c.7 0 1 .2 1.5.6l1.3.9v9.6c0 .6-.2 1-.9 1.1l-10.3.6c-.7 0-1-.2-1.4-.7l-1.4-1.8V7.9c0-.6.3-1 1.4-1.1zm1.8 2.6v7.1h1.7v-4.6l3.3 4.6h1.7V9.4h-1.7v4.4L10.3 9.4H8.5z" />
          </svg>
        );
      case 'github':
        return (
          <svg viewBox="0 0 24 24" style={s} className={className} aria-hidden="true">
            <circle cx="12" cy="12" r="10.5" fill="#181717" stroke="rgba(255,255,255,0.22)" strokeWidth="0.6" />
            <path fill="#FFFFFF" d="M12 4.2a7.8 7.8 0 0 0-2.46 15.2c.39.07.53-.17.53-.38v-1.34c-2.17.47-2.63-1.05-2.63-1.05-.36-.9-.87-1.14-.87-1.14-.71-.49.05-.48.05-.48.79.06 1.2.81 1.2.81.7 1.2 1.83.85 2.28.65.07-.51.27-.85.5-1.05-1.73-.2-3.55-.87-3.55-3.85 0-.85.3-1.55.8-2.09-.08-.2-.35-.99.08-2.06 0 0 .65-.21 2.14.8a7.4 7.4 0 0 1 3.9 0c1.49-1.01 2.14-.8 2.14-.8.43 1.07.16 1.86.08 2.06.5.54.8 1.24.8 2.09 0 2.99-1.82 3.65-3.56 3.84.28.24.53.72.53 1.45v2.15c0 .21.14.45.54.38A7.8 7.8 0 0 0 12 4.2z" />
          </svg>
        );
      case 'linkedin':
        return (
          <svg viewBox="0 0 24 24" style={s} className={className} aria-hidden="true">
            <rect x="2" y="2" width="20" height="20" rx="4" fill="#0A66C2" />
            <path fill="#FFFFFF" d="M8.1 17.5H5.4V9.3h2.7v8.2zM6.75 8.15a1.56 1.56 0 1 1 0-3.12 1.56 1.56 0 0 1 0 3.12zm11.85 9.35h-2.7v-4c0-.95-.02-2.18-1.33-2.18-1.33 0-1.53 1.04-1.53 2.11v4.07h-2.7V9.3h2.59v1.12h.04c.36-.68 1.24-1.4 2.55-1.4 2.73 0 3.24 1.8 3.24 4.13v4.35z" />
          </svg>
        );
      case 'adobe':
        return (
          <svg viewBox="0 0 24 24" style={s} className={className} aria-hidden="true">
            <rect x="2" y="2" width="20" height="20" rx="4" fill="#FA0F00" />
            <path fill="#FFFFFF" d="M13.95 5.2H19v13.6L13.95 5.2zM10.05 5.2H5v13.6L10.05 5.2zM12 10.2l3.15 8.6h-2.25l-.95-2.6h-2.1L12 10.2z" />
          </svg>
        );
      case 'mcp':
        return (
          <svg viewBox="0 0 24 24" style={s} className={className} aria-hidden="true">
            <rect x="1.5" y="1.5" width="21" height="21" rx="5.5" fill="#182030" stroke="rgba(56,189,248,0.4)" strokeWidth="0.8" />
            <path d="M6.8 15.6l3.9-7.4 2.4 4.5 2.4-4.5" fill="none" stroke="#38BDF8" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />
            <circle cx="16.8" cy="15.4" r="2" fill="#34D399" />
          </svg>
        );
      case 'deepseek':
        return (
          <svg viewBox="0 0 24 24" style={s} className={className} aria-hidden="true">
            <rect x="1.5" y="1.5" width="21" height="21" rx="6" fill="#4D6BFE" />
            <path fill="#FFFFFF" d="M17.8 9.7c-.45-.1-.9.02-1.26.25-.28-.95-.93-1.85-1.95-2.4-1.6-.88-3.6-.83-5.12.16-1.28.83-2.08 2.15-2.26 3.55-.8-.2-1.56-.02-2.12.48-.16.15-.12.42.08.5.42.16.82.38 1.13.68.42.42.73.95.95 1.54.78 1.98 2.75 3.16 4.88 3.16 2.86 0 5.14-2.02 5.48-4.7.14-1.08-.04-2.12-.45-2.98.35-.15.63-.05.84.1.14.1.33-.02.28-.19-.08-.27-.24-.1-.48-.15zm-6.15 2.8a.78.78 0 1 1 0-1.56.78.78 0 0 1 0 1.56z" />
          </svg>
        );
      case 'anthropic':
      case 'claude':
      case 'cli_claude':
        return (
          <svg viewBox="0 0 24 24" style={s} className={className} aria-hidden="true">
            <rect x="1.5" y="1.5" width="21" height="21" rx="6" fill="#D97757" />
            <path stroke="#FFFFFF" strokeWidth="2.1" strokeLinecap="round" d="M12 5.4v13.2M5.4 12h13.2M7.3 7.3l9.4 9.4M16.7 7.3l-9.4 9.4" />
            <circle cx="12" cy="12" r="2.2" fill="#D97757" />
          </svg>
        );
      case 'openai':
      case 'chatgpt':
      case 'cli_codex':
        return (
          <svg viewBox="0 0 24 24" style={s} className={className} aria-hidden="true">
            <rect x="1.5" y="1.5" width="21" height="21" rx="6" fill="#10A37F" />
            <g fill="none" stroke="#FFFFFF" strokeWidth="1.55" strokeLinejoin="round">
              <circle cx="12" cy="8.6" r="3" />
              <circle cx="14.9" cy="10.3" r="3" />
              <circle cx="14.9" cy="13.7" r="3" />
              <circle cx="12" cy="15.4" r="3" />
              <circle cx="9.1" cy="13.7" r="3" />
              <circle cx="9.1" cy="10.3" r="3" />
            </g>
          </svg>
        );
      case 'gemini':
      case 'cli_gemini':
        return (
          <svg viewBox="0 0 24 24" style={s} className={className} aria-hidden="true">
            <defs>
              <linearGradient id="sanad-gem-grad" x1="0%" y1="0%" x2="100%" y2="100%">
                <stop offset="0%" stopColor="#4285F4" />
                <stop offset="52%" stopColor="#9B72CB" />
                <stop offset="100%" stopColor="#D96570" />
              </linearGradient>
            </defs>
            <rect x="1.5" y="1.5" width="21" height="21" rx="6" fill="#FFFFFF" />
            <path fill="url(#sanad-gem-grad)" d="M12 4c.4 4.2 3.8 7.6 8 8-4.2.4-7.6 3.8-8 8-.4-4.2-3.8-7.6-8-8 4.2-.4 7.6-3.8 8-8z" />
          </svg>
        );
      case 'ollama':
        return (
          <svg viewBox="0 0 24 24" style={s} className={className} aria-hidden="true">
            <rect x="1.5" y="1.5" width="21" height="21" rx="6" fill="#FFFFFF" />
            <path fill="#111111" d="M9.4 5.2c.6 0 1 .7 1 1.7v1.7c.5-.1 1-.2 1.6-.2s1.1.1 1.6.2V6.9c0-1 .4-1.7 1-1.7.7 0 1.2.8 1.2 1.9v2.6a4.8 4.8 0 0 1 .7 2.5v3.4c0 1.4-1.9 2.5-4.5 2.5s-4.5-1.1-4.5-2.5v-3.4c0-.9.25-1.75.7-2.5V7.1c0-1.1.5-1.9 1.2-1.9zm.6 7a.85.85 0 1 0 0 1.7.85.85 0 0 0 0-1.7zm4 0a.85.85 0 1 0 0 1.7.85.85 0 0 0 0-1.7z" />
          </svg>
        );
      case 'lmstudio':
        return (
          <svg viewBox="0 0 24 24" style={s} className={className} aria-hidden="true">
            <rect x="1.5" y="1.5" width="21" height="21" rx="6" fill="#4F46E5" />
            <path d="M6.2 7.5h4.2M6.2 10.7h8.4M6.2 13.9h11.2M6.2 17.1h6.4" stroke="#DDD6FE" strokeWidth="2" strokeLinecap="round" />
          </svg>
        );
      case 'groq':
        return (
          <svg viewBox="0 0 24 24" style={s} className={className} aria-hidden="true">
            <rect x="1.5" y="1.5" width="21" height="21" rx="6" fill="#F55036" />
            <circle cx="11" cy="11" r="4.2" fill="none" stroke="#FFFFFF" strokeWidth="2.1" />
            <path d="M15.2 11v4.2a2.5 2.5 0 0 1-2.5 2.5" fill="none" stroke="#FFFFFF" strokeWidth="2.1" strokeLinecap="round" />
          </svg>
        );
      case 'mistral':
        return (
          <svg viewBox="0 0 24 24" style={s} className={className} aria-hidden="true">
            <rect x="1.5" y="1.5" width="21" height="21" rx="6" fill="#18181B" />
            <rect x="5" y="6" width="2.8" height="2.8" fill="#FFD800" />
            <rect x="16.2" y="6" width="2.8" height="2.8" fill="#FFD800" />
            <rect x="5" y="8.8" width="5.6" height="2.8" fill="#FFAF00" />
            <rect x="13.4" y="8.8" width="5.6" height="2.8" fill="#FFAF00" />
            <rect x="5" y="11.6" width="14" height="2.8" fill="#FF8205" />
            <rect x="5" y="14.4" width="2.8" height="2.8" fill="#FA500F" />
            <rect x="10.6" y="14.4" width="2.8" height="2.8" fill="#FA500F" />
            <rect x="16.2" y="14.4" width="2.8" height="2.8" fill="#FA500F" />
            <rect x="5" y="17.2" width="2.8" height="1.5" fill="#E10500" />
            <rect x="16.2" y="17.2" width="2.8" height="1.5" fill="#E10500" />
          </svg>
        );
      case 'openrouter':
        return (
          <svg viewBox="0 0 24 24" style={s} className={className} aria-hidden="true">
            <rect x="1.5" y="1.5" width="21" height="21" rx="6" fill="#6366F1" />
            <path d="M6.2 12h4.6c1.6 0 2.5-3.4 4.3-3.4h2.7M10.8 12c1.6 0 2.5 3.4 4.3 3.4h2.7" fill="none" stroke="#FFFFFF" strokeWidth="1.9" strokeLinecap="round" />
            <path d="M16 6.8l2 1.8-2 1.8M16 13.6l2 1.8-2 1.8" fill="none" stroke="#FFFFFF" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" />
          </svg>
        );
      case 'perplexity':
        return (
          <svg viewBox="0 0 24 24" style={s} className={className} aria-hidden="true">
            <rect x="1.5" y="1.5" width="21" height="21" rx="6" fill="#20808D" />
            <path d="M12 5v14M7 7.5L12 12l5-4.5M7 7.5v9l5-4.5 5 4.5v-9M6.2 12h11.6" fill="none" stroke="#FFFFFF" strokeWidth="1.65" strokeLinecap="round" strokeLinejoin="round" />
          </svg>
        );
      case 'together':
        return (
          <svg viewBox="0 0 24 24" style={s} className={className} aria-hidden="true">
            <rect x="1.5" y="1.5" width="21" height="21" rx="6" fill="#0F6FFF" />
            <circle cx="9.2" cy="9.2" r="2.7" fill="#FFFFFF" />
            <circle cx="14.8" cy="9.2" r="2.7" fill="rgba(255,255,255,0.65)" />
            <circle cx="9.2" cy="14.8" r="2.7" fill="rgba(255,255,255,0.65)" />
            <circle cx="14.8" cy="14.8" r="2.7" fill="#FFFFFF" />
          </svg>
        );
      case 'fireworks':
        return (
          <svg viewBox="0 0 24 24" style={s} className={className} aria-hidden="true">
            <rect x="1.5" y="1.5" width="21" height="21" rx="6" fill="#6D28D9" />
            <path d="M12 4.8l1.7 5.2 5.3.2-4.2 3.3 1.5 5.2-4.3-3-4.3 3 1.5-5.2-4.2-3.3 5.3-.2z" fill="#FDE047" />
          </svg>
        );
      case 'cerebras':
        return (
          <svg viewBox="0 0 24 24" style={s} className={className} aria-hidden="true">
            <rect x="1.5" y="1.5" width="21" height="21" rx="6" fill="#F15A29" />
            <rect x="6" y="6" width="12" height="12" rx="2" fill="none" stroke="#FFFFFF" strokeWidth="1.9" />
            <rect x="9.3" y="9.3" width="5.4" height="5.4" rx="1" fill="#FFFFFF" />
          </svg>
        );
      case 'qwen':
        return (
          <svg viewBox="0 0 24 24" style={s} className={className} aria-hidden="true">
            <rect x="1.5" y="1.5" width="21" height="21" rx="6" fill="#615CED" />
            <path d="M12 5.6l5.8 3.3v6.2L12 18.4l-5.8-3.3V8.9z" fill="none" stroke="#FFFFFF" strokeWidth="1.8" strokeLinejoin="round" />
            <circle cx="12" cy="12" r="2.2" fill="#FFFFFF" />
          </svg>
        );
      case 'moonshot':
        return (
          <svg viewBox="0 0 24 24" style={s} className={className} aria-hidden="true">
            <rect x="1.5" y="1.5" width="21" height="21" rx="6" fill="#1E1B4B" />
            <path d="M15.6 15.8A6 6 0 1 1 13.4 6a4.7 4.7 0 0 0 2.2 9.8z" fill="#A5B4FC" />
          </svg>
        );
      case 'zhipu':
        return (
          <svg viewBox="0 0 24 24" style={s} className={className} aria-hidden="true">
            <rect x="1.5" y="1.5" width="21" height="21" rx="6" fill="#3B82F6" />
            <path d="M7.5 8h9l-9 8h9" fill="none" stroke="#FFFFFF" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" />
          </svg>
        );
      case 'omniroute':
        return (
          <svg viewBox="0 0 24 24" style={s} className={className} aria-hidden="true">
            <rect x="1.5" y="1.5" width="21" height="21" rx="6" fill="#0EA5E9" />
            <circle cx="6.8" cy="12" r="2.2" fill="#FFFFFF" />
            <circle cx="17.2" cy="7.2" r="2.2" fill="#FFFFFF" />
            <circle cx="17.2" cy="16.8" r="2.2" fill="#FFFFFF" />
            <path d="M9 11l6-2.9M9 13l6 2.9" stroke="#FFFFFF" strokeWidth="1.9" strokeLinecap="round" />
          </svg>
        );
      case 'litellm':
        return (
          <svg viewBox="0 0 24 24" style={s} className={className} aria-hidden="true">
            <rect x="1.5" y="1.5" width="21" height="21" rx="6" fill="#1E293B" stroke="rgba(255,255,255,0.18)" strokeWidth="0.7" />
            <path d="M6.5 16.5l4-9 3.5 5 3.5-5.5" fill="none" stroke="#FACC15" strokeWidth="2.1" strokeLinecap="round" strokeLinejoin="round" />
          </svg>
        );
      case 'vllm':
        return (
          <svg viewBox="0 0 24 24" style={s} className={className} aria-hidden="true">
            <rect x="1.5" y="1.5" width="21" height="21" rx="6" fill="#0F172A" stroke="rgba(56,189,248,0.35)" strokeWidth="0.7" />
            <path d="M6.5 7.2l5.5 9.8 5.5-9.8" fill="none" stroke="#38BDF8" strokeWidth="2.3" strokeLinecap="round" strokeLinejoin="round" />
          </svg>
        );
      case 'cli_opencode':
        return (
          <svg viewBox="0 0 24 24" style={s} className={className} aria-hidden="true">
            <rect x="1.5" y="1.5" width="21" height="21" rx="6" fill="#18181B" stroke="rgba(255,255,255,0.22)" strokeWidth="0.7" />
            <path d="M7 9.2l3.5 2.8L7 14.8M12.5 15h4.5" fill="none" stroke="#34D399" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />
          </svg>
        );
      case 'email':
        return (
          <svg viewBox="0 0 24 24" style={s} className={className} aria-hidden="true">
            <rect x="1.5" y="1.5" width="21" height="21" rx="6" fill="#EA4335" />
            <path d="M5.5 8.2L12 13l6.5-4.8M6 8h12a1 1 0 0 1 1 1v6a1 1 0 0 1-1 1H6a1 1 0 0 1-1-1V9a1 1 0 0 1 1-1z" fill="none" stroke="#FFFFFF" strokeWidth="1.75" strokeLinecap="round" strokeLinejoin="round" />
          </svg>
        );
      default:
        return (
          <svg viewBox="0 0 24 24" style={s} className={className} aria-hidden="true">
            <rect x="1.5" y="1.5" width="21" height="21" rx="6" fill="#334155" />
            <circle cx="12" cy="12" r="4.5" fill="none" stroke="#E2E8F0" strokeWidth="1.8" />
            <circle cx="12" cy="12" r="1.5" fill="#F05A30" />
          </svg>
        );
    }
  };

  return renderSvg();
}
