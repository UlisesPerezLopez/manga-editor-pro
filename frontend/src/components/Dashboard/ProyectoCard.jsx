// ProyectoCard.jsx
// Tarjeta editorial tipo tomo vertical (aspect-[3/4]) + modo fila compacta para la Estantería de Cómics del Dashboard.

import { useRef, useState, useEffect } from 'react'
import { useTranslation } from 'react-i18next'
import {
  ImagePlus,
  BookOpen,
  Trash2,
  ImageIcon,
  Users,
  Layers,
  FileText,
  Sparkles,
  BarChart3,
  ChevronDown,
  ChevronUp,
  FolderOpen,
} from 'lucide-react'
import { obtenerUrlImagen } from '../../services/api'
import useProjectStore from '../../store/projectStore'
import { LEGENDARY_STYLES } from '../../data/stylePresets'

const COLORES_MODO = {
  propio:     'from-purple-950 via-indigo-950 to-slate-950',
  legendario: 'from-blue-950 via-indigo-950 to-slate-950',
  aleatorio:  'from-emerald-950 via-teal-950 to-slate-950',
}

function resolverNombreEstilo(proyecto) {
  const raw = proyecto?.estilo_visual || proyecto?.estilo_legendario
  if (!raw) return null
  const clean = String(raw).replace(/^aleatorio_/, '').replace(/^legendario_/, '')
  const preset = LEGENDARY_STYLES.find((s) => s.id === clean)
  const nombresPersonalizados = {
    raices_de_ceniza: 'Raíces de Ceniza',
    propio: 'Estilo Propio',
  }
  const nombre = preset?.name || nombresPersonalizados[clean] || clean.replace(/_/g, ' ')
  const capitalize = !preset && !nombresPersonalizados[clean]
  return { nombre, capitalize }
}

