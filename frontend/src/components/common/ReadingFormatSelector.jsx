// ReadingFormatSelector.jsx
// Selector de formato de lectura (Manga vs Cómic Occidental) conectado a tokens semánticos --mep-*.

import React from 'react'
import { useTranslation } from 'react-i18next'
import formatoJpManga from '../../assets/icons/formato_jp_manga.png'
import formatoOccidental from '../../assets/icons/formato_occidental.png'

export default function ReadingFormatSelector({
  value = 'manga',
  onChange,
  compact = false,
}) {
  const { t } = useTranslation()
  const activoManga = value === 'manga'
  const activoOccidental = value === 'occidental'

  const getOptionStyle = (activo) => ({
    backgroundColor: activo
      ? 'color-mix(in srgb, var(--mep-accent) 14%, var(--mep-surface))'
      : 'var(--mep-surface)',
    borderColor: activo ? 'var(--mep-accent)' : 'var(--mep-border)',
    borderWidth: 'var(--mep-border-width, 1px)',
    borderStyle: 'solid',
    color: 'var(--mep-text)',
    boxShadow: activo ? '0 0 0 1px color-mix(in srgb, var(--mep-accent) 35%, transparent)' : undefined,
  })

  if (compact) {
    return (
      <div className="grid grid-cols-2 gap-1.5">
        <button
          type="button"
          id="reading-format-manga"
          name="reading-format"
          onClick={() => onChange && onChange('manga')}
          title={t('readingFormat.rightToLeft') || 'Derecha → Izquierda'}
          style={getOptionStyle(activoManga)}
          className={`rounded-xl px-2.5 py-2 text-left transition-all duration-150 cursor-pointer select-none flex items-center justify-center gap-1.5 hover:brightness-95 ${
            activoManga ? 'font-bold shadow-xs' : 'opacity-90 hover:opacity-100'
          }`}
        >
          <img src={formatoJpManga} alt="Manga" className="w-4 h-4 object-contain shrink-0" />
          <span className="text-xs font-titulo truncate">{t('readingFormat.manga') || 'Manga'}</span>
        </button>

        <button
          type="button"
          id="reading-format-western"
          name="reading-format"
          onClick={() => onChange && onChange('occidental')}
          title={t('readingFormat.leftToRight') || 'Izquierda → Derecha'}
          style={getOptionStyle(activoOccidental)}
          className={`rounded-xl px-2.5 py-2 text-left transition-all duration-150 cursor-pointer select-none flex items-center justify-center gap-1.5 hover:brightness-95 ${
            activoOccidental ? 'font-bold shadow-xs' : 'opacity-90 hover:opacity-100'
          }`}
        >
          <img src={formatoOccidental} alt="Occidental" className="w-4 h-4 object-contain shrink-0" />
          <span className="text-xs font-titulo truncate">{t('readingFormat.western') || 'Occidental'}</span>
        </button>
      </div>
    )
  }

  return (
    <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
      {/* Opción Manga (Derecha → Izquierda) */}
      <button
        type="button"
        id="reading-format-manga"
        name="reading-format"
        onClick={() => onChange && onChange('manga')}
        style={getOptionStyle(activoManga)}
        className={`rounded-xl p-4 text-left transition-all duration-200 cursor-pointer select-none hover:brightness-95 ${
          activoManga ? 'shadow-sm' : 'opacity-90 hover:opacity-100'
        }`}
      >
        <div className="flex items-center gap-2 mb-1">
          <img
            src={formatoJpManga}
            alt={t('readingFormat.manga') || 'Manga'}
            className="w-6 h-6 object-contain drop-shadow-xs flex-shrink-0"
          />
          <span className="inline-flex items-center justify-center w-6 h-4 overflow-hidden rounded-[3px] border border-slate-900 shadow-xs bg-white flex-shrink-0">
            <span className="w-2.5 h-2.5 rounded-full bg-[#BC002D]"></span>
          </span>
          <span className="font-bold text-sm" style={{ color: 'var(--mep-text)' }}>
            {t('readingFormat.manga') || 'Manga'}
          </span>
        </div>
        <p className="text-xs" style={{ color: 'var(--mep-text-muted)' }}>
          {t('readingFormat.rightToLeft') || t('readingFormat.mangaDesc') || 'Derecha → Izquierda'}
        </p>
      </button>

      {/* Opción Occidental (Izquierda → Derecha) */}
      <button
        type="button"
        id="reading-format-western"
        name="reading-format"
        onClick={() => onChange && onChange('occidental')}
        style={getOptionStyle(activoOccidental)}
        className={`rounded-xl p-4 text-left transition-all duration-200 cursor-pointer select-none hover:brightness-95 ${
          activoOccidental ? 'shadow-sm' : 'opacity-90 hover:opacity-100'
        }`}
      >
        <div className="flex items-center gap-2 mb-1">
          <img
            src={formatoOccidental}
            alt={t('readingFormat.western') || 'Occidental'}
            className="w-6 h-6 object-contain drop-shadow-xs flex-shrink-0"
          />
          <span className="text-base leading-none flex-shrink-0">🌍</span>
          <span className="font-bold text-sm" style={{ color: 'var(--mep-text)' }}>
            {t('readingFormat.western') || 'Occidental'}
          </span>
        </div>
        <p className="text-xs" style={{ color: 'var(--mep-text-muted)' }}>
          {t('readingFormat.leftToRight') || t('readingFormat.westernDesc') || 'Izquierda → Derecha'}
        </p>
      </button>
    </div>
  )
}
