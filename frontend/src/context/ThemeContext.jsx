// context/ThemeContext.jsx
// Proveedor React Context oficial del Gestor de Temas Estándar y Personalizados (MEP).
// Expone baseTheme ('cosmos' | 'atelier') e isDark (baseTheme === 'cosmos') sincronizados con useThemeStore.

import { createContext, useContext, useMemo } from 'react'
import useThemeStore, { esTemaAtelier } from '../store/themeStore'

const ThemeContext = createContext(null)

export function ThemeProvider({ children }) {
  const tema = useThemeStore((s) => s.tema)
  const baseTheme = useThemeStore((s) => s.baseTheme)
  const isDark = useThemeStore((s) => s.isDark)
  const activeThemeId = useThemeStore((s) => s.activeThemeId)
  const customThemes = useThemeStore((s) => s.customThemes)
  const themeEditorOpen = useThemeStore((s) => s.themeEditorOpen)
  const aplicarTema = useThemeStore((s) => s.aplicarTema)
  const guardarTemaPersonalizado = useThemeStore((s) => s.guardarTemaPersonalizado)
  const eliminarTemaPersonalizado = useThemeStore((s) => s.eliminarTemaPersonalizado)
  const abrirEditorTemas = useThemeStore((s) => s.abrirEditorTemas)
  const toggleTema = useThemeStore((s) => s.toggleTema)
  const setTema = useThemeStore((s) => s.setTema)

  const value = useMemo(
    () => ({
      tema,
      baseTheme,
      isDark,
      esAtelier: !isDark,
      activeThemeId,
      customThemes,
      themeEditorOpen,
      aplicarTema,
      guardarTemaPersonalizado,
      eliminarTemaPersonalizado,
      abrirEditorTemas,
      toggleTema,
      setTema,
    }),
    [
      tema,
      baseTheme,
      isDark,
      activeThemeId,
      customThemes,
      themeEditorOpen,
      aplicarTema,
      guardarTemaPersonalizado,
      eliminarTemaPersonalizado,
      abrirEditorTemas,
      toggleTema,
      setTema,
    ]
  )

  return <ThemeContext.Provider value={value}>{children}</ThemeContext.Provider>
}

export function useTheme() {
  const ctx = useContext(ThemeContext)
  if (ctx) return ctx
  const state = useThemeStore.getState()
  const baseTheme = state.baseTheme || (esTemaAtelier(state.tema) ? 'atelier' : 'cosmos')
  return {
    ...state,
    baseTheme,
    isDark: baseTheme === 'cosmos',
    esAtelier: baseTheme === 'atelier',
  }
}

export default ThemeContext
