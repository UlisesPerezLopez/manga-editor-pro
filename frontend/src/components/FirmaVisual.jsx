// FirmaVisual.jsx
// Herramienta completa de Firma Visual de MEP — Manga Editor Pro.
// Gestiona los 3 modos de creación: Creación Propia, Legendario y Aleatorio,
// calibrando la Biblia de Estilo, referencias artísticas y dirección visual de la obra.

import { useState, useEffect, useRef } from 'react'
import { useTranslation } from 'react-i18next'
import {
  Sparkles,
  Lock,
  Unlock,
  CheckCircle2,
  AlertTriangle,
  Trash2,
  Upload,
  RefreshCw,
  Dices,
  Eye,
  Sliders,
  Palette,
  Feather,
  Layers,
  FileCode,
  ShieldCheck,
  Plus,
  BookOpen,
  Image as ImageIcon
} from 'lucide-react'
import useProjectStore from '../store/projectStore'
import { projectsAPI, obtenerUrlImagen } from '../services/api'
import { LEGENDARY_STYLES } from '../data/stylePresets'
import MangaIcon from './common/MangaIcon'
import Spinner from './UI/Spinner'
import MoodboardModal from './MoodboardModal'

export default function FirmaVisual({ proyecto, onActualizar }) {
  const { t } = useTranslation()
  const { cargarProyecto } = useProjectStore()
  const projectId = proyecto?.id

  const modo = proyecto?.modo_creacion || 'propio'
  const isLocked = Boolean(proyecto?.style_locked)

  // Estado para el modal de Moodboard de Referencias Canónicas
  const [mostrarMoodboard, setMostrarMoodboard] = useState(false)

  // Estados locales de Firma Visual
  const [cargando, setCargando] = useState(false)
  const [analizando, setAnalizando] = useState(false)
  const [bloqueando, setBloqueando] = useState(false)
  const [sorteando, setSorteando] = useState(false)
  const [error, setError] = useState(null)
  const [mensajeExito, setMensajeExito] = useState(null)

  // Datos de firma visual del proyecto
  const [imagenesReferencia, setImagenesReferencia] = useState([])
  const [diagnostico, setDiagnostico] = useState({
    tipo_trazo: '',
    tratamiento_sombras: '',
    paleta_cromatica: [],
    style_prompt: ''
  })
  const [presetInfo, setPresetInfo] = useState(null)
  const [styleBibleDetalle, setStyleBibleDetalle] = useState(null)

  // Drag & drop
  const [arrastrando, setArrastrando] = useState(false)
  const [subiendoArchivos, setSubiendoArchivos] = useState(false)
  const fileInputRef = useRef(null)
  const [colorHexNuevo, setColorHexNuevo] = useState('#6366F1')

  // Preset legendario actual según ID normalizado (combinando catálogo frontend + metadata backend)
  const estiloActivoIdRaw = proyecto?.estilo_visual || proyecto?.estilo_legendario || 'mortadela_y_salchichon'
  const estiloActivoId = String(estiloActivoIdRaw).replace(/^aleatorio_/, '').replace(/^legendario_/, '')
  const presetCatalogo = LEGENDARY_STYLES.find(s => s.id === estiloActivoId) || null
  const presetActual = presetCatalogo
    ? { ...presetCatalogo, ...(presetInfo || {}) }
    : presetInfo

  const estiloActivoNombreFallback =
    presetInfo?.nombre ||
    styleBibleDetalle?.nombre_oficial ||
    presetCatalogo?.name ||
    presetActual?.nombre ||
    presetActual?.name ||
    (estiloActivoId ? estiloActivoId.replace(/_/g, ' ') : t('legendaryStyles.mortadela_y_salchichon.name'))

  const estiloActivoNombre = estiloActivoId && presetCatalogo
    ? t(`legendaryStyles.${estiloActivoId}.name`, { defaultValue: estiloActivoNombreFallback })
    : estiloActivoNombreFallback

  const escuelaRaw =
    presetInfo?.escuela ||
    presetCatalogo?.school ||
    presetActual?.escuela ||
    presetActual?.school ||
    'manga'
  const mapaEscuelasKeys = {
    manga: 'styleSelector.manga',
    europeo: 'styleSelector.european',
    americano: 'styleSelector.american',
  }
  const escuelaKey = mapaEscuelasKeys[String(escuelaRaw).toLowerCase()]
  const escuelaLegible = escuelaKey
    ? t(escuelaKey)
    : (String(escuelaRaw).charAt(0).toUpperCase() + String(escuelaRaw).slice(1))

  const subtituloEstiloFallback =
    presetInfo?.subtitulo ||
    presetCatalogo?.subtitle ||
    presetActual?.subtitulo ||
    presetActual?.subtitle ||
    ''
  const subtituloEstilo = estiloActivoId && presetCatalogo
    ? t(`legendaryStyles.${estiloActivoId}.subtitle`, { defaultValue: subtituloEstiloFallback })
    : subtituloEstiloFallback

  const iconoEstilo =
    presetCatalogo?.icon ||
    presetInfo?.icono ||
    `/assets/legendary_styles/${estiloActivoId}.png`

  // Cargar estado de la firma visual
  const cargarEstadoFirma = async () => {
    if (!projectId) return
    setCargando(true)
    setError(null)
    try {
      const res = await projectsAPI.obtenerFirmaVisual(projectId)
      const data = res?.data
      if (data) {
        setImagenesReferencia(data.imagenes_referencia || [])
        
        const rawDiag = data.firma_visual_extraida || {}
        const estiloCompilado = rawDiag.style_prompt || data.style_prompt || data.system_prompt_maestro || ''

        const estiloId = data.estilo_visual || proyecto?.estilo_visual || data.estilo_legendario || proyecto?.estilo_legendario || 'mortadela_y_salchichon'
        const cleanId = estiloId.replace('aleatorio_', '').replace('legendario_', '')

        if (cleanId) {
          try {
            const resDetalle = await projectsAPI.obtenerDetalleEstilo(cleanId)
            if (resDetalle?.data?.detalles) {
              setStyleBibleDetalle(resDetalle.data.detalles)
            }
          } catch (errDetalle) {
            console.warn('No se pudieron cargar los detalles de la Biblia de Estilos:', errDetalle)
          }
        }

        setDiagnostico({
          tipo_trazo: rawDiag.tipo_trazo || data.tecnica_linea || '',
          tratamiento_sombras: rawDiag.tratamiento_sombras || data.estilo_sombreado || '',
          paleta_cromatica: rawDiag.paleta_cromatica || data.paleta_colores || [],
          style_prompt: estiloCompilado
        })

        if (data.preset_info) {
          setPresetInfo(data.preset_info)
        } else if (cleanId) {
          const found = LEGENDARY_STYLES.find(s => s.id === cleanId)
          if (found) setPresetInfo(found)
        }

        setError(null)
      }
    } catch (err) {
      console.error('Error al cargar firma visual:', err)
      setError(err.response?.data?.detail || t('visualSignature.errors.loadError'))
    } finally {
      setCargando(false)
    }
  }

  useEffect(() => {
    cargarEstadoFirma()
  }, [projectId])

  // Subir archivos de referencia (Drag & Drop o input file)
  const handleProcesarArchivos = async (archivos) => {
    if (isLocked) {
      setError(t('visualSignature.errors.lockedNoAdd'))
      return
    }

    const validos = Array.from(archivos).filter(f =>
      ['image/jpeg', 'image/png', 'image/webp'].includes(f.type)
    )

    if (validos.length === 0) {
      setError(t('visualSignature.errors.invalidFormats'))
      return
    }

    if (imagenesReferencia.length + validos.length > 10) {
      setError(t('visualSignature.errors.maxImages', { count: imagenesReferencia.length }))
      return
    }

    setError(null)
    setSubiendoArchivos(true)

    try {
      const formData = new FormData()
      validos.forEach(file => {
        formData.append('imagenes', file)
      })

      const res = await projectsAPI.subirReferenciasFirma(projectId, formData)
      if (res?.data?.exito) {
        setImagenesReferencia(res.data.imagenes_referencia || [])
        setMensajeExito(t('visualSignature.messages.uploadedCount', { count: validos.length }))
        setTimeout(() => setMensajeExito(null), 4000)
        if (onActualizar) onActualizar()
      }
    } catch (err) {
      const msg = err.response?.data?.detail || t('visualSignature.errors.uploadError')
      setError(msg)
    } finally {
      setSubiendoArchivos(false)
    }
  }

  // Analizar y extraer firma visual con IA
  const handleAnalizarFirma = async () => {
    if (!projectId) return
    if (imagenesReferencia.length === 0) {
      setError(t('visualSignature.errors.needOneImage'))
      return
    }

    setAnalizando(true)
    setError(null)
    setMensajeExito(null)

    try {
      const res = await projectsAPI.analizarFirmaVisual(projectId)
      if (res?.data?.exito && res.data.diagnostico) {
        const diag = res.data.diagnostico
        setDiagnostico({
          tipo_trazo: diag.tipo_trazo || '',
          tratamiento_sombras: diag.tratamiento_sombras || '',
          paleta_cromatica: diag.paleta_cromatica || [],
          style_prompt: diag.style_prompt || ''
        })
        setMensajeExito(t('visualSignature.messages.analyzedSuccess'))
        setTimeout(() => setMensajeExito(null), 6000)
        await cargarProyecto(projectId)
        if (onActualizar) onActualizar()
      }
    } catch (err) {
      const msg = err.response?.data?.detail || t('visualSignature.errors.analyzeError')
      setError(msg)
    } finally {
      setAnalizando(false)
    }
  }

  // Guardar y Bloquear Firma Visual
  const handleFijarYBloquear = async () => {
    if (!projectId) return
    if (!diagnostico.style_prompt) {
      setError(t('visualSignature.errors.needPromptToLock'))
      return
    }

    setBloqueando(true)
    setError(null)

    try {
      const payload = {
        tipo_trazo: diagnostico.tipo_trazo,
        tratamiento_sombras: diagnostico.tratamiento_sombras,
        paleta_cromatica: diagnostico.paleta_cromatica,
        style_prompt: diagnostico.style_prompt,
        firma_visual_extraida: diagnostico,
        style_locked: true
      }

      const res = await projectsAPI.actualizarFirmaVisual(projectId, payload)
      if (res?.data?.exito) {
        setMensajeExito(t('visualSignature.messages.lockedSuccess'))
        await cargarProyecto(projectId)
        await cargarEstadoFirma()
        if (onActualizar) onActualizar()
      }
    } catch (err) {
      const msg = err.response?.data?.detail || t('visualSignature.errors.lockError')
      setError(msg)
    } finally {
      setBloqueando(false)
    }
  }

  // Re-sortear estilo aleatorio (Modo Aleatorio)
  const handleSortearOtroEstilo = async () => {
    if (!projectId) return
    if (isLocked) {
      setError(t('visualSignature.errors.lockedNoModify'))
      return
    }

    setSorteando(true)
    setError(null)

    try {
      const res = await projectsAPI.sortearEstiloAleatorio(projectId)
      if (res?.data?.exito) {
        setPresetInfo(res.data.preset_info)
        const diag = res.data.diagnostico || {}
        setDiagnostico({
          tipo_trazo: diag.tipo_trazo || '',
          tratamiento_sombras: diag.tratamiento_sombras || '',
          paleta_cromatica: diag.paleta_cromatica || [],
          style_prompt: res.data.style_prompt || ''
        })
        const nuevoId = res.data.preset_info?.id || res.data.estilo_visual || ''
        const nuevoNombre = nuevoId
          ? t(`legendaryStyles.${String(nuevoId).replace(/^aleatorio_/, '').replace(/^legendario_/, '')}.name`, { defaultValue: res.data.preset_info?.nombre || t('visualSignature.defaultStyleName') })
          : (res.data.preset_info?.nombre || t('visualSignature.defaultStyleName'))
        setMensajeExito(t('visualSignature.messages.rerolledSuccess', { name: nuevoNombre }))
        setTimeout(() => setMensajeExito(null), 4000)
        await cargarProyecto(projectId)
        if (onActualizar) onActualizar()
      }
    } catch (err) {
      const msg = err.response?.data?.detail || t('visualSignature.errors.rerollError')
      setError(msg)
    } finally {
      setSorteando(false)
    }
  }

  // Limpiar todas las referencias
  const handleEliminarReferencias = async () => {
    if (isLocked) {
      setError(t('visualSignature.errors.lockedNoDelete'))
      return
    }
    if (!window.confirm(t('visualSignature.confirmClearRefs'))) {
      return
    }

    try {
      await projectsAPI.eliminarReferenciasFirma(projectId)
      setImagenesReferencia([])
      setDiagnostico({
        tipo_trazo: '',
        tratamiento_sombras: '',
        paleta_cromatica: [],
        style_prompt: ''
      })
      setMensajeExito(t('visualSignature.messages.refsCleared'))
      setTimeout(() => setMensajeExito(null), 3000)
      await cargarProyecto(projectId)
      if (onActualizar) onActualizar()
    } catch (err) {
      setError(err.response?.data?.detail || t('visualSignature.errors.clearRefsError'))
    }
  }

  // Añadir color a paleta
  const handleAgregarColor = () => {
    if (!colorHexNuevo || diagnostico.paleta_cromatica.includes(colorHexNuevo)) return
    setDiagnostico(prev => ({
      ...prev,
      paleta_cromatica: [...prev.paleta_cromatica, colorHexNuevo]
    }))
  }

  // Eliminar color de paleta
  const handleRemoverColor = (colorHex) => {
    if (isLocked) return
    setDiagnostico(prev => ({
      ...prev,
      paleta_cromatica: prev.paleta_cromatica.filter(c => c !== colorHex)
    }))
  }

  const paletaMostrar =
    diagnostico.paleta_cromatica?.length > 0
      ? diagnostico.paleta_cromatica
      : presetActual?.paleta_colores || []

  return (
    <div className="space-y-3">
      {/* ── CABECERA FINA (1 SOLA FILA) ── */}
      <div className="flex flex-wrap items-center justify-between gap-2 px-3.5 py-2.5 rounded-xl border border-[var(--mep-border)] bg-[var(--mep-surface)] text-[var(--mep-text)] shadow-xs">
        <div className="flex items-center gap-2.5 min-w-0">
          <div className="w-8 h-8 rounded-lg border border-[var(--mep-border)] bg-[var(--mep-bg)] flex items-center justify-center shrink-0">
            <MangaIcon name="firma_visual" size={20} />
          </div>
          <h3 className="font-titulo text-sm sm:text-base font-black text-[var(--mep-text)] truncate">
            {t('projectStudio.visualSignature')}
          </h3>
          <span className="text-[10px] px-2 py-0.5 rounded-full border border-[var(--mep-border)] bg-[var(--mep-bg)] font-bold uppercase tracking-wider text-[var(--mep-text-muted)] shrink-0">
            {t('characters.page.modeBadge', { mode: modo })}
          </span>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {modo === 'aleatorio' && !isLocked && (
            <button
              type="button"
              onClick={handleSortearOtroEstilo}
              disabled={sorteando}
              className="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg bg-[var(--mep-accent)] text-[var(--mep-accent-text)] hover:opacity-90 font-titulo font-black text-xs transition-all cursor-pointer disabled:opacity-50"
            >
              <Dices className={`w-3.5 h-3.5 ${sorteando ? 'animate-spin' : ''}`} />
              <span>{sorteando ? t('visualSignature.rerollingBtn') : t('visualSignature.rerollBtn')}</span>
            </button>
          )}

          <button
            type="button"
            onClick={() => setMostrarMoodboard(true)}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-[var(--mep-accent)] text-[var(--mep-accent-text)] hover:opacity-90 font-titulo font-bold text-xs transition-all cursor-pointer"
            title={t('visualSignature.openMoodboardTooltip')}
          >
            <ImageIcon className="w-3.5 h-3.5" />
            <span>{t('visualSignature.viewReferencesBtn')}</span>
          </button>

          <div className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-[var(--mep-border)] bg-[var(--mep-bg)] text-[var(--mep-text)] font-titulo font-bold text-xs">
            <ShieldCheck className="w-3.5 h-3.5 text-[var(--mep-accent)]" />
            <span className="truncate max-w-[200px]">{t('visualSignature.calibratedBadge', { name: estiloActivoNombre })}</span>
          </div>
        </div>
      </div>

      {/* Alertas compactas */}
      {error && (
        <div className="px-3.5 py-2 rounded-xl border border-red-500/60 bg-red-500/10 text-red-600 dark:text-red-300 text-xs font-semibold flex items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <AlertTriangle className="w-4 h-4 shrink-0" />
            <span>{error}</span>
          </div>
          <button onClick={() => setError(null)} className="underline font-bold cursor-pointer">
            {t('common.close')}
          </button>
        </div>
      )}

      {mensajeExito && (
        <div className="px-3.5 py-2 rounded-xl border border-[var(--mep-border)] bg-[var(--mep-ai-bg)] text-[var(--mep-text)] text-xs font-semibold flex items-center gap-2">
          <CheckCircle2 className="w-4 h-4 shrink-0 text-[var(--mep-accent)]" />
          <span>{mensajeExito}</span>
        </div>
      )}

      {/* ── LAYOUT COMPACTO DE 2 COLUMNAS PARA 1080p SIN SCROLL ── */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 items-start">
        {/* ══ COLUMNA IZQUIERDA (5 cols): BIBLIA DE ESTILO + TOKENS + MUESTRAS DE REFERENCIA ══ */}
        <div className="lg:col-span-5 space-y-3">
          {/* Tarjeta Compacta de Biblia de Estilo + Tokens Inyectados */}
          <div className="p-3.5 rounded-xl border border-[var(--mep-border)] bg-[var(--mep-surface)] text-[var(--mep-text)] shadow-xs space-y-2.5">
            <div className="flex items-center justify-between gap-2 pb-2 border-b border-[var(--mep-border)]">
              <div className="flex items-center gap-2 min-w-0">
                {modo !== 'propio' ? (
                  <img
                    src={iconoEstilo}
                    alt={estiloActivoNombre}
                    className="w-9 h-9 rounded-lg object-contain border border-[var(--mep-border)] bg-[var(--mep-bg)] p-0.5 shrink-0"
                    onError={(e) => {
                      e.target.src = '/assets/legendary_styles/shonen_legendario.png'
                    }}
                  />
                ) : (
                  <BookOpen className="w-4 h-4 text-[var(--mep-accent)] shrink-0" />
                )}
                <div className="min-w-0">
                  <h4 className="font-titulo text-sm font-black text-[var(--mep-text)] truncate">
                    {estiloActivoNombre}
                  </h4>
                  <p className="text-[11px] text-[var(--mep-text-muted)] truncate">
                    {subtituloEstilo || styleBibleDetalle?.referencia_cultural || t('visualSignature.schoolPrefix', { school: escuelaLegible })}
                  </p>
                </div>
              </div>
              <span className="text-[10px] px-2 py-0.5 rounded-full bg-[var(--mep-bg)] text-[var(--mep-accent)] font-bold border border-[var(--mep-border)] shrink-0">
                {escuelaLegible}
              </span>
            </div>

            {/* Directrices resumidas */}
            {styleBibleDetalle && (
              <div className="grid grid-cols-2 gap-2 text-[11px]">
                {styleBibleDetalle.linework && (
                  <div className="p-2 rounded-lg bg-[var(--mep-bg)] border border-[var(--mep-border)]">
                    <span className="font-bold text-[var(--mep-text)] block mb-0.5">{t('visualSignature.inkingLabel')}</span>
                    <p className="text-[var(--mep-text-muted)] line-clamp-2 leading-snug">
                      {styleBibleDetalle.linework}
                    </p>
                  </div>
                )}
                {styleBibleDetalle.shading_technique && (
                  <div className="p-2 rounded-lg bg-[var(--mep-bg)] border border-[var(--mep-border)]">
                    <span className="font-bold text-[var(--mep-text)] block mb-0.5">{t('visualSignature.shadingLabel')}</span>
                    <p className="text-[var(--mep-text-muted)] line-clamp-2 leading-snug">
                      {styleBibleDetalle.shading_technique}
                    </p>
                  </div>
                )}
                {styleBibleDetalle.color_palette && (
                  <div className="p-2 rounded-lg bg-[var(--mep-bg)] border border-[var(--mep-border)]">
                    <span className="font-bold text-[var(--mep-text)] block mb-0.5">{t('visualSignature.paletteLabel')}</span>
                    <p className="text-[var(--mep-text-muted)] line-clamp-2 leading-snug">
                      {styleBibleDetalle.color_palette}
                    </p>
                  </div>
                )}
                {styleBibleDetalle.atmosphere_backgrounds && (
                  <div className="p-2 rounded-lg bg-[var(--mep-bg)] border border-[var(--mep-border)]">
                    <span className="font-bold text-[var(--mep-text)] block mb-0.5">{t('visualSignature.atmosphereLabel')}</span>
                    <p className="text-[var(--mep-text-muted)] line-clamp-2 leading-snug">
                      {styleBibleDetalle.atmosphere_backgrounds}
                    </p>
                  </div>
                )}
              </div>
            )}

            {/* Tokens Inyectados */}
            {(styleBibleDetalle?.prompt_tokens || proyecto?.system_prompt_maestro) && (
              <div className="p-2.5 rounded-lg bg-[var(--mep-bg)] border border-[var(--mep-border)]">
                <div className="flex items-center gap-1 text-[10px] font-bold uppercase tracking-wider text-[var(--mep-text-muted)] mb-1">
                  <FileCode className="w-3 h-3 text-[var(--mep-accent)]" />
                  <span>{t('visualSignature.injectedTokensLabel')}</span>
                </div>
                <p
                  className="font-mono text-[10px] text-[var(--mep-text)] line-clamp-2 leading-relaxed"
                  title={styleBibleDetalle?.prompt_tokens || proyecto?.system_prompt_maestro}
                >
                  {styleBibleDetalle?.prompt_tokens || proyecto?.system_prompt_maestro}
                </p>
              </div>
            )}
          </div>

          {/* Muestras de Referencia Artística (compacto con miniaturas h-28) */}
          {modo === 'propio' && (
            <div className="p-3.5 rounded-xl border border-[var(--mep-border)] bg-[var(--mep-surface)] text-[var(--mep-text)] shadow-xs space-y-2.5">
              <div className="flex items-center justify-between gap-2">
                <div className="flex items-center gap-1.5">
                  <Upload className="w-4 h-4 text-[var(--mep-accent)]" />
                  <h4 className="font-titulo text-xs font-black uppercase tracking-wider text-[var(--mep-text)]">
                    {t('visualSignature.referenceSamplesTitle')}
                  </h4>
                </div>
                <div className="flex items-center gap-2">
                  <span className="font-mono text-[10px] font-bold px-2 py-0.5 rounded-full bg-[var(--mep-bg)] border border-[var(--mep-border)] text-[var(--mep-accent)]">
                    {imagenesReferencia.length}/10
                  </span>
                  {!isLocked && imagenesReferencia.length > 0 && (
                    <button
                      type="button"
                      onClick={handleEliminarReferencias}
                      className="text-[10px] font-bold text-red-500 hover:text-red-400 flex items-center gap-0.5 cursor-pointer"
                      title={t('visualSignature.clearSamplesTooltip')}
                    >
                      <Trash2 className="w-3 h-3" />
                      <span>{t('common.clean')}</span>
                    </button>
                  )}
                </div>
              </div>

              {/* Miniaturas compactas h-28 */}
              {imagenesReferencia.length > 0 && (
                <div className="grid grid-cols-3 sm:grid-cols-4 gap-2 max-h-36 overflow-y-auto pr-0.5">
                  {imagenesReferencia.map((ruta, idx) => (
                    <div
                      key={idx}
                      className="relative h-28 rounded-lg overflow-hidden border border-[var(--mep-border)] bg-[var(--mep-bg)]"
                    >
                      <img
                        src={obtenerUrlImagen(ruta)}
                        alt={t('moodboard.referenceAlt', { num: idx + 1 })}
                        className="w-full h-28 object-cover"
                        onError={(e) => {
                          e.target.src = '/assets/subir_portada.png'
                        }}
                      />
                      <span className="absolute bottom-1 left-1 text-[9px] font-mono font-bold text-white bg-black/70 px-1.5 py-0.5 rounded">
                        #{idx + 1}
                      </span>
                    </div>
                  ))}
                </div>
              )}

              {/* Zona de subida compacta */}
              {!isLocked && (
                <div
                  onDragOver={(e) => {
                    e.preventDefault()
                    setArrastrando(true)
                  }}
                  onDragLeave={() => setArrastrando(false)}
                  onDrop={(e) => {
                    e.preventDefault()
                    setArrastrando(false)
                    handleProcesarArchivos(e.dataTransfer.files)
                  }}
                  onClick={() => fileInputRef.current?.click()}
                  className={`border border-dashed rounded-xl px-3 py-2.5 flex items-center justify-center gap-2.5 cursor-pointer transition-all ${
                    arrastrando
                      ? 'border-[var(--mep-accent)] bg-[var(--mep-ai-bg)]'
                      : 'border-[var(--mep-border)] hover:border-[var(--mep-accent)] bg-[var(--mep-bg)]'
                  }`}
                >
                  <input
                    ref={fileInputRef}
                    id="input-archivos-firma"
                    name="archivos_firma"
                    type="file"
                    multiple
                    accept=".jpg,.jpeg,.png,.webp"
                    onChange={(e) => handleProcesarArchivos(e.target.files)}
                    className="hidden"
                    disabled={subiendoArchivos}
                  />
                  {subiendoArchivos ? (
                    <RefreshCw className="w-4 h-4 animate-spin text-[var(--mep-accent)]" />
                  ) : (
                    <Upload className="w-4 h-4 text-[var(--mep-accent)] shrink-0" />
                  )}
                  <span className="text-xs font-titulo font-bold text-[var(--mep-text)]">
                    {subiendoArchivos ? t('visualSignature.uploadingSamples') : t('visualSignature.uploadSamplesHint')}
                  </span>
                </div>
              )}

              {/* Botón Analizar y Extraer Firma Visual */}
              {!isLocked && (
                <button
                  type="button"
                  onClick={handleAnalizarFirma}
                  disabled={analizando}
                  className="w-full py-2.5 px-3 rounded-xl bg-[var(--mep-accent)] text-[var(--mep-accent-text)] hover:opacity-90 font-titulo font-black text-xs shadow-sm transition-all flex items-center justify-center gap-2 cursor-pointer disabled:opacity-50"
                >
                  {analizando ? (
                    <>
                      <RefreshCw className="w-4 h-4 animate-spin" />
                      <span>{t('visualSignature.analyzingBtn')}</span>
                    </>
                  ) : (
                    <>
                      <Sparkles className="w-4 h-4" />
                      <span>{t('visualSignature.analyzeBtn', { count: imagenesReferencia.length })}</span>
                    </>
                  )}
                </button>
              )}
            </div>
          )}
        </div>

        {/* ══ COLUMNA DERECHA (7 cols): DIAGNÓSTICO TÉCNICO Y CALIBRACIÓN ══ */}
        <div className="lg:col-span-7 p-4 rounded-xl border border-[var(--mep-border)] bg-[var(--mep-surface)] text-[var(--mep-text)] shadow-xs space-y-3.5">
          <div className="flex items-center justify-between gap-2 pb-2 border-b border-[var(--mep-border)]">
            <div className="flex items-center gap-2">
              <Sliders className="w-4 h-4 text-[var(--mep-accent)]" />
              <h4 className="font-titulo text-sm font-black text-[var(--mep-text)]">
                {t('visualSignature.technicalDiagnosisTitle')}
              </h4>
            </div>
            {isLocked || modo === 'legendario' ? (
              <span className="text-[11px] font-bold text-[var(--mep-accent)] flex items-center gap-1 font-titulo">
                <Lock className="w-3.5 h-3.5" /> {t('visualSignature.signatureLocked')}
              </span>
            ) : (
              <span className="text-[11px] font-bold text-[var(--mep-text-muted)] flex items-center gap-1 font-titulo">
                <Unlock className="w-3.5 h-3.5 text-[var(--mep-accent)]" /> {t('visualSignature.editingEnabled')}
              </span>
            )}
          </div>

          {/* Trazo y Sombras en 2 columnas compactas */}
          <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
            <div className="space-y-1">
              <label
                htmlFor="input-diagnostico-tipo-trazo"
                className="text-[11px] font-bold text-[var(--mep-text-muted)] uppercase tracking-wider font-titulo flex items-center gap-1"
              >
                <Feather className="w-3.5 h-3.5 text-[var(--mep-accent)]" />
                <span>{t('visualSignature.strokeAndPenLabel')}</span>
              </label>
              <input
                id="input-diagnostico-tipo-trazo"
                name="tipo_trazo"
                type="text"
                value={diagnostico.tipo_trazo || presetActual?.tecnica_linea || ''}
                onChange={(e) => setDiagnostico({ ...diagnostico, tipo_trazo: e.target.value })}
                disabled={isLocked || modo !== 'propio'}
                placeholder={t('visualSignature.strokePlaceholder')}
                className="w-full text-xs font-medium px-3 py-2 rounded-lg border border-[var(--mep-border)] bg-[var(--mep-bg)] text-[var(--mep-text)] placeholder:text-[var(--mep-text-muted)] focus:outline-none focus:ring-1 focus:ring-[var(--mep-accent)] disabled:opacity-80"
              />
            </div>

            <div className="space-y-1">
              <label
                htmlFor="input-diagnostico-tratamiento-sombras"
                className="text-[11px] font-bold text-[var(--mep-text-muted)] uppercase tracking-wider font-titulo flex items-center gap-1"
              >
                <Layers className="w-3.5 h-3.5 text-[var(--mep-accent)]" />
                <span>{t('visualSignature.shadowsAndTonesLabel')}</span>
              </label>
              <input
                id="input-diagnostico-tratamiento-sombras"
                name="tratamiento_sombras"
                type="text"
                value={diagnostico.tratamiento_sombras || presetActual?.estilo_sombreado || ''}
                onChange={(e) => setDiagnostico({ ...diagnostico, tratamiento_sombras: e.target.value })}
                disabled={isLocked || modo !== 'propio'}
                placeholder={t('visualSignature.shadowsPlaceholder')}
                className="w-full text-xs font-medium px-3 py-2 rounded-lg border border-[var(--mep-border)] bg-[var(--mep-bg)] text-[var(--mep-text)] placeholder:text-[var(--mep-text-muted)] focus:outline-none focus:ring-1 focus:ring-[var(--mep-accent)] disabled:opacity-80"
              />
            </div>
          </div>

          {/* Paleta Cromática compacta */}
          <div className="space-y-1.5">
            <label
              htmlFor="input-color-nuevo"
              className="text-[11px] font-bold text-[var(--mep-text-muted)] uppercase tracking-wider font-titulo flex items-center gap-1"
            >
              <Palette className="w-3.5 h-3.5 text-[var(--mep-accent)]" />
              <span>{t('visualSignature.colorPaletteLabel')}</span>
            </label>
            <div className="flex flex-wrap items-center gap-1.5">
              {paletaMostrar.map((color, cIdx) => (
                <div
                  key={cIdx}
                  className="flex items-center gap-1.5 px-2 py-1 rounded-lg border border-[var(--mep-border)] bg-[var(--mep-bg)]"
                >
                  <span
                    className="w-3.5 h-3.5 rounded-full border border-[var(--mep-border)] shrink-0"
                    style={{ backgroundColor: color }}
                  />
                  <span className="font-mono text-[11px] font-bold text-[var(--mep-text)]">
                    {color}
                  </span>
                  {!isLocked && modo === 'propio' && (
                    <button
                      type="button"
                      onClick={() => handleRemoverColor(color)}
                      className="text-[var(--mep-text-muted)] hover:text-red-500 text-xs font-bold cursor-pointer"
                      title={t('visualSignature.removeColorTooltip')}
                    >
                      ×
                    </button>
                  )}
                </div>
              ))}

              {!isLocked && modo === 'propio' && (
                <div className="flex items-center gap-1">
                  <input
                    id="input-color-nuevo"
                    name="color_hex_nuevo"
                    type="color"
                    value={colorHexNuevo}
                    onChange={(e) => setColorHexNuevo(e.target.value)}
                    className="w-7 h-7 rounded-lg border border-[var(--mep-border)] cursor-pointer p-0 bg-transparent"
                  />
                  <button
                    type="button"
                    onClick={handleAgregarColor}
                    className="px-2 py-1 rounded-lg border border-[var(--mep-border)] bg-[var(--mep-bg)] hover:opacity-85 text-[var(--mep-text)] font-titulo font-bold text-[11px] flex items-center gap-1 cursor-pointer"
                  >
                    <Plus className="w-3 h-3" /> {t('visualSignature.addColorBtn')}
                  </button>
                </div>
              )}
            </div>
          </div>

          {/* Prompt Maestro compacto */}
          <div className="space-y-1">
            <label
              htmlFor="textarea-diagnostico-style-prompt"
              className="text-[11px] font-bold text-[var(--mep-text-muted)] uppercase tracking-wider font-titulo flex items-center gap-1"
            >
              <FileCode className="w-3.5 h-3.5 text-[var(--mep-accent)]" />
              <span>{t('visualSignature.masterPromptLabel')}</span>
            </label>
            <textarea
              id="textarea-diagnostico-style-prompt"
              name="style_prompt"
              value={diagnostico.style_prompt || proyecto?.system_prompt_maestro || presetActual?.prompt_imagen || ''}
              onChange={(e) => setDiagnostico({ ...diagnostico, style_prompt: e.target.value })}
              disabled={isLocked || modo !== 'propio'}
              rows={3}
              placeholder={t('visualSignature.masterPromptPlaceholder')}
              className="w-full text-xs font-mono font-medium p-2.5 rounded-lg border border-[var(--mep-border)] bg-[var(--mep-bg)] text-[var(--mep-text)] placeholder:text-[var(--mep-text-muted)] focus:outline-none focus:ring-1 focus:ring-[var(--mep-accent)] leading-relaxed disabled:opacity-85 resize-none"
            />
          </div>

          {/* Pie de acción: Fijar / Bloquear Firma Visual */}
          <div className="pt-2 border-t border-[var(--mep-border)] flex items-center justify-between gap-3 flex-wrap">
            {!isLocked && modo !== 'legendario' ? (
              <>
                <span className="text-[11px] text-[var(--mep-text-muted)]">
                  {t('visualSignature.lockHint')}
                </span>
                <button
                  type="button"
                  onClick={handleFijarYBloquear}
                  disabled={bloqueando || !(diagnostico.style_prompt || proyecto?.system_prompt_maestro || presetActual?.prompt_imagen)}
                  className="py-2 px-4 rounded-xl bg-[var(--mep-accent)] text-[var(--mep-accent-text)] hover:opacity-90 font-titulo font-black text-xs shadow-sm transition-all flex items-center gap-1.5 cursor-pointer disabled:opacity-50"
                >
                  {bloqueando ? (
                    <>
                      <RefreshCw className="w-3.5 h-3.5 animate-spin" />
                      <span>{t('visualSignature.lockingBtn')}</span>
                    </>
                  ) : (
                    <>
                      <Lock className="w-3.5 h-3.5" />
                      <span>{t('visualSignature.lockBtn')}</span>
                    </>
                  )}
                </button>
              </>
            ) : (
              <div className="w-full px-3 py-2 rounded-lg border border-[var(--mep-border)] bg-[var(--mep-bg)] text-[var(--mep-text)] text-xs font-medium flex items-center gap-2">
                <CheckCircle2 className="w-4 h-4 shrink-0 text-[var(--mep-accent)]" />
                <span>{t('visualSignature.lockedFooterNote')}</span>
              </div>
            )}
          </div>
        </div>
      </div>

      {/* Modal / Moodboard de Referencias Canónicas */}
      <MoodboardModal
        isOpen={mostrarMoodboard}
        onClose={() => setMostrarMoodboard(false)}
        styleId={estiloActivoId}
      />
    </div>
  )
}
