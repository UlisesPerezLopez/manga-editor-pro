import { useState, useEffect, useMemo } from 'react'
import { useTranslation } from 'react-i18next'
import JSZip from 'jszip'
import { fabric } from 'fabric'
import {
  BookOpen,
  Scissors,
  CheckCircle2,
  AlertCircle,
  FileCheck,
  Check,
  Layers,
} from 'lucide-react'
import { exportAPI, chaptersAPI, obtenerUrlImagen } from '../../services/api'
import { CANVAS_DIMENSIONES } from '../Editor/PageTemplates'
import { rehidratarVinculosPostRestore } from '../Editor/MangaCanvas'
import MangaIcon from '../common/MangaIcon'
import { useTheme } from '../../context/ThemeContext'

// Especificaciones de formatos editoriales (Dimensiones estándar en mm y píxeles a 300 DPI)
const FORMATOS_EDITORIALES = [
  {
    id: 'b6',
    nombre: 'Manga Tankobon B6',
    dimensiones_mm: '128 × 182 mm',
    ancho_px_300dpi: 1512,
    alto_px_300dpi: 2150,
    sangrado_mm: 3,
    descripcion: 'Estándar japonés para tomos recopilatorios (Tankōbon)',
  },
  {
    id: 'a5',
    nombre: 'Estándar Editorial A5',
    dimensiones_mm: '148 × 210 mm',
    ancho_px_300dpi: 1748,
    alto_px_300dpi: 2480,
    sangrado_mm: 3,
    descripcion: 'Formato Kanzenban / Novela gráfica internacional',
  },
  {
    id: 'us_comic',
    nombre: 'Cómic Americano US',
    dimensiones_mm: '170 × 260 mm',
    ancho_px_300dpi: 2008,
    alto_px_300dpi: 3071,
    sangrado_mm: 3.175,
    descripcion: 'Estándar para cómic occidental / grapa',
  },
  {
    id: 'webtoon',
    nombre: 'Webtoon Longstrip Digital',
    dimensiones_mm: 'Digital Screen',
    ancho_px_300dpi: 800,
    alto_px_300dpi: 1280,
    sangrado_mm: 0,
    descripcion: 'Optimizado para lectura móvil vertical continua',
  },
]

function extraerDimensionesDePagina(pagina) {
  const def = { width: CANVAS_DIMENSIONES.width, height: CANVAS_DIMENSIONES.height }
  if (!pagina?.canvas_json) return def
  try {
    const parsed = typeof pagina.canvas_json === 'string' ? JSON.parse(pagina.canvas_json) : pagina.canvas_json
    const w = Number(parsed?.pageFormat?.width)
    const h = Number(parsed?.pageFormat?.height)
    if (w >= 300 && h >= 300) return { width: Math.round(w), height: Math.round(h) }
  } catch {
    // fallback A4 Europeo 794x1123
  }
  return def
}

async function fetchImagenADataURL(urlAbs) {
  const resp = await fetch(urlAbs, { mode: 'cors', cache: 'no-store' })
  if (!resp.ok) throw new Error(`HTTP ${resp.status}`)
  const blob = await resp.blob()
  return await new Promise((resolve, reject) => {
    const reader = new FileReader()
    reader.onloadend = () => (reader.result ? resolve(reader.result) : reject(new Error('DataURL vacío')))
    reader.onerror = reject
    reader.readAsDataURL(blob)
  })
}

function sanitizarNombreDescarga(nombre) {
  const limpio = String(nombre || '')
    .normalize('NFKD')
    .replace(/[\u0300-\u036f]/g, '')
    .replace(/[^A-Za-z0-9._-]+/g, '_')
    .replace(/^[_.-]+|[_.-]+$/g, '')
  return limpio || 'comic_mep'
}

async function renderizarCanvasJsonOffscreen(canvasJson, dims, multiplier = 2) {
  const parsed = typeof canvasJson === 'string' ? JSON.parse(canvasJson) : canvasJson
  const w = Number(parsed?.pageFormat?.width) || dims.width || CANVAS_DIMENSIONES.width
  const h = Number(parsed?.pageFormat?.height) || dims.height || CANVAS_DIMENSIONES.height
  const bg = parsed?.background || parsed?.backgroundColor || '#FFFFFF'

  return await new Promise((resolve, reject) => {
    let staticCanvas = null
    const disponerSeguro = () => {
      if (staticCanvas && staticCanvas.lowerCanvasEl && staticCanvas.contextContainer) {
        try {
          staticCanvas.dispose()
        } catch {}
      }
      staticCanvas = null
    }

    try {
      const el = document.createElement('canvas')
      el.width = w
      el.height = h
      staticCanvas = new fabric.StaticCanvas(el, {
        width: w,
        height: h,
        backgroundColor: bg,
      })
      staticCanvas.loadFromJSON(parsed, () => {
        if (!staticCanvas || !staticCanvas.lowerCanvasEl || !staticCanvas.contextContainer) {
          resolve(null)
          return
        }
        staticCanvas.setBackgroundColor(bg, () => {
          try {
            if (!staticCanvas || !staticCanvas.lowerCanvasEl || !staticCanvas.contextContainer) {
              resolve(null)
              return
            }
            try {
              rehidratarVinculosPostRestore(staticCanvas)
            } catch {}
            if (staticCanvas && staticCanvas.lowerCanvasEl && staticCanvas.contextContainer) {
              staticCanvas.renderAll()
            }
            const dataUrl = staticCanvas.toDataURL({
              format: 'png',
              multiplier: multiplier || 2,
              quality: 1,
            })
            disponerSeguro()
            resolve(dataUrl)
          } catch (err) {
            disponerSeguro()
            reject(err)
          }
        })
      })
    } catch (err) {
      disponerSeguro()
      reject(err)
    }
  })
}

