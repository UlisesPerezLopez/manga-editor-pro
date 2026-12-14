// TemplatesSidebar.jsx
// Panel lateral de Plantillas de Maquetación + 9 Marcos con Forma Vectorial (Estilo Canva).
// Cada marco es 100% compatible con inserción de imagen + clipPath exacto + borde editable.

import React, { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { LayoutTemplate, Check, Grid, Sparkles, PlusSquare, Shapes } from 'lucide-react'
import pageTemplatesData from '../../data/pageTemplates.json'
import { VECTOR_FRAME_SHAPES } from './PageTemplates'

function FrameShapePreview({ forma }) {
  if (forma.svgType === 'tira_3') {
    return (
      <svg viewBox="0 0 100 80" className="w-full h-10">
        <rect x="6" y="16" width="26" height="48" fill="#F8FAFC" stroke="#0F172A" strokeWidth="3.5" />
        <rect x="37" y="16" width="26" height="48" fill="#F8FAFC" stroke="#0F172A" strokeWidth="3.5" />
        <rect x="68" y="16" width="26" height="48" fill="#F8FAFC" stroke="#0F172A" strokeWidth="3.5" />
      </svg>
    )
  }
  return (
    <svg viewBox="0 0 100 80" className="w-full h-10">
      {forma.svgType === 'rect' && (
        <rect {...forma.svgProps} fill="#F8FAFC" stroke="#0F172A" strokeWidth="3.8" />
      )}
      {forma.svgType === 'polygon' && (
        <polygon {...forma.svgProps} fill="#F8FAFC" stroke="#0F172A" strokeWidth="3.8" strokeLinejoin="round" />
      )}
      {forma.svgType === 'circle' && (
        <circle {...forma.svgProps} fill="#F8FAFC" stroke="#0F172A" strokeWidth="3.8" />
      )}
      {forma.svgType === 'ellipse' && (
        <ellipse {...forma.svgProps} fill="#F8FAFC" stroke="#0F172A" strokeWidth="3.8" />
      )}
    </svg>
  )
}

export default function TemplatesSidebar({ canvasRef, onAplicarPlantilla, plantillaActivaId, pageDims }) {
  const { t } = useTranslation()
  const [seleccionada, setSeleccionada] = useState(plantillaActivaId || 'grid_4_regular')

  const plantillas = Object.values(pageTemplatesData || {})

  const handleSeleccionarPlantilla = (plantilla) => {
    setSeleccionada(plantilla.id)

    if (onAplicarPlantilla) {
      onAplicarPlantilla(plantilla)
      return
    }

    if (canvasRef?.current?.aplicarPlantillaDesdeJson) {
      canvasRef.current.aplicarPlantillaDesdeJson(plantilla)
    }
  }

  const getNombrePlantilla = (p) => {
    switch (p.id) {
      case 'grid_1_splash': return t('editor.templatesSidebar.splash')
      case 'grid_3_horizontal': return t('editor.templatesSidebar.twoHorizontal')
      case 'grid_4_regular': return t('editor.templatesSidebar.classicGrid')
      case 'grid_5_action': return t('editor.templatesSidebar.actionFive')
      default: return p.nombre
    }
  }

  return (
    <div className="flex flex-col h-full bg-[var(--mep-surface)] text-[var(--mep-text)]">
      {/* ── Cabecera del Panel ── */}
      <div className="p-3 border-b border-[var(--mep-border)] space-y-2 flex-shrink-0">
        <div className="flex items-center gap-2">
          <LayoutTemplate className="w-4 h-4 text-[var(--mep-accent)]" />
          <h3 className="font-titulo text-xs font-black uppercase tracking-wider text-[var(--mep-text)]">
            {t('editor.templatesSidebar.title') || 'Plantillas y Marcos'}
          </h3>
        </div>
        <button
          type="button"
          onClick={() => canvasRef?.current?.anadirMarcoConForma?.('rectangulo')}
          className="w-full py-2 px-3 rounded-xl bg-[var(--mep-accent)] hover:opacity-90 text-[var(--mep-accent-text)] font-titulo font-black text-xs flex items-center justify-center gap-1.5 shadow-sm transition-opacity cursor-pointer"
        >
          <PlusSquare className="w-4 h-4" />
          <span>{t('editor.templatesSidebar.addFreeFrame')}</span>
        </button>
      </div>

      {/* ── Contenido desplazable: 9 Marcos con Forma + Retículas de Página ── */}
      <div className="flex-1 overflow-y-auto p-3 space-y-4">
        {/* Subsección: Marcos con Forma (Estilo Canva) */}
        <div className="space-y-2">
          <div className="flex items-center justify-between">
            <span className="text-[11px] font-titulo font-black uppercase tracking-wider text-[var(--mep-accent)] flex items-center gap-1.5">
              <Shapes className="w-3.5 h-3.5" />
              {t('editor.templatesSidebar.shapeFramesTitle')}
            </span>
            <span className="text-[10px] font-mono text-[var(--mep-text-muted)]">{t('editor.templatesSidebar.shapesCount', { count: VECTOR_FRAME_SHAPES.length })}</span>
          </div>

          <div className="grid grid-cols-3 gap-1.5">
            {VECTOR_FRAME_SHAPES.map((forma) => (
              <button
                key={forma.id}
                type="button"
                onClick={() => canvasRef?.current?.anadirMarcoConForma?.(forma.id)}
                title={`${forma.nombre} — ${forma.descripcion}`}
                className="group rounded-xl border border-[var(--mep-border)] hover:border-[var(--mep-accent)] bg-[var(--mep-bg)] p-1.5 flex flex-col items-center justify-center gap-1 transition-all cursor-pointer shadow-xs"
              >
                <div className="w-full rounded-lg bg-[var(--mep-surface)] border border-[var(--mep-border)] p-1 group-hover:scale-105 transition-transform">
                  <FrameShapePreview forma={forma} />
                </div>
                <span className="text-[9px] font-titulo font-bold text-[var(--mep-text)] group-hover:text-[var(--mep-accent)] leading-tight text-center truncate w-full">
                  {forma.nombre}
                </span>
              </button>
            ))}
          </div>
        </div>

        {/* Separador */}
        <div className="border-t border-[var(--mep-border)] pt-3 space-y-2.5">
          <div className="flex items-center justify-between">
            <span className="text-[11px] font-titulo font-black uppercase tracking-wider text-[var(--mep-text-muted)]">
              {t('editor.templatesSidebar.pageTemplatesTitle')}
            </span>
            <span className="text-[10px] font-mono text-[var(--mep-text-muted)]">{t('editor.templatesSidebar.gridsCount', { count: plantillas.length })}</span>
          </div>

          {plantillas.length === 0 ? (
            <div className="p-4 text-center rounded-xl border border-dashed border-[var(--mep-border)] text-[var(--mep-text-muted)] text-xs">
              {t('editor.templatesSidebar.noTemplates')}
            </div>
          ) : (
            plantillas.map((p) => {
              const esActiva = seleccionada === p.id
              const numVinetas = p.vinetas?.length || 0

              return (
                <div
                  key={p.id}
                  onClick={() => handleSeleccionarPlantilla(p)}
                  className={`group relative rounded-xl border p-2.5 space-y-2 cursor-pointer transition-all duration-200 ${
                    esActiva
                      ? 'border-[var(--mep-accent)] bg-[var(--mep-bg)] shadow-sm ring-1 ring-[var(--mep-accent)]'
                      : 'border-[var(--mep-border)] bg-[var(--mep-bg)] hover:border-[var(--mep-accent)]'
                  }`}
                >
                  <div className="flex items-center justify-between">
                    <span className="font-titulo text-xs font-bold text-[var(--mep-text)] group-hover:text-[var(--mep-accent)] transition-colors truncate">
                      {getNombrePlantilla(p)}
                    </span>
                    <span className="px-1.5 py-0.5 rounded text-[10px] font-mono font-bold bg-[var(--mep-surface)] border border-[var(--mep-border)] text-[var(--mep-text-muted)]">
                      {numVinetas} {t('editor.tabs.panels') || 'viñetas'}
                    </span>
                  </div>

                  {/* Vista previa de hoja de cómic (blanco editorial justificado) */}
                  <div className="relative w-full aspect-[595/842] max-h-36 bg-white rounded-lg border border-[var(--mep-border)] overflow-hidden shadow-xs">
                    {p.vinetas?.map((vin) => (
                      <div
                        key={vin.id}
                        className="absolute border-[2.5px] border-black bg-slate-50/80 transition-colors flex items-center justify-center shadow-xs"
                        style={{
                          left: `${vin.x * 100}%`,
                          top: `${vin.y * 100}%`,
                          width: `${vin.w * 100}%`,
                          height: `${vin.h * 100}%`,
                        }}
                        title={`Marco ${vin.id}`}
                      >
                        <span className="text-[10px] font-mono font-black text-slate-700 uppercase">
                          {vin.id}
                        </span>
                      </div>
                    ))}
                  </div>

                  <div className="flex items-center justify-end pt-0.5">
                    <button
                      type="button"
                      onClick={(e) => {
                        e.stopPropagation()
                        handleSeleccionarPlantilla(p)
                      }}
                      className={`text-[11px] font-titulo font-bold px-2.5 py-1 rounded-lg transition-colors flex items-center gap-1 cursor-pointer ${
                        esActiva
                          ? 'bg-[var(--mep-accent)] text-[var(--mep-accent-text)] shadow-xs'
                          : 'bg-[var(--mep-surface)] border border-[var(--mep-border)] text-[var(--mep-text)] hover:bg-[var(--mep-accent)] hover:text-[var(--mep-accent-text)]'
                      }`}
                    >
                      {esActiva ? (
                        <>
                          <Check className="w-3 h-3" />
                          <span>{t('common.active') || 'Activa'}</span>
                        </>
                      ) : (
                        <>
                          <Grid className="w-3 h-3" />
                          <span>{t('editor.templatesSidebar.applyToCanvas') || 'Aplicar al Lienzo'}</span>
                        </>
                      )}
                    </button>
                  </div>
                </div>
              )
            })
          )}
        </div>
      </div>

      {/* ── Footer Informativo ── */}
      <div className="p-2.5 border-t border-[var(--mep-border)] bg-[var(--mep-bg)] text-[11px] text-[var(--mep-text-muted)] font-titulo flex items-center justify-between flex-shrink-0">
        <span className="flex items-center gap-1">
          <Sparkles className="w-3 h-3 text-[var(--mep-accent)]" />
          clipPath vectorial
        </span>
        <span className="text-[10px] font-mono">
          {pageDims?.width || 794} × {pageDims?.height || 1123} px
        </span>
      </div>
    </div>
  )
}
