// themeStore.js
// Store global de gestión de temas artísticos y temas personalizados en MEP — Manga Editor Pro.
// Soporta los 2 temas estándar ('atelier', 'cosmos'/'seiya') y N temas personalizados
// guardados en localStorage bajo 'mep_custom_themes_v1'.

import { create } from 'zustand'
import {
  DEFAULT_THEME_TOKENS,
  ACTIVE_THEME_ID_STORAGE_KEY,
  applySavedThemeTokens,
  applyTokensToDOM,
  clearInlineThemeTokens,
  loadCustomThemes,
  saveCustomThemesList,
  normalizeThemeKey,
} from '../utils/themeTokens'

export const TEMAS = {
  ATELIER: 'atelier', // Día (nombre oficial)
  GHIBLI: 'atelier',  // Alias retrocompatible
  SEIYA: 'seiya',     // Noche (Cosmos)
  COSMOS: 'seiya',    // Alias semántico
}

export const CLAVE_LOCALSTORAGE_TEMA = 'mep_theme'

export const esTemaAtelier = (tema) => tema === TEMAS.ATELIER || tema === 'ghibli'

const normalizarBase = (valor) => {
  if (valor === 'atelier' || valor === 'ghibli') return TEMAS.ATELIER
  if (valor === 'seiya' || valor === 'cosmos') return TEMAS.SEIYA
  return null
}

export const aplicarBaseDOM = (baseTheme) => {
  if (typeof document === 'undefined') return
  const baseNorm = normalizarBase(baseTheme) || TEMAS.SEIYA
  const root = document.documentElement
  root.classList.remove('theme-atelier', 'theme-ghibli', 'theme-seiya', 'theme-cosmos', 'dark')

  if (baseNorm === TEMAS.ATELIER) {
    root.classList.add('theme-atelier', 'theme-ghibli')
    root.setAttribute('data-theme', 'atelier')
    root.style.colorScheme = 'light'
  } else {
    root.classList.add('theme-seiya', 'theme-cosmos', 'dark')
    root.setAttribute('data-theme', 'cosmos')
    root.style.colorScheme = 'dark'
  }
}

export const aplicarTemaDOM = (tema, customThemeObj = null) => {
  if (typeof document === 'undefined') return
  if (customThemeObj) {
    const baseKey = normalizeThemeKey(customThemeObj.baseTheme)
    const baseStore = baseKey === 'atelier' ? TEMAS.ATELIER : TEMAS.SEIYA
    aplicarBaseDOM(baseStore)
    clearInlineThemeTokens()
    const merged = { ...DEFAULT_THEME_TOKENS[baseKey], ...(customThemeObj.tokens || {}) }
    applyTokensToDOM(baseKey, merged)
    return
  }

  const temaNorm = normalizarBase(tema) || TEMAS.SEIYA
  aplicarBaseDOM(temaNorm)
  applySavedThemeTokens(temaNorm)
}

const customThemesIniciales = loadCustomThemes()

const obtenerEstadoInicial = () => {
  if (typeof window === 'undefined') {
    return { tema: TEMAS.SEIYA, activeThemeId: 'cosmos', customObj: null }
  }

  // 1. Verificar si había un tema personalizado o estándar activo
  const activeSaved = localStorage.getItem(ACTIVE_THEME_ID_STORAGE_KEY)
  if (activeSaved) {
    if (activeSaved === 'atelier' || activeSaved === 'ghibli') {
      return { tema: TEMAS.ATELIER, activeThemeId: 'atelier', customObj: null }
    }
    if (activeSaved === 'cosmos' || activeSaved === 'seiya') {
      return { tema: TEMAS.SEIYA, activeThemeId: 'cosmos', customObj: null }
    }
    const found = customThemesIniciales.find((t) => t.id === activeSaved)
    if (found) {
      const baseStore = found.baseTheme === 'atelier' ? TEMAS.ATELIER : TEMAS.SEIYA
      return { tema: baseStore, activeThemeId: found.id, customObj: found }
    }
  }

  // 2. Retrocompatibilidad con 'mep_theme'
  const guardadoRaw = localStorage.getItem(CLAVE_LOCALSTORAGE_TEMA)
  const guardadoNorm = normalizarBase(guardadoRaw)
  if (guardadoNorm) {
    if (guardadoRaw !== guardadoNorm) {
      try {
        localStorage.setItem(CLAVE_LOCALSTORAGE_TEMA, guardadoNorm)
      } catch {}
    }
    return {
      tema: guardadoNorm,
      activeThemeId: guardadoNorm === TEMAS.ATELIER ? 'atelier' : 'cosmos',
      customObj: null,
    }
  }

  if (window.matchMedia && window.matchMedia('(prefers-color-scheme: light)').matches) {
    return { tema: TEMAS.ATELIER, activeThemeId: 'atelier', customObj: null }
  }

  return { tema: TEMAS.SEIYA, activeThemeId: 'cosmos', customObj: null }
}

const baseThemeDesdeTema = (tema) => (esTemaAtelier(tema) ? 'atelier' : 'cosmos')

const inicial = obtenerEstadoInicial()
aplicarTemaDOM(inicial.tema, inicial.customObj)
const baseThemeInicial = baseThemeDesdeTema(inicial.tema)

