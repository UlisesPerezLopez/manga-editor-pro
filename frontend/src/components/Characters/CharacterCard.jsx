// CharacterCard.jsx
// Tarjeta entintada de personaje para MEP — Manga Editor Pro con renderizado de avatar y acciones rápidas.

import { Pencil, Trash2, Sparkles, Image, Shield, Users, Eye, RefreshCw, Dna } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { getRoleBadge, getDefaultAvatar } from '../../assets/avatars'
import { obtenerUrlImagen } from '../../services/api'
import useAiStore from '../../store/aiStore'

const CONFIG_ROL = {
  protagonista:   { bg: 'bg-[var(--mep-bg)] text-[var(--mep-accent)] border-[var(--mep-accent)]', labelKey: 'characters.roles.protagonista' },
  coprotagonista: { bg: 'bg-[var(--mep-bg)] text-[var(--mep-text)] border-[var(--mep-border)]',   labelKey: 'characters.roles.coprotagonista' },
  antagonista:    { bg: 'bg-red-500/10 text-red-600 dark:text-red-300 border-red-500/40',          labelKey: 'characters.roles.antagonista' },
  rival:          { bg: 'bg-[var(--mep-bg)] text-[var(--mep-text)] border-[var(--mep-border)]',   labelKey: 'characters.roles.rival' },
  mentor:         { bg: 'bg-[var(--mep-ai-bg)] text-[var(--mep-ai-text)] border-[var(--mep-ai-border)]', labelKey: 'characters.roles.mentor' },
  apoyo:          { bg: 'bg-[var(--mep-bg)] text-[var(--mep-text)] border-[var(--mep-border)]',   labelKey: 'characters.roles.apoyo' },
  secundario:     { bg: 'bg-[var(--mep-bg)] text-[var(--mep-text-muted)] border-[var(--mep-border)]', labelKey: 'characters.roles.secundario' },
}

