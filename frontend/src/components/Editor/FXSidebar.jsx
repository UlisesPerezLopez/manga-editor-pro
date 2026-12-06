// FXSidebar.jsx
// Generador procedural de efectos cinéticos y atmosféricos de cómic/manga para Fabric.js (MEP v3.2).
// Incluye 5 nuevos overlays atmosféricos/dramáticos + 6 efectos cinéticos/screentone,
// todos con opacidad, densidad y color ajustables y recorte clipPath exacto en cualquier marco vectorial.

import React, { useState, useEffect, useRef } from 'react'
import { useTranslation } from 'react-i18next'
import { fabric } from 'fabric'
import {
  Sparkles,
  Zap,
  Wind,
  ArrowDown,
  Radio,
  CircleDot,
  Grid,
  Sliders,
  Eye,
  CloudRain,
  Flame,
  AlignJustify,
  Moon,
  Sun,
} from 'lucide-react'
import { crearClipPathDesdeMarco, esObjetoMarco } from './MangaCanvas'

const TIPOS_EFECTOS = [
  // ── 5 Nuevos Overlays Atmosféricos / Dramáticos (v3.2) ──
  {
    id: 'diagonal_rain',
    nombre: 'Lluvia Diagonal / Tormenta',
    descripcion: 'Ráfagas inclinadas de lluvia y gotas cinéticas para escenas de tormenta',
    icon: CloudRain,
    color: 'text-sky-400',
    defaultColor: '#E2E8F0',
  },
  {
    id: 'floating_ash_embers',
    nombre: 'Ceniza y Brasas Flotantes',
    descripcion: 'Partículas luminosas, ceniza y chispas flotando en primer plano',
    icon: Flame,
    color: 'text-orange-400',
    defaultColor: '#F97316',
  },
  {
    id: 'gloom_lines',
    nombre: 'Líneas de Tensión (Gloom)',
    descripcion: 'Degradado superior de trazos verticales oscuros de angustia o drama manga',
    icon: AlignJustify,
    color: 'text-slate-300',
    defaultColor: '#000000',
  },
  {
    id: 'dramatic_vignette',
    nombre: 'Viñeteado Oscuro Dramático',
    descripcion: 'Sombra perimetral cinematográfica que centra la atención en el sujeto',
    icon: Moon,
    color: 'text-purple-400',
    defaultColor: '#000000',
  },
  {
    id: 'impact_starburst',
    nombre: 'Destello de Impacto (Starburst)',
    descripcion: 'Estallido de picos y haces radiales para golpes críticos o revelaciones',
    icon: Sun,
    color: 'text-amber-400',
    defaultColor: '#FFFFFF',
  },
  // ── Efectos Cinéticos y Tramas Clásicas ──
  {
    id: 'radial_speedlines',
    nombre: 'Speedlines Radiales',
    descripcion: 'Rayos de impacto que convergen hacia el punto focal central',
    icon: Zap,
    color: 'text-amber-400',
    defaultColor: '#000000',
  },
  {
    id: 'horizontal_speedlines',
    nombre: 'Speedlines Horizontales',
    descripcion: 'Líneas de movimiento dinámico y velocidad lateral',
    icon: Wind,
    color: 'text-sky-400',
    defaultColor: '#000000',
  },
  {
    id: 'vertical_speedlines',
    nombre: 'Speedlines Verticales',
    descripcion: 'Trazos de tensión, caída y velocidad vertical',
    icon: ArrowDown,
    color: 'text-emerald-400',
    defaultColor: '#000000',
  },
  {
    id: 'shockwave_concentric',
    nombre: 'Ondas de Choque Concéntricas',
    descripcion: 'Ondas concéntricas de explosión e impacto sísmico',
    icon: Radio,
    color: 'text-rose-400',
    defaultColor: '#000000',
  },
  {
    id: 'screentone_20',
    nombre: 'Trama Screentone (20%)',
    descripcion: 'Semitono fino tradicional de puntos manga',
    icon: CircleDot,
    color: 'text-purple-400',
    defaultColor: '#000000',
  },
  {
    id: 'screentone_40',
    nombre: 'Trama Screentone Densa (40%)',
    descripcion: 'Sombreado denso de puntos manga para dramatismo',
    icon: Grid,
    color: 'text-indigo-400',
    defaultColor: '#000000',
  },
]