export default function ProyectoCard({
  proyecto,
  stats,
  onAbrir,
  onEliminar,
  onLeer,
  onPortadaActualizada,
  vista = 'grid',
}) {
  const { t, i18n } = useTranslation()
  const { actualizarPortada } = useProjectStore()
  const fileInputRef = useRef(null)
  const [subiendoPortada, setSubiendoPortada] = useState(false)
  const [portadaLocal, setPortadaLocal] = useState(proyecto?.portada_url || stats?.portada_url || null)
  const [statsAbierto, setStatsAbierto] = useState(false)

  useEffect(() => {
    setPortadaLocal(proyecto?.portada_url || stats?.portada_url || null)
  }, [proyecto?.portada_url, stats?.portada_url])

  const modo = proyecto.modo_creacion || 'propio'
  const gradiente = COLORES_MODO[modo] || COLORES_MODO.propio
  const estiloInfo = resolverNombreEstilo(proyecto)
  const formatoLabel = proyecto.formato_lectura === 'manga' ? 'Manga' : 'Occidental'

  const formatearFecha = (fechaStr) => {
    if (!fechaStr) return '—'
    try {
      return new Date(fechaStr).toLocaleDateString(i18n.language || 'es', {
        day: '2-digit',
        month: 'short',
        year: '2-digit',
      })
    } catch {
      return String(fechaStr).split('T')[0]
    }
  }

  const handleSubirPortada = (e) => {
    e.stopPropagation()
    const file = e.target.files?.[0]
    if (!file) return
    if (file.size > 5 * 1024 * 1024) {
      alert('La portada no debe superar los 5MB')
      return
    }
    const reader = new FileReader()
    reader.onload = async (ev) => {
      const base64 = ev.target?.result
      if (base64) {
        setSubiendoPortada(true)
        setPortadaLocal(base64)
        try {
          await actualizarPortada(proyecto.id, base64)
          onPortadaActualizada?.(proyecto.id, base64)
        } catch (err) {
          console.warn('Error al guardar portada:', err)
        } finally {
          setSubiendoPortada(false)
        }
      }
    }
    reader.readAsDataURL(file)
  }

  // ── MODO VISTA LISTA COMPACTA ─────────────────────────────────────────────
  if (vista === 'list') {
    return (
      <div
        onClick={() => onAbrir(proyecto.id)}
        className="bg-rdc-secondary/95 border border-rdc-border hover:border-rdc-accent rounded-xl px-3 py-2 flex items-center gap-3 cursor-pointer transition-all group shadow-xs"
      >
        {/* Miniatura 3:4 (w-10 h-14) */}
        <div className={`w-10 h-14 rounded-lg overflow-hidden bg-gradient-to-br ${gradiente} shrink-0 border border-white/10 flex items-center justify-center`}>
          {portadaLocal ? (
            <img
              src={obtenerUrlImagen(portadaLocal)}
              alt={proyecto.nombre}
              className="w-full h-full object-cover object-top"
              onError={(e) => {
                e.target.style.display = 'none'
              }}
            />
          ) : (
            <ImageIcon className="w-4 h-4 text-white/35" />
          )}
        </div>

        {/* Título + Badges */}
        <div className="min-w-0 flex-1">
          <div className="flex items-center gap-1.5">
            <h3 className="font-titulo font-bold text-sm text-rdc-text group-hover:text-rdc-accent truncate transition-colors" title={proyecto.nombre}>
              {proyecto.nombre}
            </h3>
            <span className="text-[10px] px-1.5 py-0.5 rounded-full bg-rdc-card border border-rdc-border text-rdc-muted font-titulo shrink-0">
              {formatoLabel}
            </span>
            {estiloInfo && (
              <span
                className={`text-[10px] px-1.5 py-0.5 rounded-full bg-[var(--mep-ai-bg)] text-[var(--mep-ai-text)] border border-[var(--mep-ai-border)] font-titulo font-semibold truncate max-w-[115px] hidden xl:inline ${
                  estiloInfo.capitalize ? 'capitalize' : ''
                }`}
                title={estiloInfo.nombre}
              >
                {estiloInfo.nombre}
              </span>
            )}
          </div>
          <p className="text-[11px] text-rdc-muted mt-0.5 font-titulo">{formatearFecha(proyecto.created_at)}</p>
        </div>

        {/* Contadores en línea */}
        <div className="hidden sm:flex items-center gap-2 text-[11px] text-rdc-muted font-mono shrink-0">
          <span className="flex items-center gap-0.5" title="Personajes">
            <Users className="w-3.5 h-3.5 text-rdc-accent" /> {stats?.num_personajes ?? 0}
          </span>
          <span className="flex items-center gap-0.5" title="Capítulos">
            <Layers className="w-3.5 h-3.5 text-rdc-accent" /> {stats?.num_capitulos ?? 0}
          </span>
          <span className="flex items-center gap-0.5" title="Páginas">
            <FileText className="w-3.5 h-3.5 text-rdc-accent" /> {stats?.num_paginas ?? 0}
          </span>
          <span className="flex items-center gap-0.5" title="Imágenes IA">
            <Sparkles className="w-3.5 h-3.5 text-rdc-accent" /> {stats?.num_imagenes_generadas ?? 0}
          </span>
        </div>

        {/* Botones rápidos Abrir / Leer / Borrar */}
        <div className="flex items-center gap-1.5 shrink-0">
          <button
            type="button"
            onClick={(e) => {
              e.stopPropagation()
              onAbrir(proyecto.id)
            }}
            className="h-7 px-2.5 rounded-lg bg-rdc-accent hover:bg-rdc-accent-hover text-white text-xs font-titulo font-bold flex items-center gap-1 cursor-pointer transition-colors"
          >
            <FolderOpen className="w-3.5 h-3.5" />
            <span className="hidden sm:inline">Abrir</span>
          </button>
          <button
            type="button"
            onClick={(e) => {
              e.stopPropagation()
              onLeer(proyecto)
            }}
            className="h-7 px-2.5 rounded-lg bg-rdc-card hover:bg-rdc-primary border border-rdc-border text-rdc-accent text-xs font-titulo font-bold flex items-center gap-1 cursor-pointer transition-colors"
            title={t('reader.readProject') || 'Leer cómic'}
          >
            <BookOpen className="w-3.5 h-3.5" />
            <span className="hidden sm:inline">Leer</span>
          </button>
          <button
            type="button"
            onClick={(e) => {
              e.stopPropagation()
              onEliminar(proyecto)
            }}
            className="h-7 w-7 rounded-lg text-rdc-muted hover:text-red-400 hover:bg-red-500/10 flex items-center justify-center cursor-pointer transition-colors"
            title="Borrar proyecto"
          >
            <Trash2 className="w-3.5 h-3.5" />
          </button>
        </div>
      </div>
    )
  }

  // ── MODO ESTANTERÍA DE CÓMICS (TOMO VERTICAL 3:4 LIMPIO) ──────────────────
  return (
    <div
      onClick={() => onAbrir(proyecto.id)}
      className="bg-rdc-secondary border border-rdc-border hover:border-rdc-accent rounded-2xl overflow-hidden cursor-pointer transition-all duration-300 group flex flex-col shadow-md hover:shadow-xl hover:-translate-y-0.5 relative"
    >
      {/* ── Miniportada 3:4 100% limpia sin píldoras encima (object-cover object-top) ── */}
      <div className={`relative w-full aspect-[3/4] bg-gradient-to-br ${gradiente} overflow-hidden`}>
        {portadaLocal ? (
          <img
            src={obtenerUrlImagen(portadaLocal)}
            alt={proyecto.nombre}
            className="w-full h-full object-cover object-top group-hover:scale-[1.03] transition-transform duration-500"
            onError={(e) => {
              e.target.style.display = 'none'
            }}
          />
        ) : (
          <div className="w-full h-full flex flex-col items-center justify-center text-center p-4 bg-[radial-gradient(circle_at_top,_rgba(255,255,255,0.08),_transparent_70%)]">
            <div className="w-12 h-12 rounded-2xl border border-white/15 bg-white/5 flex items-center justify-center mb-3">
              <ImageIcon className="w-6 h-6 text-white/40 group-hover:text-white/70 transition-colors" />
            </div>
            <p className="font-titulo font-black text-sm text-white/90 leading-snug line-clamp-3 px-1">
              {proyecto.nombre}
            </p>
            {estiloInfo && (
              <span className="mt-2 text-[10px] text-white/55 font-titulo">{estiloInfo.nombre}</span>
            )}
          </div>
        )}

        {/* Subida rápida de portada (solo visible al pasar el ratón sobre la tarjeta) */}
        <div className="absolute top-2 right-2 z-10 opacity-0 group-hover:opacity-100 transition-opacity">
          <input
            ref={fileInputRef}
            type="file"
            accept="image/png, image/jpeg, image/webp"
            onClick={(e) => e.stopPropagation()}
            onChange={handleSubirPortada}
            className="hidden"
          />
          <button
            type="button"
            onClick={(e) => {
              e.stopPropagation()
              e.preventDefault()
              fileInputRef.current?.click()
            }}
            disabled={subiendoPortada}
            className="p-1.5 rounded-lg bg-black/65 hover:bg-rdc-accent text-white backdrop-blur-md transition-colors cursor-pointer border border-white/20 shadow-sm"
            title={t('cover.upload') || 'Subir portada'}
          >
            <ImagePlus className="w-3.5 h-3.5" />
          </button>
        </div>
      </div>

      {/* ── Pie limpio debajo de la cubierta: título 2 líneas completo + fecha + acciones ── */}
      <div className="p-2 flex flex-col gap-1 bg-rdc-secondary">
        <h3
          className="font-titulo text-[11px] font-bold leading-snug line-clamp-2 min-h-[28px] text-rdc-text group-hover:text-rdc-accent transition-colors"
          title={proyecto.nombre}
        >
          {proyecto.nombre}
        </h3>
        <span className="text-[10px] text-rdc-muted opacity-60 font-titulo leading-none mb-1.5">
          {formatearFecha(proyecto.created_at)}
        </span>

        {/* Fila de acciones compacta (h-7 text-[11px]): Leer | 📊 ▾ | Borrar */}
        <div className="flex items-center justify-between gap-1 pt-1 border-t border-rdc-border/80">
          <button
            type="button"
            onClick={(e) => {
              e.stopPropagation()
              onLeer(proyecto)
            }}
            className="h-7 px-2 rounded-lg bg-rdc-card hover:bg-rdc-accent text-rdc-accent hover:text-white border border-rdc-border text-[11px] font-titulo font-bold flex items-center gap-1 cursor-pointer transition-colors"
            title={t('reader.readProject') || 'Leer cómic'}
          >
            <BookOpen className="w-3 h-3" />
            <span>Leer</span>
          </button>

          <div className="flex items-center gap-1">
            <button
              type="button"
              onClick={(e) => {
                e.stopPropagation()
                setStatsAbierto((v) => !v)
              }}
              className={`h-7 px-1.5 rounded-lg border text-[11px] font-titulo font-bold flex items-center gap-0.5 cursor-pointer transition-colors ${
                statsAbierto
                  ? 'bg-[#F6EFE2] border-[#E2D0B4] text-[#9E6B3B] dark:bg-amber-500/15 dark:border-amber-500/50 dark:text-amber-400'
                  : 'bg-rdc-card border-rdc-border text-rdc-muted hover:text-rdc-text'
              }`}
              title="Ver información y estadísticas del proyecto"
            >
              <BarChart3 className="w-3 h-3" />
              {statsAbierto ? <ChevronUp className="w-3 h-3" /> : <ChevronDown className="w-3 h-3" />}
            </button>

            <button
              type="button"
              onClick={(e) => {
                e.stopPropagation()
                onEliminar(proyecto)
              }}
              className="h-7 w-7 rounded-lg text-rdc-muted hover:text-red-400 hover:bg-red-500/10 flex items-center justify-center cursor-pointer transition-colors"
              title="Borrar proyecto"
            >
              <Trash2 className="w-3 h-3" />
            </button>
          </div>
        </div>

        {/* Panel desplegable informativo en 1 sola columna (sin etiquetas cortadas) */}
        {statsAbierto && (
          <div
            onClick={(e) => e.stopPropagation()}
            className="flex flex-col gap-1.5 pt-2 mt-1 border-t border-rdc-border/70"
          >
            {/* Cabecera del desplegable: Formato + Estilo Visual */}
            <div className="flex flex-wrap gap-1 pb-1.5 border-b border-rdc-border/60">
              <span className="text-[10px] px-2 py-0.5 rounded-full bg-rdc-card border border-rdc-border text-rdc-muted font-titulo font-semibold">
                {formatoLabel}
              </span>
              {estiloInfo && (
                <span
                  className={`text-[10px] px-2 py-0.5 rounded-full bg-[var(--mep-ai-bg)] text-[var(--mep-ai-text)] border border-[var(--mep-ai-border)] font-titulo font-semibold ${
                    estiloInfo.capitalize ? 'capitalize' : ''
                  }`}
                  title={estiloInfo.nombre}
                >
                  {estiloInfo.nombre}
                </span>
              )}
            </div>

            {/* 4 filas limpias en 1 sola columna */}
            {[
              { label: 'Personajes', val: stats?.num_personajes ?? 0, icon: Users },
              { label: 'Capítulos', val: stats?.num_capitulos ?? 0, icon: Layers },
              { label: 'Páginas', val: stats?.num_paginas ?? 0, icon: FileText },
              { label: 'Imágenes IA', val: stats?.num_imagenes_generadas ?? 0, icon: Sparkles },
            ].map(({ label, val, icon: Icon }) => (
              <div
                key={label}
                className="flex items-center justify-between px-2 py-1 rounded-lg bg-rdc-card border border-rdc-border/60 text-[11px]"
              >
                <span className="flex items-center gap-1.5 text-rdc-muted font-titulo">
                  <Icon className="w-3.5 h-3.5 text-rdc-accent shrink-0" />
                  <span>{label}</span>
                </span>
                <span className="font-mono font-bold text-rdc-text">{val}</span>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  )
}
