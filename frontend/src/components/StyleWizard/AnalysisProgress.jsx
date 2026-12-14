// AnalysisProgress.jsx
// Muestra el progreso del análisis de imágenes con Visión IA.
// Simula pasos visuales mientras el backend procesa.

import { useState, useEffect } from 'react'
import { useTranslation } from 'react-i18next'

const PASOS_KEYS = [
  { emoji: '📤', key: 'styleWizard.progress.step1' },
  { emoji: '🎨', key: 'styleWizard.progress.step2' },
  { emoji: '✏️', key: 'styleWizard.progress.step3' },
  { emoji: '👤', key: 'styleWizard.progress.step4' },
  { emoji: '🧠', key: 'styleWizard.progress.step5' },
  { emoji: '⚗️', key: 'styleWizard.progress.step6' },
  { emoji: '✅', key: 'styleWizard.progress.step7' },
]

export default function AnalysisProgress({ numImagenes }) {
  const { t } = useTranslation()
  const [pasoActual, setPasoActual] = useState(0)

  useEffect(() => {
    // Avanzar un paso cada ~8 segundos (el análisis tarda 30-90s)
    const intervalo = setInterval(() => {
      setPasoActual(prev => {
        if (prev < PASOS_KEYS.length - 1) return prev + 1
        return prev
      })
    }, 8000)

    return () => clearInterval(intervalo)
  }, [])

  return (
    <div className="py-6 space-y-6">
      {/* Animación central */}
      <div className="text-center">
        <div className="text-5xl mb-4 animate-pulse-soft">
          {PASOS_KEYS[pasoActual].emoji}
        </div>
        <p className="font-titulo text-lg text-rdc-text font-semibold">
          {t('styleWizard.progress.title')}
        </p>
        <p className="text-rdc-muted text-sm mt-1">
          {t('styleWizard.progress.processing', { count: numImagenes })}
        </p>
      </div>

      {/* Barra de progreso */}
      <div className="bg-rdc-card rounded-full h-2">
        <div
          className="bg-rdc-accent h-2 rounded-full transition-all duration-1000"
          style={{ width: `${((pasoActual + 1) / PASOS_KEYS.length) * 100}%` }}
        />
      </div>

      {/* Lista de pasos */}
      <div className="space-y-2">
        {PASOS_KEYS.map((paso, index) => (
          <div
            key={index}
            className={`flex items-center gap-3 py-2 px-3 rounded-lg
                        transition-all duration-300
                        ${index === pasoActual
                          ? 'bg-rdc-accent bg-opacity-10 border border-rdc-accent border-opacity-30'
                          : index < pasoActual
                            ? 'opacity-60'
                            : 'opacity-30'
                        }`}
          >
            <span className="text-lg">
              {index < pasoActual ? '✅' : paso.emoji}
            </span>
            <p className={`text-sm ${
              index === pasoActual ? 'text-rdc-accent font-semibold' : 'text-rdc-muted'
            }`}>
              {t(paso.key)}
            </p>
          </div>
        ))}
      </div>

      <p className="text-rdc-muted text-xs text-center">
        {t('styleWizard.progress.waitHint')}
      </p>
    </div>
  )
}