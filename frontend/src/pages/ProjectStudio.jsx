// ProjectStudio.jsx
// Workspace principal del proyecto en MEP — Manga Editor Pro con Lucide React.

import { useEffect, useState, useMemo } from 'react'
import { useParams, useNavigate, useSearchParams, Link } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import {
  Sparkles,
  CheckCircle2,
  AlertCircle,
  AlertTriangle,
  ArrowLeft,
  BookImage,
  Pencil,
  Check,
  X
} from 'lucide-react'
import useProjectStore from '../store/projectStore'
import useAuthStore from '../store/authStore'
import useAiStore from '../store/aiStore'
import { generateAPI, chaptersAPI, projectsAPI } from '../services/api'
import ScriptGenerator from '../components/ScriptGenerator'
import FirmaVisual from '../components/FirmaVisual'
import PortadaStudio from '../components/PortadaStudio'
import Modal from '../components/UI/Modal'
import Spinner from '../components/UI/Spinner'
import ErrorBoundary from '../components/UI/ErrorBoundary'
import StyleWizard from '../components/StyleWizard'
import Personajes from '../components/Personajes'
import PanelArtStudio from '../components/PanelArtStudio'
import ExportPanel from '../components/Export/ExportPanel'
import AiEngineToggle from '../components/common/AiEngineToggle'
import AiEngineFallbackBanner from '../components/common/AiEngineFallbackBanner'
import ComicReaderModal from '../components/Reader/ComicReaderModal'
import BackupModal from '../components/Backup/BackupModal'
import AuthorAnalyticsPanel from '../components/Analytics/AuthorAnalyticsPanel'
import PublishModal from '../components/Publishing/PublishModal'
import ThemeBackgroundAnimation from '../components/common/ThemeBackgroundAnimation'
import UserAvatar from '../components/common/UserAvatar'
import MangaIcon from '../components/common/MangaIcon'
import { ENABLE_SOCIAL_FEATURES } from '../config/features'
import { LEGENDARY_STYLES } from '../data/stylePresets'

