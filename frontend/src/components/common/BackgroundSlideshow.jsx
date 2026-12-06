// BackgroundSlideshow.jsx
// Slideshow unificado y persistente de fondos de pantalla con doble capa, precarga en memoria,
// sangrado de bordes (inset-[-8px]), desenfoque sutil en reposo (2.5px) y transición blur-crossfade (1600ms).

import { useState, useEffect, useRef } from 'react'
import useThemeStore, { esTemaAtelier } from '../../store/themeStore'

// Carga dinámica nativa de Vite de todos los fondos optimizados en assets/backgrounds/
const bgModules = import.meta.glob('../../assets/backgrounds/*.{webp,png,jpg,jpeg}', {
  eager: true,
  import: 'default',
})
const BACKGROUND_IMAGES = Object.values(bgModules)

const TRANSITION_STYLE = 'opacity 1600ms ease-in-out, filter 1600ms ease-in-out'

export default function BackgroundSlideshow({
  imagenes = [],
  images = [],
  intervalo = 17000,
  overlayClassName = '',
}) {
  const { tema } = useThemeStore()
  const esAtelier = esTemaAtelier(tema)

  const listaRaw = (imagenes && imagenes.length > 0) ? imagenes : images
  const listaImagenes = (listaRaw && listaRaw.length > 0) ? listaRaw : BACKGROUND_IMAGES

  // Selección inicial aleatoria
  const initialIndexRef = useRef(
    listaImagenes.length > 0 ? Math.floor(Math.random() * listaImagenes.length) : 0
  )
  const currentIndexRef = useRef(initialIndexRef.current)
  const activeSlotRef = useRef(0)

  // Doble capa alternante (slot 0 y slot 1) para blur-crossfade real sin parpadeos
  const [slots, setSlots] = useState(() => [
    listaImagenes[initialIndexRef.current] || null,
    null,
  ])
  const [activeSlot, setActiveSlot] = useState(0)

  // Ocultar el carril visual del scrollbar en html mientras el slideshow esté montado
  useEffect(() => {
    const root = document.documentElement
    root.classList.add('mep-slideshow-active')
    return () => {
      root.classList.remove('mep-slideshow-active')
    }
  }, [])

  useEffect(() => {
    if (!listaImagenes || listaImagenes.length <= 1) return

    let cancelled = false
    let raf1 = null
    let raf2 = null

    const triggerTransition = () => {
      let nextIdx
      do {
        nextIdx = Math.floor(Math.random() * listaImagenes.length)
      } while (nextIdx === currentIndexRef.current)

      const nextBg = listaImagenes[nextIdx]
      if (!nextBg) return

      const iniciarCrossfade = () => {
        if (cancelled) return
        const targetSlot = activeSlotRef.current === 0 ? 1 : 0

        // 1. Cargar imagen entrante en la capa inactiva (oculta a opacity 0 y blur 10px)
        setSlots((prev) => {
          const updated = [...prev]
          updated[targetSlot] = nextBg
          return updated
        })

        // 2. Esperar 2 frames para asegurar el pintado inicial antes de disparar la transición
        raf1 = requestAnimationFrame(() => {
          if (cancelled) return
          raf2 = requestAnimationFrame(() => {
            if (cancelled) return
            activeSlotRef.current = targetSlot
            currentIndexRef.current = nextIdx
            setActiveSlot(targetSlot)
          })
        })
      }

      // Precarga en memoria antes de iniciar la transición para evitar parpadeos o marcos vacíos
      const preloader = new Image()
      preloader.onload = iniciarCrossfade
      preloader.onerror = () => {}
      preloader.src = nextBg
      if (preloader.complete && preloader.naturalWidth > 0) {
        preloader.onload = null
        iniciarCrossfade()
      }
    }

    const timer = setInterval(triggerTransition, intervalo)

    return () => {
      cancelled = true
      clearInterval(timer)
      if (raf1 !== null) cancelAnimationFrame(raf1)
      if (raf2 !== null) cancelAnimationFrame(raf2)
    }
  }, [listaImagenes, intervalo])

  if (!listaImagenes || listaImagenes.length === 0) return null

  // Veladura muy ligera adaptada al tema activo para garantizar legibilidad sin apagar colores
  const defaultOverlay = esAtelier ? 'bg-[#FAF8F2]/20' : 'bg-slate-950/35'

  return (
    <div className="fixed inset-0 w-full h-full bg-slate-950 overflow-hidden pointer-events-none select-none z-0">
      {slots.map((imgSrc, slotIdx) => {
        if (!imgSrc) return null
        const isActive = slotIdx === activeSlot
        return (
          <img
            key={`bg-slot-${slotIdx}`}
            src={imgSrc}
            alt=""
            aria-hidden="true"
            className="absolute inset-[-10px] max-w-none max-h-none w-[calc(100%+20px)] h-[calc(100%+20px)] object-cover object-center will-change-[opacity,filter]"
            style={{
              opacity: isActive ? 1 : 0,
              filter: isActive ? 'blur(2.5px)' : 'blur(10px)',
              transition: TRANSITION_STYLE,
            }}
          />
        )
      })}
      <div
        className={`absolute inset-0 transition-colors duration-500 ${
          overlayClassName || defaultOverlay
        }`}
      />
    </div>
  )
}
