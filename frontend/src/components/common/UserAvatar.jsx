// UserAvatar.jsx
// Componente de avatar de usuario profesional con selector de avatares Manga/Anime,
// subida de avatar personalizado y menú de perfil.

import { useState, useRef, useEffect } from 'react'
import { useNavigate } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import {
  User,
  Upload,
  LogOut,
  Sparkles,
  ChevronDown,
  Check,
  Camera,
  Cpu,
  Cloud
} from 'lucide-react'
import useAuthStore from '../../store/authStore'
import useAiStore from '../../store/aiStore'
import ThemeToggle from './ThemeToggle'
import LanguageSelector from './LanguageSelector'
import MangaIcon from './MangaIcon'

// Importar catálogo oficial de 16 avatares ilustrados HD
import { HD_USER_AVATARS, DEFAULT_USER_AVATAR } from '../../assets/avatars'

const AVATARES_PREDETERMINADOS = HD_USER_AVATARS

export default function UserAvatar({ showName = true, className = '', onOpenBackup = null }) {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const { usuario, actualizarAvatar, logout } = useAuthStore()
  const { aiMode, providerMode } = useAiStore()
  const esLocal = providerMode === 'local' || aiMode === 'local'
  
  const [menuAbierto, setMenuAbierto] = useState(false)
  const [cargandoImagen, setCargandoImagen] = useState(false)
  const menuRef = useRef(null)
  const fileInputRef = useRef(null)

  // Cerrar menú al hacer clic fuera
  useEffect(() => {
    const handleClickOutside = (e) => {
      if (menuRef.current && !menuRef.current.contains(e.target)) {
        setMenuAbierto(false)
      }
    }
    if (menuAbierto) {
      document.addEventListener('mousedown', handleClickOutside)
    }
    return () => document.removeEventListener('mousedown', handleClickOutside)
  }, [menuAbierto])

  const avatarActual = usuario?.avatar_url || DEFAULT_USER_AVATAR
  const nombreMostrar = usuario?.nombre_artistico || usuario?.username || 'Mangaka'

  const handleSeleccionarPreset = async (src) => {
    setCargandoImagen(true)
    await actualizarAvatar(src)
    setCargandoImagen(false)
  }

  const handleSubirArchivo = (e) => {
    const file = e.target.files?.[0]
    if (!file) return

    if (file.size > 2 * 1024 * 1024) {
      alert('La imagen no debe superar los 2MB')
      return
    }

    const reader = new FileReader()
    reader.onload = async (event) => {
      const base64 = event.target?.result
      if (base64) {
        setCargandoImagen(true)
        await actualizarAvatar(base64)
        setCargandoImagen(false)
      }
    }
    reader.readAsDataURL(file)
  }

  const handleLogout = () => {
    logout()
    navigate('/login')
  }

  return (
    <div className={`relative ${className}`} ref={menuRef}>
      {/* Botón trigger del avatar */}
      <button
        onClick={() => setMenuAbierto(prev => !prev)}
        className="flex items-center gap-2.5 p-1 rounded-full hover:bg-rdc-card/70 transition-all group cursor-pointer border border-transparent hover:border-rdc-border"
        title={t('avatar.title') || 'Perfil de Creador'}
      >
        <div className="relative">
          <img
            src={avatarActual}
            alt={nombreMostrar}
            className="w-8 h-8 rounded-full object-cover border-2 border-rdc-accent/80 shadow-sm group-hover:scale-105 transition-transform"
          />
          {/* Badge online indicator */}
          <span className="absolute bottom-0 right-0 w-2.5 h-2.5 bg-emerald-500 border-2 border-rdc-secondary rounded-full shadow-xs" />
        </div>

        {showName && (
          <div className="hidden md:flex flex-col text-left">
            <span className="font-titulo text-xs font-semibold text-rdc-text group-hover:text-rdc-accent transition-colors leading-tight line-clamp-1">
              {nombreMostrar}
            </span>
            <span className="text-[10px] text-rdc-muted font-mono leading-none">
              {usuario?.username ? `@${usuario.username}` : 'MEP Creator'}
            </span>
          </div>
        )}
        <ChevronDown className="w-3.5 h-3.5 text-rdc-muted group-hover:text-rdc-text transition-transform duration-200" />
      </button>

      {/* Menú Desplegable Flotante */}
      {menuAbierto && (
        <div className="absolute right-0 mt-2 w-72 bg-rdc-secondary/95 backdrop-blur-md border border-rdc-border rounded-2xl shadow-2xl z-50 p-4 animate-in fade-in zoom-in-95 duration-150 transition-colors">
          
          {/* Header del perfil */}
          <div className="flex items-center gap-3 pb-3 border-b border-rdc-border mb-3">
            <div className="relative">
              <img
                src={avatarActual}
                alt={nombreMostrar}
                className="w-12 h-12 rounded-full object-cover border-2 border-rdc-accent shadow-md"
              />
              <button
                onClick={() => fileInputRef.current?.click()}
                className="absolute -bottom-1 -right-1 bg-rdc-accent hover:bg-rdc-accent-hover text-white p-1 rounded-full shadow-sm transition-transform hover:scale-110"
                title={t('avatar.uploadCustom') || 'Subir foto'}
              >
                <Camera className="w-3 h-3" />
              </button>
            </div>
            <div className="flex-1 min-w-0">
              <p className="font-titulo text-sm font-bold text-rdc-text truncate">
                {nombreMostrar}
              </p>
              <p className="text-xs text-rdc-muted truncate">{usuario?.email}</p>
              <div className="flex items-center gap-1.5 mt-1">
                {esLocal ? (
                  <span className="mep-ai-badge text-[10px] border px-1.5 py-0.5 rounded-full flex items-center gap-1 font-mono">
                    <Cpu className="w-2.5 h-2.5" /> Ollama + ComfyUI Local
                  </span>
                ) : (
                  <span className="text-[10px] bg-emerald-500/10 text-emerald-700 dark:text-emerald-400 border border-emerald-600/25 px-1.5 py-0.5 rounded-full flex items-center gap-1 font-mono">
                    <Cloud className="w-2.5 h-2.5" /> Cloud Free
                  </span>
                )}
              </div>
            </div>
          </div>

          {/* Preferencias rápidas: Tema, Idioma y Backup */}
          <div className="mb-3 pb-3 border-b border-rdc-border space-y-2.5">
            <div className="flex items-center justify-between gap-2">
              <span className="text-[11px] font-titulo font-semibold text-rdc-muted uppercase tracking-wider">
                {t('nav.theme') || 'Tema'}
              </span>
              <ThemeToggle />
            </div>
            <div className="flex items-center justify-between gap-2">
              <span className="text-[11px] font-titulo font-semibold text-rdc-muted uppercase tracking-wider">
                {t('nav.language') || 'Idioma'}
              </span>
              <LanguageSelector />
            </div>
            {onOpenBackup && (
              <button
                type="button"
                onClick={() => {
                  setMenuAbierto(false)
                  onOpenBackup()
                }}
                className="w-full py-2 px-3 bg-rdc-card hover:bg-rdc-secondary border border-rdc-border hover:border-rdc-accent rounded-xl text-xs font-titulo font-semibold text-rdc-text flex items-center justify-center gap-2 transition-colors cursor-pointer"
              >
                <MangaIcon name="backup" size={16} />
                <span>{t('backup.title') || 'Backup'}</span>
              </button>
            )}
          </div>

          {/* Selector de Avatares Manga Predeterminados */}
          <div className="mb-3">
            <p className="text-[11px] font-titulo font-semibold text-rdc-muted uppercase tracking-wider mb-2 flex items-center gap-1.5">
              <Sparkles className="w-3.5 h-3.5 text-rdc-accent" />
              {t('avatar.selectPreset') || 'Elige tu Avatar Manga'}
            </p>
            <div className="grid grid-cols-4 gap-2 max-h-60 overflow-y-auto pr-1 py-1 custom-scrollbar">
              {AVATARES_PREDETERMINADOS.map(av => {
                const esActivo = avatarActual === av.src
                return (
                  <button
                    key={av.id}
                    type="button"
                    onClick={() => handleSeleccionarPreset(av.src)}
                    className={`relative aspect-square w-full rounded-lg overflow-hidden border bg-slate-900/20 hover:scale-105 transition-transform cursor-pointer ${
                      esActivo
                        ? 'border-rdc-accent ring-2 ring-rdc-accent ring-offset-1 ring-offset-rdc-secondary shadow-sm'
                        : 'border-rdc-border hover:border-rdc-accent/70'
                    }`}
                    title={av.nombre}
                  >
                    <img
                      src={av.src}
                      alt={av.nombre}
                      className="w-full h-full object-cover rounded-lg"
                      loading="lazy"
                    />
                    {esActivo && (
                      <div className="absolute inset-0 bg-rdc-accent/25 flex items-center justify-center">
                        <Check className="w-4 h-4 text-white drop-shadow-[0_1px_2px_rgba(0,0,0,0.85)] stroke-[3]" />
                      </div>
                    )}
                  </button>
                )
              })}
            </div>
          </div>

          {/* Input oculto para subir archivo */}
          <input
            ref={fileInputRef}
            type="file"
            accept="image/png, image/jpeg, image/webp"
            onChange={handleSubirArchivo}
            className="hidden"
          />

          {/* Botón de subir avatar propio */}
          <button
            onClick={() => fileInputRef.current?.click()}
            disabled={cargandoImagen}
            className="w-full py-2 px-3 bg-rdc-card hover:bg-rdc-secondary border border-rdc-border hover:border-rdc-accent rounded-xl text-xs font-titulo font-semibold text-rdc-text flex items-center justify-center gap-2 transition-all duration-200 mb-2 shadow-xs cursor-pointer"
          >
            <Upload className="w-3.5 h-3.5 text-rdc-accent" />
            {cargandoImagen ? 'Actualizando...' : (t('avatar.uploadCustom') || 'Subir Avatar Propio')}
          </button>

          {/* Separador */}
          <div className="h-px bg-rdc-border my-2" />

          {/* Cerrar Sesión */}
          <button
            onClick={handleLogout}
            className="w-full py-2 px-3 hover:bg-rdc-error/15 text-rdc-muted hover:text-rdc-error rounded-xl text-xs font-titulo font-semibold flex items-center gap-2 transition-colors cursor-pointer"
          >
            <LogOut className="w-3.5 h-3.5" />
            {t('avatar.logout') || 'Cerrar Sesión'}
          </button>
        </div>
      )}
    </div>
  )
}
