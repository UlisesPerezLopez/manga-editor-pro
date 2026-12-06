// ThemeToggle.jsx
// Selector desplegable de temas Estándar (Cosmos / Atelier) + Temas Personalizados + acceso directo a ThemeTokenEditor.

import { useState, useRef, useEffect } from 'react'
import { ChevronDown, Check, Plus, Palette } from 'lucide-react'
import { useTheme } from '../../context/ThemeContext'
import { DEFAULT_THEME_TOKENS } from '../../utils/themeTokens'
import MangaIcon from './MangaIcon'

const TEMAS_ESTANDAR = [
  {
    id: 'cosmos',
    label: 'Cosmos',
    dots: [
      DEFAULT_THEME_TOKENS.cosmos['--mep-bg'],
      DEFAULT_THEME_TOKENS.cosmos['--mep-surface'],
      DEFAULT_THEME_TOKENS.cosmos['--mep-accent'],
    ],
  },
  {
    id: 'atelier',
    label: 'Atelier',
    dots: [
      DEFAULT_THEME_TOKENS.atelier['--mep-bg'],
      DEFAULT_THEME_TOKENS.atelier['--mep-surface'],
      DEFAULT_THEME_TOKENS.atelier['--mep-accent'],
    ],
  },
]

export default function ThemeToggle({ className = '', variant = 'default' }) {
  const {
    esAtelier,
    activeThemeId,
    customThemes,
    aplicarTema,
    abrirEditorTemas,
  } = useTheme()

  const [abierto, setAbierto] = useState(false)
  const containerRef = useRef(null)

  useEffect(() => {
    if (!abierto) return
    const handleOutside = (e) => {
      if (containerRef.current && !containerRef.current.contains(e.target)) {
        setAbierto(false)
      }
    }
    document.addEventListener('mousedown', handleOutside)
    return () => document.removeEventListener('mousedown', handleOutside)
  }, [abierto])

  const temaCustomActivo = customThemes.find((t) => t.id === activeThemeId) || null
  const labelActivo = temaCustomActivo
    ? temaCustomActivo.name
    : esAtelier
      ? 'Atelier'
      : 'Cosmos'

  const baseClasses =
    variant === 'floating'
      ? 'bg-rdc-secondary/90 backdrop-blur-md border border-rdc-border shadow-lg px-2.5 py-2 rounded-xl'
      : 'bg-rdc-card/90 hover:bg-rdc-card border border-rdc-border px-2.5 py-1.5 rounded-xl shadow-xs'

  return (
    <div className="relative inline-block" ref={containerRef}>
      <button
        onClick={() => setAbierto((v) => !v)}
        type="button"
        title={`Tema activo: ${labelActivo}`}
        aria-haspopup="menu"
        aria-expanded={abierto}
        className={`relative inline-flex items-center gap-1.5 transition-all duration-200
                    hover:border-rdc-accent group cursor-pointer
                    text-rdc-text select-none ${baseClasses} ${className}`}
      >
        {temaCustomActivo ? (
          <Palette className="w-4 h-4 shrink-0" style={{ color: 'var(--mep-accent)' }} />
        ) : esAtelier ? (
          <MangaIcon name="tema_ghibli" size={16} className="shrink-0" />
        ) : (
          <MangaIcon name="tema_cosmos" size={16} className="shrink-0" />
        )}

        <span className="font-titulo text-xs font-semibold tracking-wide truncate max-w-[110px]">
          {labelActivo}
        </span>

        <span
          className="w-2 h-2 rounded-full shrink-0"
          style={{ backgroundColor: 'var(--mep-accent)' }}
        />

        <ChevronDown
          className={`w-3.5 h-3.5 text-rdc-muted transition-transform duration-150 ${
            abierto ? 'rotate-180' : ''
          }`}
        />
      </button>

      {abierto && (
        <div
          role="menu"
          className="absolute right-0 mt-1.5 w-60 rounded-xl border shadow-xl z-[80] p-2 space-y-2 backdrop-blur-md animate-in fade-in zoom-in-95 duration-100"
          style={{
            backgroundColor: 'var(--mep-surface)',
            borderColor: 'var(--mep-border)',
            color: 'var(--mep-text)',
          }}
        >
          {/* Bloque 1: Estándar */}
          <div>
            <p
              className="text-[10px] font-titulo font-bold uppercase tracking-wider px-2 py-1"
              style={{ color: 'var(--mep-text-muted)' }}
            >
              Estándar
            </p>
            <div className="space-y-0.5">
              {TEMAS_ESTANDAR.map((std) => {
                const esActivo = activeThemeId === std.id
                return (
                  <button
                    key={std.id}
                    type="button"
                    role="menuitem"
                    onClick={() => {
                      aplicarTema(std.id)
                      setAbierto(false)
                    }}
                    className="w-full px-2 py-1.5 rounded-lg text-xs font-titulo font-semibold flex items-center justify-between gap-2 transition-colors cursor-pointer hover:bg-black/5 dark:hover:bg-white/10"
                  >
                    <span className="flex items-center gap-2 min-w-0">
                      <span className="flex items-center -space-x-0.5 shrink-0">
                        {std.dots.map((hex, i) => (
                          <span
                            key={i}
                            className="w-3 h-3 rounded-full border border-black/20"
                            style={{ backgroundColor: hex }}
                          />
                        ))}
                      </span>
                      <span className="truncate">{std.label}</span>
                    </span>
                    {esActivo && (
                      <Check className="w-3.5 h-3.5 shrink-0" style={{ color: 'var(--mep-accent)' }} />
                    )}
                  </button>
                )
              })}
            </div>
          </div>

          <div className="h-px" style={{ backgroundColor: 'var(--mep-border)' }} />

          {/* Bloque 2: Personalizados */}
          <div>
            <p
              className="text-[10px] font-titulo font-bold uppercase tracking-wider px-2 py-1"
              style={{ color: 'var(--mep-text-muted)' }}
            >
              Personalizados
            </p>
            <div className="space-y-0.5 max-h-40 overflow-y-auto custom-scrollbar">
              {customThemes.map((ct) => {
                const esActivo = activeThemeId === ct.id
                const dots = [
                  ct.tokens?.['--mep-bg'] || '#F4F1EA',
                  ct.tokens?.['--mep-surface'] || '#FCFBF8',
                  ct.tokens?.['--mep-accent'] || '#235948',
                ]
                return (
                  <button
                    key={ct.id}
                    type="button"
                    role="menuitem"
                    onClick={() => {
                      aplicarTema(ct.id)
                      setAbierto(false)
                    }}
                    className="w-full px-2 py-1.5 rounded-lg text-xs font-titulo font-semibold flex items-center justify-between gap-2 transition-colors cursor-pointer hover:bg-black/5 dark:hover:bg-white/10"
                  >
                    <span className="flex items-center gap-2 min-w-0">
                      <span className="flex items-center -space-x-0.5 shrink-0">
                        {dots.map((hex, i) => (
                          <span
                            key={i}
                            className="w-3 h-3 rounded-full border border-black/20"
                            style={{ backgroundColor: hex }}
                          />
                        ))}
                      </span>
                      <span className="truncate">{ct.name}</span>
                    </span>
                    {esActivo && (
                      <Check className="w-3.5 h-3.5 shrink-0" style={{ color: 'var(--mep-accent)' }} />
                    )}
                  </button>
                )
              })}
            </div>

            <button
              type="button"
              onClick={() => {
                setAbierto(false)
                abrirEditorTemas(true)
              }}
              className="w-full mt-1.5 px-2.5 py-1.5 rounded-lg border text-xs font-titulo font-bold flex items-center justify-center gap-1.5 transition-opacity hover:opacity-90 cursor-pointer"
              style={{
                backgroundColor: 'var(--mep-bg)',
                borderColor: 'var(--mep-border)',
                color: 'var(--mep-accent)',
              }}
            >
              <Plus className="w-3.5 h-3.5" />
              <span>Personalizar / Nuevo tema</span>
            </button>
          </div>
        </div>
      )}
    </div>
  )
}
