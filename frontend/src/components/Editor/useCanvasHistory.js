// useCanvasHistory.js
// Pila de historial robusta (Ctrl+Z / Ctrl+Y) para Fabric.js v5 en MEP Comic Studio v3.2.
// Serializa TODAS las propiedades personalizadas MEP (MEP_CUSTOM_PROPS) junto con backgroundColor
// y dimensiones de página, bloquea guardados espurios durante loadFromJSON (isRestoringHistoryRef)
// y ejecuta un callback de rehidratación post-restore (clipPath + vínculos marco↔imagen + orden Z).

import { useRef, useCallback, useState } from 'react'

const MAX_HISTORIAL = 30

export const MEP_CUSTOM_PROPS = [
  'id',
  'name',
  'nombre',
  'tipo',
  'data',
  'srcOriginal',
  'mepId',
  'mepRole',
  'mepType',
  'marcoId',
  'imagenVinculadaId',
  'shapeType',
  'zoomFactor',
  'offsetX',
  'offsetY',
  'baseScale',
  'isPanelFrame',
  'isPanelImage',
  'isBalloonShape',
  'isBalloonText',
  'balloonGroupId',
  'rx',
  'ry',
  'radius',
  'points',
  'path',
  'strokeUniform',
  'strokeDashArray',
  'paintFirst',
  'lineHeight',
  'originX',
  'originY',
  'angle',
  'flipX',
  'flipY',
  'opacity',
  'locked',
  'selectable',
  'evented',
  'visible',
  'hasControls',
  'lockMovementX',
  'lockMovementY',
  'lockScalingX',
  'lockScalingY',
  'lockRotation',
  'cornerColor',
  'cornerStyle',
  'borderColor',
  'cornerSize',
  'transparentCorners',
]

function construirSnapshotCanvas(canvas) {
  const fabricObj = canvas.toJSON(MEP_CUSTOM_PROPS)
  // Filtrar guías temporales de snapping si hubiera alguna residual
  if (Array.isArray(fabricObj.objects)) {
    fabricObj.objects = fabricObj.objects.filter((o) => !o?.data?.esGuiaAlineacion)
  }
  return JSON.stringify({
    fabric: fabricObj,
    backgroundColor: canvas.backgroundColor || '#FFFFFF',
    width: canvas.getWidth(),
    height: canvas.getHeight(),
  })
}

