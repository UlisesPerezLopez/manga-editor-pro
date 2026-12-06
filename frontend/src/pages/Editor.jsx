// Editor.jsx
// MEP Comic Studio v3 — Editor de Páginas Estilo Canva (Arquitectura de 5 zonas, h-screen w-screen overflow-hidden)

import { useEffect, useMemo, useRef, useState } from 'react'
import { useParams, useNavigate, useSearchParams } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import {
  ArrowLeft,
  Undo2,
  Redo2,
  Save,
  Download,
  BookOpen,
  BookImage,
  LayoutGrid,
  Film,
  MessageSquare,
  Type,
  Sparkles,
  Layers,
  ChevronLeft,
  ChevronRight,
  Plus,
  CopyPlus,
  Maximize2,
  Check,
  Loader2,
} from 'lucide-react'
import useEditorStore from '../store/editorStore'
import useProjectStore from '../store/projectStore'
import { useTheme } from '../context/ThemeContext'
import { projectsAPI } from '../services/api'
import MangaCanvas from '../components/Editor/MangaCanvas'
import ContextualTopBar from '../components/Editor/ContextualTopBar'
import TemplatesSidebar from '../components/Editor/TemplatesSidebar'
import VinetasCapituloPanel from '../components/Editor/VinetasCapituloPanel'
import BalloonsSidebar from '../components/Editor/BalloonsSidebar'
import TextTitlesPanel from '../components/Editor/TextTitlesPanel'
import EfectosYSFXPanel from '../components/Editor/EfectosYSFXPanel'
import LayersPanel from '../components/Editor/LayersPanel'
import ComicReaderModal from '../components/Reader/ComicReaderModal'
import AiEngineFallbackBanner from '../components/common/AiEngineFallbackBanner'
import { CANVAS_DIMENSIONES, FORMATOS_PAGINA } from '../components/Editor/PageTemplates'
import { CONFIG_SNAPPING_DEFAULT } from '../components/Editor/canvasSnapping'
import ErrorBoundary from '../components/UI/ErrorBoundary'

const RAIL_TABS = [
  { id: 'plantillas', icon: LayoutGrid, label: 'Plantillas' },
  { id: 'vinetas', icon: Film, label: 'Viñetas' },
  { id: 'bocadillos', icon: MessageSquare, label: 'Bocadillos' },
  { id: 'texto', icon: Type, label: 'Texto' },
  { id: 'efectos_sfx', icon: Sparkles, label: 'Efectos' },
  { id: 'capas', icon: Layers, label: 'Capas' },
]

const COVER_ASPECT_DIMS = {
  '3:4': { width: 832, height: 1216 },
  '9:16': { width: 768, height: 1344 },
  '1:1': { width: 1024, height: 1024 },
  '16:9': { width: 1216, height: 832 },
}