export const useThemeStore = create((set, get) => ({
  tema: inicial.tema,
  baseTheme: baseThemeInicial,
  isDark: baseThemeInicial === 'cosmos',
  activeThemeId: inicial.activeThemeId,
  customThemes: customThemesIniciales,
  themeEditorOpen: false,

  abrirEditorTemas: (abierto = true) => set({ themeEditorOpen: Boolean(abierto) }),

  aplicarTema: (id) => {
    if (!id) return
    const normStr = String(id).trim()

    if (normStr === 'atelier' || normStr === 'ghibli') {
      try {
        localStorage.setItem(CLAVE_LOCALSTORAGE_TEMA, TEMAS.ATELIER)
        localStorage.setItem(ACTIVE_THEME_ID_STORAGE_KEY, 'atelier')
      } catch {}
      aplicarTemaDOM(TEMAS.ATELIER, null)
      set({ tema: TEMAS.ATELIER, baseTheme: 'atelier', isDark: false, activeThemeId: 'atelier' })
      return
    }

    if (normStr === 'cosmos' || normStr === 'seiya') {
      try {
        localStorage.setItem(CLAVE_LOCALSTORAGE_TEMA, TEMAS.SEIYA)
        localStorage.setItem(ACTIVE_THEME_ID_STORAGE_KEY, 'cosmos')
      } catch {}
      aplicarTemaDOM(TEMAS.SEIYA, null)
      set({ tema: TEMAS.SEIYA, baseTheme: 'cosmos', isDark: true, activeThemeId: 'cosmos' })
      return
    }

    const found = get().customThemes.find((t) => t.id === normStr)
    if (!found) return

    const baseKey = normalizeThemeKey(found.baseTheme)
    const baseStore = baseKey === 'atelier' ? TEMAS.ATELIER : TEMAS.SEIYA
    try {
      localStorage.setItem(CLAVE_LOCALSTORAGE_TEMA, baseStore)
      localStorage.setItem(ACTIVE_THEME_ID_STORAGE_KEY, found.id)
    } catch {}
    aplicarTemaDOM(baseStore, found)
    set({
      tema: baseStore,
      baseTheme: baseKey,
      isDark: baseKey === 'cosmos',
      activeThemeId: found.id,
    })
  },

  guardarTemaPersonalizado: (name, tokens, baseTheme = 'atelier', editId = null) => {
    const cleanName = String(name || '').trim() || 'Mi Tema'
    const baseKey = normalizeThemeKey(baseTheme)
    const cleanTokens = {
      ...DEFAULT_THEME_TOKENS[baseKey],
      ...(tokens && typeof tokens === 'object' ? tokens : {}),
    }

    const actuales = get().customThemes
    let nuevoObj = null
    let nuevaLista = null

    if (editId && actuales.some((t) => t.id === editId)) {
      nuevoObj = { id: editId, name: cleanName, baseTheme: baseKey, tokens: cleanTokens }
      nuevaLista = actuales.map((t) => (t.id === editId ? nuevoObj : t))
    } else {
      const slug = cleanName
        .toLowerCase()
        .normalize('NFKD')
        .replace(/[\u0300-\u036f]/g, '')
        .replace(/[^a-z0-9]+/g, '_')
        .replace(/^_|_$/g, '') || 'tema'
      nuevoObj = {
        id: `custom_${slug}_${Date.now().toString(36)}`,
        name: cleanName,
        baseTheme: baseKey,
        tokens: cleanTokens,
      }
      nuevaLista = [...actuales, nuevoObj]
    }

    saveCustomThemesList(nuevaLista)
    const baseStore = baseKey === 'atelier' ? TEMAS.ATELIER : TEMAS.SEIYA
    try {
      localStorage.setItem(CLAVE_LOCALSTORAGE_TEMA, baseStore)
      localStorage.setItem(ACTIVE_THEME_ID_STORAGE_KEY, nuevoObj.id)
    } catch {}
    aplicarTemaDOM(baseStore, nuevoObj)
    set({
      customThemes: nuevaLista,
      tema: baseStore,
      baseTheme: baseKey,
      isDark: baseKey === 'cosmos',
      activeThemeId: nuevoObj.id,
    })
    return nuevoObj
  },

  eliminarTemaPersonalizado: (id) => {
    const actuales = get().customThemes
    const target = actuales.find((t) => t.id === id)
    if (!target) return

    const nuevaLista = actuales.filter((t) => t.id !== id)
    saveCustomThemesList(nuevaLista)

    if (get().activeThemeId === id) {
      const fallbackId = target.baseTheme === 'atelier' ? 'atelier' : 'cosmos'
      const fallbackStore = fallbackId === 'atelier' ? TEMAS.ATELIER : TEMAS.SEIYA
      try {
        localStorage.setItem(CLAVE_LOCALSTORAGE_TEMA, fallbackStore)
        localStorage.setItem(ACTIVE_THEME_ID_STORAGE_KEY, fallbackId)
      } catch {}
      aplicarTemaDOM(fallbackStore, null)
      set({
        customThemes: nuevaLista,
        tema: fallbackStore,
        baseTheme: fallbackId,
        isDark: fallbackId === 'cosmos',
        activeThemeId: fallbackId,
      })
    } else {
      set({ customThemes: nuevaLista })
    }
  },

  setTema: (nuevoTema) => {
    const norm = normalizarBase(nuevoTema)
    if (!norm) return
    get().aplicarTema(norm === TEMAS.ATELIER ? 'atelier' : 'cosmos')
  },

  toggleTema: () => {
    const actual = get().tema
    const siguiente = esTemaAtelier(actual) ? 'cosmos' : 'atelier'
    get().aplicarTema(siguiente)
  },
}))

export default useThemeStore