function hexToRgba(hex, alpha) {
  const clean = (hex || '#000000').replace('#', '')
  const full = clean.length === 3 ? clean.split('').map((c) => c + c).join('') : clean.padEnd(6, '0')
  const r = parseInt(full.slice(0, 2), 16) || 0
  const g = parseInt(full.slice(2, 4), 16) || 0
  const b = parseInt(full.slice(4, 6), 16) || 0
  return `rgba(${r}, ${g}, ${b}, ${alpha})`
}

function dibujarEfectoProcedural(ctx, w, h, efectoActivo, { densidad, radioFoco, colorEfecto }, determinista = false) {
  ctx.clearRect(0, 0, w, h)
  ctx.fillStyle = colorEfecto
  ctx.strokeStyle = colorEfecto

  let seed = 1337
  const rand = () => {
    if (!determinista) return Math.random()
    seed = (seed * 16807) % 2147483647
    return (seed - 1) / 2147483646
  }

  if (efectoActivo === 'diagonal_rain') {
    const numDrops = Math.max(40, Math.round((densidad / 100) * (determinista ? 140 : 280)))
    ctx.lineCap = 'round'
    for (let i = 0; i < numDrops; i++) {
      const x = rand() * (w + h * 0.4) - h * 0.2
      const y = rand() * h
      const len = (determinista ? 18 : 48) + rand() * (determinista ? 34 : 95)
      const dx = -len * 0.28
      const dy = len
      ctx.globalAlpha = 0.25 + rand() * 0.65
      ctx.lineWidth = (determinista ? 0.9 : 1.4) + rand() * (determinista ? 1.2 : 2.2)
      ctx.beginPath()
      ctx.moveTo(x, y)
      ctx.lineTo(x + dx, y + dy)
      ctx.stroke()
    }
    ctx.globalAlpha = 1
  } else if (efectoActivo === 'floating_ash_embers') {
    const numParticles = Math.max(30, Math.round((densidad / 100) * (determinista ? 90 : 190)))
    for (let i = 0; i < numParticles; i++) {
      const x = rand() * w
      const y = rand() * h
      const r = (determinista ? 1.2 : 2.2) + rand() * (determinista ? 3.5 : 6.5)
      const isEmber = i % 3 !== 0
      const pColor = isEmber ? colorEfecto : '#94A3B8'
      ctx.save()
      ctx.translate(x, y)
      ctx.rotate(rand() * Math.PI * 2)
      ctx.globalAlpha = 0.3 + rand() * 0.65
      if (isEmber) {
        const grad = ctx.createRadialGradient(0, 0, 0, 0, 0, r * 2.2)
        grad.addColorStop(0, '#FEF08A')
        grad.addColorStop(0.45, pColor)
        grad.addColorStop(1, 'rgba(0,0,0,0)')
        ctx.fillStyle = grad
        ctx.beginPath()
        ctx.arc(0, 0, r * 2.2, 0, Math.PI * 2)
        ctx.fill()
      } else {
        ctx.fillStyle = pColor
        ctx.beginPath()
        ctx.ellipse(0, 0, r * 1.4, r * 0.55, 0, 0, Math.PI * 2)
        ctx.fill()
      }
      ctx.restore()
    }
    ctx.globalAlpha = 1
  } else if (efectoActivo === 'gloom_lines') {
    // Degradado superior oscuro + líneas verticales de tensión manga (Gloom)
    const gloomHeight = h * (0.35 + (densidad / 100) * 0.35)
    const topGrad = ctx.createLinearGradient(0, 0, 0, gloomHeight)
    topGrad.addColorStop(0, hexToRgba(colorEfecto, 0.72))
    topGrad.addColorStop(0.55, hexToRgba(colorEfecto, 0.25))
    topGrad.addColorStop(1, hexToRgba(colorEfecto, 0))
    ctx.fillStyle = topGrad
    ctx.fillRect(0, 0, w, gloomHeight)

    const numLines = Math.max(30, Math.round((densidad / 100) * (determinista ? 90 : 180)))
    ctx.fillStyle = colorEfecto
    for (let i = 0; i < numLines; i++) {
      const x = (i / numLines) * w + (rand() - 0.5) * 4
      const lineLen = gloomHeight * (0.45 + rand() * 0.75)
      const lineW = (determinista ? 0.9 : 1.5) + rand() * (determinista ? 1.8 : 3.2)
      ctx.globalAlpha = 0.45 + rand() * 0.5
      ctx.beginPath()
      ctx.moveTo(x - lineW / 2, 0)
      ctx.lineTo(x + lineW / 2, 0)
      ctx.lineTo(x, lineLen)
      ctx.closePath()
      ctx.fill()
    }
    ctx.globalAlpha = 1
  } else if (efectoActivo === 'dramatic_vignette') {
    const cx = w / 2
    const cy = h / 2
    const innerR = Math.min(w, h) * Math.max(0.12, 0.55 - (densidad / 100) * 0.35)
    const outerR = Math.hypot(w, h) * 0.58
    const grad = ctx.createRadialGradient(cx, cy, innerR, cx, cy, outerR)
    grad.addColorStop(0, hexToRgba(colorEfecto, 0))
    grad.addColorStop(0.55, hexToRgba(colorEfecto, 0.22))
    grad.addColorStop(0.85, hexToRgba(colorEfecto, 0.68))
    grad.addColorStop(1, hexToRgba(colorEfecto, 0.95))
    ctx.fillStyle = grad
    ctx.fillRect(0, 0, w, h)
  } else if (efectoActivo === 'impact_starburst') {
    const cx = w / 2
    const cy = h / 2
    const maxR = Math.hypot(w, h) * 0.52
    const innerBase = maxR * (0.14 + (100 - densidad) * 0.0018)
    const spikes = Math.max(14, Math.round((densidad / 100) * 38))

    // Halo radial luminoso central
    const glow = ctx.createRadialGradient(cx, cy, 0, cx, cy, maxR * 0.55)
    glow.addColorStop(0, hexToRgba(colorEfecto, 0.95))
    glow.addColorStop(0.45, hexToRgba(colorEfecto, 0.45))
    glow.addColorStop(1, hexToRgba(colorEfecto, 0))
    ctx.fillStyle = glow
    ctx.fillRect(0, 0, w, h)

    // Picos estrellados de impacto
    ctx.fillStyle = colorEfecto
    ctx.beginPath()
    for (let i = 0; i < spikes * 2; i++) {
      const angle = (i / (spikes * 2)) * Math.PI * 2
      const isOuter = i % 2 === 0
      const r = isOuter ? maxR * (0.62 + rand() * 0.38) : innerBase * (0.6 + rand() * 0.55)
      const px = cx + Math.cos(angle) * r
      const py = cy + Math.sin(angle) * r
      if (i === 0) ctx.moveTo(px, py)
      else ctx.lineTo(px, py)
    }
    ctx.closePath()
    ctx.fill()
  } else if (efectoActivo === 'radial_speedlines') {
    const cx = w / 2
    const cy = h / 2
    const maxR = Math.hypot(w, h) / 2
    const minR = (maxR * radioFoco) / 100
    const numRays = Math.max(25, Math.round((densidad / 100) * (determinista ? 80 : 120)))

    for (let i = 0; i < numRays; i++) {
      const baseAngle = (i / numRays) * Math.PI * 2 + (rand() - 0.5) * ((Math.PI / numRays) * 0.4)
      const halfWidth = (Math.PI / numRays) * (0.3 + rand() * 0.4)
      const rInner = minR + rand() * (determinista ? 15 : 30)

      ctx.beginPath()
      ctx.moveTo(cx + Math.cos(baseAngle - halfWidth) * maxR, cy + Math.sin(baseAngle - halfWidth) * maxR)
      ctx.lineTo(cx + Math.cos(baseAngle + halfWidth) * maxR, cy + Math.sin(baseAngle + halfWidth) * maxR)
      ctx.lineTo(cx + Math.cos(baseAngle) * rInner, cy + Math.sin(baseAngle) * rInner)
      ctx.closePath()
      ctx.fill()
    }
  } else if (efectoActivo === 'horizontal_speedlines') {
    const numLines = Math.max(20, Math.round((densidad / 100) * (determinista ? 55 : 90)))
    for (let i = 0; i < numLines; i++) {
      const y = rand() * h
      const lineH = 1 + rand() * 2.5
      const lineW = w * (0.3 + rand() * 0.65)
      const x = rand() * (w - lineW)
      ctx.beginPath()
      ctx.moveTo(x, y)
      ctx.lineTo(x + lineW * 0.85, y + lineH / 2)
      ctx.lineTo(x + lineW, y)
      ctx.lineTo(x + lineW * 0.85, y - lineH / 2)
      ctx.closePath()
      ctx.fill()
    }
  } else if (efectoActivo === 'vertical_speedlines') {
    const numLines = Math.max(20, Math.round((densidad / 100) * (determinista ? 55 : 90)))
    for (let i = 0; i < numLines; i++) {
      const x = rand() * w
      const lineW = 1 + rand() * 2.5
      const lineH = h * (0.3 + rand() * 0.65)
      const y = rand() * (h - lineH)
      ctx.beginPath()
      ctx.moveTo(x, y)
      ctx.lineTo(x + lineW / 2, y + lineH * 0.85)
      ctx.lineTo(x, y + lineH)
      ctx.lineTo(x - lineW / 2, y + lineH * 0.85)
      ctx.closePath()
      ctx.fill()
    }
  } else if (efectoActivo === 'shockwave_concentric') {
    const cx = w / 2
    const cy = h / 2
    const maxR = Math.hypot(w, h) / 2
    const numRings = Math.max(4, Math.round((densidad / 100) * (determinista ? 8 : 14)))
    ctx.lineWidth = Math.max(1.5, Math.round(w / 180))
    for (let i = 1; i <= numRings; i++) {
      const r = (i / (numRings + 1)) * maxR
      ctx.beginPath()
      ctx.arc(cx, cy, r, 0, Math.PI * 2)
      ctx.stroke()
      for (let a = 0; a < 8; a++) {
        const angle = (a / 8) * Math.PI * 2 + i * 0.4
        ctx.beginPath()
        ctx.arc(cx + Math.cos(angle) * r, cy + Math.sin(angle) * r, determinista ? 1.5 : 2.5, 0, Math.PI * 2)
        ctx.fill()
      }
    }
  } else if (efectoActivo === 'screentone_20' || efectoActivo === 'screentone_dots') {
    const spacing = Math.max(8, Math.round((determinista ? 18 : 24) - (densidad / 100) * 7))
    const dotR = determinista ? 1.3 : 2.0
    for (let x = spacing / 2; x < w; x += spacing) {
      for (let y = spacing / 2; y < h; y += spacing) {
        ctx.beginPath()
        ctx.arc(x, y, dotR, 0, Math.PI * 2)
        ctx.fill()
      }
    }
  } else if (efectoActivo === 'screentone_40') {
    const spacing = Math.max(7, Math.round((determinista ? 14 : 18) - (densidad / 100) * 6))
    const dotR = determinista ? 2.4 : 3.2
    for (let x = spacing / 2; x < w; x += spacing) {
      for (let y = spacing / 2; y < h; y += spacing) {
        ctx.beginPath()
        ctx.arc(x, y, dotR, 0, Math.PI * 2)
        ctx.fill()
      }
    }
  }
}

