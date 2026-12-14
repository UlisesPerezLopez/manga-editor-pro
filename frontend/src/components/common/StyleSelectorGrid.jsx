// StyleSelectorGrid.jsx
// Cuadrícula de selección de 25 estilos legendarios conectada a los tokens semánticos --mep-* y soporte i18n reactivo.

import React, { useState, useMemo } from 'react'
import { useTranslation } from 'react-i18next'
import { Check } from 'lucide-react'
import { LEGENDARY_STYLES } from '../../data/stylePresets'

export default function StyleSelectorGrid({
  estiloSeleccionado,
  onSeleccionar,
  estilos = LEGENDARY_STYLES,
  maxHeight = 'max-h-[65vh]',
  bloqueado = false,
  etiquetaSeleccionado = null,
  compact = false,
  filtroEscuelaExterno = null,
  onFiltroEscuelaChange = null,
  ocultarFiltros = false,
}) {
  const { t } = useTranslation()
  const [filtroInterno, setFiltroInterno] = useState('todos')
  const filtroEscuela = filtroEscuelaExterno !== null ? filtroEscuelaExterno : filtroInterno
  const setFiltroEscuela = onFiltroEscuelaChange || setFiltroInterno

  const estilosFiltrados = useMemo(() => {
    if (filtroEscuela === 'todos') return estilos
    return estilos.filter((s) => s.school === filtroEscuela)
  }, [estilos, filtroEscuela])

  const filtros = useMemo(() => [
    { id: 'todos', label: `${t('styleSelector.all') || 'Todos'} (${estilos.length})` },
    { id: 'manga', label: `${t('styleSelector.manga') || 'Manga'} (${estilos.filter((s) => s.school === 'manga').length})` },
    { id: 'europeo', label: `${t('styleSelector.european') || 'Europeo'} (${estilos.filter((s) => s.school === 'europeo').length})` },
    { id: 'americano', label: `${t('styleSelector.american') || 'Americano'} (${estilos.filter((s) => s.school === 'americano').length})` },
  ], [t, estilos])

  const getCardStyle = (seleccionado) => {
    if (seleccionado) {
      return {
        backgroundColor: 'color-mix(in srgb, var(--mep-accent) 13%, var(--mep-surface))',
        borderColor: 'var(--mep-accent)',
        borderWidth: 'var(--mep-border-width, 1px)',
        borderStyle: 'solid',
        color: 'var(--mep-text)',
        boxShadow: '0 0 0 2px color-mix(in srgb, var(--mep-accent) 35%, transparent)',
      }
    }
    return {
      backgroundColor: 'var(--mep-surface)',
      borderColor: 'var(--mep-border)',
      borderWidth: 'var(--mep-border-width, 1px)',
      borderStyle: 'solid',
      color: 'var(--mep-text)',
    }
  }

  return (
    <div className="w-full">
      {/* Filtros por escuela (opcionalmente delegados a la barra superior en modo compacto) */}
      {!ocultarFiltros && (
        <div className="flex items-center gap-1.5 overflow-x-auto pb-2 mb-3 custom-scrollbar">
          {filtros.map((filtro) => {
            const activo = filtroEscuela === filtro.id
            return (
              <button
                key={filtro.id}
                type="button"
                onClick={() => setFiltroEscuela(filtro.id)}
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
                className={`px-2.5 py-1 rounded-lg border text-xs font-titulo transition-all cursor-pointer whitespace-nowrap select-none ${
                  activo ? 'font-bold shadow-xs' : 'hover:opacity-90'
                }`}
              >
                {filtro.label}
              </button>
            )
          })}
        </div>
      )}

      {/* Cuadrícula de estilos */}
      <div
        className={
          compact
            ? 'grid grid-cols-2 md:grid-cols-3 lg:grid-cols-5 gap-2.5'
            : `grid grid-cols-1 sm:grid-cols-2 md:grid-cols-3 lg:grid-cols-4 xl:grid-cols-5 gap-3 p-2 ${maxHeight} overflow-y-auto custom-scrollbar`
        }
      >
        {estilosFiltrados.map((style) => {
          const seleccionado = estiloSeleccionado === style.id
          const cleanId = (style.id || '').replace('aleatorio_', '').replace('legendario_', '')
          const nombreEstilo = t(`legendaryStyles.${cleanId}.name`, { defaultValue: style.name })
          const subtituloEstilo = t(`legendaryStyles.${cleanId}.subtitle`, { defaultValue: style.subtitle || style.descripcion || '' })

          if (compact) {
            return (
              <button
                key={style.id}
                type="button"
                disabled={bloqueado}
                title={`${nombreEstilo} — ${subtituloEstilo}`}
                onClick={() => !bloqueado && onSeleccionar && onSeleccionar(style.id)}
                style={getCardStyle(seleccionado)}
                className={`relative rounded-xl p-3 transition-all select-none flex items-center gap-3 text-left ${
                  bloqueado
                    ? seleccionado
                      ? 'cursor-default'
                      : 'opacity-40 cursor-not-allowed'
                    : 'cursor-pointer hover:brightness-95 hover:shadow-sm'
                }`}
              >
                <img
                  src={style.icon}
                  alt={nombreEstilo}
                  className="w-11 h-11 object-contain shrink-0 drop-shadow-xs"
                  loading="lazy"
                  onError={(e) => {
                    e.target.onerror = null
                    e.target.src = '/assets/legendary_styles/shonen_legendario.png'
                  }}
                />
                <div className="min-w-0 flex-1 pr-3">
                  <p className="text-xs font-bold leading-tight" style={{ color: 'var(--mep-text)' }}>
                    {nombreEstilo}
                  </p>
                  <p
                    className="text-[11px] mt-0.5 line-clamp-2 leading-snug"
                    style={{ color: 'var(--mep-text-muted)' }}
                  >
                    {subtituloEstilo}
                  </p>
                </div>
                {seleccionado && (
                  <span
                    className="absolute top-1.5 right-1.5 w-4 h-4 rounded-full flex items-center justify-center shadow-xs"
                    style={{
                      backgroundColor: 'var(--mep-accent)',
                      color: 'var(--mep-accent-text)',
                    }}
                  >
                    <Check className="w-2.5 h-2.5 stroke-[3]" />
                  </span>
                )}
              </button>
            )
          }

          return (
            <button
              key={style.id}
              type="button"
              disabled={bloqueado}
              title={`${nombreEstilo} — ${subtituloEstilo}`}
              onClick={() => !bloqueado && onSeleccionar && onSeleccionar(style.id)}
              style={getCardStyle(seleccionado)}
              className={`rounded-xl p-3 transition-all select-none flex flex-col items-center text-center justify-between min-h-[165px] ${
                bloqueado
                  ? seleccionado
                    ? 'scale-[1.02] cursor-default'
                    : 'opacity-40 cursor-not-allowed'
                  : 'hover:-translate-y-0.5 hover:shadow-md cursor-pointer'
              }`}
            >
              <div className="w-full flex flex-col items-center">
                <img
                  src={style.icon}
                  alt={nombreEstilo}
                  className="w-14 h-14 object-contain mx-auto mb-1 drop-shadow-sm"
                  loading="lazy"
                  onError={(e) => {
                    e.target.onerror = null
                    e.target.src = '/assets/legendary_styles/shonen_legendario.png'
                  }}
                />
                <p className="text-sm font-bold mt-2 line-clamp-1" style={{ color: 'var(--mep-text)' }}>
                  {nombreEstilo}
                </p>
                <p
                  className="text-xs mt-1 line-clamp-2 leading-relaxed"
                  style={{ color: 'var(--mep-text-muted)' }}
                >
                  {subtituloEstilo}
                </p>
              </div>

              {seleccionado && (
                bloqueado ? (
                  <span
                    className="mt-2 inline-flex items-center gap-1 text-[10px] font-bold px-2.5 py-1 rounded-full border shadow-sm animate-pulse"
                    style={{
                      backgroundColor: 'var(--mep-accent)',
                      borderColor: 'var(--mep-accent)',
                      color: 'var(--mep-accent-text)',
                    }}
                  >
                    🔒 {etiquetaSeleccionado || t('styleSelector.rolledLocked')}
                  </span>
                ) : (
                  <span
                    className="mt-2 inline-flex items-center gap-1 text-[10px] font-bold px-2 py-0.5 rounded-full border"
                    style={{
                      backgroundColor: 'var(--mep-accent)',
                      borderColor: 'var(--mep-accent)',
                      color: 'var(--mep-accent-text)',
                    }}
                  >
                    <Check className="w-3 h-3" />
                    {t('styleSelector.selected') || 'Seleccionado'}
                  </span>
                )
              )}
            </button>
          )
        })}
      </div>
    </div>
  )
}
