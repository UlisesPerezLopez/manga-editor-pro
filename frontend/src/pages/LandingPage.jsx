// LandingPage.jsx
// Página pública de presentación de MEP — Manga Editor Pro conectada a los tokens semánticos --mep-* (Atelier / Cosmos).

import { Link, useNavigate } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import {
  Palette,
  Zap,
  ScrollText,
  Users,
  LayoutGrid,
  FolderUp,
  Sparkles,
  ArrowRight
} from 'lucide-react'
import useAuthStore from '../store/authStore'
import LanguageSelector from '../components/common/LanguageSelector'
import ThemeToggle from '../components/common/ThemeToggle'
import MangaIcon from '../components/common/MangaIcon'

export default function LandingPage() {
  const navigate = useNavigate()
  const { t } = useTranslation()
  const { token, usuario } = useAuthStore()
  const isAuthenticated = Boolean(token || usuario)

  const handleSeleccionarModoLanding = (modoId) => {
    if (isAuthenticated) {
      navigate(`/new-project?mode=${modoId}`)
    } else {
      try {
        sessionStorage.setItem('mep_pending_mode', modoId)
      } catch {}
      navigate('/register')
    }
  }

  const MODOS = [
    {
      id: 'propio',
      iconName: 'creacion_propia',
      titulo: t('landing.modes.custom.title') || 'Tu Propio Estilo',
      desc: t('landing.modes.custom.desc') || 'Sube 3 a 5 páginas de tu arte para clonar tu firma visual con IA.',
    },
    {
      id: 'legendario',
      iconName: 'modo_legendario',
      titulo: t('landing.modes.legendary.title') || 'Estilos Legendarios',
      desc: t('landing.modes.legendary.desc') || 'Crea en el estilo visual de los grandes mangakas de la historia.',
    },
    {
      id: 'aleatorio',
      iconName: 'modo_aleatorio',
      titulo: t('landing.modes.random.title') || 'Estilo Sorpresa',
      desc: t('landing.modes.random.desc') || 'Deja que la IA combine técnicas y cree un estilo único para ti.',
    },
  ]

  const FEATURES = [
    {
      icon: Palette,
      titulo: t('landing.features.visualSignature.title') || 'Firma Visual con IA',
      desc: t('landing.features.visualSignature.desc') || 'Entrena o selecciona un estilo visual maestro para mantener consistencia artística.',
    },
    {
      icon: Zap,
      titulo: t('landing.features.legendaryStyles.title') || 'Catálogo Legendario',
      desc: t('landing.features.legendaryStyles.desc') || 'Shonen, Seinen, Shojo, Cyberpunk y más con directivas de arte optimizadas.',
    },
    {
      icon: ScrollText,
      titulo: t('landing.features.aiWriter.title') || 'Guionista IA de Cómic',
      desc: t('landing.features.aiWriter.desc') || 'Estructura arcos narrativos, sinopsis y guiones técnicos listos para producción.',
    },
    {
      icon: Users,
      titulo: t('landing.features.consistentCharacters.title') || 'Directorio de Personajes',
      desc: t('landing.features.consistentCharacters.desc') || 'Consistencia facial y física absoluta en todas tus viñetas y páginas.',
    },
    {
      icon: LayoutGrid,
      titulo: t('landing.features.proEditor.title') || 'Canvas Studio Multi-página',
      desc: t('landing.features.proEditor.desc') || 'Maqueta viñetas, bocadillos de diálogo y dibujo libre acelerado por hardware.',
    },
    {
      icon: FolderUp,
      titulo: t('landing.features.proExport.title') || 'Preimpresión Editorial 300 DPI',
      desc: t('landing.features.proExport.desc') || 'Exportación a PNG, PDF para imprenta con sangrado y paquetes digitales CBZ.',
    },
  ]

  return (
    <div
      className="min-h-screen bg-transparent flex flex-col justify-between transition-colors duration-300 relative z-10 overflow-x-clip"
      style={{ color: 'var(--mep-text)' }}
    >
      {/* ── NAVBAR ── */}
      <nav
        className="sticky top-0 z-50 border-b px-6 py-3 flex items-center justify-between backdrop-blur-md transition-colors duration-300"
        style={{
          backgroundColor: 'color-mix(in srgb, var(--mep-surface) 90%, transparent)',
          borderColor: 'var(--mep-border)',
        }}
      >
        <Link
          to="/"
          className="flex items-center gap-3 group cursor-pointer select-none"
          title="MEP — Manga Editor Pro"
        >
          <h1
            className="font-manga text-3xl drop-shadow-sm group-hover:scale-105 transition-transform duration-200"
            style={{ color: 'var(--mep-accent)' }}
          >
            MEP
          </h1>
          <div className="hidden sm:block">
            <p
              className="font-titulo text-sm tracking-widest uppercase leading-none transition-colors"
              style={{ color: 'var(--mep-text)' }}
            >
              Manga Editor Pro
            </p>
            <p className="text-xs" style={{ color: 'var(--mep-text-muted)' }}>
              {t('brand.tagline')}
            </p>
          </div>
        </Link>

        <div className="flex items-center gap-2.5 sm:gap-3">
          <ThemeToggle />
          <LanguageSelector />
          {isAuthenticated ? (
            <button
              onClick={() => navigate('/dashboard')}
              className="font-titulo font-semibold px-4 sm:px-5 py-2 rounded-xl transition-all duration-200 text-sm shadow-md hover:scale-105 hover:brightness-105 cursor-pointer flex items-center gap-1.5"
              style={{
                backgroundColor: 'var(--mep-accent)',
                color: 'var(--mep-accent-text)',
              }}
            >
              <span>{t('nav.dashboard') || 'Ir al Panel'}</span>
              <ArrowRight className="w-4 h-4" />
            </button>
          ) : (
            <>
              <button
                onClick={() => navigate('/login')}
                className="text-sm font-titulo transition-colors duration-200 cursor-pointer hover:opacity-100 opacity-85"
                style={{ color: 'var(--mep-text-muted)' }}
              >
                {t('nav.login')}
              </button>
              <button
                onClick={() => navigate('/register')}
                className="font-titulo font-semibold px-4 py-2 rounded-xl transition-all duration-200 text-sm shadow-md hover:scale-105 hover:brightness-105 cursor-pointer"
                style={{
                  backgroundColor: 'var(--mep-accent)',
                  color: 'var(--mep-accent-text)',
                }}
              >
                {t('nav.register')}
              </button>
            </>
          )}
        </div>
      </nav>

      {/* ── HERO & MODOS WRAPPER (Full Viewport Composition) ── */}
      <section
        className="relative z-10 w-full min-h-[calc(100vh-64px)] overflow-hidden flex flex-col justify-between pb-8 border-b"
        style={{ borderColor: 'var(--mep-border)' }}
      >
        {/* Superior: Cartel MEP centrado */}
        <div className="pt-4 sm:pt-6 relative z-10 max-w-3xl mx-auto px-4 text-center">
          <div
            className="mep-card relative mx-auto max-w-lg px-6 sm:px-8 py-3.5 sm:py-4 transition-all duration-300 shadow-lg"
            style={{
              boxShadow: '4px 4px 0px 0px color-mix(in srgb, var(--mep-accent) 70%, transparent)',
            }}
          >
            {/* Tag / Badge de Narrador Manga */}
            <div
              className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-[10px] font-mono font-bold uppercase tracking-wider mb-1.5 border"
              style={{
                backgroundColor: 'color-mix(in srgb, var(--mep-accent) 12%, var(--mep-bg))',
                borderColor: 'color-mix(in srgb, var(--mep-accent) 40%, transparent)',
                color: 'var(--mep-accent)',
              }}
            >
              <Sparkles className="w-3 h-3" style={{ color: 'var(--mep-accent)' }} />
              <span>MEP STUDIO · {t('brand.name')}</span>
            </div>

            {/* Título Principal MEP */}
            <h1
              className="font-manga text-4xl sm:text-5xl tracking-tight leading-none mb-1 select-none"
              style={{ color: 'var(--mep-accent)' }}
            >
              MEP
            </h1>

            {/* Subtítulo MANGA EDITOR PRO */}
            <p
              className="font-titulo text-base sm:text-lg font-black tracking-wide uppercase mb-1"
              style={{ color: 'var(--mep-text)' }}
            >
              MANGA EDITOR PRO
            </p>

            {/* Descripción / Tagline sintética */}
            <p
              className="font-titulo text-xs sm:text-sm max-w-md mx-auto leading-tight truncate sm:whitespace-normal font-medium"
              style={{ color: 'var(--mep-text-muted)' }}
            >
              {t('brand.tagline')}
            </p>
          </div>
        </div>

        {/* Centro: Viñeta rectangular "Tres formas de crear tu cómic" */}
        <div
          className="mep-card relative z-10 my-auto max-w-sm mx-auto px-6 py-2.5 text-center shadow-md"
        >
          <h2
            className="font-titulo text-base sm:text-lg font-black leading-tight"
            style={{ color: 'var(--mep-text)' }}
          >
            {t('landing.threeModesTitle')}
          </h2>
          <p
            className="font-titulo text-[11px] sm:text-xs font-medium mt-0.5"
            style={{ color: 'var(--mep-text-muted)' }}
          >
            {t('landing.threeModesSubtitle')}
          </p>
        </div>

        {/* Inferior: Grid de las 3 tarjetas de modo ancladas abajo */}
        <div className="relative z-10 w-full max-w-6xl mx-auto grid grid-cols-1 md:grid-cols-3 gap-10 px-6 mt-auto">
          {MODOS.map((modo) => (
            <div
              key={modo.id}
              className="mep-card min-h-[250px] sm:min-h-[270px] flex flex-col justify-between p-4 sm:p-5 transition-all duration-300 shadow-lg hover:-translate-y-0.5 hover:shadow-xl"
            >
              <div>
                <div
                  className="w-9 h-9 p-1 rounded-lg flex items-center justify-center mb-2.5 border"
                  style={{
                    backgroundColor: 'color-mix(in srgb, var(--mep-accent) 12%, var(--mep-bg))',
                    borderColor: 'color-mix(in srgb, var(--mep-accent) 30%, transparent)',
                  }}
                >
                  <MangaIcon name={modo.iconName} size={22} />
                </div>
                <h3
                  className="font-titulo text-base sm:text-lg font-bold mb-1"
                  style={{ color: 'var(--mep-text)' }}
                >
                  {modo.titulo}
                </h3>
                <p
                  className="text-xs sm:text-sm leading-snug mb-3 font-titulo"
                  style={{ color: 'var(--mep-text-muted)' }}
                >
                  {modo.desc}
                </p>
              </div>

              <button
                onClick={() => handleSeleccionarModoLanding(modo.id)}
                className="w-full font-titulo font-bold py-2 px-4 text-xs sm:text-sm rounded-xl cursor-pointer flex items-center justify-center gap-1.5 shadow-sm transition-all hover:brightness-105"
                style={{
                  backgroundColor: 'var(--mep-accent)',
                  color: 'var(--mep-accent-text)',
                }}
              >
                <span>{t('landing.getStarted')}</span>
                <ArrowRight className="w-3.5 h-3.5" />
              </button>
            </div>
          ))}
        </div>
      </section>

      {/* ── SECCIÓN: CARACTERÍSTICAS ── */}
      <section
        className="border-t transition-colors duration-300 z-10 relative"
        style={{
          backgroundColor: 'color-mix(in srgb, var(--mep-bg) 78%, transparent)',
          borderColor: 'var(--mep-border)',
        }}
      >
        <div className="max-w-6xl mx-auto">
          <div className="text-center pt-12 pb-2">
            <h2 className="font-titulo text-3xl font-bold" style={{ color: 'var(--mep-text)' }}>
              {t('landing.featuresTitle')}
            </h2>
          </div>
          <p
            className="text-base text-center mb-10 font-titulo max-w-2xl mx-auto px-4"
            style={{ color: 'var(--mep-text-muted)' }}
          >
            {t('landing.featuresSubtitle')}
          </p>

          <div className="max-w-6xl mx-auto grid grid-cols-1 md:grid-cols-3 gap-6 px-4 pb-16">
            {FEATURES.map((f, i) => {
              const FeatureIcon = f.icon
              return (
                <div
                  key={i}
                  className="mep-card p-6 sm:p-7 transition-all duration-200 flex flex-col justify-start hover:scale-[1.01] shadow-sm hover:shadow-md backdrop-blur-sm"
                >
                  <div
                    className="w-11 h-11 rounded-xl p-2.5 flex items-center justify-center mb-4 shrink-0 border"
                    style={{
                      backgroundColor: 'color-mix(in srgb, var(--mep-accent) 12%, var(--mep-bg))',
                      borderColor: 'color-mix(in srgb, var(--mep-accent) 30%, transparent)',
                      color: 'var(--mep-accent)',
                    }}
                  >
                    <FeatureIcon className="w-6 h-6" />
                  </div>
                  <h3 className="font-titulo text-lg font-bold mb-1" style={{ color: 'var(--mep-text)' }}>
                    {f.titulo}
                  </h3>
                  <p className="leading-relaxed text-sm mt-2 font-titulo" style={{ color: 'var(--mep-text-muted)' }}>
                    {f.desc}
                  </p>
                </div>
              )
            })}
          </div>
        </div>
      </section>

      {/* ── CTA FINAL ── */}
      <section
        className="px-6 py-14 sm:py-16 text-center relative overflow-hidden z-10 transition-colors duration-300"
        style={{
          backgroundColor: 'color-mix(in srgb, var(--mep-bg) 86%, transparent)',
        }}
      >
        <div className="max-w-2xl mx-auto relative z-10">
          <h2 className="font-titulo text-3xl sm:text-4xl font-bold mb-3" style={{ color: 'var(--mep-text)' }}>
            {t('landing.ctaTitle')}
          </h2>
          <p className="text-sm sm:text-base mb-8 font-titulo" style={{ color: 'var(--mep-text-muted)' }}>
            {t('landing.ctaSubtitle')}
          </p>
          <button
            onClick={() => navigate(isAuthenticated ? '/new-project' : '/register')}
            className="font-titulo font-semibold text-base px-8 py-3.5 rounded-xl transition-all duration-200 shadow-xl hover:brightness-105 hover:scale-105 cursor-pointer inline-flex items-center gap-2"
            style={{
              backgroundColor: 'var(--mep-accent)',
              color: 'var(--mep-accent-text)',
            }}
          >
            <span>{t('landing.ctaButton')}</span>
            <Sparkles className="w-5 h-5" />
          </button>
        </div>
      </section>

      {/* ── FOOTER ── */}
      <footer
        className="border-t py-6 px-6 text-center text-xs transition-colors duration-300 z-10 relative"
        style={{
          backgroundColor: 'color-mix(in srgb, var(--mep-bg) 92%, transparent)',
          borderColor: 'var(--mep-border)',
          color: 'var(--mep-text-muted)',
        }}
      >
        <p className="font-titulo mb-1">
          MEP — Manga Editor Pro · {t('brand.tagline')}
        </p>
        <p className="opacity-75 font-titulo">
          {t('landing.footerNote')}
        </p>
      </footer>
    </div>
  )
}
