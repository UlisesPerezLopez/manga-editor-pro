// OnlineBadge.jsx
// Indicador visual discreto del estado de conectividad (Online / Offline) con Lucide React y sincronización con IndexedDB.

import { useState, useEffect } from 'react'
import { useTranslation } from 'react-i18next'
import { Wifi, WifiOff, RefreshCw } from 'lucide-react'
import {
  contarBorradoresPendientes,
  sincronizarBorradoresConServidor
} from '../../services/indexedDbService'
import { chaptersAPI } from '../../services/api'
import { useTheme } from '../../context/ThemeContext'

export default function OnlineBadge() {
  const { t } = useTranslation()
  const { isDark } = useTheme()
  const [estaOnline, setEstaOnline] = useState(
    typeof navigator !== 'undefined' ? navigator.onLine : true
  )
  const [borradoresPendientes, setBorradoresPendientes] = useState(0)
  const [sincronizando, setSincronizando] = useState(false)

  const actualizarConteoPendientes = async () => {
    try {
      const num = await contarBorradoresPendientes()
      setBorradoresPendientes(num)
    } catch {
      setBorradoresPendientes(0)
    }
  }

  const ejecutarSincronizacion = async () => {
    if (!navigator.onLine || sincronizando) return
    setSincronizando(true)
    try {
      await sincronizarBorradoresConServidor(async (idProyecto, idPagina, canvasJSON) => {
        await chaptersAPI.guardarCanvas(idProyecto, idPagina, {
          canvas_json: canvasJSON,
          layout_template: 'custom'
        })
      })
      await actualizarConteoPendientes()
    } catch (err) {
      console.error('Error durante sincronización manual:', err)
    } finally {
      setSincronizando(false)
    }
  }

  useEffect(() => {
    const handleOnline = () => {
      setEstaOnline(true)
      ejecutarSincronizacion()
    }
    const handleOffline = () => setEstaOnline(false)

    window.addEventListener('online', handleOnline)
    window.addEventListener('offline', handleOffline)
    window.addEventListener('mep:draft-saved', actualizarConteoPendientes)
    window.addEventListener('mep:online-sync-requested', ejecutarSincronizacion)

    actualizarConteoPendientes()

    const interval = setInterval(actualizarConteoPendientes, 20000)

    return () => {
      window.removeEventListener('online', handleOnline)
      window.removeEventListener('offline', handleOffline)
      window.removeEventListener('mep:draft-saved', actualizarConteoPendientes)
      window.removeEventListener('mep:online-sync-requested', ejecutarSincronizacion)
      clearInterval(interval)
    }
  }, [])

  return (
    <div className="flex items-center gap-1.5 font-titulo text-xs select-none">
      {estaOnline ? (
        borradoresPendientes > 0 ? (
          <button
            onClick={ejecutarSincronizacion}
            disabled={sincronizando}
            className={`flex items-center gap-1.5 px-2.5 py-1 rounded-xl font-bold border shadow-xs transition-all cursor-pointer ${
              isDark
                ? 'text-amber-300 bg-amber-950/50 border-amber-500/40 hover:bg-amber-900/50'
                : 'text-amber-950 bg-amber-100/90 border-amber-400/80 hover:bg-amber-200/90'
            }`}
            title={`${borradoresPendientes} borradores locales guardados. Haz clic para sincronizar.`}
          >
            <RefreshCw className={`w-3 h-3 ${sincronizando ? 'animate-spin' : ''}`} />
            <span className="font-semibold hidden sm:inline text-[11px]">
              {sincronizando ? (t('offline.syncing') || 'Sincronizando...') : (t('offline.pendingDrafts', { count: borradoresPendientes }) || `${borradoresPendientes} ${borradoresPendientes === 1 ? 'borrador pendiente' : 'borradores pendientes'}`)}
            </span>
          </button>
        ) : (
          <div
            className={`flex items-center gap-1.5 px-2.5 py-1 rounded-xl border ${
              isDark
                ? 'bg-emerald-950/60 text-emerald-300 border-emerald-800/60'
                : 'bg-[#E3EFEA] border-[#BBD6CA] text-[#1D5241]'
            }`}
            title="Conexión en línea y datos sincronizados"
          >
            <Wifi className={`w-3 h-3 ${isDark ? 'text-emerald-400' : 'text-[#1D5241]'}`} />
            <span className="font-semibold hidden md:inline text-[11px]">
              {t('offline.online') || 'Online'}
            </span>
          </div>
        )
      ) : (
        <div
          className="flex items-center gap-1.5 px-2.5 py-1 rounded-xl bg-amber-950/60 border border-amber-500/50 text-amber-200 animate-pulse-soft"
          title={t('offline.offlineDesc') || 'Modo desconectado (Offline)'}
        >
          <WifiOff className="w-3 h-3 text-amber-400" />
          <span className="font-semibold text-[11px]">
            {t('offline.offline') || 'Offline'}
          </span>
          {borradoresPendientes > 0 && (
            <span className="text-[10px] bg-amber-900/80 px-1.5 py-0.2 rounded font-mono">
              {borradoresPendientes}
            </span>
          )}
        </div>
      )}
    </div>
  )
}
