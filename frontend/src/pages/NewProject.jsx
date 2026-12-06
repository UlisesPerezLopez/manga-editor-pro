// NewProject.jsx
// Wizard de creación de nuevo proyecto con separación estricta de los 3 modos:
// 1. Legendario: 25 Estilos Legendarios en vista panorámica 5×5 sin scroll vertical.
// 2. Aleatorio: Tarjeta-Escudo central con ruleta de desaceleración progresiva sin preselección.
// 3. Propio: Gestor de Estilos Propios (LoRAs privados y datasets) traducido en 7 idiomas y cableado a --mep-*.

import { useState, useEffect, useMemo } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import {
  Sparkles,
  ArrowLeft,
  AlertTriangle,
  Upload,
  CheckCircle2,
  Info,
  ChevronDown,
  ChevronUp,
  Image as ImageIcon,
  Loader2
} from 'lucide-react'
import { projectsAPI } from '../services/api'
import useProjectStore from '../store/projectStore'
import LanguageSelector from '../components/common/LanguageSelector'
import ThemeToggle from '../components/common/ThemeToggle'
import AiEngineToggle from '../components/common/AiEngineToggle'
import ErrorBoundary from '../components/UI/ErrorBoundary'
import MangaIcon from '../components/common/MangaIcon'
import ReadingFormatSelector from '../components/common/ReadingFormatSelector'
import StyleSelectorGrid from '../components/common/StyleSelectorGrid'
import RandomStyleRoulette from '../components/common/RandomStyleRoulette'
import { LEGENDARY_STYLES } from '../data/stylePresets'

const MODOS_VALIDOS = ['propio', 'legendario', 'aleatorio']

