// Dashboard.jsx
// Panel principal del usuario en MEP — Manga Editor Pro con soporte multilingüe,
// iconografía Lucide React, avatares de creador, portadas y cambio de tema (Ghibli / Seiya).

import { useState, useEffect } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import {
  Plus,
  Search,
  BookOpen,
  FolderPlus,
  Library,
  LayoutGrid,
  List
} from 'lucide-react'
import useAuthStore from '../store/authStore'
import useProjectStore from '../store/projectStore'
import { projectsAPI, statsAPI } from '../services/api'
import LanguageSelector from '../components/common/LanguageSelector'
import ThemeToggle from '../components/common/ThemeToggle'
import AiEngineToggle from '../components/common/AiEngineToggle'
import AiEngineFallbackBanner from '../components/common/AiEngineFallbackBanner'
import ComicReaderModal from '../components/Reader/ComicReaderModal'
import BackupModal from '../components/Backup/BackupModal'
import OnlineBadge from '../components/common/OnlineBadge'
import ThemeBackgroundAnimation from '../components/common/ThemeBackgroundAnimation'
import ProyectoCard from '../components/Dashboard/ProyectoCard'
import UserAvatar from '../components/common/UserAvatar'
import MangaIcon from '../components/common/MangaIcon'

export default function Dashboard() {
  const navigate = useNavigate()
  const { t } = useTranslation()
  const { usuario } = useAuthStore()

  const [proyectos, setProyectos]     = useState([])
  const [statsMap, setStatsMap]       = useState({})
  const [resumen, setResumen]         = useState(null)
  const [cargando, setCargando]       = useState(true)
  const [filtro, setFiltro]           = useState('todos')
  const [busqueda, setBusqueda]       = useState('')
  const [vista, setVista]             = useState(() => {
    try {
      return localStorage.getItem('mep_dashboard_view') || 'grid'
    } catch {
      return 'grid'
    }
  })
  const [lectorAbierto, setLectorAbierto] = useState(false)
  const [proyectoLector, setProyectoLector] = useState(null)
  const [backupModalAbierto, setBackupModalAbierto] = useState(false)

  useEffect(() => {
    cargarDashboard()
  }, [])

  const cargarDashboard = async () => {
    setCargando(true)
    try {
      const [respProyectos, respResumen] = await Promise.all([
        projectsAPI.listar(),
        statsAPI.resumenUsuario(),
      ])

      setProyectos(respProyectos.data)
      setResumen(respResumen.data)

      // Cargar estadísticas reales de cada proyecto en paralelo
      const promesasStats = respProyectos.data.map(p =>
        statsAPI.estadisticasProyecto(p.id)
          .then(r => ({ id: p.id, data: r.data }))
          .catch(() => ({ id: p.id, data: null }))
      )
      const resultadosStats = await Promise.all(promesasStats)
      const mapa = {}
      resultadosStats.forEach(({ id, data }) => {
        if (data) mapa[id] = data
      })
      setStatsMap(mapa)

    } catch (error) {
      console.error('Error al cargar dashboard:', error)
    } finally {
      setCargando(false)
    }
  }

  const handleEliminarProyecto = async (proyecto) => {
    const confirmar = window.confirm(
      t('dashboard.deleteConfirm', { name: proyecto.nombre }) || `¿Eliminar "${proyecto.nombre}"? Esta acción no se puede deshacer.`
    )
    if (!confirmar) return

    try {
      await useProjectStore.getState().eliminarProyecto(proyecto.id)
      setProyectos(prev => prev.filter(p => p.id !== proyecto.id))
      setStatsMap(prev => {
        const nuevo = { ...prev }
        delete nuevo[proyecto.id]
        return nuevo
      })
    } catch (error) {
      alert(t('dashboard.deleteError') || 'Error al eliminar el proyecto')
    }
  }

  const handleAbrirLector = (proyecto) => {
    setProyectoLector(proyecto)
    setLectorAbierto(true)
  }

  const handlePortadaActualizada = (proyectoId, nuevaPortada) => {
    setProyectos(prev => prev.map(p => p.id === proyectoId ? { ...p, portada_url: nuevaPortada } : p))
    setStatsMap(prev => prev[proyectoId] ? { ...prev, [proyectoId]: { ...prev[proyectoId], portada_url: nuevaPortada } } : prev)
  }

  const handleRenombrarProyecto = async (proyectoId, nuevoNombre) => {
    const res = await useProjectStore.getState().renombrarProyecto(proyectoId, nuevoNombre)
    if (res?.exito) {
      const nombreFinal = res.proyecto?.nombre || String(nuevoNombre).trim()
      setProyectos(prev => prev.map(p => p.id === proyectoId ? { ...p, nombre: nombreFinal } : p))
      setProyectoLector(prev => prev && prev.id === proyectoId ? { ...prev, nombre: nombreFinal } : prev)
    }
    return res
  }

  const ultimoProyecto = proyectos.length > 0
    ? [...proyectos].sort((a, b) => {
        const ta = new Date(a.updated_at || a.created_at || 0).getTime()
        const tb = new Date(b.updated_at || b.created_at || 0).getTime()
        return tb - ta
      })[0]
    : null

  const proyectosFiltrados = proyectos
    .filter(p => {
      if (filtro === 'todos') return true
      if (filtro === 'propio') {
        return p.modo_creacion === 'propio' || !p.modo_creacion || p.modo_creacion === 'libre'
      }
      return p.modo_creacion === filtro
    })
    .filter(p =>
      busqueda === '' ||
      p.nombre.toLowerCase().includes(busqueda.toLowerCase())
    )

  return (
    <div className="min-h-screen bg-rdc-primary text-rdc-text flex flex-col justify-between transition-colors duration-300 relative">
      <ThemeBackgroundAnimation />
      <AiEngineFallbackBanner />

      {/* ── Navbar ── */}
      <nav className="bg-rdc-secondary/90 border-b border-rdc-border
                      px-6 py-3.5 flex items-center justify-between
                      flex-shrink-0 sticky top-0 z-40 backdrop-blur-md transition-colors duration-300">
        <Link to="/" className="flex items-center gap-3 group cursor-pointer select-none" title="MEP — Manga Editor Pro">
          <h1 className="font-manga text-3xl text-rdc-accent drop-shadow-sm group-hover:scale-105 transition-transform">MEP</h1>
          <div>
            <p className="font-titulo text-sm text-rdc-text tracking-widest uppercase leading-none group-hover:text-rdc-accent transition-colors font-bold">
              Manga Editor Pro
            </p>
            <p className="text-rdc-muted text-[11px] mt-0.5">{t('brand.tagline')}</p>
          </div>
        </Link>

        <div className="flex items-center gap-2.5 sm:gap-3.5">
          <OnlineBadge />
          <AiEngineToggle />
          <button
            onClick={() => navigate('/nuevo-proyecto')}
            className="bg-rdc-accent hover:bg-rdc-accent-hover text-white
                       font-titulo font-semibold px-3.5 py-1.5 rounded-xl
                       transition-colors duration-200 text-xs sm:text-sm
                       flex items-center gap-1.5 shadow-md hover:shadow-theme-glow cursor-pointer"
          >
            <Plus className="w-4 h-4" />
            <span>{t('nav.newProject') || 'Nuevo Proyecto'}</span>
          </button>
          
          {/* User Avatar Dropdown (incluye Backup, Tema e Idioma) */}
          <div className="h-5 w-px bg-rdc-border mx-0.5 hidden sm:block" />
          <UserAvatar showName={true} onOpenBackup={() => setBackupModalAbierto(true)} />
        </div>
      </nav>

      <main className="flex-1 w-full max-w-[1680px] mx-auto px-4 lg:px-6 py-4 relative z-10">

        {/* ── Franja horizontal fina de KPIs + botón rápido Continuar ── */}
        {(resumen || ultimoProyecto) && (
          <div className="bg-rdc-secondary/90 border border-rdc-border rounded-xl py-2 px-4 mb-3 flex flex-wrap items-center justify-between gap-3 shadow-xs backdrop-blur-md transition-colors duration-300">
            {resumen && (
              <div className="flex flex-wrap items-center gap-x-2.5 gap-y-1 text-xs font-titulo">
                {[
                  { val: resumen.num_proyectos,        label: t('dashboard.projects') || 'Proyectos',   iconName: 'carpeta_proyectos' },
                  { val: resumen.num_personajes_total,  label: t('dashboard.characters') || 'Personajes', iconName: 'personajes' },
                  { val: resumen.num_capitulos_total,   label: t('dashboard.chapters') || 'Capítulos',   iconName: 'contador_capitulos' },
                  { val: resumen.num_imagenes_total,    label: t('dashboard.aiImages') || 'Imágenes IA',  iconName: 'imagenes_ia_generadas' },
                ].map(({ val, label, iconName }, idx) => (
                  <div key={label} className="flex items-center gap-1.5">
                    {idx > 0 && <span className="text-rdc-border mr-1 select-none" aria-hidden="true">·</span>}
                    <MangaIcon name={iconName} size={18} />
                    <span className="font-manga text-base text-rdc-accent leading-none">{val}</span>
                    <span className="text-rdc-muted">{label}</span>
                  </div>
                ))}
              </div>
            )}

            {ultimoProyecto && (
              <button
                type="button"
                onClick={() => navigate(`/proyecto/${ultimoProyecto.id}`)}
                className="ml-auto inline-flex items-center gap-1.5 px-3 py-1 rounded-lg bg-rdc-accent/15 hover:bg-rdc-accent text-rdc-accent hover:text-white border border-rdc-accent/35 text-xs font-titulo font-bold transition-colors cursor-pointer max-w-[280px] sm:max-w-[360px]"
                title={`Continuar: ${ultimoProyecto.nombre}`}
              >
                <span className="truncate">Continuar: {ultimoProyecto.nombre}</span>
                <span aria-hidden="true" className="shrink-0">→</span>
              </button>
            )}
          </div>
        )}

        {/* ── Controles: búsqueda, filtros y toggle vista ── */}
        <div className="flex flex-col sm:flex-row gap-2.5 mb-3">
          <div className="relative flex-1">
            <Search className="w-4 h-4 text-rdc-muted absolute left-3 top-1/2 -translate-y-1/2" />
            <input
              type="text"
              value={busqueda}
              onChange={e => setBusqueda(e.target.value)}
              placeholder={t('dashboard.searchPlaceholder') || 'Buscar proyectos por título...'}
              className="w-full bg-rdc-secondary/90 border border-rdc-border
                         rounded-xl pl-9 pr-3 py-2 text-rdc-text
                         placeholder-rdc-muted text-xs sm:text-sm backdrop-blur-md
                         focus:outline-none focus:border-rdc-accent
                         transition-colors duration-300"
            />
          </div>

          <div className="flex items-center gap-2 overflow-x-auto pb-1 sm:pb-0 no-scrollbar">
            {[
              { id: 'todos',     label: t('dashboard.filterAll') || 'Todos', iconName: null },
              { id: 'propio',    label: t('dashboard.filterCustom') || 'Propios', iconName: 'creacion_propia' },
              { id: 'legendario',label: t('dashboard.filterLegendary') || 'Legendarios', iconName: 'modo_legendario' },
              { id: 'aleatorio', label: t('dashboard.filterRandom') || 'Aleatorios', iconName: 'modo_aleatorio' },
            ].map(f => (
              <button
                key={f.id}
                onClick={() => setFiltro(f.id)}
                className={`px-3.5 py-2 rounded-xl text-xs sm:text-sm font-titulo cursor-pointer
                            transition-all duration-200 whitespace-nowrap flex items-center ${
                              filtro === f.id
                                ? 'bg-rdc-accent text-white font-semibold shadow-md'
                                : 'bg-rdc-secondary/80 border border-rdc-border text-rdc-muted hover:text-rdc-text hover:bg-rdc-card'
                            }`}
              >
                {f.iconName && <MangaIcon name={f.iconName} size={18} className="mr-1.5" />}
                <span>{f.label}</span>
              </button>
            ))}

            {/* Alternador de vista Cuadrícula / Lista */}
            <div className="flex items-center bg-rdc-secondary/90 border border-rdc-border rounded-xl p-0.5 shrink-0 ml-1">
              <button
                type="button"
                onClick={() => {
                  setVista('grid')
                  try { localStorage.setItem('mep_dashboard_view', 'grid') } catch {}
                }}
                className={`px-2.5 py-1.5 rounded-lg text-xs font-titulo font-bold flex items-center gap-1 cursor-pointer transition-colors ${
                  vista === 'grid'
                    ? 'bg-rdc-accent text-white shadow-xs'
                    : 'text-rdc-muted hover:text-rdc-text'
                }`}
                title="Vista Estantería (Cuadrícula)"
              >
                <LayoutGrid className="w-3.5 h-3.5" />
                <span className="hidden md:inline">Cuadrícula</span>
              </button>
              <button
                type="button"
                onClick={() => {
                  setVista('list')
                  try { localStorage.setItem('mep_dashboard_view', 'list') } catch {}
                }}
                className={`px-2.5 py-1.5 rounded-lg text-xs font-titulo font-bold flex items-center gap-1 cursor-pointer transition-colors ${
                  vista === 'list'
                    ? 'bg-rdc-accent text-white shadow-xs'
                    : 'text-rdc-muted hover:text-rdc-text'
                }`}
                title="Vista Lista compacta"
              >
                <List className="w-3.5 h-3.5" />
                <span className="hidden md:inline">Lista</span>
              </button>
            </div>
          </div>
        </div>

        {/* ── Estado de carga ── */}
        {cargando && (
          <div className="text-center py-20">
            <div className="w-10 h-10 border-3 border-rdc-accent border-t-transparent rounded-full animate-spin mx-auto mb-4" />
            <p className="text-rdc-muted font-titulo text-sm">{t('dashboard.loading') || 'Cargando proyectos...'}</p>
          </div>
        )}

        {/* ── Sin proyectos ── */}
        {!cargando && proyectosFiltrados.length === 0 && (
          <div className="text-center py-16 border-2 border-dashed
                          border-rdc-border rounded-2xl transition-colors duration-300 bg-rdc-secondary/40 backdrop-blur-sm">
            <div className="w-16 h-16 rounded-2xl bg-rdc-card flex items-center justify-center mx-auto mb-4 text-rdc-muted">
              {busqueda || filtro !== 'todos' ? <Search className="w-8 h-8" /> : <Library className="w-8 h-8" />}
            </div>
            <h3 className="font-titulo text-xl text-rdc-text mb-2 font-bold">
              {busqueda || filtro !== 'todos'
                ? (t('dashboard.noResultsTitle') || 'No se encontraron proyectos')
                : (t('dashboard.emptyTitle') || 'Aún no tienes ningún proyecto')
              }
            </h3>
            <p className="text-rdc-muted mb-6 text-sm max-w-sm mx-auto">
              {busqueda || filtro !== 'todos'
                ? (t('dashboard.noResultsDesc') || 'Prueba ajustando los términos de búsqueda o filtros.')
                : (t('dashboard.emptyDesc') || 'Comienza tu primera obra manga con IA seleccionando tu estilo visual.')
              }
            </p>
            {(!busqueda && filtro === 'todos') && (
              <button
                onClick={() => navigate('/nuevo-proyecto')}
                className="bg-rdc-accent hover:bg-rdc-accent-hover text-white
                           font-titulo font-semibold px-6 py-2.5 rounded-xl
                           transition-all duration-200 text-sm shadow-md hover:scale-105 inline-flex items-center gap-2 cursor-pointer"
              >
                <Plus className="w-4 h-4" />
                <span>{t('dashboard.createFirst') || 'Crear Mi Primer Proyecto'}</span>
              </button>
            )}
          </div>
        )}

        {/* ── Estantería de Cómics (2 filas cómodas en 1080p o Lista en 2 columnas) ── */}
        {!cargando && proyectosFiltrados.length > 0 && (
          <div
            className={
              vista === 'list'
                ? 'grid grid-cols-1 lg:grid-cols-2 gap-2.5'
                : 'grid grid-cols-[repeat(auto-fill,minmax(168px,1fr))] gap-3.5 items-start'
            }
          >
            {proyectosFiltrados.map((proyecto) => (
              <ProyectoCard
                key={proyecto.id}
                proyecto={proyecto}
                stats={statsMap[proyecto.id]}
                vista={vista}
                onAbrir={(id) => navigate(`/proyecto/${id}`)}
                onEliminar={handleEliminarProyecto}
                onLeer={handleAbrirLector}
                onPortadaActualizada={handlePortadaActualizada}
                onRenombrar={handleRenombrarProyecto}
              />
            ))}
          </div>
        )}

      </main>

      {/* ── Footer ── */}
      <footer className="border-t border-rdc-border px-6 py-6 mt-12 bg-rdc-secondary/50 transition-colors duration-300 text-center relative z-10">
        <p className="text-rdc-muted text-xs font-titulo">
          MEP — Manga Editor Pro v2.0 · {t('landing.footerNote') || 'Suite Profesional de Cómic y Manga con IA'}
        </p>
      </footer>

      {/* ── Lector Interactivo Modal ── */}
      {lectorAbierto && proyectoLector && (
        <ComicReaderModal
          abierto={lectorAbierto}
          onCerrar={() => {
            setLectorAbierto(false)
            setProyectoLector(null)
          }}
          proyecto={proyectoLector}
        />
      )}

      {/* ── Modal de Copias de Seguridad (Backup & Restore) ── */}
      {backupModalAbierto && (
        <BackupModal
          abierto={backupModalAbierto}
          onCerrar={() => setBackupModalAbierto(false)}
          onRestauracionExitosa={() => cargarDashboard()}
        />
      )}
    </div>
  )
}
