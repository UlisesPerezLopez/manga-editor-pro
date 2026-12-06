// themeTokens.js
// Gestión centralizada de tokens visuales semánticos (--mep-*) para Atelier (Día) y Cosmos (Noche).
// Permite sobrescribir tokens en tiempo real, persistirlos en localStorage por tema
// (con compatibilidad retroactiva con claves previas 'ghibli') y exportar un bloque CSS limpio.

export const TOKEN_STORAGE_KEYS = {
  atelier: 'mep_custom_tokens_atelier',
  cosmos: 'mep_custom_tokens_cosmos',
}

export const CUSTOM_THEMES_STORAGE_KEY = 'mep_custom_themes_v1'
export const ACTIVE_THEME_ID_STORAGE_KEY = 'mep_active_theme_id_v1'

const LEGACY_ATELIER_STORAGE_KEY = 'mep_custom_tokens_ghibli'

export const FONT_OPTIONS = [
  { label: 'Inter', value: "'Inter', sans-serif" },
  { label: 'Plus Jakarta Sans', value: "'Plus Jakarta Sans', sans-serif" },
  { label: 'DM Sans', value: "'DM Sans', sans-serif" },
  { label: 'System UI', value: "system-ui, -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif" },
  { label: 'Georgia', value: "Georgia, Cambria, 'Times New Roman', serif" },
]

export const BORDER_WIDTH_OPTIONS = [
  { label: '1px Sutil', value: '1px' },
  { label: '2px Cómic', value: '2px' },
]

export const DEFAULT_THEME_TOKENS = {
  atelier: {
    '--mep-bg': '#F4F1EA',
    '--mep-surface': '#FCFBF8',
    '--mep-border': '#D8D1C2',
    '--mep-border-width': '1px',
    '--mep-text': '#1F2421',
    '--mep-text-muted': '#5B635E',
    '--mep-accent': '#235948',
    '--mep-accent-text': '#FFFFFF',
    '--mep-ai-bg': '#EDF2F4',
    '--mep-ai-border': '#C8D6DD',
    '--mep-ai-text': '#3A5A6B',
    '--mep-radius-card': '16px',
    '--mep-font-family': "'Inter', sans-serif",
    '--mep-font-scale': '1',
  },
  cosmos: {
    '--mep-bg': '#0B0E1B',
    '--mep-surface': '#13192B',
    '--mep-border': '#2A375A',
    '--mep-border-width': '1px',
    '--mep-text': '#F1F5F9',
    '--mep-text-muted': '#94A3B8',
    '--mep-accent': '#E5A93C',
    '--mep-accent-text': '#0B0E1B',
    '--mep-ai-bg': '#1E1B4B',
    '--mep-ai-border': '#6366F1',
    '--mep-ai-text': '#E0E7FF',
    '--mep-radius-card': '16px',
    '--mep-font-family': "'Inter', sans-serif",
    '--mep-font-scale': '1',
  },
}

export const STARTER_CUSTOM_THEMES = [
  {
    id: 'preset_sepia_editorial',
    name: 'Sepia Editorial',
    baseTheme: 'atelier',
    tokens: {
      '--mep-bg': '#F3EBDD',
      '--mep-surface': '#FAF5EB',
      '--mep-border': '#D9CBB6',
      '--mep-border-width': '1px',
      '--mep-text': '#2A1F18',
      '--mep-text-muted': '#6B5647',
      '--mep-accent': '#7A4E2D',
      '--mep-accent-text': '#FFFFFF',
      '--mep-ai-bg': '#EFE4D4',
      '--mep-ai-border': '#D5C1A5',
      '--mep-ai-text': '#6A4428',
      '--mep-radius-card': '16px',
      '--mep-font-family': "'Inter', sans-serif",
      '--mep-font-scale': '1',
    },
  },
  {
    id: 'preset_noir_tinta',
    name: 'Noir Tinta',
    baseTheme: 'cosmos',
    tokens: {
      '--mep-bg': '#101216',
      '--mep-surface': '#181B21',
      '--mep-border': '#2B303B',
      '--mep-border-width': '1px',
      '--mep-text': '#ECEAE4',
      '--mep-text-muted': '#9A9892',
      '--mep-accent': '#B84A4A',
      '--mep-accent-text': '#FFFFFF',
      '--mep-ai-bg': '#26191B',
      '--mep-ai-border': '#6E3336',
      '--mep-ai-text': '#F2D3D3',
      '--mep-radius-card': '16px',
      '--mep-font-family': "'Inter', sans-serif",
      '--mep-font-scale': '1',
    },
  },
]

