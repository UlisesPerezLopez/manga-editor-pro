// PanelArtStudio.jsx
// Estudio dividido para "Generador de Viñetas" en MEP — Manga Editor Pro.
// Permite seleccionar Capítulo > Página > Viñeta, asociar avatares de personajes como anclajes anti-alucinación,
// y generar/persistir las ilustraciones de viñetas con FLUX.1 Dev y Firma Visual activa.

import { useState, useEffect, useMemo, useRef } from 'react'
import { useNavigate } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { useTheme } from '../context/ThemeContext'
import {
  Sparkles,
  Layers,
  Film,
  Camera,
  Users,
  Image as ImageIcon,
  Download,
  Save,
  RotateCcw,
  CheckCircle2,
  AlertTriangle,
  RefreshCw,
  Maximize2,
  Paperclip,
  X,
  FileText,
  Sliders,
  ChevronRight,
  ChevronDown,
  ChevronUp,
  Move,
  ZoomIn,
  Plus,
  Trash2
} from 'lucide-react'
import { chaptersAPI, vinetasAPI, charactersAPI, obtenerUrlImagen } from '../services/api'
import useCharacterStore from '../store/characterStore'
import useProjectStore from '../store/projectStore'
import useAiStore from '../store/aiStore'
import { getDefaultAvatar } from '../assets/avatars'
import Spinner from './UI/Spinner'
import MangaIcon from './common/MangaIcon'
import { LEGENDARY_STYLES } from '../data/stylePresets'
import ChapterFilmstrip from './ChapterFilmstrip'

// Función Segura de Extracción Numérica (Anti-NaN)
const parsearNumeroSeguro = (valor, porDefecto = 1) => {
  if (typeof valor === 'number' && !isNaN(valor)) return valor
  const match = String(valor || '').match(/\d+/)
  return match ? parseInt(match[0], 10) : porDefecto
}

// Caché ligera en memoria de sesión para el catálogo estático de poses (/projects/poses)
let _posesCatalogCache = null
let _posesCatalogPromise = null

// Extractor Robusto y Polimórfico de Datos de Viñeta (aislado por proyectoId)
const extraerDatosVineta = (capIdOrNum, pNum, vNum, listaCapitulos, storeGuiones, proyectoId = null) => {
  if (!listaCapitulos || listaCapitulos.length === 0) return null

  // 1. Localizar el capítulo por id numérico, por campo numero o por índice
  const cap = listaCapitulos.find(c => 
    String(c.id) === String(capIdOrNum) || 
    String(c.numero) === String(capIdOrNum) ||
    String(c.numero_capitulo) === String(capIdOrNum)
  ) || listaCapitulos[Number(capIdOrNum) - 1] || listaCapitulos[0]

  if (!cap) return null

  // 2. Extraer el guion (solo desde el store si pertenece a este proyectoId; si no, cap.guion_json)
  const candStore = storeGuiones?.[cap.id] || storeGuiones?.[cap.numero]
  let guion =
    candStore && (!proyectoId || candStore._proyectoId === undefined || Number(candStore._proyectoId) === Number(proyectoId))
      ? candStore
      : null
  if (!guion && cap.guion_json) {
    try {
      guion = typeof cap.guion_json === 'string' ? JSON.parse(cap.guion_json) : cap.guion_json
    } catch (e) {
      console.error("[PanelArtStudio] Error parseando guion_json:", e)
    }
  }

  if (!guion) return null

  // 3. Normalizar array de páginas (soporta array directo u objeto con paginas/pages/escenas)
  const paginas = Array.isArray(guion) 
    ? guion 
    : (guion.paginas || guion.pages || guion.escenas || [])

  const pagina = paginas.find(p => Number(p.numero || p.pagina || p.num) === Number(pNum)) 
    || paginas[Number(pNum) - 1]

  if (!pagina) return null

  // 4. Normalizar array de viñetas (vinetas/panels/cuadros)
  const vinetas = Array.isArray(pagina.vinetas) 
    ? pagina.vinetas 
    : (pagina.panels || pagina.cuadros || [])

  const vineta = vinetas.find(v => Number(v.numero || v.vineta || v.num) === Number(vNum)) 
    || vinetas[Number(vNum) - 1]

  if (!vineta) return null

  return {
    descripcion: vineta.descripcion_escena || vineta.prompt_visual || vineta.descripcion_visual || vineta.descripcion || vineta.prompt || vineta.texto || "",
    plano: vineta.plano || vineta.angulo_camara || vineta.encuadre || "Plano General (Wide Shot)",
    dialogo: vineta.dialogo || vineta.texto_dialogo || vineta.narracion || "",
    imagen_url: vineta.imagen_url || vineta.url || null,
    personajes: Array.isArray(vineta.personajes_en_escena) && vineta.personajes_en_escena.length > 0
      ? vineta.personajes_en_escena
      : (Array.isArray(vineta.personajes) ? vineta.personajes : []),
    prompt_usado: vineta.prompt_usado || ""
  }
}

// Normaliza texto eliminando diacríticos y pasando a minúsculas para coincidencia exacta de nombres
const normalizarTextoBusqueda = (texto) =>
  String(texto || '')
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .toLowerCase()

const escaparRegex = (s) => s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')

// Auto-selección estricta por viñeta:
// 1) Marca ÚNICAMENTE los personajes del elenco cuyo nombre aparezca explícitamente en `descripcionVisual`.
// 2) Si `descripcionVisual` no está vacía y NO menciona a ningún personaje del elenco (ej. paisaje puro),
//    devuelve [] (0 personajes activos), salvo coincidencia parcial explícita con algún token de `fallbackNombres`.
// 3) Solo si `descripcionVisual` está completamente vacía, recurre a `fallbackNombres` (`personajes_en_escena`).
const detectarPersonajesEnDescripcion = (descripcionVisual, listaPersonajes = [], fallbackNombres = []) => {
  if (!Array.isArray(listaPersonajes) || listaPersonajes.length === 0) return []

  const descNorm = normalizarTextoBusqueda(descripcionVisual)
  if (descNorm.trim()) {
    // Contar frecuencia de primeros nombres para evitar falsos positivos cuando dos personajes comparten nombre
    const conteoPrimerNombre = new Map()
    listaPersonajes.forEach((p) => {
      const primer = normalizarTextoBusqueda(p?.nombre).trim().split(/\s+/)[0]
      if (primer && primer.length >= 3) {
        conteoPrimerNombre.set(primer, (conteoPrimerNombre.get(primer) || 0) + 1)
      }
    })

    const menciones = []
    listaPersonajes.forEach((p) => {
      const nomNorm = normalizarTextoBusqueda(p?.nombre).trim()
      if (!nomNorm) return

      const tokensCandidatos = [nomNorm]
      const primer = nomNorm.split(/\s+/)[0]
      if (primer && primer !== nomNorm && primer.length >= 3 && conteoPrimerNombre.get(primer) === 1) {
        tokensCandidatos.push(primer)
      }

      let primeraPos = -1
      for (const tok of tokensCandidatos) {
        const re = new RegExp(`(?:^|[^a-z0-9])${escaparRegex(tok)}(?=$|[^a-z0-9])`, 'i')
        const m = re.exec(descNorm)
        if (m) {
          const pos = m.index
          if (primeraPos === -1 || pos < primeraPos) {
            primeraPos = pos
          }
        }
      }
      if (primeraPos !== -1) {
        menciones.push({ id: p.id, pos: primeraPos })
      }
    })

    if (menciones.length > 0) {
      menciones.sort((a, b) => a.pos - b.pos)
      return menciones.map((m) => m.id)
    }

    // Si hay descripción visual pero ningún personaje del elenco fue mencionado,
    // solo aceptar `fallbackNombres` cuando algún token (>=3 letras) del nombre aparezca en la descripción.
    // Así los paisajes puros sin personajes (ej. "Cielo negro iluminado por relámpagos...") quedan en 0 activos.
    if (Array.isArray(fallbackNombres) && fallbackNombres.length > 0) {
      const nombresNorm = fallbackNombres
        .filter((n) => typeof n === 'string' && n.trim())
        .map((n) => normalizarTextoBusqueda(n).trim())
      const coincidenciasParciales = listaPersonajes
        .filter((p) => {
          const nomNorm = normalizarTextoBusqueda(p?.nombre).trim()
          if (!nomNorm || !nombresNorm.some((n) => n === nomNorm)) return false
          const palabras = nomNorm.split(/\s+/).filter((w) => w.length >= 3)
          return palabras.some((w) => {
            const re = new RegExp(`(?:^|[^a-z0-9])${escaparRegex(w)}(?=$|[^a-z0-9])`, 'i')
            return re.test(descNorm)
          })
        })
        .map((p) => p.id)
      return coincidenciasParciales
    }

    return []
  }

  // Fallback completo únicamente cuando `descripcionVisual` está vacía
  if (Array.isArray(fallbackNombres) && fallbackNombres.length > 0) {
    const nombresNorm = fallbackNombres
      .filter((n) => typeof n === 'string' && n.trim())
      .map((n) => normalizarTextoBusqueda(n).trim())
    return listaPersonajes
      .filter((p) => {
        const nomNorm = normalizarTextoBusqueda(p?.nombre).trim()
        return nomNorm && nombresNorm.some((n) => n === nomNorm)
      })
      .map((p) => p.id)
  }

  return []
}

const ENCUADRES_CAMARA = [
  { id: 'Gran Plano General (GPG)',       label: 'Gran Plano General (GPG)',       desc: 'Paisaje inmenso y escala épica' },
  { id: 'Plano General (PG)',             label: 'Plano General (PG)',             desc: 'Entorno amplio y ubicación de personajes' },
  { id: 'Plano Entero (PE)',              label: 'Plano Entero (PE)',              desc: 'Cuerpo completo de pies a cabeza' },
  { id: 'Plano Americano (3/4)',          label: 'Plano Americano (3/4)',          desc: 'De rodillas hacia arriba (acción / duelo)' },
  { id: 'Plano Medio (PM)',               label: 'Plano Medio (PM)',               desc: 'De cintura para arriba, ideal para diálogo' },
  { id: 'Plano Medio Corto (PMC)',        label: 'Plano Medio Corto (PMC)',        desc: 'De pecho hacia arriba, foco dramático' },
  { id: 'Primer Plano (PP)',              label: 'Primer Plano (PP)',              desc: 'Rostro y expresión emocional intensa' },
  { id: 'Primerísimo Primer Plano (PPP)', label: 'Primerísimo Primer Plano (PPP)', desc: 'Mirada o rasgo facial muy cerrado' },
  { id: 'Plano Detalle (PD)',             label: 'Plano Detalle (PD)',             desc: 'Ojos, manos, arma o artefacto clave' },
]

const ANGULOS_CAMARA = [
  { id: 'Normal (Nivel de ojos)',    label: 'Normal (Nivel de ojos)' },
  { id: 'Picado',                    label: 'Picado' },
  { id: 'Contrapicado',              label: 'Contrapicado' },
  { id: 'Cenital (Desde arriba)',    label: 'Cenital (Desde arriba)' },
  { id: 'Nadir (Desde abajo)',       label: 'Nadir (Desde abajo)' },
  { id: 'Plano Holandés (Inclinado)', label: 'Plano Holandés (Inclinado)' },
  { id: 'Objetivo',                  label: 'Objetivo' },
  { id: 'Subjetivo (POV)',           label: 'Subjetivo (POV)' },
]

const normalizarEncuadre = (valor) => {
  const v = (valor || '').trim()
  if (!v) return 'Plano Medio (PM)'
  if (ENCUADRES_CAMARA.some((e) => e.id === v)) return v
  const low = v.toLowerCase()
  if (low.includes('gran plano general') || low.includes('gpg')) return 'Gran Plano General (GPG)'
  if (low.includes('general') || low.includes('wide') || low.includes('(pg)')) return 'Plano General (PG)'
  if (low.includes('americano') || low.includes('3/4')) return 'Plano Americano (3/4)'
  if (low.includes('entero') || low.includes('full')) return 'Plano Entero (PE)'
  if (low.includes('medio corto') || low.includes('pmc')) return 'Plano Medio Corto (PMC)'
  if (low.includes('primerísimo') || low.includes('primerisimo') || low.includes('ppp')) return 'Primerísimo Primer Plano (PPP)'
  if (low.includes('primer plano') || low.includes('close-up') || low.includes('closeup')) return 'Primer Plano (PP)'
  if (low.includes('detalle') || low.includes('detail')) return 'Plano Detalle (PD)'
  return 'Plano Medio (PM)'
}

const esCamaraIncompatibleConPoseCuerpoEntero = (plano, angulo, poseId) => {
  if (!poseId) return false
  const pLow = String(plano || '').toLowerCase()
  const aLow = String(angulo || '').toLowerCase()
  const esPlanoCerrado =
    pLow.includes('primer plano') ||
    pLow.includes('(pp)') ||
    pLow.includes('primerísimo') ||
    pLow.includes('primerisimo') ||
    pLow.includes('(ppp)') ||
    pLow.includes('plano detalle') ||
    pLow.includes('(pd)')
  const esPOV = aLow.includes('subjetiv') || aLow.includes('pov')
  const esCenital = aLow.includes('cenital') || aLow.includes('desde arriba')
  if (esPlanoCerrado || esPOV) return true
  if (esCenital && poseId !== 'pose_h13') return true
  return false
}

