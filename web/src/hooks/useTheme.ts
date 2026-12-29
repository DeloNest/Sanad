import { useCallback, useEffect, useState } from 'react';

export type ThemePreference = 'system' | 'dark' | 'light';
export type ResolvedTheme = 'dark' | 'light';
export type FontPreference = 'ibm' | 'cairo';
export type DensityPreference = 'comfortable' | 'compact';

function getSystemTheme(): ResolvedTheme {
  if (typeof window === 'undefined' || !window.matchMedia) return 'dark';
  return window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light';
}

function applyDocumentTheme(
  pref: ThemePreference,
  font: FontPreference,
  density: DensityPreference
): ResolvedTheme {
  const resolved: ResolvedTheme = pref === 'system' ? getSystemTheme() : pref;
  const root = document.documentElement;
  root.classList.toggle('dark', resolved === 'dark');
  root.setAttribute('data-theme', resolved);
  root.setAttribute('data-font', font);
  root.setAttribute('data-density', density);
  const meta = document.querySelector('meta[name="theme-color"]');
  if (meta) {
    meta.setAttribute('content', resolved === 'dark' ? '#141414' : '#E9E4D8');
  }
  return resolved;
}

export function useTheme() {
  const [themePref, setThemePrefState] = useState<ThemePreference>(() => {
    try {
      const saved = localStorage.getItem('sanad_theme');
      if (saved === 'light' || saved === 'dark' || saved === 'system') return saved;
    } catch {
      // ignore storage errors
    }
    return 'dark';
  });

  const [fontPref, setFontPrefState] = useState<FontPreference>(() => {
    try {
      return localStorage.getItem('sanad_font') === 'cairo' ? 'cairo' : 'ibm';
    } catch {
      return 'ibm';
    }
  });

  const [densityPref, setDensityPrefState] = useState<DensityPreference>(() => {
    try {
      return localStorage.getItem('sanad_density') === 'compact' ? 'compact' : 'comfortable';
    } catch {
      return 'comfortable';
    }
  });

  const [resolvedTheme, setResolvedTheme] = useState<ResolvedTheme>(() =>
    themePref === 'system' ? getSystemTheme() : themePref
  );

  useEffect(() => {
    setResolvedTheme(applyDocumentTheme(themePref, fontPref, densityPref));
  }, [themePref, fontPref, densityPref]);

  useEffect(() => {
    if (themePref !== 'system' || !window.matchMedia) return;
    const mq = window.matchMedia('(prefers-color-scheme: dark)');
    const onChange = () => setResolvedTheme(applyDocumentTheme('system', fontPref, densityPref));
    mq.addEventListener('change', onChange);
    return () => mq.removeEventListener('change', onChange);
  }, [themePref, fontPref, densityPref]);

  const setThemePref = useCallback((next: ThemePreference) => {
    setThemePrefState(next);
    try {
      localStorage.setItem('sanad_theme', next);
    } catch {
      // ignore storage errors
    }
  }, []);

  const toggleTheme = useCallback(() => {
    setThemePref(resolvedTheme === 'dark' ? 'light' : 'dark');
  }, [resolvedTheme, setThemePref]);

  const setFontPref = useCallback((next: FontPreference) => {
    setFontPrefState(next);
    try {
      localStorage.setItem('sanad_font', next);
    } catch {
      // ignore storage errors
    }
  }, []);

  const setDensityPref = useCallback((next: DensityPreference) => {
    setDensityPrefState(next);
    try {
      localStorage.setItem('sanad_density', next);
    } catch {
      // ignore storage errors
    }
  }, []);

  return {
    theme: resolvedTheme,
    themePref,
    setThemePref,
    toggleTheme,
    fontPref,
    setFontPref,
    densityPref,
    setDensityPref,
  };
}