export default function FXSidebar({ canvasRef, onActualizar }) {
  const { t } = useTranslation()
  const previewCanvasRef = useRef(null)

  const [efectoActivo, setEfectoActivo] = useState('diagonal_rain')
  const [densidad, setDensidad] = useState(65)
  const [radioFoco, setRadioFoco] = useState(35)
  const [opacidad, setOpacidad] = useState(80)
  const [colorEfecto, setColorEfecto] = useState('#E2E8F0')

  const seleccionarEfecto = (ef) => {
    setEfectoActivo(ef.id)
    if (ef.defaultColor) setColorEfecto(ef.defaultColor)
  }

  // Renderizar miniatura previa procedural en canvas 2D
  useEffect(() => {
    const canvas = previewCanvasRef.current
    if (!canvas) return
    const ctx = canvas.getContext('2d')
    dibujarEfectoProcedural(ctx, canvas.width, canvas.height, efectoActivo, { densidad, radioFoco, colorEfecto }, true)
  }, [efectoActivo, densidad, radioFoco, colorEfecto])

  // Generar imagen procedural en resolución completa y montarla en Fabric
  const insertarEfectoEnCanvas = () => {
    const canvas = canvasRef?.current?.getFabricCanvas?.()
    if (!canvas) return

    const activo = canvas.getActiveObject()
    let vinetaDestino = null
    if (activo && esObjetoMarco(activo)) {
      vinetaDestino = activo
    }

    const cW = Math.round(canvas.getWidth() || 794)
    const cH = Math.round(canvas.getHeight() || 1123)
    const wResolucion = vinetaDestino ? Math.round(vinetaDestino.getScaledWidth()) : cW
    const hResolucion = vinetaDestino ? Math.round(vinetaDestino.getScaledHeight()) : cH

    const offscreen = document.createElement('canvas')
    offscreen.width = Math.max(300, wResolucion)
    offscreen.height = Math.max(300, hResolucion)
    const ctx = offscreen.getContext('2d')

    dibujarEfectoProcedural(ctx, offscreen.width, offscreen.height, efectoActivo, { densidad, radioFoco, colorEfecto }, false)

    const dataUrl = offscreen.toDataURL('image/png')
    const metaEf = TIPOS_EFECTOS.find((e) => e.id === efectoActivo)

    fabric.Image.fromURL(dataUrl, (img) => {
      if (!img) return
      const opacValor = Math.max(0.1, Math.min(1.0, opacidad / 100))

      if (vinetaDestino) {
        const centro = vinetaDestino.getCenterPoint()
        const destW = vinetaDestino.getScaledWidth()
        const destH = vinetaDestino.getScaledHeight()
        const targetPanelId = vinetaDestino.data?.panelId || vinetaDestino.data?.id

        img.set({
          originX: 'center',
          originY: 'center',
          left: centro.x,
          top: centro.y,
          scaleX: destW / Math.max(1, img.width),
          scaleY: destH / Math.max(1, img.height),
          angle: vinetaDestino.angle || 0,
          opacity: opacValor,
          clipPath: crearClipPathDesdeMarco(vinetaDestino),
          selectable: true,
          hasControls: true,
          cornerColor: '#E5A93C',
          cornerStyle: 'circle',
          borderColor: '#E5A93C',
          cornerSize: 8,
          transparentCorners: false,
          data: {
            type: 'fx_layer',
            tipo: 'fx_layer',
            fxTipo: efectoActivo,
            panelId: targetPanelId,
            nombre: `FX: ${metaEf?.nombre || efectoActivo}`,
          },
        })

        canvas.add(img)
        const marcoIdx = canvas.getObjects().indexOf(vinetaDestino)
        if (marcoIdx >= 0) {
          canvas.moveTo(img, marcoIdx)
        }
      } else {
        img.set({
          originX: 'center',
          originY: 'center',
          left: cW / 2,
          top: cH / 2,
          scaleX: cW / Math.max(1, img.width),
          scaleY: cH / Math.max(1, img.height),
          opacity: opacValor,
          selectable: true,
          hasControls: true,
          cornerColor: '#E5A93C',
          cornerStyle: 'circle',
          borderColor: '#E5A93C',
          cornerSize: 8,
          transparentCorners: false,
          data: {
            type: 'fx_layer',
            tipo: 'fx_layer',
            fxTipo: efectoActivo,
            nombre: `FX: ${metaEf?.nombre || efectoActivo}`,
          },
        })
        canvas.add(img)
      }

      // Mantener bocadillos y textos en primer plano
      canvas.getObjects().forEach((o) => {
        const tt = o.data?.type || o.data?.tipo
        if (['balloon_shape', 'balloon_text', 'sfx_text', 'free_text', 'onomatopeya'].includes(tt)) {
          canvas.bringToFront(o)
        }
      })

      canvas.setActiveObject(img)
      canvas.requestRenderAll()
      canvasRef?.current?.registrarEstadoHistorial?.()
      onActualizar?.()
    })
  }

  const esFondoOscuroPreview = colorEfecto.toUpperCase() === '#FFFFFF' || colorEfecto.toUpperCase() === '#E2E8F0' || efectoActivo === 'floating_ash_embers' || efectoActivo === 'impact_starburst'

  return (
    <div className="flex flex-col h-full bg-rdc-secondary text-rdc-text text-xs">
      {/* ── Cabecera ── */}
      <div className="p-3 border-b border-[var(--mep-border)] space-y-1 flex-shrink-0">
        <div className="flex items-center gap-2">
          <Sparkles className="w-4 h-4 text-[var(--mep-accent)]" />
          <h3 className="font-titulo text-xs font-black uppercase tracking-wider text-[var(--mep-text)]">
            {t('editor.fx.kineticTitle') || 'Efectos & Overlays FX'}
          </h3>
        </div>
        <p className="text-[10px] text-[var(--mep-text-muted)] leading-tight">
          Si seleccionas un marco, el efecto se recorta con su forma exacta; si no, cubre toda la página.
        </p>
      </div>

      <div className="flex-1 overflow-y-auto p-3 space-y-3 min-h-0">
        {/* Vista Previa Interactiva en Vivo */}
        <div className="space-y-1">
          <div className="flex items-center justify-between text-[10px] font-titulo font-bold text-[var(--mep-text-muted)]">
            <span className="flex items-center gap-1">
              <Eye className="w-3 h-3 text-[var(--mep-accent)]" />
              Vista previa en vivo
            </span>
            <span className="font-mono">{opacidad}%</span>
          </div>
          <div
            className={`aspect-[16/9] rounded-xl border border-[var(--mep-border)] overflow-hidden shadow-inner flex items-center justify-center ${
              esFondoOscuroPreview ? 'bg-slate-900' : 'bg-[#FFFFFF]'
            }`}
          >
            <canvas
              ref={previewCanvasRef}
              width={260}
              height={146}
              className="w-full h-full object-cover"
              style={{ opacity: opacidad / 100 }}
            />
          </div>
        </div>

        {/* Parámetros Procedurales */}
        <div className="bg-[var(--mep-bg)] p-2.5 rounded-xl border border-[var(--mep-border)] space-y-2.5 font-titulo">
          <div className="flex items-center justify-between text-[11px] font-bold text-[var(--mep-text)]">
            <span className="flex items-center gap-1">
              <Sliders className="w-3 h-3 text-[var(--mep-accent)]" />
              Ajustes
            </span>
            <div className="flex items-center gap-1.5">
              {['#000000', '#FFFFFF', '#F97316', '#38BDF8'].map((c) => (
                <button
                  key={c}
                  type="button"
                  onClick={() => setColorEfecto(c)}
                  className={`w-4 h-4 rounded-full border cursor-pointer ${
                    colorEfecto.toUpperCase() === c ? 'ring-2 ring-[var(--mep-accent)] scale-110' : 'border-[var(--mep-border)]'
                  }`}
                  style={{ backgroundColor: c }}
                  title={c}
                />
              ))}
              <input
                type="color"
                value={colorEfecto}
                onChange={(e) => setColorEfecto(e.target.value)}
                className="w-5 h-5 rounded border border-[var(--mep-border)] cursor-pointer bg-transparent p-0"
                title="Color personalizado"
              />
            </div>
          </div>

          <div className="space-y-1">
            <div className="flex justify-between text-[10px]">
              <span className="text-[var(--mep-text-muted)]">Densidad / Intensidad</span>
              <span className="font-mono text-[var(--mep-text)] font-bold">{densidad}%</span>
            </div>
            <input
              type="range"
              min="15"
              max="100"
              value={densidad}
              onChange={(e) => setDensidad(Number(e.target.value))}
              style={{ accentColor: 'var(--mep-accent)' }}
              className="w-full cursor-pointer"
            />
          </div>

          {efectoActivo === 'radial_speedlines' && (
            <div className="space-y-1">
              <div className="flex justify-between text-[10px]">
                <span className="text-[var(--mep-text-muted)]">Radio de foco</span>
                <span className="font-mono text-[var(--mep-text)] font-bold">{radioFoco}%</span>
              </div>
              <input
                type="range"
                min="10"
                max="75"
                value={radioFoco}
                onChange={(e) => setRadioFoco(Number(e.target.value))}
                style={{ accentColor: 'var(--mep-accent)' }}
                className="w-full cursor-pointer"
              />
            </div>
          )}

          <div className="space-y-1">
            <div className="flex justify-between text-[10px]">
              <span className="text-[var(--mep-text-muted)]">Opacidad de capa</span>
              <span className="font-mono text-[var(--mep-text)] font-bold">{opacidad}%</span>
            </div>
            <input
              type="range"
              min="15"
              max="100"
              value={opacidad}
              onChange={(e) => setOpacidad(Number(e.target.value))}
              style={{ accentColor: 'var(--mep-accent)' }}
              className="w-full cursor-pointer"
            />
          </div>
        </div>

        {/* Botón de Inserción */}
        <button
          type="button"
          onClick={insertarEfectoEnCanvas}
          className="w-full py-2 px-3 rounded-xl bg-[var(--mep-accent)] hover:opacity-90 text-[var(--mep-accent-text)] text-xs font-titulo font-black flex items-center justify-center gap-1.5 shadow-sm transition-all cursor-pointer"
        >
          <Sparkles className="w-4 h-4" />
          <span>Insertar Efecto en Lienzo</span>
        </button>

        {/* Selector de Tipo de Efecto */}
        <div className="space-y-1.5">
          <label className="text-[10px] font-bold font-titulo uppercase tracking-wider text-[var(--mep-text-muted)]">
            Catálogo de Overlays ({TIPOS_EFECTOS.length})
          </label>
          <div className="space-y-1.5">
            {TIPOS_EFECTOS.map((ef) => {
              const Icon = ef.icon
              const esActivo = efectoActivo === ef.id
              return (
                <button
                  key={ef.id}
                  type="button"
                  onClick={() => seleccionarEfecto(ef)}
                  className={`w-full text-left p-2 rounded-xl border transition-all flex items-start gap-2 cursor-pointer ${
                    esActivo
                      ? 'bg-[var(--mep-bg)] border-[var(--mep-accent)] text-[var(--mep-text)] ring-1 ring-[var(--mep-accent)] shadow-xs'
                      : 'bg-[var(--mep-bg)] border-[var(--mep-border)] hover:border-[var(--mep-accent)] text-[var(--mep-text-muted)] hover:text-[var(--mep-text)]'
                  }`}
                >
                  <div className="p-1.5 rounded-lg bg-[var(--mep-surface)] border border-[var(--mep-border)] text-[var(--mep-accent)] shrink-0">
                    <Icon className="w-3.5 h-3.5" />
                  </div>
                  <div className="flex-1 min-w-0">
                    <div className="font-titulo font-bold text-[11px] text-[var(--mep-text)] truncate">
                      {ef.nombre}
                    </div>
                    <div className="text-[10px] text-[var(--mep-text-muted)] leading-tight mt-0.5 line-clamp-2">
                      {ef.descripcion}
                    </div>
                  </div>
                </button>
              )
            })}
          </div>
        </div>
      </div>
    </div>
  )
}