const ASPECT_RATIOS = [
  { id: '16:9', label: '16:9 Panorámica',      aspectClass: 'aspect-video',  resolucion: '1216x832' },
  { id: '4:3',  label: '4:3 Estándar Horiz.',  aspectClass: 'aspect-[4/3]',  resolucion: '1152x896' },
  { id: '3:4',  label: '3:4 Vertical Cómic',   aspectClass: 'aspect-[3/4]',  resolucion: '832x1216' },
  { id: '9:16', label: '9:16 Altura / Splash', aspectClass: 'aspect-[9/16]', resolucion: '768x1344' },
  { id: '1:1',  label: '1:1 Cuadrada',         aspectClass: 'aspect-square', resolucion: '1024x1024' },
]

const LienzoVacio = ({ esLocal = true }) => (
  <div className="flex flex-col items-center justify-center text-center p-8 space-y-3 min-h-[420px]">
    <div className="w-16 h-16 rounded-2xl border-2 border-slate-700 bg-slate-800 flex items-center justify-center text-slate-400 shadow-[2px_2px_0px_0px_rgba(0,0,0,0.85)]">
      <ImageIcon className="w-8 h-8 opacity-60" />
    </div>
    <div className="space-y-1">
      <h4 className="font-titulo font-black text-sm text-slate-200">
        Lienzo de Viñeta Vacío
      </h4>
      <p className="text-xs text-slate-400 max-w-sm">
        Escribe la descripción de la escena en el panel izquierdo y pulsa «Generar Ilustración de Viñeta ({esLocal ? 'ComfyUI Local' : 'IA Cloud'})».
      </p>
    </div>
  </div>
)