export function loadCustomThemes() {
  if (typeof window === 'undefined') return STARTER_CUSTOM_THEMES.map((t) => ({ ...t, tokens: { ...t.tokens } }))
  try {
    const raw = localStorage.getItem(CUSTOM_THEMES_STORAGE_KEY)
    if (raw === null) {
      localStorage.setItem(CUSTOM_THEMES_STORAGE_KEY, JSON.stringify(STARTER_CUSTOM_THEMES))
      return STARTER_CUSTOM_THEMES.map((t) => ({ ...t, tokens: { ...t.tokens } }))
    }
    const parsed = JSON.parse(raw)
    if (Array.isArray(parsed)) {
      return parsed
        .filter((item) => item && typeof item === 'object' && item.id && item.name)
        .map((item) => ({
          id: String(item.id),
          name: String(item.name),
          baseTheme: normalizeThemeKey(item.baseTheme),
          tokens: {
            ...DEFAULT_THEME_TOKENS[normalizeThemeKey(item.baseTheme)],
            ...(item.tokens && typeof item.tokens === 'object' ? item.tokens : {}),
          },
        }))
    }
  } catch {}
  return STARTER_CUSTOM_THEMES.map((t) => ({ ...t, tokens: { ...t.tokens } }))
}

export function saveCustomThemesList(list) {
  if (typeof window === 'undefined') return
  try {
    localStorage.setItem(CUSTOM_THEMES_STORAGE_KEY, JSON.stringify(list))
  } catch (err) {
    console.warn('No se pudieron guardar los temas personalizados:', err)
  }
}

const RGB_MIRROR_MAP = {
  '--mep-bg': '--bg-primary-rgb',
  '--mep-surface': '--bg-secondary-rgb',
  '--mep-border': '--border-rgb',
  '--mep-text': '--text-primary-rgb',
  '--mep-text-muted': '--text-secondary-rgb',
  '--mep-accent': '--accent-rgb',
}

export function normalizeThemeKey(tema) {
  return (tema === 'atelier' || tema === 'ghibli') ? 'atelier' : 'cosmos'
}