export default function useCanvasHistory(maxEstados = MAX_HISTORIAL) {
  const historyStackRef = useRef([])
  const historyIndexRef = useRef(-1)
  const isRestoringHistoryRef = useRef(false)

  const [estadoHistorial, setEstadoHistorial] = useState({
    puedeDeshacer: false,
    puedeRehacer: false,
    longitud: 0,
    indice: -1,
  })

  const actualizarEstadoUI = useCallback(() => {
    setEstadoHistorial({
      puedeDeshacer: historyIndexRef.current > 0,
      puedeRehacer: historyIndexRef.current < historyStackRef.current.length - 1,
      longitud: historyStackRef.current.length,
      indice: historyIndexRef.current,
    })
  }, [])

  /**
   * Permite pausar/reanudar la captura de historial durante operaciones atómicas (ej. carga inicial)
   */
  const setRestoringHistory = useCallback((flag) => {
    isRestoringHistoryRef.current = Boolean(flag)
  }, [])

  /**
   * Guarda un snapshot limpio del estado actual del canvas en historyStack
   */
  const guardarEstado = useCallback(
    (canvas) => {
      if (!canvas || isRestoringHistoryRef.current) return

      try {
        const snapshot = construirSnapshotCanvas(canvas)

        // Evitar duplicados consecutivos exactos
        if (
          historyIndexRef.current >= 0 &&
          historyStackRef.current[historyIndexRef.current] === snapshot
        ) {
          return
        }

        // Truncar rama futura de Redo si se edita tras hacer Undo
        if (historyIndexRef.current < historyStackRef.current.length - 1) {
          historyStackRef.current = historyStackRef.current.slice(0, historyIndexRef.current + 1)
        }

        historyStackRef.current.push(snapshot)

        if (historyStackRef.current.length > maxEstados) {
          historyStackRef.current.shift()
          historyIndexRef.current = historyStackRef.current.length - 1
        } else {
          historyIndexRef.current += 1
        }

        actualizarEstadoUI()
      } catch (err) {
        console.warn('Error al capturar snapshot en el historial:', err)
      }
    },
    [maxEstados, actualizarEstadoUI]
  )

  const restaurarIndice = useCallback(
    (canvas, targetIndex, onPostRestore = null) => {
      if (!canvas) return
      if (targetIndex < 0 || targetIndex >= historyStackRef.current.length) return

      isRestoringHistoryRef.current = true
      historyIndexRef.current = targetIndex

      let parsed = null
      try {
        parsed = JSON.parse(historyStackRef.current[targetIndex])
      } catch {
        isRestoringHistoryRef.current = false
        actualizarEstadoUI()
        return
      }

      const fabricData = parsed?.fabric || parsed
      const bg = parsed?.backgroundColor || '#FFFFFF'
      const w = parsed?.width
      const h = parsed?.height

      if (w && h && (canvas.getWidth() !== w || canvas.getHeight() !== h)) {
        canvas.setDimensions({ width: w, height: h })
      }

      canvas.loadFromJSON(fabricData, () => {
        if (!canvas || !canvas.lowerCanvasEl || !canvas.contextContainer) {
          isRestoringHistoryRef.current = false
          return
        }
        canvas.setBackgroundColor(bg, () => {
          if (!canvas || !canvas.lowerCanvasEl || !canvas.contextContainer) {
            isRestoringHistoryRef.current = false
            return
          }
          try {
            onPostRestore?.(canvas, { width: w, height: h, backgroundColor: bg })
          } catch (err) {
            console.warn('Error en rehidratación post-restore:', err)
          }
          canvas.requestRenderAll()
          isRestoringHistoryRef.current = false
          actualizarEstadoUI()
        })
      })
    },
    [actualizarEstadoUI]
  )

  /**
   * Deshacer (Ctrl+Z): retrocede un paso sin borrar nunca más allá del estado 0
   */
  const deshacer = useCallback(
    (canvas, onPostRestore = null) => {
      if (!canvas || isRestoringHistoryRef.current || historyIndexRef.current <= 0) return
      restaurarIndice(canvas, historyIndexRef.current - 1, onPostRestore)
    },
    [restaurarIndice]
  )

  /**
   * Rehacer (Ctrl+Y): avanza un paso recuperando intacta la rama de Redo
   */
  const rehacer = useCallback(
    (canvas, onPostRestore = null) => {
      if (
        !canvas ||
        isRestoringHistoryRef.current ||
        historyIndexRef.current >= historyStackRef.current.length - 1
      ) {
        return
      }
      restaurarIndice(canvas, historyIndexRef.current + 1, onPostRestore)
    },
    [restaurarIndice]
  )

  /**
   * Reinicia el historial fijando el estado actual del canvas como paso 0
   */
  const reiniciarHistorial = useCallback(
    (canvas) => {
      if (!canvas) {
        historyStackRef.current = []
        historyIndexRef.current = -1
        actualizarEstadoUI()
        return
      }

      try {
        const snapshotInicial = construirSnapshotCanvas(canvas)
        historyStackRef.current = [snapshotInicial]
        historyIndexRef.current = 0
        actualizarEstadoUI()
      } catch {
        historyStackRef.current = []
        historyIndexRef.current = -1
        actualizarEstadoUI()
      }
    },
    [actualizarEstadoUI]
  )

  return {
    guardarEstado,
    deshacer,
    rehacer,
    reiniciarHistorial,
    setRestoringHistory,
    isRestoringHistoryRef,
    puedeDeshacer: estadoHistorial.puedeDeshacer,
    puedeRehacer: estadoHistorial.puedeRehacer,
    longitudHistorial: estadoHistorial.longitud,
    indiceHistorial: estadoHistorial.indice,
    MEP_CUSTOM_PROPS,
  }
}