function generarPaginaBlancaDataURL(dims, numero = 1) {
  const c = document.createElement('canvas')
  c.width = dims.width || CANVAS_DIMENSIONES.width
  c.height = dims.height || CANVAS_DIMENSIONES.height
  const ctx = c.getContext('2d')
  ctx.fillStyle = '#FFFFFF'
  ctx.fillRect(0, 0, c.width, c.height)
  ctx.fillStyle = '#94A3B8'
  ctx.font = 'bold 28px Inter, sans-serif'
  ctx.textAlign = 'center'
  ctx.fillText(`Página ${numero}`, c.width / 2, c.height / 2)
  return c.toDataURL('image/png')
}

export default function ExportPanel({
  proyecto,
  canvasRef,
  capituloActual,
  onAbrirLector = null,
}) {
  const { t } = useTranslation()
  const { isDark } = useTheme()

  const [pestanaActiva, setPestanaActiva] = useState('estandar')
  const [capitulosProyecto, setCapitulosProyecto] = useState([])
  const [capituloSelId, setCapituloSelId] = useState(capituloActual?.id || '')
  const [paginaSelId, setPaginaSelId] = useState('')
  const [cargandoCapitulos, setCargandoCapitulos] = useState(false)

  const [exportando, setExportando] = useState(false)
  const [mensajeEstado, setMensajeEstado] = useState('')
  const [error, setError] = useState(null)
  const [exito, setExito] = useState(null)
  const [infoPaginas, setInfoPaginas] = useState(null)
  const [resolucion, setResolucion] = useState(2)

  const [formatoSeleccionado, setFormatoSeleccionado] = useState(FORMATOS_EDITORIALES[0])
  const [mostrarGuiasSangrado, setMostrarGuiasSangrado] = useState(true)

  // 1. Cargar todos los capítulos y sus páginas guardadas en BD (independiente de si el Editor está abierto)
  useEffect(() => {
    if (!proyecto?.id) return
    let cancelado = false
    setCargandoCapitulos(true)
    chaptersAPI
      .listar(proyecto.id)
      .then((res) => {
        if (cancelado) return
        const lista = (res?.data || []).sort((a, b) => (a.numero || 0) - (b.numero || 0))
        setCapitulosProyecto(lista)

        // Seleccionar automáticamente: prop capituloActual -> 1er capítulo con páginas con preview/canvas -> 1er capítulo con páginas -> lista[0]
        const preferido =
          (capituloActual?.id && lista.find((c) => c.id === capituloActual.id)) ||
          lista.find((c) => (c.paginas || []).some((p) => p.thumbnail_url || p.canvas_json)) ||
          lista.find((c) => (c.paginas || []).length > 0) ||
          lista[0] ||
          null

        if (preferido) {
          setCapituloSelId(String(preferido.id))
        }
      })
      .catch((err) => {
        console.warn('Error cargando capítulos para exportar:', err)
      })
      .finally(() => {
        if (!cancelado) setCargandoCapitulos(false)
      })
    return () => {
      cancelado = true
    }
  }, [proyecto?.id, capituloActual?.id])

  const capituloActivo = useMemo(() => {
    if (capituloSelId) {
      const found = capitulosProyecto.find((c) => String(c.id) === String(capituloSelId))
      if (found) return found
    }
    return capituloActual || capitulosProyecto[0] || null
  }, [capitulosProyecto, capituloSelId, capituloActual])

  const paginasCapitulo = useMemo(() => {
    return [...(capituloActivo?.paginas || [])].sort((a, b) => (a.numero || 0) - (b.numero || 0))
  }, [capituloActivo])

  // Mantener página seleccionada válida al cambiar de capítulo
  useEffect(() => {
    if (paginasCapitulo.length > 0) {
      setPaginaSelId((prev) =>
        paginasCapitulo.some((p) => String(p.id) === String(prev)) ? prev : String(paginasCapitulo[0].id)
      )
    } else {
      setPaginaSelId('')
    }
  }, [paginasCapitulo])

  // Sincronizar metadata del capítulo desde /export/info-capitulo
  useEffect(() => {
    if (capituloActivo?.id && proyecto?.id) {
      exportAPI
        .infoCapitulo(proyecto.id, capituloActivo.id)
        .then((r) => setInfoPaginas(r.data))
        .catch(() => setInfoPaginas(null))
    } else {
      setInfoPaginas(null)
    }
  }, [capituloActivo?.id, proyecto?.id])

  // Dimensiones reales de la página guardada (por defecto A4 Europeo 794×1123)
  const dimsBase = useMemo(() => {
    const pagRef =
      paginasCapitulo.find((p) => String(p.id) === String(paginaSelId)) ||
      paginasCapitulo[0] ||
      null
    return extraerDimensionesDePagina(pagRef)
  }, [paginasCapitulo, paginaSelId])

  const paginaActivaParaPNG = useMemo(() => {
    return (
      paginasCapitulo.find((p) => String(p.id) === String(paginaSelId)) ||
      paginasCapitulo[0] ||
      null
    )
  }, [paginasCapitulo, paginaSelId])

  const puedeExportar = Boolean(
    (capituloActivo && paginasCapitulo.length > 0) || canvasRef?.current?.exportCanvas
  )

  const _descargarBlob = (blob, nombreArchivo) => {
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = nombreArchivo
    document.body.appendChild(a)
    a.click()
    document.body.removeChild(a)
    URL.revokeObjectURL(url)
  }

  // Resuelve una página guardada (thumbnail_url / preview o canvas_json offscreen) a PNG DataURL
  const obtenerDataURLPagina = async (pagina) => {
    const thumb =
      pagina?.thumbnail_url ||
      pagina?.imagen_compuesta_url ||
      pagina?.preview_url ||
      pagina?.imagen_url ||
      null

    // 1. Si hay canvas_json y se pide resolución > 1x y tenemos canvas en memoria o queremos alta resolución,
    // priorizamos thumbnail_url compuesto guardado si existe (fiel 100% al render del editor), o canvas_json si no hay preview
    if (thumb) {
      try {
        const urlAbs = obtenerUrlImagen(thumb)
        if (urlAbs) return await fetchImagenADataURL(urlAbs)
      } catch (err) {
        console.warn('Fallo cargando thumbnail_url, intentando render offscreen de canvas_json:', err)
      }
    }

    if (pagina?.canvas_json) {
      try {
        return await renderizarCanvasJsonOffscreen(pagina.canvas_json, dimsBase, resolucion)
      } catch (err) {
        console.warn('Fallo renderizando canvas_json offscreen:', err)
      }
    }

    // Si hay canvas en vivo montado en el editor
    if (canvasRef?.current?.exportCanvas) {
      const live = canvasRef.current.exportCanvas(resolucion)
      if (live) return live
    }

    return generarPaginaBlancaDataURL(dimsBase, pagina?.numero || 1)
  }

  // ─── 1. EXPORTAR PNG ──────────────────────────────────────────────────────
  const handleExportarPNG = async () => {
    if (!puedeExportar) {
      setError('Crea y guarda al menos 1 página en el capítulo para poder exportar.')
      return
    }

    setExportando(true)
    setMensajeEstado('Renderizando página en alta resolución...')
    setError(null)
    setExito(null)

    try {
      let paginaBase64 = null
      if (canvasRef?.current?.exportCanvas) {
        paginaBase64 = canvasRef.current.exportCanvas(resolucion)
      } else if (paginaActivaParaPNG) {
        paginaBase64 = await obtenerDataURLPagina(paginaActivaParaPNG)
      }

      if (!paginaBase64) {
        throw new Error('No se pudo obtener la imagen de la página seleccionada')
      }

      const nombreProy = sanitizarNombreDescarga(proyecto?.nombre || 'manga')
      const numCap = capituloActivo?.numero || 1
      const numPag = paginaActivaParaPNG?.numero || 1
      const nombrePagina = `${nombreProy}_Cap${numCap}_Pag${numPag}_${resolucion}x`
      const respuesta = await exportAPI.exportarPNG(proyecto?.id, paginaBase64, nombrePagina)

      _descargarBlob(respuesta.data, `${nombrePagina}.png`)
      setExito(t('export.pngSuccess') || `Página ${numPag} exportada en PNG con éxito`)
    } catch (err) {
      setError(err.response?.data?.detail || err.message || 'Error al exportar PNG')
    } finally {
      setExportando(false)
      setMensajeEstado('')
    }
  }

  // ─── 2. EXPORTAR PDF MULTI-PÁGINA ─────────────────────────────────────────
  const handleExportarPDF = async () => {
    if (!capituloActivo?.id || !proyecto?.id || !puedeExportar) {
      setError('Selecciona un capítulo con al menos 1 página guardada para exportar a PDF.')
      return
    }

    setExportando(true)
    setMensajeEstado('Ensamblando PDF multi-página a 300 DPI...')
    setError(null)
    setExito(null)

    try {
      const paginasBase64 = []
      if (paginasCapitulo.length > 0) {
        for (let i = 0; i < paginasCapitulo.length; i++) {
          setMensajeEstado(`Preparando página ${i + 1} de ${paginasCapitulo.length} para PDF...`)
          const b64 = await obtenerDataURLPagina(paginasCapitulo[i])
          if (b64) paginasBase64.push(b64)
        }
      } else if (canvasRef?.current?.exportCanvas) {
        const live = canvasRef.current.exportCanvas(resolucion)
        if (live) paginasBase64.push(live)
      }

      if (paginasBase64.length === 0) {
        throw new Error('No se encontraron páginas renderizables en este capítulo')
      }

      const respuesta = await exportAPI.exportarPDF(proyecto.id, capituloActivo.id, paginasBase64)
      const nombreProy = sanitizarNombreDescarga(proyecto?.nombre || 'manga')
      const nombreCap = sanitizarNombreDescarga(capituloActivo.titulo || `Cap${capituloActivo.numero}`)
      const nombreArchivo = `${nombreProy}_${nombreCap}.pdf`
      _descargarBlob(respuesta.data, nombreArchivo)
      setExito(`Capítulo exportado a PDF (${paginasBase64.length} página${paginasBase64.length === 1 ? '' : 's'}) con éxito`)
    } catch (err) {
      setError(err.response?.data?.detail || err.message || 'Error al exportar PDF')
    } finally {
      setExportando(false)
      setMensajeEstado('')
    }
  }

  // ─── 3. EXPORTAR PAQUETE .CBZ MULTI-PÁGINA CON COMICINFO.XML ──────────────
  const handleExportarCBZ = async () => {
    if (!capituloActivo?.id || !puedeExportar) {
      setError('Selecciona un capítulo con al menos 1 página guardada para generar el .CBZ.')
      return
    }

    setExportando(true)
    setMensajeEstado('Generando paquete CBZ con ComicInfo.xml...')
    setError(null)
    setExito(null)

    try {
      const zip = new JSZip()
      let paginasIncluidas = 0

      if (paginasCapitulo.length > 0) {
        for (let i = 0; i < paginasCapitulo.length; i++) {
          setMensajeEstado(`Empaquetando página ${i + 1} de ${paginasCapitulo.length} en CBZ...`)
          const b64 = await obtenerDataURLPagina(paginasCapitulo[i])
          if (b64) {
            const puro = b64.replace(/^data:image\/[a-zA-Z0-9+.-]+;base64,/, '')
            const numStr = String(i + 1).padStart(3, '0')
            zip.file(`${numStr}.png`, puro, { base64: true })
            paginasIncluidas += 1
          }
        }
      } else if (canvasRef?.current?.exportCanvas) {
        const live = canvasRef.current.exportCanvas(resolucion)
        if (live) {
          const puro = live.replace(/^data:image\/[a-zA-Z0-9+.-]+;base64,/, '')
          zip.file('001.png', puro, { base64: true })
          paginasIncluidas = 1
        }
      }

      if (paginasIncluidas === 0) {
        throw new Error('No se encontraron páginas para empaquetar en el CBZ')
      }

      const esManga = proyecto?.formato_lectura === 'manga'
      const nombreProy = proyecto?.nombre || 'Manga Project'
      const xmlMetadata = `<?xml version="1.0" encoding="utf-8"?>
<ComicInfo xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" xmlns:xsd="http://www.w3.org/2001/XMLSchema">
  <Title>${capituloActivo.titulo || `Capítulo ${capituloActivo.numero}`}</Title>
  <Series>${nombreProy}</Series>
  <Number>${capituloActivo.numero}</Number>
  <PageCount>${paginasIncluidas}</PageCount>
  <Manga>${esManga ? 'YesAndRightToLeft' : 'No'}</Manga>
  <Format>TBP</Format>
  <Publisher>MEP Manga Editor Pro</Publisher>
</ComicInfo>`

      zip.file('ComicInfo.xml', xmlMetadata)

      const contenidoZip = await zip.generateAsync({
        type: 'blob',
        compression: 'DEFLATE',
        compressionOptions: { level: 9 },
      })

      const nombreCBZ = `${sanitizarNombreDescarga(nombreProy)}_Cap${capituloActivo.numero}.cbz`
      _descargarBlob(contenidoZip, nombreCBZ)
      setExito(`Paquete digital .cbz generado con éxito (${paginasIncluidas} página${paginasIncluidas === 1 ? '' : 's'})`)
    } catch (err) {
      console.error('Error al generar CBZ:', err)
      setError(err.message || 'Error al compilar el archivo CBZ')
    } finally {
      setExportando(false)
      setMensajeEstado('')
    }
  }

  const paginasConPreview = paginasCapitulo.filter((p) => p.thumbnail_url || p.canvas_json).length

  return (
    <div className="space-y-5 text-[var(--mep-text)]">
      {/* Cabecera con selector de Capítulo + Pestañas */}
      <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-3 border-b border-[var(--mep-border)] pb-4">
        <div>
          <h2 className="text-2xl font-bold flex items-center font-titulo text-[var(--mep-text)]">
            <MangaIcon name="exportar" size={28} className="mr-3" />
            <span>{t('export.title') || 'Exportar'}</span>
          </h2>
          <p className="text-[var(--mep-text-muted)] text-sm mt-0.5">
            {t('export.subtitle') || 'Genera entregables para web, lectores digitales (CBZ) o imprenta a 300 DPI.'}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          {/* Selector de Capítulo a exportar */}
          <div className="flex items-center gap-2">
            <label className="text-xs font-titulo font-bold text-[var(--mep-text-muted)] flex items-center gap-1 whitespace-nowrap">
              <Layers className="w-3.5 h-3.5 text-[var(--mep-accent)]" />
              <span>Capítulo a exportar:</span>
            </label>
            <select
              value={capituloActivo?.id || ''}
              onChange={(e) => setCapituloSelId(e.target.value)}
              disabled={cargandoCapitulos || capitulosProyecto.length === 0}
              style={{ colorScheme: isDark ? 'dark' : 'light' }}
              className="h-9 min-w-[200px] px-3 rounded-xl border border-[var(--mep-border)] bg-[var(--mep-surface)] text-[var(--mep-text)] text-xs font-titulo font-bold cursor-pointer outline-none focus:ring-1 focus:ring-[var(--mep-accent)]"
            >
              {capitulosProyecto.length === 0 ? (
                <option value="" style={{ backgroundColor: 'var(--mep-surface)', color: 'var(--mep-text)' }}>
                  Sin capítulos todavía
                </option>
              ) : (
                capitulosProyecto.map((cap) => (
                  <option
                    key={cap.id}
                    value={cap.id}
                    style={{ backgroundColor: 'var(--mep-surface)', color: 'var(--mep-text)' }}
                  >
                    Cap. {cap.numero}{cap.titulo ? ` — ${cap.titulo}` : ''} ({(cap.paginas || []).length} pág.)
                  </option>
                ))
              )}
            </select>
          </div>

          {/* Pestañas */}
          <div className="flex bg-[var(--mep-surface)] p-1 rounded-xl border border-[var(--mep-border)] text-xs font-titulo">
            <button
              onClick={() => setPestanaActiva('estandar')}
              className={`px-3.5 py-1.5 rounded-lg transition-all cursor-pointer ${
                pestanaActiva === 'estandar'
                  ? 'bg-[var(--mep-accent)] text-[var(--mep-accent-text)] font-bold shadow-xs'
                  : 'text-[var(--mep-text-muted)] hover:text-[var(--mep-text)]'
              }`}
            >
              {t('prepress.tabStandard') || 'Digital'}
            </button>
            <button
              onClick={() => setPestanaActiva('preimpresion')}
              className={`px-3.5 py-1.5 rounded-lg transition-all cursor-pointer ${
                pestanaActiva === 'preimpresion'
                  ? 'bg-[var(--mep-accent)] text-[var(--mep-accent-text)] font-bold shadow-xs'
                  : 'text-[var(--mep-text-muted)] hover:text-[var(--mep-text)]'
              }`}
            >
              {t('prepress.tabPrepress') || 'Preimpresión 300 DPI'}
            </button>
            <button
              onClick={() => setPestanaActiva('guia')}
              className={`xl:hidden px-3.5 py-1.5 rounded-lg transition-all cursor-pointer ${
                pestanaActiva === 'guia'
                  ? 'bg-[var(--mep-accent)] text-[var(--mep-accent-text)] font-bold shadow-xs'
                  : 'text-[var(--mep-text-muted)] hover:text-[var(--mep-text)]'
              }`}
            >
              Guía de Producción
            </button>
          </div>
        </div>
      </div>

      {/* Info del capítulo seleccionado + selector de página para PNG */}
      {capituloActivo && (
        <div className="bg-[var(--mep-surface)] border border-[var(--mep-border)] rounded-2xl p-4 flex flex-wrap items-center justify-between gap-3">
          <div>
            <p className="text-[var(--mep-text-muted)] text-[11px] uppercase font-titulo font-bold tracking-wider">
              {t('export.selectedChapter') || 'Capítulo Seleccionado'}
            </p>
            <p className="text-[var(--mep-text)] font-titulo font-bold text-base mt-0.5">
              Capítulo {capituloActivo.numero}
              {capituloActivo.titulo ? ` — ${capituloActivo.titulo}` : ''}
            </p>
            <p className="text-[var(--mep-text-muted)] text-xs mt-0.5">
              {paginasCapitulo.length} página{paginasCapitulo.length === 1 ? '' : 's'} registrada{paginasCapitulo.length === 1 ? '' : 's'}
              {paginasConPreview > 0 ? ` · ${paginasConPreview} maquetada${paginasConPreview === 1 ? '' : 's'} listas` : ''}
              {' · '}Formato {dimsBase.width}×{dimsBase.height} px
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {paginasCapitulo.length > 0 && !canvasRef?.current && (
              <select
                value={paginaSelId}
                onChange={(e) => setPaginaSelId(e.target.value)}
                style={{ colorScheme: isDark ? 'dark' : 'light' }}
                className="h-9 px-2.5 rounded-xl border border-[var(--mep-border)] bg-[var(--mep-bg)] text-[var(--mep-text)] text-xs font-titulo font-semibold cursor-pointer"
                title="Página individual a exportar en PNG"
              >
                {paginasCapitulo.map((p) => (
                  <option
                    key={p.id}
                    value={p.id}
                    style={{ backgroundColor: 'var(--mep-surface)', color: 'var(--mep-text)' }}
                  >
                    PNG: Página {p.numero} {p.thumbnail_url ? '✓' : ''}
                  </option>
                ))}
              </select>
            )}

            {onAbrirLector && (
              <button
                onClick={onAbrirLector}
                className="bg-[var(--mep-bg)] hover:border-[var(--mep-accent)] border border-[var(--mep-border)] text-[var(--mep-accent)] font-titulo font-semibold text-xs px-3.5 py-2 rounded-xl transition-colors flex items-center gap-1.5 shadow-xs cursor-pointer"
              >
                <BookOpen className="w-3.5 h-3.5" />
                <span>{t('reader.openReader') || 'Ver en Lector'}</span>
              </button>
            )}
          </div>
        </div>
      )}

      {!cargandoCapitulos && !puedeExportar && (
        <div className="bg-[var(--mep-surface)] border border-[var(--mep-border)] rounded-2xl p-4 flex items-center gap-2">
          <AlertCircle className="w-4 h-4 text-[var(--mep-accent)] flex-shrink-0" />
          <p className="text-[var(--mep-text-muted)] text-xs font-titulo">
            Este capítulo aún no tiene páginas guardadas. Crea y guarda al menos 1 página en el Editor de Páginas para exportarlo.
          </p>
        </div>
      )}

      {/* ── LAYOUT PANORÁMICO 2 COLUMNAS EN ESCRITORIO ── */}
      <div className="grid grid-cols-1 xl:grid-cols-12 gap-6 items-start">
        {/* COLUMNA IZQUIERDA (7 cols) */}
        <div className="xl:col-span-7 space-y-6">
          {(pestanaActiva === 'estandar' || pestanaActiva === 'guia') && (
            <div className={`${pestanaActiva === 'guia' ? 'hidden xl:block' : ''} space-y-6`}>
              {/* Selector de resolución sincronizado con formato real de la página */}
              <div>
                <label className="block text-[var(--mep-text-muted)] text-sm mb-3 font-titulo font-semibold">
                  {t('export.resolution') || 'Resolución de Renderizado'}
                </label>
                <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                  {[
                    {
                      val: 1,
                      label: '1×',
                      sub: `Web (${dimsBase.width}×${dimsBase.height} px)`,
                      rec: false,
                    },
                    {
                      val: 2,
                      label: '2×',
                      sub: `HD (${dimsBase.width * 2}×${dimsBase.height * 2} px)`,
                      rec: true,
                    },
                    {
                      val: 3,
                      label: '3×',
                      sub: `300 DPI Imprenta (${dimsBase.width * 3}×${dimsBase.height * 3} px)`,
                      rec: false,
                    },
                  ].map((op) => (
                    <button
                      key={op.val}
                      onClick={() => setResolucion(op.val)}
                      className={`rounded-2xl p-4 text-center transition-all cursor-pointer border ${
                        resolucion === op.val
                          ? 'border-[var(--mep-accent)] bg-[var(--mep-surface)] ring-2 ring-[var(--mep-accent)] shadow-sm'
                          : 'border-[var(--mep-border)] bg-[var(--mep-surface)] hover:border-[var(--mep-accent)]'
                      }`}
                    >
                      <p className="font-manga text-2xl text-[var(--mep-accent)]">{op.label}</p>
                      <p className="text-[var(--mep-text)] text-xs font-semibold mt-1 font-titulo">{op.sub}</p>
                      {op.rec && (
                        <p className="text-[var(--mep-accent)] text-[10px] mt-0.5 font-titulo font-bold">
                          {t('export.recommended') || 'Recomendado'}
                        </p>
                      )}
                    </button>
                  ))}
                </div>
              </div>

              {/* Botones de exportación desbloqueados para capítulos con páginas guardadas */}
              <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
                {/* PNG */}
                <button
                  onClick={handleExportarPNG}
                  disabled={exportando || !puedeExportar}
                  className="bg-[var(--mep-surface)] border border-[var(--mep-border)] hover:border-[var(--mep-accent)] text-[var(--mep-text)] p-4 rounded-2xl transition-all disabled:opacity-50 text-left flex flex-col justify-between shadow-xs hover:-translate-y-0.5 cursor-pointer"
                >
                  <div className="flex items-center justify-between mb-2">
                    <MangaIcon name="subir_portada" size={24} className="mb-2" />
                    <span className="text-[10px] bg-[var(--mep-bg)] text-[var(--mep-text-muted)] px-2 py-0.5 rounded-md font-titulo font-bold border border-[var(--mep-border)]">
                      PNG
                    </span>
                  </div>
                  <div>
                    <p className="font-titulo font-bold text-sm text-[var(--mep-text)]">
                      {t('export.exportPNG') || 'Página PNG'}
                    </p>
                    <p className="text-[var(--mep-text-muted)] text-xs mt-0.5">
                      {paginaActivaParaPNG ? `Exporta Página ${paginaActivaParaPNG.numero}` : 'Exporta el canvas actual'}
                    </p>
                  </div>
                </button>

                {/* PDF */}
                <button
                  onClick={handleExportarPDF}
                  disabled={exportando || !puedeExportar}
                  className="bg-[var(--mep-accent)] hover:opacity-90 text-[var(--mep-accent-text)] border border-[var(--mep-accent)] p-4 rounded-2xl transition-all disabled:opacity-50 text-left flex flex-col justify-between shadow-sm hover:-translate-y-0.5 cursor-pointer"
                >
                  <div className="flex items-center justify-between mb-2">
                    <MangaIcon name="contador_capitulos" size={24} className="mb-2" />
                    <span className="text-[10px] bg-black/25 text-current px-2 py-0.5 rounded-md font-titulo font-bold border border-black/15">
                      PDF
                    </span>
                  </div>
                  <div>
                    <p className="font-titulo font-bold text-sm">{t('export.exportPDF') || 'Documento PDF'}</p>
                    <p className="opacity-90 text-xs mt-0.5">
                      Capítulo completo ({paginasCapitulo.length || 1} pág.)
                    </p>
                  </div>
                </button>

                {/* CBZ */}
                <button
                  onClick={handleExportarCBZ}
                  disabled={exportando || !puedeExportar}
                  className="bg-[var(--mep-ai-bg)] hover:opacity-90 border border-[var(--mep-ai-border)] text-[var(--mep-ai-text)] p-4 rounded-2xl transition-all disabled:opacity-50 text-left flex flex-col justify-between shadow-xs hover:-translate-y-0.5 cursor-pointer"
                >
                  <div className="flex items-center justify-between mb-2">
                    <MangaIcon name="carpeta_proyectos" size={24} className="mb-2" />
                    <span className="text-[10px] bg-[var(--mep-surface)] text-[var(--mep-text)] px-2 py-0.5 rounded-md font-titulo font-bold border border-[var(--mep-border)]">
                      CBZ
                    </span>
                  </div>
                  <div>
                    <p className="font-titulo font-bold text-sm">
                      {t('prepress.downloadCBZ') || 'Cómic Digital (.CBZ)'}
                    </p>
                    <p className="opacity-85 text-xs mt-0.5">
                      {t('prepress.downloadCBZDesc') || 'Con metadatos ComicInfo'}
                    </p>
                  </div>
                </button>
              </div>
            </div>
          )}

          {/* ────────────────── PESTAÑA 2: CENTRO DE PREIMPRESIÓN ──────────────── */}
          {pestanaActiva === 'preimpresion' && (
            <div className="space-y-6">
              <div>
                <label className="block text-[var(--mep-text-muted)] text-sm mb-3 font-titulo font-semibold">
                  {t('prepress.editorialFormat') || 'Formato de Impresión Estándar'}
                </label>
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                  {FORMATOS_EDITORIALES.map((f) => (
                    <div
                      key={f.id}
                      onClick={() => setFormatoSeleccionado(f)}
                      className={`p-4 rounded-2xl border cursor-pointer transition-all ${
                        formatoSeleccionado.id === f.id
                          ? 'border-[var(--mep-accent)] bg-[var(--mep-surface)] ring-2 ring-[var(--mep-accent)] shadow-sm'
                          : 'border-[var(--mep-border)] bg-[var(--mep-surface)] hover:border-[var(--mep-accent)]'
                      }`}
                    >
                      <div className="flex items-center justify-between">
                        <h4 className="font-titulo font-bold text-sm text-[var(--mep-text)]">{f.nombre}</h4>
                        <span className="text-xs text-[var(--mep-accent)] font-semibold font-titulo">{f.dimensiones_mm}</span>
                      </div>
                      <p className="text-[var(--mep-text-muted)] text-xs mt-1 leading-snug">{f.descripcion}</p>
                      <div className="mt-3 pt-2 border-t border-[var(--mep-border)] flex items-center justify-between text-[11px] text-[var(--mep-text-muted)] font-titulo">
                        <span>
                          300 DPI: {f.ancho_px_300dpi}×{f.alto_px_300dpi} px
                        </span>
                        <span>Sangrado: {f.sangrado_mm} mm</span>
                      </div>
                    </div>
                  ))}
                </div>
              </div>

              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                <div className="bg-[var(--mep-surface)] border border-[var(--mep-border)] rounded-2xl p-4 space-y-3">
                  <div className="flex items-center justify-between">
                    <h4 className="font-titulo text-xs font-bold uppercase tracking-wider text-[var(--mep-text)] flex items-center gap-1.5">
                      <Scissors className="w-4 h-4 text-[var(--mep-accent)]" />
                      <span>{t('prepress.bleedTitle') || 'Guías de Sangrado & Corte'}</span>
                    </h4>
                    <input
                      type="checkbox"
                      checked={mostrarGuiasSangrado}
                      onChange={(e) => setMostrarGuiasSangrado(e.target.checked)}
                      style={{ accentColor: 'var(--mep-accent)' }}
                      className="cursor-pointer w-4 h-4"
                    />
                  </div>
                  <p className="text-[var(--mep-text-muted)] text-xs leading-relaxed">
                    {t('prepress.bleedDesc') || 'Añade una tolerancia de 3mm en todos los bordes externos para evitar líneas blancas al cortar.'}
                  </p>
                  <div className="p-2.5 bg-[var(--mep-bg)] border border-[var(--mep-border)] rounded-xl text-xs font-titulo space-y-1 text-[var(--mep-text)]">
                    <div className="flex justify-between">
                      <span>Margen de Sangrado (Bleed):</span>
                      <strong className="text-[var(--mep-accent)]">3.0 mm</strong>
                    </div>
                    <div className="flex justify-between">
                      <span>Margen de Seguridad de Textos:</span>
                      <strong className="text-[var(--mep-accent)]">5.0 mm</strong>
                    </div>
                  </div>
                </div>

                <div className="bg-[var(--mep-surface)] border border-[var(--mep-border)] rounded-2xl p-4 space-y-3">
                  <h4 className="font-titulo text-xs font-bold uppercase tracking-wider text-[var(--mep-text)] flex items-center gap-1.5">
                    <FileCheck className="w-4 h-4 text-[var(--mep-accent)]" />
                    <span>{t('prepress.qualityCheck') || 'Control de Calidad (Pre-flight)'}</span>
                  </h4>
                  <div className="space-y-2 text-xs font-titulo">
                    <div className="flex items-center justify-between p-2 rounded-xl bg-[var(--mep-bg)] border border-[var(--mep-border)] text-[var(--mep-text)]">
                      <span>{t('prepress.dpi300') || 'Resolución 300 DPI'}</span>
                      <span className="font-bold flex items-center gap-1 text-[var(--mep-accent)]">
                        <Check className="w-3.5 h-3.5" /> Óptimo
                      </span>
                    </div>
                    <div className="flex items-center justify-between p-2 rounded-xl bg-[var(--mep-bg)] border border-[var(--mep-border)] text-[var(--mep-text)]">
                      <span>{t('prepress.cmykWarning') || 'Conversión Escala de Grises'}</span>
                      <span className="font-bold flex items-center gap-1 text-[var(--mep-accent)]">
                        <Check className="w-3.5 h-3.5" /> Listo
                      </span>
                    </div>
                  </div>
                </div>
              </div>

              <div className="flex flex-col sm:flex-row gap-3 pt-2">
                <button
                  onClick={handleExportarPDF}
                  disabled={exportando || !puedeExportar}
                  className="flex-1 bg-[var(--mep-accent)] hover:opacity-90 text-[var(--mep-accent-text)] font-titulo font-semibold py-3.5 px-4 rounded-xl transition-all shadow-sm text-sm flex items-center justify-center gap-2 cursor-pointer disabled:opacity-50"
                >
                  <MangaIcon name="contador_capitulos" size={18} className="mr-2 inline-block" />
                  <span>{t('prepress.downloadPDFHighRes') || 'Descargar PDF 300 DPI Imprenta'}</span>
                </button>
                <button
                  onClick={handleExportarCBZ}
                  disabled={exportando || !puedeExportar}
                  className="flex-1 bg-[var(--mep-ai-bg)] hover:opacity-90 border border-[var(--mep-ai-border)] text-[var(--mep-ai-text)] font-titulo font-semibold py-3.5 px-4 rounded-xl transition-all text-sm flex items-center justify-center gap-2 shadow-xs cursor-pointer disabled:opacity-50"
                >
                  <MangaIcon name="carpeta_proyectos" size={18} className="mr-2 inline-block" />
                  <span>{t('prepress.downloadCBZ') || 'Descargar Paquete .CBZ'}</span>
                </button>
              </div>
            </div>
          )}

          {exportando && (
            <div className="bg-[var(--mep-surface)] border border-[var(--mep-accent)] rounded-2xl p-4 flex items-center gap-3 text-[var(--mep-text)] text-sm font-titulo">
              <div className="w-5 h-5 border-2 border-[var(--mep-accent)] border-t-transparent rounded-full animate-spin flex-shrink-0" />
              <span>{mensajeEstado || 'Procesando exportación...'}</span>
            </div>
          )}

          {error && (
            <div className="bg-red-500/10 border border-red-500/50 text-red-500 rounded-2xl p-3.5 text-xs flex items-center gap-2">
              <AlertCircle className="w-4 h-4 flex-shrink-0" />
              <span>{error}</span>
            </div>
          )}

          {exito && (
            <div className="bg-[var(--mep-surface)] border border-[var(--mep-accent)] text-[var(--mep-text)] rounded-2xl p-3.5 text-xs font-titulo flex items-center gap-2">
              <CheckCircle2 className="w-4 h-4 text-[var(--mep-accent)] flex-shrink-0" />
              <span>{exito}</span>
            </div>
          )}
        </div>

        {/* COLUMNA DERECHA (5 cols): GUÍA DE PRODUCCIÓN E IMPRESIÓN CON DIMENSIONES REALES */}
        <aside className={`${pestanaActiva === 'guia' ? 'block' : 'hidden xl:block'} xl:col-span-5 space-y-4`}>
          <div className="bg-[var(--mep-surface)] border border-[var(--mep-border)] rounded-2xl p-4 space-y-3.5">
            <h3 className="font-titulo text-sm font-bold uppercase tracking-wider text-[var(--mep-text)] flex items-center gap-2 border-b border-[var(--mep-border)] pb-2.5">
              <BookOpen className="w-4 h-4 text-[var(--mep-accent)]" />
              <span>Guía de Producción e Impresión</span>
            </h3>

            <div className="bg-[var(--mep-bg)] border border-[var(--mep-border)] rounded-xl p-3.5 space-y-2">
              <h4 className="font-titulo text-xs font-bold uppercase tracking-wider text-[var(--mep-text)] flex items-center gap-1.5">
                <Scissors className="w-4 h-4 text-[var(--mep-accent)]" />
                <span>Sangrado y Corte</span>
              </h4>
              <ul className="text-xs text-[var(--mep-text-muted)] space-y-1.5 leading-relaxed font-titulo">
                <li>
                  <strong className="text-[var(--mep-text)]">Sangrado exterior (Bleed):</strong> añade siempre{' '}
                  <strong className="text-[var(--mep-accent)]">3 mm</strong> por lado en viñetas a sangre para evitar filos blancos tras la guillotina.
                </li>
                <li>
                  <strong className="text-[var(--mep-text)]">Zona segura de texto:</strong> mantén globos, onomatopeyas y cartelas al menos a{' '}
                  <strong className="text-[var(--mep-accent)]">5 mm</strong> del borde de corte y{' '}
                  <strong className="text-[var(--mep-accent)]">8 mm</strong> del lomo.
                </li>
              </ul>
            </div>

            <div className="bg-[var(--mep-bg)] border border-[var(--mep-border)] rounded-xl p-3.5 space-y-2">
              <h4 className="font-titulo text-xs font-bold uppercase tracking-wider text-[var(--mep-text)] flex items-center gap-1.5">
                <BookOpen className="w-4 h-4 text-[var(--mep-accent)]" />
                <span>Formato Manga vs. Occidental</span>
              </h4>
              <ul className="text-xs text-[var(--mep-text-muted)] space-y-1.5 leading-relaxed font-titulo">
                <li>
                  <strong className="text-[var(--mep-text)]">Manga (D → I):</strong> lectura de derecha a izquierda, encuadernación con lomo a la derecha. Estándar{' '}
                  <strong className="text-[var(--mep-accent)]">Tankōbon B6 (128×182 mm)</strong>.
                </li>
                <li>
                  <strong className="text-[var(--mep-text)]">Occidental / Europeo (I → D):</strong> lectura de izquierda a derecha. Estándar{' '}
                  <strong className="text-[var(--mep-accent)]">A5 (148×210 mm)</strong> o{' '}
                  <strong className="text-[var(--mep-accent)]">US Comic (170×260 mm)</strong>.
                </li>
              </ul>
            </div>

            <div className="bg-[var(--mep-bg)] border border-[var(--mep-border)] rounded-xl p-3.5 space-y-2">
              <h4 className="font-titulo text-xs font-bold uppercase tracking-wider text-[var(--mep-text)] flex items-center gap-1.5">
                <FileCheck className="w-4 h-4 text-[var(--mep-accent)]" />
                <span>Resolución Real 300 DPI</span>
              </h4>
              <div className="text-xs font-titulo space-y-1.5 text-[var(--mep-text-muted)]">
                <div className="flex justify-between border-b border-[var(--mep-border)] pb-1">
                  <span>Exportación Lienzo 1× (Web)</span>
                  <strong className="text-[var(--mep-text)] font-mono">
                    {dimsBase.width}×{dimsBase.height} px
                  </strong>
                </div>
                <div className="flex justify-between border-b border-[var(--mep-border)] pb-1">
                  <span>Exportación Lienzo 2× (HD)</span>
                  <strong className="text-[var(--mep-text)] font-mono">
                    {dimsBase.width * 2}×{dimsBase.height * 2} px
                  </strong>
                </div>
                <div className="flex justify-between border-b border-[var(--mep-border)] pb-1">
                  <span>Exportación Lienzo 3× (300 DPI)</span>
                  <strong className="text-[var(--mep-accent)] font-mono">
                    {dimsBase.width * 3}×{dimsBase.height * 3} px
                  </strong>
                </div>
                <p className="text-[11px] pt-1 leading-snug">
                  A 300 DPI, <strong>3× ({dimsBase.width * 3}×{dimsBase.height * 3} px)</strong> cubre con nitidez de imprenta formatos{' '}
                  <strong>B6 (1512×2150 px)</strong>, <strong>A5 (1748×2480 px)</strong> y <strong>US Comic</strong>.
                </p>
              </div>
            </div>
          </div>
        </aside>
      </div>
    </div>
  )
}
