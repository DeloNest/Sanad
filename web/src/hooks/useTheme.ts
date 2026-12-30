import { useCallback, useEffect, useState } from 'react';

export type ThemePreference = 'system' | 'dark' | 'light';
export type ResolvedTheme = 'dark' | 'light';
export type GlassStyle = 'vision' | 'bento' | 'light';
export type BackdropPreset = 'studio' | 'obsidian' | 'aurora' | 'daylight';
export type FontPreference = 'ibm' | 'cairo';
export type DensityPreference = 'comfortable' | 'compact';

function getSystemTheme(): ResolvedTheme {
  if (typeof window === 'undefined' || !window.matchMedia) return 'dark';
  return window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light';
}

function applyDocumentTheme(
  glassStyle: GlassStyle,
  backdrop: BackdropPreset,
  glassBlur: number,
  font: FontPreference,
  density: DensityPreference
): ResolvedTheme {
  const resolved: ResolvedTheme = glassStyle === 'light' ? 'light' : 'dark';
  const root = document.documentElement;
  root.classList.toggle('dark', resolved === 'dark');
  root.setAttribute('data-theme', resolved);
  root.setAttribute('data-glass-style', glassStyle);
  root.setAttribute('data-backdrop', backdrop);
  root.setAttribute('data-font', font);
  root.setAttribute('data-density', density);
  root.style.setProperty('--glass-blur', `${Math.min(48, Math.max(10, Math.round(glassBlur)))}px`);
  const meta = document.querySelector('meta[name="theme-color"]');
  if (meta) {
    meta.setAttribute(
      'content',
      glassStyle === 'light' ? '#EEF2F6' : glassStyle === 'bento' ? '#090B0F' : '#141518'
    );
  }
  return resolved;
}

export function useTheme() {
  const [glassStyle, setGlassStyleState] = useState<GlassStyle>(() => {
    try {
      const saved = localStorage.getItem('sanad_glass_style');
      if (saved === 'vision' || saved === 'bento' || saved === 'light') return saved;
      if (localStorage.getItem('sanad_theme') === 'light') return 'light';
    } catch {
      // ignore storage errors
    }
    return 'vision';
  });

  const [backdrop, setBackdropState] = useState<BackdropPreset>(() => {
    try {
      const saved = localStorage.getItem('sanad_backdrop');
      if (saved === 'studio' || saved === 'obsidian' || saved === 'aurora' || saved === 'daylight') {
        return saved;
      }
      if (localStorage.getItem('sanad_glass_style') === 'light' || localStorage.getItem('sanad_theme') === 'light') {
        return 'daylight';
      }
      if (localStorage.getItem('sanad_glass_style') === 'bento') return 'obsidian';
    } catch {
      // ignore storage errors
    }
    return 'studio';
  });

  const [glassBlur, setGlassBlurState] = useState<number>(() => {
    try {
      const saved = Number(localStorage.getItem('sanad_blur'));
      if (Number.isFinite(saved) && saved >= 10 && saved <= 48) return saved;
    } catch {
      // ignore storage errors
    }
    return 32;
  });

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
      return localStorage.getItem('sanad_font') === 'ibm' ? 'ibm' : 'cairo';
    } catch {
      return 'cairo';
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
    glassStyle === 'light' ? 'light' : 'dark'
  );

  useEffect(() => {
    setResolvedTheme(applyDocumentTheme(glassStyle, backdrop, glassBlur, fontPref, densityPref));
  }, [glassStyle, backdrop, glassBlur, fontPref, densityPref]);

  const setBackdrop = useCallback((next: BackdropPreset) => {
    setBackdropState(next);
    try {
      localStorage.setItem('sanad_backdrop', next);
    } catch {
      // ignore storage errors
    }
  }, []);

  const setGlassBlur = useCallback((next: number) => {
    const clamped = Math.min(48, Math.max(10, Math.round(next)));
    setGlassBlurState(clamped);
    try {
      localStorage.setItem('sanad_blur', String(clamped));
    } catch {
      // ignore storage errors
    }
  }, []);

  const setGlassStyle = useCallback(
    (next: GlassStyle) => {
      setGlassStyleState(next);
      setThemePrefState(next === 'light' ? 'light' : 'dark');
      try {
        localStorage.setItem('sanad_glass_style', next);
        localStorage.setItem('sanad_theme', next === 'light' ? 'light' : 'dark');
      } catch {
        // ignore storage errors
      }
      if (next === 'light') {
        setBackdrop('daylight');
      } else if (next === 'bento' && backdrop === 'daylight') {
        setBackdrop('obsidian');
      } else if (next === 'vision' && backdrop === 'daylight') {
        setBackdrop('studio');
      }
    },
    [backdrop, setBackdrop]
  );

  const setThemePref = useCallback(
    (next: ThemePreference) => {
      setThemePrefState(next);
      try {
        localStorage.setItem('sanad_theme', next);
      } catch {
        // ignore storage errors
      }
      const target = next === 'system' ? getSystemTheme() : next;
      if (target === 'light') {
        setGlassStyle('light');
      } else if (glassStyle === 'light') {
        setGlassStyle('vision');
      }
    },
    [glassStyle, setGlassStyle]
  );

  const toggleTheme = useCallback(() => {
    setGlassStyle(resolvedTheme === 'dark' ? 'light' : 'vision');
  }, [resolvedTheme, setGlassStyle]);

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
    glassStyle,
    setGlassStyle,
    backdrop,
    setBackdrop,
    glassBlur,
    setGlassBlur,
    fontPref,
    setFontPref,
    densityPref,
    setDensityPref,
  };
}
