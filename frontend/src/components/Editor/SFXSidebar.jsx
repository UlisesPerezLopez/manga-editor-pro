// SFXSidebar.jsx
// Galería ampliada de 15 Onomatopeyas categorizadas (Acción, Suspense/Terror, Clima/Entorno) + Katakana Manga.
// Todas son IText editables con doble clic, trazo grueso y color personalizable desde la barra contextual.

import React, { useState, useMemo } from 'react'
import { useTranslation } from 'react-i18next'
import { Zap, Plus } from 'lucide-react'

export const CATALOGO_SFX = [
  // ── Acción (7) ──
  {
    id: 'boom',
    texto: '¡BOOM!',
    categoria: 'accion',
    subtexto: 'Explosión masiva',
    fontFamily: 'Bangers',
    fontSize: 54,
    fill: '#EF4444',
    stroke: '#000000',
    strokeWidth: 4,
    angle: -10,
    shadowColor: 'rgba(0,0,0,0.7)',
    shadowBlur: 8,
  },
  {
    id: 'slash',
    texto: '¡SLASH!',
    categoria: 'accion',
    subtexto: 'Tajo limpio / corte de espada',
    fontFamily: 'Bangers',
    fontSize: 50,
    fill: '#38BDF8',
    stroke: '#000000',
    strokeWidth: 4,
    angle: -15,
    shadowColor: 'rgba(0,0,0,0.65)',
    shadowBlur: 8,
  },
  {
    id: 'crack',
    texto: '¡CRACK!',
    categoria: 'accion',
    subtexto: 'Fractura / ruptura seca',
    fontFamily: 'Bangers',
    fontSize: 48,
    fill: '#F97316',
    stroke: '#000000',
    strokeWidth: 4,
    angle: 8,
    shadowColor: 'rgba(0,0,0,0.65)',
    shadowBlur: 8,
  },
  {
    id: 'zas',
    texto: '¡ZAS!',
    categoria: 'accion',
    subtexto: 'Golpe seco / bofetada',
    fontFamily: 'Bangers',
    fontSize: 48,
    fill: '#F59E0B',
    stroke: '#000000',
    strokeWidth: 4,
    angle: 9,
    shadowColor: 'rgba(0,0,0,0.6)',
    shadowBlur: 6,
  },
  {
    id: 'pow',
    texto: '¡POW!',
    categoria: 'accion',
    subtexto: 'Puñetazo directo / impacto cómic',
    fontFamily: 'Bangers',
    fontSize: 52,
    fill: '#FACC15',
    stroke: '#000000',
    strokeWidth: 4,
    angle: -8,
    shadowColor: 'rgba(220,38,38,0.7)',
    shadowBlur: 8,
  },
  {
    id: 'clang',
    texto: '¡CLANG!',
    categoria: 'accion',
    subtexto: 'Choque de acero / armaduras',
    fontFamily: 'Permanent Marker',
    fontSize: 44,
    fill: '#E2E8F0',
    stroke: '#0F172A',
    strokeWidth: 4,
    angle: -12,
    shadowColor: 'rgba(56,189,248,0.6)',
    shadowBlur: 8,
  },
  {
    id: 'whoosh',
    texto: '¡WHOOSH!',
    categoria: 'accion',
    subtexto: 'Ráfaga veloz / esquiva',
    fontFamily: 'Bangers',
    fontSize: 46,
    fill: '#A855F7',
    stroke: '#000000',
    strokeWidth: 4,
    angle: -12,
    shadowColor: 'rgba(0,0,0,0.6)',
    shadowBlur: 8,
  },

  // ── Suspense / Terror (5) ──
  {
    id: 'creeek',
    texto: '¡CREEEK!',
    categoria: 'suspense',
    subtexto: 'Puerta oxidada / madera crujiendo',
    fontFamily: 'Creepster',
    fontSize: 44,
    fill: '#A3E635',
    stroke: '#000000',
    strokeWidth: 3.5,
    angle: -7,
    shadowColor: 'rgba(0,0,0,0.8)',
    shadowBlur: 10,
  },
  {
    id: 'thump',
    texto: '¡THUMP!',
    categoria: 'suspense',
    subtexto: 'Latido grave / golpe sordo',
    fontFamily: 'Oswald',
    fontSize: 46,
    fill: '#DC2626',
    stroke: '#000000',
    strokeWidth: 3.5,
    angle: 4,
    shadowColor: 'rgba(0,0,0,0.75)',
    shadowBlur: 8,
  },
  {
    id: 'shhh',
    texto: '¡SHHH...!',
    categoria: 'suspense',
    subtexto: 'Silencio tenso / susurro oculto',
    fontFamily: 'Permanent Marker',
    fontSize: 40,
    fill: '#CBD5E1',
    stroke: '#0F172A',
    strokeWidth: 3,
    angle: -6,
    shadowColor: 'rgba(0,0,0,0.65)',
    shadowBlur: 6,
  },
  {
    id: 'grrr',
    texto: '¡GRRR...',
    categoria: 'suspense',
    subtexto: 'Gruñido amenazante / bestia',
    fontFamily: 'Creepster',
    fontSize: 46,
    fill: '#991B1B',
    stroke: '#000000',
    strokeWidth: 3.5,
    angle: 6,
    shadowColor: 'rgba(0,0,0,0.85)',
    shadowBlur: 9,
  },
  {
    id: 'drip',
    texto: '¡DRIP!',
    categoria: 'suspense',
    subtexto: 'Goteo eco en cueva o mazmorra',
    fontFamily: 'Kalam',
    fontSize: 40,
    fill: '#60A5FA',
    stroke: '#0F172A',
    strokeWidth: 3,
    angle: -4,
    shadowColor: 'rgba(15,23,42,0.7)',
    shadowBlur: 6,
  },

  // ── Clima / Entorno (3) ──
  {
    id: 'kraaak',
    texto: '¡KRAAAK!',
    categoria: 'clima',
    subtexto: 'Trueno / relámpago partiéndose',
    fontFamily: 'Bangers',
    fontSize: 50,
    fill: '#FDE047',
    stroke: '#0F172A',
    strokeWidth: 4,
    angle: -14,
    shadowColor: 'rgba(234,179,8,0.65)',
    shadowBlur: 10,
  },
  {
    id: 'splash',
    texto: '¡SPLASH!',
    categoria: 'clima',
    subtexto: 'Ola rompiendo / salpicadura fuerte',
    fontFamily: 'Bangers',
    fontSize: 46,
    fill: '#0EA5E9',
    stroke: '#FFFFFF',
    strokeWidth: 3.5,
    angle: -8,
    shadowColor: 'rgba(2,132,199,0.65)',
    shadowBlur: 8,
  },
  {
    id: 'fwoosh',
    texto: '¡FWOOSH!',
    categoria: 'clima',
    subtexto: 'Llamarada / vendaval súbito',
    fontFamily: 'Bangers',
    fontSize: 48,
    fill: '#FB923C',
    stroke: '#7C2D12',
    strokeWidth: 4,
    angle: 10,
    shadowColor: 'rgba(234,88,12,0.75)',
    shadowBlur: 10,
  },

  // ── Manga Katakana (extras clásicos) ──
  {
    id: 'don',
    texto: 'ドン!',
    categoria: 'manga',
    subtexto: 'DON! (Impacto clásico shonen)',
    fontFamily: 'Bangers',
    fontSize: 54,
    fill: '#FFFFFF',
    stroke: '#000000',
    strokeWidth: 4,
    angle: -5,
    shadowColor: 'rgba(0,0,0,0.8)',
    shadowBlur: 8,
  },
  {
    id: 'gogo',
    texto: 'ゴゴゴ',
    categoria: 'manga',
    subtexto: 'GOGOGO (Tensión / aura amenazante)',
    fontFamily: 'Bangers',
    fontSize: 44,
    fill: '#9333EA',
    stroke: '#000000',
    strokeWidth: 3.5,
    angle: -8,
    shadowColor: 'rgba(147,51,234,0.6)',
    shadowBlur: 8,
  },
  {
    id: 'dokaan',
    texto: 'ドカーン',
    categoria: 'manga',
    subtexto: 'DOKAAN (Gran explosión manga)',
    fontFamily: 'Bangers',
    fontSize: 52,
    fill: '#EF4444',
    stroke: '#FBBF24',
    strokeWidth: 3.5,
    angle: -12,
    shadowColor: 'rgba(0,0,0,0.8)',
    shadowBlur: 10,
  },
]

