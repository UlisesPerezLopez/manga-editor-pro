// MoodboardModal.jsx
// Modal / Drawer para explorar el Moodboard de Referencias Canónicas del estilo activo.
// Conecta con GET /projects/styles/{style_id} y ofrece visor de fichas técnicas y lightbox interactivo.

import React, { useState, useEffect, useCallback } from 'react'
import { useTranslation } from 'react-i18next'
import {
  X,
  Palette,
  Feather,
  Layers,
  Sparkles,
  ChevronLeft,
  ChevronRight,
  ZoomIn,
  BookOpen,
  Image as ImageIcon,
  CheckCircle2,
  AlertCircle,
  FileCode,
  Compass
} from 'lucide-react'
import { projectsAPI, obtenerUrlImagen } from '../services/api'
import useAiStore from '../store/aiStore'
import Spinner from './UI/Spinner'

export default function MoodboardModal({ isOpen, onClose, styleId }) {
  const { t } = useTranslation()
  const { aiMode, providerMode } = useAiStore()
  const motorImagenEtiqueta = (providerMode === 'local' || aiMode === 'local') ? 'ComfyUI Local' : t('moodboard.activeImageEngine')
  const [cargando, setCargando] = useState(false)
  const [error, setError] = useState(null)
  const [datosEstilo, setDatosEstilo] = useState(null)
  const [imagenActivaIndex, setImagenActivaIndex] = useState(null)
  const [seccionExpandida, setSeccionExpandida] = useState('todas') // 'todas' o id de ficha

  // Cargar datos de la Biblia de Estilo al abrir el modal
  useEffect(() => {
    if (!isOpen || !styleId) return

    let isMounted = true
    const cargarDetalles = async () => {
      setCargando(true)
      setError(null)
      try {
        const res = await projectsAPI.obtenerDetalleEstilo(styleId)
        if (isMounted) {
          setDatosEstilo(res?.data || null)
        }
      } catch (err) {
        console.error('Error al cargar moodboard del estilo:', err)
        if (isMounted) {
          setError(t('moodboard.loadError'))
        }
      } finally {
        if (isMounted) {
          setCargando(false)
        }
      }
    }

    cargarDetalles()

    return () => {
      isMounted = false
    }
  }, [isOpen, styleId])

  // Manejo de teclado (Escape para cerrar lightbox o modal, flechas para navegar)
  const handleKeyDown = useCallback(
    (e) => {
      if (imagenActivaIndex !== null) {
        if (e.key === 'Escape') {
          setImagenActivaIndex(null)
        } else if (e.key === 'ArrowRight' && datosEstilo?.referencias?.length) {
          setImagenActivaIndex((prev) => (prev + 1) % datosEstilo.referencias.length)
        } else if (e.key === 'ArrowLeft' && datosEstilo?.referencias?.length) {
          setImagenActivaIndex((prev) =>
            prev === 0 ? datosEstilo.referencias.length - 1 : prev - 1
          )
        }
      } else if (isOpen && e.key === 'Escape') {
        onClose()
      }
    },
    [imagenActivaIndex, isOpen, onClose, datosEstilo]
  )

  useEffect(() => {
    window.addEventListener('keydown', handleKeyDown)
    return () => window.removeEventListener('keydown', handleKeyDown)
  }, [handleKeyDown])

  if (!isOpen) return null

  const detalles = datosEstilo?.detalles || {}
  const referencias = datosEstilo?.referencias || []
  const cleanStyleId = styleId ? String(styleId).replace(/^aleatorio_/, '').replace(/^legendario_/, '') : ''
  const localizedStyleName = cleanStyleId
    ? t(`legendaryStyles.${cleanStyleId}.name`, { defaultValue: detalles.nombre_oficial || t('moodboard.defaultTitle') })
    : (detalles.nombre_oficial || t('moodboard.defaultTitle'))
  const localizedStyleSubtitle = cleanStyleId
    ? t(`legendaryStyles.${cleanStyleId}.subtitle`, { defaultValue: detalles.referencia_cultural || '' })
    : (detalles.referencia_cultural || '')

  return (
    <div className="fixed inset-0 z-[9999] flex items-center justify-center p-3 sm:p-5 bg-black/75 backdrop-blur-xs overflow-y-auto animate-in fade-in duration-200">
      <div
        className="relative w-full max-w-5xl bg-[var(--mep-surface)] text-[var(--mep-text)] border border-[var(--mep-border)] rounded-2xl shadow-2xl max-h-[92vh] flex flex-col overflow-hidden animate-in zoom-in-95 duration-200"
        onClick={(e) => e.stopPropagation()}
      >
        {/* ── Cabecera del Moodboard ── */}
        <div className="flex items-center justify-between p-4 sm:p-5 border-b border-[var(--mep-border)] bg-[var(--mep-bg)] flex-shrink-0">
          <div className="flex items-center gap-3">
            <div className="w-11 h-11 rounded-xl border border-[var(--mep-border)] bg-[var(--mep-surface)] flex items-center justify-center shadow-xs">
              <BookOpen className="w-6 h-6 text-[var(--mep-accent)]" />
            </div>
            <div>
              <div className="flex items-center gap-2">
                <h3 className="font-titulo text-lg sm:text-xl font-black text-[var(--mep-text)]">
                  {localizedStyleName}
                </h3>
                <span className="hidden sm:inline-block text-[11px] px-2.5 py-0.5 rounded-full border border-[var(--mep-border)] bg-[var(--mep-surface)] text-[var(--mep-accent)] font-bold uppercase tracking-wider font-titulo">
                  {t('moodboard.canonicalBibleBadge')}
                </span>
              </div>
              <p className="text-xs text-[var(--mep-text-muted)] font-medium">
                {localizedStyleSubtitle ? (
                  <span>{t('moodboard.culturalRefLabel')}: <strong className="text-[var(--mep-text)]">{localizedStyleSubtitle}</strong></span>
                ) : (
                  t('moodboard.defaultSubtitle')
                )}
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2">
            <span className="hidden md:flex items-center gap-1.5 font-mono text-xs font-bold px-3 py-1 rounded-lg border border-[var(--mep-border)] bg-[var(--mep-surface)] text-[var(--mep-text)]">
              <ImageIcon className="w-3.5 h-3.5 text-[var(--mep-accent)]" />
              {t('moodboard.samplesCount', { count: referencias.length })}
            </span>
            <button
              onClick={onClose}
              className="w-9 h-9 rounded-xl border border-[var(--mep-border)] bg-[var(--mep-surface)] hover:bg-red-500 hover:text-white hover:border-red-500 text-[var(--mep-text)] flex items-center justify-center transition-all cursor-pointer"
              title={t('moodboard.closeWindowTooltip')}
            >
              <X className="w-5 h-5" />
            </button>
          </div>
        </div>

        {/* ── Contenido Scrollable ── */}
        <div className="p-4 sm:p-6 overflow-y-auto flex-1 space-y-6">
          {cargando ? (
            <div className="py-16 text-center">
              <Spinner texto={t('moodboard.loadingSheets')} size="md" />
            </div>
          ) : error ? (
            <div className="p-4 rounded-xl border border-red-500/60 bg-red-500/10 text-red-600 dark:text-red-300 text-sm font-semibold flex items-center gap-3">
              <AlertCircle className="w-5 h-5 flex-shrink-0 text-red-500" />
              <span>{error}</span>
            </div>
          ) : (
            <>
              {/* 1. Fichas Técnicas de la Biblia de Estilo */}
              <div className="space-y-3">
                <div className="flex items-center justify-between">
                  <h4 className="font-titulo text-sm font-black text-[var(--mep-text)] uppercase tracking-wider flex items-center gap-2">
                    <Compass className="w-4 h-4 text-[var(--mep-accent)]" />
                    <span>{t('moodboard.technicalSheetsTitle')}</span>
                  </h4>
                  <span className="text-xs text-[var(--mep-text-muted)]">
                    {t('moodboard.canonicalRulesEngine', { engine: motorImagenEtiqueta })}
                  </span>
                </div>

                <div className="grid grid-cols-1 md:grid-cols-2 gap-3.5">
                  {/* Ficha 1: Linework */}
                  <div className="p-3.5 rounded-xl border border-[var(--mep-border)] bg-[var(--mep-bg)] shadow-xs space-y-1">
                    <div className="flex items-center gap-2 text-[var(--mep-accent)] font-titulo font-bold text-xs uppercase tracking-wider">
                      <Feather className="w-4 h-4" />
                      <span>{t('moodboard.sheetLineworkTitle')}</span>
                    </div>
                    <p className="text-xs text-[var(--mep-text-muted)] font-medium leading-relaxed">
                      {detalles.linework || t('moodboard.sheetLineworkFallback')}
                    </p>
                  </div>

                  {/* Ficha 2: Shading & Sombras */}
                  <div className="p-3.5 rounded-xl border border-[var(--mep-border)] bg-[var(--mep-bg)] shadow-xs space-y-1">
                    <div className="flex items-center gap-2 text-[var(--mep-accent)] font-titulo font-bold text-xs uppercase tracking-wider">
                      <Layers className="w-4 h-4" />
                      <span>{t('moodboard.sheetShadingTitle')}</span>
                    </div>
                    <p className="text-xs text-[var(--mep-text-muted)] font-medium leading-relaxed">
                      {detalles.shading_technique || t('moodboard.sheetShadingFallback')}
                    </p>
                  </div>

                  {/* Ficha 3: Color Palette */}
                  <div className="p-3.5 rounded-xl border border-[var(--mep-border)] bg-[var(--mep-bg)] shadow-xs space-y-1">
                    <div className="flex items-center gap-2 text-[var(--mep-accent)] font-titulo font-bold text-xs uppercase tracking-wider">
                      <Palette className="w-4 h-4" />
                      <span>{t('moodboard.sheetPaletteTitle')}</span>
                    </div>
                    <p className="text-xs text-[var(--mep-text-muted)] font-medium leading-relaxed">
                      {detalles.color_palette || t('moodboard.sheetPaletteFallback')}
                    </p>
                  </div>

                  {/* Ficha 4: Anatomy & Acting */}
                  <div className="p-3.5 rounded-xl border border-[var(--mep-border)] bg-[var(--mep-bg)] shadow-xs space-y-1">
                    <div className="flex items-center gap-2 text-[var(--mep-accent)] font-titulo font-bold text-xs uppercase tracking-wider">
                      <Sparkles className="w-4 h-4" />
                      <span>{t('moodboard.sheetAnatomyTitle')}</span>
                    </div>
                    <p className="text-xs text-[var(--mep-text-muted)] font-medium leading-relaxed">
                      {detalles.anatomy_acting || t('moodboard.sheetAnatomyFallback')}
                    </p>
                  </div>
                </div>

                {/* Ficha 5: Atmosphere & Backgrounds */}
                {detalles.atmosphere_backgrounds && (
                  <div className="p-3.5 rounded-xl border border-[var(--mep-border)] bg-[var(--mep-bg)] shadow-xs space-y-1">
                    <div className="flex items-center gap-2 text-[var(--mep-accent)] font-titulo font-bold text-xs uppercase tracking-wider">
                      <BookOpen className="w-4 h-4" />
                      <span>{t('moodboard.sheetAtmosphereTitle')}</span>
                    </div>
                    <p className="text-xs text-[var(--mep-text-muted)] font-medium leading-relaxed">
                      {detalles.atmosphere_backgrounds}
                    </p>
                  </div>
                )}

                {/* Prompt Tokens Inyectados */}
                {detalles.prompt_tokens && (
                  <div className="p-3 rounded-xl border border-[var(--mep-border)] bg-[var(--mep-bg)] text-[var(--mep-text)] font-mono text-[11px] leading-relaxed shadow-xs">
                    <div className="text-[var(--mep-text-muted)] font-sans font-bold text-[10px] uppercase tracking-wider mb-1 flex items-center gap-1">
                      <FileCode className="w-3.5 h-3.5 text-[var(--mep-accent)]" />
                      <span>{t('moodboard.compiledTokensLabel', { engine: motorImagenEtiqueta })}</span>
                    </div>
                    {detalles.prompt_tokens}
                  </div>
                )}
              </div>

              {/* 2. Galería de Muestras Canónicas Locales */}
              <div className="space-y-3 pt-2">
                <div className="flex items-center justify-between">
                  <h4 className="font-titulo text-sm font-black text-[var(--mep-text)] uppercase tracking-wider flex items-center gap-2">
                    <ImageIcon className="w-4 h-4 text-[var(--mep-accent)]" />
                    <span>{t('moodboard.galleryTitle', { count: referencias.length })}</span>
                  </h4>
                  <span className="text-xs text-[var(--mep-text-muted)]">
                    {t('moodboard.galleryLightboxHint')}
                  </span>
                </div>

                {referencias.length === 0 ? (
                  <div className="p-8 text-center rounded-xl border border-dashed border-[var(--mep-border)] text-[var(--mep-text-muted)] text-xs">
                    {t('moodboard.noSamplesMessage')}
                  </div>
                ) : (
                  <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-5 gap-3">
                    {referencias.map((url, idx) => (
                      <div
                        key={idx}
                        onClick={() => setImagenActivaIndex(idx)}
                        className="group relative aspect-[3/4] rounded-xl overflow-hidden border border-[var(--mep-border)] bg-[var(--mep-bg)] shadow-xs cursor-pointer hover:translate-y-[-2px] hover:border-[var(--mep-accent)] transition-all"
                      >
                        <img
                          src={obtenerUrlImagen(url)}
                          alt={t('moodboard.referenceAlt', { num: idx + 1 })}
                          className="w-full h-full object-cover group-hover:scale-105 transition-transform duration-300"
                          loading="lazy"
                        />
                        {/* Overlay al pasar el ratón */}
                        <div className="absolute inset-0 bg-black/40 opacity-0 group-hover:opacity-100 transition-opacity flex flex-col items-center justify-center gap-1 text-white">
                          <ZoomIn className="w-6 h-6 drop-shadow-md" />
                          <span className="text-[10px] font-titulo font-bold tracking-wider uppercase">
                            {t('moodboard.zoomLabel')}
                          </span>
                        </div>
                        {/* Badge de número */}
                        <span className="absolute bottom-1.5 right-1.5 px-1.5 py-0.5 rounded bg-black/80 text-white font-mono text-[9px] font-bold">
                          #{idx + 1}
                        </span>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </>
          )}
        </div>

        {/* ── Footer ── */}
        <div className="p-3 sm:p-4 border-t border-[var(--mep-border)] bg-[var(--mep-bg)] flex items-center justify-between flex-shrink-0">
          <div className="flex items-center gap-2 text-xs text-[var(--mep-text-muted)]">
            <CheckCircle2 className="w-4 h-4 text-[var(--mep-accent)] flex-shrink-0" />
            <span>{t('moodboard.footerActiveNote')}</span>
          </div>
          <button
            onClick={onClose}
            className="py-2 px-5 rounded-xl border border-[var(--mep-border)] bg-[var(--mep-surface)] hover:border-[var(--mep-accent)] font-titulo font-bold text-xs text-[var(--mep-text)] transition-all cursor-pointer"
          >
            {t('moodboard.closeBtn')}
          </button>
        </div>
      </div>

      {/* ── LIGHTBOX / ZOOM OVERLAY ── */}
      {imagenActivaIndex !== null && referencias[imagenActivaIndex] && (
        <div
          className="fixed inset-0 z-[10000] bg-black/92 backdrop-blur-md flex flex-col items-center justify-between p-4 sm:p-6 animate-in fade-in duration-200"
          onClick={() => setImagenActivaIndex(null)}
        >
          {/* Barra superior de Lightbox */}
          <div
            className="w-full max-w-5xl flex items-center justify-between text-white z-10"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-center gap-3">
              <span className="font-titulo font-bold text-sm sm:text-base">
                {localizedStyleName}
              </span>
              <span className="font-mono text-xs px-2.5 py-0.5 rounded-full bg-white/20">
                {imagenActivaIndex + 1} / {referencias.length}
              </span>
            </div>
            <button
              onClick={() => setImagenActivaIndex(null)}
              className="w-10 h-10 rounded-full bg-white/10 hover:bg-red-500 flex items-center justify-center text-white transition-colors cursor-pointer"
              title={t('moodboard.closeEscTooltip')}
            >
              <X className="w-6 h-6" />
            </button>
          </div>

          {/* Imagen central ampliada con controles prev/next */}
          <div
            className="relative flex-1 w-full max-w-5xl flex items-center justify-center p-2"
            onClick={(e) => e.stopPropagation()}
          >
            {referencias.length > 1 && (
              <button
                onClick={() =>
                  setImagenActivaIndex((prev) =>
                    prev === 0 ? referencias.length - 1 : prev - 1
                  )
                }
                className="absolute left-2 sm:left-4 z-10 w-11 h-11 rounded-full bg-black/60 hover:bg-black/90 border border-white/30 text-white flex items-center justify-center shadow-lg transition-transform hover:scale-110 cursor-pointer"
                title={t('moodboard.prevTooltip')}
              >
                <ChevronLeft className="w-6 h-6" />
              </button>
            )}

            <img
              src={obtenerUrlImagen(referencias[imagenActivaIndex])}
              alt={t('moodboard.referenceAlt', { num: imagenActivaIndex + 1 })}
              className="max-h-[82vh] max-w-full object-contain rounded-xl border-2 border-white/20 shadow-2xl"
            />

            {referencias.length > 1 && (
              <button
                onClick={() =>
                  setImagenActivaIndex((prev) => (prev + 1) % referencias.length)
                }
                className="absolute right-2 sm:right-4 z-10 w-11 h-11 rounded-full bg-black/60 hover:bg-black/90 border border-white/30 text-white flex items-center justify-center shadow-lg transition-transform hover:scale-110 cursor-pointer"
                title={t('moodboard.nextTooltip')}
              >
                <ChevronRight className="w-6 h-6" />
              </button>
            )}
          </div>

          {/* Barra inferior */}
          <div
            className="text-center text-xs text-white/70 font-medium py-1"
            onClick={(e) => e.stopPropagation()}
          >
            {t('moodboard.keyboardNavHint')}
          </div>
        </div>
      )}
    </div>
  )
}
