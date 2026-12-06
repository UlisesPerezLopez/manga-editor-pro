// canvasSnapping.js
// Guías Magnéticas estilo Canva (Smart Snapping) para Fabric.js:
// Ajusta suavemente (umbral 6px) a los bordes/centro de la página y a los bordes/centros de otros marcos y objetos.

import { fabric } from 'fabric'

export const CONFIG_SNAPPING_DEFAULT = {
  gridActiva: false,         // Movimiento suave estilo Canva (sin saltos rígidos de 16px)
  gridTamano: 16,
  guiasInteligentes: true,   // Guías Magnéticas ON por defecto
  umbralAlineacion: 6,       // Umbral exacto de 6px
  colorGuia: '#EC4899',      // Magenta vibrante para alineación entre objetos
  colorCentro: '#F59E0B',    // Ámbar brillante para centro y bordes de página
}

export function limpiarGuias(canvas) {
  if (!canvas) return
  const guias = canvas.getObjects().filter((obj) => obj.data?.esGuiaAlineacion)
  if (guias.length > 0) {
    guias.forEach((g) => canvas.remove(g))
    canvas.requestRenderAll()
  }
}

function dibujarLineaGuia(canvas, x1, y1, x2, y2, color) {
  const linea = new fabric.Line([x1, y1, x2, y2], {
    stroke: color || '#EC4899',
    strokeWidth: 1.5,
    selectable: false,
    evented: false,
    strokeDashArray: [5, 4],
    opacity: 0.9,
    data: { esGuiaAlineacion: true },
  })
  canvas.add(linea)
  canvas.bringToFront(linea)
  return linea
}