export default function SFXSidebar({ onInsertarSFX }) {
  const { t } = useTranslation()
  const [categoriaActiva, setCategoriaActiva] = useState('accion')

  const categorias = useMemo(
    () => [
      { id: 'accion', label: 'Acción (7)' },
      { id: 'suspense', label: 'Suspense (5)' },
      { id: 'clima', label: 'Clima (3)' },
      { id: 'manga', label: 'Manga' },
    ],
    []
  )

  const items = CATALOGO_SFX.filter((s) => s.categoria === categoriaActiva)

  return (
    <div className="flex flex-col h-full bg-[var(--mep-surface)] text-[var(--mep-text)] select-none">
      {/* Cabecera */}
      <div className="p-3 border-b border-[var(--mep-border)] flex-shrink-0">
        <h4 className="font-titulo text-xs font-black text-[var(--mep-text)] flex items-center gap-1.5 uppercase tracking-wider">
          <Zap className="w-3.5 h-3.5 text-[var(--mep-accent)]" />
          <span>{t('editor.sfxGallery.title') || 'Onomatopeyas SFX'}</span>
        </h4>
        <p className="text-[10px] text-[var(--mep-text-muted)] mt-0.5 leading-tight">
          Clic o arrastra al lienzo. Doble clic para editar texto, color y contorno.
        </p>

        {/* Pestañas de categoría envueltas sin recorte */}
        <div className="flex flex-wrap gap-1 mt-2">
          {categorias.map((cat) => {
            const activa = categoriaActiva === cat.id
            return (
              <button
                key={cat.id}
                type="button"
                onClick={() => setCategoriaActiva(cat.id)}
                className={`py-1 px-2 rounded-lg text-[10px] font-titulo font-bold transition-all cursor-pointer ${
                  activa
                    ? 'bg-[var(--mep-accent)] text-[var(--mep-accent-text)] shadow-xs'
                    : 'bg-[var(--mep-bg)] border border-[var(--mep-border)] text-[var(--mep-text-muted)] hover:text-[var(--mep-text)]'
                }`}
              >
                {cat.label}
              </button>
            )
          })}
        </div>
      </div>

      {/* Lista de Tarjetas Interactivas de SFX */}
      <div className="flex-1 overflow-y-auto p-2.5 space-y-2 min-h-0">
        {items.map((sfx) => (
          <div
            key={sfx.id}
            draggable={true}
            onDragStart={(e) => {
              e.dataTransfer.setData('application/json', JSON.stringify({ tipo: 'sfx', sfx }))
              e.dataTransfer.effectAllowed = 'copy'
            }}
            className="group p-2 rounded-xl border border-[var(--mep-border)] hover:border-[var(--mep-accent)] bg-[var(--mep-bg)] transition-all cursor-pointer space-y-1.5 shadow-xs"
            onClick={() => onInsertarSFX?.(sfx)}
          >
            <div className="h-14 rounded-lg bg-[var(--mep-surface)] border border-[var(--mep-border)] flex items-center justify-center overflow-hidden relative group-hover:scale-[1.02] transition-transform">
              <span
                style={{
                  fontFamily: sfx.fontFamily,
                  fontSize: `${Math.min(sfx.fontSize, 32)}px`,
                  color: sfx.fill,
                  WebkitTextStroke: `${Math.min(sfx.strokeWidth, 3)}px ${sfx.stroke}`,
                  paintOrder: 'stroke fill',
                  transform: `rotate(${sfx.angle}deg)`,
                  textShadow: `2px 2px 6px ${sfx.shadowColor}`,
                }}
                className="font-black tracking-wider transition-all select-none"
              >
                {sfx.texto}
              </span>
            </div>

            <div className="flex items-center justify-between gap-2 text-[11px]">
              <div className="min-w-0">
                <span className="font-titulo font-bold text-[var(--mep-text)] block truncate">
                  {sfx.texto}
                </span>
                <span className="text-[10px] text-[var(--mep-text-muted)] line-clamp-1">
                  {sfx.subtexto}
                </span>
              </div>

              <button
                type="button"
                onClick={(e) => {
                  e.stopPropagation()
                  onInsertarSFX?.(sfx)
                }}
                className="px-2 py-1 rounded-lg bg-[var(--mep-surface)] hover:bg-[var(--mep-accent)] text-[var(--mep-text)] hover:text-[var(--mep-accent-text)] border border-[var(--mep-border)] text-[10px] font-bold font-titulo flex items-center gap-1 transition-colors cursor-pointer shrink-0"
              >
                <Plus className="w-3 h-3" />
                <span>Insertar</span>
              </button>
            </div>
          </div>
        ))}
      </div>
    </div>
  )
}
