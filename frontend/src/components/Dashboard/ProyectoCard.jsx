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
  Pencil,
  Check,
  X,
} from 'lucide-react'
import { obtenerUrlImagen } from '../../services/api'
import useProjectStore from '../../store/projectStore'
import { LEGENDARY_STYLES } from '../../data/stylePresets'

const COLORES_MODO = {
  propio:     'from-purple-950 via-indigo-950 to-slate-950',
  legendario: 'from-blue-950 via-indigo-950 to-slate-950',
  aleatorio:  'from-emerald-950 via-teal-950 to-slate-950',
}

function resolverNombreEstilo(proyecto, t) {
  const raw = proyecto?.estilo_visual || proyecto?.estilo_legendario
  if (!raw) return null
  const clean = String(raw).replace(/^aleatorio_/, '').replace(/^legendario_/, '')
  const preset = LEGENDARY_STYLES.find((s) => s.id === clean)
  if (preset) {
    return {
      nombre: t(`legendaryStyles.${clean}.name`, { defaultValue: preset.name }),
      capitalize: false,
    }
  }
  const nombresPersonalizados = {
    raices_de_ceniza: 'Raíces de Ceniza',
    propio: t('dashboard.card.customStyle'),
  }
  const nombre = nombresPersonalizados[clean] || clean.replace(/_/g, ' ')
  const capitalize = !nombresPersonalizados[clean]
  return { nombre, capitalize }
}