function ProjectStudioContent() {
  const { id } = useParams()
  const navigate = useNavigate()
  const [searchParams] = useSearchParams()
  const { t } = useTranslation()
  const { usuario } = useAuthStore()
  const { aiMode, providerMode } = useAiStore()
  const esLocalAI = providerMode === 'local' || aiMode === 'local'
  const { proyectoActivo, cargarProyecto, cargandoProyecto, resetearEstadoProyecto, renombrarProyecto } = useProjectStore()

  const tabInicial = searchParams.get('tab')
  const [seccionActiva, setSeccionActiva] = useState(tabInicial || 'firma-visual')

  useEffect(() => {
    const tabParam = searchParams.get('tab')
    if (tabParam) {
      setSeccionActiva(tabParam)
    }
  }, [searchParams])
  const [modalGemini, setModalGemini] = useState(false)
  const [estadoGemini, setEstadoGemini] = useState(null)
  const [lectorAbierto, setLectorAbierto] = useState(false)
  const [backupModalAbierto, setBackupModalAbierto] = useState(false)
  const [publishModalAbierto, setPublishModalAbierto] = useState(false)
  const [capitulosProyecto, setCapitulosProyecto] = useState([])
  const [nombreEstiloOficial, setNombreEstiloOficial] = useState(null)
  const [cargandoInicial, setCargandoInicial] = useState(true)
  const [errorCarga, setErrorCarga] = useState(null)
  const [editandoTitulo, setEditandoTitulo] = useState(false)
  const [tituloBorrador, setTituloBorrador] = useState('')
  const [guardandoTitulo, setGuardandoTitulo] = useState(false)
  const [errorTitulo, setErrorTitulo] = useState(null)

  const iniciarEdicionTitulo = () => {
    const actual = String(proyectoActivo?.nombre || '').trim()
    setTituloBorrador(actual)
    setErrorTitulo(null)
    setEditandoTitulo(true)
  }

  const cancelarEdicionTitulo = () => {
    setEditandoTitulo(false)
    setTituloBorrador('')
    setErrorTitulo(null)
  }

  const guardarTituloProyecto = async () => {
    const limpio = String(tituloBorrador || '').trim()
    if (!limpio) {
      setErrorTitulo('El título no puede estar vacío.')
      return
    }
    if (limpio.length > 120) {
      setErrorTitulo('Máximo 120 caracteres.')
      return
    }
    if (limpio === String(proyectoActivo?.nombre || '').trim()) {
      setEditandoTitulo(false)
      setErrorTitulo(null)
      return
    }
    setGuardandoTitulo(true)
    setErrorTitulo(null)
    const res = await renombrarProyecto(proyectoActivo?.id || id, limpio)
    setGuardandoTitulo(false)
    if (res?.exito) {
      setEditandoTitulo(false)
    } else {
      setErrorTitulo(res?.error || t('dashboard.card.renameError'))
    }
  }

  // Resolver nombre oficial del estilo desde el registro (ej. raices_de_ceniza -> "Raíces de Ceniza")
  useEffect(() => {
    const rawId = proyectoActivo?.estilo_visual || proyectoActivo?.estilo_legendario
    if (!rawId) {
      setNombreEstiloOficial(null)
      return
    }
    const cleanId = String(rawId).replace(/^aleatorio_/, '').replace(/^legendario_/, '').trim()
    const presetMatch = LEGENDARY_STYLES.find(s => s.id === cleanId)
    if (presetMatch?.name) {
      setNombreEstiloOficial(presetMatch.name)
      return
    }
    if (cleanId === 'raices_de_ceniza') {
      setNombreEstiloOficial('Raíces de Ceniza')
    } else if (cleanId === 'propio') {
      setNombreEstiloOficial('Estilo Propio')
    } else {
      setNombreEstiloOficial(null)
    }

    let cancelado = false
    projectsAPI.obtenerDetalleEstilo(cleanId)
      .then((res) => {
        const oficial = res?.data?.detalles?.nombre_oficial || res?.data?.detalles?.nombre
        if (!cancelado && oficial) {
          setNombreEstiloOficial(oficial)
        }
      })
      .catch(() => {})
    return () => { cancelado = true }
  }, [proyectoActivo?.estilo_visual, proyectoActivo?.estilo_legendario])

  // Secciones del workspace ordenadas por el flujo real de producción
  const SECCIONES = useMemo(() => {
    const base = [
      { id: 'firma-visual', iconName: 'firma_visual',          label: t('sidebar.visualSignature') || t('projectStudio.visualSignature') || 'Firma Visual', proximamente: false },
      { id: 'guiones',      iconName: 'guionista_ia',          label: t('sidebar.scriptWriter') || t('projectStudio.scriptWriter') || 'Guionista IA', proximamente: false },
      { id: 'personajes',   iconName: 'personajes',            label: t('sidebar.characters') || t('projectStudio.characters') || 'Personajes', proximamente: false },
      { id: 'portada',      iconComponent: BookImage,          label: t('sidebar.cover') || 'Portada', proximamente: false },
      { id: 'vinetas',      iconName: 'imagenes_ia_generadas', label: t('sidebar.panelArtStudio') || t('projectStudio.panelGenerator') || 'Generador de Viñetas', proximamente: false },
      { id: 'editor',       iconName: 'editor_paginas',        label: t('sidebar.pageEditor') || t('projectStudio.pageEditor') || 'Editor de Páginas', proximamente: false },
      { id: 'exportar',     iconName: 'exportar',              label: t('sidebar.export') || t('projectStudio.export') || 'Exportar', proximamente: false },
    ]
    if (ENABLE_SOCIAL_FEATURES) {
      base.splice(5, 0, {
        id: 'analitica',
        iconName: 'analitica_engagement',
        label: t('sidebar.analytics') || t('analytics.title') || 'Analítica y Engagement',
        proximamente: false,
      })
    }
    return base
  }, [t])

  const cargarCapitulos = async (pId = (id ? parseInt(id, 10) : null)) => {
    if (!pId || isNaN(pId)) return
    try {
      const res = await chaptersAPI.listar(pId)
      setCapitulosProyecto(res?.data || [])
    } catch {
      // fallback silencioso
    }
  }

  // Cargar el proyecto y capítulos al montar el componente
  useEffect(() => {
    let activo = true

    const cargarTodo = async () => {
      if (!id) {
        if (activo) {
          setErrorCarga('ID de proyecto no proporcionado')
          setCargandoInicial(false)
        }
        return
      }

      const pId = parseInt(id, 10)
      if (isNaN(pId) || pId <= 0) {
        if (activo) {
          setErrorCarga('ID de proyecto inválido')
          setCargandoInicial(false)
        }
        return
      }

      // Si el proyecto activo en el store ya coincide con el ID, solo recargamos capítulos si es necesario
      if (proyectoActivo && String(proyectoActivo?.id) === String(id)) {
        setCargandoInicial(false)
        try {
          const resCaps = await chaptersAPI.listar(pId)
          if (activo) setCapitulosProyecto(resCaps?.data || [])
        } catch {}
        return
      }

      // Al cambiar de proyecto, purgar inmediatamente el estado del proyecto anterior antes del fetch
      resetearEstadoProyecto(pId)
      setCapitulosProyecto([])
      setCargandoInicial(true)
      setErrorCarga(null)
      try {
        const [proj, caps] = await Promise.all([
          cargarProyecto(pId),
          chaptersAPI.listar(pId).then(r => r?.data).catch(() => [])
        ])
        if (activo) {
          if (caps) setCapitulosProyecto(caps)
          if (!proj) {
            setErrorCarga('Proyecto no encontrado')
          }
        }
      } catch (err) {
        if (activo) {
          setErrorCarga(err.response?.data?.detail || err.message || 'Error al cargar el proyecto')
        }
      } finally {
        if (activo) setCargandoInicial(false)
      }
    }

    cargarTodo()

    return () => {
      activo = false
    }
  }, [id])

  // Sincronizar el proyecto activo solo al cambiar de sección dentro del mismo proyecto ya cargado
  useEffect(() => {
    if (!id || !proyectoActivo || String(proyectoActivo.id) !== String(id)) return
    const pId = parseInt(id, 10)
    if (!isNaN(pId) && pId > 0) {
      cargarProyecto(pId)
    }
  }, [seccionActiva])

  const verificarGemini = async () => {
    setModalGemini(true)
    setEstadoGemini(null)
    try {
      const respuesta = await generateAPI.estadoGemini()
      setEstadoGemini(respuesta?.data)
    } catch (error) {
      setEstadoGemini({ estado: 'ERROR', error: error?.message || 'Error desconocido' })
    }
  }

  if (cargandoInicial || (!proyectoActivo && (cargandoProyecto || !errorCarga))) {
    return (
      <div className="min-h-screen bg-rdc-primary flex flex-col items-center justify-center">
        <Spinner texto={t('dashboard.loading') || 'Cargando proyecto...'} size="lg" />
      </div>
    )
  }

  if (errorCarga || !proyectoActivo) {
    return (
      <div className="min-h-screen bg-rdc-primary flex items-center justify-center p-4">
        <div className="text-center bg-rdc-secondary/90 border border-rdc-border p-8 rounded-2xl shadow-xl max-w-md backdrop-blur-md">
          <div className="flex items-center justify-center gap-2 text-rdc-error text-lg mb-2 font-bold font-titulo">
            <AlertTriangle className="w-6 h-6" />
            <span>{errorCarga || 'Proyecto no encontrado'}</span>
          </div>
          <p className="text-rdc-muted text-xs mb-6 font-titulo">No se pudo cargar la información del proyecto solicitado.</p>
          <button
            onClick={() => navigate('/dashboard')}
            className="bg-rdc-accent hover:bg-rdc-accent-hover text-white font-titulo font-bold px-6 py-2.5 rounded-xl transition-all shadow-md inline-flex items-center gap-2 cursor-pointer"
          >
            <ArrowLeft className="w-4 h-4" /> {t('nav.dashboard') || 'Panel'}
          </button>
        </div>
      </div>
    )
  }

  const modoActual = proyectoActivo?.modo_creacion || 'propio'
  const nombreProyecto = proyectoActivo?.nombre || 'Proyecto sin nombre'
  const projectIdNumber = proyectoActivo?.id ? parseInt(proyectoActivo.id, 10) : (id ? parseInt(id, 10) : 0)

  const renderModoIcono = () => {
    if (modoActual === 'legendario') return <MangaIcon name="modo_legendario" size={20} />
    if (modoActual === 'aleatorio') return <MangaIcon name="modo_aleatorio" size={20} />
    return <MangaIcon name="creacion_propia" size={20} />
  }

  return (
    <div className="min-h-screen bg-rdc-primary flex flex-col justify-between transition-colors duration-300 relative">
      <ThemeBackgroundAnimation />
      <AiEngineFallbackBanner />

      {/* ── Navbar superior ── */}
      <nav className="bg-rdc-secondary/90 border-b border-rdc-border px-6 py-3
                      flex items-center justify-between flex-shrink-0 z-30 sticky top-0 backdrop-blur-md transition-colors duration-300">
        <div className="flex items-center gap-4">
          <Link to="/" className="flex items-center gap-2 group cursor-pointer select-none" title="MEP — Manga Editor Pro">
            <h1 className="font-manga text-2xl text-rdc-accent group-hover:scale-105 transition-transform">MEP</h1>
          </Link>
          <div className="h-4 w-px bg-rdc-border" />
          <button
            onClick={() => navigate('/dashboard')}
            className="text-rdc-muted hover:text-rdc-text transition-colors text-sm font-titulo cursor-pointer flex items-center gap-1.5"
          >
            <ArrowLeft className="w-4 h-4" /> {t('dashboard.projects') || 'Proyectos'}
          </button>
          <div className="h-4 w-px bg-rdc-border" />
          <div className="flex items-center gap-2.5">
            <div className="p-1.5 rounded-lg bg-rdc-card border border-rdc-border">
              {renderModoIcono()}
            </div>
            <div className="min-w-0">
              {editandoTitulo ? (
                <div className="flex flex-col gap-0.5">
                  <div className="flex items-center gap-1">
                    <input
                      type="text"
                      value={tituloBorrador}
                      onChange={(e) => {
                        setTituloBorrador(e.target.value)
                        if (errorTitulo) setErrorTitulo(null)
                      }}
                      onKeyDown={(e) => {
                        if (e.key === 'Enter') {
                          e.preventDefault()
                          guardarTituloProyecto()
                        } else if (e.key === 'Escape') {
                          e.preventDefault()
                          cancelarEdicionTitulo()
                        }
                      }}
                      maxLength={120}
                      disabled={guardandoTitulo}
                      autoFocus
                      aria-label={t('dashboard.card.editTitleAria')}
                      className="h-7 w-48 sm:w-64 px-2 rounded-lg text-sm font-titulo font-semibold bg-[var(--mep-surface)] text-[var(--mep-text)] border border-[var(--mep-accent)] focus:outline-none focus:ring-1 focus:ring-[var(--mep-accent)] transition-colors"
                    />
                    <button
                      type="button"
                      onClick={guardarTituloProyecto}
                      disabled={guardandoTitulo}
                      title={t('dashboard.card.saveTitleTooltip')}
                      className="h-7 w-7 rounded-lg bg-[var(--mep-accent)] hover:bg-[var(--mep-accent-hover)] text-[var(--mep-accent-text)] flex items-center justify-center transition-colors cursor-pointer disabled:opacity-50"
                    >
                      <Check className="w-3.5 h-3.5" />
                    </button>
                    <button
                      type="button"
                      onClick={cancelarEdicionTitulo}
                      disabled={guardandoTitulo}
                      title={t('common.cancel')}
                      className="h-7 w-7 rounded-lg bg-[var(--mep-surface-alt)] hover:bg-[var(--mep-surface)] border border-[var(--mep-border)] text-[var(--mep-text-muted)] hover:text-[var(--mep-text)] flex items-center justify-center transition-colors cursor-pointer disabled:opacity-50"
                    >
                      <X className="w-3.5 h-3.5" />
                    </button>
                  </div>
                  {errorTitulo && (
                    <span className="text-[10px] text-red-500 font-titulo leading-tight">{errorTitulo}</span>
                  )}
                </div>
              ) : (
                <div className="flex items-center gap-1.5 group/title">
                  <h2 className="font-titulo text-lg text-[var(--mep-text)] font-semibold leading-none truncate max-w-[220px] sm:max-w-[320px]" title={nombreProyecto}>
                    {nombreProyecto}
                  </h2>
                  <button
                    type="button"
                    onClick={iniciarEdicionTitulo}
                    title={t('dashboard.card.editTitleTooltip')}
                    aria-label={t('dashboard.card.editTitleTooltip')}
                    className="p-1 rounded-md text-[var(--mep-text-muted)] hover:text-[var(--mep-accent)] hover:bg-[var(--mep-surface-alt)] border border-transparent hover:border-[var(--mep-border)] transition-colors cursor-pointer"
                  >
                    <Pencil className="w-3.5 h-3.5" />
                  </button>
                </div>
              )}
              <p className="text-rdc-muted text-xs capitalize font-titulo">
                {t('dashboard.inMode', { mode: modoActual })}
                {proyectoActivo?.style_locked && ` · ${t('projectStudio.styleLocked') || 'Firma Bloqueada'}`}
              </p>
            </div>
          </div>
        </div>

        <div className="flex items-center gap-3">
          <AiEngineToggle />
          {ENABLE_SOCIAL_FEATURES && (
            <button
              onClick={() => setPublishModalAbierto(true)}
              className="bg-gradient-to-r from-purple-600 to-indigo-600 hover:from-purple-500 hover:to-indigo-500 text-white text-xs font-titulo font-semibold px-3 py-1.5 rounded-xl transition-colors flex items-center gap-1.5 shadow-xs cursor-pointer"
              title={t('publishing.title') || 'Publicación Digital y SEO Editorial'}
            >
              <MangaIcon name="formato_occidental" size={18} className="mr-1 inline-block" /> <span className="hidden md:inline">{t('publishing.title') || 'Publicar'}</span>
            </button>
          )}
          <button
            onClick={() => setLectorAbierto(true)}
            className="bg-rdc-accent hover:bg-rdc-accent-hover text-white text-xs font-titulo font-semibold px-3 py-1.5 rounded-xl transition-colors flex items-center gap-1.5 shadow-xs cursor-pointer"
            title={t('reader.openReader') || 'Leer Cómic'}
          >
            <MangaIcon name="leer_comic_visor" size={18} className="mr-1 inline-block" /> <span className="hidden sm:inline">{t('reader.readProject') || 'Leer Cómic'}</span>
          </button>
          <UserAvatar onOpenBackup={() => setBackupModalAbierto(true)} />
        </div>
      </nav>

      {/* ── Layout principal ── */}
      <div className="flex flex-1 overflow-hidden relative z-10">

        {/* ── Sidebar izquierdo ── */}
        <aside className="w-56 bg-rdc-secondary border-r border-rdc-border
                          flex flex-col flex-shrink-0 py-4 relative z-10">
          <p className="text-rdc-muted text-xs uppercase px-4 mb-3 tracking-wider font-titulo">
            {t('sidebar.tools') || t('projectStudio.tools') || 'Herramientas'}
          </p>
          <div className="space-y-1 px-2">
            {SECCIONES.map((sec) => {
              const esActiva = seccionActiva === sec.id
              return (
                <button
                  key={sec.id}
                  onClick={() => {
                    if (sec.id === 'editor') {
                      navigate(`/editor/${id}`)
                      return
                    }
                    setSeccionActiva(sec.id)
                  }}
                  disabled={sec.proximamente}
                  className={`w-full flex items-center gap-3 px-3 py-2.5 rounded-xl text-sm border
                              transition-all duration-200 text-left cursor-pointer
                              ${esActiva
                                ? 'bg-rdc-accent/12 text-rdc-accent border-rdc-accent/30 font-semibold shadow-xs'
                                : 'border-transparent text-rdc-muted hover:text-rdc-text hover:bg-rdc-card'
                              }
                              ${sec.proximamente
                                ? 'opacity-40 cursor-not-allowed'
                                : ''
                              }`}
                >
                  {sec.iconComponent ? (() => {
                    const IconComp = sec.iconComponent
                    return (
                      <IconComp
                        className={`w-6 h-6 flex-shrink-0 transition-transform duration-200 ${
                          esActiva ? 'scale-105 text-[#235948] dark:text-amber-400' : 'opacity-85 text-rdc-muted'
                        }`}
                      />
                    )
                  })() : (
                    <MangaIcon
                      name={sec.iconName}
                      size={24}
                      className={`flex-shrink-0 transition-transform duration-200 ${
                        esActiva ? 'scale-105 drop-shadow-xs' : 'opacity-85'
                      }`}
                    />
                  )}
                  <div className="min-w-0 flex-1">
                    <span className="font-titulo text-xs block truncate">{sec.label}</span>
                    {sec.proximamente && (
                      <p className="text-[10px] opacity-60">{t('sidebar.comingSoon') || 'Próximamente'}</p>
                    )}
                  </div>
                </button>
              )
            })}
          </div>

          {/* Info del proyecto en el sidebar */}
          <div className="mt-auto px-4 pt-4 border-t border-rdc-border">
            <p className="text-rdc-muted text-xs mb-2 font-titulo uppercase tracking-wider font-semibold">
              {t('sidebar.visualSignature') || t('projectStudio.visualSignature') || 'Firma Visual'}
            </p>
            {(proyectoActivo?.style_locked || proyectoActivo?.estilo_visual || proyectoActivo?.estilo_legendario) ? (
              <div className="bg-emerald-500/10 border border-emerald-500/30 rounded-xl p-3 shadow-xs">
                <div className="flex items-center gap-1.5 text-emerald-600 dark:text-emerald-400 text-xs font-titulo font-bold">
                  <CheckCircle2 className="w-3.5 h-3.5" />
                  <span>{t('sidebar.signatureCalibrated') || 'Firma Calibrada'}</span>
                </div>
                {(proyectoActivo?.estilo_visual || proyectoActivo?.estilo_legendario) && (() => {
                  const rawId = String(proyectoActivo.estilo_visual || proyectoActivo.estilo_legendario)
                  const cleanId = rawId.replace(/^aleatorio_/, '').replace(/^legendario_/, '')
                  const presetMatch = LEGENDARY_STYLES.find(s => s.id === cleanId)
                  const nombreEstiloSidebar = nombreEstiloOficial || presetMatch?.name || cleanId.replace(/_/g, ' ')
                  const usarCapitalize = !nombreEstiloOficial && !presetMatch
                  return (
                    <p
                      className={`text-emerald-700 dark:text-emerald-300 text-xs mt-1 font-titulo font-semibold truncate ${usarCapitalize ? 'capitalize' : ''}`}
                      title={nombreEstiloSidebar}
                    >
                      {nombreEstiloSidebar}
                    </p>
                  )
                })()}
              </div>
            ) : (
              <div className="bg-amber-500/10 border border-amber-500/30 rounded-xl p-3 shadow-xs">
                <div className="flex items-center gap-1.5 text-amber-600 dark:text-amber-400 text-xs font-titulo font-bold">
                  <AlertTriangle className="w-3.5 h-3.5" />
                  <span>{t('sidebar.noVisualSignature') || 'Sin Firma Visual'}</span>
                </div>
                <p className="text-rdc-muted text-[11px] mt-1">
                  {t('sidebar.pendingCalibration') || 'Pendiente de calibración'}
                </p>
              </div>
            )}
          </div>
        </aside>

        {/* ── Área de contenido principal ── */}
        <main className="flex-1 overflow-y-auto py-5">

          {/* Sección: Guionista IA */}
          {seccionActiva === 'guiones' && (
            <div className="w-full max-w-[1680px] mx-auto px-4 lg:px-6">
              <div className="mb-5">
                <h2 className="font-titulo text-2xl text-rdc-text font-semibold flex items-center">
                  <MangaIcon name="guionista_ia" size={28} className="mr-3 inline-block" />
                  <span>{t('projectStudio.scriptSectionTitle') || 'Guionista IA'}</span>
                </h2>
                <p className="text-rdc-muted text-sm mt-1">
                  {t('projectStudio.scriptSectionDesc') || 'Genera y estructura sinopsis, arcos argumentales y guiones técnicos para tus capítulos.'}
                </p>
              </div>
              <div className="bg-rdc-secondary border border-rdc-border rounded-2xl p-5 lg:p-6 shadow-xl">
                <ScriptGenerator
                  key={`script_${projectIdNumber}`}
                  proyecto={proyectoActivo}
                  onIrAFirmaVisual={() => setSeccionActiva('firma-visual')}
                  onCapitulosCreados={() => cargarCapitulos(projectIdNumber)}
                />
              </div>
            </div>
          )}

          {/* Sección: Firma Visual */}
          {seccionActiva === 'firma-visual' && (
            <div className="w-full max-w-[1680px] mx-auto px-4 lg:px-6">
              <div className="mb-5">
                <h2 className="text-2xl font-black flex items-center gap-3 font-titulo text-[var(--mep-text)]">
                  <MangaIcon name="firma_visual" size={28} />
                  <span>{t('sidebar.visualSignature') || t('projectStudio.visualSignature') || 'Firma Visual'}</span>
                </h2>
                <p className="text-[var(--mep-text-muted)] text-sm mt-1">
                  {modoActual === 'propio'
                    ? (t('projectStudio.styleSectionDescOwn') || 'Define y calibra la paleta de tinta, tramas y parámetros visuales de tu obra.')
                    : (t('projectStudio.styleSectionDescLegendary') || 'Estilo y parámetros maestros asignados a tu obra.')
                  }
                </p>
              </div>

              <div className="bg-[var(--mep-surface)] border border-[var(--mep-border)] rounded-2xl p-5 lg:p-6 shadow-xl">
                <FirmaVisual
                  key={`firma_${projectIdNumber}`}
                  proyecto={proyectoActivo}
                  onActualizar={() => {
                    if (projectIdNumber) cargarProyecto(projectIdNumber)
                  }}
                />
              </div>
            </div>
          )}

          {/* Sección: Personajes */}
          {seccionActiva === 'personajes' && (
            <div className="w-full max-w-[1680px] mx-auto px-4 lg:px-6">
              <Personajes
                key={`personajes_${projectIdNumber}`}
                proyecto={proyectoActivo}
                onActualizar={() => {
                  if (projectIdNumber) cargarProyecto(projectIdNumber)
                }}
              />
            </div>
          )}

          {/* Sección: Portada Oficial y Rotulación Editorial (Paso 4) */}
          {seccionActiva === 'portada' && (
            <div className="w-full max-w-[1680px] mx-auto px-4 lg:px-6">
              <PortadaStudio
                key={`portada_${projectIdNumber}`}
                proyecto={proyectoActivo}
                onIrAGuionista={() => setSeccionActiva('guiones')}
                onActualizar={() => {
                  if (projectIdNumber) cargarProyecto(projectIdNumber)
                }}
              />
            </div>
          )}

          {/* Sección: Generador de Viñetas (Panel Art Studio) */}
          {seccionActiva === 'vinetas' && (
            <div className="w-full max-w-[1680px] mx-auto px-4 lg:px-6">
              <PanelArtStudio
                key={`panel_studio_${projectIdNumber}`}
                proyecto={proyectoActivo}
                onActualizar={() => {
                  if (projectIdNumber) {
                    cargarProyecto(projectIdNumber)
                    cargarCapitulos(projectIdNumber)
                  }
                }}
              />
            </div>
          )}

          {/* Sección: Analítica y Engagement (oculto tras ENABLE_SOCIAL_FEATURES) */}
          {ENABLE_SOCIAL_FEATURES && seccionActiva === 'analitica' && (
            <div className="w-full max-w-[1680px] mx-auto px-4 lg:px-6 space-y-6">
              <div className="mb-4">
                <h2 className="font-titulo text-2xl text-rdc-text font-semibold flex items-center">
                  <MangaIcon name="analitica_engagement" size={28} className="mr-3 inline-block" />
                  <span>{t('analytics.title') || 'Analítica y Engagement del Autor'}</span>
                </h2>
                <p className="text-rdc-muted text-sm mt-1">
                  Métricas de lectores, lecturas en tiempo real, retención y estadísticas de soporte para creadores.
                </p>
              </div>
              <AuthorAnalyticsPanel proyectoId={projectIdNumber} proyecto={proyectoActivo} />
            </div>
          )}

          {/* Sección: Exportar */}
          {seccionActiva === 'exportar' && (
            <div className="w-full max-w-[1680px] mx-auto px-4 lg:px-6">
              <ExportPanel
                proyecto={proyectoActivo}
                canvasRef={null}
                capituloActual={null}
                onAbrirLector={() => setLectorAbierto(true)}
              />
            </div>
          )}

        </main>
      </div>

      {/* ── Modal: Estado de IA ── */}
      <Modal
        abierto={modalGemini}
        onCerrar={() => setModalGemini(false)}
        titulo={esLocalAI ? t('aiEngine.localBadgeShort') : t('projectStudio.aiServiceStatus')}
        ancho="max-w-md"
      >
        {!estadoGemini ? (
          <div className="py-8">
            <Spinner texto="Verificando conexión con el motor de IA..." />
          </div>
        ) : (
          <div className="space-y-4">
            <div className={`rounded-xl p-4 ${
              estadoGemini.estado === 'OPERATIVO'
                ? 'bg-emerald-500/10 border border-emerald-500/30'
                : 'bg-rdc-error/10 border border-rdc-error/30'
            }`}>
              <p className={`font-titulo font-semibold text-base flex items-center gap-2 ${
                estadoGemini.estado === 'OPERATIVO'
                  ? 'text-emerald-400'
                  : 'text-rdc-error'
              }`}>
                {estadoGemini.estado === 'OPERATIVO' ? (
                  <>
                    <CheckCircle2 className="w-5 h-5" /> OPERATIVO
                  </>
                ) : (
                  <>
                    <AlertCircle className="w-5 h-5" /> {estadoGemini.estado || 'ERROR'}
                  </>
                )}
              </p>
              <p className="text-rdc-muted text-sm mt-2">{estadoGemini.mensaje || 'Conexión activa y lista.'}</p>
              {estadoGemini.error && (
                <p className="text-rdc-error text-xs mt-2 font-mono">
                  {estadoGemini.error}
                </p>
              )}
            </div>
            <div className="bg-rdc-card rounded-xl p-4 border border-rdc-border">
              <p className="text-rdc-muted text-xs uppercase mb-1 font-titulo font-semibold">
                {esLocalAI ? 'Arquitectura Local-First (100% Privada)' : 'Rate Limiting & Caché'}
              </p>
              <p className="text-rdc-text text-sm font-titulo">
                {esLocalAI ? 'Ollama (127.0.0.1:11434) + ComfyUI (127.0.0.1:8188)' : 'Máximo 15 peticiones/minuto por usuario'}
              </p>
              <p className="text-rdc-muted text-xs mt-1">
                {esLocalAI
                  ? 'Sin cuotas en la nube ni timeouts externos. Escritura en qwen3:14b / phi4-mini e imágenes en GPU local.'
                  : 'Con gestión automática de tokens y reintentos ante cuellos de botella.'}
              </p>
            </div>
          </div>
        )}
      </Modal>

      {/* ── Modal de Publicación Digital & SEO ── */}
      {publishModalAbierto && (
        <PublishModal
          abierto={publishModalAbierto}
          onCerrar={() => setPublishModalAbierto(false)}
          proyecto={proyectoActivo}
          capitulos={capitulosProyecto}
          onActualizar={() => {
            if (projectIdNumber) cargarProyecto(projectIdNumber)
            cargarCapitulos()
          }}
        />
      )}

      {/* ── Lector Interactivo Modal ── */}
      {lectorAbierto && proyectoActivo && (
        <ComicReaderModal
          abierto={lectorAbierto}
          onCerrar={() => setLectorAbierto(false)}
          proyecto={proyectoActivo}
        />
      )}

      {/* ── Modal de Copias de Seguridad (Backup & Restore) ── */}
      {backupModalAbierto && (
        <BackupModal
          abierto={backupModalAbierto}
          onCerrar={() => setBackupModalAbierto(false)}
          proyectoInicial={proyectoActivo}
          onRestauracionExitosa={() => {
            if (projectIdNumber) cargarProyecto(projectIdNumber)
            cargarCapitulos()
          }}
        />
      )}
    </div>
  )
}

export default function ProjectStudio() {
  return (
    <ErrorBoundary>
      <ProjectStudioContent />
    </ErrorBoundary>
  )
}
