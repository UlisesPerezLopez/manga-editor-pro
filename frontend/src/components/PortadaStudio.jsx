// components/PortadaStudio.jsx
// Paso 4 del flujo de producción: Estudio dedicado de Portada Oficial + Editor Completo de Rotulación Editorial
// + Subida de Imagen Base Limpia + Acceso directo al Editor Avanzado (Canvas v3 ?mode=cover).

import { useState, useEffect, useRef, useCallback } from 'react'
import { useNavigate } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import {
  Sparkles,
  Loader2,
  CheckCircle2,
  AlertCircle,
  AlertTriangle,
  BookImage,
  BookOpen,
  Download,
  Type,
  Palette,
  AlignVerticalJustifyStart,
  AlignVerticalJustifyCenter,
  AlignVerticalJustifyEnd,
  Eye,
  EyeOff,
  RotateCcw,
  RefreshCw,
  Upload,
  Bold,
  Italic,
  CaseUpper,
  PenTool,
  GripVertical,
} from 'lucide-react'
import { projectsAPI, obtenerUrlImagen } from '../services/api'
import useProjectStore from '../store/projectStore'
import { FONT_GROUPS, ALL_FONTS } from '../data/fontCatalog'

const TIPOGRAFIAS_PORTADA = ALL_FONTS

const POSICIONES_VERTICALES = [
  { id: 'superior', labelKey: 'coverStudio.posTop', icon: AlignVerticalJustifyStart, tituloPosY: 7, autorPosY: 90 },
  { id: 'centro', labelKey: 'coverStudio.posCenter', icon: AlignVerticalJustifyCenter, tituloPosY: 42, autorPosY: 90 },
  { id: 'inferior', labelKey: 'coverStudio.posBottom', icon: AlignVerticalJustifyEnd, tituloPosY: 72, autorPosY: 91 },
]

const ASPECT_RATIOS = [
  { val: '3:4', labelKey: 'coverStudio.aspectComic' },
  { val: '9:16', labelKey: 'coverStudio.aspectVertical' },
  { val: '1:1', labelKey: 'coverStudio.aspectSquare' },
  { val: '16:9', labelKey: 'coverStudio.aspectWide' },
]

const TABS_CAPAS = [
  { id: 'titulo', labelKey: 'coverStudio.layerTitle' },
  { id: 'subtitulo', labelKey: 'coverStudio.layerSubtitle' },
  { id: 'autor', labelKey: 'coverStudio.layerAuthor' },
]