export default function PanelArtStudio({ proyecto, onActualizar }) {
  const navigate = useNavigate()
  const { t } = useTranslation()
  const { isDark } = useTheme()
  const { personajes, cargarPersonajes } = useCharacterStore()
  const {
    vinetasEstudio,
    setVinetaEstudio,
    removerImagenVineta,
    capitulosGuiones,
    setGuionCapitulo,
    cargarVinetasCatalogo,
    telemetriaVineta,
    setTelemetriaVineta
  } = useProjectStore()
  const { aiMode, providerMode, estadoIA, verificarEstadoIA } = useAiStore()
  const esLocal = providerMode === 'local' || aiMode === 'local'
  const [mostrarGuiaPrompts, setMostrarGuiaPrompts] = useState(false)
  const [avisoPoseDesactivada, setAvisoPoseDesactivada] = useState(false)

  const projectId = proyecto?.id ? Number(proyecto.id) : null
  const modo = proyecto?.modo_creacion || 'propio'

  // Estados de navegación encadenada: Capítulo > Página > Viñeta
  const [capitulos, setCapitulos] = useState([])
  const [cargandoCapitulos, setCargandoCapitulos] = useState(true)
  const [capituloSeleccionadoNum, setCapituloSeleccionadoNum] = useState(1)
  const [paginaSeleccionadaNum, setPaginaSeleccionadaNum] = useState(1)
  const [vinetaSeleccionadaNum, setVinetaSeleccionadaNum] = useState(1)
  const activeProjectRef = useRef(projectId)
  activeProjectRef.current = projectId

  // Extracción Numérica Segura (Anti-NaN)
  const capNum = parsearNumeroSeguro(capituloSeleccionadoNum, 1)
  const pagNum = parsearNumeroSeguro(paginaSeleccionadaNum, 1)
  const vinNum = parsearNumeroSeguro(vinetaSeleccionadaNum, 1)

  // Clave canónica e indexada en el store global de Zustand (nunca fallback a proyecto 1)
  const claveActual = projectId ? `${projectId}_${capNum}_${pagNum}_${vinNum}` : ''
  const vinetaActiva = (claveActual && vinetasEstudio[claveActual]) || {}

  // Datos reactivos derivados de la viñeta activa en Zustand (persistentes a través de re-renders)
  const descripcionVisual = vinetaActiva.descripcion ?? ''
  const planoSeleccionado = normalizarEncuadre(vinetaActiva.plano ?? 'Plano Medio (PM)')
  const anguloSeleccionado = vinetaActiva.angulo ?? 'Normal (Nivel de ojos)'
  const fuerzaLora = typeof vinetaActiva.lora_strength_override === 'number'
    ? vinetaActiva.lora_strength_override
    : 0.55
  const dialogoTexto = vinetaActiva.dialogo ?? ''
  const personajesSeleccionados = vinetaActiva.personajes_ids || []
  const aspectRatioSeleccionado = vinetaActiva.aspect_ratio || '1:1'
  const imagenGenerada = vinetaActiva.imagen_url || null
  const promptUsado = vinetaActiva.prompt_usado || ''
  const renderKey = vinetaActiva.timestamp || 1
  const poseSeleccionadaId = vinetaActiva.pose_id ?? null
  const controlnetModo = vinetaActiva.controlnet_mode ?? 'openpose'

  // Estados locales transitorios
  const [generando, setGenerando] = useState(false)
  const [guardando, setGuardando] = useState(false)
  const [creandoPagina, setCreandoPagina] = useState(false)
  const [creandoVineta, setCreandoVineta] = useState(false)
  const [eliminandoVineta, setEliminandoVineta] = useState(false)
  const [notificacionExito, setNotificacionExito] = useState(null)
  const [errorMensaje, setErrorMensaje] = useState(null)
  const [lightboxAbierto, setLightboxAbierto] = useState(false)
  const [motorOnline, setMotorOnline] = useState(null)
  const [verificandoMotor, setVerificandoMotor] = useState(false)

  // Estados del selector visual de poses ControlNet
  const [catalogoPoses, setCatalogoPoses] = useState({ vertical: [], horizontal: [] })
  const [cargandoPoses, setCargandoPoses] = useState(false)
  const [tabPoses, setTabPoses] = useState('vertical')
  const [bloquePosesAbierto, setBloquePosesAbierto] = useState(true)

  // Cargar catálogo de poses oficiales desde GET /projects/poses (con caché de sesión)
  useEffect(() => {
    let cancelado = false
    if (_posesCatalogCache) {
      setCatalogoPoses(_posesCatalogCache)
      return () => { cancelado = true }
    }
    const cargarPoses = async () => {
      setCargandoPoses(true)
      try {
        if (!_posesCatalogPromise) {
          _posesCatalogPromise = vinetasAPI.obtenerPoses()
            .then((res) => {
              const parsed = {
                vertical: res?.data?.vertical || [],
                horizontal: res?.data?.horizontal || []
              }
              _posesCatalogCache = parsed
              return parsed
            })
            .finally(() => {
              _posesCatalogPromise = null
            })
        }
        const data = await _posesCatalogPromise
        if (!cancelado && data) {
          setCatalogoPoses(data)
        }
      } catch (err) {
        console.warn('[PanelArtStudio] Error cargando catálogo de poses:', err)
      } finally {
        if (!cancelado) setCargandoPoses(false)
      }
    }
    cargarPoses()
    return () => { cancelado = true }
  }, [])

  const handleSeleccionarPose = (pose, orientacion) => {
    if (!pose || poseSeleccionadaId === pose.id) {
      setVinetaEstudio(claveActual, { pose_id: null })
      setAvisoPoseDesactivada(false)
      return
    }

    if (esCamaraIncompatibleConPoseCuerpoEntero(planoSeleccionado, anguloSeleccionado, pose.id)) {
      setVinetaEstudio(claveActual, { pose_id: null })
      setAvisoPoseDesactivada(true)
      return
    }

    let nuevoRatio = aspectRatioSeleccionado
    if (orientacion === 'vertical') {
      nuevoRatio = '3:4'
    } else if (orientacion === 'horizontal') {
      if (aspectRatioSeleccionado !== '16:9' && aspectRatioSeleccionado !== '4:3') {
        nuevoRatio = '4:3'
      }
    }

    setAvisoPoseDesactivada(false)
    setVinetaEstudio(claveActual, {
      pose_id: pose.id,
      aspect_ratio: nuevoRatio
    })
  }

  const handleControlnetModoChange = (modo) => {
    setVinetaEstudio(claveActual, { controlnet_mode: modo })
  }

  const poseSeleccionadaObj = useMemo(() => {
    if (!poseSeleccionadaId) return null
    return (
      catalogoPoses.vertical.find(p => p.id === poseSeleccionadaId) ||
      catalogoPoses.horizontal.find(p => p.id === poseSeleccionadaId) ||
      null
    )
  }, [poseSeleccionadaId, catalogoPoses])

  const posesDisponibles = tabPoses === 'vertical' ? catalogoPoses.vertical : catalogoPoses.horizontal

  // Comprobar estado de conectividad del motor activo:
  // - En modo Local (Ollama + ComfyUI), NUNCA llamar a /api/ai/health/freellmapi; usar aiStore (/generate/estado-ia cacheado).
  // - En modo Cloud, consultar /api/ai/health/freellmapi.
  const verificarEstadoMotor = async (forzar = false) => {
    setVerificandoMotor(true)
    try {
      if (esLocal) {
        await verificarEstadoIA(forzar)
        const latest = useAiStore.getState().estadoIA
        const comfyOk = latest?.subsistemas?.comfyui_local?.estado === 'OPERATIVO'
        setMotorOnline(Boolean(comfyOk))
      } else {
        const res = await vinetasAPI.checkFreeLLMAPI()
        setMotorOnline(Boolean(res?.data?.online))
      }
    } catch (e) {
      setMotorOnline(false)
    } finally {
      setVerificandoMotor(false)
    }
  }

  useEffect(() => {
    if (esLocal) {
      if (estadoIA?.subsistemas?.comfyui_local) {
        setMotorOnline(estadoIA.subsistemas.comfyui_local.estado === 'OPERATIVO')
      } else {
        verificarEstadoMotor(false)
      }
    } else {
      verificarEstadoMotor(false)
    }
  }, [esLocal, estadoIA?.subsistemas?.comfyui_local?.estado])

  // Aislamiento estricto por proyecto: reset inmediato + carga protegida con cancelación
  useEffect(() => {
    let cancelled = false

    // Reset inmediato antes del nuevo fetch para evitar cualquier fuga visual del proyecto anterior
    setCapitulos([])
    setCapituloSeleccionadoNum(1)
    setPaginaSeleccionadaNum(1)
    setVinetaSeleccionadaNum(1)
    setErrorMensaje(null)
    setNotificacionExito(null)
    setCargandoCapitulos(Boolean(projectId))

    if (!projectId) {
      return () => { cancelled = true }
    }

    const cargarTodoProyecto = async () => {
      try {
        const [capsRes] = await Promise.all([
          chaptersAPI.listar(projectId),
          cargarPersonajes(projectId),
          cargarVinetasCatalogo(projectId),
        ])
        if (cancelled || activeProjectRef.current !== projectId) return
        const list = capsRes?.data || []
        setCapitulos(list)
        if (list.length > 0) {
          setCapituloSeleccionadoNum(list[0].numero || 1)
        }
      } catch (e) {
        if (!cancelled) {
          console.warn('Error al cargar capítulos en PanelArtStudio:', e)
        }
      } finally {
        if (!cancelled && activeProjectRef.current === projectId) {
          setCargandoCapitulos(false)
        }
      }
    }

    cargarTodoProyecto()
    return () => {
      cancelled = true
    }
  }, [projectId])

  const cargarCapitulosProyecto = async (mantenerSeleccion = true) => {
    if (!projectId) return []
    const targetProjectId = projectId
    setCargandoCapitulos(true)
    try {
      const res = await chaptersAPI.listar(targetProjectId)
      if (activeProjectRef.current !== targetProjectId) return []
      const list = res?.data || []
      setCapitulos(list)
      if (list.length > 0 && !mantenerSeleccion) {
        const primerCap = list[0]
        setCapituloSeleccionadoNum(primerCap.numero)
      }
      return list
    } catch (e) {
      console.warn('Error al cargar capítulos en PanelArtStudio:', e)
      return []
    } finally {
      if (activeProjectRef.current === targetProjectId) {
        setCargandoCapitulos(false)
      }
    }
  }

  // Garantiza que exista el capítulo activo en BD antes de crear páginas o viñetas manuales
  const asegurarCapituloActivoBD = async () => {
    let lista = capitulos
    let cap = lista.find(c => parsearNumeroSeguro(c.numero) === capNum)
    if (!cap) {
      await chaptersAPI.crearCapitulo(projectId, {
        numero: capNum,
        titulo: `Capítulo ${capNum}`
      })
      lista = await cargarCapitulosProyecto(true)
      cap = lista.find(c => parsearNumeroSeguro(c.numero) === capNum) || lista[0]
    }
    return cap
  }

  // Añadir nueva página manualmente al capítulo activo
  const handleAgregarPagina = async () => {
    if (!projectId || creandoPagina) return
    setCreandoPagina(true)
    setErrorMensaje(null)
    try {
      const cap = await asegurarCapituloActivoBD()
      if (!cap?.id) throw new Error('No se pudo inicializar el capítulo activo.')

      // Si el capítulo no tenía ninguna página persistida aún (se veía Página 1 virtual), persistir Pág. 1 primero
      const paginasBD = Array.isArray(cap.paginas) ? cap.paginas : []
      if (paginasBD.length === 0) {
        await vinetasAPI.crearPaginaManual(projectId, cap.id)
      }

      const res = await vinetasAPI.crearPaginaManual(projectId, cap.id)
      const nuevaPagNum = Number(res?.data?.numero || res?.data?.orden || (paginasDisponibles[paginasDisponibles.length - 1] || 1) + 1)

      const listaActualizada = await cargarCapitulosProyecto(true)
      const capRefrescado = listaActualizada.find(c => Number(c.id) === Number(cap.id))
      if (capRefrescado?.guion_json) {
        setGuionCapitulo(capRefrescado.numero, capRefrescado.guion_json)
      }

      setPaginaSeleccionadaNum(nuevaPagNum)
      setVinetaSeleccionadaNum(1)
      setNotificacionExito(`✅ Página ${nuevaPagNum} creada con Viñeta 1 lista para escribir.`)
      setTimeout(() => setNotificacionExito(null), 3500)
    } catch (err) {
      console.error('[PanelArtStudio] Error añadiendo página:', err)
      setErrorMensaje(err.response?.data?.detail || err.message || 'No se pudo crear la nueva página.')
    } finally {
      setCreandoPagina(false)
    }
  }

  // Añadir nueva viñeta manualmente a la página indicada (o a la página activa)
  const handleAgregarVineta = async (targetPagNum = pagNum) => {
    if (!projectId || creandoVineta) return
    setCreandoVineta(true)
    setErrorMensaje(null)
    try {
      let cap = await asegurarCapituloActivoBD()
      if (!cap?.id) throw new Error('No se pudo inicializar el capítulo activo.')

      let paginaObj = (cap.paginas || []).find(p => Number(p.numero) === Number(targetPagNum))
      if (!paginaObj) {
        if (Number(targetPagNum) === 1 && (!cap.paginas || cap.paginas.length === 0)) {
          const resPag = await vinetasAPI.crearPaginaManual(projectId, cap.id)
          paginaObj = resPag?.data
        } else {
          const resPag = await chaptersAPI.crearPagina(projectId, cap.id, {
            numero: Number(targetPagNum),
            layout_template: 'standard'
          })
          paginaObj = resPag?.data
        }
      }

      if (!paginaObj?.id) throw new Error(`No se pudo localizar la Página ${targetPagNum}.`)

      const res = await vinetasAPI.crearVinetaManual(projectId, paginaObj.id)
      const nuevaVinNum = Number(res?.data?.orden || res?.data?.numero_vineta || (vinetasDisponibles[vinetasDisponibles.length - 1] || 1) + 1)

      const listaActualizada = await cargarCapitulosProyecto(true)
      const capRefrescado = listaActualizada.find(c => Number(c.id) === Number(cap.id))
      if (capRefrescado?.guion_json) {
        setGuionCapitulo(capRefrescado.numero, capRefrescado.guion_json)
      }

      setPaginaSeleccionadaNum(Number(targetPagNum))
      setVinetaSeleccionadaNum(nuevaVinNum)
      setNotificacionExito(`✅ Viñeta ${nuevaVinNum} añadida a la Página ${targetPagNum}.`)
      setTimeout(() => setNotificacionExito(null), 3500)
    } catch (err) {
      console.error('[PanelArtStudio] Error añadiendo viñeta:', err)
      setErrorMensaje(err.response?.data?.detail || err.message || 'No se pudo crear la nueva viñeta.')
    } finally {
      setCreandoVineta(false)
    }
  }

  // Eliminar una ranura de viñeta sobrante en la página indicada, renumerando 1..N y persistiendo en el capítulo
  const handleEliminarVineta = async (targetPagNum = pagNum, targetVinNum = vinNum) => {
    if (!projectId || eliminandoVineta) return
    const cap = capitulos.find(c => parsearNumeroSeguro(c.numero) === capNum) || null
    if (!cap) return

    // Construir copia mutable de guion_json desde store o BD
    const candStore = capitulosGuiones?.[cap.id] || capitulosGuiones?.[cap.numero]
    let guionOrig =
      candStore && (!projectId || candStore._proyectoId === undefined || Number(candStore._proyectoId) === projectId)
        ? candStore
        : null
    if (!guionOrig && cap.guion_json) {
      try {
        guionOrig = typeof cap.guion_json === 'string' ? JSON.parse(cap.guion_json) : cap.guion_json
      } catch {
        guionOrig = null
      }
    }

    const guionClon =
      guionOrig && typeof guionOrig === 'object' && !Array.isArray(guionOrig)
        ? JSON.parse(JSON.stringify(guionOrig))
        : {
            titulo_capitulo: cap.titulo || `Capítulo ${capNum}`,
            sinopsis: cap.sinopsis || '',
            escenas: Array.isArray(guionOrig) ? JSON.parse(JSON.stringify(guionOrig)) : [],
          }

    const claveColeccion = Array.isArray(guionClon.escenas)
      ? 'escenas'
      : Array.isArray(guionClon.paginas)
        ? 'paginas'
        : 'escenas'
    if (!Array.isArray(guionClon[claveColeccion])) {
      guionClon[claveColeccion] = []
    }
    const listaPaginas = guionClon[claveColeccion]
    let pagIdx = listaPaginas.findIndex(
      p => Number(p?.numero ?? p?.numero_pagina ?? p?.pagina ?? p?.num) === Number(targetPagNum)
    )
    if (pagIdx < 0 && listaPaginas[Number(targetPagNum) - 1]) {
      pagIdx = Number(targetPagNum) - 1
    }
    if (pagIdx < 0) return

    const pagObj = listaPaginas[pagIdx]
    const vinetasPag = Array.isArray(pagObj.vinetas) ? pagObj.vinetas : []
    if (vinetasPag.length <= 1) return

    let vinIdx = vinetasPag.findIndex(
      v => Number(v?.numero ?? v?.vineta ?? v?.num) === Number(targetVinNum)
    )
    if (vinIdx < 0 && vinetasPag[Number(targetVinNum) - 1]) {
      vinIdx = Number(targetVinNum) - 1
    }
    if (vinIdx < 0) return

    const claveTarget = `${projectId}_${capNum}_${targetPagNum}_${targetVinNum}`
    const tieneImg = Boolean(
      vinetasEstudio?.[claveTarget]?.imagen_url ||
        vinetasPag[vinIdx]?.imagen_url ||
        (Number(targetPagNum) === Number(pagNum) && Number(targetVinNum) === Number(vinNum) && imagenGenerada)
    )
    if (tieneImg) {
      const ok = window.confirm(
        `La Viñeta ${targetVinNum} (Página ${targetPagNum}) ya tiene una ilustración generada. ¿Seguro que deseas eliminarla junto con su ranura?`
      )
      if (!ok) return
    }

    setEliminandoVineta(true)
    setErrorMensaje(null)
    try {
      if (tieneImg) {
        try {
          await vinetasAPI.borrarImagenVineta(projectId, capNum, targetPagNum, targetVinNum)
        } catch (errImg) {
          console.warn('[PanelArtStudio] Aviso al purgar imagen previa de viñeta eliminada:', errImg)
        }
      }

      // Eliminar viñeta y renumerar 1..N en la página
      const vinetasRestantes = vinetasPag
        .filter((_, idx) => idx !== vinIdx)
        .map((v, idx) => ({
          ...v,
          numero: idx + 1,
        }))
      pagObj.vinetas = vinetasRestantes

      // Mantener sincronizada la colección gemela si existieran ambas ('escenas' y 'paginas')
      if (claveColeccion === 'escenas' && Array.isArray(guionClon.paginas) && guionClon.paginas[pagIdx]) {
        guionClon.paginas[pagIdx].vinetas = JSON.parse(JSON.stringify(vinetasRestantes))
      } else if (claveColeccion === 'paginas' && Array.isArray(guionClon.escenas) && guionClon.escenas[pagIdx]) {
        guionClon.escenas[pagIdx].vinetas = JSON.parse(JSON.stringify(vinetasRestantes))
      }

      await chaptersAPI.actualizarCapitulo(projectId, cap.id, {
        guion_json: guionClon,
      })

      removerImagenVineta(claveTarget)
      setGuionCapitulo(cap.numero, guionClon, projectId)
      await Promise.all([
        cargarCapitulosProyecto(true),
        cargarVinetasCatalogo(projectId),
      ])

      const nuevoIndiceValido = Math.max(1, Math.min(Number(targetVinNum) - 1 || 1, vinetasRestantes.length))
      if (Number(targetPagNum) === Number(pagNum)) {
        setVinetaSeleccionadaNum(nuevoIndiceValido)
      }
      setNotificacionExito(`🗑️ Viñeta ${targetVinNum} eliminada de la Página ${targetPagNum} (${vinetasRestantes.length} restantes).`)
      setTimeout(() => setNotificacionExito(null), 3500)
    } catch (err) {
      console.error('[PanelArtStudio] Error eliminando viñeta:', err)
      setErrorMensaje(err.response?.data?.detail || err.message || 'No se pudo eliminar la viñeta.')
    } finally {
      setEliminandoVineta(false)
    }
  }

  // Obtener el objeto del capítulo activo
  const capituloActivo = useMemo(() => {
    return capitulos.find(c => parsearNumeroSeguro(c.numero) === capNum) || null
  }, [capitulos, capNum])

  // Desglose de páginas del capítulo activo
  const paginasDisponibles = useMemo(() => {
    if (!capitulos || capitulos.length === 0) return [1]
    const cap = capitulos.find(c => 
      String(c.id) === String(capNum) || 
      String(c.numero) === String(capNum) ||
      String(c.numero_capitulo) === String(capNum)
    ) || capitulos[Number(capNum) - 1] || capitulos[0]

    const candStore = capitulosGuiones?.[cap?.id] || capitulosGuiones?.[cap?.numero]
    let guion =
      candStore && (!projectId || candStore._proyectoId === undefined || Number(candStore._proyectoId) === projectId)
        ? candStore
        : null
    if (!guion && cap?.guion_json) {
      try {
        guion = typeof cap.guion_json === 'string' ? JSON.parse(cap.guion_json) : cap.guion_json
      } catch (e) {
        guion = null
      }
    }
    const paginas = Array.isArray(guion) ? guion : (guion?.paginas || guion?.pages || guion?.escenas || [])
    if (paginas.length > 0) {
      return paginas.map((p, idx) => Number(p.numero || p.pagina || p.num || idx + 1))
    }
    if (cap?.paginas && cap.paginas.length > 0) {
      return cap.paginas.map(p => p.numero)
    }
    return [1]
  }, [capitulos, capNum, capitulosGuiones, projectId])

  // Desglose de viñetas de la página activa
  const vinetasDisponibles = useMemo(() => {
    if (!capitulos || capitulos.length === 0) return [1, 2, 3, 4]
    const cap = capitulos.find(c => 
      String(c.id) === String(capNum) || 
      String(c.numero) === String(capNum) ||
      String(c.numero_capitulo) === String(capNum)
    ) || capitulos[Number(capNum) - 1] || capitulos[0]

    const candStore = capitulosGuiones?.[cap?.id] || capitulosGuiones?.[cap?.numero]
    let guion =
      candStore && (!projectId || candStore._proyectoId === undefined || Number(candStore._proyectoId) === projectId)
        ? candStore
        : null
    if (!guion && cap?.guion_json) {
      try {
        guion = typeof cap.guion_json === 'string' ? JSON.parse(cap.guion_json) : cap.guion_json
      } catch (e) {
        guion = null
      }
    }
    const paginas = Array.isArray(guion) ? guion : (guion?.paginas || guion?.pages || guion?.escenas || [])
    const pagina = paginas.find(p => Number(p.numero || p.pagina || p.num) === Number(pagNum)) 
      || paginas[Number(pagNum) - 1]
    const vinetas = Array.isArray(pagina?.vinetas) ? pagina.vinetas : (pagina?.panels || pagina?.cuadros || [])
    if (vinetas.length > 0) {
      return vinetas.map((v, i) => Number(v.numero || v.vineta || v.num || i + 1))
    }
    return [1, 2, 3, 4]
  }, [capitulos, capNum, pagNum, capitulosGuiones, projectId])

  // Hidratación reactiva desde guion_json y auto-selección estricta de personajes al cambiar de viñeta
  useEffect(() => {
    if (!projectId || !claveActual || !capitulos || capitulos.length === 0) return

    const vinetaGuardada = vinetasEstudio[claveActual]
    const datosGuion = extraerDatosVineta(capNum, pagNum, vinNum, capitulos, capitulosGuiones, projectId)

    // Si ya tiene contenido o imagen en el store global, preservar texto/imagen;
    // pero si el usuario NO guardó una selección manual de personajes, aplicar auto-selección estricta por descripcion_visual
    if (vinetaGuardada?.descripcion || vinetaGuardada?.imagen_url) {
      if (!vinetaGuardada.personajes_manual && personajes.length > 0) {
        const descReferencia = vinetaGuardada.descripcion || datosGuion?.descripcion || ""
        const idsEstrictos = detectarPersonajesEnDescripcion(
          descReferencia,
          personajes,
          datosGuion?.personajes || []
        )
        const actuales = Array.isArray(vinetaGuardada.personajes_ids) ? vinetaGuardada.personajes_ids : []
        const cambio =
          idsEstrictos.length !== actuales.length ||
          idsEstrictos.some((id, idx) => id !== actuales[idx])
        if (cambio) {
          setVinetaEstudio(claveActual, {
            personajes_ids: idsEstrictos,
            personajes_manual: false
          })
        }
      }
      return
    }

    if (datosGuion) {
      const idsPersonajes = detectarPersonajesEnDescripcion(
        datosGuion.descripcion || "",
        personajes,
        datosGuion.personajes || []
      )

      setVinetaEstudio(claveActual, {
        descripcion: datosGuion.descripcion || "",
        plano: datosGuion.plano || "Plano General (Wide Shot)",
        dialogo: datosGuion.dialogo || "",
        imagen_url: datosGuion.imagen_url || null,
        personajes_ids: idsPersonajes,
        personajes_manual: false,
        prompt_usado: datosGuion.prompt_usado || ""
      })
    }
  }, [claveActual, capitulos?.length, personajes?.length]) // Dependencias seguras sin bucle reactivo

  // Sincronizadores de inputs con el store global de Zustand
  const handleDescripcionChange = (e) => {
    setVinetaEstudio(claveActual, { descripcion: e.target.value })
  }

  // Guardrail automático Cámara vs. Pose ControlNet: evita deformaciones en Primer Plano / POV / Cenital
  useEffect(() => {
    if (!claveActual || !poseSeleccionadaId) return
    if (esCamaraIncompatibleConPoseCuerpoEntero(planoSeleccionado, anguloSeleccionado, poseSeleccionadaId)) {
      setVinetaEstudio(claveActual, { pose_id: null })
      setAvisoPoseDesactivada(true)
    }
  }, [claveActual, planoSeleccionado, anguloSeleccionado, poseSeleccionadaId, setVinetaEstudio])

  const handlePlanoChange = (e) => {
    const nuevoPlano = e.target.value
    if (poseSeleccionadaId && esCamaraIncompatibleConPoseCuerpoEntero(nuevoPlano, anguloSeleccionado, poseSeleccionadaId)) {
      setVinetaEstudio(claveActual, { plano: nuevoPlano, pose_id: null })
      setAvisoPoseDesactivada(true)
      return
    }
    setAvisoPoseDesactivada(false)
    setVinetaEstudio(claveActual, { plano: nuevoPlano })
  }

  const handleAnguloChange = (e) => {
    const nuevoAngulo = e.target.value
    if (poseSeleccionadaId && esCamaraIncompatibleConPoseCuerpoEntero(planoSeleccionado, nuevoAngulo, poseSeleccionadaId)) {
      setVinetaEstudio(claveActual, { angulo: nuevoAngulo, pose_id: null })
      setAvisoPoseDesactivada(true)
      return
    }
    setAvisoPoseDesactivada(false)
    setVinetaEstudio(claveActual, { angulo: nuevoAngulo })
  }

  const handleFuerzaLoraChange = (e) => {
    const val = Math.round(Number(e.target.value) * 100) / 100
    setVinetaEstudio(claveActual, { lora_strength_override: val })
  }

  const handleDialogoChange = (e) => {
    setVinetaEstudio(claveActual, { dialogo: e.target.value })
  }

  const handleAspectRatioChange = (arId) => {
    setVinetaEstudio(claveActual, { aspect_ratio: arId })
  }

  // Preset legendario si aplica
  const presetActual = useMemo(() => {
    if (!proyecto?.estilo_legendario) return null
    const cleanId = proyecto.estilo_legendario.replace('aleatorio_', '').replace('legendario_', '')
    return LEGENDARY_STYLES.find(s => s.id === cleanId || s.id === proyecto.estilo_legendario)
  }, [proyecto?.estilo_legendario])

  // Toggle de personaje en escena en el store de Zustand (marca selección manual explícita del usuario)
  const togglePersonaje = (personajeId) => {
    const actuales = vinetaActiva.personajes_ids || []
    const nuevos = actuales.includes(personajeId)
      ? actuales.filter(id => id !== personajeId)
      : [...actuales, personajeId]
    setVinetaEstudio(claveActual, { personajes_ids: nuevos, personajes_manual: true })
  }
  const handleTogglePersonaje = togglePersonaje

  // Enlace y Depuración de handleGenerarVineta
  const handleGenerarVineta = async (e) => {
    if (e) e.preventDefault()
    console.log(">>> [PanelArtStudio] Click en Generar Viñeta detectado.")

    const promptLimpio = (descripcionVisual || "").trim()
    if (!promptLimpio) {
      setErrorMensaje("Debes escribir una descripción para la viñeta antes de generar.")
      return
    }

    setGenerando(true)
    setErrorMensaje(null)
    setNotificacionExito(null)

    const nuevaSeed = Math.floor(Math.random() * 2147483647)

    const payload = {
      capitulo_num: capNum,
      pagina_num: pagNum,
      vineta_num: vinNum,
      prompt: promptLimpio,
      plano: planoSeleccionado || "Plano Medio (PM)",
      angulo: anguloSeleccionado || "Normal (Nivel de ojos)",
      dialogo: dialogoTexto || "",
      personajes_ids: vinetaActiva.personajes_ids || [],
      aspect_ratio: aspectRatioSeleccionado || "1:1",
      seed: nuevaSeed,
      referencia_extra_url: null,
      pose_id: poseSeleccionadaId || null,
      controlnet_mode: controlnetModo || "openpose",
      lora_strength_override: fuerzaLora,
    }

    console.log(">>> [PanelArtStudio] Despachando payload al backend:", payload)

    try {
      const res = await vinetasAPI.generarImagen(proyecto.id, payload)
      console.log(">>> [PanelArtStudio] Respuesta recibida:", res.data)
      const resData = res.data || res
      const nuevaUrl = resData.imagen_url || resData.vineta?.imagen_url || resData.url

      console.log(">>> [PanelArtStudio] Nueva URL de viñeta recibida:", nuevaUrl)

      if (nuevaUrl) {
        console.log(">>> [PanelArtStudio] Fijando nueva imagen en Zustand:", nuevaUrl)
        const timestamp = Date.now()

        if (resData.ai_telemetry) {
          setTelemetriaVineta?.(resData.ai_telemetry)
        }

        // Actualización directa e inmediata en el store global de Zustand
        setVinetaEstudio(claveActual, {
          imagen_url: nuevaUrl,
          descripcion: promptLimpio,
          plano: planoSeleccionado,
          prompt_usado: resData.prompt_usado || "",
          ai_telemetry: resData.ai_telemetry || null,
          timestamp: timestamp
        })

        setNotificacionExito("¡Nueva variación generada y cargada en el lienzo!")
        setTimeout(() => setNotificacionExito(null), 3000)
        
        // PROHIBIDO llamar a onActualizar() aquí: provoca refetch destructivo en el padre.
      } else {
        console.warn(">>> [PanelArtStudio] No se encontró URL en la respuesta:", resData)
        throw new Error(resData?.detail || "No se recibió la URL de la imagen generada.")
      }
    } catch (err) {
      console.error(">>> [PanelArtStudio] Error al generar viñeta:", err)
      const data = err.response?.data
      const detalle = data?.detail || err.message || "Error al conectar con el motor de imagen."
      
      // Si el backend devolvió el prompt compilado a pesar del error (ej. 502), persistirlo en el visor para auditoría
      const promptEnviado = typeof detalle === 'object' ? detalle.prompt_usado : (data?.prompt_usado || "")
      if (promptEnviado) {
        setVinetaEstudio(claveActual, { prompt_usado: promptEnviado })
      }

      const msg = typeof detalle === 'object' ? (detalle.mensaje || detalle.detail || detalle.message || JSON.stringify(detalle)) : detalle
      setErrorMensaje(typeof msg === 'string' ? msg : JSON.stringify(msg))
      verificarEstadoMotor()
    } finally {
      setGenerando(false)
    }
  }

  // Guardar datos / vincular manualmente a la base de datos
  const handleGuardarVinetaBD = async () => {
    if (!projectId) return
    const promptLimpio = (descripcionVisual || "").trim()

    setGuardando(true)
    setErrorMensaje(null)

    try {
      const payload = {
        capitulo_num: capNum,
        pagina_num: pagNum,
        vineta_num: vinNum,
        imagen_url: imagenGenerada || undefined,
        prompt: promptLimpio || undefined,
        plano: planoSeleccionado || 'Plano medio',
        dialogo: (dialogoTexto || '').trim() || undefined
      }

      const res = await vinetasAPI.guardarVineta(projectId, payload)
      if (res.data?.exito) {
        setVinetaEstudio(claveActual, {
          imagen_url: imagenGenerada,
          descripcion: promptLimpio,
          plano: planoSeleccionado,
          dialogo: dialogoTexto
        })

        setNotificacionExito(`💾 Viñeta ${vinNum} (Pág. ${pagNum}) sincronizada en SQLite.`)
        setTimeout(() => setNotificacionExito(null), 3500)
        if (onActualizar) onActualizar()
      }
    } catch (err) {
      setErrorMensaje(err.response?.data?.detail || err.message || 'Error al guardar datos de la viñeta.')
    } finally {
      setGuardando(false)
    }
  }

  // Descargar imagen generada
  const handleDescargarImagen = () => {
    if (!imagenGenerada) return
    const a = document.createElement('a')
    a.href = obtenerUrlImagen(imagenGenerada)
    a.download = `${proyecto?.nombre || 'manga'}_cap${capNum}_pag${pagNum}_v${vinNum}.png`
    document.body.appendChild(a)
    a.click()
    document.body.removeChild(a)
  }

  // Borrar ilustración de la viñeta actual en BD, disco y estado global
  const handleBorrarIlustracionActual = async () => {
    if (!projectId || !capNum || !pagNum || !vinNum) return
    const confirmar = window.confirm(`¿Seguro que deseas eliminar la ilustración de la Viñeta ${vinNum} (Página ${pagNum}, Capítulo ${capNum})?`)
    if (!confirmar) return

    try {
      await vinetasAPI.borrarImagenVineta(projectId, capNum, pagNum, vinNum)
      removerImagenVineta(claveActual)
      setNotificacionExito(`🗑️ Ilustración de la Viñeta ${vinNum} eliminada correctamente.`)
      setTimeout(() => setNotificacionExito(null), 3500)
      if (onActualizar) onActualizar()
    } catch (err) {
      console.error('[PanelArtStudio] Error al borrar ilustración:', err)
      setErrorMensaje(err.response?.data?.detail || err.message || 'Error al eliminar la ilustración de la viñeta.')
    }
  }

  // Ratio config actual
  const ratioConfig = ASPECT_RATIOS.find(r => r.id === aspectRatioSeleccionado) || ASPECT_RATIOS[4]

  return (
    <div className="space-y-6">

      {/* ── Cabecera de la Herramienta Entintada ── */}
      <div
        className="flex flex-wrap items-center justify-between gap-4 p-4 rounded-xl border shadow-sm"
        style={{
          backgroundColor: 'var(--mep-surface)',
          borderColor: 'var(--mep-border)',
          color: 'var(--mep-text)',
        }}
      >
        
        <div className="flex items-center gap-3">
          <div
            className="w-12 h-12 rounded-xl border flex items-center justify-center flex-shrink-0"
            style={{
              backgroundColor: 'var(--mep-bg)',
              borderColor: 'var(--mep-border)',
            }}
          >
            <MangaIcon name="imagenes_ia_generadas" size={28} />
          </div>
          <div>
            <div className="flex items-center gap-2">
              <h3 className="font-titulo text-lg font-black leading-tight" style={{ color: 'var(--mep-text)' }}>
                Generador de Viñetas (Panel Art Studio)
              </h3>
              {presetActual ? (
                <span
                  className="text-[10px] px-2.5 py-0.5 rounded-full border font-bold uppercase tracking-wider font-titulo flex items-center gap-1"
                  style={{
                    backgroundColor: 'var(--mep-ai-bg)',
                    borderColor: 'var(--mep-ai-border)',
                    color: 'var(--mep-ai-text)',
                  }}
                >
                  <Sparkles className="w-3 h-3" style={{ color: 'var(--mep-accent)' }} />
                  <span>{presetActual.nombre}</span>
                </span>
              ) : (
                <span
                  className="text-[10px] px-2.5 py-0.5 rounded-full border font-bold uppercase tracking-wider font-titulo"
                  style={{
                    backgroundColor: 'var(--mep-bg)',
                    borderColor: 'var(--mep-border)',
                    color: 'var(--mep-text-muted)',
                  }}
                >
                  Firma {modo}
                </span>
              )}
            </div>
            <p className="text-xs font-medium mt-0.5" style={{ color: 'var(--mep-text-muted)' }}>
              Genera ilustraciones de viñetas encadenadas por capítulo y página con anclajes de personajes anti-alucinación ({esLocal ? 'ComfyUI Local' : 'IA Cloud'}).
            </p>
          </div>
        </div>

        {/* Badges de Estado Rápido y Motor IA */}
        <div className="flex flex-wrap items-center gap-2 text-xs font-mono font-bold" style={{ color: 'var(--mep-text-muted)' }}>
          <button
            type="button"
            onClick={() => verificarEstadoMotor(true)}
            disabled={verificandoMotor}
            className={`px-2.5 py-1 rounded-lg border flex items-center gap-1.5 transition-colors cursor-pointer text-[11px] ${
              motorOnline === true
                ? isDark
                  ? 'bg-emerald-950/60 text-emerald-300 border-emerald-800/60'
                  : 'bg-[#E3EFEA] text-[#1D5241] border-[#BBD6CA]'
                : motorOnline === false
                ? isDark
                  ? 'bg-red-950/60 text-red-300 border-red-800/60'
                  : 'bg-red-50 text-red-700 border-red-300'
                : 'border-[var(--mep-border)] bg-[var(--mep-bg)] text-[var(--mep-text-muted)]'
            }`}
            title={esLocal ? 'Haz clic para comprobar el estado de ComfyUI Local en el puerto 8188' : 'Haz clic para comprobar el estado del motor de imagen'}
          >
            <span className={`w-2 h-2 rounded-full ${
              motorOnline === true
                ? 'bg-emerald-500 animate-pulse'
                : motorOnline === false
                ? 'bg-red-500'
                : 'bg-slate-400'
            }`} />
            <span>
              {verificandoMotor
                ? 'Comprobando...'
                : motorOnline === true
                ? 'Motor Local: Conectado'
                : motorOnline === false
                ? 'Motor Local: Desconectado'
                : 'Comprobando Motor...'}
            </span>
          </button>

          <span
            className="px-2.5 py-1 rounded-lg border"
            style={{
              backgroundColor: 'var(--mep-bg)',
              borderColor: 'var(--mep-border)',
              color: 'var(--mep-text)',
            }}
          >
            Cap. {capNum}
          </span>
          <ChevronRight className="w-3.5 h-3.5 opacity-60" />
          <span
            className="px-2.5 py-1 rounded-lg border"
            style={{
              backgroundColor: 'var(--mep-bg)',
              borderColor: 'var(--mep-border)',
              color: 'var(--mep-text)',
            }}
          >
            Pág. {pagNum}
          </span>
          <ChevronRight className="w-3.5 h-3.5 opacity-60" />
          <span
            className="px-2.5 py-1 rounded-lg border font-bold"
            style={{
              backgroundColor: 'var(--mep-accent)',
              borderColor: 'var(--mep-accent)',
              color: 'var(--mep-accent-text)',
            }}
          >
            Viñeta {vinNum}
          </span>
        </div>

      </div>

      {/* Alertas de Notificación de Éxito */}
      {notificacionExito && (
        <div
          className={`p-3.5 rounded-xl border text-xs font-bold flex items-center justify-between animate-fade-in ${
            isDark
              ? 'bg-emerald-950/50 border-emerald-800/60 text-emerald-200'
              : 'bg-[#E3EFEA] border-[#BBD6CA] text-[#1D5241]'
          }`}
        >
          <div className="flex items-center gap-2">
            <CheckCircle2 className="w-4 h-4 text-emerald-600 dark:text-emerald-400 flex-shrink-0" />
            <span>{notificacionExito}</span>
          </div>
          <button
            type="button"
            onClick={() => setNotificacionExito(null)}
            className="text-[11px] underline font-bold cursor-pointer"
          >
            Cerrar
          </button>
        </div>
      )}

      {/* ── ESTRUCTURA EN PANTALLA DIVIDIDA (3 COLUMNAS: PARÁMETROS 33% | LIENZO 42% | FILMSTRIP 25%) ── */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5 items-start">

        {/* ── COLUMNA 1: PARÁMETROS Y PERSONAJES (33% -> 4 cols en grid de 12) ── */}
        <div className="col-span-12 lg:col-span-4 space-y-4">

          {/* 1. Selectores Encadenados (Capítulo -> Página -> Viñeta) */}
          <div
            className="p-4 rounded-xl border shadow-sm space-y-3"
            style={{
              backgroundColor: 'var(--mep-surface)',
              borderColor: 'var(--mep-border)',
              color: 'var(--mep-text)',
            }}
          >
            
            <div className="flex items-center justify-between border-b pb-2" style={{ borderColor: 'var(--mep-border)' }}>
              <span className="font-titulo text-xs font-black uppercase tracking-wider flex items-center gap-1.5">
                <Film className="w-3.5 h-3.5" style={{ color: 'var(--mep-accent)' }} />
                <span>Navegador de Escena</span>
              </span>
              <span className="text-[10px] font-mono" style={{ color: 'var(--mep-text-muted)' }}>
                {capitulos.length} Capítulos
              </span>
            </div>

            <div className="grid grid-cols-2 gap-2">
              {/* Selector de Capítulo */}
              <div className="space-y-1">
                <label className="text-[11px] font-bold font-titulo" style={{ color: 'var(--mep-text-muted)' }}>
                  Capítulo
                </label>
                <select
                  value={capNum}
                  onChange={(e) => {
                    const num = parsearNumeroSeguro(e.target.value, 1)
                    setCapituloSeleccionadoNum(num)
                    setPaginaSeleccionadaNum(1)
                    setVinetaSeleccionadaNum(1)
                  }}
                  className="w-full text-xs font-bold p-2 rounded-lg border cursor-pointer font-mono"
                  style={{
                    backgroundColor: 'var(--mep-bg)',
                    borderColor: 'var(--mep-border)',
                    color: 'var(--mep-text)',
                  }}
                >
                  {capitulos.length > 0 ? (
                    capitulos.map(c => (
                      <option key={c.id || c.numero} value={c.numero}>
                        Cap. {c.numero}: {c.titulo || 'Sin título'}
                      </option>
                    ))
                  ) : (
                    <option value={1}>Capítulo 1</option>
                  )}
                </select>
              </div>

              {/* Selector de Página + botón + Página */}
              <div className="space-y-1">
                <label className="text-[11px] font-bold font-titulo" style={{ color: 'var(--mep-text-muted)' }}>
                  Página
                </label>
                <div className="flex items-center gap-1.5">
                  <select
                    value={pagNum}
                    onChange={(e) => {
                      const num = parsearNumeroSeguro(e.target.value, 1)
                      setPaginaSeleccionadaNum(num)
                      setVinetaSeleccionadaNum(1)
                    }}
                    className="flex-1 min-w-0 text-xs font-bold p-2 rounded-lg border cursor-pointer font-mono"
                    style={{
                      backgroundColor: 'var(--mep-bg)',
                      borderColor: 'var(--mep-border)',
                      color: 'var(--mep-text)',
                    }}
                  >
                    {paginasDisponibles.map(pNum => (
                      <option key={pNum} value={pNum}>
                        Página {pNum}
                      </option>
                    ))}
                  </select>
                  <button
                    type="button"
                    onClick={handleAgregarPagina}
                    disabled={creandoPagina}
                    title="Añadir nueva página al capítulo activo"
                    className="px-2.5 py-2 rounded-lg border text-xs font-titulo font-bold flex items-center gap-1 cursor-pointer transition-all hover:opacity-90 active:scale-95 disabled:opacity-50 shrink-0"
                    style={{
                      backgroundColor: 'var(--mep-accent)',
                      borderColor: 'var(--mep-accent)',
                      color: 'var(--mep-accent-text)',
                    }}
                  >
                    <Plus className="w-3.5 h-3.5" />
                    <span>Página</span>
                  </button>
                </div>
              </div>
            </div>

            {/* Selector de Viñetas tipo Chips + botón + Viñeta */}
            <div className="space-y-1.5 pt-1">
              <label className="text-[11px] font-bold font-titulo flex items-center justify-between" style={{ color: 'var(--mep-text-muted)' }}>
                <span>Viñeta de la Página {pagNum}</span>
                <span className="text-[10px] font-bold" style={{ color: 'var(--mep-accent)' }}>
                  Selecciona una viñeta
                </span>
              </label>
              <div className="flex flex-wrap items-center gap-1.5">
                {vinetasDisponibles.map(vNum => {
                  const activa = vinNum === vNum
                  return (
                    <button
                      key={vNum}
                      type="button"
                      onClick={() => setVinetaSeleccionadaNum(vNum)}
                      className={`px-3 py-1.5 rounded-lg text-xs font-mono font-bold transition-all cursor-pointer border ${
                        activa ? 'scale-[1.03] shadow-xs' : 'hover:opacity-90'
                      }`}
                      style={
                        activa
                          ? {
                              backgroundColor: 'var(--mep-accent)',
                              borderColor: 'var(--mep-accent)',
                              color: 'var(--mep-accent-text)',
                            }
                          : {
                              backgroundColor: 'var(--mep-bg)',
                              borderColor: 'var(--mep-border)',
                              color: 'var(--mep-text)',
                            }
                      }
                    >
                      Viñeta {vNum}
                    </button>
                  )
                })}
                <button
                  type="button"
                  onClick={() => handleAgregarVineta(pagNum)}
                  disabled={creandoVineta}
                  title={`Añadir nueva viñeta a la Página ${pagNum}`}
                  className="px-2.5 py-1.5 rounded-lg text-xs font-titulo font-bold border border-dashed transition-all cursor-pointer flex items-center gap-1 disabled:opacity-50 hover:opacity-90"
                  style={{
                    backgroundColor: 'var(--mep-surface)',
                    borderColor: 'var(--mep-accent)',
                    color: 'var(--mep-accent)',
                  }}
                >
                  <Plus className="w-3.5 h-3.5" />
                  <span>{creandoVineta ? 'Añadiendo...' : 'Viñeta'}</span>
                </button>
                <button
                  type="button"
                  onClick={() => handleEliminarVineta(pagNum, vinNum)}
                  disabled={eliminandoVineta || vinetasDisponibles.length <= 1}
                  title={
                    vinetasDisponibles.length <= 1
                      ? 'Una página debe mantener al menos 1 viñeta'
                      : `Eliminar la Viñeta ${vinNum} de la Página ${pagNum}`
                  }
                  className="px-2.5 py-1.5 rounded-lg text-xs font-titulo font-bold border transition-all cursor-pointer flex items-center gap-1 disabled:opacity-40 disabled:cursor-not-allowed hover:opacity-90"
                  style={{
                    backgroundColor: 'var(--mep-bg)',
                    borderColor: 'var(--mep-border)',
                    color: 'var(--mep-danger, #ef4444)',
                  }}
                >
                  <Trash2 className="w-3.5 h-3.5" />
                  <span>{eliminandoVineta ? 'Eliminando...' : 'Eliminar Viñeta'}</span>
                </button>
              </div>
            </div>

          </div>

          {/* 2. Ficha de la Viñeta Seleccionada */}
          <div
            className="p-4 rounded-xl border shadow-sm space-y-3.5"
            style={{
              backgroundColor: 'var(--mep-surface)',
              borderColor: 'var(--mep-border)',
              color: 'var(--mep-text)',
            }}
          >
            
            <div className="flex items-center justify-between border-b pb-2" style={{ borderColor: 'var(--mep-border)' }}>
              <span className="font-titulo text-xs font-black uppercase tracking-wider flex items-center gap-1.5">
                <Camera className="w-3.5 h-3.5" style={{ color: 'var(--mep-accent)' }} />
                <span>Parámetros de la Viñeta {vinNum}</span>
              </span>
            </div>

            {/* Doble Selector de Cámara: Encuadre + Ángulo / Punto de vista */}
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
              <div className="space-y-1">
                <label className="text-[11px] font-bold font-titulo flex items-center gap-1" style={{ color: 'var(--mep-text-muted)' }}>
                  <span>1. Encuadre</span>
                </label>
                <select
                  value={planoSeleccionado}
                  onChange={handlePlanoChange}
                  className="w-full text-xs p-2 rounded-lg border cursor-pointer font-titulo font-semibold"
                  style={{
                    backgroundColor: 'var(--mep-bg)',
                    borderColor: 'var(--mep-border)',
                    color: 'var(--mep-text)',
                  }}
                >
                  {ENCUADRES_CAMARA.map(p => (
                    <option key={p.id} value={p.id}>
                      {p.label}
                    </option>
                  ))}
                </select>
              </div>

              <div className="space-y-1">
                <label className="text-[11px] font-bold font-titulo flex items-center gap-1" style={{ color: 'var(--mep-text-muted)' }}>
                  <span>2. Ángulo / Punto de vista</span>
                </label>
                <select
                  value={anguloSeleccionado}
                  onChange={handleAnguloChange}
                  className="w-full text-xs p-2 rounded-lg border cursor-pointer font-titulo font-semibold"
                  style={{
                    backgroundColor: 'var(--mep-bg)',
                    borderColor: 'var(--mep-border)',
                    color: 'var(--mep-text)',
                  }}
                >
                  {ANGULOS_CAMARA.map(a => (
                    <option key={a.id} value={a.id}>
                      {a.label}
                    </option>
                  ))}
                </select>
              </div>
            </div>

            {/* Aviso guardrail automático: Pose desactivada en Primer Plano / POV / Cenital */}
            {avisoPoseDesactivada && (
              <div className="text-[11px] leading-snug text-[#9E6B3B] dark:text-amber-300 bg-[#F6EFE2] dark:bg-amber-950/40 border border-[#E2D0B4] dark:border-amber-700/60 rounded-lg px-2.5 py-2 font-titulo">
                Pose de cuerpo entero desactivada automáticamente para evitar deformaciones en Primer Plano / POV / Cenital.
              </div>
            )}

            {/* Aviso informativo no bloqueante si se combina Plano Holandés con una pose recta */}
            {/holand[eé]s|dutch/i.test(`${anguloSeleccionado || ''} ${planoSeleccionado || ''}`) &&
              poseSeleccionadaId &&
              poseSeleccionadaId !== 'pose_h14' && (
                <div className="text-[11px] leading-snug text-[#9E6B3B] dark:text-amber-300 bg-[#F6EFE2] dark:bg-amber-950/40 border border-[#E2D0B4] dark:border-amber-700/60 rounded-lg px-2.5 py-2 font-titulo">
                  Nota: las poses rectas de ControlNet reducen el efecto del Plano Holandés; usa &apos;Sin pose&apos; o &apos;h14 Esquiva holandesa&apos; para inclinación máxima.
                </div>
              )}

            {/* Deslizador discreto de Fuerza de Estilo (LoRA) */}
            <div className="space-y-1 pt-0.5">
              <div className="flex items-center justify-between text-[11px] font-bold font-titulo" style={{ color: 'var(--mep-text-muted)' }}>
                <span>Fuerza del Estilo (LoRA)</span>
                <span className="font-mono font-bold" style={{ color: 'var(--mep-accent)' }}>
                  {fuerzaLora.toFixed(2)}
                </span>
              </div>
              <input
                type="range"
                min={0.30}
                max={0.85}
                step={0.05}
                value={fuerzaLora}
                onChange={handleFuerzaLoraChange}
                className="w-full cursor-pointer"
                style={{ accentColor: 'var(--mep-accent)' }}
                title="Baja el valor en escenas nocturnas, interiores o acción intensa para dar más libertad al escenario"
              />
              <div className="flex justify-between text-[9px] font-mono" style={{ color: 'var(--mep-text-muted)' }}>
                <span>0.30 (Libre)</span>
                <span>0.55 (Equilibrado)</span>
                <span>0.85 (Estricto)</span>
              </div>
            </div>

            {/* Formato / Aspect Ratio */}
            <div className="space-y-1">
              <label className="text-[11px] font-bold font-titulo flex items-center justify-between" style={{ color: 'var(--mep-text-muted)' }}>
                <span>Relación de Aspecto de la Viñeta</span>
                <span className="text-[10px] font-mono">{ratioConfig.resolucion}</span>
              </label>
              <div className="grid grid-cols-3 gap-1.5">
                {ASPECT_RATIOS.map(ar => {
                  const activa = aspectRatioSeleccionado === ar.id
                  return (
                    <button
                      key={ar.id}
                      type="button"
                      onClick={() => handleAspectRatioChange(ar.id)}
                      className={`py-1.5 px-2 rounded-lg border text-center font-mono text-[11px] transition-all cursor-pointer ${
                        activa ? 'font-black shadow-xs' : 'font-medium hover:opacity-90'
                      }`}
                      style={
                        activa
                          ? {
                              backgroundColor: 'var(--mep-accent)',
                              borderColor: 'var(--mep-accent)',
                              color: 'var(--mep-accent-text)',
                            }
                          : {
                              backgroundColor: 'var(--mep-bg)',
                              borderColor: 'var(--mep-border)',
                              color: 'var(--mep-text)',
                            }
                      }
                    >
                      {ar.id}
                    </button>
                  )
                })}
              </div>
            </div>

            {/* Descripción de Escena (Prompt Visual) */}
            <div className="space-y-1">
              <label className="text-[11px] font-bold font-titulo flex items-center justify-between" style={{ color: 'var(--mep-text-muted)' }}>
                <span>Descripción Visual de la Escena</span>
                <span className="text-[10px] text-red-500">* Obligatorio</span>
              </label>
              <textarea
                rows={3}
                value={descripcionVisual}
                onChange={handleDescripcionChange}
                placeholder="Ej: Kaelen desenvaina su espada mientras una ráfaga de fuego ilumina las ruinas ancestrales..."
                className="w-full text-xs font-medium p-2.5 rounded-lg border focus:outline-none leading-relaxed"
                style={{
                  backgroundColor: 'var(--mep-bg)',
                  borderColor: 'var(--mep-border)',
                  color: 'var(--mep-text)',
                }}
              />

              {/* Micro-bloque colapsable: Guía rápida de Prompts */}
              <div
                className="rounded-lg border overflow-hidden"
                style={{
                  backgroundColor: 'var(--mep-bg)',
                  borderColor: 'var(--mep-border)',
                }}
              >
                <button
                  type="button"
                  onClick={() => setMostrarGuiaPrompts(prev => !prev)}
                  className="w-full px-2.5 py-1.5 flex items-center justify-between text-[11px] font-titulo font-semibold transition-colors cursor-pointer"
                  style={{ color: 'var(--mep-text-muted)' }}
                >
                  <span className="flex items-center gap-1.5">
                    <Sparkles className="w-3 h-3" style={{ color: 'var(--mep-accent)' }} />
                    <span>Guía rápida de Prompts (SDXL)</span>
                  </span>
                  {mostrarGuiaPrompts ? <ChevronUp className="w-3.5 h-3.5" /> : <ChevronDown className="w-3.5 h-3.5" />}
                </button>
                {mostrarGuiaPrompts && (
                  <ul
                    className="px-3 pb-2.5 pt-1 text-[11px] space-y-1 border-t list-disc list-inside leading-snug font-titulo"
                    style={{
                      borderColor: 'var(--mep-border)',
                      color: 'var(--mep-text-muted)',
                    }}
                  >
                    <li><strong style={{ color: 'var(--mep-text)' }}>Alinea plano y escena:</strong> el tipo de plano ya se inyecta arriba; evita escribir otro encuadre contradictorio en el texto.</li>
                    <li><strong style={{ color: 'var(--mep-text)' }}>Acciones visuales concretas:</strong> describe gestos, objetos, entorno e iluminación en lugar de pensamientos abstractos.</li>
                    <li><strong style={{ color: 'var(--mep-text)' }}>2+ personajes con ControlNet:</strong> selecciona una <em>Pose ControlNet</em> para fijar posiciones y evitar mezcla de rostros.</li>
                  </ul>
                )}
              </div>
            </div>

            {/* Diálogo / Narración (Referencia) */}
            <div className="space-y-1">
              <label className="text-[11px] font-bold font-titulo flex items-center justify-between" style={{ color: 'var(--mep-text-muted)' }}>
                <span>Diálogo / Texto de Narración (Referencia)</span>
                <span className="text-[10px] opacity-70">Opcional</span>
              </label>
              <input
                type="text"
                value={dialogoTexto}
                onChange={handleDialogoChange}
                placeholder="Ej: '¡No permitiré que destruyas este lugar!'"
                className="w-full text-xs font-medium p-2 rounded-lg border focus:outline-none"
                style={{
                  backgroundColor: 'var(--mep-bg)',
                  borderColor: 'var(--mep-border)',
                  color: 'var(--mep-text)',
                }}
              />
            </div>

          </div>

          {/* 3. Módulo de Coherencia de Personajes (Anti-Alucinación) */}
          <div
            className="p-4 rounded-xl border shadow-sm space-y-3"
            style={{
              backgroundColor: 'var(--mep-surface)',
              borderColor: 'var(--mep-border)',
              color: 'var(--mep-text)',
            }}
          >
            
            <div className="flex flex-wrap items-center justify-between gap-1.5 border-b pb-2" style={{ borderColor: 'var(--mep-border)' }}>
              <div className="flex items-center gap-1.5">
                <Users className="w-3.5 h-3.5" style={{ color: 'var(--mep-accent)' }} />
                <span className="font-titulo text-xs font-black uppercase tracking-wider">
                  Personajes en Escena (Anti-Alucinación)
                </span>
              </div>
              <div className="flex flex-wrap items-center gap-1.5">
                {(() => {
                  const esEncuadreCompatibleFace = !/gran plano general|\(gpg\)|plano general|\(pg\)|plano detalle|\(pd\)/i.test(
                    planoSeleccionado || ''
                  )
                  if (!esEncuadreCompatibleFace) return null
                  const estilosAnimagineUI = new Set([
                    'kodomo_aventura',
                    'shonen_legendario',
                    'shojo_mistico',
                    'isekai_fantasia',
                    'mecha_clasico',
                    'anime_pastoral',
                    'belleza_melancolica',
                    'cosmos_mitologico',
                    'gotico_vampirico',
                    'cyberpunk_90s',
                    'cyberpunk_209x',
                    'seinen_psicologico',
                  ])
                  const estiloActivoUI = String(proyecto?.estilo_visual || proyecto?.estilo_legendario || '')
                    .replace(/^(legendario_|aleatorio_)/i, '')
                    .trim()
                    .toLowerCase()
                  const esEstiloAnimagineUI = estilosAnimagineUI.has(estiloActivoUI)
                  const tieneRetratoReal = (charObj) =>
                    Boolean(
                      charObj?.avatar_url &&
                        String(charObj.avatar_url).replace(/\\/g, '/').toLowerCase().includes('uploads/')
                    )

                  if (personajesSeleccionados.length === 1) {
                    if (esEstiloAnimagineUI) return null
                    const charUnico = personajes.find((p) => p.id === personajesSeleccionados[0])
                    if (!tieneRetratoReal(charUnico)) return null
                    return (
                      <span
                        className="text-[10px] px-2 py-0.5 rounded-full font-bold font-titulo border"
                        style={{
                          backgroundColor: 'var(--mep-bg)',
                          borderColor: 'var(--mep-accent)',
                          color: 'var(--mep-accent)',
                        }}
                        title="Bloqueo de identidad facial activo con ip-adapter-plus-face SDXL sobre el retrato oficial"
                      >
                        🔒 Identidad Facial Activa ({charUnico.nombre})
                      </span>
                    )
                  }

                  if (personajesSeleccionados.length === 2) {
                    const char1 = personajes.find((p) => p.id === personajesSeleccionados[0])
                    const char2 = personajes.find((p) => p.id === personajesSeleccionados[1])
                    if (!char1 || !char2) return null
                    if (esEstiloAnimagineUI) {
                      return (
                        <span
                          className="text-[10px] px-2 py-0.5 rounded-full font-bold font-titulo border"
                          style={{
                            backgroundColor: 'var(--mep-bg)',
                            borderColor: 'var(--mep-accent)',
                            color: 'var(--mep-accent)',
                          }}
                          title="Condicionamiento de texto regional izquierda/derecha activo en Animagine XL 4.0 (sin plus-face)"
                        >
                          🎯 Separación Regional Activa ({char1.nombre} + {char2.nombre})
                        </span>
                      )
                    }
                    if (!tieneRetratoReal(char1) || !tieneRetratoReal(char2)) return null
                    return (
                      <span
                        className="text-[10px] px-2 py-0.5 rounded-full font-bold font-titulo border"
                        style={{
                          backgroundColor: 'var(--mep-bg)',
                          borderColor: 'var(--mep-accent)',
                          color: 'var(--mep-accent)',
                        }}
                        title="Bloqueo de identidad facial regional (izquierda/derecha con attn_mask) activo para ambos personajes"
                      >
                        🔒 Identidad Regional Activa ({char1.nombre} + {char2.nombre})
                      </span>
                    )
                  }

                  return null
                })()}
                <span
                  className="text-[10px] px-2 py-0.5 rounded-full font-bold font-mono border"
                  style={{
                    backgroundColor: 'var(--mep-ai-bg)',
                    borderColor: 'var(--mep-ai-border)',
                    color: 'var(--mep-ai-text)',
                  }}
                >
                  {personajesSeleccionados.length} activos
                </span>
              </div>
            </div>

            <p className="text-[11px] leading-tight" style={{ color: 'var(--mep-text-muted)' }}>
              Marca los personajes presentes en esta viñeta para anclar automáticamente sus rasgos físicos y vestimenta en el prompt.
            </p>

            {personajesSeleccionados.length >= 2 &&
              /primer\s+plano|\(pp\)|primer[íi]simo|\(ppp\)/i.test(planoSeleccionado || '') && (
                <div
                  className="p-2.5 rounded-xl border text-[11px] leading-snug flex items-start gap-2"
                  style={{
                    backgroundColor: 'var(--mep-bg)',
                    borderColor: 'var(--mep-accent)',
                    color: 'var(--mep-text)',
                  }}
                >
                  <AlertTriangle className="w-4 h-4 flex-shrink-0 mt-0.5" style={{ color: 'var(--mep-accent)' }} />
                  <span>
                    Con <strong>{personajesSeleccionados.length} personajes</strong> en <strong>{planoSeleccionado}</strong> las caras pueden superponerse. Recomendamos usar <strong>Plano Medio (PM)</strong> o <strong>Plano Americano (PA)</strong> para una composición limpia.
                  </span>
                </div>
              )}

            {personajesSeleccionados.length === 2 &&
              aspectRatioSeleccionado === '1:1' &&
              !poseSeleccionadaId &&
              /plano americano|3\/4|\(pa\)|plano entero|\(pe\)|plano medio|\(pm\)|\(pmc\)/i.test(
                planoSeleccionado || ''
              ) && (
                <div
                  className="p-2.5 rounded-xl border text-[11px] leading-snug flex items-start gap-2"
                  style={{
                    backgroundColor: 'var(--mep-bg)',
                    borderColor: 'var(--mep-border)',
                    color: 'var(--mep-text)',
                  }}
                >
                  <Sparkles className="w-4 h-4 flex-shrink-0 mt-0.5" style={{ color: 'var(--mep-accent)' }} />
                  <span>
                    Consejo: para 2 personajes, usa formato <strong>4:3 / 16:9</strong> o una <strong>pose OpenPose (2)</strong> para mejor separación.
                  </span>
                </div>
              )}

            {personajes.length > 0 ? (
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 max-h-[220px] overflow-y-auto pr-1 custom-scrollbar">
                {personajes.map(p => {
                  const seleccionado = personajesSeleccionados.includes(p.id)
                  const avatarSrc = p.avatar_url ? obtenerUrlImagen(p.avatar_url) : getDefaultAvatar(p.rol)

                  return (
                    <button
                      key={p.id}
                      type="button"
                      onClick={() => handleTogglePersonaje(p.id)}
                      className={`p-2 rounded-xl border flex items-center gap-2 text-left transition-all cursor-pointer ${
                        seleccionado ? 'shadow-xs' : 'opacity-80 hover:opacity-100'
                      }`}
                      style={{
                        backgroundColor: seleccionado ? 'var(--mep-bg)' : 'transparent',
                        borderColor: seleccionado ? 'var(--mep-accent)' : 'var(--mep-border)',
                        color: 'var(--mep-text)',
                      }}
                    >
                      <img
                        src={avatarSrc}
                        alt={p.nombre}
                        className="w-8 h-8 rounded-lg object-cover border flex-shrink-0"
                        style={{ borderColor: 'var(--mep-border)' }}
                        onError={(e) => {
                          e.target.onerror = null
                          e.target.src = getDefaultAvatar(p.rol)
                        }}
                      />
                      <div className="min-w-0 flex-1">
                        <p className="text-xs font-titulo font-black truncate">
                          {p.nombre}
                        </p>
                        <p className="text-[10px] capitalize truncate" style={{ color: 'var(--mep-text-muted)' }}>
                          {p.rol}
                        </p>
                      </div>
                      <div
                        className="w-4 h-4 rounded-full border-2 flex items-center justify-center flex-shrink-0"
                        style={
                          seleccionado
                            ? {
                                borderColor: 'var(--mep-accent)',
                                backgroundColor: 'var(--mep-accent)',
                                color: 'var(--mep-accent-text)',
                              }
                            : {
                                borderColor: 'var(--mep-border)',
                              }
                        }
                      >
                        {seleccionado && <span className="text-[9px] font-bold">✓</span>}
                      </div>
                    </button>
                  )
                })}
              </div>
            ) : (
              <div
                className="p-3 text-center rounded-lg border border-dashed text-xs"
                style={{
                  borderColor: 'var(--mep-border)',
                  color: 'var(--mep-text-muted)',
                }}
              >
                Aún no hay personajes creados. Ve a la herramienta 'Personajes' para dar de alta al elenco.
              </div>
            )}

          </div>

          {/* 4. Selector Visual de Poses ControlNet (Opcional) */}
          <div
            className="rounded-xl border shadow-sm overflow-hidden"
            style={{
              backgroundColor: 'var(--mep-surface)',
              borderColor: 'var(--mep-border)',
              color: 'var(--mep-text)',
            }}
          >
            {/* Cabecera Colapsable */}
            <button
              type="button"
              onClick={() => setBloquePosesAbierto(prev => !prev)}
              className="w-full p-4 flex items-center justify-between border-b transition-colors cursor-pointer text-left"
              style={{
                backgroundColor: 'var(--mep-bg)',
                borderColor: 'var(--mep-border)',
              }}
            >
              <div className="flex items-center gap-2 min-w-0">
                <Move className="w-3.5 h-3.5 flex-shrink-0" style={{ color: 'var(--mep-accent)' }} />
                <span className="font-titulo text-xs font-black uppercase tracking-wider truncate">
                  Pose ControlNet (Opcional)
                </span>
                {poseSeleccionadaObj ? (
                  <span
                    className="text-[10px] px-2 py-0.5 rounded-full font-bold font-mono truncate max-w-[120px]"
                    style={{
                      backgroundColor: 'var(--mep-accent)',
                      color: 'var(--mep-accent-text)',
                    }}
                  >
                    {poseSeleccionadaObj.label || poseSeleccionadaObj.id}
                  </span>
                ) : (
                  <span
                    className="text-[10px] px-2 py-0.5 rounded-full font-medium border"
                    style={{
                      backgroundColor: 'var(--mep-surface)',
                      borderColor: 'var(--mep-border)',
                      color: 'var(--mep-text-muted)',
                    }}
                  >
                    Sin pose (libre)
                  </span>
                )}
              </div>
              <div className="flex items-center gap-2">
                {bloquePosesAbierto ? (
                  <ChevronUp className="w-4 h-4 opacity-60" />
                ) : (
                  <ChevronDown className="w-4 h-4 opacity-60" />
                )}
              </div>
            </button>

            {/* Contenido expandido */}
            {bloquePosesAbierto && (
              <div className="p-4 space-y-3.5">
                
                {/* Selector de Modo ControlNet: OpenPose vs Depth */}
                <div className="space-y-1.5">
                  <label className="text-[11px] font-bold font-titulo flex items-center justify-between" style={{ color: 'var(--mep-text-muted)' }}>
                    <span>Modo ControlNet</span>
                    <span className="text-[10px] font-mono uppercase font-bold" style={{ color: 'var(--mep-accent)' }}>
                      {controlnetModo === 'openpose' ? 'Esqueleto / Acción' : 'Profundidad 3D / Volumen'}
                    </span>
                  </label>
                  <div className="grid grid-cols-2 gap-2">
                    {[
                      { id: 'openpose', title: 'OpenPose', desc: 'Cuerpo entero y poses de acción' },
                      { id: 'depth', title: 'Depth', desc: 'Planos medios, objetos y geometría' },
                    ].map((m) => {
                      const activo = controlnetModo === m.id
                      return (
                        <button
                          key={m.id}
                          type="button"
                          onClick={() => handleControlnetModoChange(m.id)}
                          className="p-2 rounded-lg border text-left transition-all cursor-pointer"
                          style={
                            activo
                              ? {
                                  backgroundColor: 'var(--mep-accent)',
                                  borderColor: 'var(--mep-accent)',
                                  color: 'var(--mep-accent-text)',
                                }
                              : {
                                  backgroundColor: 'var(--mep-bg)',
                                  borderColor: 'var(--mep-border)',
                                  color: 'var(--mep-text)',
                                }
                          }
                        >
                          <div className="font-titulo text-xs font-black">{m.title}</div>
                          <div className="text-[10px] leading-tight opacity-80">{m.desc}</div>
                        </button>
                      )
                    })}
                  </div>
                </div>

                {/* Filtro Rápido de Orientación (Vertical 3:4 vs Horizontal 4:3 / 16:9) */}
                <div className="space-y-2">
                  <div className="flex items-center justify-between">
                    <label className="text-[11px] font-bold font-titulo" style={{ color: 'var(--mep-text-muted)' }}>
                      Catálogo de Poses
                    </label>
                    <div
                      className="flex rounded-lg border p-0.5"
                      style={{
                        backgroundColor: 'var(--mep-bg)',
                        borderColor: 'var(--mep-border)',
                      }}
                    >
                      {[
                        { id: 'vertical', label: `Vertical (3:4) · ${catalogoPoses.vertical.length}` },
                        { id: 'horizontal', label: `Horizontal (4:3) · ${catalogoPoses.horizontal.length}` },
                      ].map((tb) => (
                        <button
                          key={tb.id}
                          type="button"
                          onClick={() => setTabPoses(tb.id)}
                          className="px-2.5 py-1 text-[11px] font-bold rounded-md font-titulo transition-all cursor-pointer"
                          style={
                            tabPoses === tb.id
                              ? {
                                  backgroundColor: 'var(--mep-surface)',
                                  color: 'var(--mep-accent)',
                                }
                              : {
                                  color: 'var(--mep-text-muted)',
                                }
                          }
                        >
                          {tb.label}
                        </button>
                      ))}
                    </div>
                  </div>

                  {/* Opción default: Sin Pose (Libre) */}
                  <button
                    type="button"
                    onClick={() => setVinetaEstudio(claveActual, { pose_id: null })}
                    className={`w-full p-2 rounded-lg border flex items-center justify-between text-xs font-titulo transition-all cursor-pointer ${
                      !poseSeleccionadaId ? 'font-bold' : 'border-dashed'
                    }`}
                    style={
                      !poseSeleccionadaId
                        ? {
                            backgroundColor: 'var(--mep-bg)',
                            borderColor: 'var(--mep-accent)',
                            color: 'var(--mep-accent)',
                          }
                        : {
                            backgroundColor: 'transparent',
                            borderColor: 'var(--mep-border)',
                            color: 'var(--mep-text-muted)',
                          }
                    }
                  >
                    <span className="flex items-center gap-2">
                      <span
                        className="w-2 h-2 rounded-full"
                        style={{ backgroundColor: !poseSeleccionadaId ? 'var(--mep-accent)' : 'var(--mep-text-muted)' }}
                      />
                      Sin pose (generación libre de IA)
                    </span>
                    {!poseSeleccionadaId && <CheckCircle2 className="w-4 h-4" style={{ color: 'var(--mep-accent)' }} />}
                  </button>

                  {/* Grid de Miniaturas de Poses con Scrollbar Compacto */}
                  <div className="grid grid-cols-3 gap-2 max-h-56 overflow-y-auto pr-1 custom-scrollbar">
                    {posesDisponibles.map((pose) => {
                      const seleccionada = poseSeleccionadaId === pose.id
                      const previewSrc = pose.preview_url || `/comfyui/poses/${tabPoses}/${pose.file}`
                      return (
                        <button
                          key={pose.id}
                          type="button"
                          onClick={() => handleSeleccionarPose(pose, tabPoses)}
                          title={`${pose.label || pose.id} (${tabPoses === 'vertical' ? 'Sincroniza a 3:4' : 'Sincroniza a 4:3'})`}
                          className={`group relative rounded-lg border-2 overflow-hidden flex flex-col transition-all cursor-pointer text-left ${
                            seleccionada ? 'scale-[1.02]' : ''
                          }`}
                          style={{
                            borderColor: seleccionada ? 'var(--mep-accent)' : 'var(--mep-border)',
                            backgroundColor: 'var(--mep-bg)',
                          }}
                        >
                          <div className={`w-full overflow-hidden bg-black flex items-center justify-center ${tabPoses === 'vertical' ? 'aspect-[3/4]' : 'aspect-[4/3]'}`}>
                            <img
                              src={previewSrc}
                              alt={pose.label || pose.id}
                              className="w-full h-full object-contain group-hover:scale-105 transition-transform duration-200"
                              loading="lazy"
                              onError={(e) => {
                                e.target.style.display = 'none'
                              }}
                            />
                          </div>
                          <div
                            className="p-1.5 border-t min-w-0"
                            style={{
                              backgroundColor: 'var(--mep-surface)',
                              borderColor: 'var(--mep-border)',
                            }}
                          >
                            <p className="text-[10px] font-titulo font-bold truncate leading-tight" style={{ color: 'var(--mep-text)' }}>
                              {pose.label || pose.id}
                            </p>
                            <span className="text-[9px] font-mono font-semibold" style={{ color: 'var(--mep-accent)' }}>
                              {tabPoses === 'vertical' ? '3:4' : '4:3'}
                            </span>
                          </div>
                          {seleccionada && (
                            <div
                              className="absolute top-1 right-1 rounded-full p-0.5 shadow-md"
                              style={{
                                backgroundColor: 'var(--mep-accent)',
                                color: 'var(--mep-accent-text)',
                              }}
                            >
                              <CheckCircle2 className="w-3.5 h-3.5" />
                            </div>
                          )}
                        </button>
                      )
                    })}
                  </div>

                  {poseSeleccionadaObj && (
                    <p
                      className="text-[10px] font-titulo font-medium flex items-center gap-1 p-1.5 rounded-lg border"
                      style={{
                        backgroundColor: 'var(--mep-ai-bg)',
                        borderColor: 'var(--mep-ai-border)',
                        color: 'var(--mep-ai-text)',
                      }}
                    >
                      <Sparkles className="w-3 h-3 flex-shrink-0" style={{ color: 'var(--mep-accent)' }} />
                      <span>
                        Pose activa: <strong>{poseSeleccionadaObj.label || poseSeleccionadaObj.id}</strong> ({controlnetModo}). Aspect ratio sincronizado.
                      </span>
                    </p>
                  )}

                </div>

              </div>
            )}
          </div>

        </div>

        {/* ── COLUMNA 2: VISOR CENTRAL DE LA VIÑETA ACTIVA (42% -> 5 cols en grid de 12) ── */}
        <div className="col-span-12 lg:col-span-5 space-y-4">

          {/* Lienzo Contenedor de la Viñeta */}
          <div
            className="p-5 rounded-2xl border shadow-md space-y-4"
            style={{
              backgroundColor: 'var(--mep-surface)',
              borderColor: 'var(--mep-border)',
              color: 'var(--mep-text)',
            }}
          >
            
            {/* Cabecera del Lienzo */}
            <div className="flex flex-wrap items-center justify-between gap-3 border-b pb-3" style={{ borderColor: 'var(--mep-border)' }}>
              <div className="flex items-center gap-2">
                <span className="font-manga text-xl" style={{ color: 'var(--mep-accent)' }}>
                  Viñeta #{vinNum}
                </span>
                <span className="text-xs font-titulo" style={{ color: 'var(--mep-text-muted)' }}>
                  (Cap. {capNum} · Pág. {pagNum})
                </span>
              </div>

              <div className="flex items-center gap-2">
                <span
                  className="text-xs px-2.5 py-1 rounded-lg border font-bold font-titulo"
                  style={{
                    backgroundColor: 'var(--mep-bg)',
                    borderColor: 'var(--mep-border)',
                    color: 'var(--mep-text)',
                  }}
                >
                  {planoSeleccionado}
                </span>
                <span
                  className="text-xs px-2.5 py-1 rounded-lg border font-mono font-bold"
                  style={{
                    backgroundColor: 'var(--mep-bg)',
                    borderColor: 'var(--mep-border)',
                    color: 'var(--mep-text)',
                  }}
                >
                  {aspectRatioSeleccionado}
                </span>
                {imagenGenerada && (
                  <button
                    type="button"
                    onClick={() => setLightboxAbierto(true)}
                    className="p-1.5 rounded-lg border cursor-pointer transition-colors hover:opacity-90"
                    style={{
                      backgroundColor: 'var(--mep-bg)',
                      borderColor: 'var(--mep-border)',
                      color: 'var(--mep-text)',
                    }}
                    title="Ver en pantalla completa"
                  >
                    <ZoomIn className="w-4 h-4" />
                  </button>
                )}
              </div>
            </div>

            {/* Visor de Imagen / Canvas en Aspect Ratio Exacto */}
            <div
              className="w-full flex items-center justify-center p-2 rounded-xl border"
              style={{
                backgroundColor: 'var(--mep-bg)',
                borderColor: 'var(--mep-border)',
              }}
            >
              <div
                className={`w-full max-w-[620px] ${ratioConfig.aspectClass} rounded-xl overflow-hidden border bg-slate-900 relative flex items-center justify-center`}
                style={{ borderColor: 'var(--mep-border)' }}
              >
                
                {generando ? (
                  <div className="w-full h-full min-h-[420px] flex flex-col items-center justify-center bg-slate-900/70 border-2 border-dashed rounded-xl p-6 text-center" style={{ borderColor: 'var(--mep-accent)' }}>
                    <span className="w-12 h-12 border-4 border-t-transparent rounded-full animate-spin mb-4" style={{ borderColor: 'var(--mep-accent)', borderTopColor: 'transparent' }} />
                    <p className="text-white font-bold text-base">Sintetizando escena con {esLocal ? 'ComfyUI Local' : 'IA Cloud'}...</p>
                    <p className="text-slate-400 text-xs mt-1">Inyectando Firma Visual y coherencia de personajes</p>
                  </div>
                ) : imagenGenerada ? (
                  <div 
                    key={`container_${renderKey}`}
                    className="relative w-full h-full min-h-[460px] flex items-center justify-center bg-slate-950 rounded-xl overflow-hidden border border-slate-800 shadow-xl"
                  >
                    <img 
                      key={`img_${imagenGenerada}_${renderKey}`}
                      src={`${obtenerUrlImagen(imagenGenerada)}?t=${renderKey}`} 
                      alt={`Ilustración Viñeta ${vinNum}`}
                      className="max-h-[560px] w-auto object-contain rounded-lg shadow-md animate-fadeIn"
                    />
                    <div className="absolute bottom-3 right-3 flex gap-2">
                      <button
                        type="button"
                        onClick={handleBorrarIlustracionActual}
                        className="px-3 py-1.5 rounded bg-red-950/90 hover:bg-red-800 text-red-200 text-xs border border-red-700/80 flex items-center gap-1 shadow-lg transition cursor-pointer"
                        title="Borrar ilustración de esta viñeta"
                      >
                        🗑️ Limpiar
                      </button>
                      <a 
                        href={obtenerUrlImagen(imagenGenerada)} 
                        download={`cap${capNum}_p${pagNum}_v${vinNum}.png`} 
                        className="px-3 py-1.5 rounded bg-slate-900/90 hover:bg-slate-800 text-white text-xs border border-slate-700 flex items-center gap-1 shadow-lg"
                      >
                        📥 Descargar PNG
                      </a>
                    </div>
                  </div>
                ) : (
                  <LienzoVacio esLocal={esLocal} />
                )}

              </div>
            </div>

            {/* Badge de Telemetría IA */}
            {(vinetaActiva.ai_telemetry || telemetriaVineta) && (
              <div
                className="px-3 py-1.5 rounded-lg border text-xs font-mono flex items-center justify-between"
                style={{
                  backgroundColor: 'var(--mep-ai-bg)',
                  borderColor: 'var(--mep-ai-border)',
                  color: 'var(--mep-ai-text)',
                }}
              >
                <span className="flex items-center gap-1.5">
                  <span>🎨 Motor:</span>
                  <strong>{(vinetaActiva.ai_telemetry || telemetriaVineta).model}</strong>
                </span>
                <span className="flex items-center gap-2">
                  <span>{(vinetaActiva.ai_telemetry || telemetriaVineta).provider}</span>
                  <span>•</span>
                  <span className="font-bold" style={{ color: 'var(--mep-accent)' }}>{(vinetaActiva.ai_telemetry || telemetriaVineta).latency_ms}ms</span>
                </span>
              </div>
            )}

            {/* Visor de Auditoría: PROMPT MAESTRO INYECTADO EN COMFYUI LOCAL */}
            {promptUsado && (
              <div
                className="p-3.5 rounded-xl border space-y-2"
                style={{
                  backgroundColor: 'var(--mep-bg)',
                  borderColor: 'var(--mep-border)',
                  color: 'var(--mep-text)',
                }}
              >
                <div className="flex items-center justify-between gap-2 border-b pb-1.5" style={{ borderColor: 'var(--mep-border)' }}>
                  <span className="font-bold font-titulo uppercase text-[10px] sm:text-xs flex items-center gap-1.5" style={{ color: 'var(--mep-accent)' }}>
                    <Sparkles className="w-3.5 h-3.5 flex-shrink-0" />
                    <span>PROMPT MAESTRO INYECTADO EN {esLocal ? 'COMFYUI LOCAL' : 'MOTOR IA'}:</span>
                  </span>
                  <span className={`font-mono text-[10px] px-2 py-0.5 rounded border font-bold ${
                    promptUsado.length <= (esLocal ? 680 : 1800)
                      ? 'border-emerald-600/40 bg-emerald-600/15 text-emerald-700 dark:text-emerald-400'
                      : 'border-red-500/50 bg-red-500/15 text-red-600 dark:text-red-400'
                  }`}>
                    {promptUsado.length} / {esLocal ? 680 : 1800} chars
                  </span>
                </div>
                <p className="text-xs font-mono leading-relaxed break-words max-h-32 overflow-y-auto pr-1 custom-scrollbar" style={{ color: 'var(--mep-text)' }}>
                  {promptUsado}
                </p>
              </div>
            )}

            {/* Renderizado Visible de Alertas de Error */}
            {errorMensaje && (
              <div className="mb-3 p-3 rounded-lg bg-red-500/15 border border-red-500/40 text-red-600 dark:text-red-300 text-xs flex justify-between items-center animate-fade-in">
                <span>⚠️ {errorMensaje}</span>
                <button
                  type="button"
                  onClick={() => setErrorMensaje(null)}
                  className="font-bold underline ml-2 cursor-pointer"
                >
                  Cerrar
                </button>
              </div>
            )}

            {/* Aviso de Motor Desconectado */}
            {motorOnline === false && (
              <div className="mb-3 p-3 rounded-xl bg-[#F6EFE2] dark:bg-amber-500/10 border border-[#E2D0B4] dark:border-amber-500/40 text-[#9E6B3B] dark:text-amber-300 text-xs flex items-center justify-between">
                <div className="flex items-center gap-2">
                  <span className="w-2.5 h-2.5 rounded-full bg-red-500 animate-pulse flex-shrink-0" />
                  <span><strong>Motor {esLocal ? 'ComfyUI Local' : 'IA'} no detectado:</strong> {esLocal ? 'El servicio ComfyUI en el puerto 8188 no responde.' : 'El proveedor de imagen no responde.'} Asegúrate de iniciarlo antes de solicitar la síntesis.</span>
                </div>
                <button
                  type="button"
                  onClick={verificarEstadoMotor}
                  className="ml-3 px-2.5 py-1 font-bold rounded-lg text-[10px] cursor-pointer whitespace-nowrap"
                  style={{
                    backgroundColor: 'var(--mep-accent)',
                    color: 'var(--mep-accent-text)',
                  }}
                >
                  Reintentar
                </button>
              </div>
            )}

            {/* Aviso de descripción mínima obligatoria (< 15 caracteres) */}
            {descripcionVisual.trim().length < 15 && (
              <div className="mb-2 p-2.5 rounded-xl border border-[#E2D0B4] dark:border-amber-500/40 bg-[#F6EFE2] dark:bg-amber-950/30 text-[#9E6B3B] dark:text-amber-200 text-xs flex items-center gap-2">
                <AlertTriangle className="w-4 h-4 flex-shrink-0" />
                <span>
                  Escribe una descripción visual de al menos 15 caracteres (actual: {descripcionVisual.trim().length}) para generar la viñeta.
                </span>
              </div>
            )}

            {/* Botonera de Acción Principal */}
            <div className="flex flex-wrap items-center justify-between gap-3 pt-2">
              
              <div className="flex flex-wrap items-center gap-2">
                <button
                  type="button"
                  onClick={handleGenerarVineta}
                  disabled={generando || descripcionVisual.trim().length < 15}
                  className="py-3 px-5 rounded-xl font-titulo font-black text-xs shadow-sm active:translate-y-[1px] transition-all flex items-center gap-2 cursor-pointer disabled:opacity-50 disabled:cursor-not-allowed hover:brightness-105"
                  style={{
                    backgroundColor: 'var(--mep-accent)',
                    color: 'var(--mep-accent-text)',
                  }}
                >
                  {generando ? (
                    <>
                      <RefreshCw className="w-4 h-4 animate-spin" />
                      <span>Sintetizando viñeta con {esLocal ? 'ComfyUI Local' : 'IA'}...</span>
                    </>
                  ) : (
                    <>
                      {imagenGenerada ? <RotateCcw className="w-4 h-4" /> : <Sparkles className="w-4 h-4" />}
                      <span>{imagenGenerada ? `Regenerar Variación (${esLocal ? 'ComfyUI Local' : 'IA'})` : `Generar Ilustración de Viñeta (${esLocal ? 'ComfyUI Local' : 'IA'})`}</span>
                    </>
                  )}
                </button>

                {imagenGenerada && (
                  <button
                    type="button"
                    onClick={handleGuardarVinetaBD}
                    disabled={guardando}
                    className="py-3 px-4 rounded-xl border font-titulo font-black text-xs shadow-sm active:translate-y-[1px] transition-all flex items-center gap-1.5 cursor-pointer disabled:opacity-50 hover:opacity-90"
                    style={{
                      backgroundColor: 'var(--mep-surface)',
                      borderColor: 'var(--mep-accent)',
                      color: 'var(--mep-accent)',
                    }}
                    title="Sincronizar y vincular los metadatos en la tabla vinetas y guion_json"
                  >
                    <Save className="w-4 h-4" />
                    <span>{guardando ? 'Guardando...' : 'Guardar en BD'}</span>
                  </button>
                )}
              </div>

              {imagenGenerada && (
                <div className="flex flex-wrap items-center gap-2">
                  <button
                    type="button"
                    onClick={handleBorrarIlustracionActual}
                    className="px-3 py-2 rounded-lg bg-red-950/80 hover:bg-red-900 border border-red-800 text-red-200 text-xs font-bold flex items-center gap-1.5 transition shadow cursor-pointer"
                    title="Borrar ilustración de esta viñeta"
                  >
                    🗑️ Limpiar Viñeta
                  </button>
                  <button
                    type="button"
                    onClick={handleDescargarImagen}
                    className="py-3 px-4 rounded-xl border font-titulo font-bold text-xs flex items-center gap-1.5 cursor-pointer hover:opacity-90"
                    style={{
                      backgroundColor: 'var(--mep-bg)',
                      borderColor: 'var(--mep-border)',
                      color: 'var(--mep-text)',
                    }}
                  >
                    <Download className="w-4 h-4" style={{ color: 'var(--mep-accent)' }} />
                    <span>Descargar PNG</span>
                  </button>
                </div>
              )}

            </div>

          </div>

        </div>

        {/* ── COLUMNA 3: DOCK DE PRODUCCIÓN / TIRA DE VIÑETAS (25% -> 3 cols en lg:grid-cols-12) ── */}
        <div className="col-span-12 lg:col-span-3 space-y-4 lg:sticky lg:top-4">
          <ChapterFilmstrip
            proyecto={proyecto}
            capituloNum={capNum}
            paginaActivaNum={pagNum}
            vinetaActivaNum={vinNum}
            capitulos={capitulos}
            onSeleccionarVineta={(pNum, vNum) => {
              setPaginaSeleccionadaNum(pNum)
              setVinetaSeleccionadaNum(vNum)
            }}
            onAgregarVineta={(targetPagNum) => handleAgregarVineta(targetPagNum)}
            creandoVineta={creandoVineta}
            onEliminarVineta={(targetPagNum, targetVinNum) => handleEliminarVineta(targetPagNum, targetVinNum)}
            eliminandoVineta={eliminandoVineta}
            onMaquetarPagina={(pNum) => {
              if (proyecto?.id) {
                navigate(`/editor/${proyecto.id}?tab=vinetas&cap=${capNum}&pag=${pNum}`)
              }
            }}
          />
        </div>

      </div>

      {/* ── Modal Lightbox Pantalla Completa ── */}
      {lightboxAbierto && imagenGenerada && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-950/90 backdrop-blur-md animate-fade-in"
          onClick={() => setLightboxAbierto(false)}
        >
          <div className="relative max-w-4xl max-h-[90vh] p-2 bg-slate-900 border-2 border-slate-700 rounded-2xl shadow-2xl overflow-hidden" onClick={e => e.stopPropagation()}>
            <button
              type="button"
              onClick={() => setLightboxAbierto(false)}
              className="absolute top-4 right-4 z-10 p-2 rounded-xl bg-slate-950/80 border border-slate-700 text-white hover:bg-slate-800 cursor-pointer"
            >
              <X className="w-5 h-5" />
            </button>
            <img
              key={`lightbox_${imagenGenerada}_${renderKey}`}
              src={`${obtenerUrlImagen(imagenGenerada)}?t=${renderKey}`}
              alt="Viñeta HD"
              className="max-h-[85vh] w-auto object-contain rounded-xl"
            />
          </div>
        </div>
      )}

    </div>
  )
}