function NewProjectContent() {
  const navigate = useNavigate()
  const [searchParams] = useSearchParams()
  const { t } = useTranslation()

  const modoUrlInicial = searchParams.get('mode')
  const modoInicialValido = MODOS_VALIDOS.includes(modoUrlInicial) ? modoUrlInicial : null

  const [paso, setPaso] = useState(modoInicialValido ? 2 : 1) // 1: modo, 2: detalles, 3: creando
  const [modoSeleccionado, setModoSeleccionado] = useState(modoInicialValido)
  const [estiloSeleccionado, setEstiloSeleccionado] = useState(null)
  const [filtroEscuelaLegendario, setFiltroEscuelaLegendario] = useState('todos')
  const [sorteandoAleatorio, setSorteandoAleatorio] = useState(false)
  const [form, setForm] = useState({
    nombre: '',
    formato_lectura: 'manga',
  })
  const [error, setError] = useState(null)
  const [cargando, setCargando] = useState(false)

  // Estados para Modo Propio (Gestor de Datasets y Estilos Propios)
  const [estilosPropios, setEstilosPropios] = useState([])
  const [cargandoEstilosPropios, setCargandoEstilosPropios] = useState(false)
  const [mostrarCreadorPropio, setMostrarCreadorPropio] = useState(false)
  const [nuevoEstiloNombre, setNuevoEstiloNombre] = useState('')
  const [archivosDataset, setArchivosDataset] = useState([])
  const [guardandoEstiloPropio, setGuardandoEstiloPropio] = useState(false)
  const [mensajeExitoEstilo, setMensajeExitoEstilo] = useState(null)

  const MODOS = [
    {
      id: 'propio',
      iconName: 'creacion_propia',
      titulo: t('landing.modes.custom.title') || 'Tu Propio Estilo',
      descripcion: t('newProject.customModeDesc') || 'Entrena un LoRA propio con 20+ imágenes o reutiliza tus estilos privados guardados.',
    },
    {
      id: 'legendario',
      iconName: 'modo_legendario',
      titulo: t('landing.modes.legendary.title') || 'Estilos Legendarios',
      descripcion: t('newProject.legendaryModeDesc') || 'Crea en el estilo visual de las 25 grandes escuelas de manga y cómic de la historia.',
    },
    {
      id: 'aleatorio',
      iconName: 'modo_aleatorio',
      titulo: t('landing.modes.random.title') || 'Estilo Sorpresa',
      descripcion: t('newProject.randomModeDesc') || 'Sortea un estilo único de las 25 Biblias de Estilo y déjalo bloqueado para tu aventura.',
    },
  ]

  const { setProyectoActivo } = useProjectStore()

  // Cargar catálogo de estilos propios del usuario actual
  const cargarEstilosPropios = async () => {
    setCargandoEstilosPropios(true)
    try {
      const res = await projectsAPI.estilosPropios()
      const list = res?.data?.estilos || []
      setEstilosPropios(list)
      if (list.length > 0 && !estiloSeleccionado) {
        setEstiloSeleccionado(list[0].id)
      }
    } catch (e) {
      console.warn('Error cargando estilos propios:', e)
    } finally {
      setCargandoEstilosPropios(false)
    }
  }

  // Sincronizar modo cuando se navega directamente con ?mode=propio|legendario|aleatorio
  useEffect(() => {
    const modeParam = searchParams.get('mode')
    if (modeParam && MODOS_VALIDOS.includes(modeParam)) {
      setModoSeleccionado(modeParam)
      setError(null)
      setSorteandoAleatorio(false)
      setEstiloSeleccionado(null)
      setFiltroEscuelaLegendario('todos')
      if (modeParam === 'propio') {
        cargarEstilosPropios()
      }
      setPaso(2)
    }
  }, [searchParams])

  const filtrosEscuelasLegendarias = useMemo(() => [
    { id: 'todos', label: `${t('styleSelector.all') || 'Todos'} (${LEGENDARY_STYLES.length})` },
    { id: 'manga', label: `${t('styleSelector.manga') || 'Manga'} (${LEGENDARY_STYLES.filter(s => s.school === 'manga').length})` },
    { id: 'europeo', label: `${t('styleSelector.european') || 'Europeo'} (${LEGENDARY_STYLES.filter(s => s.school === 'europeo').length})` },
    { id: 'americano', label: `${t('styleSelector.american') || 'Americano'} (${LEGENDARY_STYLES.filter(s => s.school === 'americano').length})` },
  ], [t])

  const estiloLegendarioActivoObj = useMemo(() => {
    if (!estiloSeleccionado) return null
    const cleanId = String(estiloSeleccionado).replace(/^legendario_/, '').replace(/^aleatorio_/, '')
    return LEGENDARY_STYLES.find(s => s.id === cleanId) || null
  }, [estiloSeleccionado])

  const handleSeleccionarModo = (modoId) => {
    setModoSeleccionado(modoId)
    setError(null)
    setSorteandoAleatorio(false)
    if (modoId === 'propio') {
      setEstiloSeleccionado(null)
      cargarEstilosPropios()
    } else if (modoId === 'aleatorio') {
      setEstiloSeleccionado(null)
    } else if (modoId === 'legendario') {
      setEstiloSeleccionado(null)
    }
    setPaso(2)
  }

  const handleGuardarNuevoEstilo = async () => {
    if (!nuevoEstiloNombre.trim()) {
      setError(t('newProject.customStyle.errorRequiredStyleName') || 'Escribe un nombre para tu estilo propio.')
      return
    }
    if (archivosDataset.length < 2) {
      setError(t('newProject.customStyle.errorMinImages') || 'Debes adjuntar al menos 2 imágenes de referencia (mínimo 20 recomendadas).')
      return
    }

    setGuardandoEstiloPropio(true)
    setError(null)
    try {
      const formData = new FormData()
      formData.append('nombre', nuevoEstiloNombre.trim())
      for (const file of archivosDataset) {
        formData.append('imagenes', file)
      }
      const res = await projectsAPI.crearEstiloPropio(formData)
      const nuevoEstilo = res?.data?.estilo
      setMensajeExitoEstilo(
        t('newProject.customStyle.saveSuccess', { name: nuevoEstiloNombre.trim() }) ||
        `Estilo propio "${nuevoEstiloNombre.trim()}" guardado correctamente.`
      )
      setNuevoEstiloNombre('')
      setArchivosDataset([])
      await cargarEstilosPropios()
      if (nuevoEstilo?.id) {
        setEstiloSeleccionado(nuevoEstilo.id)
      }
      setTimeout(() => {
        setMostrarCreadorPropio(false)
        setMensajeExitoEstilo(null)
      }, 1500)
    } catch (err) {
      console.error('Error guardando estilo propio:', err)
      setError(err.response?.data?.detail || t('newProject.customStyle.saveError') || 'Error al guardar el estilo propio.')
    } finally {
      setGuardandoEstiloPropio(false)
    }
  }

  const handleCrear = async () => {
    if (!form.nombre.trim()) {
      setError(t('newProject.errorRequiredName') || 'El nombre del proyecto es obligatorio')
      return
    }
    if (modoSeleccionado === 'legendario' && !estiloSeleccionado) {
      setError(t('newProject.errorSelectLegendary') || 'Selecciona un estilo legendario para continuar')
      return
    }
    if (modoSeleccionado === 'aleatorio' && (!estiloSeleccionado || sorteandoAleatorio)) {
      setError(t('newProject.randomRoulette.errorMustRoll') || 'Lanza el dado para sortear tu estilo antes de crear el proyecto')
      return
    }

    let estiloDefinitivo = estiloSeleccionado
    if (modoSeleccionado === 'propio') {
      estiloDefinitivo = estiloSeleccionado || (estilosPropios.length > 0 ? estilosPropios[0].id : 'propio')
    }

    setCargando(true)
    setError(null)
    setPaso(3)

    try {
      const datos = {
        nombre: form.nombre.trim(),
        modo_creacion: modoSeleccionado || 'propio',
        formato_lectura: form.formato_lectura || 'manga',
        estilo_visual: estiloDefinitivo,
        estilo_legendario: modoSeleccionado === 'legendario' ? estiloDefinitivo : (modoSeleccionado === 'aleatorio' ? `aleatorio_${estiloDefinitivo}` : null),
      }
      const res = await projectsAPI.crear(datos)
      const nuevoProyecto = res?.data
      if (nuevoProyecto && nuevoProyecto.id) {
        setProyectoActivo(nuevoProyecto)
        navigate(`/project/${nuevoProyecto.id}`)
      } else {
        navigate('/dashboard')
      }
    } catch (err) {
      console.error('Error al crear proyecto:', err?.response?.data || err)
      const msg = err.response?.data?.detail || (typeof err.response?.data === 'string' ? err.response?.data : 'Error al crear el proyecto')
      setError(typeof msg === 'object' ? JSON.stringify(msg) : msg)
      setPaso(2)
      setCargando(false)
    }
  }

  const renderModoIconoPaso2 = () => {
    if (modoSeleccionado === 'legendario') return <MangaIcon name="modo_legendario" size={28} />
    if (modoSeleccionado === 'aleatorio') return <MangaIcon name="modo_aleatorio" size={28} />
    return <MangaIcon name="creacion_propia" size={28} />
  }

  const inputTokenStyle = {
    backgroundColor: 'var(--mep-bg)',
    borderColor: 'var(--mep-border)',
    color: 'var(--mep-text)',
  }

  const primaryBtnStyle = {
    backgroundColor: 'var(--mep-accent)',
    color: 'var(--mep-accent-text)',
  }

  return (
    <div
      className="min-h-[100dvh] bg-transparent flex flex-col transition-colors duration-300 relative z-10 overflow-x-clip"
      style={{ color: 'var(--mep-text)' }}
    >
      {/* Header */}
      <nav
        className="border-b px-6 py-3 flex items-center justify-between sticky top-0 z-40 backdrop-blur-md transition-colors duration-300"
        style={{
          backgroundColor: 'color-mix(in srgb, var(--mep-surface) 90%, transparent)',
          borderColor: 'var(--mep-border)',
        }}
      >
        <div className="flex items-center gap-4">
          <Link to="/" className="flex items-center gap-2 group cursor-pointer mr-2 select-none" title="MEP — Manga Editor Pro">
            <h1 className="font-manga text-2xl group-hover:scale-105 transition-transform" style={{ color: 'var(--mep-accent)' }}>
              MEP
            </h1>
          </Link>
          <button
            onClick={() => paso > 1 ? setPaso(p => p - 1) : navigate('/dashboard')}
            className="hover:opacity-100 opacity-80 transition-opacity font-titulo text-sm flex items-center gap-1.5 cursor-pointer"
            style={{ color: 'var(--mep-text-muted)' }}
          >
            <ArrowLeft className="w-4 h-4" />
            <span>{t('newProject.back') || 'Volver'}</span>
          </button>
          <h2 className="font-titulo text-lg font-semibold hidden sm:inline" style={{ color: 'var(--mep-text)' }}>
            {t('newProject.title') || 'Nuevo Proyecto'}
          </h2>
        </div>
        <div className="flex items-center gap-2.5 sm:gap-3">
          <AiEngineToggle />
          <ThemeToggle />
          <LanguageSelector />
        </div>
      </nav>

      <main className={`flex-1 min-h-[calc(100vh-64px)] flex items-center justify-center relative z-10 ${
        paso === 2 && modoSeleccionado === 'legendario' ? 'p-3 sm:p-4' : 'p-4 sm:p-5'
      }`}>
        <div className={`transition-all duration-300 ${
          paso === 2
            ? modoSeleccionado === 'legendario'
              ? 'w-[96%] max-w-[1480px]'
              : modoSeleccionado === 'aleatorio'
                ? 'w-full max-w-2xl'
                : 'w-full max-w-5xl'
            : 'w-full max-w-3xl'
        }`}>

          {/* ── PASO 1: Selección de modo ── */}
          {paso === 1 && (
            <div className="animate-in fade-in zoom-in-95 duration-200">
              <div className="mep-card relative z-10 max-w-lg mx-auto my-4 px-6 py-3.5 text-center shadow-lg mb-8">
                <h2 className="font-titulo text-2xl font-black leading-tight" style={{ color: 'var(--mep-text)' }}>
                  {t('newProject.howToCreate') || '¿Cómo deseas crear tu manga?'}
                </h2>
                <p className="font-titulo text-xs sm:text-sm font-medium mt-1" style={{ color: 'var(--mep-text-muted)' }}>
                  {t('newProject.subtitle') || 'Elige la filosofía artística que definirá tu proyecto'}
                </p>
              </div>

              <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
                {MODOS.map(modo => (
                  <button
                    key={modo.id}
                    type="button"
                    onClick={() => handleSeleccionarModo(modo.id)}
                    className="mep-card text-left p-6 transition-all duration-300 group cursor-pointer flex flex-col justify-between min-h-[220px] shadow-lg hover:-translate-y-0.5 hover:shadow-xl"
                  >
                    <div>
                      <div
                        className="w-14 h-14 p-2 rounded-xl flex items-center justify-center mb-4 border"
                        style={{
                          backgroundColor: 'color-mix(in srgb, var(--mep-accent) 12%, var(--mep-bg))',
                          borderColor: 'color-mix(in srgb, var(--mep-accent) 30%, transparent)',
                        }}
                      >
                        <MangaIcon name={modo.iconName} size={36} />
                      </div>
                      <h3 className="font-titulo text-xl font-bold mb-2 transition-colors" style={{ color: 'var(--mep-text)' }}>
                        {modo.titulo}
                      </h3>
                      <p className="text-sm leading-relaxed font-titulo" style={{ color: 'var(--mep-text-muted)' }}>
                        {modo.descripcion}
                      </p>
                    </div>
                  </button>
                ))}
              </div>
            </div>
          )}

          {/* ── PASO 2: Detalles del proyecto ── */}
          {paso === 2 && (
            <div
              className={`mep-card shadow-2xl backdrop-blur-md animate-in fade-in zoom-in-95 duration-200 ${
                modoSeleccionado === 'legendario' ? 'p-4 sm:p-5' : 'p-6 sm:p-8'
              }`}
              style={{
                backgroundColor: 'color-mix(in srgb, var(--mep-surface) 96%, transparent)',
              }}
            >
              <div className={`flex items-center ${modoSeleccionado === 'legendario' ? 'gap-3 mb-3' : 'gap-3.5 mb-6'}`}>
                <div
                  className={`${modoSeleccionado === 'legendario' ? 'p-2' : 'p-2.5'} rounded-xl border`}
                  style={{
                    backgroundColor: 'var(--mep-bg)',
                    borderColor: 'var(--mep-border)',
                  }}
                >
                  {renderModoIconoPaso2()}
                </div>
                <div>
                  <h2
                    className={`font-titulo font-bold leading-tight ${modoSeleccionado === 'legendario' ? 'text-xl' : 'text-2xl'}`}
                    style={{ color: 'var(--mep-text)' }}
                  >
                    {MODOS.find(m => m.id === modoSeleccionado)?.titulo}
                  </h2>
                  <p
                    className={`font-titulo ${modoSeleccionado === 'legendario' ? 'text-xs' : 'text-sm'}`}
                    style={{ color: 'var(--mep-text-muted)' }}
                  >
                    {t('newProject.configTitle') || 'Configuración inicial de la obra'}
                  </p>
                </div>
              </div>

              {error && (
                <div className={`bg-rdc-error/20 border border-rdc-error text-rdc-error rounded-xl font-titulo flex items-center gap-2 ${
                  modoSeleccionado === 'legendario' ? 'p-2.5 mb-3 text-xs' : 'p-3.5 mb-5 text-sm'
                }`}>
                  <AlertTriangle className="w-4 h-4 flex-shrink-0" />
                  <span>{error}</span>
                </div>
              )}

              {modoSeleccionado === 'legendario' ? (
                /* ── VISTA PANORÁMICA SIN SCROLL VERTICAL (MODO LEGENDARIO) ── */
                <div>
                  {/* Fila superior compacta única: Nombre + Formato de lectura + Filtros de escuela */}
                  <div className="grid grid-cols-1 lg:grid-cols-12 gap-3 items-end mb-3">
                    {/* Nombre del proyecto */}
                    <div className="lg:col-span-4">
                      <label className="block text-xs mb-1.5 font-titulo font-semibold" style={{ color: 'var(--mep-text-muted)' }}>
                        {t('newProject.projectName') || 'Nombre de la obra'}
                      </label>
                      <input
                        type="text"
                        value={form.nombre}
                        onChange={e => setForm(p => ({ ...p, nombre: e.target.value }))}
                        placeholder={t('newProject.projectNamePlaceholder') || 'Ej: El Guardián del Cosmos'}
                        style={inputTokenStyle}
                        className="w-full border rounded-xl px-3.5 py-2 text-sm focus:outline-none transition-colors duration-200 font-titulo"
                      />
                    </div>

                    {/* Formato de lectura compacto */}
                    <div className="lg:col-span-3">
                      <label className="block text-xs mb-1.5 font-titulo font-semibold" style={{ color: 'var(--mep-text-muted)' }}>
                        {t('newProject.readingFormat') || 'Formato de lectura'}
                      </label>
                      <ReadingFormatSelector
                        value={form.formato_lectura}
                        onChange={(fmtId) => setForm(p => ({ ...p, formato_lectura: fmtId }))}
                        compact={true}
                      />
                    </div>

                    {/* Filtros de escuela */}
                    <div className="lg:col-span-5">
                      <label className="block text-xs mb-1.5 font-titulo font-semibold" style={{ color: 'var(--mep-text-muted)' }}>
                        {t('newProject.legendaryStyle') || 'Estilo artístico maestro'}
                      </label>
                      <div className="flex flex-wrap gap-1.5">
                        {filtrosEscuelasLegendarias.map((f) => {
                          const activo = filtroEscuelaLegendario === f.id
                          return (
                            <button
                              key={f.id}
                              type="button"
                              onClick={() => setFiltroEscuelaLegendario(f.id)}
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
                                      color: 'var(--mep-text-muted)',
                                    }
                              }
                              className="px-2.5 py-2 rounded-xl text-xs font-titulo font-bold transition-all cursor-pointer border hover:brightness-95"
                            >
                              {f.label}
                            </button>
                          )
                        })}
                      </div>
                    </div>
                  </div>

                  {/* Rejilla panorámica 5×5 sin scroll vertical */}
                  <StyleSelectorGrid
                    estiloSeleccionado={estiloSeleccionado}
                    onSeleccionar={(styleId) => {
                      setEstiloSeleccionado(styleId)
                      setError(null)
                    }}
                    compact={true}
                    ocultarFiltros={true}
                    filtroEscuelaExterno={filtroEscuelaLegendario}
                    onFiltroEscuelaChange={setFiltroEscuelaLegendario}
                  />

                  {/* Barra inferior compacta: indicador de estilo seleccionado + botón Crear Proyecto */}
                  <div
                    className="mt-3 pt-3 border-t flex flex-wrap items-center justify-between gap-3"
                    style={{ borderColor: 'var(--mep-border)' }}
                  >
                    <div className="flex items-center gap-2.5 min-w-0">
                      {estiloLegendarioActivoObj ? (
                        <>
                          <div
                            className="w-10 h-10 rounded-lg flex items-center justify-center shrink-0 border p-1"
                            style={{
                              backgroundColor: 'color-mix(in srgb, var(--mep-accent) 12%, var(--mep-bg))',
                              borderColor: 'color-mix(in srgb, var(--mep-accent) 40%, transparent)',
                            }}
                          >
                            <img
                              src={estiloLegendarioActivoObj.icon}
                              alt={t(`legendaryStyles.${estiloLegendarioActivoObj.id}.name`, { defaultValue: estiloLegendarioActivoObj.name })}
                              className="w-8 h-8 object-contain shrink-0 drop-shadow-xs"
                              onError={(e) => {
                                e.target.onerror = null
                                e.target.src = '/assets/legendary_styles/shonen_legendario.png'
                              }}
                            />
                          </div>
                          <div className="min-w-0">
                            <p className="font-titulo font-bold text-sm leading-tight truncate" style={{ color: 'var(--mep-text)' }}>
                              {t(`legendaryStyles.${estiloLegendarioActivoObj.id}.name`, { defaultValue: estiloLegendarioActivoObj.name })}
                            </p>
                            <p className="font-titulo text-[11px] truncate" style={{ color: 'var(--mep-text-muted)' }}>
                              {t(`legendaryStyles.${estiloLegendarioActivoObj.id}.subtitle`, { defaultValue: estiloLegendarioActivoObj.subtitle })}
                            </p>
                          </div>
                        </>
                      ) : (
                        <p className="font-titulo text-xs" style={{ color: 'var(--mep-text-muted)' }}>
                          {t('newProject.selectStyleHint') || 'Haz clic en un estilo para seleccionarlo'}
                        </p>
                      )}
                    </div>

                    <button
                      onClick={handleCrear}
                      disabled={cargando}
                      style={primaryBtnStyle}
                      className="px-7 py-2.5 rounded-xl font-titulo font-semibold text-sm transition-all duration-200 disabled:opacity-45 disabled:cursor-not-allowed disabled:hover:scale-100 tracking-wide shadow-lg cursor-pointer hover:brightness-105 hover:scale-[1.01] flex items-center justify-center gap-2 shrink-0"
                    >
                      <Sparkles className="w-4 h-4" />
                      <span>{t('newProject.createBtn') || 'Crear Proyecto'}</span>
                    </button>
                  </div>
                </div>
              ) : (
                <div className="space-y-5">
                  {/* Nombre del proyecto */}
                  <div>
                    <label className="block text-sm mb-2 font-titulo font-semibold" style={{ color: 'var(--mep-text-muted)' }}>
                      {t('newProject.projectName') || 'Nombre de la obra'}
                    </label>
                    <input
                      type="text"
                      value={form.nombre}
                      onChange={e => setForm(p => ({ ...p, nombre: e.target.value }))}
                      placeholder={t('newProject.projectNamePlaceholder') || 'Ej: El Guardián del Cosmos'}
                      style={inputTokenStyle}
                      className="w-full border rounded-xl px-4 py-3 text-sm focus:outline-none transition-colors duration-200 font-titulo"
                    />
                  </div>

                  {/* Formato de lectura */}
                  <div>
                    <label className="block text-sm mb-3 font-titulo font-semibold" style={{ color: 'var(--mep-text-muted)' }}>
                      {t('newProject.readingFormat') || 'Formato de lectura'}
                    </label>
                    <ReadingFormatSelector
                      value={form.formato_lectura}
                      onChange={(fmtId) => setForm(p => ({ ...p, formato_lectura: fmtId }))}
                    />
                  </div>

                  {/* ── MODO 2: ALEATORIO ── */}
                  {modoSeleccionado === 'aleatorio' && (
                    <RandomStyleRoulette
                      estiloSeleccionado={estiloSeleccionado}
                      onEstiloSorteado={(styleId) => {
                        setEstiloSeleccionado(styleId)
                        if (styleId) setError(null)
                      }}
                      onGirandoChange={setSorteandoAleatorio}
                    />
                  )}

                  {/* ── MODO 3: PROPIO (100% traducido + tokens --mep-*) ── */}
                  {modoSeleccionado === 'propio' && (
                    <div className="space-y-4">
                      {/* A. Tus Estilos Propios Guardados */}
                      <div className="space-y-2.5">
                        <div className="flex items-center justify-between">
                          <label className="block text-sm font-titulo font-semibold flex items-center gap-2" style={{ color: 'var(--mep-text-muted)' }}>
                            <Sparkles className="w-4 h-4" style={{ color: 'var(--mep-accent)' }} />
                            <span>{t('newProject.customStyle.savedTitle') || 'Tus Estilos Propios Guardados'}</span>
                          </label>
                          <span className="text-xs font-mono font-bold" style={{ color: 'var(--mep-accent)' }}>
                            {estilosPropios.length}{' '}
                            {estilosPropios.length === 1
                              ? (t('newProject.customStyle.availableSingular') || 'disponible')
                              : (t('newProject.customStyle.availablePlural') || 'disponibles')}
                          </span>
                        </div>

                        {cargandoEstilosPropios ? (
                          <div className="p-6 text-center text-xs flex items-center justify-center gap-2" style={{ color: 'var(--mep-text-muted)' }}>
                            <Loader2 className="w-4 h-4 animate-spin" style={{ color: 'var(--mep-accent)' }} />
                            <span>{t('newProject.customStyle.loading') || 'Cargando tus estilos propios...'}</span>
                          </div>
                        ) : estilosPropios.length > 0 ? (
                          <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-3 gap-3">
                            {estilosPropios.map((estilo) => {
                              const seleccionado = estiloSeleccionado === estilo.id
                              return (
                                <button
                                  key={estilo.id}
                                  type="button"
                                  onClick={() => setEstiloSeleccionado(estilo.id)}
                                  style={{
                                    backgroundColor: seleccionado
                                      ? 'color-mix(in srgb, var(--mep-accent) 13%, var(--mep-surface))'
                                      : 'var(--mep-surface)',
                                    borderColor: seleccionado ? 'var(--mep-accent)' : 'var(--mep-border)',
                                    borderWidth: 'var(--mep-border-width, 1px)',
                                    borderStyle: 'solid',
                                    boxShadow: seleccionado
                                      ? '0 0 0 2px color-mix(in srgb, var(--mep-accent) 30%, transparent)'
                                      : undefined,
                                  }}
                                  className={`rounded-2xl p-3.5 text-left transition-all cursor-pointer flex flex-col justify-between select-none relative ${
                                    seleccionado ? 'scale-[1.01] shadow-sm' : 'hover:brightness-95'
                                  }`}
                                >
                                  <div className="space-y-2 w-full">
                                    <div className="flex items-center justify-between gap-1">
                                      <h4 className="font-titulo font-black text-sm truncate" style={{ color: 'var(--mep-text)' }}>
                                        {estilo.nombre}
                                      </h4>
                                      <span
                                        className="text-[9px] font-mono font-bold px-2 py-0.5 rounded-full border shrink-0"
                                        style={{
                                          backgroundColor: 'color-mix(in srgb, var(--mep-accent) 14%, var(--mep-bg))',
                                          borderColor: 'color-mix(in srgb, var(--mep-accent) 40%, transparent)',
                                          color: 'var(--mep-accent)',
                                        }}
                                      >
                                        {estilo.has_lora ? 'LoRA + IP-Adapter' : 'IP-Adapter'}
                                      </span>
                                    </div>

                                    {/* Previews de referencias de estilo */}
                                    <div className="grid grid-cols-2 gap-1.5 h-24 rounded-xl overflow-hidden bg-slate-950 p-1">
                                      {(estilo.preview_refs && estilo.preview_refs.length > 0) ? (
                                        estilo.preview_refs.slice(0, 2).map((refUrl, i) => (
                                          <img
                                            key={i}
                                            src={refUrl}
                                            alt="Preview"
                                            className="w-full h-full object-cover rounded-lg"
                                            onError={(e) => { e.target.style.display = 'none' }}
                                          />
                                        ))
                                      ) : (
                                        <div className="col-span-2 flex items-center justify-center text-slate-400 text-[10px]">
                                          <ImageIcon className="w-5 h-5 opacity-40 mr-1" />
                                          {t('newProject.customStyle.noPreview') || 'Sin previsualización'}
                                        </div>
                                      )}
                                    </div>

                                    <div className="flex items-center justify-between text-[11px] font-titulo pt-1" style={{ color: 'var(--mep-text-muted)' }}>
                                      <span>
                                        {t('newProject.customStyle.datasetImages', { count: estilo.num_dataset_images }) || `${estilo.num_dataset_images} imágenes en dataset`}
                                      </span>
                                      {seleccionado && (
                                        <span className="flex items-center gap-1 font-bold" style={{ color: 'var(--mep-accent)' }}>
                                          <CheckCircle2 className="w-3.5 h-3.5" />
                                          {t('newProject.customStyle.activeBadge') || 'Activo'}
                                        </span>
                                      )}
                                    </div>
                                  </div>
                                </button>
                              )
                            })}
                          </div>
                        ) : (
                          <div
                            className="p-4 rounded-xl border border-dashed text-center text-xs font-titulo"
                            style={{
                              borderColor: 'var(--mep-border)',
                              color: 'var(--mep-text-muted)',
                              backgroundColor: 'var(--mep-bg)',
                            }}
                          >
                            {t('newProject.customStyle.emptyState') || 'Aún no tienes estilos propios registrados. Crea el primero a continuación.'}
                          </div>
                        )}
                      </div>

                      {/* B. Crear Nuevo Estilo / Dataset LoRA (Acordeón) */}
                      <div className="mep-card overflow-hidden shadow-sm">
                        <button
                          type="button"
                          onClick={() => setMostrarCreadorPropio(prev => !prev)}
                          className="w-full p-4 flex items-center justify-between transition-colors text-left cursor-pointer hover:brightness-95"
                          style={{ backgroundColor: 'var(--mep-bg)' }}
                        >
                          <div className="flex items-center gap-2.5">
                            <Upload className="w-4 h-4 flex-shrink-0" style={{ color: 'var(--mep-accent)' }} />
                            <div>
                              <span className="font-titulo text-sm font-black block" style={{ color: 'var(--mep-text)' }}>
                                {t('newProject.customStyle.createNewTitle') || 'Crear Nuevo Estilo Propio / Dataset LoRA'}
                              </span>
                              <p className="text-[11px] font-titulo" style={{ color: 'var(--mep-text-muted)' }}>
                                {t('newProject.customStyle.createNewSubtitle') || 'Entrena un LoRA personalizado con 20+ imágenes para clonar tu trazo al 100%'}
                              </p>
                            </div>
                          </div>
                          <div className="flex items-center gap-2" style={{ color: 'var(--mep-text-muted)' }}>
                            {mostrarCreadorPropio ? (
                              <ChevronUp className="w-5 h-5" />
                            ) : (
                              <ChevronDown className="w-5 h-5" />
                            )}
                          </div>
                        </button>

                        {mostrarCreadorPropio && (
                          <div
                            className="p-5 space-y-4 border-t animate-in fade-in duration-150"
                            style={{
                              borderColor: 'var(--mep-border)',
                              backgroundColor: 'var(--mep-surface)',
                            }}
                          >
                            {/* Guía paso a paso integrada */}
                            <div
                              className="rounded-xl p-3.5 space-y-2 text-xs font-titulo border"
                              style={{
                                backgroundColor: 'color-mix(in srgb, var(--mep-accent) 9%, var(--mep-bg))',
                                borderColor: 'color-mix(in srgb, var(--mep-accent) 28%, transparent)',
                                color: 'var(--mep-text)',
                              }}
                            >
                              <div className="flex items-center gap-2 font-bold" style={{ color: 'var(--mep-accent)' }}>
                                <Info className="w-4 h-4 flex-shrink-0" />
                                <span>{t('newProject.customStyle.guideTitle') || 'Guía de Calidad para Entrenamiento LoRA & IP-Adapter'}</span>
                              </div>
                              <ul className="list-disc list-inside space-y-1 text-[11px] leading-relaxed pl-1" style={{ color: 'var(--mep-text-muted)' }}>
                                <li>
                                  <strong style={{ color: 'var(--mep-text)' }}>{t('newProject.customStyle.guideBullet1Label') || 'Cantidad recomendada:'}</strong>{' '}
                                  {t('newProject.customStyle.guideBullet1Text') || 'Sube entre 20 y 30 imágenes de alta resolución (PNG o JPEG).'}
                                </li>
                                <li>
                                  <strong style={{ color: 'var(--mep-text)' }}>{t('newProject.customStyle.guideBullet2Label') || 'Limpieza absoluta:'}</strong>{' '}
                                  {t('newProject.customStyle.guideBullet2Text') || 'Sin marcas de agua, firmas, texto, bocadillos ni viñetas cortadas.'}
                                </li>
                                <li>
                                  <strong style={{ color: 'var(--mep-text)' }}>{t('newProject.customStyle.guideBullet3Label') || 'Variedad de encuadres:'}</strong>{' '}
                                  {t('newProject.customStyle.guideBullet3Text') || '40% primeros planos de rostro, 30% planos medios/cuerpo entero, 30% fondos o entornos.'}
                                </li>
                                <li>
                                  <strong style={{ color: 'var(--mep-text)' }}>{t('newProject.customStyle.guideBullet4Label') || 'Coherencia estilística:'}</strong>{' '}
                                  {t('newProject.customStyle.guideBullet4Text') || 'Mantén la misma paleta cromática, entintado y estética visual para máxima fidelidad.'}
                                </li>
                              </ul>
                            </div>

                            {/* Formulario */}
                            <div className="space-y-3">
                              <div>
                                <label className="block text-xs font-bold font-titulo mb-1" style={{ color: 'var(--mep-text)' }}>
                                  {t('newProject.customStyle.styleNameLabel') || 'Nombre del Estilo Propio'}
                                </label>
                                <input
                                  type="text"
                                  value={nuevoEstiloNombre}
                                  onChange={e => setNuevoEstiloNombre(e.target.value)}
                                  placeholder={t('newProject.customStyle.styleNamePlaceholder') || 'Ej: Fantasía Oscura Propia'}
                                  style={inputTokenStyle}
                                  className="w-full text-xs font-titulo p-2.5 rounded-xl border focus:outline-none"
                                />
                              </div>

                              <div>
                                <div className="flex items-center justify-between mb-1">
                                  <label className="block text-xs font-bold font-titulo" style={{ color: 'var(--mep-text)' }}>
                                    {t('newProject.customStyle.datasetLabel') || 'Imágenes de Referencia (Dataset)'}
                                  </label>
                                  <span
                                    className="text-[11px] font-mono font-bold"
                                    style={{ color: archivosDataset.length >= 20 ? 'var(--mep-accent)' : 'var(--mep-text-muted)' }}
                                  >
                                    {archivosDataset.length} / 20 {t('newProject.customStyle.recommendedImages') || 'imágenes recomendadas'}
                                  </span>
                                </div>

                                <div
                                  onDragOver={(e) => { e.preventDefault(); e.stopPropagation(); }}
                                  onDrop={(e) => {
                                    e.preventDefault(); e.stopPropagation();
                                    if (e.dataTransfer.files && e.dataTransfer.files.length > 0) {
                                      const nuevos = Array.from(e.dataTransfer.files).filter(f => f.type.startsWith('image/'))
                                      setArchivosDataset(prev => [...prev, ...nuevos])
                                    }
                                  }}
                                  style={{
                                    backgroundColor: 'var(--mep-bg)',
                                    borderColor: 'var(--mep-border)',
                                  }}
                                  className="border-2 border-dashed rounded-xl p-6 text-center hover:brightness-95 transition-all cursor-pointer"
                                  onClick={() => document.getElementById('input-dataset-images')?.click()}
                                >
                                  <Upload className="w-8 h-8 mx-auto mb-2 opacity-75" style={{ color: 'var(--mep-accent)' }} />
                                  <p className="font-titulo text-xs font-bold" style={{ color: 'var(--mep-text)' }}>
                                    {t('newProject.customStyle.dropzoneTitle') || 'Arrastra aquí tus ilustraciones o haz clic para seleccionar'}
                                  </p>
                                  <p className="text-[10px] font-titulo mt-0.5" style={{ color: 'var(--mep-text-muted)' }}>
                                    {t('newProject.customStyle.dropzoneSubtitle') || 'Archivos PNG, JPG o WEBP (puedes seleccionar múltiples a la vez)'}
                                  </p>
                                  <input
                                    id="input-dataset-images"
                                    type="file"
                                    multiple
                                    accept="image/*"
                                    className="hidden"
                                    onChange={(e) => {
                                      if (e.target.files && e.target.files.length > 0) {
                                        const nuevos = Array.from(e.target.files)
                                        setArchivosDataset(prev => [...prev, ...nuevos])
                                      }
                                    }}
                                  />
                                </div>

                                {archivosDataset.length > 0 && (
                                  <div className="mt-2 flex items-center justify-between text-xs font-titulo" style={{ color: 'var(--mep-text-muted)' }}>
                                    <span>
                                      {t('newProject.customStyle.filesReady', { count: archivosDataset.length }) || `${archivosDataset.length} archivos preparados`}
                                    </span>
                                    <button
                                      type="button"
                                      onClick={(e) => { e.stopPropagation(); setArchivosDataset([]) }}
                                      className="text-red-500 hover:text-red-600 text-[11px] font-bold cursor-pointer"
                                    >
                                      {t('newProject.customStyle.clearFiles') || 'Limpiar archivos'}
                                    </button>
                                  </div>
                                )}
                              </div>

                              {mensajeExitoEstilo && (
                                <div className="p-2.5 rounded-xl bg-emerald-500/15 border border-emerald-500/40 text-emerald-700 dark:text-emerald-300 text-xs font-titulo flex items-center gap-2">
                                  <CheckCircle2 className="w-4 h-4 flex-shrink-0" />
                                  <span>{mensajeExitoEstilo}</span>
                                </div>
                              )}

                              <button
                                type="button"
                                onClick={handleGuardarNuevoEstilo}
                                disabled={guardandoEstiloPropio || archivosDataset.length < 2 || !nuevoEstiloNombre.trim()}
                                style={primaryBtnStyle}
                                className="w-full py-2.5 rounded-xl font-titulo font-bold text-xs disabled:opacity-40 transition-all shadow-md hover:brightness-105 flex items-center justify-center gap-2 cursor-pointer"
                              >
                                {guardandoEstiloPropio ? (
                                  <>
                                    <Loader2 className="w-4 h-4 animate-spin" />
                                    <span>{t('newProject.customStyle.savingBtn') || 'Guardando y procesando dataset...'}</span>
                                  </>
                                ) : (
                                  <>
                                    <Sparkles className="w-4 h-4" />
                                    <span>
                                      {t('newProject.customStyle.saveBtn') || 'Guardar Estilo Propio'} ({archivosDataset.length})
                                    </span>
                                  </>
                                )}
                              </button>
                            </div>
                          </div>
                        )}
                      </div>
                    </div>
                  )}

                  {/* Botón crear */}
                  <button
                    onClick={handleCrear}
                    disabled={cargando || (modoSeleccionado === 'aleatorio' && (!estiloSeleccionado || sorteandoAleatorio))}
                    style={primaryBtnStyle}
                    className="w-full font-titulo font-semibold text-base py-3.5 rounded-xl transition-all duration-200 disabled:opacity-45 disabled:cursor-not-allowed disabled:hover:scale-100 mt-4 tracking-wide shadow-lg cursor-pointer hover:brightness-105 hover:scale-[1.01] flex items-center justify-center gap-2"
                  >
                    <Sparkles className="w-4 h-4" />
                    <span>{t('newProject.createBtn') || 'Crear Proyecto'}</span>
                  </button>
                </div>
              )}
            </div>
          )}

          {/* ── PASO 3: Creando... ── */}
          {paso === 3 && (
            <div
              className="mep-card text-center py-16 p-8 backdrop-blur-md shadow-2xl animate-in fade-in duration-300"
              style={{
                backgroundColor: 'color-mix(in srgb, var(--mep-surface) 95%, transparent)',
              }}
            >
              <div
                className="w-16 h-16 rounded-2xl border flex items-center justify-center mx-auto mb-5 animate-pulse"
                style={{
                  backgroundColor: 'color-mix(in srgb, var(--mep-accent) 14%, var(--mep-bg))',
                  borderColor: 'color-mix(in srgb, var(--mep-accent) 40%, transparent)',
                  color: 'var(--mep-accent)',
                }}
              >
                <Sparkles className="w-8 h-8 animate-spin" />
              </div>
              <h2 className="font-titulo text-2xl font-bold mb-2" style={{ color: 'var(--mep-text)' }}>
                {t('newProject.creatingTitle') || 'Preparando tu Workspace...'}
              </h2>
              <p className="font-titulo text-sm" style={{ color: 'var(--mep-text-muted)' }}>
                {t('newProject.creatingDesc') || 'Configurando lienzo, guiones y firma de IA...'}
              </p>
            </div>
          )}

        </div>
      </main>
    </div>
  )
}

export default function NewProject() {
  return (
    <ErrorBoundary>
      <NewProjectContent />
    </ErrorBoundary>
  )
}