export default function ProyectoCard({
  proyecto,
  stats,
  onAbrir,
  onEliminar,
  onLeer,
  onPortadaActualizada,
  onRenombrar,
  vista = 'grid',
}) {
  const { t, i18n } = useTranslation()
  const { actualizarPortada, renombrarProyecto } = useProjectStore()
  const fileInputRef = useRef(null)
  const [subiendoPortada, setSubiendoPortada] = useState(false)
  const [portadaLocal, setPortadaLocal] = useState(proyecto?.portada_url || stats?.portada_url || null)
  const [statsAbierto, setStatsAbierto] = useState(false)
  const [editandoNombre, setEditandoNombre] = useState(false)
  const [nombreBorrador, setNombreBorrador] = useState(proyecto?.nombre || '')
  const [guardandoNombre, setGuardandoNombre] = useState(false)
  const [errorNombre, setErrorNombre] = useState(null)

  const iniciarEdicionNombre = (e) => {
    e.stopPropagation()
    setNombreBorrador(String(proyecto?.nombre || '').trim())
    setErrorNombre(null)
    setEditandoNombre(true)
  }

  const cancelarEdicionNombre = (e) => {
    if (e) e.stopPropagation()
    setEditandoNombre(false)
    setErrorNombre(null)
  }

  const confirmarRenombrar = async (e) => {
    if (e) e.stopPropagation()
    const limpio = String(nombreBorrador || '').trim()
    if (!limpio) {
      setErrorNombre(t('dashboard.card.emptyTitleError'))
      return
    }
    if (limpio.length > 120) {
      setErrorNombre(t('dashboard.card.maxTitleError'))
      return
    }
    if (limpio === String(proyecto?.nombre || '').trim()) {
      setEditandoNombre(false)
      setErrorNombre(null)
      return
    }
    setGuardandoNombre(true)
    setErrorNombre(null)
    const res = onRenombrar
      ? await onRenombrar(proyecto.id, limpio)
      : await renombrarProyecto(proyecto.id, limpio)
    setGuardandoNombre(false)
    if (res?.exito) {
      setEditandoNombre(false)
    } else {
      setErrorNombre(res?.error || t('dashboard.card.renameError'))
    }
  }

  useEffect(() => {
    setPortadaLocal(proyecto?.portada_url || stats?.portada_url || null)
  }, [proyecto?.portada_url, stats?.portada_url])

  const modo = proyecto.modo_creacion || 'propio'
  const gradiente = COLORES_MODO[modo] || COLORES_MODO.propio
  const estiloInfo = resolverNombreEstilo(proyecto, t)
  const formatoLabel = proyecto.formato_lectura === 'manga' ? t('styleSelector.manga') : t('dashboard.card.westernFormat')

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
      alert(t('dashboard.card.coverMaxSizeError'))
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
          {editandoNombre ? (
            <div className="flex flex-col gap-0.5" onClick={(e) => e.stopPropagation()}>
              <div className="flex items-center gap-1">
                <input
                  type="text"
                  value={nombreBorrador}
                  onChange={(e) => {
                    setNombreBorrador(e.target.value)
                    if (errorNombre) setErrorNombre(null)
                  }}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter') {
                      e.preventDefault()
                      confirmarRenombrar(e)
                    } else if (e.key === 'Escape') {
                      e.preventDefault()
                      cancelarEdicionNombre(e)
                    }
                  }}
                  maxLength={120}
                  disabled={guardandoNombre}
                  autoFocus
                  aria-label={t('dashboard.card.editTitleAria')}
                  className="h-6 min-w-0 flex-1 max-w-[240px] px-2 rounded-md text-xs font-titulo font-bold bg-[var(--mep-surface)] text-[var(--mep-text)] border border-[var(--mep-accent)] focus:outline-none focus:ring-1 focus:ring-[var(--mep-accent)]"
                />
                <button
                  type="button"
                  onClick={confirmarRenombrar}
                  disabled={guardandoNombre}
                  title={t('dashboard.card.saveTitleTooltip')}
                  className="h-6 w-6 rounded-md bg-[var(--mep-accent)] hover:bg-[var(--mep-accent-hover)] text-[var(--mep-accent-text)] flex items-center justify-center cursor-pointer shrink-0 disabled:opacity-50"
                >
                  <Check className="w-3 h-3" />
                </button>
                <button
                  type="button"
                  onClick={cancelarEdicionNombre}
                  disabled={guardandoNombre}
                  title={t('common.cancel')}
                  className="h-6 w-6 rounded-md bg-[var(--mep-surface-alt)] hover:bg-[var(--mep-surface)] border border-[var(--mep-border)] text-[var(--mep-text-muted)] hover:text-[var(--mep-text)] flex items-center justify-center cursor-pointer shrink-0 disabled:opacity-50"
                >
                  <X className="w-3 h-3" />
                </button>
              </div>
              {errorNombre && <span className="text-[10px] text-red-500 font-titulo">{errorNombre}</span>}
            </div>
          ) : (
            <div className="flex items-center gap-1.5">
              <h3 className="font-titulo font-bold text-sm text-[var(--mep-text)] group-hover:text-[var(--mep-accent)] truncate transition-colors" title={proyecto.nombre}>
                {proyecto.nombre}
              </h3>
              <button
                type="button"
                onClick={iniciarEdicionNombre}
                title={t('dashboard.card.editTitleTooltip')}
                aria-label={t('dashboard.card.editTitleTooltip')}
                className="p-1 rounded-md text-[var(--mep-text-muted)] hover:text-[var(--mep-accent)] hover:bg-[var(--mep-surface-alt)] opacity-75 hover:opacity-100 transition-colors cursor-pointer shrink-0"
              >
                <Pencil className="w-3 h-3" />
              </button>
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
          )}
          <p className="text-[11px] text-rdc-muted mt-0.5 font-titulo">{formatearFecha(proyecto.created_at)}</p>
        </div>

        {/* Contadores en línea */}
        <div className="hidden sm:flex items-center gap-2 text-[11px] text-rdc-muted font-mono shrink-0">
          <span className="flex items-center gap-0.5" title={t('dashboard.characters')}>
            <Users className="w-3.5 h-3.5 text-rdc-accent" /> {stats?.num_personajes ?? 0}
          </span>
          <span className="flex items-center gap-0.5" title={t('dashboard.chapters')}>
            <Layers className="w-3.5 h-3.5 text-rdc-accent" /> {stats?.num_capitulos ?? 0}
          </span>
          <span className="flex items-center gap-0.5" title={t('dashboard.card.pagesLabel')}>
            <FileText className="w-3.5 h-3.5 text-rdc-accent" /> {stats?.num_paginas ?? 0}
          </span>
          <span className="flex items-center gap-0.5" title={t('dashboard.aiImages')}>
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
            <span className="hidden sm:inline">{t('dashboard.card.openBtn')}</span>
          </button>
          <button
            type="button"
            onClick={(e) => {
              e.stopPropagation()
              onLeer(proyecto)
            }}
            className="h-7 px-2.5 rounded-lg bg-rdc-card hover:bg-rdc-primary border border-rdc-border text-rdc-accent text-xs font-titulo font-bold flex items-center gap-1 cursor-pointer transition-colors"
            title={t('reader.readProject')}
          >
            <BookOpen className="w-3.5 h-3.5" />
            <span className="hidden sm:inline">{t('dashboard.card.readBtn')}</span>
          </button>
          <button
            type="button"
            onClick={(e) => {
              e.stopPropagation()
              onEliminar(proyecto)
            }}
            className="h-7 w-7 rounded-lg text-rdc-muted hover:text-red-400 hover:bg-red-500/10 flex items-center justify-center cursor-pointer transition-colors"
            title={t('dashboard.card.deleteTooltip')}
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
        {editandoNombre ? (
          <div className="flex flex-col gap-1 min-h-[28px]" onClick={(e) => e.stopPropagation()}>
            <div className="flex items-center gap-1">
              <input
                type="text"
                value={nombreBorrador}
                onChange={(e) => {
                  setNombreBorrador(e.target.value)
                  if (errorNombre) setErrorNombre(null)
                }}
                onKeyDown={(e) => {
                  if (e.key === 'Enter') {
                    e.preventDefault()
                    confirmarRenombrar(e)
                  } else if (e.key === 'Escape') {
                    e.preventDefault()
                    cancelarEdicionNombre(e)
                  }
                }}
                maxLength={120}
                disabled={guardandoNombre}
                autoFocus
                aria-label={t('dashboard.card.editTitleAria')}
                className="h-6 min-w-0 flex-1 px-1.5 rounded-md text-[11px] font-titulo font-bold bg-[var(--mep-surface)] text-[var(--mep-text)] border border-[var(--mep-accent)] focus:outline-none focus:ring-1 focus:ring-[var(--mep-accent)]"
              />
              <button
                type="button"
                onClick={confirmarRenombrar}
                disabled={guardandoNombre}
                title={t('dashboard.card.saveTitleTooltip')}
                className="h-6 w-6 rounded-md bg-[var(--mep-accent)] hover:bg-[var(--mep-accent-hover)] text-[var(--mep-accent-text)] flex items-center justify-center cursor-pointer shrink-0 disabled:opacity-50"
              >
                <Check className="w-3 h-3" />
              </button>
              <button
                type="button"
                onClick={cancelarEdicionNombre}
                disabled={guardandoNombre}
                title={t('common.cancel')}
                className="h-6 w-6 rounded-md bg-[var(--mep-surface-alt)] hover:bg-[var(--mep-surface)] border border-[var(--mep-border)] text-[var(--mep-text-muted)] hover:text-[var(--mep-text)] flex items-center justify-center cursor-pointer shrink-0 disabled:opacity-50"
              >
                <X className="w-3 h-3" />
              </button>
            </div>
            {errorNombre && <span className="text-[10px] text-red-500 font-titulo leading-none">{errorNombre}</span>}
          </div>
        ) : (
          <div className="flex items-start justify-between gap-1 min-h-[28px]">
            <h3
              className="font-titulo text-[11px] font-bold leading-snug line-clamp-2 text-[var(--mep-text)] group-hover:text-[var(--mep-accent)] transition-colors flex-1 min-w-0"
              title={proyecto.nombre}
            >
              {proyecto.nombre}
            </h3>
            <button
              type="button"
              onClick={iniciarEdicionNombre}
              title={t('dashboard.card.editTitleTooltip')}
              aria-label={t('dashboard.card.editTitleTooltip')}
              className="p-0.5 rounded-md text-[var(--mep-text-muted)] hover:text-[var(--mep-accent)] hover:bg-[var(--mep-surface-alt)] opacity-70 group-hover:opacity-100 transition-colors cursor-pointer shrink-0"
            >
              <Pencil className="w-3 h-3" />
            </button>
          </div>
        )}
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
            title={t('reader.readProject')}
          >
            <BookOpen className="w-3 h-3" />
            <span>{t('dashboard.card.readBtn')}</span>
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
              title={t('dashboard.card.statsTooltip')}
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
              title={t('dashboard.card.deleteTooltip')}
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
              { label: t('dashboard.characters'), val: stats?.num_personajes ?? 0, icon: Users },
              { label: t('dashboard.chapters'), val: stats?.num_capitulos ?? 0, icon: Layers },
              { label: t('dashboard.card.pagesLabel'), val: stats?.num_paginas ?? 0, icon: FileText },
              { label: t('dashboard.aiImages'), val: stats?.num_imagenes_generadas ?? 0, icon: Sparkles },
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
