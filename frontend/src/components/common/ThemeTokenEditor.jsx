// ThemeTokenEditor.jsx
// Gestor y editor en vivo de temas estándar y personalizados (--mep-*) para MEP.

import { useState, useEffect, useMemo } from 'react'
import { useLocation } from 'react-router-dom'
import { Palette, X, RotateCcw, Copy, Check, Save, Trash2, Plus } from 'lucide-react'
import { useTheme } from '../../context/ThemeContext'
import {
  FONT_OPTIONS,
  BORDER_WIDTH_OPTIONS,
  DEFAULT_THEME_TOKENS,
  getEffectiveTokens,
  saveThemeTokens,
  resetThemeTokens,
  applyTokensToDOM,
  generateThemeCssBlock,
  normalizeHexInput,
  normalizeThemeKey,
} from '../../utils/themeTokens'

const COLOR_FIELDS = [
  { key: '--mep-bg', label: 'Fondo' },
  { key: '--mep-surface', label: 'Tarjetas' },
  { key: '--mep-border', label: 'Bordes' },
  { key: '--mep-accent', label: 'Acento Principal' },
  { key: '--mep-accent-text', label: 'Texto Acento' },
  { key: '--mep-ai-bg', label: 'Badge IA (Fondo)' },
  { key: '--mep-ai-border', label: 'Badge IA (Borde)' },
  { key: '--mep-ai-text', label: 'Badge IA (Texto)' },
  { key: '--mep-text', label: 'Texto Principal' },
  { key: '--mep-text-muted', label: 'Texto Secundario' },
]