export default function CharacterCard({
  personaje,
  onEditar,
  onGenerarRetrato,
  onEliminar,
  onCalibrarAdn,
  calibrando = false
}) {
  const { t } = useTranslation()
  const { aiMode, providerMode } = useAiStore()
  const esLocal = providerMode === 'local' || aiMode === 'local'
  const rol = (personaje.rol || 'secundario').toLowerCase()
  const configRol = CONFIG_ROL[rol] || CONFIG_ROL.secundario
  const rolLabel = t(configRol.labelKey)

  const rawAvatar = personaje.avatar_url || personaje.avatar || personaje.imagen_url || null
  const avatarSrc = rawAvatar ? obtenerUrlImagen(rawAvatar) : getDefaultAvatar(rol)

  return (
    <div className="border border-[var(--mep-border)] rounded-xl p-4 bg-[var(--mep-surface)] text-[var(--mep-text)] shadow-xs hover:border-[var(--mep-accent)] transition-all flex flex-col justify-between group">
      
      <div>
        {/* Cabecera: Avatar, Nombre y Rol */}
        <div className="flex items-start gap-3 pb-3 border-b border-[var(--mep-border)]">
          
          {/* Avatar del Personaje */}
          <div className="relative w-14 h-14 rounded-xl overflow-hidden border border-[var(--mep-border)] bg-[var(--mep-bg)] flex-shrink-0 group-hover:scale-105 transition-transform">
            <img
              src={avatarSrc}
              alt={personaje.nombre}
              className="w-full h-full object-cover"
              onError={(e) => {
                e.target.onerror = null
                e.target.src = getDefaultAvatar(rol)
              }}
            />
            {personaje.avatar_url && (
              <div className="absolute bottom-0 inset-x-0 bg-[var(--mep-accent)] text-[var(--mep-accent-text)] text-[8px] font-bold text-center py-0.5 uppercase font-mono">
                {t('characters.card.portraitBadge')}
              </div>
            )}
          </div>

          {/* Nombre y Badge de Rol */}
          <div className="flex-1 min-w-0">
            <h3 className="font-titulo text-base font-black text-[var(--mep-text)] truncate leading-tight">
              {personaje.nombre}
            </h3>
            <div className="flex flex-wrap items-center gap-1.5 mt-1">
              <span className={`inline-flex items-center text-[10px] px-2 py-0.5 rounded-md border font-titulo font-bold uppercase tracking-wider ${configRol.bg}`}>
                <img
                  src={getRoleBadge(rol)}
                  alt={rolLabel}
                  className="w-3.5 h-3.5 inline-block mr-1 object-contain pointer-events-none"
                />
                <span>{rolLabel}</span>
              </span>
            </div>
          </div>
        </div>

        {/* Detalles Narrativos y Físicos */}
        <div className="py-3 space-y-2 text-xs">
          {personaje.descripcion_fisica && (
            <div>
              <span className="text-[10px] font-bold uppercase tracking-wider text-[var(--mep-text-muted)] font-titulo block">
                {t('characters.card.physicalTraits')}
              </span>
              <p className="text-[var(--mep-text)] leading-relaxed line-clamp-2 font-medium">
                {personaje.descripcion_fisica}
              </p>
            </div>
          )}

          {(personaje.ropa_tipica || personaje.vestimenta) && (
            <div>
              <span className="text-[10px] font-bold uppercase tracking-wider text-[var(--mep-text-muted)] font-titulo block">
                {t('characters.card.outfit')}
              </span>
              <p className="text-[var(--mep-text)] leading-relaxed line-clamp-1 font-medium">
                {personaje.ropa_tipica || personaje.vestimenta}
              </p>
            </div>
          )}

          {personaje.personalidad && (
            <div>
              <span className="text-[10px] font-bold uppercase tracking-wider text-[var(--mep-text-muted)] font-titulo block">
                {t('characters.personality')}
              </span>
              <p className="text-[var(--mep-text)] leading-relaxed line-clamp-2 font-medium">
                {personaje.personalidad}
              </p>
            </div>
          )}

          {/* Bloque de ADN Visual Inmutable */}
          {personaje.adn_visual && (
            <div className="p-2.5 rounded-lg border border-[var(--mep-border)] bg-[var(--mep-bg)]">
              <span className="text-[10px] font-bold uppercase tracking-wider text-[var(--mep-accent)] font-titulo flex items-center gap-1">
                <Dna className="w-3 h-3" />
                <span>{esLocal ? t('characters.card.dnaLocal') : t('characters.card.dnaCloud')}</span>
              </span>
              <p className="text-[11px] text-[var(--mep-text-muted)] font-mono mt-0.5 line-clamp-2 leading-tight">
                {personaje.adn_visual}
              </p>
            </div>
          )}
        </div>

        {/* Botón de Calibración Multimodal con Visión si tiene Avatar */}
        {personaje.avatar_url && (
          <div className="pt-2">
            <button
              type="button"
              onClick={() => onCalibrarAdn?.(personaje)}
              disabled={calibrando}
              className="w-full py-2 px-3 rounded-lg border border-[var(--mep-ai-border)] bg-[var(--mep-ai-bg)] hover:opacity-90 text-[var(--mep-ai-text)] text-xs font-titulo font-bold transition-all flex items-center justify-center gap-1.5 cursor-pointer disabled:opacity-50"
              title={esLocal ? t('characters.card.calibrateTooltipLocal') : t('characters.card.calibrateTooltipCloud')}
            >
              {calibrando ? (
                <>
                  <RefreshCw className="w-3.5 h-3.5 animate-spin" />
                  <span>{t('characters.card.calibratingDna')}</span>
                </>
              ) : (
                <>
                  <Eye className="w-3.5 h-3.5 text-[var(--mep-accent)]" />
                  <span>{t('characters.modal.calibrateDnaBtn')}</span>
                </>
              )}
            </button>
          </div>
        )}
      </div>

      {/* Botonera de Acciones Entintada */}
      <div className="pt-3 border-t border-[var(--mep-border)] grid grid-cols-1 sm:grid-cols-3 gap-2">
        <button
          type="button"
          onClick={() => onEditar?.(personaje)}
          className="py-1.5 px-2 rounded-lg border border-[var(--mep-border)] bg-[var(--mep-bg)] hover:border-[var(--mep-accent)] text-[var(--mep-text)] text-xs font-titulo font-bold transition-all flex items-center justify-center gap-1 cursor-pointer"
          title={t('characters.card.editTooltip')}
        >
          <Pencil className="w-3.5 h-3.5 text-[var(--mep-accent)]" />
          <span>{t('characters.card.editBtn')}</span>
        </button>

        <button
          type="button"
          onClick={() => onGenerarRetrato?.(personaje)}
          className="py-1.5 px-2 rounded-lg border border-[var(--mep-accent)] bg-[var(--mep-accent)] hover:opacity-90 text-[var(--mep-accent-text)] text-xs font-titulo font-bold transition-all flex items-center justify-center gap-1 cursor-pointer"
          title={esLocal ? t('characters.card.portraitTooltipLocal') : t('characters.card.portraitTooltipCloud')}
        >
          <Sparkles className="w-3.5 h-3.5" />
          <span>{t('characters.card.portraitBtn')}</span>
        </button>

        <button
          type="button"
          onClick={() => onEliminar?.(personaje)}
          className="py-1.5 px-2 rounded-lg border border-red-500/40 bg-red-500/10 hover:bg-red-500/20 text-red-600 dark:text-red-300 text-xs font-titulo font-bold transition-all flex items-center justify-center gap-1 cursor-pointer"
          title={t('characters.card.deleteTooltip')}
        >
          <Trash2 className="w-3.5 h-3.5" />
          <span>{t('characters.card.deleteBtn')}</span>
        </button>
      </div>

    </div>
  )
}