function normalizarHex(valor, fallback) {
  const limpio = (valor || '').trim()
  if (/^#[0-9a-fA-F]{6}$/.test(limpio)) return limpio.toUpperCase()
  if (/^#[0-9a-fA-F]{3}$/.test(limpio)) {
    const r = limpio[1]
    const g = limpio[2]
    const b = limpio[3]
    return `#${r}${r}${g}${g}${b}${b}`.toUpperCase()
  }
  return fallback
}

function crearEstilosPorDefecto() {
  return {
    titulo: {
      tipografia: 'Cinzel',
      tamano: 56,
      colorTexto: '#FFFFFF',
      colorBorde: '#0B0F19',
      grosorBorde: 5,
      negrita: true,
      cursiva: false,
      mayusculas: true,
      intensidadSombra: 70,
      tracking: 0.06,
    },
    subtitulo: {
      tipografia: 'Inter',
      tamano: 22,
      colorTexto: '#FFFFFF',
      colorBorde: '#0B0F19',
      grosorBorde: 3,
      negrita: true,
      cursiva: false,
      mayusculas: false,
      intensidadSombra: 65,
      tracking: 0.04,
    },
    autor: {
      tipografia: 'Inter',
      tamano: 18,
      colorTexto: '#FFFFFF',
      colorBorde: '#0B0F19',
      grosorBorde: 2,
      negrita: true,
      cursiva: false,
      mayusculas: true,
      intensidadSombra: 65,
      tracking: 0.16,
    },
  }
}

function mezclarEstilos(rawParsed) {
  const base = crearEstilosPorDefecto()
  if (!rawParsed || typeof rawParsed !== 'object') return base

  const estilosRaw = rawParsed.estilos && typeof rawParsed.estilos === 'object' ? rawParsed.estilos : {}
  const merged = { ...base }

  for (const key of ['titulo', 'subtitulo', 'autor']) {
    const src = estilosRaw[key] || {}
    merged[key] = {
      ...base[key],
      ...src,
      colorTexto: normalizarHex(src.colorTexto || (key === 'titulo' ? rawParsed.colorTexto : null), base[key].colorTexto),
      colorBorde: normalizarHex(src.colorBorde || (key === 'titulo' ? rawParsed.colorBorde : null), base[key].colorBorde),
      grosorBorde:
        typeof src.grosorBorde === 'number'
          ? Math.max(0, Math.min(10, src.grosorBorde))
          : base[key].grosorBorde,
      intensidadSombra:
        typeof src.intensidadSombra === 'number'
          ? Math.max(0, Math.min(100, src.intensidadSombra))
          : base[key].intensidadSombra,
      tracking:
        typeof src.tracking === 'number'
          ? Math.max(-0.05, Math.min(0.35, src.tracking))
          : base[key].tracking,
    }
  }

  // Retrocompatibilidad con rotulaciones antiguas (campos planos de nivel raíz)
  if (!estilosRaw.titulo) {
    if (rawParsed.tipografia || rawParsed.tipografiaId) {
      merged.titulo.tipografia = rawParsed.tipografia || rawParsed.tipografiaId
    }
    if (typeof rawParsed.tamano === 'number' || typeof rawParsed.tamanoTitulo === 'number') {
      merged.titulo.tamano = typeof rawParsed.tamano === 'number' ? rawParsed.tamano : rawParsed.tamanoTitulo
    }
    if (rawParsed.colorTexto) {
      merged.titulo.colorTexto = normalizarHex(rawParsed.colorTexto, base.titulo.colorTexto)
      merged.subtitulo.colorTexto = merged.titulo.colorTexto
      merged.autor.colorTexto = merged.titulo.colorTexto
    }
    if (rawParsed.colorBorde) {
      merged.titulo.colorBorde = normalizarHex(rawParsed.colorBorde, base.titulo.colorBorde)
      merged.subtitulo.colorBorde = merged.titulo.colorBorde
      merged.autor.colorBorde = merged.titulo.colorBorde
    }
  }

  return merged
}

function hexARgba(hex, alpha = 1) {
  const norm = normalizarHex(hex, '#0B0F19')
  const r = parseInt(norm.slice(1, 3), 16)
  const g = parseInt(norm.slice(3, 5), 16)
  const b = parseInt(norm.slice(5, 7), 16)
  return `rgba(${r}, ${g}, ${b}, ${Math.max(0, Math.min(1, alpha))})`
}

function medirTextoConTracking(ctx, texto, trackingPx) {
  if (!texto) return 0
  if (!trackingPx) return ctx.measureText(texto).width
  const chars = Array.from(texto)
  let total = 0
  for (let i = 0; i < chars.length; i++) {
    total += ctx.measureText(chars[i]).width
    if (i < chars.length - 1) total += trackingPx
  }
  return total
}

function envolverLineasCanvas(ctx, texto, maxWidth, trackingPx = 0) {
  const palabras = (texto || '').trim().split(/\s+/).filter(Boolean)
  if (!palabras.length) return []
  const lineas = []
  let lineaActual = palabras[0]
  for (let i = 1; i < palabras.length; i++) {
    const candidata = `${lineaActual} ${palabras[i]}`
    if (medirTextoConTracking(ctx, candidata, trackingPx) <= maxWidth) {
      lineaActual = candidata
    } else {
      lineas.push(lineaActual)
      lineaActual = palabras[i]
    }
  }
  lineas.push(lineaActual)
  return lineas
}

function dibujarTextoConTracking(ctx, texto, centerX, y, trackingPx, strokeWidthPx, fillColor, strokeColor, shadowAlpha, shadowBlur) {
  if (!texto) return
  ctx.save()
  ctx.lineJoin = 'round'
  ctx.miterLimit = 2
  if (shadowAlpha > 0 && shadowBlur > 0) {
    ctx.shadowColor = hexARgba(strokeColor, shadowAlpha)
    ctx.shadowBlur = shadowBlur
    ctx.shadowOffsetX = 0
    ctx.shadowOffsetY = Math.max(2, Math.round(shadowBlur * 0.22))
  } else {
    ctx.shadowColor = 'transparent'
    ctx.shadowBlur = 0
  }

  const dibujarCadena = (modo) => {
    if (!trackingPx || Math.abs(trackingPx) < 0.2) {
      ctx.textAlign = 'center'
      if (modo === 'stroke') ctx.strokeText(texto, centerX, y)
      else ctx.fillText(texto, centerX, y)
      return
    }
    const chars = Array.from(texto)
    const totalW = medirTextoConTracking(ctx, texto, trackingPx)
    let cursorX = centerX - totalW / 2
    ctx.textAlign = 'left'
    for (let i = 0; i < chars.length; i++) {
      const ch = chars[i]
      if (modo === 'stroke') ctx.strokeText(ch, cursorX, y)
      else ctx.fillText(ch, cursorX, y)
      cursorX += ctx.measureText(ch).width + trackingPx
    }
  }

  if (strokeWidthPx > 0) {
    ctx.strokeStyle = strokeColor
    ctx.lineWidth = strokeWidthPx * 2
    dibujarCadena('stroke')
  }
  ctx.shadowBlur = shadowAlpha > 0 ? Math.round(shadowBlur * 0.35) : 0
  ctx.fillStyle = fillColor
  dibujarCadena('fill')
  ctx.restore()
}

async function cargarImagenParaCanvas(urlAbsoluta) {
  try {
    const resp = await fetch(urlAbsoluta, { mode: 'cors', cache: 'no-store' })
    if (resp.ok) {
      const blob = await resp.blob()
      const objectUrl = URL.createObjectURL(blob)
      return await new Promise((resolve, reject) => {
        const img = new window.Image()
        img.onload = () => resolve({ img, revoke: () => URL.revokeObjectURL(objectUrl) })
        img.onerror = (err) => {
          URL.revokeObjectURL(objectUrl)
          reject(err)
        }
        img.src = objectUrl
      })
    }
  } catch {
    // Fallback a window.Image con crossOrigin anonymous
  }

  return await new Promise((resolve, reject) => {
    const img = new window.Image()
    img.crossOrigin = 'anonymous'
    img.onload = () => resolve({ img, revoke: () => {} })
    img.onerror = (err) => reject(err)
    img.src = urlAbsoluta
  })
}

function obtenerFirmaProyecto(proyecto) {
  return {
    _projectName: String(proyecto?.nombre || '').trim(),
    _createdAt: String(proyecto?.fecha_creacion || proyecto?.created_at || '').trim(),
  }
}

function firmaCoincideConProyecto(obj, proyecto) {
  if (!obj || typeof obj !== 'object') return false
  const nombreActual = String(proyecto?.nombre || '').trim()
  const nombreGuardado = typeof obj._projectName === 'string' ? obj._projectName.trim() : ''
  if (!nombreGuardado || !nombreActual || nombreGuardado !== nombreActual) {
    return false
  }
  const fechaActual = String(proyecto?.fecha_creacion || proyecto?.created_at || '').trim()
  const fechaGuardada = typeof obj._createdAt === 'string' ? obj._createdAt.trim() : ''
  if (fechaActual && fechaGuardada && fechaGuardada !== fechaActual) {
    return false
  }
  return true
}

function purgarStoragePortadaObsoleto(proyectoId) {
  if (!proyectoId) return
  try {
    ;[
      `mep_cover_typo_${proyectoId}`,
      `mep_portada_rotulacion_${proyectoId}`,
      `mep_cover_base_${proyectoId}`,
      `mep_portada_base_${proyectoId}`,
      `mep_portada_prompt_${proyectoId}`,
      `mep_cover_distilled_ts_${proyectoId}`,
    ].forEach((k) => localStorage.removeItem(k))
  } catch {
    // ignore storage errors
  }
}

function leerPromptPortadaGuardado(proyecto) {
  if (!proyecto?.id) return ''
  const key = `mep_portada_prompt_${proyecto.id}`
  try {
    const raw = localStorage.getItem(key)
    if (!raw) return ''
    const parsed = JSON.parse(raw)
    if (parsed && typeof parsed === 'object' && firmaCoincideConProyecto(parsed, proyecto)) {
      return typeof parsed.prompt === 'string' ? parsed.prompt.trim() : ''
    }
    // Entrada sin firma o de otro proyecto con ID reciclado -> purgar
    localStorage.removeItem(key)
    return ''
  } catch {
    // Formato plano antiguo sin firma de proyecto -> ignorar y purgar si no hay portada en servidor
    if (!proyecto?.portada_url) {
      try {
        localStorage.removeItem(key)
      } catch {}
    }
    return ''
  }
}

function guardarPromptPortadaSeguro(proyecto, valor) {
  if (!proyecto?.id) return
  try {
    const payload = {
      prompt: valor,
      ...obtenerFirmaProyecto(proyecto),
    }
    localStorage.setItem(`mep_portada_prompt_${proyecto.id}`, JSON.stringify(payload))
  } catch {
    // ignore storage errors
  }
}

function leerPortadaBaseLimpia(proyecto) {
  if (!proyecto?.id) {
    return proyecto?.portada_url || null
  }
  const keyBase = `mep_cover_base_${proyecto.id}`
  const legacyKeyBase = `mep_portada_base_${proyecto.id}`
  try {
    // Solo confiar en mep_cover_base_* si la firma del proyecto coincide o si el backend ya reporta portada_url
    const rawTypo = localStorage.getItem(`mep_cover_typo_${proyecto.id}`)
    let firmaValida = false
    if (rawTypo) {
      try {
        firmaValida = firmaCoincideConProyecto(JSON.parse(rawTypo), proyecto)
      } catch {
        firmaValida = false
      }
    }
    if (!firmaValida && !proyecto?.portada_url) {
      localStorage.removeItem(keyBase)
      localStorage.removeItem(legacyKeyBase)
      return null
    }
    const guardada = localStorage.getItem(keyBase) || localStorage.getItem(legacyKeyBase)
    if (guardada && !guardada.includes('_cover_titled')) {
      return guardada
    }
  } catch {
    // ignore storage errors
  }
  return proyecto?.portada_url || null
}

function leerTypoGuardado(proyecto) {
  const estilosDef = crearEstilosPorDefecto()
  const defaults = {
    titulo: proyecto?.nombre || '',
    subtitulo: '',
    autor: '',
    posicion: 'superior',
    tituloPosY: 7,
    autorPosY: 90,
    mostrarRotulacion: true,
    aspectRatio: '3:4',
    estilos: estilosDef,
  }
  if (!proyecto?.id) return defaults
  try {
    const raw =
      localStorage.getItem(`mep_cover_typo_${proyecto.id}`) ||
      localStorage.getItem(`mep_portada_rotulacion_${proyecto.id}`)
    if (!raw) return defaults
    const parsed = JSON.parse(raw)
    if (!firmaCoincideConProyecto(parsed, proyecto)) {
      if (!proyecto?.portada_url) {
        purgarStoragePortadaObsoleto(proyecto.id)
      }
      return defaults
    }
    const posicion = parsed.posicion || parsed.posicionVertical || defaults.posicion
    const presetPos = POSICIONES_VERTICALES.find((p) => p.id === posicion) || POSICIONES_VERTICALES[0]
    return {
      titulo:
        typeof parsed.titulo === 'string'
          ? parsed.titulo
          : typeof parsed.tituloTexto === 'string'
            ? parsed.tituloTexto
            : defaults.titulo,
      subtitulo:
        typeof parsed.subtitulo === 'string'
          ? parsed.subtitulo
          : typeof parsed.subtituloTexto === 'string'
            ? parsed.subtituloTexto
            : defaults.subtitulo,
      autor:
        typeof parsed.autor === 'string'
          ? parsed.autor
          : typeof parsed.autorTexto === 'string'
            ? parsed.autorTexto
            : defaults.autor,
      posicion,
      tituloPosY:
        typeof parsed.tituloPosY === 'number'
          ? Math.max(5, Math.min(92, parsed.tituloPosY))
          : presetPos.tituloPosY,
      autorPosY:
        typeof parsed.autorPosY === 'number'
          ? Math.max(5, Math.min(92, parsed.autorPosY))
          : presetPos.autorPosY,
      mostrarRotulacion:
        typeof parsed.mostrarRotulacion === 'boolean'
          ? parsed.mostrarRotulacion
          : defaults.mostrarRotulacion,
      aspectRatio: parsed.aspectRatio || defaults.aspectRatio,
      estilos: mezclarEstilos(parsed),
    }
  } catch {
    return defaults
  }
}

export default function PortadaStudio({ proyecto, onActualizar, onIrAGuionista }) {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const {
    sinopsisGenerada,
    portadaVersion,
    telemetriaPortada,
    setTelemetriaPortada,
  } = useProjectStore()

  const typoInicialRef = useRef(null)
  if (!typoInicialRef.current) {
    typoInicialRef.current = leerTypoGuardado(proyecto)
  }

  // ── Estado de generación / subida de portada base ──
  const [aspectRatio, setAspectRatio] = useState(() => typoInicialRef.current.aspectRatio)
  const [promptPortada, setPromptPortada] = useState('')
  const [portadaBase, setPortadaBase] = useState(() => leerPortadaBaseLimpia(proyecto))
  const [portadaAdoptadaUrl, setPortadaAdoptadaUrl] = useState(proyecto?.portada_url || null)
  const [generandoPortada, setGenerandoPortada] = useState(false)
  const [subiendoBase, setSubiendoBase] = useState(false)
  const [destilandoPrompt, setDestilandoPrompt] = useState(false)
  const [guardandoPortada, setGuardandoPortada] = useState(false)
  const [descargandoPortada, setDescargandoPortada] = useState(false)
  const [mensaje, setMensaje] = useState(null)
  const [error, setError] = useState(null)
  const distilledKeyRef = useRef(null)
  const fileBaseInputRef = useRef(null)
  const promptTextareaRef = useRef(null)

  // ── Estado del Editor de Rotulación Editorial (por capa: título / subtítulo / autor) ──
  const [mostrarRotulacion, setMostrarRotulacion] = useState(() => typoInicialRef.current.mostrarRotulacion)
  const [tituloTexto, setTituloTexto] = useState(() => typoInicialRef.current.titulo)
  const [subtituloTexto, setSubtituloTexto] = useState(() => typoInicialRef.current.subtitulo)
  const [autorTexto, setAutorTexto] = useState(() => typoInicialRef.current.autor)
  const [posicionVertical, setPosicionVertical] = useState(() => typoInicialRef.current.posicion)
  const [tituloPosY, setTituloPosY] = useState(() => typoInicialRef.current.tituloPosY)
  const [autorPosY, setAutorPosY] = useState(() => typoInicialRef.current.autorPosY)
  const [estilosCapas, setEstilosCapas] = useState(() => typoInicialRef.current.estilos)
  const [tabCapa, setTabCapa] = useState('titulo')
  const [colorTextoInput, setColorTextoInput] = useState(() => typoInicialRef.current.estilos.titulo.colorTexto)
  const [colorBordeInput, setColorBordeInput] = useState(() => typoInicialRef.current.estilos.titulo.colorBorde)

  // Arrastre vertical directo sobre la vista previa
  const [arrastrandoCapa, setArrastrandoCapa] = useState(null)

  const previewContainerRef = useRef(null)
  const [previewWidth, setPreviewWidth] = useState(420)
  const ultimoProyectoIdRef = useRef(proyecto?.id ?? null)

  const estiloActivo = estilosCapas[tabCapa] || estilosCapas.titulo

  // Sincronizar inputs HEX editables cuando el usuario cambia de pestaña (Título / Subtítulo / Autor)
  useEffect(() => {
    const est = estilosCapas[tabCapa] || estilosCapas.titulo
    setColorTextoInput(est.colorTexto)
    setColorBordeInput(est.colorBorde)
  }, [tabCapa, estilosCapas])

  const actualizarEstiloCapa = useCallback((capa, cambios) => {
    setEstilosCapas((prev) => ({
      ...prev,
      [capa]: {
        ...(prev[capa] || crearEstilosPorDefecto()[capa]),
        ...cambios,
      },
    }))
  }, [])

  const construirPayloadRotulacion = useCallback(
    (overrides = {}) => {
      const est = overrides.estilos || estilosCapas
      return {
        // Campos raíz retrocompatibles
        titulo: overrides.titulo !== undefined ? overrides.titulo : tituloTexto,
        subtitulo: overrides.subtitulo !== undefined ? overrides.subtitulo : subtituloTexto,
        autor: overrides.autor !== undefined ? overrides.autor : autorTexto,
        tipografia: est.titulo.tipografia,
        tamano: est.titulo.tamano,
        colorTexto: est.titulo.colorTexto,
        colorBorde: est.titulo.colorBorde,
        posicion: overrides.posicion !== undefined ? overrides.posicion : posicionVertical,
        mostrarRotulacion:
          overrides.mostrarRotulacion !== undefined ? overrides.mostrarRotulacion : mostrarRotulacion,
        aspectRatio: overrides.aspectRatio !== undefined ? overrides.aspectRatio : aspectRatio,
        // Campos enriquecidos v2
        tituloPosY: overrides.tituloPosY !== undefined ? overrides.tituloPosY : tituloPosY,
        autorPosY: overrides.autorPosY !== undefined ? overrides.autorPosY : autorPosY,
        estilos: est,
      }
    },
    [
      estilosCapas,
      tituloTexto,
      subtituloTexto,
      autorTexto,
      posicionVertical,
      mostrarRotulacion,
      aspectRatio,
      tituloPosY,
      autorPosY,
    ]
  )

  const persistirTypoSync = useCallback(
    (overrides = {}) => {
      if (!proyecto?.id) return
      const payload = {
        ...construirPayloadRotulacion(overrides),
        ...obtenerFirmaProyecto(proyecto),
      }
      try {
        localStorage.setItem(`mep_cover_typo_${proyecto.id}`, JSON.stringify(payload))
      } catch {
        // ignore quota errors
      }
    },
    [proyecto?.id, proyecto?.nombre, proyecto?.fecha_creacion, proyecto?.created_at, construirPayloadRotulacion]
  )

  useEffect(() => {
    const el = previewContainerRef.current
    if (!el || typeof ResizeObserver === 'undefined') return
    const ro = new ResizeObserver((entries) => {
      for (const entry of entries) {
        if (entry.contentRect?.width > 0) {
          setPreviewWidth(entry.contentRect.width)
        }
      }
    })
    ro.observe(el)
    return () => ro.disconnect()
  }, [portadaBase, aspectRatio])

  // 0. Cargar metadatos persistidos en servidor (portada_base_url + rotulacion)
  useEffect(() => {
    if (!proyecto?.id) return
    let cancelado = false
    const cargarMetaServidor = async () => {
      try {
        const res = await projectsAPI.obtenerPortadaMeta(proyecto.id)
        if (cancelado) return
        const meta = res?.data || {}

        const baseServidor = meta.portada_base_url || null
        const oficialServidor = meta.portada_url || proyecto?.portada_url || null
        if (oficialServidor) setPortadaAdoptadaUrl(oficialServidor)

        const tieneCanvasAvanzado = Boolean(
          meta.cover_canvas_json &&
          typeof meta.cover_canvas_json === 'object' &&
          Array.isArray(meta.cover_canvas_json.objects) &&
          meta.cover_canvas_json.objects.length > 0
        )
        const baseAusenteOTitulada = !baseServidor || String(baseServidor).includes('_cover_titled')

        if (baseServidor) {
          setPortadaBase(baseServidor)
          try {
            localStorage.setItem(`mep_cover_base_${proyecto.id}`, baseServidor)
          } catch {}
        } else if (oficialServidor) {
          setPortadaBase((prev) => prev || oficialServidor)
        }

        if (meta.rotulacion && typeof meta.rotulacion === 'object') {
          const r = meta.rotulacion
          if (typeof r.titulo === 'string') setTituloTexto(r.titulo)
          if (typeof r.subtitulo === 'string') setSubtituloTexto(r.subtitulo)
          if (typeof r.autor === 'string') setAutorTexto(r.autor)
          const pos = r.posicion || 'superior'
          setPosicionVertical(pos)
          const presetPos = POSICIONES_VERTICALES.find((p) => p.id === pos) || POSICIONES_VERTICALES[0]
          setTituloPosY(
            typeof r.tituloPosY === 'number' ? Math.max(5, Math.min(92, r.tituloPosY)) : presetPos.tituloPosY
          )
          setAutorPosY(
            typeof r.autorPosY === 'number' ? Math.max(5, Math.min(92, r.autorPosY)) : presetPos.autorPosY
          )
          if (tieneCanvasAvanzado && baseAusenteOTitulada) {
            setMostrarRotulacion(false)
          } else if (typeof r.mostrarRotulacion === 'boolean') {
            setMostrarRotulacion(r.mostrarRotulacion)
          }
          if (r.aspectRatio) setAspectRatio(r.aspectRatio)
          setEstilosCapas(mezclarEstilos(r))
          try {
            localStorage.setItem(
              `mep_cover_typo_${proyecto.id}`,
              JSON.stringify({ ...r, ...obtenerFirmaProyecto(proyecto) })
            )
          } catch {}
        } else if (!baseServidor && !oficialServidor) {
          // Proyecto limpio sin portada ni rotulación en servidor: verificar si localStorage tiene firma válida
          const rawLocal = localStorage.getItem(`mep_cover_typo_${proyecto.id}`)
          let validoLocal = false
          if (rawLocal) {
            try {
              validoLocal = firmaCoincideConProyecto(JSON.parse(rawLocal), proyecto)
            } catch {
              validoLocal = false
            }
          }
          if (!validoLocal) {
            purgarStoragePortadaObsoleto(proyecto.id)
            setTituloTexto(proyecto?.nombre || '')
            setSubtituloTexto('')
            setAutorTexto('')
            setPortadaBase(null)
          }
        } else if (tieneCanvasAvanzado && baseAusenteOTitulada) {
          // Evitar dibujar un segundo título encima de la portada ya compuesta en Editor Avanzado
          setMostrarRotulacion(false)
        }
      } catch {
        if (!cancelado && proyecto?.portada_url) {
          setPortadaBase((prev) => prev || proyecto.portada_url)
        }
      }
    }
    cargarMetaServidor()
    return () => {
      cancelado = true
    }
  }, [proyecto?.id])

  // 1. Sincronizar URL oficial adoptada SIN sobrescribir portadaBase con _cover_titled
  useEffect(() => {
    if (!proyecto?.id) return
    const actual = proyecto?.portada_url || null
    setPortadaAdoptadaUrl(actual)

    const baseLimpia = leerPortadaBaseLimpia(proyecto)
    if (baseLimpia && !baseLimpia.includes('_cover_titled')) {
      setPortadaBase(baseLimpia)
    } else if (actual && !actual.includes('_cover_titled')) {
      setPortadaBase(actual)
      try {
        localStorage.setItem(`mep_cover_base_${proyecto.id}`, actual)
      } catch {}
    } else {
      setPortadaBase(null)
    }
  }, [proyecto?.id, proyecto?.nombre, proyecto?.portada_url])

  // 2. Recargar ajustes si el usuario cambia a otro proyecto
  useEffect(() => {
    if (!proyecto?.id || ultimoProyectoIdRef.current === proyecto.id) return
    ultimoProyectoIdRef.current = proyecto.id
    const cargado = leerTypoGuardado(proyecto)
    setMostrarRotulacion(cargado.mostrarRotulacion)
    setTituloTexto(cargado.titulo)
    setSubtituloTexto(cargado.subtitulo)
    setAutorTexto(cargado.autor)
    setPosicionVertical(cargado.posicion)
    setTituloPosY(cargado.tituloPosY)
    setAutorPosY(cargado.autorPosY)
    setEstilosCapas(cargado.estilos)
    setAspectRatio(cargado.aspectRatio)
    setPortadaBase(leerPortadaBaseLimpia(proyecto))
  }, [proyecto?.id])

  // 3. Persistir automáticamente los ajustes en localStorage
  useEffect(() => {
    persistirTypoSync()
  }, [persistirTypoSync])

  // Arrastre vertical sobre la vista previa
  useEffect(() => {
    if (!arrastrandoCapa) return
    const handleMove = (e) => {
      const rect = previewContainerRef.current?.getBoundingClientRect()
      if (!rect || rect.height <= 0) return
      const clientY = e.touches ? e.touches[0].clientY : e.clientY
      const pct = Math.round(Math.max(5, Math.min(92, ((clientY - rect.top) / rect.height) * 100)))
      if (arrastrandoCapa === 'titulo') {
        setTituloPosY(pct)
      } else if (arrastrandoCapa === 'autor') {
        setAutorPosY(pct)
      }
    }
    const handleUp = () => setArrastrandoCapa(null)
    window.addEventListener('mousemove', handleMove)
    window.addEventListener('mouseup', handleUp)
    window.addEventListener('touchmove', handleMove)
    window.addEventListener('touchend', handleUp)
    return () => {
      window.removeEventListener('mousemove', handleMove)
      window.removeEventListener('mouseup', handleUp)
      window.removeEventListener('touchmove', handleMove)
      window.removeEventListener('touchend', handleUp)
    }
  }, [arrastrandoCapa])

  const extraerTextoSinopsisProyecto = useCallback(() => {
    let texto =
      sinopsisGenerada?.sinopsis_contraportada ||
      sinopsisGenerada?.sinopsis_general ||
      ''
    if ((!texto || String(texto).trim().length < 15) && proyecto?.guion_json) {
      try {
        const gj =
          typeof proyecto.guion_json === 'string'
            ? JSON.parse(proyecto.guion_json)
            : proyecto.guion_json
        if (gj && typeof gj === 'object') {
          texto = gj.sinopsis_contraportada || gj.sinopsis_general || gj.sinopsis || ''
        }
      } catch {}
    }
    if (!texto || String(texto).trim().length < 15) {
      texto = proyecto?.sinopsis || proyecto?.premisa || ''
    }
    return String(texto || '').trim()
  }, [sinopsisGenerada, proyecto?.guion_json, proyecto?.sinopsis, proyecto?.premisa])

  const sinopsisEfectiva = extraerTextoSinopsisProyecto()
  const tieneSinopsisReal = sinopsisEfectiva.length >= 15

  const claveBorradorStorage = proyecto?.id
    ? `mep_portada_prompt_${proyecto.id}`
    : null

  const [sinopsisActualizadaBadge, setSinopsisActualizadaBadge] = useState(false)

  useEffect(() => {
    if (!proyecto?.id) {
      setSinopsisActualizadaBadge(false)
      return
    }
    try {
      const bibliaTs = Number(localStorage.getItem(`mep_biblia_ts_${proyecto.id}`) || 0)
      const distilledTs = Number(localStorage.getItem(`mep_cover_distilled_ts_${proyecto.id}`) || 0)
      setSinopsisActualizadaBadge(bibliaTs > 0 && bibliaTs > distilledTs)
    } catch {
      setSinopsisActualizadaBadge(false)
    }
  }, [proyecto?.id, portadaVersion, sinopsisEfectiva])

  const actualizarPromptPortada = (valor) => {
    setPromptPortada(valor)
    if (claveBorradorStorage) {
      guardarPromptPortadaSeguro(proyecto, valor)
    }
  }

  const handleDestilarPrompt = useCallback(
    async (silencioso = false) => {
      if (!proyecto?.id) return
      if (!tieneSinopsisReal) {
        if (!silencioso) {
          setError(t('coverStudio.errors.needSynopsis'))
        }
        return
      }
      setDestilandoPrompt(true)
      if (!silencioso) {
        setError(null)
        setMensaje(null)
      }
      try {
        const res = await projectsAPI.distillCoverPrompt(proyecto.id)
        if (res?.data?.prompt_destilado) {
          const distilled = res.data.prompt_destilado
          setPromptPortada(distilled)
          if (res.data.ai_telemetry) {
            setTelemetriaPortada?.(res.data.ai_telemetry)
          }
          if (claveBorradorStorage) {
            guardarPromptPortadaSeguro(proyecto, distilled)
            try {
              localStorage.setItem(`mep_cover_distilled_ts_${proyecto.id}`, String(Date.now()))
            } catch {}
          }
          setSinopsisActualizadaBadge(false)
          if (!silencioso) {
            setMensaje(t('coverStudio.messages.distilledSuccess'))
          }
        }
      } catch (err) {
        if (!silencioso) {
          setError(err.response?.data?.detail || t('coverStudio.errors.distillError'))
        }
      } finally {
        setDestilandoPrompt(false)
      }
    },
    [proyecto?.id, proyecto?.nombre, proyecto?.fecha_creacion, proyecto?.created_at, tieneSinopsisReal, claveBorradorStorage, setTelemetriaPortada, t]
  )

  const claveDestilacion = `${proyecto?.id || ''}_${sinopsisEfectiva.slice(0, 80)}`
  useEffect(() => {
    if (!proyecto?.id) return
    if (!tieneSinopsisReal) {
      if (distilledKeyRef.current !== `empty_${proyecto.id}`) {
        distilledKeyRef.current = `empty_${proyecto.id}`
        const borradorPrevio = leerPromptPortadaGuardado(proyecto)
        if (!borradorPrevio) {
          setPromptPortada('')
        }
      }
      return
    }
    const borradorGuardado = leerPromptPortadaGuardado(proyecto)
    // Nunca sobrescribir automáticamente un borrador ya existente o editado por el usuario
    if (borradorGuardado.length >= 15) {
      distilledKeyRef.current = claveDestilacion
      setPromptPortada(borradorGuardado)
      return
    }
    if (distilledKeyRef.current !== claveDestilacion) {
      distilledKeyRef.current = claveDestilacion
      handleDestilarPrompt(true)
    }
  }, [proyecto?.id, proyecto?.nombre, tieneSinopsisReal, claveDestilacion, claveBorradorStorage, handleDestilarPrompt])

  const handleGenerarPortada = async () => {
    if (!proyecto?.id) return
    if (!promptPortada || promptPortada.trim().length < 15) {
      setError(t('coverStudio.errors.minPromptLength'))
      promptTextareaRef.current?.focus()
      return
    }
    setGenerandoPortada(true)
    setError(null)
    setMensaje(null)
    try {
      const res = await projectsAPI.generarPortada(proyecto.id, {
        prompt: promptPortada.trim(),
        aspect_ratio: aspectRatio,
      })
      const nuevaUrl = res.data?.portada_url || res.data?.imagen_url
      if (res.data?.ai_telemetry) {
        setTelemetriaPortada?.(res.data.ai_telemetry)
      }
      if (nuevaUrl) {
        if (!nuevaUrl.includes('_cover_titled')) {
          setPortadaBase(nuevaUrl)
          try {
            localStorage.setItem(`mep_cover_base_${proyecto.id}`, nuevaUrl)
          } catch {}
        }
        setPortadaAdoptadaUrl(nuevaUrl)
        persistirTypoSync({ aspectRatio })
        setMensaje(t('coverStudio.messages.baseGeneratedSuccess'))
        onActualizar?.()
      }
    } catch (err) {
      setError(err.response?.data?.detail || t('coverStudio.errors.generateError'))
    } finally {
      setGenerandoPortada(false)
    }
  }

  // ── Subir Imagen Base Limpia desde PC (guardada como _cover_base.png en servidor) ──
  const handleSubirImagenBase = (e) => {
    const file = e.target.files?.[0]
    e.target.value = ''
    if (!file || !proyecto?.id) return
    if (file.size > 12 * 1024 * 1024) {
      setError(t('coverStudio.errors.baseMaxSize'))
      return
    }

    const reader = new FileReader()
    reader.onload = async (ev) => {
      const dataUrl = ev.target?.result
      if (!dataUrl || typeof dataUrl !== 'string') return
      setSubiendoBase(true)
      setError(null)
      setMensaje(null)
      try {
        const res = await projectsAPI.actualizarPortada(proyecto.id, null, {
          portada_base_url: dataUrl,
          rotulacion: construirPayloadRotulacion(),
        })
        const metaRes = await projectsAPI.obtenerPortadaMeta(proyecto.id).catch(() => null)
        const baseLimpiaUrl =
          metaRes?.data?.portada_base_url || res?.data?.portada_url || dataUrl
        setPortadaBase(baseLimpiaUrl)
        setPortadaAdoptadaUrl(res?.data?.portada_url || baseLimpiaUrl)
        try {
          localStorage.setItem(`mep_cover_base_${proyecto.id}`, baseLimpiaUrl)
        } catch {}
        setMensaje(t('coverStudio.messages.baseUploadedSuccess'))
        onActualizar?.()
      } catch (err) {
        setError(err.response?.data?.detail || err.message || t('coverStudio.errors.uploadBaseError'))
      } finally {
        setSubiendoBase(false)
      }
    }
    reader.readAsDataURL(file)
  }

  const resolverFuente = (fontId) =>
    TIPOGRAFIAS_PORTADA.find((f) => f.id === fontId) || TIPOGRAFIAS_PORTADA[0]

  // ── Compositor Canvas de alta resolución (1:1 con live preview, estilos por capa y posición libre Y) ──
  const componerPortadaCanvas = async () => {
    if (!portadaBase) throw new Error('No hay imagen base de portada para componer.')
    const urlAbs = obtenerUrlImagen(portadaBase)

    const fuentesUsadas = [
      resolverFuente(estilosCapas.titulo.tipografia),
      resolverFuente(estilosCapas.subtitulo.tipografia),
      resolverFuente(estilosCapas.autor.tipografia),
    ]
    if (document.fonts) {
      try {
        await Promise.all(
          fuentesUsadas.map((f) => document.fonts.load(`${f.weight} 64px "${f.id}"`))
        )
        await document.fonts.ready
      } catch {}
    }

    const { img, revoke } = await cargarImagenParaCanvas(urlAbs)
    try {
      const width = img.naturalWidth || 832
      const height = img.naturalHeight || 1216

      const canvas = document.createElement('canvas')
      canvas.width = width
      canvas.height = height
      const ctx = canvas.getContext('2d')
      if (!ctx) throw new Error('No se pudo inicializar el contexto 2D de Canvas.')

      ctx.drawImage(img, 0, 0, width, height)

      const tieneTexto =
        mostrarRotulacion &&
        (tituloTexto.trim() || subtituloTexto.trim() || autorTexto.trim())

      if (tieneTexto) {
        const scale = width / 832
        const maxWidth = width * 0.86

        const estTit = estilosCapas.titulo
        const estSub = estilosCapas.subtitulo
        const estAut = estilosCapas.autor
        const fTit = resolverFuente(estTit.tipografia)
        const fSub = resolverFuente(estSub.tipografia)
        const fAut = resolverFuente(estAut.tipografia)

        const tituloPx = Math.max(16, Math.round(estTit.tamano * scale))
        const subtituloPx = Math.max(12, Math.round(estSub.tamano * scale))
        const autorPx = Math.max(11, Math.round(estAut.tamano * scale))

        const tituloRender = estTit.mayusculas ? tituloTexto.trim().toUpperCase() : tituloTexto.trim()
        const subtituloRender = estSub.mayusculas ? subtituloTexto.trim().toUpperCase() : subtituloTexto.trim()
        const autorRender = estAut.mayusculas ? autorTexto.trim().toUpperCase() : autorTexto.trim()

        const fontStr = (est, fuente, px) =>
          `${est.cursiva ? 'italic ' : ''}${est.negrita ? Math.max(700, fuente.weight) : 400} ${px}px ${fuente.css}`

        // Gradiente sutil de legibilidad alrededor de la banda del título
        const startY = Math.round(height * (tituloPosY / 100))
        ctx.font = fontStr(estTit, fTit, tituloPx)
        const trackTitPx = tituloPx * (estTit.tracking ?? fTit.tracking ?? 0.04)
        const lineasTitulo = tituloRender ? envolverLineasCanvas(ctx, tituloRender, maxWidth, trackTitPx) : []
        const lineHeightTitulo = Math.round(tituloPx * 1.12)
        const alturaTitulo = lineasTitulo.length * lineHeightTitulo
        const gapSub = subtituloRender ? Math.round(tituloPx * 0.22) : 0
        const alturaSub = subtituloRender ? Math.round(subtituloPx * 1.35) : 0
        const bloqueTotal = alturaTitulo + gapSub + alturaSub

        if (tituloRender || subtituloRender) {
          const bandTop = Math.max(0, startY - height * 0.08)
          const bandBottom = Math.min(height, startY + bloqueTotal + height * 0.1)
          const grad = ctx.createLinearGradient(0, bandTop, 0, bandBottom)
          if (tituloPosY <= 18) {
            grad.addColorStop(0, 'rgba(6, 10, 18, 0.50)')
            grad.addColorStop(0.7, 'rgba(6, 10, 18, 0.16)')
            grad.addColorStop(1, 'rgba(6, 10, 18, 0)')
          } else if (tituloPosY >= 64) {
            grad.addColorStop(0, 'rgba(6, 10, 18, 0)')
            grad.addColorStop(0.3, 'rgba(6, 10, 18, 0.20)')
            grad.addColorStop(1, 'rgba(6, 10, 18, 0.58)')
          } else {
            grad.addColorStop(0, 'rgba(6, 10, 18, 0)')
            grad.addColorStop(0.5, 'rgba(6, 10, 18, 0.34)')
            grad.addColorStop(1, 'rgba(6, 10, 18, 0)')
          }
          ctx.fillStyle = grad
          ctx.fillRect(0, bandTop, width, bandBottom - bandTop)
        }

        // 2. Renderizar Título
        ctx.font = fontStr(estTit, fTit, tituloPx)
        ctx.textBaseline = 'top'
        let cursorY = startY
        const strokeTitPx = (estTit.grosorBorde || 0) * scale
        const shadowTitAlpha = (estTit.intensidadSombra || 0) / 100
        const shadowTitBlur = Math.round(tituloPx * 0.32 * shadowTitAlpha)
        for (const linea of lineasTitulo) {
          dibujarTextoConTracking(
            ctx,
            linea,
            width / 2,
            cursorY,
            trackTitPx,
            strokeTitPx,
            estTit.colorTexto,
            estTit.colorBorde,
            shadowTitAlpha,
            shadowTitBlur
          )
          cursorY += lineHeightTitulo
        }

        // 3. Renderizar Subtítulo
        if (subtituloRender) {
          cursorY += gapSub
          ctx.font = fontStr(estSub, fSub, subtituloPx)
          ctx.textBaseline = 'top'
          const trackSubPx = subtituloPx * (estSub.tracking ?? 0.04)
          const lineasSub = envolverLineasCanvas(ctx, subtituloRender, maxWidth, trackSubPx)
          const strokeSubPx = (estSub.grosorBorde || 0) * scale
          const shadowSubAlpha = (estSub.intensidadSombra || 0) / 100
          const shadowSubBlur = Math.round(subtituloPx * 0.42 * shadowSubAlpha)
          for (const linea of lineasSub) {
            dibujarTextoConTracking(
              ctx,
              linea,
              width / 2,
              cursorY,
              trackSubPx,
              strokeSubPx,
              estSub.colorTexto,
              estSub.colorBorde,
              shadowSubAlpha,
              shadowSubBlur
            )
            cursorY += Math.round(subtituloPx * 1.25)
          }
        }

        // 4. Renderizar Autor en su posición Y libre
        if (autorRender) {
          ctx.font = fontStr(estAut, fAut, autorPx)
          ctx.textBaseline = 'top'
          const autorY = Math.round(height * (autorPosY / 100))
          const trackAutPx = autorPx * (estAut.tracking ?? 0.16)
          const strokeAutPx = (estAut.grosorBorde || 0) * scale
          const shadowAutAlpha = (estAut.intensidadSombra || 0) / 100
          const shadowAutBlur = Math.round(autorPx * 0.45 * shadowAutAlpha)
          dibujarTextoConTracking(
            ctx,
            autorRender,
            width / 2,
            autorY,
            trackAutPx,
            strokeAutPx,
            estAut.colorTexto,
            estAut.colorBorde,
            shadowAutAlpha,
            shadowAutBlur
          )
        }
      }

      return canvas.toDataURL('image/png')
    } finally {
      revoke()
    }
  }

  const handleAdoptarPortada = async () => {
    if (!proyecto?.id || !portadaBase) return
    persistirTypoSync()
    setGuardandoPortada(true)
    setError(null)
    setMensaje(null)
    try {
      const usarComposicion =
        mostrarRotulacion &&
        Boolean(tituloTexto.trim() || subtituloTexto.trim() || autorTexto.trim())

      const payloadPortada = usarComposicion
        ? await componerPortadaCanvas()
        : portadaBase

      const rotulacionPayload = construirPayloadRotulacion()

      const res = await projectsAPI.actualizarPortada(proyecto.id, payloadPortada, {
        portada_base_url: portadaBase,
        rotulacion: rotulacionPayload,
      })
      const nuevaOficial = res?.data?.portada_url || portadaBase
      setPortadaAdoptadaUrl(nuevaOficial)
      persistirTypoSync()
      setMensaje(
        usarComposicion
          ? t('coverStudio.messages.adoptedTitledSuccess')
          : t('coverStudio.messages.adoptedCleanSuccess')
      )
      onActualizar?.()
    } catch (err) {
      setError(err.response?.data?.detail || err.message || t('coverStudio.errors.adoptError'))
    } finally {
      setGuardandoPortada(false)
    }
  }

  const handleDescargarPortada = async () => {
    if (!portadaBase) return
    setDescargandoPortada(true)
    setError(null)
    try {
      const slug =
        (proyecto?.nombre || 'comic')
          .normalize('NFKD')
          .replace(/[\u0300-\u036f]/g, '')
          .toLowerCase()
          .replace(/[^a-z0-9]+/gi, '_')
          .replace(/^_|_$/g, '') || 'comic'

      const usarComposicion =
        mostrarRotulacion &&
        Boolean(tituloTexto.trim() || subtituloTexto.trim() || autorTexto.trim())

      let hrefDescarga = ''
      let revocar = null

      if (usarComposicion) {
        hrefDescarga = await componerPortadaCanvas()
      } else {
        const resp = await fetch(obtenerUrlImagen(portadaBase))
        const blob = await resp.blob()
        hrefDescarga = URL.createObjectURL(blob)
        revocar = () => URL.revokeObjectURL(hrefDescarga)
      }

      const a = document.createElement('a')
      a.href = hrefDescarga
      a.download = usarComposicion ? `${slug}_portada_rotulada.png` : `${slug}_portada.png`
      document.body.appendChild(a)
      a.click()
      document.body.removeChild(a)
      if (revocar) setTimeout(revocar, 1000)
    } catch (err) {
      setError(err.message || t('coverStudio.errors.downloadError'))
    } finally {
      setDescargandoPortada(false)
    }
  }

  const handleAbrirEditorAvanzado = async () => {
    if (!proyecto?.id) return
    const rotulacionActual = construirPayloadRotulacion()
    persistirTypoSync()
    // Si ya hay portada en servidor, sincronizar también la última rotulación en proyecto_{id}_meta.json
    const urlOficialExistente = portadaAdoptadaUrl || portadaBase
    if (urlOficialExistente && !String(urlOficialExistente).startsWith('data:')) {
      try {
        await projectsAPI.actualizarPortada(proyecto.id, urlOficialExistente, {
          portada_base_url: portadaBase || undefined,
          rotulacion: rotulacionActual,
        })
      } catch {
        // Fallback silencioso: Editor.jsx lee también mep_cover_typo_${proyecto.id} de localStorage
      }
    }
    const params = new URLSearchParams({
      mode: 'cover',
      aspect: aspectRatio || '3:4',
    })
    if (portadaBase) {
      params.set('base', portadaBase)
    }
    navigate(`/editor/${proyecto.id}?${params.toString()}`)
  }

  const handleRestablecerRotulacion = () => {
    if (proyecto?.id) {
      try {
        localStorage.removeItem(`mep_cover_typo_${proyecto.id}`)
        localStorage.removeItem(`mep_portada_rotulacion_${proyecto.id}`)
      } catch {}
    }
    const def = crearEstilosPorDefecto()
    setMostrarRotulacion(true)
    setTituloTexto(proyecto?.nombre || '')
    setSubtituloTexto('')
    setAutorTexto('')
    setPosicionVertical('superior')
    setTituloPosY(7)
    setAutorPosY(90)
    setEstilosCapas(def)
    setColorTextoInput(def[tabCapa].colorTexto)
    setColorBordeInput(def[tabCapa].colorBorde)
  }

  const handleSeleccionarPresetPosicion = (preset) => {
    setPosicionVertical(preset.id)
    setTituloPosY(preset.tituloPosY)
    setAutorPosY(preset.autorPosY)
  }

  // Detección de portada heredada con texto incrustado (_cover_titled sin base limpia)
  const baseTieneTextoIncrustado = Boolean(portadaBase && String(portadaBase).includes('_cover_titled'))

  // Escala live-preview sincronizada con ancho editorial de referencia (832px)
  const previewScale = Math.max(0.28, previewWidth / 832)

  const construirEstiloPreview = (capa) => {
    const est = estilosCapas[capa]
    const fuente = resolverFuente(est.tipografia)
    const fontPx = Math.max(9, Math.round(est.tamano * previewScale))
    const strokePx = (est.grosorBorde || 0) * previewScale
    const shadowAlpha = (est.intensidadSombra || 0) / 100
    const shadowBlur = Math.round(fontPx * 0.28 * shadowAlpha)
    const shadowColor = hexARgba(est.colorBorde, shadowAlpha)
    const textShadow =
      shadowAlpha > 0
        ? `0 ${Math.max(1, Math.round(shadowBlur * 0.25))}px ${Math.max(2, shadowBlur)}px ${shadowColor}, 0 0 ${Math.max(2, Math.round(strokePx * 1.8))}px ${shadowColor}`
        : 'none'
    return {
      fontFamily: fuente.css,
      fontWeight: est.negrita ? Math.max(700, fuente.weight) : 400,
      fontStyle: est.cursiva ? 'italic' : 'normal',
      fontSize: `${fontPx}px`,
      lineHeight: capa === 'titulo' ? 1.12 : 1.25,
      letterSpacing: `${est.tracking ?? fuente.tracking ?? 0.04}em`,
      textTransform: est.mayusculas ? 'uppercase' : 'none',
      color: est.colorTexto,
      WebkitTextStroke: strokePx > 0 ? `${strokePx}px ${est.colorBorde}` : '0px transparent',
      paintOrder: 'stroke fill',
      textShadow,
      wordBreak: 'break-word',
    }
  }

  const aspectPreviewClass =
    aspectRatio === '9:16'
      ? 'aspect-[9/16] max-w-[350px]'
      : aspectRatio === '1:1'
        ? 'aspect-square max-w-[500px]'
        : aspectRatio === '16:9'
          ? 'aspect-video max-w-full'
          : 'aspect-[3/4] max-w-[460px]'

  const sliderTamanoMin = tabCapa === 'titulo' ? 24 : tabCapa === 'subtitulo' ? 14 : 12
  const sliderTamanoMax = tabCapa === 'titulo' ? 110 : tabCapa === 'subtitulo' ? 56 : 48

  return (
    <div className="space-y-6">
      {/* Input oculto para subir imagen base limpia desde PC */}
      <input
        ref={fileBaseInputRef}
        type="file"
        accept="image/*"
        onChange={handleSubirImagenBase}
        className="hidden"
      />

      {/* ── CABECERA ── */}
      <div className="bg-[var(--mep-surface)] border border-[var(--mep-border)] text-[var(--mep-text)] rounded-2xl p-6 flex flex-wrap items-center justify-between gap-4">
        <div className="flex items-start gap-3">
          <div className="w-11 h-11 rounded-2xl bg-[var(--mep-bg)] border border-[var(--mep-border)] flex items-center justify-center flex-shrink-0">
            <BookImage className="w-6 h-6 text-[var(--mep-accent)]" />
          </div>
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <h2 className="text-xl font-bold text-[var(--mep-text)] font-titulo">
                {t('coverStudio.headerTitle')}
              </h2>
              <span className="text-[11px] font-semibold px-2.5 py-0.5 rounded-full bg-[var(--mep-bg)] text-[var(--mep-accent)] border border-[var(--mep-border)]">
                {t('coverStudio.stepBadge')}
              </span>
            </div>
            <p className="text-[var(--mep-text-muted)] text-sm mt-1">
              {t('coverStudio.headerSubtitle')}
            </p>
          </div>
        </div>

        {portadaAdoptadaUrl && (
          <span className="inline-flex items-center gap-1.5 text-xs font-semibold px-3 py-1.5 rounded-xl bg-[var(--mep-bg)] text-[var(--mep-accent)] border border-[var(--mep-border)]">
            <CheckCircle2 className="w-4 h-4" />
            {t('coverStudio.officialActiveBadge')}
          </span>
        )}
      </div>

      {/* ── ALERTAS ── */}
      {error && (
        <div className="bg-red-500/10 border border-red-500/40 rounded-xl p-4 flex items-center gap-3 text-red-500 text-sm">
          <AlertCircle className="w-5 h-5 flex-shrink-0" />
          <span>{error}</span>
        </div>
      )}
      {mensaje && (
        <div className="bg-[var(--mep-surface)] border border-[var(--mep-accent)] rounded-xl p-4 flex items-center gap-3 text-[var(--mep-text)] text-sm">
          <CheckCircle2 className="w-5 h-5 text-[var(--mep-accent)] flex-shrink-0" />
          <span>{mensaje}</span>
        </div>
      )}

      {/* ── LAYOUT PANORÁMICO 2 COLUMNAS ── */}
      <div className="grid grid-cols-1 xl:grid-cols-12 gap-6 items-start">
        {/* COLUMNA IZQUIERDA (7 cols) */}
        <div className="xl:col-span-7 space-y-6">
          {/* 1. Generador / Subida de Ilustración Base */}
          <div className="bg-[var(--mep-surface)] border border-[var(--mep-border)] rounded-2xl p-6 space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h3 className="text-[var(--mep-text)] font-bold font-titulo text-sm flex items-center gap-2">
                <Sparkles className="w-4 h-4 text-[var(--mep-accent)]" />
                <span>{t('coverStudio.section1Title')}</span>
              </h3>
              <span className="text-[11px] text-[var(--mep-text-muted)]">
                {t('coverStudio.section1Note')}
              </span>
            </div>

            {!tieneSinopsisReal && (
              <div className="bg-[var(--mep-bg)] border border-[var(--mep-border)] rounded-xl p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
                <div className="flex items-start gap-2.5 text-[var(--mep-text)] text-xs leading-relaxed">
                  <AlertCircle className="w-4 h-4 text-[var(--mep-accent)] flex-shrink-0 mt-0.5" />
                  <span>{t('coverStudio.noSynopsisHint')}</span>
                </div>
                {onIrAGuionista && (
                  <button
                    type="button"
                    onClick={onIrAGuionista}
                    className="flex-shrink-0 px-3.5 py-2 rounded-lg bg-[var(--mep-accent)] hover:opacity-90 text-[var(--mep-accent-text)] font-titulo font-bold text-xs flex items-center gap-1.5 transition-opacity cursor-pointer"
                  >
                    <BookOpen className="w-3.5 h-3.5" />
                    <span>{t('coverStudio.goToScriptwriterBtn')}</span>
                  </button>
                )}
              </div>
            )}

            {/* Selector de Formato / Aspect Ratio */}
            <div>
              <label className="text-xs font-semibold text-[var(--mep-text-muted)] block mb-1.5">
                {t('coverStudio.aspectRatioLabel')}
              </label>
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
                {ASPECT_RATIOS.map((ar) => (
                  <button
                    key={ar.val}
                    type="button"
                    onClick={() => setAspectRatio(ar.val)}
                    className={`py-2 px-2.5 rounded-xl border text-xs font-bold font-titulo transition-all cursor-pointer ${
                      aspectRatio === ar.val
                        ? 'bg-[var(--mep-accent)] border-[var(--mep-accent)] text-[var(--mep-accent-text)] shadow-sm'
                        : 'bg-[var(--mep-bg)] border-[var(--mep-border)] text-[var(--mep-text-muted)] hover:text-[var(--mep-text)]'
                    }`}
                  >
                    {t(ar.labelKey)}
                  </button>
                ))}
              </div>
            </div>

            {/* Prompt Visual de Portada */}
            <div>
              <div className="flex flex-wrap items-center justify-between gap-2 mb-1.5">
                <label className="text-xs font-semibold text-[var(--mep-text-muted)]">
                  {t('coverStudio.scenePromptLabel')}
                </label>
                <div className="flex flex-wrap items-center gap-2">
                  {sinopsisActualizadaBadge && tieneSinopsisReal && (
                    <button
                      type="button"
                      onClick={() => handleDestilarPrompt(false)}
                      disabled={destilandoPrompt || generandoPortada}
                      className="text-[11px] font-semibold px-2.5 py-1 rounded-full bg-amber-500/15 border border-amber-500/40 text-amber-600 dark:text-amber-300 hover:bg-amber-500/25 transition-colors cursor-pointer disabled:opacity-50"
                      title={t('coverStudio.synopsisUpdatedTooltip')}
                    >
                      {t('coverStudio.synopsisUpdatedBadge')}
                    </button>
                  )}
                  <button
                    type="button"
                    onClick={() => handleDestilarPrompt(false)}
                    disabled={destilandoPrompt || generandoPortada || !tieneSinopsisReal}
                    className="text-[11px] font-semibold text-[var(--mep-accent)] hover:opacity-80 flex items-center gap-1.5 disabled:opacity-45 cursor-pointer"
                    title={t('coverStudio.distillTooltip')}
                  >
                    {destilandoPrompt ? (
                      <Loader2 className="w-3.5 h-3.5 animate-spin" />
                    ) : (
                      <RefreshCw className="w-3.5 h-3.5" />
                    )}
                    <span>{destilandoPrompt ? t('coverStudio.distillingBtn') : t('coverStudio.distillBtn')}</span>
                  </button>
                </div>
              </div>
              <textarea
                ref={promptTextareaRef}
                value={promptPortada}
                onChange={(e) => actualizarPromptPortada(e.target.value)}
                rows={4}
                placeholder={t('coverStudio.scenePromptPlaceholder')}
                className="w-full bg-[var(--mep-bg)] border border-[var(--mep-border)] rounded-xl px-3.5 py-2.5 text-[var(--mep-text)] placeholder:text-[var(--mep-text-muted)] text-xs leading-relaxed focus:outline-none focus:border-[var(--mep-accent)] resize-y"
              />
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-12 gap-2.5">
              <button
                type="button"
                onClick={handleGenerarPortada}
                disabled={generandoPortada || destilandoPrompt || promptPortada.trim().length < 15}
                className="sm:col-span-7 py-3 bg-[var(--mep-accent)] hover:opacity-90 text-[var(--mep-accent-text)] disabled:opacity-50 font-titulo font-bold text-sm rounded-xl transition-all flex items-center justify-center gap-2 cursor-pointer shadow-sm"
              >
                {generandoPortada ? (
                  <>
                    <Loader2 className="w-4 h-4 animate-spin" />
                    <span>{t('coverStudio.generatingBaseBtn')}</span>
                  </>
                ) : (
                  <>
                    <Sparkles className="w-4 h-4" />
                    <span>{portadaBase ? t('coverStudio.regenerateBaseBtn') : t('coverStudio.generateOfficialBtn')}</span>
                  </>
                )}
              </button>

              <button
                type="button"
                onClick={() => fileBaseInputRef.current?.click()}
                disabled={subiendoBase || generandoPortada}
                className="sm:col-span-5 py-3 px-3 bg-[var(--mep-bg)] hover:border-[var(--mep-accent)] border border-[var(--mep-border)] disabled:opacity-50 text-[var(--mep-text)] font-titulo font-bold text-xs rounded-xl transition-all flex items-center justify-center gap-2 cursor-pointer"
                title={t('coverStudio.uploadBaseTooltip')}
              >
                {subiendoBase ? (
                  <>
                    <Loader2 className="w-4 h-4 animate-spin text-[var(--mep-accent)]" />
                    <span>{t('coverStudio.uploadingBaseBtn')}</span>
                  </>
                ) : (
                  <>
                    <Upload className="w-4 h-4 text-[var(--mep-accent)]" />
                    <span>{t('coverStudio.uploadBaseBtn')}</span>
                  </>
                )}
              </button>
            </div>
          </div>

          {/* 2. Editor Completo de Rotulación Editorial */}
          <div className="bg-[var(--mep-surface)] border border-[var(--mep-border)] rounded-2xl p-6 space-y-5">
            <div className="flex flex-wrap items-center justify-between gap-3 pb-3 border-b border-[var(--mep-border)]">
              <div className="flex items-center gap-2">
                <Type className="w-4 h-4 text-[var(--mep-accent)]" />
                <h3 className="text-[var(--mep-text)] font-bold font-titulo text-sm">
                  {t('coverStudio.section2Title')}
                </h3>
              </div>

              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={handleRestablecerRotulacion}
                  className="px-2.5 py-1.5 rounded-lg bg-[var(--mep-bg)] hover:border-[var(--mep-accent)] text-[var(--mep-text-muted)] hover:text-[var(--mep-text)] border border-[var(--mep-border)] text-xs font-medium flex items-center gap-1.5 transition-colors cursor-pointer"
                  title={t('coverStudio.resetTooltip')}
                >
                  <RotateCcw className="w-3.5 h-3.5" />
                  <span>{t('coverStudio.resetBtn')}</span>
                </button>

                <button
                  type="button"
                  role="switch"
                  aria-checked={mostrarRotulacion}
                  onClick={() => setMostrarRotulacion((v) => !v)}
                  className={`px-3 py-1.5 rounded-xl border text-xs font-titulo font-bold flex items-center gap-1.5 transition-all cursor-pointer ${
                    mostrarRotulacion
                      ? 'bg-[var(--mep-accent)] border-[var(--mep-accent)] text-[var(--mep-accent-text)]'
                      : 'bg-[var(--mep-bg)] border-[var(--mep-border)] text-[var(--mep-text-muted)]'
                  }`}
                >
                  {mostrarRotulacion ? <Eye className="w-3.5 h-3.5" /> : <EyeOff className="w-3.5 h-3.5" />}
                  <span>{t('coverStudio.letteringToggle', { state: mostrarRotulacion ? 'ON' : 'OFF' })}</span>
                </button>
              </div>
            </div>

            <div className={`space-y-4 transition-opacity ${mostrarRotulacion ? 'opacity-100' : 'opacity-50 pointer-events-none'}`}>
              {/* Campos de texto rápidos */}
              <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                <div className="md:col-span-2">
                  <label className="text-xs font-semibold text-rdc-muted block mb-1">
                    {t('coverStudio.comicTitleLabel')}
                  </label>
                  <input
                    type="text"
                    value={tituloTexto}
                    onFocus={() => setTabCapa('titulo')}
                    onChange={(e) => setTituloTexto(e.target.value)}
                    placeholder={t('coverStudio.comicTitlePlaceholder')}
                    className="w-full bg-rdc-secondary border border-rdc-border rounded-xl px-3.5 py-2.5 text-rdc-text text-sm font-semibold focus:outline-none focus:border-rdc-accent"
                  />
                </div>

                <div>
                  <label className="text-xs font-semibold text-rdc-muted block mb-1">
                    {t('coverStudio.subtitleLabel')} <span className="font-normal opacity-75">({t('coverStudio.optional')})</span>
                  </label>
                  <input
                    type="text"
                    value={subtituloTexto}
                    onFocus={() => setTabCapa('subtitulo')}
                    onChange={(e) => setSubtituloTexto(e.target.value)}
                    placeholder={t('coverStudio.subtitlePlaceholder')}
                    className="w-full bg-rdc-secondary border border-rdc-border rounded-xl px-3.5 py-2 text-rdc-text text-xs focus:outline-none focus:border-rdc-accent"
                  />
                </div>

                <div>
                  <label className="text-xs font-semibold text-rdc-muted block mb-1">
                    {t('coverStudio.authorLabel')} <span className="font-normal opacity-75">({t('coverStudio.optional')})</span>
                  </label>
                  <input
                    type="text"
                    value={autorTexto}
                    onFocus={() => setTabCapa('autor')}
                    onChange={(e) => setAutorTexto(e.target.value)}
                    placeholder={t('coverStudio.authorPlaceholder')}
                    className="w-full bg-rdc-secondary border border-rdc-border rounded-xl px-3.5 py-2 text-rdc-text text-xs focus:outline-none focus:border-rdc-accent"
                  />
                </div>
              </div>

              {/* Pestañas rápidas por capa: Título / Subtítulo / Autor */}
              <div className="bg-rdc-secondary/70 border border-rdc-border rounded-xl p-4 space-y-4">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="text-[11px] font-titulo font-bold uppercase tracking-wider text-rdc-muted">
                    {t('coverStudio.layerStyleHeading')}
                  </span>
                  <div className="inline-flex rounded-lg bg-rdc-primary border border-rdc-border p-0.5">
                    {TABS_CAPAS.map((tab) => (
                      <button
                        key={tab.id}
                        type="button"
                        onClick={() => setTabCapa(tab.id)}
                        className={`px-3 py-1 rounded-md text-xs font-titulo font-bold transition-colors cursor-pointer ${
                          tabCapa === tab.id
                            ? 'bg-[var(--mep-accent)] text-[var(--mep-accent-text)] shadow-xs'
                            : 'text-[var(--mep-text-muted)] hover:text-[var(--mep-text)]'
                        }`}
                      >
                        {t(tab.labelKey)}
                      </button>
                    ))}
                  </div>
                </div>

                {/* Tipografía (18 fuentes agrupadas) + Toggles B / I / AA */}
                <div className="grid grid-cols-1 md:grid-cols-12 gap-3 items-end">
                  <div className="md:col-span-7">
                    <label className="text-xs font-semibold text-rdc-muted block mb-1">
                      {t('coverStudio.typographyLabel', { layer: t(TABS_CAPAS.find((c) => c.id === tabCapa)?.labelKey || 'coverStudio.layerTitle') })}
                    </label>
                    <select
                      value={estiloActivo.tipografia}
                      onChange={(e) => actualizarEstiloCapa(tabCapa, { tipografia: e.target.value })}
                      className="w-full bg-rdc-primary border border-rdc-border rounded-xl px-3 py-2 text-rdc-text text-xs font-medium focus:outline-none focus:border-rdc-accent"
                    >
                      {FONT_GROUPS.map((grupo) => (
                        <optgroup key={grupo.categoria} label={grupo.categoria}>
                          {grupo.fuentes.map((f) => (
                            <option key={f.id} value={f.id} style={{ fontFamily: f.css }}>
                              {f.label}
                            </option>
                          ))}
                        </optgroup>
                      ))}
                    </select>
                  </div>

                  <div className="md:col-span-5">
                    <label className="text-xs font-semibold text-rdc-muted block mb-1">
                      {t('coverStudio.fontStylesLabel')}
                    </label>
                    <div className="grid grid-cols-3 gap-1.5">
                      <button
                        type="button"
                        onClick={() => actualizarEstiloCapa(tabCapa, { negrita: !estiloActivo.negrita })}
                        className={`h-9 rounded-xl border text-xs font-bold flex items-center justify-center gap-1 cursor-pointer transition-colors ${
                          estiloActivo.negrita
                            ? 'bg-rdc-accent text-white border-rdc-accent'
                            : 'bg-rdc-primary border-rdc-border text-rdc-muted hover:text-rdc-text'
                        }`}
                        title={t('coverStudio.boldTooltip')}
                      >
                        <Bold className="w-3.5 h-3.5" />
                        <span>B</span>
                      </button>
                      <button
                        type="button"
                        onClick={() => actualizarEstiloCapa(tabCapa, { cursiva: !estiloActivo.cursiva })}
                        className={`h-9 rounded-xl border text-xs font-bold flex items-center justify-center gap-1 cursor-pointer transition-colors ${
                          estiloActivo.cursiva
                            ? 'bg-rdc-accent text-white border-rdc-accent'
                            : 'bg-rdc-primary border-rdc-border text-rdc-muted hover:text-rdc-text'
                        }`}
                        title={t('coverStudio.italicTooltip')}
                      >
                        <Italic className="w-3.5 h-3.5" />
                        <span>I</span>
                      </button>
                      <button
                        type="button"
                        onClick={() => actualizarEstiloCapa(tabCapa, { mayusculas: !estiloActivo.mayusculas })}
                        className={`h-9 rounded-xl border text-xs font-bold flex items-center justify-center gap-1 cursor-pointer transition-colors ${
                          estiloActivo.mayusculas
                            ? 'bg-rdc-accent text-white border-rdc-accent'
                            : 'bg-rdc-primary border-rdc-border text-rdc-muted hover:text-rdc-text'
                        }`}
                        title={t('coverStudio.uppercaseTooltip')}
                      >
                        <CaseUpper className="w-3.5 h-3.5" />
                        <span>AA</span>
                      </button>
                    </div>
                  </div>
                </div>

                {/* Sliders: Tamaño, Grosor de borde (0-10px), Sombra, Tracking */}
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3.5">
                  <div>
                    <div className="flex items-center justify-between mb-1">
                      <label className="text-xs font-semibold text-rdc-muted">{t('coverStudio.sizeLabel')}</label>
                      <span className="text-xs font-mono font-bold text-rdc-accent">{estiloActivo.tamano}px</span>
                    </div>
                    <input
                      type="range"
                      min={sliderTamanoMin}
                      max={sliderTamanoMax}
                      step={1}
                      value={estiloActivo.tamano}
                      onChange={(e) => actualizarEstiloCapa(tabCapa, { tamano: Number(e.target.value) })}
                      style={{ accentColor: 'var(--mep-accent)' }}
                      className="w-full cursor-pointer"
                    />
                  </div>

                  <div>
                    <div className="flex items-center justify-between mb-1">
                      <label className="text-xs font-semibold text-[var(--mep-text-muted)]">{t('coverStudio.strokeWidthLabel')}</label>
                      <span className="text-xs font-mono font-bold text-[var(--mep-accent)]">{estiloActivo.grosorBorde}px</span>
                    </div>
                    <input
                      type="range"
                      min={0}
                      max={10}
                      step={0.5}
                      value={estiloActivo.grosorBorde}
                      onChange={(e) => actualizarEstiloCapa(tabCapa, { grosorBorde: Number(e.target.value) })}
                      style={{ accentColor: 'var(--mep-accent)' }}
                      className="w-full cursor-pointer"
                    />
                  </div>

                  <div>
                    <div className="flex items-center justify-between mb-1">
                      <label className="text-xs font-semibold text-[var(--mep-text-muted)]">{t('coverStudio.shadowIntensityLabel')}</label>
                      <span className="text-xs font-mono font-bold text-[var(--mep-accent)]">{estiloActivo.intensidadSombra}%</span>
                    </div>
                    <input
                      type="range"
                      min={0}
                      max={100}
                      step={5}
                      value={estiloActivo.intensidadSombra}
                      onChange={(e) => actualizarEstiloCapa(tabCapa, { intensidadSombra: Number(e.target.value) })}
                      style={{ accentColor: 'var(--mep-accent)' }}
                      className="w-full cursor-pointer"
                    />
                  </div>

                  <div>
                    <div className="flex items-center justify-between mb-1">
                      <label className="text-xs font-semibold text-[var(--mep-text-muted)]">{t('coverStudio.trackingLabel')}</label>
                      <span className="text-xs font-mono font-bold text-[var(--mep-accent)]">
                        {Number(estiloActivo.tracking).toFixed(2)}em
                      </span>
                    </div>
                    <input
                      type="range"
                      min={-0.05}
                      max={0.35}
                      step={0.01}
                      value={estiloActivo.tracking}
                      onChange={(e) => actualizarEstiloCapa(tabCapa, { tracking: Number(e.target.value) })}
                      style={{ accentColor: 'var(--mep-accent)' }}
                      className="w-full cursor-pointer"
                    />
                  </div>
                </div>

                {/* Colores de la capa activa (Picker + HEX) */}
                <div className="grid grid-cols-1 md:grid-cols-2 gap-3.5">
                  <div>
                    <label className="text-xs font-semibold text-rdc-muted flex items-center gap-1.5 mb-1.5">
                      <Palette className="w-3.5 h-3.5 text-rdc-accent" />
                      <span>{t('coverStudio.textColorLabel')}</span>
                    </label>
                    <div className="flex items-center gap-2">
                      <input
                        type="color"
                        value={estiloActivo.colorTexto}
                        onChange={(e) => {
                          const val = e.target.value.toUpperCase()
                          actualizarEstiloCapa(tabCapa, { colorTexto: val })
                          setColorTextoInput(val)
                        }}
                        className="w-10 h-9 rounded-lg border border-rdc-border bg-rdc-primary cursor-pointer p-0.5"
                      />
                      <input
                        type="text"
                        value={colorTextoInput}
                        onChange={(e) => {
                          const raw = e.target.value
                          setColorTextoInput(raw)
                          if (/^#[0-9a-fA-F]{6}$/.test(raw.trim())) {
                            actualizarEstiloCapa(tabCapa, { colorTexto: raw.trim().toUpperCase() })
                          }
                        }}
                        onBlur={() => {
                          const norm = normalizarHex(colorTextoInput, estiloActivo.colorTexto)
                          actualizarEstiloCapa(tabCapa, { colorTexto: norm })
                          setColorTextoInput(norm)
                        }}
                        maxLength={7}
                        placeholder="#FFFFFF"
                        className="flex-1 bg-rdc-primary border border-rdc-border rounded-xl px-3 py-2 text-rdc-text font-mono text-xs uppercase focus:outline-none focus:border-rdc-accent"
                      />
                    </div>
                  </div>

                  <div>
                    <label className="text-xs font-semibold text-rdc-muted flex items-center gap-1.5 mb-1.5">
                      <Palette className="w-3.5 h-3.5 text-amber-400" />
                      <span>{t('coverStudio.strokeColorLabel')}</span>
                    </label>
                    <div className="flex items-center gap-2">
                      <input
                        type="color"
                        value={estiloActivo.colorBorde}
                        onChange={(e) => {
                          const val = e.target.value.toUpperCase()
                          actualizarEstiloCapa(tabCapa, { colorBorde: val })
                          setColorBordeInput(val)
                        }}
                        className="w-10 h-9 rounded-lg border border-rdc-border bg-rdc-primary cursor-pointer p-0.5"
                      />
                      <input
                        type="text"
                        value={colorBordeInput}
                        onChange={(e) => {
                          const raw = e.target.value
                          setColorBordeInput(raw)
                          if (/^#[0-9a-fA-F]{6}$/.test(raw.trim())) {
                            actualizarEstiloCapa(tabCapa, { colorBorde: raw.trim().toUpperCase() })
                          }
                        }}
                        onBlur={() => {
                          const norm = normalizarHex(colorBordeInput, estiloActivo.colorBorde)
                          actualizarEstiloCapa(tabCapa, { colorBorde: norm })
                          setColorBordeInput(norm)
                        }}
                        maxLength={7}
                        placeholder="#0B0F19"
                        className="flex-1 bg-rdc-primary border border-rdc-border rounded-xl px-3 py-2 text-rdc-text font-mono text-xs uppercase focus:outline-none focus:border-rdc-accent"
                      />
                    </div>
                  </div>
                </div>
              </div>

              {/* Posición libre: accesos rápidos + sliders finos Y (5%-92%) para Título y Autor */}
              <div className="space-y-3">
                <div>
                  <label className="text-xs font-semibold text-rdc-muted block mb-1.5">
                    {t('coverStudio.quickPositionLabel')}
                  </label>
                  <div className="grid grid-cols-3 gap-2">
                    {POSICIONES_VERTICALES.map((preset) => {
                      const Icon = preset.icon
                      return (
                        <button
                          key={preset.id}
                          type="button"
                          onClick={() => handleSeleccionarPresetPosicion(preset)}
                          className={`py-2 px-3 rounded-xl border text-xs font-titulo font-bold flex items-center justify-center gap-1.5 transition-all cursor-pointer ${
                            posicionVertical === preset.id
                              ? 'bg-rdc-accent/15 border-rdc-accent text-rdc-accent'
                              : 'bg-rdc-secondary border-rdc-border text-rdc-muted hover:text-rdc-text'
                          }`}
                        >
                          <Icon className="w-3.5 h-3.5" />
                          <span>{t(preset.labelKey)}</span>
                        </button>
                      )
                    })}
                  </div>
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3.5 pt-1">
                  <div>
                    <div className="flex items-center justify-between mb-1">
                      <label className="text-xs font-semibold text-[var(--mep-text-muted)]">{t('coverStudio.titleYLabel')}</label>
                      <span className="text-xs font-mono font-bold text-[var(--mep-accent)]">{tituloPosY}%</span>
                    </div>
                    <input
                      type="range"
                      min={5}
                      max={92}
                      step={1}
                      value={tituloPosY}
                      onChange={(e) => setTituloPosY(Number(e.target.value))}
                      style={{ accentColor: 'var(--mep-accent)' }}
                      className="w-full cursor-pointer"
                    />
                  </div>

                  <div>
                    <div className="flex items-center justify-between mb-1">
                      <label className="text-xs font-semibold text-[var(--mep-text-muted)]">{t('coverStudio.authorYLabel')}</label>
                      <span className="text-xs font-mono font-bold text-[var(--mep-accent)]">{autorPosY}%</span>
                    </div>
                    <input
                      type="range"
                      min={5}
                      max={92}
                      step={1}
                      value={autorPosY}
                      onChange={(e) => setAutorPosY(Number(e.target.value))}
                      style={{ accentColor: 'var(--mep-accent)' }}
                      className="w-full cursor-pointer"
                    />
                  </div>
                </div>
              </div>
            </div>
          </div>
        </div>

        {/* COLUMNA DERECHA (5 cols): PREVIEW EN VIVO + ACCIONES */}
        <div className="xl:col-span-5 xl:sticky xl:top-6 bg-[var(--mep-surface)] border border-[var(--mep-border)] rounded-2xl p-6 space-y-4">
          <div className="flex items-center justify-between gap-2">
            <h3 className="text-[var(--mep-text)] font-bold font-titulo text-sm">
              {t('coverStudio.livePreviewTitle')}
            </h3>
            <span className="text-[11px] font-mono text-[var(--mep-text-muted)]">
              {mostrarRotulacion ? t('coverStudio.previewBadgeLettered') : t('coverStudio.previewBadgeClean')}
            </span>
          </div>

          {/* Aviso discreto si la portada base heredada contiene _cover_titled */}
          {baseTieneTextoIncrustado && (
            <div className="bg-[var(--mep-bg)] border border-[var(--mep-border)] rounded-xl p-3 space-y-2.5 text-xs">
              <div className="flex items-start gap-2 text-[var(--mep-text)] leading-snug">
                <AlertTriangle className="w-4 h-4 text-[var(--mep-accent)] flex-shrink-0 mt-0.5" />
                <span>{t('coverStudio.legacyTitledWarning')}</span>
              </div>
              <div className="flex flex-wrap gap-2">
                <button
                  type="button"
                  onClick={handleGenerarPortada}
                  disabled={generandoPortada}
                  className="px-2.5 py-1.5 rounded-lg bg-[var(--mep-accent)] hover:opacity-90 text-[var(--mep-accent-text)] font-titulo font-bold text-[11px] flex items-center gap-1 cursor-pointer transition-opacity"
                >
                  <Sparkles className="w-3 h-3" />
                  <span>{t('coverStudio.regenerateBaseBtn')}</span>
                </button>
                <button
                  type="button"
                  onClick={() => fileBaseInputRef.current?.click()}
                  disabled={subiendoBase}
                  className="px-2.5 py-1.5 rounded-lg bg-[var(--mep-surface)] hover:border-[var(--mep-accent)] border border-[var(--mep-border)] text-[var(--mep-text)] font-titulo font-bold text-[11px] flex items-center gap-1 cursor-pointer transition-colors"
                >
                  <Upload className="w-3 h-3 text-[var(--mep-accent)]" />
                  <span>{t('coverStudio.uploadBaseBtn')}</span>
                </button>
              </div>
            </div>
          )}

          {/* Lienzo de Vista Previa */}
          <div
            ref={previewContainerRef}
            className={`relative mx-auto w-full overflow-hidden rounded-xl border-2 border-rdc-border bg-slate-950 flex items-center justify-center shadow-xl ${aspectPreviewClass}`}
          >
            {portadaBase ? (
              <>
                <img
                  src={obtenerUrlImagen(portadaBase)}
                  alt={t('coverStudio.officialCoverAlt')}
                  className="w-full h-full object-cover select-none pointer-events-none"
                />

                {/* Capa de Rotulación Editorial en vivo (arrastrable en vertical) */}
                {mostrarRotulacion && (tituloTexto.trim() || subtituloTexto.trim() || autorTexto.trim()) && (
                  <div className="absolute inset-0 select-none">
                    {(tituloTexto.trim() || subtituloTexto.trim()) && (
                      <div
                        onMouseDown={(e) => {
                          e.preventDefault()
                          setTabCapa('titulo')
                          setArrastrandoCapa('titulo')
                        }}
                        onTouchStart={() => {
                          setTabCapa('titulo')
                          setArrastrandoCapa('titulo')
                        }}
                        style={{ top: `${tituloPosY}%` }}
                        className={`absolute left-0 right-0 px-[7%] text-center flex flex-col items-center cursor-ns-resize group ${
                          arrastrandoCapa === 'titulo' ? 'ring-1 ring-amber-400/80 bg-black/15 rounded-lg py-1' : ''
                        }`}
                        title={t('coverStudio.dragTitleTooltip')}
                      >
                        <span className="opacity-0 group-hover:opacity-90 transition-opacity absolute -top-5 px-2 py-0.5 rounded-full bg-black/75 text-amber-300 text-[9px] font-mono inline-flex items-center gap-1 pointer-events-none">
                          <GripVertical className="w-2.5 h-2.5" /> {t('coverStudio.layerTitle')} {tituloPosY}%
                        </span>
                        {tituloTexto.trim() && (
                          <div style={construirEstiloPreview('titulo')}>
                            {tituloTexto.trim()}
                          </div>
                        )}
                        {subtituloTexto.trim() && (
                          <div className="mt-1.5" style={construirEstiloPreview('subtitulo')}>
                            {subtituloTexto.trim()}
                          </div>
                        )}
                      </div>
                    )}

                    {autorTexto.trim() && (
                      <div
                        onMouseDown={(e) => {
                          e.preventDefault()
                          setTabCapa('autor')
                          setArrastrandoCapa('autor')
                        }}
                        onTouchStart={() => {
                          setTabCapa('autor')
                          setArrastrandoCapa('autor')
                        }}
                        style={{ top: `${autorPosY}%` }}
                        className={`absolute left-0 right-0 px-[7%] text-center cursor-ns-resize group ${
                          arrastrandoCapa === 'autor' ? 'ring-1 ring-amber-400/80 bg-black/15 rounded-lg py-0.5' : ''
                        }`}
                        title={t('coverStudio.dragAuthorTooltip')}
                      >
                        <span className="opacity-0 group-hover:opacity-90 transition-opacity absolute -top-5 left-1/2 -translate-x-1/2 px-2 py-0.5 rounded-full bg-black/75 text-amber-300 text-[9px] font-mono inline-flex items-center gap-1 pointer-events-none whitespace-nowrap">
                          <GripVertical className="w-2.5 h-2.5" /> {t('coverStudio.layerAuthor')} {autorPosY}%
                        </span>
                        <div style={construirEstiloPreview('autor')}>
                          {autorTexto.trim()}
                        </div>
                      </div>
                    )}
                  </div>
                )}
              </>
            ) : (
              <div className="text-center p-8 text-rdc-muted">
                <BookImage className="w-12 h-12 mx-auto mb-3 opacity-35" />
                <p className="text-sm font-medium text-rdc-text/80">
                  {t('coverStudio.emptyPreviewTitle')}
                </p>
                <p className="text-xs text-rdc-muted mt-1 max-w-[260px] mx-auto">
                  {t('coverStudio.emptyPreviewDesc')}
                </p>
              </div>
            )}
          </div>

          {/* Botones de Acción */}
          <div className="space-y-2.5 pt-1">
            <button
              type="button"
              onClick={handleAdoptarPortada}
              disabled={!portadaBase || guardandoPortada || generandoPortada}
              className="w-full py-3 bg-[var(--mep-accent)] hover:opacity-90 disabled:opacity-45 text-[var(--mep-accent-text)] font-titulo font-bold text-sm rounded-xl transition-all flex items-center justify-center gap-2 cursor-pointer shadow-sm"
            >
              {guardandoPortada ? (
                <>
                  <Loader2 className="w-4 h-4 animate-spin" />
                  <span>{t('coverStudio.adoptingBtn')}</span>
                </>
              ) : (
                <>
                  <CheckCircle2 className="w-4 h-4" />
                  <span>{t('coverStudio.adoptOfficialBtn')}</span>
                </>
              )}
            </button>

            <button
              type="button"
              onClick={handleAbrirEditorAvanzado}
              disabled={!proyecto?.id}
              className="w-full py-2.5 bg-[var(--mep-ai-bg)] hover:opacity-90 border border-[var(--mep-ai-border)] disabled:opacity-45 text-[var(--mep-ai-text)] font-titulo font-bold text-xs rounded-xl transition-all flex items-center justify-center gap-2 cursor-pointer shadow-xs"
              title={t('coverStudio.openAdvancedEditorTooltip')}
            >
              <PenTool className="w-4 h-4" />
              <span>{t('coverStudio.openAdvancedEditorBtn')}</span>
            </button>

            <button
              type="button"
              onClick={handleDescargarPortada}
              disabled={!portadaBase || descargandoPortada}
              className="w-full py-2.5 bg-[var(--mep-bg)] hover:border-[var(--mep-accent)] disabled:opacity-45 text-[var(--mep-text)] border border-[var(--mep-border)] font-titulo font-semibold text-xs rounded-xl transition-all flex items-center justify-center gap-2 cursor-pointer"
            >
              {descargandoPortada ? (
                <>
                  <Loader2 className="w-4 h-4 animate-spin" />
                  <span>{t('coverStudio.exportingPngBtn')}</span>
                </>
              ) : (
                <>
                  <Download className="w-4 h-4" />
                  <span>
                    {mostrarRotulacion ? t('coverStudio.downloadTitledBtn') : t('coverStudio.downloadCleanBtn')}
                  </span>
                </>
              )}
            </button>
          </div>

          <p className="text-[11px] text-rdc-muted leading-relaxed">
            {t('coverStudio.footerNote')}
          </p>
        </div>
      </div>
    </div>
  )
}