export function procesarSnapping(canvas, activeObj, config = CONFIG_SNAPPING_DEFAULT) {
  if (!canvas || !activeObj || activeObj.data?.esGuiaAlineacion) return

  limpiarGuias(canvas)
  if (!config?.guiasInteligentes && !config?.gridActiva) return

  const umbral = config.umbralAlineacion ?? 6
  const canvasW = canvas.getWidth()
  const canvasH = canvas.getHeight()

  const objW = activeObj.getScaledWidth ? activeObj.getScaledWidth() : activeObj.width * (activeObj.scaleX || 1)
  const objH = activeObj.getScaledHeight ? activeObj.getScaledHeight() : activeObj.height * (activeObj.scaleY || 1)
  const isCenteredX = activeObj.originX === 'center'
  const isCenteredY = activeObj.originY === 'center'

  let leftEdge = isCenteredX ? activeObj.left - objW / 2 : activeObj.left
  let topEdge = isCenteredY ? activeObj.top - objH / 2 : activeObj.top

  if (config.gridActiva && config.gridTamano > 0) {
    const grid = config.gridTamano
    leftEdge = Math.round(leftEdge / grid) * grid
    topEdge = Math.round(topEdge / grid) * grid
  }

  if (config.guiasInteligentes) {
    const rightEdge = leftEdge + objW
    const bottomEdge = topEdge + objH
    const centerX = leftEdge + objW / 2
    const centerY = topEdge + objH / 2

    let snappedX = false
    let snappedY = false

    const colorCentro = config.colorCentro || '#F59E0B'
    const colorGuia = config.colorGuia || '#EC4899'

    // 1. Bordes y centro de página (0, margen 32px, centro, ancho-32px, ancho)
    const pageLinesX = [
      { pos: 0, color: colorCentro },
      { pos: 32, color: colorCentro },
      { pos: canvasW / 2, color: colorCentro },
      { pos: canvasW - 32, color: colorCentro },
      { pos: canvasW, color: colorCentro },
    ]
    const pageLinesY = [
      { pos: 0, color: colorCentro },
      { pos: 32, color: colorCentro },
      { pos: canvasH / 2, color: colorCentro },
      { pos: canvasH - 32, color: colorCentro },
      { pos: canvasH, color: colorCentro },
    ]

    for (const line of pageLinesX) {
      if (snappedX) break
      if (Math.abs(leftEdge - line.pos) <= umbral) {
        leftEdge = line.pos
        dibujarLineaGuia(canvas, line.pos, 0, line.pos, canvasH, line.color)
        snappedX = true
      } else if (Math.abs(centerX - line.pos) <= umbral) {
        leftEdge = line.pos - objW / 2
        dibujarLineaGuia(canvas, line.pos, 0, line.pos, canvasH, line.color)
        snappedX = true
      } else if (Math.abs(rightEdge - line.pos) <= umbral) {
        leftEdge = line.pos - objW
        dibujarLineaGuia(canvas, line.pos, 0, line.pos, canvasH, line.color)
        snappedX = true
      }
    }

    for (const line of pageLinesY) {
      if (snappedY) break
      if (Math.abs(topEdge - line.pos) <= umbral) {
        topEdge = line.pos
        dibujarLineaGuia(canvas, 0, line.pos, canvasW, line.pos, line.color)
        snappedY = true
      } else if (Math.abs(centerY - line.pos) <= umbral) {
        topEdge = line.pos - objH / 2
        dibujarLineaGuia(canvas, 0, line.pos, canvasW, line.pos, line.color)
        snappedY = true
      } else if (Math.abs(bottomEdge - line.pos) <= umbral) {
        topEdge = line.pos - objH
        dibujarLineaGuia(canvas, 0, line.pos, canvasW, line.pos, line.color)
        snappedY = true
      }
    }

    // 2. Bordes y centros de otros objetos (para calles uniformes entre marcos)
    const otros = canvas.getObjects().filter(
      (o) =>
        o !== activeObj &&
        !o.data?.esGuiaAlineacion &&
        o.data?.tipo !== 'panel_image' &&
        o.data?.type !== 'panel_image' &&
        o.visible !== false
    )

    for (const otro of otros) {
      const oW = otro.getScaledWidth ? otro.getScaledWidth() : otro.width * (otro.scaleX || 1)
      const oH = otro.getScaledHeight ? otro.getScaledHeight() : otro.height * (otro.scaleY || 1)
      const oLeft = otro.originX === 'center' ? otro.left - oW / 2 : otro.left
      const oTop = otro.originY === 'center' ? otro.top - oH / 2 : otro.top
      const oRight = oLeft + oW
      const oBottom = oTop + oH
      const oCenterX = oLeft + oW / 2
      const oCenterY = oTop + oH / 2

      if (!snappedX) {
        const curRight = leftEdge + objW
        const curCenterX = leftEdge + objW / 2
        const candidatesX = [
          [leftEdge, oLeft, oLeft],
          [leftEdge, oRight, oRight],
          [curRight, oLeft, oLeft - objW],
          [curRight, oRight, oRight - objW],
          [curCenterX, oCenterX, oCenterX - objW / 2],
        ]
        for (const [val, target, newL] of candidatesX) {
          if (Math.abs(val - target) <= umbral) {
            leftEdge = newL
            dibujarLineaGuia(canvas, target, 0, target, canvasH, colorGuia)
            snappedX = true
            break
          }
        }
      }

      if (!snappedY) {
        const curBottom = topEdge + objH
        const curCenterY = topEdge + objH / 2
        const candidatesY = [
          [topEdge, oTop, oTop],
          [topEdge, oBottom, oBottom],
          [curBottom, oTop, oTop - objH],
          [curBottom, oBottom, oBottom - objH],
          [curCenterY, oCenterY, oCenterY - objH / 2],
        ]
        for (const [val, target, newT] of candidatesY) {
          if (Math.abs(val - target) <= umbral) {
            topEdge = newT
            dibujarLineaGuia(canvas, 0, target, canvasW, target, colorGuia)
            snappedY = true
            break
          }
        }
      }

      if (snappedX && snappedY) break
    }
  }

  activeObj.set({
    left: isCenteredX ? leftEdge + objW / 2 : leftEdge,
    top: isCenteredY ? topEdge + objH / 2 : topEdge,
  })
  activeObj.setCoords()
  canvas.requestRenderAll()
}

export default {
  CONFIG_SNAPPING_DEFAULT,
  limpiarGuias,
  procesarSnapping,
}
