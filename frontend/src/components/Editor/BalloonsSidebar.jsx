// BalloonsSidebar.jsx
// Biblioteca completa de 6 bocadillos vectoriales editables (Canvas Studio v2)
// con vista previa SVG inline, inserción en 1 clic y Drag & Drop hacia Fabric.js.

import React, { useState, useMemo } from 'react'
import { useTranslation } from 'react-i18next'
import {
  MessageSquare,
  Zap,
  Cloud,
  VolumeX,
  FileText,
  Plus,
  Move,
  Layers,
} from 'lucide-react'
import { VECTOR_BALLOONS } from './PageTemplates'

export default function BalloonsSidebar({ onInsertarBocadillo, canvasRef }) {
  const { t } = useTranslation()
  const [categoriaActiva, setCategoriaActiva] = useState('todas')
  const [textoPersonalizado, setTextoPersonalizado] = useState('')

  const CATEGORIAS = useMemo(
    () => [
      { id: 'todas', label: t('editor.balloonsSidebar.categories.all') || 'Todos', icon: Layers },
      { id: 'speech', label: t('editor.balloonsSidebar.categories.speech') || 'Diálogo', icon: MessageSquare },
      { id: 'thought', label: t('editor.balloonsSidebar.categories.thought') || 'Pensamiento', icon: Cloud },
      { id: 'scream', label: t('editor.balloonsSidebar.categories.scream') || 'Grito', icon: Zap },
      { id: 'whisper', label: t('editor.balloonsSidebar.categories.whisper') || 'Susurro', icon: VolumeX },
      { id: 'caption', label: t('editor.balloonsSidebar.categories.caption') || 'Narración', icon: FileText },
    ],
    [t]
  )

  const presetsFiltrados = useMemo(() => {
    if (categoriaActiva === 'todas') return VECTOR_BALLOONS
    return VECTOR_BALLOONS.filter((p) => p.categoria === categoriaActiva)
  }, [categoriaActiva])

  const handleInsertar = (balloon) => {
    if (canvasRef?.current?.insertarBocadilloVectorial) {
      canvasRef.current.insertarBocadilloVectorial(balloon.id, textoPersonalizado || balloon.defaultText)
      return
    }
    if (onInsertarBocadillo) {
      onInsertarBocadillo(balloon, textoPersonalizado || balloon.defaultText)
    }
  }

  return (
    <div className="flex flex-col h-full bg-[var(--mep-surface)] text-[var(--mep-text)]">
      {/* ── Cabecera del Panel ── */}
      <div className="p-3 border-b border-[var(--mep-border)] space-y-2 flex-shrink-0">
        <div className="flex items-center gap-2">
          <MessageSquare className="w-4 h-4 text-[var(--mep-accent)]" />
          <h3 className="font-titulo text-xs font-black uppercase tracking-wider text-[var(--mep-text)]">
            {t('editor.balloonsSidebar.title') || 'Bocadillos Vectoriales'}
          </h3>
        </div>
        <p className="text-[11px] text-[var(--mep-text-muted)] leading-tight">
          Clic para insertar o arrastra al lienzo. Doble clic en el globo para editar texto.
        </p>

        <div className="pt-0.5">
          <input
            type="text"
            value={textoPersonalizado}
            onChange={(e) => setTextoPersonalizado(e.target.value)}
            placeholder={t('editor.balloonsSidebar.placeholder') || 'Texto inicial del bocadillo...'}
            className="w-full text-xs py-1.5 px-2.5 rounded-lg border border-[var(--mep-border)] bg-[var(--mep-bg)] text-[var(--mep-text)] placeholder:text-[var(--mep-text-muted)] focus:outline-none focus:ring-1 focus:ring-[var(--mep-accent)] font-titulo"
          />
        </div>

        {/* Filtros de categoría (envueltos en varias líneas para cero recorte horizontal en w-72) */}
        <div className="flex flex-wrap gap-1.5 pt-1">
          {CATEGORIAS.map((cat) => {
            const Icon = cat.icon
            const esActiva = categoriaActiva === cat.id
            return (
              <button
                key={cat.id}
                type="button"
                onClick={() => setCategoriaActiva(cat.id)}
                className={`px-2 py-1 rounded-lg text-[10px] font-titulo font-bold flex items-center gap-1 transition-all cursor-pointer ${
                  esActiva
                    ? 'bg-[var(--mep-accent)] text-[var(--mep-accent-text)] shadow-xs'
                    : 'bg-[var(--mep-bg)] border border-[var(--mep-border)] text-[var(--mep-text-muted)] hover:text-[var(--mep-text)]'
                }`}
              >
                <Icon className="w-3 h-3 shrink-0" />
                <span>{cat.label}</span>
              </button>
            )
          })}
        </div>
      </div>

      {/* ── Catálogo completo de los 7 Bocadillos Vectoriales en cuadrícula de 2 columnas ── */}
      <div className="flex-1 overflow-y-auto p-2.5 min-h-0">
        <div className="grid grid-cols-2 gap-2">
          {presetsFiltrados.map((balloon) => (
            <div
              key={balloon.id}
              draggable={true}
              onDragStart={(e) => {
                e.dataTransfer.setData(
                  'application/json',
                  JSON.stringify({
                    type: 'vector_balloon',
                    balloonType: balloon.id,
                    texto: textoPersonalizado || balloon.defaultText,
                  })
                )
                e.dataTransfer.effectAllowed = 'copy'
              }}
              onClick={() => handleInsertar(balloon)}
              className="group relative rounded-xl border border-[var(--mep-border)] bg-[var(--mep-bg)] p-2 space-y-1.5 shadow-xs hover:border-[var(--mep-accent)] transition-all duration-150 cursor-grab active:cursor-grabbing flex flex-col justify-between"
              title={`${balloon.nombre} — ${balloon.descripcion}`}
            >
              {/* Vista previa vectorial SVG inline */}
              <div className="relative aspect-[16/11] rounded-lg bg-[var(--mep-surface)] p-2 border border-[var(--mep-border)] flex items-center justify-center overflow-hidden">
                <svg
                  viewBox={balloon.viewBox}
                  className="w-full h-full drop-shadow-xs group-hover:scale-105 transition-transform duration-150"
                >
                  <path
                    d={balloon.path}
                    fill={balloon.fill}
                    stroke={balloon.stroke}
                    strokeWidth={balloon.strokeWidth * 1.5}
                    strokeDasharray={balloon.strokeDashArray ? balloon.strokeDashArray.join(' ') : undefined}
                    strokeLinejoin="round"
                  />
                </svg>
                <div className="absolute bottom-1 right-1 flex items-center gap-0.5 px-1 py-0.5 rounded bg-black/60 text-white text-[9px] font-mono opacity-0 group-hover:opacity-100 transition-opacity">
                  <Move className="w-2.5 h-2.5" />
                </div>
              </div>

              <div className="text-center px-0.5">
                <h4 className="font-titulo text-[11px] font-bold text-[var(--mep-text)] leading-snug group-hover:text-[var(--mep-accent)]">
                  {balloon.nombre}
                </h4>
              </div>

              <button
                type="button"
                onClick={(e) => {
                  e.stopPropagation()
                  handleInsertar(balloon)
                }}
                className="w-full py-1 px-2 rounded-lg bg-[var(--mep-surface)] hover:bg-[var(--mep-accent)] hover:text-[var(--mep-accent-text)] border border-[var(--mep-border)] text-[var(--mep-text)] text-[10px] font-titulo font-bold flex items-center justify-center gap-1 transition-colors cursor-pointer"
              >
                <Plus className="w-3 h-3" />
                <span>Insertar</span>
              </button>
            </div>
          ))}
        </div>
      </div>

      {/* ── Footer ── */}
      <div className="p-2.5 border-t border-[var(--mep-border)] bg-[var(--mep-bg)] text-[10px] text-[var(--mep-text-muted)] font-mono flex items-center justify-between flex-shrink-0">
        <span>{presetsFiltrados.length} vectores</span>
        <span className="font-sans text-[var(--mep-accent)] font-bold">Flip X/Y · IText editable</span>
      </div>
    </div>
  )
}