export default function ThemeTokenEditor() {
  const location = useLocation()
  const {
    tema,
    esAtelier,
    activeThemeId,
    customThemes,
    themeEditorOpen,
    abrirEditorTemas,
    aplicarTema,
    guardarTemaPersonalizado,
    eliminarTemaPersonalizado,
  } = useTheme()

  const temaCustomActivo = useMemo(
    () => customThemes.find((t) => t.id === activeThemeId) || null,
    [customThemes, activeThemeId]
  )

  const baseKeyActual = temaCustomActivo
    ? normalizeThemeKey(temaCustomActivo.baseTheme)
    : (esAtelier ? 'atelier' : 'cosmos')

  const obtenerTokensIniciales = () => {
    if (temaCustomActivo) {
      return {
        ...DEFAULT_THEME_TOKENS[baseKeyActual],
        ...(temaCustomActivo.tokens || {}),
      }
    }
    return getEffectiveTokens(tema)
  }

  const [tokens, setTokens] = useState(obtenerTokensIniciales)
  const [hexDrafts, setHexDrafts] = useState(() => {
    const initial = obtenerTokensIniciales()
    const drafts = {}
    COLOR_FIELDS.forEach(({ key }) => {
      drafts[key] = initial[key] || '#000000'
    })
    return drafts
  })
  const [nombreNuevoTema, setNombreNuevoTema] = useState(() => temaCustomActivo?.name || '')
  const [guardadoOk, setGuardadoOk] = useState(false)
  const [copiado, setCopiado] = useState(false)

  // Sincronizar editor al cambiar tema activo (Estándar o Personalizado)
  useEffect(() => {
    const eff = temaCustomActivo
      ? {
          ...DEFAULT_THEME_TOKENS[normalizeThemeKey(temaCustomActivo.baseTheme)],
          ...(temaCustomActivo.tokens || {}),
        }
      : getEffectiveTokens(tema)
    setTokens(eff)
    const drafts = {}
    COLOR_FIELDS.forEach(({ key }) => {
      drafts[key] = eff[key] || '#000000'
    })
    setHexDrafts(drafts)
    setNombreNuevoTema(temaCustomActivo ? temaCustomActivo.name : '')
  }, [tema, activeThemeId, temaCustomActivo])

  if (location.pathname.startsWith('/editor')) {
    return null
  }

  const nombreTemaMostrado = temaCustomActivo
    ? `${temaCustomActivo.name} (${temaCustomActivo.baseTheme === 'atelier' ? 'Día' : 'Noche'})`
    : esAtelier
      ? 'Atelier (Día)'
      : 'Cosmos (Noche)'

  const actualizarToken = (varName, value) => {
    setTokens((prev) => {
      const next = { ...prev, [varName]: value }
      if (temaCustomActivo) {
        applyTokensToDOM(baseKeyActual, next)
      } else {
        saveThemeTokens(tema, next)
      }
      return next
    })
  }

  const handleColorPickerChange = (key, hexValue) => {
    const upper = hexValue.toUpperCase()
    setHexDrafts((prev) => ({ ...prev, [key]: upper }))
    actualizarToken(key, upper)
  }

  const handleHexTextChange = (key, rawValue) => {
    const sanitized = rawValue.replace(/[^#0-9a-fA-F]/g, '').slice(0, 7)
    setHexDrafts((prev) => ({ ...prev, [key]: sanitized }))
    const valid = normalizeHexInput(sanitized)
    if (valid && sanitized.replace(/^#/, '').length === 6) {
      actualizarToken(key, valid)
    }
  }

  const handleHexTextBlur = (key) => {
    const valid = normalizeHexInput(hexDrafts[key])
    if (valid) {
      setHexDrafts((prev) => ({ ...prev, [key]: valid }))
      actualizarToken(key, valid)
    } else {
      setHexDrafts((prev) => ({ ...prev, [key]: tokens[key] || '#000000' }))
    }
  }

  const handleGuardarTema = (sobrescribir = false) => {
    const nombreFinal =
      nombreNuevoTema.trim() ||
      (temaCustomActivo ? temaCustomActivo.name : `Mi ${esAtelier ? 'Atelier' : 'Cosmos'}`)
    const editId = sobrescribir && temaCustomActivo ? temaCustomActivo.id : null
    guardarTemaPersonalizado(nombreFinal, tokens, baseKeyActual, editId)
    setNombreNuevoTema(nombreFinal)
    setGuardadoOk(true)
    setTimeout(() => setGuardadoOk(false), 1800)
  }

  const handleRestablecer = () => {
    if (temaCustomActivo) {
      const baseDefaults = { ...DEFAULT_THEME_TOKENS[baseKeyActual] }
      setTokens(baseDefaults)
      applyTokensToDOM(baseKeyActual, baseDefaults)
      const drafts = {}
      COLOR_FIELDS.forEach(({ key }) => {
        drafts[key] = baseDefaults[key] || '#000000'
      })
      setHexDrafts(drafts)
      return
    }
    const defaults = resetThemeTokens(tema)
    setTokens(defaults)
    const drafts = {}
    COLOR_FIELDS.forEach(({ key }) => {
      drafts[key] = defaults[key] || '#000000'
    })
    setHexDrafts(drafts)
  }

  const handleCopiarCss = async () => {
    const cssText = generateThemeCssBlock(baseKeyActual, tokens)
    try {
      if (navigator.clipboard && navigator.clipboard.writeText) {
        await navigator.clipboard.writeText(cssText)
      } else {
        const ta = document.createElement('textarea')
        ta.value = cssText
        ta.style.position = 'fixed'
        ta.style.opacity = '0'
        document.body.appendChild(ta)
        ta.select()
        document.execCommand('copy')
        document.body.removeChild(ta)
      }
      setCopiado(true)
      setTimeout(() => setCopiado(false), 2000)
    } catch (err) {
      console.warn('Error copiando CSS al portapapeles:', err)
    }
  }

  const radiusNum = Math.min(24, Math.max(4, parseInt(tokens['--mep-radius-card'], 10) || 16))
  const scalePercent = Math.min(
    115,
    Math.max(90, Math.round((parseFloat(tokens['--mep-font-scale']) || 1) * 100))
  )
  const borderWidthActivo = tokens['--mep-border-width'] || '1px'

  return (
    <div className="fixed bottom-4 right-4 z-[9998] font-sans">
      {/* Botón flotante discreto */}
      {!themeEditorOpen && (
        <button
          type="button"
          onClick={() => abrirEditorTemas(true)}
          title="Abrir gestor y editor de temas visuales"
          className="flex items-center gap-1.5 px-3 py-2 rounded-full text-xs font-semibold shadow-lg border backdrop-blur-md transition-all cursor-pointer hover:scale-105"
          style={{
            backgroundColor: 'var(--mep-surface)',
            borderColor: 'var(--mep-border)',
            color: 'var(--mep-text)',
          }}
        >
          <span aria-hidden="true">🎨</span>
          <span>Tema</span>
        </button>
      )}

      {/* Panel lateral compacto */}
      {themeEditorOpen && (
        <aside
          aria-label="Gestor y Editor de Temas Visuales"
          className="w-[356px] max-w-[calc(100vw-2rem)] max-h-[86vh] flex flex-col rounded-2xl border shadow-2xl backdrop-blur-xl overflow-hidden animate-in fade-in slide-in-from-bottom-3 duration-150"
          style={{
            backgroundColor: 'var(--mep-surface)',
            borderColor: 'var(--mep-border)',
            color: 'var(--mep-text)',
          }}
        >
          {/* Cabecera */}
          <div
            className="flex items-center justify-between px-4 py-3 border-b"
            style={{ borderColor: 'var(--mep-border)' }}
          >
            <div className="flex items-center gap-2 min-w-0">
              <Palette className="w-4 h-4 shrink-0" style={{ color: 'var(--mep-accent)' }} />
              <div className="min-w-0">
                <h3 className="text-xs font-bold leading-tight truncate">
                  Temas y Tokens Visuales
                </h3>
                <p className="text-[10px] truncate" style={{ color: 'var(--mep-text-muted)' }}>
                  Activo: {nombreTemaMostrado}
                </p>
              </div>
            </div>
            <button
              type="button"
              onClick={() => abrirEditorTemas(false)}
              className="p-1 rounded-lg opacity-70 hover:opacity-100 hover:bg-black/5 dark:hover:bg-white/10 transition-colors cursor-pointer"
              aria-label="Cerrar editor de tema"
            >
              <X className="w-4 h-4" />
            </button>
          </div>

          {/* Cuerpo scrollable */}
          <div className="p-3.5 pb-5 space-y-4 overflow-y-auto custom-scrollbar flex-1">
            {/* ── SECCIÓN SUPERIOR: MIS TEMAS GUARDADOS ── */}
            <div
              className="rounded-xl border p-2.5 space-y-2.5"
              style={{
                backgroundColor: 'var(--mep-bg)',
                borderColor: 'var(--mep-border)',
              }}
            >
              <div className="flex items-center justify-between gap-2">
                <p
                  className="text-[10px] uppercase tracking-wider font-bold"
                  style={{ color: 'var(--mep-text-muted)' }}
                >
                  Mis Temas Guardados ({customThemes.length})
                </p>
                <div className="flex items-center gap-1">
                  {['atelier', 'cosmos'].map((std) => {
                    const activo = activeThemeId === std
                    return (
                      <button
                        key={std}
                        type="button"
                        onClick={() => aplicarTema(std)}
                        className="px-2 py-0.5 rounded-md text-[10px] font-bold border transition-colors cursor-pointer"
                        style={
                          activo
                            ? {
                                backgroundColor: 'var(--mep-accent)',
                                borderColor: 'var(--mep-accent)',
                                color: 'var(--mep-accent-text)',
                              }
                            : {
                                backgroundColor: 'var(--mep-surface)',
                                borderColor: 'var(--mep-border)',
                                color: 'var(--mep-text-muted)',
                              }
                        }
                      >
                        {std === 'atelier' ? 'Atelier' : 'Cosmos'}
                      </button>
                    )
                  })}
                </div>
              </div>

              {/* Input Nombre del tema + Guardar tema / Actualizar */}
              <div className="flex items-center gap-1.5">
                <input
                  type="text"
                  value={nombreNuevoTema}
                  onChange={(e) => setNombreNuevoTema(e.target.value)}
                  placeholder="Nombre del tema..."
                  maxLength={32}
                  className="flex-1 min-w-0 px-2.5 py-1.5 rounded-lg border text-xs focus:outline-none"
                  style={{
                    backgroundColor: 'var(--mep-surface)',
                    borderColor: 'var(--mep-border)',
                    color: 'var(--mep-text)',
                  }}
                />
                {temaCustomActivo ? (
                  <>
                    <button
                      type="button"
                      onClick={() => handleGuardarTema(true)}
                      className="px-2.5 py-1.5 rounded-lg text-[11px] font-bold flex items-center gap-1 cursor-pointer shrink-0 transition-opacity hover:opacity-90"
                      style={{
                        backgroundColor: 'var(--mep-accent)',
                        color: 'var(--mep-accent-text)',
                      }}
                      title="Sobrescribir el tema personalizado activo"
                    >
                      {guardadoOk ? <Check className="w-3.5 h-3.5" /> : <Save className="w-3.5 h-3.5" />}
                      <span>{guardadoOk ? 'Listo' : 'Guardar'}</span>
                    </button>
                    <button
                      type="button"
                      onClick={() => handleGuardarTema(false)}
                      className="p-1.5 rounded-lg border text-xs cursor-pointer shrink-0 hover:opacity-90"
                      style={{
                        backgroundColor: 'var(--mep-surface)',
                        borderColor: 'var(--mep-border)',
                        color: 'var(--mep-text)',
                      }}
                      title="Guardar como nuevo tema independiente"
                    >
                      <Plus className="w-3.5 h-3.5" />
                    </button>
                  </>
                ) : (
                  <button
                    type="button"
                    onClick={() => handleGuardarTema(false)}
                    className="px-2.5 py-1.5 rounded-lg text-[11px] font-bold flex items-center gap-1 cursor-pointer shrink-0 transition-opacity hover:opacity-90"
                    style={{
                      backgroundColor: 'var(--mep-accent)',
                      color: 'var(--mep-accent-text)',
                    }}
                    title="Guardar los tokens actuales como un tema personalizado"
                  >
                    {guardadoOk ? <Check className="w-3.5 h-3.5" /> : <Save className="w-3.5 h-3.5" />}
                    <span>{guardadoOk ? 'Guardado' : 'Guardar tema'}</span>
                  </button>
                )}
              </div>

              {/* Lista compacta de temas personalizados con 3 puntitos de color */}
              {customThemes.length > 0 && (
                <div className="space-y-1 max-h-36 overflow-y-auto pr-0.5 custom-scrollbar">
                  {customThemes.map((ct) => {
                    const esActivo = activeThemeId === ct.id
                    const bgDot = ct.tokens?.['--mep-bg'] || '#F4F1EA'
                    const surfDot = ct.tokens?.['--mep-surface'] || '#FCFBF8'
                    const accDot = ct.tokens?.['--mep-accent'] || '#235948'
                    return (
                      <div
                        key={ct.id}
                        className="flex items-center justify-between gap-2 px-2 py-1.5 rounded-lg border transition-colors"
                        style={{
                          backgroundColor: 'var(--mep-surface)',
                          borderColor: esActivo ? 'var(--mep-accent)' : 'var(--mep-border)',
                        }}
                      >
                        <button
                          type="button"
                          onClick={() => aplicarTema(ct.id)}
                          className="flex-1 min-w-0 flex items-center gap-2 text-left cursor-pointer"
                          title={`Activar ${ct.name}`}
                        >
                          <span className="flex items-center -space-x-0.5 shrink-0">
                            <span
                              className="w-3 h-3 rounded-full border border-black/20"
                              style={{ backgroundColor: bgDot }}
                            />
                            <span
                              className="w-3 h-3 rounded-full border border-black/20"
                              style={{ backgroundColor: surfDot }}
                            />
                            <span
                              className="w-3 h-3 rounded-full border border-black/20"
                              style={{ backgroundColor: accDot }}
                            />
                          </span>
                          <span className="text-[11px] font-semibold truncate">{ct.name}</span>
                          {esActivo && (
                            <Check className="w-3 h-3 shrink-0" style={{ color: 'var(--mep-accent)' }} />
                          )}
                        </button>

                        <button
                          type="button"
                          onClick={() => eliminarTemaPersonalizado(ct.id)}
                          className="p-1 rounded-md opacity-60 hover:opacity-100 hover:text-red-500 transition-colors cursor-pointer shrink-0"
                          title={`Eliminar ${ct.name}`}
                        >
                          <Trash2 className="w-3 h-3" />
                        </button>
                      </div>
                    )
                  })}
                </div>
              )}
            </div>

            {/* Selectores de color + input HEX editable */}
            <div>
              <p
                className="text-[10px] uppercase tracking-wider font-bold mb-1.5"
                style={{ color: 'var(--mep-text-muted)' }}
              >
                Colores ({baseKeyActual === 'atelier' ? 'Base Día' : 'Base Noche'})
              </p>
              <div className="space-y-1">
                {COLOR_FIELDS.map(({ key, label }) => {
                  const colorVal = normalizeHexInput(tokens[key]) || '#000000'
                  const draftVal = hexDrafts[key] ?? colorVal
                  return (
                    <div
                      key={key}
                      className="flex items-center justify-between gap-2 px-2.5 py-1 rounded-xl border text-[11px]"
                      style={{
                        backgroundColor: 'var(--mep-bg)',
                        borderColor: 'var(--mep-border)',
                      }}
                    >
                      <span className="truncate font-medium" title={`${label} (${key})`}>
                        {label}
                      </span>
                      <div className="flex items-center gap-1.5 shrink-0">
                        <input
                          type="text"
                          value={draftVal}
                          onChange={(e) => handleHexTextChange(key, e.target.value)}
                          onBlur={() => handleHexTextBlur(key)}
                          aria-label={`Código HEX para ${label}`}
                          placeholder="#FFFFFF"
                          spellCheck={false}
                          className="w-[68px] px-1.5 py-0.5 rounded-md border text-[10px] font-mono uppercase focus:outline-none"
                          style={{
                            backgroundColor: 'var(--mep-surface)',
                            borderColor: 'var(--mep-border)',
                            color: 'var(--mep-text)',
                          }}
                        />
                        <input
                          type="color"
                          value={colorVal}
                          onChange={(e) => handleColorPickerChange(key, e.target.value)}
                          aria-label={`Selector de color para ${label}`}
                          className="w-5 h-5 rounded cursor-pointer border-0 bg-transparent p-0"
                        />
                      </div>
                    </div>
                  )
                })}
              </div>
            </div>

            {/* Geometría, Grosor de borde y Escala */}
            <div className="space-y-3">
              <p
                className="text-[10px] uppercase tracking-wider font-bold"
                style={{ color: 'var(--mep-text-muted)' }}
              >
                Geometría y Escala
              </p>

              <div>
                <div className="flex items-center justify-between text-[11px] mb-1.5">
                  <span className="font-medium">Grosor de bordes</span>
                  <span className="font-mono font-bold opacity-80">{borderWidthActivo}</span>
                </div>
                <div className="grid grid-cols-2 gap-1.5">
                  {BORDER_WIDTH_OPTIONS.map((opt) => {
                    const activo = borderWidthActivo === opt.value
                    return (
                      <button
                        key={opt.value}
                        type="button"
                        onClick={() => actualizarToken('--mep-border-width', opt.value)}
                        className="py-1.5 px-2.5 rounded-xl text-[11px] font-semibold border transition-all cursor-pointer"
                        style={
                          activo
                            ? {
                                backgroundColor: 'var(--mep-accent)',
                                borderColor: 'var(--mep-accent)',
                                color: 'var(--mep-accent-text)',
                              }
                            : {
                                backgroundColor: 'var(--mep-bg)',
                                borderColor: 'var(--mep-border)',
                                color: 'var(--mep-text)',
                              }
                        }
                      >
                        {opt.label}
                      </button>
                    )
                  })}
                </div>
              </div>

              <div>
                <div className="flex items-center justify-between text-[11px] mb-1">
                  <span className="font-medium">Radio de bordes</span>
                  <span className="font-mono font-bold opacity-80">{radiusNum}px</span>
                </div>
                <input
                  type="range"
                  min={4}
                  max={24}
                  step={1}
                  value={radiusNum}
                  onChange={(e) => actualizarToken('--mep-radius-card', `${e.target.value}px`)}
                  className="w-full cursor-pointer"
                  style={{ accentColor: 'var(--mep-accent)' }}
                />
              </div>

              <div>
                <div className="flex items-center justify-between text-[11px] mb-1">
                  <span className="font-medium">Escala de fuente</span>
                  <span className="font-mono font-bold opacity-80">{scalePercent}%</span>
                </div>
                <input
                  type="range"
                  min={90}
                  max={115}
                  step={1}
                  value={scalePercent}
                  onChange={(e) => actualizarToken('--mep-font-scale', (Number(e.target.value) / 100).toFixed(2))}
                  className="w-full cursor-pointer"
                  style={{ accentColor: 'var(--mep-accent)' }}
                />
              </div>
            </div>

            {/* Tipografía */}
            <div>
              <label
                className="block text-[10px] uppercase tracking-wider font-bold mb-1.5"
                style={{ color: 'var(--mep-text-muted)' }}
              >
                Tipografía
              </label>
              <select
                value={tokens['--mep-font-family'] || FONT_OPTIONS[0].value}
                onChange={(e) => actualizarToken('--mep-font-family', e.target.value)}
                className="w-full px-2.5 py-2 rounded-xl border text-xs font-medium cursor-pointer focus:outline-none"
                style={{
                  backgroundColor: 'var(--mep-bg)',
                  borderColor: 'var(--mep-border)',
                  color: 'var(--mep-text)',
                }}
              >
                {FONT_OPTIONS.map((opt) => (
                  <option key={opt.label} value={opt.value}>
                    {opt.label}
                  </option>
                ))}
              </select>
            </div>
          </div>

          {/* Footer: Restablecer + Copiar CSS */}
          <div
            className="px-3.5 py-3 border-t flex items-center gap-2"
            style={{ borderColor: 'var(--mep-border)' }}
          >
            <button
              type="button"
              onClick={handleRestablecer}
              className="flex-1 py-2 px-3 rounded-xl text-xs font-semibold border flex items-center justify-center gap-1.5 transition-colors cursor-pointer hover:brightness-95"
              style={{
                backgroundColor: 'var(--mep-bg)',
                borderColor: 'var(--mep-border)',
                color: 'var(--mep-text)',
              }}
            >
              <RotateCcw className="w-3.5 h-3.5" />
              <span>Restablecer</span>
            </button>

            <button
              type="button"
              onClick={handleCopiarCss}
              className="flex-1 py-2 px-3 rounded-xl text-xs font-semibold flex items-center justify-center gap-1.5 transition-all cursor-pointer shadow-sm hover:brightness-105"
              style={{
                backgroundColor: 'var(--mep-accent)',
                color: 'var(--mep-accent-text)',
              }}
            >
              {copiado ? (
                <>
                  <Check className="w-3.5 h-3.5" />
                  <span>¡Copiado!</span>
                </>
              ) : (
                <>
                  <Copy className="w-3.5 h-3.5" />
                  <span>Copiar CSS</span>
                </>
              )}
            </button>
          </div>
        </aside>
      )}
    </div>
  )
}
