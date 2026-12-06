// RandomStyleRoulette.jsx
// Tarjeta central tipo Escudo/Medallón con ruleta de desaceleración progresiva conectada a tokens --mep-*.

import { useState, useEffect, useRef, useMemo } from 'react'
import { useTranslation } from 'react-i18next'
import {
  Dices,
  Sparkles,
  RotateCcw,
  CheckCircle2,
  Shield,
  HelpCircle,
} from 'lucide-react'
import { LEGENDARY_STYLES } from '../../data/stylePresets'

// Curva de desaceleración progresiva (~3.06s totales: 45ms → 500ms)
const DECELERATION_DELAYS = [
  45, 45, 45, 45, 50, 55, 60, 65, 75, 85,
  95, 115, 140, 165, 200, 240, 300, 360, 430, 500,
]

const SCHOOL_I18N_KEY = {
  manga: 'manga',
  europeo: 'european',
  americano: 'american',
}

export default function RandomStyleRoulette({
  estiloSeleccionado = null,
  onEstiloSorteado,
  onGirandoChange,
  estilos = LEGENDARY_STYLES,
}) {
  const { t } = useTranslation()
  const [girando, setGirando] = useState(false)
  const [estiloEnCurso, setEstiloEnCurso] = useState(null)
  const [pulsoConfirmacion, setPulsoConfirmacion] = useState(false)

  const timerRef = useRef(null)
  const pulseTimerRef = useRef(null)
  const ultimoGanadorRef = useRef(estiloSeleccionado)

  useEffect(() => {
    ultimoGanadorRef.current = estiloSeleccionado
  }, [estiloSeleccionado])

  useEffect(() => {
    return () => {
      if (timerRef.current) clearTimeout(timerRef.current)
      if (pulseTimerRef.current) clearTimeout(pulseTimerRef.current)
    }
  }, [])

  const estiloGanador = useMemo(() => {
    if (!estiloSeleccionado) return null
    return estilos.find((s) => s.id === estiloSeleccionado) || null
  }, [estiloSeleccionado, estilos])

  const estiloMostrado = girando ? estiloEnCurso : estiloGanador

  const iniciarSorteo = () => {
    if (girando || !estilos || estilos.length === 0) return

    if (timerRef.current) clearTimeout(timerRef.current)
    if (pulseTimerRef.current) clearTimeout(pulseTimerRef.current)

    setPulsoConfirmacion(false)
    setGirando(true)
    onGirandoChange?.(true)
    onEstiloSorteado?.(null)

    const candidatos = estilos.length > 1
      ? estilos.filter((s) => s.id !== ultimoGanadorRef.current)
      : estilos
    const ganador = candidatos[Math.floor(Math.random() * candidatos.length)]

    const totalPasos = DECELERATION_DELAYS.length
    const secuencia = []
    let prevId = ultimoGanadorRef.current

    for (let i = 0; i < totalPasos - 1; i++) {
      const pool = estilos.filter((s) => s.id !== prevId && (i < totalPasos - 2 || s.id !== ganador.id))
      const pick = pool[Math.floor(Math.random() * pool.length)] || estilos[i % estilos.length]
      secuencia.push(pick)
      prevId = pick.id
    }
    secuencia.push(ganador)

    const avanzarPaso = (idx) => {
      const actual = secuencia[idx]
      setEstiloEnCurso(actual)

      if (idx >= secuencia.length - 1) {
        setGirando(false)
        onGirandoChange?.(false)
        ultimoGanadorRef.current = ganador.id
        onEstiloSorteado?.(ganador.id)
        setPulsoConfirmacion(true)
        pulseTimerRef.current = setTimeout(() => {
          setPulsoConfirmacion(false)
        }, 1200)
        return
      }

      timerRef.current = setTimeout(() => {
        avanzarPaso(idx + 1)
      }, DECELERATION_DELAYS[idx])
    }

    avanzarPaso(0)
  }

  const getLocalizedMeta = (styleObj) => {
    if (!styleObj) return { name: '', subtitle: '', schoolLabel: '' }
    const cleanId = (styleObj.id || '').replace('aleatorio_', '').replace('legendario_', '')
    const name = t(`legendaryStyles.${cleanId}.name`, { defaultValue: styleObj.name })
    const subtitle = t(`legendaryStyles.${cleanId}.subtitle`, {
      defaultValue: styleObj.subtitle || styleObj.descripcion || '',
    })
    const schoolKey = SCHOOL_I18N_KEY[styleObj.school] || 'manga'
    const schoolLabel = t(`styleSelector.${schoolKey}`, { defaultValue: styleObj.school || '' })
    return { name, subtitle, schoolLabel }
  }

  const metaMostrada = getLocalizedMeta(estiloMostrado)
  const hayGanador = !girando && Boolean(estiloGanador)

  return (
    <div className="w-full flex flex-col items-center py-2">
      {/* Cabecera contextual */}
      <div className="text-center mb-4">
        <p
          className="text-xs font-titulo font-bold uppercase tracking-widest"
          style={{ color: 'var(--mep-accent)' }}
        >
          {t('newProject.randomRoulette.sectionTitle')}
        </p>
      </div>

      {/* ── TARJETA CENTRAL TIPO ESCUDO ROBUSTO ── */}
      <div
        className={`relative w-full max-w-md rounded-2xl p-6 sm:p-7 transition-all duration-300 overflow-hidden select-none shadow-xl ${
          pulsoConfirmacion ? 'scale-[1.02]' : ''
        }`}
        style={{
          backgroundColor: 'var(--mep-surface)',
          borderColor: hayGanador ? 'var(--mep-accent)' : 'var(--mep-border)',
          borderWidth: 'var(--mep-border-width, 1px)',
          borderStyle: 'solid',
          borderRadius: 'var(--mep-radius-card, 16px)',
          boxShadow: pulsoConfirmacion
            ? '0 0 0 3px color-mix(in srgb, var(--mep-accent) 45%, transparent), 0 18px 35px -12px rgba(0,0,0,0.35)'
            : hayGanador
              ? '0 0 0 2px color-mix(in srgb, var(--mep-accent) 28%, transparent), 0 14px 30px -12px rgba(0,0,0,0.28)'
              : '0 14px 30px -12px rgba(0,0,0,0.22)',
        }}
      >
        {/* Marco interior decorativo */}
        <div
          className="pointer-events-none absolute inset-2.5 rounded-xl border"
          style={{
            borderColor: hayGanador
              ? 'color-mix(in srgb, var(--mep-accent) 35%, transparent)'
              : 'color-mix(in srgb, var(--mep-border) 60%, transparent)',
          }}
        />

        {/* Resplandor superior ambiental */}
        <div
          className="pointer-events-none absolute -top-16 left-1/2 -translate-x-1/2 w-56 h-32 rounded-full blur-3xl transition-opacity duration-500"
          style={{
            backgroundColor: 'var(--mep-accent)',
            opacity: hayGanador || girando ? 0.22 : 0.12,
          }}
        />

        <div className="relative z-10 flex flex-col items-center text-center min-h-[270px] justify-between">
          {/* Insignia superior del Escudo */}
          <div className="mb-3">
            {hayGanador ? (
              <span
                className={`inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-[11px] font-titulo font-black uppercase tracking-wider border shadow-sm ${
                  pulsoConfirmacion ? 'animate-pulse' : ''
                }`}
                style={{
                  backgroundColor: 'var(--mep-accent)',
                  borderColor: 'var(--mep-accent)',
                  color: 'var(--mep-accent-text)',
                }}
              >
                <CheckCircle2 className="w-3.5 h-3.5" />
                <span>{t('newProject.randomRoulette.selectedBadge')}</span>
              </span>
            ) : girando ? (
              <span
                className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-[11px] font-titulo font-bold uppercase tracking-wider border animate-pulse"
                style={{
                  backgroundColor: 'color-mix(in srgb, var(--mep-accent) 18%, var(--mep-bg))',
                  borderColor: 'var(--mep-accent)',
                  color: 'var(--mep-text)',
                }}
              >
                <Sparkles className="w-3.5 h-3.5 animate-spin" style={{ color: 'var(--mep-accent)' }} />
                <span>{t('newProject.randomRoulette.spinning')}</span>
              </span>
            ) : (
              <span
                className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-[11px] font-titulo font-bold uppercase tracking-wider border"
                style={{
                  backgroundColor: 'var(--mep-bg)',
                  borderColor: 'var(--mep-border)',
                  color: 'var(--mep-text-muted)',
                }}
              >
                <Shield className="w-3.5 h-3.5" style={{ color: 'var(--mep-accent)' }} />
                <span>{t('newProject.randomRoulette.shieldBadge')}</span>
              </span>
            )}
          </div>

          {/* ── CONTENIDO CENTRAL DEL ESCUDO ── */}
          {!estiloMostrado ? (
            <div className="flex-1 flex flex-col items-center justify-center py-3 space-y-4">
              <div
                className="relative w-24 h-24 rounded-full border-2 flex items-center justify-center shadow-inner"
                style={{
                  backgroundColor: 'var(--mep-bg)',
                  borderColor: 'var(--mep-accent)',
                  color: 'var(--mep-accent)',
                }}
              >
                <Dices className="w-11 h-11" />
                <span
                  className="absolute -top-1 -right-1 w-7 h-7 rounded-full border-2 flex items-center justify-center"
                  style={{
                    backgroundColor: 'var(--mep-accent)',
                    borderColor: 'var(--mep-surface)',
                    color: 'var(--mep-accent-text)',
                  }}
                >
                  <HelpCircle className="w-4 h-4" />
                </span>
              </div>

              <div className="space-y-1 max-w-xs">
                <h3 className="font-titulo font-black text-lg" style={{ color: 'var(--mep-text)' }}>
                  {t('newProject.randomRoulette.idleTitle')}
                </h3>
                <p className="text-xs font-titulo leading-relaxed" style={{ color: 'var(--mep-text-muted)' }}>
                  {t('newProject.randomRoulette.idlePrompt')}
                </p>
              </div>
            </div>
          ) : (
            <div className="flex-1 flex flex-col items-center justify-center py-2 space-y-3 w-full">
              <div
                className={`relative w-24 h-24 rounded-2xl border-2 p-2 flex items-center justify-center transition-transform duration-150 ${
                  hayGanador ? 'shadow-md scale-105' : ''
                }`}
                style={{
                  backgroundColor: 'var(--mep-bg)',
                  borderColor: hayGanador ? 'var(--mep-accent)' : 'var(--mep-border)',
                }}
              >
                <img
                  src={estiloMostrado.icon}
                  alt={metaMostrada.name}
                  className="w-full h-full object-contain drop-shadow-sm"
                  onError={(e) => {
                    e.target.onerror = null
                    e.target.src = '/assets/legendary_styles/shonen_legendario.png'
                  }}
                />
              </div>

              <div className="space-y-1.5 px-2">
                <h3 className="font-titulo font-black text-xl leading-tight transition-all" style={{ color: 'var(--mep-text)' }}>
                  {metaMostrada.name}
                </h3>

                {metaMostrada.schoolLabel && (
                  <span
                    className="inline-block text-[10px] font-mono font-bold uppercase tracking-wider px-2.5 py-0.5 rounded-full border"
                    style={{
                      backgroundColor: 'color-mix(in srgb, var(--mep-accent) 14%, var(--mep-bg))',
                      borderColor: 'color-mix(in srgb, var(--mep-accent) 45%, transparent)',
                      color: 'var(--mep-accent)',
                    }}
                  >
                    {metaMostrada.schoolLabel}
                  </span>
                )}

                {hayGanador && metaMostrada.subtitle && (
                  <p className="text-xs font-titulo leading-relaxed max-w-xs mx-auto pt-1" style={{ color: 'var(--mep-text-muted)' }}>
                    {metaMostrada.subtitle}
                  </p>
                )}
              </div>
            </div>
          )}

          {/* Botón central principal */}
          {!hayGanador && (
            <button
              type="button"
              onClick={iniciarSorteo}
              disabled={girando}
              className="mt-3 w-full py-3 px-5 rounded-xl font-titulo font-black text-sm tracking-wide flex items-center justify-center gap-2 transition-all cursor-pointer disabled:opacity-60 disabled:cursor-not-allowed shadow-md hover:brightness-105 active:translate-y-0.5"
              style={{
                backgroundColor: 'var(--mep-accent)',
                color: 'var(--mep-accent-text)',
                borderColor: 'var(--mep-accent)',
                borderWidth: 'var(--mep-border-width, 1px)',
                borderStyle: 'solid',
              }}
            >
              <Dices className={`w-5 h-5 ${girando ? 'animate-spin' : ''}`} />
              <span>
                {girando
                  ? t('newProject.randomRoulette.spinning')
                  : t('newProject.randomRoulette.rollBtn')}
              </span>
            </button>
          )}
        </div>
      </div>

      {/* Botón secundario "Volver a jugar" */}
      {hayGanador && (
        <div className="mt-4 flex flex-col items-center gap-2">
          <button
            type="button"
            onClick={iniciarSorteo}
            disabled={girando}
            className="px-4 py-2 rounded-xl text-xs font-titulo font-bold flex items-center gap-2 transition-all cursor-pointer disabled:opacity-50 hover:brightness-95 shadow-sm"
            style={{
              backgroundColor: 'var(--mep-surface)',
              borderColor: 'var(--mep-border)',
              borderWidth: 'var(--mep-border-width, 1px)',
              borderStyle: 'solid',
              color: 'var(--mep-accent)',
            }}
          >
            <RotateCcw className="w-3.5 h-3.5" />
            <Dices className="w-3.5 h-3.5" />
            <span>{t('newProject.randomRoulette.playAgainBtn')}</span>
          </button>
        </div>
      )}
    </div>
  )
}