export function normalizeHexInput(raw) {
  if (!raw || typeof raw !== 'string') return null
  const stripped = raw.trim().replace(/^#/, '')
  if (/^[0-9a-fA-F]{3}$/.test(stripped)) {
    const expanded = stripped.split('').map((c) => c + c).join('')
    return `#${expanded.toUpperCase()}`
  }
  if (/^[0-9a-fA-F]{6}$/.test(stripped)) {
    return `#${stripped.toUpperCase()}`
  }
  return null
}

export function hexToRgbChannels(hex) {
  const normalized = normalizeHexInput(hex)
  if (!normalized) return null
  const full = normalized.slice(1)
  const r = parseInt(full.slice(0, 2), 16)
  const g = parseInt(full.slice(2, 4), 16)
  const b = parseInt(full.slice(4, 6), 16)
  return `${r} ${g} ${b}`
}

export function loadSavedOverrides(tema) {
  if (typeof window === 'undefined') return null
  const themeKey = normalizeThemeKey(tema)
  const primaryKey = TOKEN_STORAGE_KEYS[themeKey]
  try {
    let raw = localStorage.getItem(primaryKey)
    if (!raw && themeKey === 'atelier') {
      raw = localStorage.getItem(LEGACY_ATELIER_STORAGE_KEY)
    }
    if (!raw) return null
    const parsed = JSON.parse(raw)
    return parsed && typeof parsed === 'object' ? parsed : null
  } catch {
    return null
  }
}

export function getEffectiveTokens(tema) {
  const themeKey = normalizeThemeKey(tema)
  const defaults = DEFAULT_THEME_TOKENS[themeKey]
  const overrides = loadSavedOverrides(themeKey)
  return overrides ? { ...defaults, ...overrides } : { ...defaults }
}

export function clearInlineThemeTokens() {
  if (typeof document === 'undefined') return
  const root = document.documentElement
  const allTokenNames = Object.keys(DEFAULT_THEME_TOKENS.atelier)
  allTokenNames.forEach((varName) => {
    root.style.removeProperty(varName)
  })
  Object.values(RGB_MIRROR_MAP).forEach((rgbVar) => {
    root.style.removeProperty(rgbVar)
  })
  root.style.removeProperty('--bg-card-rgb')
  root.style.removeProperty('--accent-hover-rgb')
  root.removeAttribute('data-mep-custom-radius')
  root.removeAttribute('data-mep-custom-font')
  root.removeAttribute('data-mep-border-width')
}

export function applyTokensToDOM(tema, tokens) {
  if (typeof document === 'undefined' || !tokens) return
  const themeKey = normalizeThemeKey(tema)
  const defaults = DEFAULT_THEME_TOKENS[themeKey]
  const root = document.documentElement

  Object.entries(tokens).forEach(([varName, value]) => {
    if (value === undefined || value === null || value === '') return
    root.style.setProperty(varName, String(value))

    const rgbMirror = RGB_MIRROR_MAP[varName]
    if (rgbMirror) {
      const rgb = hexToRgbChannels(String(value))
      if (rgb) {
        root.style.setProperty(rgbMirror, rgb)
        if (varName === '--mep-surface') {
          root.style.setProperty('--bg-card-rgb', rgb)
        }
        if (varName === '--mep-accent') {
          root.style.setProperty('--accent-hover-rgb', rgb)
        }
      }
    }
  })

  if (tokens['--mep-radius-card'] && tokens['--mep-radius-card'] !== defaults['--mep-radius-card']) {
    root.setAttribute('data-mep-custom-radius', 'true')
  } else {
    root.removeAttribute('data-mep-custom-radius')
  }

  if (tokens['--mep-font-family'] && tokens['--mep-font-family'] !== defaults['--mep-font-family']) {
    root.setAttribute('data-mep-custom-font', 'true')
  } else {
    root.removeAttribute('data-mep-custom-font')
  }

  if (tokens['--mep-border-width']) {
    root.setAttribute('data-mep-border-width', String(tokens['--mep-border-width']))
  } else {
    root.removeAttribute('data-mep-border-width')
  }
}

export function applySavedThemeTokens(tema) {
  clearInlineThemeTokens()
  const overrides = loadSavedOverrides(tema)
  if (overrides) {
    const merged = { ...DEFAULT_THEME_TOKENS[normalizeThemeKey(tema)], ...overrides }
    applyTokensToDOM(tema, merged)
  }
}

export function saveThemeTokens(tema, tokens) {
  const themeKey = normalizeThemeKey(tema)
  const key = TOKEN_STORAGE_KEYS[themeKey]
  try {
    localStorage.setItem(key, JSON.stringify(tokens))
    if (themeKey === 'atelier') {
      localStorage.removeItem(LEGACY_ATELIER_STORAGE_KEY)
    }
  } catch (err) {
    console.warn('No se pudieron guardar los tokens en localStorage:', err)
  }
  applyTokensToDOM(themeKey, tokens)
}

export function resetThemeTokens(tema) {
  const themeKey = normalizeThemeKey(tema)
  const key = TOKEN_STORAGE_KEYS[themeKey]
  try {
    localStorage.removeItem(key)
    if (themeKey === 'atelier') {
      localStorage.removeItem(LEGACY_ATELIER_STORAGE_KEY)
    }
  } catch {}
  clearInlineThemeTokens()
  return { ...DEFAULT_THEME_TOKENS[themeKey] }
}

export function generateThemeCssBlock(tema, tokens) {
  const themeKey = normalizeThemeKey(tema)
  const selector = themeKey === 'atelier'
    ? ':root,\n.theme-atelier,\n.theme-ghibli'
    : '.theme-seiya,\n.theme-cosmos,\n.dark'

  const lines = [
    `${selector} {`,
    `  --mep-bg: ${tokens['--mep-bg']};`,
    `  --mep-surface: ${tokens['--mep-surface']};`,
    `  --mep-border: ${tokens['--mep-border']};`,
    `  --mep-border-width: ${tokens['--mep-border-width'] || '1px'};`,
    `  --mep-text: ${tokens['--mep-text']};`,
    `  --mep-text-muted: ${tokens['--mep-text-muted']};`,
    `  --mep-accent: ${tokens['--mep-accent']};`,
    `  --mep-accent-text: ${tokens['--mep-accent-text']};`,
    `  --mep-ai-bg: ${tokens['--mep-ai-bg']};`,
    `  --mep-ai-border: ${tokens['--mep-ai-border']};`,
    `  --mep-ai-text: ${tokens['--mep-ai-text']};`,
    `  --mep-radius-card: ${tokens['--mep-radius-card']};`,
    `  --mep-font-family: ${tokens['--mep-font-family']};`,
    `  --mep-font-scale: ${tokens['--mep-font-scale']};`,
  ]

  Object.entries(RGB_MIRROR_MAP).forEach(([varName, rgbName]) => {
    const rgb = hexToRgbChannels(tokens[varName])
    if (rgb) {
      lines.push(`  ${rgbName}: ${rgb};`)
    }
  })

  lines.push('}')
  return lines.join('\n')
}