function EditorContent() {
  const { id } = useParams()
  const navigate = useNavigate()
  const [searchParams] = useSearchParams()
  const { t } = useTranslation()
  const { isDark } = useTheme()
  const canvasRef = useRef(null)
  const idProyecto = parseInt(id, 10)
  const esModoPortada = searchParams.get('mode') === 'cover'
  const aspectQuery = searchParams.get('aspect') || '3:4'
  const baseQuery = searchParams.get('base') || null

  const { proyectoActivo, cargarProyecto } = useProjectStore()
  const {
    capitulos,
    paginaActiva,
    capituloActivo,
    herramientaActiva,
    guardando,
    ultimoGuardado,
    cargarCapitulos,
    cargarPagina,
    crearPagina,
    guardarCanvas,
    purgarBorradores,
    setHerramientaActiva,
    limpiarEditor,
  } = useEditorStore()

  // ── Estado de Pestañas y Cajón Colapsable Izquierdo (Zona 3) ──
  const tabQuery = searchParams.get('tab')
  const [tabIzquierda, setTabIzquierda] = useState(() => {
    if (!tabQuery) return esModoPortada ? 'texto' : 'vinetas'
    if (tabQuery === 'sfx' || tabQuery === 'efectos') return 'efectos_sfx'
    const valid = ['plantillas', 'vinetas', 'bocadillos', 'texto', 'efectos_sfx', 'capas']
    return valid.includes(tabQuery) ? tabQuery : (esModoPortada ? 'texto' : 'vinetas')
  })
  const [drawerAbierto, setDrawerAbierto] = useState(true)

  // ── Estado específico de Modo Portada (?mode=cover) ──
  const [coverPaginaVirtual, setCoverPaginaVirtual] = useState(null)
  const [coverBaseUrl, setCoverBaseUrl] = useState(baseQuery)
  const [coverRotulacionMeta, setCoverRotulacionMeta] = useState(null)
  const [guardandoPortadaOficial, setGuardandoPortadaOficial] = useState(false)
  const [portadaGuardadaOk, setPortadaGuardadaOk] = useState(false)
  const [errorPortada, setErrorPortada] = useState(null)

  // ── Estado del Canvas, Formato, Historial, Zoom y Snapping ──
  const [historial, setHistorial] = useState({ puedeDeshacer: false, puedeRehacer: false })
  const [zoom, setZoom] = useState(0.75)
  const [lectorAbierto, setLectorAbierto] = useState(false)
  const [snappingConfig, setSnappingConfig] = useState(CONFIG_SNAPPING_DEFAULT)
  const [objetoSeleccionado, setObjetoSeleccionado] = useState(null)
  const [pageDims, setPageDims] = useState({ ...CANVAS_DIMENSIONES, formatId: 'a4_eu' })
  const [formatoId, setFormatoId] = useState('a4_eu')
  const [customW, setCustomW] = useState(CANVAS_DIMENSIONES.width)
  const [customH, setCustomH] = useState(CANVAS_DIMENSIONES.height)
  const [pageBgColor, setPageBgColor] = useState('#FFFFFF')
  const [exportScale, setExportScale] = useState(2)
  const [exportando, setExportando] = useState(false)
  const [exportOk, setExportOk] = useState(false)
  const [cambiandoPagina, setCambiandoPagina] = useState(false)
  const [previewsLocales, setPreviewsLocales] = useState({})

  useEffect(() => {
    if (idProyecto) {
      cargarProyecto(idProyecto)
      cargarCapitulos(idProyecto)
    }
    return () => limpiarEditor()
  }, [idProyecto])

  // Cargar metadatos de portada cuando el Editor se abre en Modo Portada (?mode=cover)
  useEffect(() => {
    if (!esModoPortada || !idProyecto) {
      setCoverPaginaVirtual(null)
      return
    }
    let cancelado = false
    const cargarPortadaParaCanvas = async () => {
      try {
        const res = await projectsAPI.obtenerPortadaMeta(idProyecto)
        if (cancelado) return
        const meta = res?.data || {}
        const ar = searchParams.get('aspect') || meta.rotulacion?.aspectRatio || '3:4'
        const dims = COVER_ASPECT_DIMS[ar] || COVER_ASPECT_DIMS['3:4']
        const baseResuelta =
          meta.portada_base_url ||
          baseQuery ||
          (meta.portada_url && !meta.portada_url.includes('_cover_titled') ? meta.portada_url : null) ||
          meta.portada_url ||
          null

        setCoverBaseUrl(baseResuelta)

        // Priorizar la rotulación síncrona recién guardada en localStorage (si existe) mezclada con servidor
        let rotulacionLocal = null
        try {
          const rawLocal =
            localStorage.getItem(`mep_cover_typo_${idProyecto}`) ||
            localStorage.getItem(`mep_portada_rotulacion_${idProyecto}`)
          if (rawLocal) rotulacionLocal = JSON.parse(rawLocal)
        } catch {}
        const rotulacionEfectiva = rotulacionLocal || meta.rotulacion || null
        setCoverRotulacionMeta(rotulacionEfectiva)

        const savedCanvas =
          meta.cover_canvas_json &&
          typeof meta.cover_canvas_json === 'object' &&
          Array.isArray(meta.cover_canvas_json.objects) &&
          meta.cover_canvas_json.objects.length > 0
            ? meta.cover_canvas_json
            : null

        setCoverPaginaVirtual({
          id: `cover_${idProyecto}`,
          numero: 0,
          esPortada: true,
          layout_template: 'blank',
          canvas_json: savedCanvas,
          coverConfig: {
            width: savedCanvas?.pageFormat?.width || dims.width,
            height: savedCanvas?.pageFormat?.height || dims.height,
            baseImageUrl: baseResuelta,
            rotulacion: rotulacionEfectiva,
          },
        })
      } catch {
        if (cancelado) return
        let rotulacionLocal = null
        try {
          const rawLocal =
            localStorage.getItem(`mep_cover_typo_${idProyecto}`) ||
            localStorage.getItem(`mep_portada_rotulacion_${idProyecto}`)
          if (rawLocal) rotulacionLocal = JSON.parse(rawLocal)
        } catch {}
        setCoverRotulacionMeta(rotulacionLocal)
        const dims = COVER_ASPECT_DIMS[aspectQuery] || COVER_ASPECT_DIMS['3:4']
        setCoverPaginaVirtual({
          id: `cover_${idProyecto}`,
          numero: 0,
          esPortada: true,
          layout_template: 'blank',
          canvas_json: null,
          coverConfig: {
            width: dims.width,
            height: dims.height,
            baseImageUrl: baseQuery,
            rotulacion: rotulacionLocal,
          },
        })
      }
    }
    cargarPortadaParaCanvas()
    return () => {
      cancelado = true
    }
  }, [esModoPortada, idProyecto, aspectQuery, baseQuery])

  // Sincronizar selector de formato cuando se carga una página con dimensiones guardadas
  useEffect(() => {
    if (!pageDims?.width || !pageDims?.height) return
    setCustomW(pageDims.width)
    setCustomH(pageDims.height)
    const match = FORMATOS_PAGINA.find(
      (f) => f.id !== 'personalizado' && f.width === pageDims.width && f.height === pageDims.height
    )
    setFormatoId(match ? match.id : 'personalizado')
  }, [pageDims?.width, pageDims?.height])

  // Auto-guardado cada 30 segundos (solo para páginas de capítulo, no sobrescribir páginas en modo portada)
  useEffect(() => {
    if (esModoPortada) return
    const autoSaveInterval = setInterval(() => {
      if (canvasRef.current && paginaActiva && idProyecto) {
        const canvasJSON = canvasRef.current.getCanvasJSON?.()
        if (canvasJSON) {
          const previewDataUrl = canvasRef.current.exportarDataURL?.(1.2) || null
          if (previewDataUrl) {
            setPreviewsLocales((prev) => ({ ...prev, [paginaActiva.id]: previewDataUrl }))
          }
          guardarCanvas(idProyecto, paginaActiva.id, canvasJSON, previewDataUrl)
        }
      }
    }, 30000)
    return () => clearInterval(autoSaveInterval)
  }, [esModoPortada, idProyecto, paginaActiva, guardarCanvas])

  // Capítulo activo actualizado desde la lista viva de Zustand
  const capActual = useMemo(() => {
    if (!capitulos?.length) return capituloActivo
    return capitulos.find((c) => c.id === capituloActivo?.id) || capituloActivo || capitulos[0]
  }, [capitulos, capituloActivo])

  const paginasCapitulo = useMemo(() => {
    return [...(capActual?.paginas || [])].sort((a, b) => (a.numero || 0) - (b.numero || 0))
  }, [capActual])

  const idxPaginaActual = useMemo(() => {
    if (!paginaActiva || !paginasCapitulo.length) return 0
    const idx = paginasCapitulo.findIndex((p) => p.id === paginaActiva.id)
    return idx >= 0 ? idx : 0
  }, [paginaActiva, paginasCapitulo])

  // ── Guardado Manual (página normal o Portada Oficial en modo cover) ──
  const handleGuardarPortadaOficial = async () => {
    if (!canvasRef.current || !idProyecto) return null
    setGuardandoPortadaOficial(true)
    setErrorPortada(null)
    setPortadaGuardadaOk(false)
    try {
      const dataUrl =
        canvasRef.current.exportCanvas?.(2) ||
        canvasRef.current.exportCanvas?.(1) ||
        canvasRef.current.exportarDataURL?.(1.5)
      if (!dataUrl) {
        throw new Error('No se pudo renderizar la portada en PNG desde el lienzo.')
      }
      const canvasJSON = canvasRef.current.getCanvasJSON?.() || null
      const extras = {
        cover_canvas_json: canvasJSON,
      }
      if (coverBaseUrl) {
        extras.portada_base_url = coverBaseUrl
      }
      if (coverRotulacionMeta) {
        extras.rotulacion = coverRotulacionMeta
      }
      await projectsAPI.actualizarPortada(idProyecto, dataUrl, extras)
      await cargarProyecto(idProyecto)
      setPortadaGuardadaOk(true)
      return { canvasJSON, dataUrl }
    } catch (err) {
      console.error('Error guardando portada oficial:', err)
      setErrorPortada(err.response?.data?.detail || err.message || 'Error al guardar la portada oficial.')
      return null
    } finally {
      setGuardandoPortadaOficial(false)
    }
  }

  const handleGuardarManual = async () => {
    if (esModoPortada) {
      return await handleGuardarPortadaOficial()
    }
    if (!canvasRef.current || !paginaActiva || !idProyecto) return null
    const canvasJSON = canvasRef.current.getCanvasJSON?.()
    if (!canvasJSON) return null
    const previewDataUrl = canvasRef.current.exportarDataURL?.(1.2) || null
    if (previewDataUrl) {
      setPreviewsLocales((prev) => ({ ...prev, [paginaActiva.id]: previewDataUrl }))
    }
    await guardarCanvas(idProyecto, paginaActiva.id, canvasJSON, previewDataUrl)
    return { canvasJSON, previewDataUrl }
  }

  // ── Abrir Modo Leer: guarda y renderiza preview real de la página activa primero ──
  const handleAbrirLector = async () => {
    await handleGuardarManual()
    setLectorAbierto(true)
  }

  // ── Cambio de Formato de Página ──
  const handleCambiarFormato = (nuevoId) => {
    setFormatoId(nuevoId)
    const preset = FORMATOS_PAGINA.find((f) => f.id === nuevoId)
    if (preset && nuevoId !== 'personalizado') {
      setCustomW(preset.width)
      setCustomH(preset.height)
      canvasRef.current?.redimensionarPagina?.(preset.width, preset.height, preset.id)
    }
  }

  const handleAplicarPersonalizado = () => {
    const w = Math.max(300, Math.min(3000, parseInt(customW, 10) || CANVAS_DIMENSIONES.width))
    const h = Math.max(300, Math.min(5000, parseInt(customH, 10) || CANVAS_DIMENSIONES.height))
    setCustomW(w)
    setCustomH(h)
    canvasRef.current?.redimensionarPagina?.(w, h, 'personalizado')
  }

  // ── Exportar PNG 1x / 2x / 3x ──
  const handleExportarPNG = () => {
    if (!canvasRef.current?.exportCanvas) return
    setExportando(true)
    try {
      const dataUrl = canvasRef.current.exportCanvas(exportScale)
      if (dataUrl) {
        const link = document.createElement('a')
        const nombreProy = (proyectoActivo?.nombre || 'manga').replace(/[^a-zA-Z0-9_-]/g, '_')
        const numPag = paginaActiva?.numero || 1
        link.download = esModoPortada
          ? `${nombreProy}_portada_${exportScale}x.png`
          : `${nombreProy}_pag${numPag}_${exportScale}x.png`
        link.href = dataUrl
        document.body.appendChild(link)
        link.click()
        document.body.removeChild(link)
        setExportOk(true)
        setTimeout(() => setExportOk(false), 1800)
      }
    } catch (err) {
      console.error('Error exportando PNG:', err)
    } finally {
      setExportando(false)
    }
  }

  // ── Restablecer página o portada ──
  const handleRestablecer = async () => {
    if (esModoPortada) {
      if (!window.confirm('¿Restablecer la portada a la ilustración base limpia? Se eliminarán textos y efectos añadidos en este lienzo.')) return
      const dims = COVER_ASPECT_DIMS[aspectQuery] || COVER_ASPECT_DIMS['3:4']
      canvasRef.current?.reconstruirFondoPortada?.(coverBaseUrl, dims.width, dims.height)
      return
    }
    if (!window.confirm('¿Restablecer esta página a su plantilla limpia? Se perderán los elementos actuales.')) return
    if (idProyecto && paginaActiva) {
      await purgarBorradores(idProyecto, paginaActiva.id)
    }
    setPageBgColor('#FFFFFF')
    canvasRef.current?.reconstruirPlantilla?.()
  }

  // ── Navegación Multipágina Real (Zona 5) ──
  const handleIrAPagina = async (paginaDestino, capituloDestino = capActual) => {
    if (!paginaDestino || !idProyecto || cambiandoPagina) return
    if (paginaDestino.id === paginaActiva?.id) return
    setCambiandoPagina(true)
    try {
      await handleGuardarManual()
      await cargarPagina(idProyecto, paginaDestino.id, capituloDestino)
      setObjetoSeleccionado(null)
    } finally {
      setCambiandoPagina(false)
    }
  }

  const handleNuevaPagina = async () => {
    if (!capActual || !idProyecto || cambiandoPagina) return
    setCambiandoPagina(true)
    try {
      await handleGuardarManual()
      const maxNum = paginasCapitulo.reduce((max, p) => Math.max(max, p.numero || 0), 0)
      const res = await crearPagina(idProyecto, capActual.id, {
        numero: maxNum + 1,
        layout_template: paginaActiva?.layout_template || 'grid_4_regular',
      })
      if (res?.exito && res.pagina) {
        const capActualizado = {
          ...capActual,
          paginas: [...paginasCapitulo, res.pagina],
        }
        await cargarPagina(idProyecto, res.pagina.id, capActualizado)
        setObjetoSeleccionado(null)
      }
    } finally {
      setCambiandoPagina(false)
    }
  }

  const handleDuplicarPagina = async () => {
    if (!capActual || !paginaActiva || !idProyecto || cambiandoPagina) return
    setCambiandoPagina(true)
    try {
      const guardadoActual = await handleGuardarManual()
      const maxNum = paginasCapitulo.reduce((max, p) => Math.max(max, p.numero || 0), 0)
      const res = await crearPagina(idProyecto, capActual.id, {
        numero: maxNum + 1,
        layout_template: paginaActiva.layout_template || 'grid_4_regular',
      })
      if (res?.exito && res.pagina) {
        if (guardadoActual?.canvasJSON) {
          await guardarCanvas(
            idProyecto,
            res.pagina.id,
            guardadoActual.canvasJSON,
            guardadoActual.previewDataUrl || null
          )
          if (guardadoActual.previewDataUrl) {
            setPreviewsLocales((prev) => ({ ...prev, [res.pagina.id]: guardadoActual.previewDataUrl }))
          }
        }
        const capActualizado = {
          ...capActual,
          paginas: [...paginasCapitulo, res.pagina],
        }
        await cargarPagina(idProyecto, res.pagina.id, capActualizado)
        setObjetoSeleccionado(null)
      }
    } finally {
      setCambiandoPagina(false)
    }
  }

  const handleSeleccionarTabRail = (tabId) => {
    if (tabIzquierda === tabId && drawerAbierto) {
      setDrawerAbierto(false)
    } else {
      setTabIzquierda(tabId)
      setDrawerAbierto(true)
    }
  }

  const formatearUltimoGuardado = () => {
    if (!ultimoGuardado) return ''
    const segs = Math.round((Date.now() - ultimoGuardado) / 1000)
    if (segs < 5) return 'Guardado'
    if (segs < 60) return `Hace ${segs}s`
    return `Hace ${Math.round(segs / 60)}m`
  }

  return (
    <div className="h-screen w-screen overflow-hidden flex flex-col bg-[var(--mep-bg)] text-[var(--mep-text)] transition-colors duration-300">
      <AiEngineFallbackBanner />

      {/* ══════════════════════════════════════════════════════════════════
          ZONA 1 — HEADER ESBELTO (h-12)
      ══════════════════════════════════════════════════════════════════ */}
      <header className="h-12 bg-[var(--mep-surface)] border-b border-[var(--mep-border)] px-3 flex items-center justify-between gap-2 flex-shrink-0 z-30 select-none">
        {/* Izquierda: ← Estudio + Proyecto + Formato de Página */}
        <div className="flex items-center gap-2 min-w-0">
          <button
            type="button"
            onClick={() => navigate(esModoPortada ? `/proyecto/${id}?tab=portada` : `/proyecto/${id}`)}
            className="h-8 px-2.5 rounded-lg bg-[var(--mep-bg)] hover:border-[var(--mep-accent)] border border-[var(--mep-border)] text-[var(--mep-text)] text-xs font-titulo font-bold flex items-center gap-1.5 cursor-pointer flex-shrink-0 transition-colors"
            title={esModoPortada ? 'Volver al Estudio de Portada' : 'Volver al Estudio del Proyecto'}
          >
            <ArrowLeft className="w-3.5 h-3.5 text-[var(--mep-accent)]" />
            <span>{esModoPortada ? 'Portada' : 'Estudio'}</span>
          </button>

          <div className="h-4 w-px bg-[var(--mep-border)] flex-shrink-0" />

          <span className="font-titulo text-sm font-black text-[var(--mep-text)] truncate max-w-[180px] hidden sm:inline">
            {proyectoActivo?.nombre || 'MEP Comic Studio'}
          </span>

          {esModoPortada && (
            <span className="px-2 py-0.5 rounded-full bg-[var(--mep-ai-bg)] border border-[var(--mep-ai-border)] text-[var(--mep-ai-text)] text-[10px] font-titulo font-bold flex items-center gap-1 shrink-0">
              <BookImage className="w-3 h-3" />
              <span>Modo Portada</span>
            </span>
          )}

          <div className="h-4 w-px bg-[var(--mep-border)] hidden sm:block flex-shrink-0" />

          {/* Selector de Formato de Página */}
          <div className="flex items-center gap-1.5 shrink-0">
            <select
              value={formatoId}
              onChange={(e) => handleCambiarFormato(e.target.value)}
              style={{ colorScheme: isDark ? 'dark' : 'light' }}
              className="h-7 min-w-[205px] w-auto shrink-0 px-2.5 rounded-lg border border-[var(--mep-border)] bg-[var(--mep-surface)] text-[var(--mep-text)] text-xs font-titulo font-semibold cursor-pointer outline-none focus:ring-1 focus:ring-[var(--mep-accent)]"
              title="Formato de página"
            >
              {FORMATOS_PAGINA.map((fmt) => {
                const wLabel = fmt.id === 'personalizado' ? (pageDims?.width || fmt.width) : fmt.width
                const hLabel = fmt.id === 'personalizado' ? (pageDims?.height || fmt.height) : fmt.height
                return (
                  <option
                    key={fmt.id}
                    value={fmt.id}
                    style={{ backgroundColor: 'var(--mep-surface)', color: 'var(--mep-text)' }}
                  >
                    {fmt.label || fmt.nombre} ({wLabel}×{hLabel})
                  </option>
                )
              })}
            </select>

            {formatoId === 'personalizado' && (
              <div className="flex items-center gap-1 text-[11px]">
                <input
                  type="number"
                  min={300}
                  max={3000}
                  value={customW}
                  onChange={(e) => setCustomW(e.target.value)}
                  onBlur={handleAplicarPersonalizado}
                  onKeyDown={(e) => e.key === 'Enter' && handleAplicarPersonalizado()}
                  className="w-14 h-7 px-1.5 rounded border border-[var(--mep-border)] bg-[var(--mep-bg)] text-[var(--mep-text)] font-mono text-[11px] text-center"
                  title="Ancho (px)"
                />
                <span className="text-[var(--mep-text-muted)]">×</span>
                <input
                  type="number"
                  min={300}
                  max={5000}
                  value={customH}
                  onChange={(e) => setCustomH(e.target.value)}
                  onBlur={handleAplicarPersonalizado}
                  onKeyDown={(e) => e.key === 'Enter' && handleAplicarPersonalizado()}
                  className="w-14 h-7 px-1.5 rounded border border-[var(--mep-border)] bg-[var(--mep-bg)] text-[var(--mep-text)] font-mono text-[11px] text-center"
                  title="Alto (px)"
                />
                <button
                  type="button"
                  onClick={handleAplicarPersonalizado}
                  className="h-7 px-2 rounded bg-[var(--mep-accent)] hover:opacity-90 text-[var(--mep-accent-text)] font-bold text-[10px] cursor-pointer"
                >
                  OK
                </button>
              </div>
            )}
          </div>
        </div>

        {/* Derecha: Deshacer / Rehacer + Guardar + Exportar PNG (1x/2x/3x) + Leer */}
        <div className="flex items-center gap-1.5 flex-shrink-0">
          {/* Deshacer / Rehacer */}
          <div className="flex items-center gap-0.5 bg-[var(--mep-bg)] border border-[var(--mep-border)] rounded-lg p-0.5">
            <button
              type="button"
              onClick={() => canvasRef.current?.deshacer?.()}
              disabled={!historial.puedeDeshacer}
              className="w-7 h-7 rounded-md flex items-center justify-center text-[var(--mep-text)] hover:bg-[var(--mep-surface)] disabled:opacity-35 cursor-pointer"
              title="Deshacer (Ctrl+Z)"
            >
              <Undo2 className="w-3.5 h-3.5" />
            </button>
            <button
              type="button"
              onClick={() => canvasRef.current?.rehacer?.()}
              disabled={!historial.puedeRehacer}
              className="w-7 h-7 rounded-md flex items-center justify-center text-[var(--mep-text)] hover:bg-[var(--mep-surface)] disabled:opacity-35 cursor-pointer"
              title="Rehacer (Ctrl+Y)"
            >
              <Redo2 className="w-3.5 h-3.5" />
            </button>
          </div>

          {/* Estado + Botón Guardar (o Guardar como Portada Oficial en ?mode=cover) */}
          {esModoPortada ? (
            <button
              type="button"
              onClick={handleGuardarPortadaOficial}
              disabled={!coverPaginaVirtual || guardandoPortadaOficial}
              className="h-8 px-3 rounded-lg bg-[var(--mep-accent)] hover:opacity-90 text-[var(--mep-accent-text)] text-xs font-titulo font-bold flex items-center gap-1.5 disabled:opacity-50 cursor-pointer transition-opacity shadow-sm"
              title="Renderiza el lienzo en alta resolución y lo guarda como Portada Oficial del proyecto"
            >
              {guardandoPortadaOficial ? (
                <Loader2 className="w-3.5 h-3.5 animate-spin" />
              ) : portadaGuardadaOk ? (
                <Check className="w-3.5 h-3.5" />
              ) : (
                <Save className="w-3.5 h-3.5" />
              )}
              <span>
                {guardandoPortadaOficial
                  ? 'Guardando Portada...'
                  : 'Guardar como Portada Oficial'}
              </span>
            </button>
          ) : (
            <button
              type="button"
              onClick={handleGuardarManual}
              disabled={!paginaActiva || guardando}
              className="h-8 px-3 rounded-lg bg-[var(--mep-bg)] hover:border-[var(--mep-accent)] border border-[var(--mep-border)] text-[var(--mep-text)] text-xs font-titulo font-bold flex items-center gap-1.5 disabled:opacity-50 cursor-pointer transition-colors"
              title="Guardar página"
            >
              {guardando ? (
                <Loader2 className="w-3.5 h-3.5 animate-spin text-[var(--mep-accent)]" />
              ) : (
                <Save className="w-3.5 h-3.5 text-[var(--mep-accent)]" />
              )}
              <span>{guardando ? 'Guardando...' : 'Guardar'}</span>
              {!guardando && ultimoGuardado && (
                <span className="text-[10px] text-[var(--mep-text-muted)] font-normal hidden xl:inline">
                  ({formatearUltimoGuardado()})
                </span>
              )}
            </button>
          )}

          {/* Selector de Escala + Exportar PNG */}
          <div className="flex items-center bg-[var(--mep-bg)] border border-[var(--mep-border)] rounded-lg overflow-hidden">
            <select
              value={exportScale}
              onChange={(e) => setExportScale(Number(e.target.value))}
              style={{ colorScheme: isDark ? 'dark' : 'light' }}
              className="h-8 px-1.5 bg-[var(--mep-bg)] text-[var(--mep-text)] font-mono text-[11px] font-bold border-r border-[var(--mep-border)] outline-none cursor-pointer"
              title="Resolución de exportación PNG"
            >
              <option value={1} style={{ backgroundColor: 'var(--mep-surface)', color: 'var(--mep-text)' }}>1×</option>
              <option value={2} style={{ backgroundColor: 'var(--mep-surface)', color: 'var(--mep-text)' }}>2×</option>
              <option value={3} style={{ backgroundColor: 'var(--mep-surface)', color: 'var(--mep-text)' }}>3×</option>
            </select>
            <button
              type="button"
              onClick={handleExportarPNG}
              disabled={(esModoPortada ? !coverPaginaVirtual : !paginaActiva) || exportando}
              className="h-8 px-2.5 bg-[var(--mep-accent)] hover:opacity-90 text-[var(--mep-accent-text)] text-xs font-titulo font-black flex items-center gap-1.5 disabled:opacity-50 cursor-pointer transition-opacity"
              title={`Exportar ${esModoPortada ? 'portada' : 'página'} en PNG ${exportScale}×`}
            >
              {exportOk ? <Check className="w-3.5 h-3.5" /> : <Download className="w-3.5 h-3.5" />}
              <span className="hidden md:inline">{exportOk ? 'Exportado' : 'Exportar PNG'}</span>
            </button>
          </div>

          {/* Leer */}
          <button
            type="button"
            onClick={handleAbrirLector}
            className="h-8 px-2.5 rounded-lg bg-[var(--mep-bg)] hover:border-[var(--mep-accent)] border border-[var(--mep-border)] text-[var(--mep-text)] text-xs font-titulo font-bold flex items-center gap-1.5 cursor-pointer transition-colors"
            title={t('reader.openReader') || 'Abrir Lector'}
          >
            <BookOpen className="w-3.5 h-3.5 text-[var(--mep-accent)]" />
            <span className="hidden sm:inline">Leer</span>
          </button>
        </div>
      </header>

      {/* ══════════════════════════════════════════════════════════════════
          ZONA 2 — BARRA CONTEXTUAL SUPERIOR DINÁMICA (h-11)
      ══════════════════════════════════════════════════════════════════ */}
      <ContextualTopBar
        objetoSeleccionado={objetoSeleccionado}
        canvasRef={canvasRef}
        snappingActivo={Boolean(snappingConfig.guiasInteligentes)}
        onToggleSnapping={() =>
          setSnappingConfig((prev) => ({
            ...prev,
            guiasInteligentes: !prev.guiasInteligentes,
          }))
        }
        pageBgColor={pageBgColor}
        onPageBgColorChange={setPageBgColor}
        onRestablecer={handleRestablecer}
      />

      {/* ══════════════════════════════════════════════════════════════════
          FILA CENTRAL — ZONA 3 (Rail + Cajón Colapsable) + ZONA 4 (Lienzo)
      ══════════════════════════════════════════════════════════════════ */}
      <div className="flex-1 flex overflow-hidden min-h-0">
        {/* Rail Izquierdo Fijo (w-16) */}
        <aside className="w-16 bg-[var(--mep-surface)] border-r border-[var(--mep-border)] flex flex-col items-center py-2 gap-1 flex-shrink-0 z-20 select-none">
          {RAIL_TABS.map((tab) => {
            const Icon = tab.icon
            const activo = drawerAbierto && tabIzquierda === tab.id
            return (
              <button
                key={tab.id}
                type="button"
                onClick={() => handleSeleccionarTabRail(tab.id)}
                title={tab.label}
                className={`w-14 py-2 px-1 rounded-xl flex flex-col items-center justify-center gap-1 transition-all cursor-pointer ${
                  activo
                    ? 'bg-[var(--mep-accent)] text-[var(--mep-accent-text)] font-black shadow-sm'
                    : 'text-[var(--mep-text-muted)] hover:text-[var(--mep-text)] hover:bg-[var(--mep-bg)]'
                }`}
              >
                <Icon className="w-4 h-4" />
                <span className="text-[10px] leading-none font-titulo truncate max-w-full">
                  {tab.label}
                </span>
              </button>
            )
          })}

          <div className="mt-auto pt-2 border-t border-[var(--mep-border)] w-10 flex justify-center">
            <button
              type="button"
              onClick={() => setDrawerAbierto((v) => !v)}
              className="w-9 h-9 rounded-xl bg-[var(--mep-bg)] hover:border-[var(--mep-accent)] border border-[var(--mep-border)] text-[var(--mep-text-muted)] hover:text-[var(--mep-text)] flex items-center justify-center cursor-pointer transition-colors"
              title={drawerAbierto ? 'Colapsar cajón para ampliar lienzo' : 'Expandir cajón de recursos'}
            >
              {drawerAbierto ? <ChevronLeft className="w-4 h-4" /> : <ChevronRight className="w-4 h-4" />}
            </button>
          </div>
        </aside>

        {/* Cajón Izquierdo Colapsable (w-72) */}
        {drawerAbierto && (
          <section className="w-72 bg-[var(--mep-surface)] border-r border-[var(--mep-border)] flex flex-col flex-shrink-0 overflow-hidden relative z-10">
            <div className="flex-1 overflow-hidden flex flex-col min-h-0 mep-scroll-stable">
              {tabIzquierda === 'plantillas' && (
                <TemplatesSidebar
                  canvasRef={canvasRef}
                  pageDims={pageDims}
                  plantillaActivaId={paginaActiva?.layout_template}
                  onAplicarPlantilla={(plantilla) => {
                    canvasRef.current?.aplicarPlantillaDesdeJson?.(plantilla)
                  }}
                />
              )}

              {tabIzquierda === 'vinetas' && (
                <VinetasCapituloPanel
                  canvasRef={canvasRef}
                  onInsertarImagen={(url) => {
                    canvasRef.current?.insertarImagenCanva?.(url)
                  }}
                />
              )}

              {tabIzquierda === 'bocadillos' && (
                <BalloonsSidebar
                  canvasRef={canvasRef}
                  onInsertarBocadillo={(preset, texto) => {
                    if (preset?.id) {
                      canvasRef.current?.insertarBocadilloVectorial?.(preset.id, texto)
                    }
                  }}
                />
              )}

              {tabIzquierda === 'texto' && <TextTitlesPanel canvasRef={canvasRef} />}

              {tabIzquierda === 'efectos_sfx' && (
                <EfectosYSFXPanel
                  canvasRef={canvasRef}
                  onActualizar={handleGuardarManual}
                  onInsertarSFX={(sfx) => {
                    canvasRef.current?.insertarSFX?.(sfx)
                  }}
                />
              )}

              {tabIzquierda === 'capas' && (
                <LayersPanel
                  canvas={canvasRef.current?.getFabricCanvas?.()}
                  onActualizar={handleGuardarManual}
                />
              )}
            </div>
          </section>
        )}

        {/* ZONA 4 — ÁREA DE TRABAJO CENTRAL (Auto-Fit, Smart Snapping, Atajos, DnD) */}
        <main className="flex-1 overflow-hidden relative min-w-0 bg-[var(--mep-bg)]">
          {esModoPortada && (portadaGuardadaOk || errorPortada) && (
            <div className="absolute top-3 left-1/2 -translate-x-1/2 z-30 flex items-center gap-3 px-4 py-2 rounded-xl shadow-xl border backdrop-blur-md text-xs font-titulo font-semibold bg-[var(--mep-surface)] border-[var(--mep-border)] text-[var(--mep-text)]">
              {errorPortada ? (
                <span className="text-red-500">{errorPortada}</span>
              ) : (
                <>
                  <Check className="w-4 h-4 text-[var(--mep-accent)] shrink-0" />
                  <span>Portada Oficial guardada con su proyecto editable.</span>
                  <button
                    type="button"
                    onClick={() => navigate(`/proyecto/${id}?tab=portada`)}
                    className="px-2.5 py-1 rounded-lg bg-[var(--mep-accent)] hover:opacity-90 text-[var(--mep-accent-text)] font-bold cursor-pointer transition-opacity"
                  >
                    Volver a Portada →
                  </button>
                </>
              )}
            </div>
          )}

          {!(esModoPortada ? coverPaginaVirtual : paginaActiva) ? (
            <div className="flex items-center justify-center h-full bg-[var(--mep-bg)]">
              <div className="text-center p-6">
                <div className="w-14 h-14 rounded-2xl bg-[var(--mep-surface)] flex items-center justify-center mx-auto mb-3 border border-[var(--mep-border)]">
                  {esModoPortada ? (
                    <BookImage className="w-7 h-7 text-[var(--mep-accent)]" />
                  ) : (
                    <BookOpen className="w-7 h-7 text-[var(--mep-accent)]" />
                  )}
                </div>
                <p className="font-titulo text-base text-[var(--mep-text)] font-bold mb-1">
                  {esModoPortada
                    ? 'Preparando lienzo de Portada Oficial...'
                    : (t('editor.selectPage') || 'Cargando lienzo de página...')}
                </p>
                <p className="text-[var(--mep-text-muted)] text-xs max-w-xs mx-auto">
                  {esModoPortada
                    ? 'Cargando tu ilustración base y las capas editoriales guardadas.'
                    : (t('editor.selectPageDesc') || 'Preparando la estructura de capítulos y páginas de tu proyecto.')}
                </p>
              </div>
            </div>
          ) : (
            <MangaCanvas
              ref={canvasRef}
              paginaActiva={esModoPortada ? coverPaginaVirtual : paginaActiva}
              plantillaActiva={esModoPortada ? 'blank' : (paginaActiva?.layout_template || 'grid_4_regular')}
              herramientaActiva={herramientaActiva}
              zoom={zoom}
              onZoomChange={setZoom}
              onGuardar={handleGuardarManual}
              onHistorialCambio={setHistorial}
              snappingConfig={snappingConfig}
              onObjetoSeleccionadoChange={setObjetoSeleccionado}
              onPageDimsChange={setPageDims}
              onHerramientaChange={setHerramientaActiva}
            />
          )}
        </main>
      </div>

      {/* ══════════════════════════════════════════════════════════════════
          ZONA 5 — BARRA INFERIOR ESTILO CANVA (h-10)
      ══════════════════════════════════════════════════════════════════ */}
      <footer className="h-10 bg-[var(--mep-surface)] border-t border-[var(--mep-border)] px-3 flex items-center justify-between gap-3 flex-shrink-0 z-20 select-none">
        {/* Izquierda: Navegación Multipágina Real (o barra de estado de Portada en ?mode=cover) */}
        {esModoPortada ? (
          <div className="flex items-center gap-2 min-w-0">
            <span className="inline-flex items-center gap-1.5 text-[11px] font-titulo font-bold text-[var(--mep-accent)]">
              <BookImage className="w-3.5 h-3.5" />
              <span>Editando Portada Oficial (Canvas v3)</span>
            </span>
            <button
              type="button"
              onClick={() => navigate(`/proyecto/${id}?tab=portada`)}
              className="h-7 px-2.5 rounded-lg bg-[var(--mep-bg)] hover:border-[var(--mep-accent)] border border-[var(--mep-border)] text-[var(--mep-text)] text-[11px] font-titulo font-semibold cursor-pointer transition-colors"
            >
              Volver a Portada
            </button>
          </div>
        ) : (
          <div className="flex items-center gap-1.5 min-w-0">
            {capitulos.length > 1 && (
              <select
                value={capActual?.id || ''}
                onChange={(e) => {
                  const cap = capitulos.find((c) => String(c.id) === e.target.value)
                  if (cap?.paginas?.length) {
                    handleIrAPagina(cap.paginas[0], cap)
                  }
                }}
                style={{ colorScheme: isDark ? 'dark' : 'light' }}
                className="h-7 px-2 rounded-lg border border-[var(--mep-border)] bg-[var(--mep-bg)] text-[var(--mep-text)] text-[11px] font-titulo font-semibold cursor-pointer max-w-[140px]"
                title="Cambiar capítulo"
              >
                {capitulos.map((c) => (
                  <option
                    key={c.id}
                    value={c.id}
                    style={{ backgroundColor: 'var(--mep-surface)', color: 'var(--mep-text)' }}
                  >
                    Cap. {c.numero}{c.titulo ? ` — ${c.titulo}` : ''}
                  </option>
                ))}
              </select>
            )}

            <div className="flex items-center bg-[var(--mep-bg)] border border-[var(--mep-border)] rounded-lg p-0.5">
              <button
                type="button"
                disabled={cambiandoPagina || idxPaginaActual <= 0}
                onClick={() => handleIrAPagina(paginasCapitulo[idxPaginaActual - 1])}
                className="w-6 h-6 rounded flex items-center justify-center text-[var(--mep-text)] hover:bg-[var(--mep-surface)] disabled:opacity-35 cursor-pointer"
                title="Página anterior"
              >
                <ChevronLeft className="w-3.5 h-3.5" />
              </button>
              <span className="px-2.5 text-[11px] font-titulo font-bold text-[var(--mep-text)] whitespace-nowrap">
                Página {paginasCapitulo.length > 0 ? idxPaginaActual + 1 : 1} / {Math.max(1, paginasCapitulo.length)}
              </span>
              <button
                type="button"
                disabled={cambiandoPagina || idxPaginaActual >= paginasCapitulo.length - 1}
                onClick={() => handleIrAPagina(paginasCapitulo[idxPaginaActual + 1])}
                className="w-6 h-6 rounded flex items-center justify-center text-[var(--mep-text)] hover:bg-[var(--mep-surface)] disabled:opacity-35 cursor-pointer"
                title="Página siguiente"
              >
                <ChevronRight className="w-3.5 h-3.5" />
              </button>
            </div>

            <button
              type="button"
              disabled={cambiandoPagina || !capActual}
              onClick={handleNuevaPagina}
              className="h-7 px-2.5 rounded-lg bg-[var(--mep-bg)] hover:bg-[var(--mep-accent)] hover:text-[var(--mep-accent-text)] border border-[var(--mep-border)] text-[var(--mep-text)] text-[11px] font-titulo font-bold flex items-center gap-1 disabled:opacity-40 cursor-pointer transition-colors"
              title="Añadir nueva página al capítulo activo"
            >
              <Plus className="w-3.5 h-3.5" />
              <span>Página</span>
            </button>

            <button
              type="button"
              disabled={cambiandoPagina || !paginaActiva || !capActual}
              onClick={handleDuplicarPagina}
              className="h-7 px-2.5 rounded-lg bg-[var(--mep-bg)] hover:border-[var(--mep-accent)] border border-[var(--mep-border)] text-[var(--mep-text)] text-[11px] font-titulo font-semibold flex items-center gap-1 disabled:opacity-40 cursor-pointer transition-colors"
              title="Duplicar la página actual con todo su diseño"
            >
              <CopyPlus className="w-3.5 h-3.5 text-[var(--mep-accent)]" />
              <span className="hidden sm:inline">Duplicar Página</span>
            </button>
          </div>
        )}

        {/* Derecha: Slider Continuo de Zoom (25%-200%) + % + Ajustar (Auto-Fit) */}
        <div className="flex items-center gap-2 flex-shrink-0">
          <span className="text-[10px] font-mono text-[var(--mep-text-muted)] hidden md:inline">
            {pageDims?.width || CANVAS_DIMENSIONES.width}×{pageDims?.height || CANVAS_DIMENSIONES.height}px
          </span>
          <input
            type="range"
            min={25}
            max={200}
            step={5}
            value={Math.round(zoom * 100)}
            onChange={(e) => setZoom(Number(e.target.value) / 100)}
            style={{ accentColor: 'var(--mep-accent)' }}
            className="w-24 sm:w-32 cursor-pointer"
            title="Zoom del lienzo (25% – 200%)"
          />
          <span className="font-mono text-[11px] font-bold text-[var(--mep-text)] w-10 text-right">
            {Math.round(zoom * 100)}%
          </span>
          <button
            type="button"
            onClick={() => canvasRef.current?.ajustarVistaAutoFit?.()}
            className="h-7 px-2.5 rounded-lg bg-[var(--mep-bg)] hover:bg-[var(--mep-accent)] hover:text-[var(--mep-accent-text)] border border-[var(--mep-border)] text-[var(--mep-text)] text-[11px] font-titulo font-bold flex items-center gap-1 cursor-pointer transition-colors"
            title="Ajustar página completa en pantalla (Auto-Fit)"
          >
            <Maximize2 className="w-3 h-3" />
            <span>Ajustar</span>
          </button>
        </div>
      </footer>

      {/* ── Modal del Lector Interactivo ── */}
      {lectorAbierto && proyectoActivo && (
        <ComicReaderModal
          abierto={lectorAbierto}
          onCerrar={() => setLectorAbierto(false)}
          proyecto={proyectoActivo}
          capituloInicialId={capActual?.id || null}
          paginaInicialNumero={paginaActiva?.numero || 1}
          previewsLocales={previewsLocales}
        />
      )}
    </div>
  )
}

export default function Editor() {
  return (
    <ErrorBoundary>
      <EditorContent />
    </ErrorBoundary>
  )
}
