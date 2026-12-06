// MangaCanvas.jsx
// Canvas interactivo del editor de manga usando Fabric.js v5 con capas, historial, snapping y filtros.

import { useEffect, useRef, useState, useCallback, forwardRef, useImperativeHandle } from 'react'
import { fabric } from 'fabric'
import { CANVAS_DIMENSIONES, PLANTILLAS, VECTOR_BALLOONS } from './PageTemplates'
import pageTemplatesData from '../../data/pageTemplates.json'
import balloonPresetsData from '../../data/balloonPresets.json'
import useCanvasHistory, { MEP_CUSTOM_PROPS } from './useCanvasHistory'
import { procesarSnapping, limpiarGuias, CONFIG_SNAPPING_DEFAULT } from './canvasSnapping'
import { ALL_FONTS } from '../../data/fontCatalog'

const _hexARgbaPortada = (hex, alpha = 0.7) => {
  const clean = String(hex || '#0B0F19').replace('#', '').trim()
  const full = clean.length === 3 ? clean.split('').map((c) => c + c).join('') : clean
  if (!/^[0-9a-fA-F]{6}$/.test(full)) return `rgba(11, 15, 25, ${alpha})`
  const r = parseInt(full.slice(0, 2), 16)
  const g = parseInt(full.slice(2, 4), 16)
  const b = parseInt(full.slice(4, 6), 16)
  return `rgba(${r}, ${g}, ${b}, ${Math.max(0, Math.min(1, alpha))})`
}

// Hidrata Título, Subtítulo y Autor de PortadaStudio como objetos fabric.IText editables 1:1
const hidratarTextosRotulacionPortada = async (canvas, rotulacion, cw, ch) => {
  if (!esCanvasFabricVivo(canvas) || !rotulacion || rotulacion.mostrarRotulacion === false) return

  const tituloTxt = String(rotulacion.titulo || rotulacion.tituloTexto || '').trim()
  const subtituloTxt = String(rotulacion.subtitulo || rotulacion.subtituloTexto || '').trim()
  const autorTxt = String(rotulacion.autor || rotulacion.autorTexto || '').trim()
  if (!tituloTxt && !subtituloTxt && !autorTxt) return

  const scale = cw / 832
  const posPresetMap = {
    superior: { tituloPosY: 7, autorPosY: 90 },
    centro: { tituloPosY: 42, autorPosY: 90 },
    inferior: { tituloPosY: 72, autorPosY: 91 },
  }
  const posFallback = posPresetMap[rotulacion.posicion || rotulacion.posicionVertical] || posPresetMap.superior
  const tituloPosY = typeof rotulacion.tituloPosY === 'number' ? rotulacion.tituloPosY : posFallback.tituloPosY
  const autorPosY = typeof rotulacion.autorPosY === 'number' ? rotulacion.autorPosY : posFallback.autorPosY

  const estilos = rotulacion.estilos || {}
  const estTit = {
    tipografia: rotulacion.tipografia || rotulacion.tipografiaId || 'Cinzel',
    tamano: typeof rotulacion.tamano === 'number' ? rotulacion.tamano : 56,
    colorTexto: rotulacion.colorTexto || '#FFFFFF',
    colorBorde: rotulacion.colorBorde || '#0B0F19',
    grosorBorde: 5,
    negrita: true,
    cursiva: false,
    mayusculas: true,
    intensidadSombra: 70,
    tracking: 0.06,
    ...(estilos.titulo || {}),
  }
  const estSub = {
    tipografia: 'Inter',
    tamano: 22,
    colorTexto: rotulacion.colorTexto || '#FFFFFF',
    colorBorde: rotulacion.colorBorde || '#0B0F19',
    grosorBorde: 3,
    negrita: true,
    cursiva: false,
    mayusculas: false,
    intensidadSombra: 65,
    tracking: 0.04,
    ...(estilos.subtitulo || {}),
  }
  const estAut = {
    tipografia: 'Inter',
    tamano: 18,
    colorTexto: rotulacion.colorTexto || '#FFFFFF',
    colorBorde: rotulacion.colorBorde || '#0B0F19',
    grosorBorde: 2,
    negrita: true,
    cursiva: false,
    mayusculas: true,
    intensidadSombra: 65,
    tracking: 0.16,
    ...(estilos.autor || {}),
  }

  const resolverFontDef = (fontId) => ALL_FONTS.find((f) => f.id === fontId) || ALL_FONTS[0]

  // Precargar fuentes web antes de instanciar IText para métricas precisas
  if (typeof document !== 'undefined' && document.fonts) {
    try {
      await Promise.all(
        [estTit.tipografia, estSub.tipografia, estAut.tipografia].map((fid) => {
          const def = resolverFontDef(fid)
          return document.fonts.load(`${def.weight} 48px "${def.id}"`)
        })
      )
      await document.fonts.ready
    } catch {}
  }

  if (!esCanvasFabricVivo(canvas)) return

  const construirIText = (rawText, est, topPx, role, label) => {
    const fDef = resolverFontDef(est.tipografia)
    const fontPx = Math.max(11, Math.round((Number(est.tamano) || 24) * scale))
    const finalTxt = est.mayusculas ? rawText.toUpperCase() : rawText
    const strokeVal = Number(est.grosorBorde) || 0
    const shadowPct = Number(est.intensidadSombra) || 0
    const shadowAlpha = Math.max(0, Math.min(1, shadowPct / 100))
    const shadowBlur = Math.round(fontPx * 0.32 * shadowAlpha)

    const obj = new fabric.IText(finalTxt, {
      originX: 'center',
      originY: 'top',
      left: cw / 2,
      top: topPx,
      textAlign: 'center',
      fontFamily: fDef.id,
      fontSize: fontPx,
      fontWeight: est.negrita ? Math.max(700, fDef.weight) : 400,
      fontStyle: est.cursiva ? 'italic' : 'normal',
      lineHeight: role === 'titulo' ? 1.12 : 1.25,
      charSpacing: Math.round((typeof est.tracking === 'number' ? est.tracking : (fDef.tracking || 0.04)) * 1000),
      fill: est.colorTexto || '#FFFFFF',
      stroke: strokeVal > 0 ? (est.colorBorde || '#0B0F19') : '',
      strokeWidth: strokeVal > 0 ? Math.max(1, Math.round(strokeVal * scale * 2)) : 0,
      strokeLineJoin: 'round',
      paintFirst: 'stroke',
      shadow:
        shadowAlpha > 0 && shadowBlur > 0
          ? new fabric.Shadow({
              color: _hexARgbaPortada(est.colorBorde || '#0B0F19', shadowAlpha),
              blur: shadowBlur,
              offsetX: 0,
              offsetY: Math.max(2, Math.round(shadowBlur * 0.22)),
            })
          : null,
      editable: true,
      selectable: true,
      evented: true,
      hasControls: true,
      cornerColor: '#E5A93C',
      cornerStyle: 'circle',
      borderColor: '#E5A93C',
      cornerSize: 8,
      transparentCorners: false,
      name: label,
      data: {
        tipo: 'free_text',
        type: 'free_text',
        coverRole: role,
        nombre: label,
      },
    })

    // Ajustar ancho si el texto excede el 88% del lienzo manteniendo proporción legible
    const maxW = cw * 0.88
    if (obj.width > maxW && obj.width > 0) {
      const ratio = maxW / obj.width
      obj.set({ scaleX: ratio, scaleY: ratio })
    }
    obj.setCoords()
    return obj
  }

  let cursorY = Math.round(ch * (tituloPosY / 100))
  const tituloPxRef = Math.max(16, Math.round((Number(estTit.tamano) || 56) * scale))

  if (tituloTxt) {
    const titObj = construirIText(tituloTxt, estTit, cursorY, 'titulo', 'Título Portada')
    canvas.add(titObj)
    canvas.bringToFront(titObj)
    cursorY += Math.round((titObj.getScaledHeight?.() || tituloPxRef * 1.12) + tituloPxRef * 0.22)
  }

  if (subtituloTxt) {
    const subObj = construirIText(subtituloTxt, estSub, cursorY, 'subtitulo', 'Subtítulo Portada')
    canvas.add(subObj)
    canvas.bringToFront(subObj)
  }

  if (autorTxt) {
    const autTop = Math.round(ch * (autorPosY / 100))
    const autObj = construirIText(autorTxt, estAut, autTop, 'autor', 'Autor Portada')
    canvas.add(autObj)
    canvas.bringToFront(autObj)
  }
}

export { MEP_CUSTOM_PROPS }

const { width: CANVAS_W, height: CANVAS_H } = CANVAS_DIMENSIONES

// Guardas de seguridad para Fabric.js: evitan clearRect sobre contextos nulos al desmontar
export const esCanvasFabricVivo = (canvas) =>
  Boolean(canvas && canvas.lowerCanvasEl && canvas.contextContainer)

export const safeRenderAll = (canvas) => {
  if (esCanvasFabricVivo(canvas)) {
    try {
      canvas.renderAll()
    } catch {}
  }
}

export const safeRequestRenderAll = (canvas) => {
  if (esCanvasFabricVivo(canvas)) {
    try {
      canvas.requestRenderAll()
    } catch {}
  }
}

export const safeDisposeCanvas = (canvas) => {
  if (esCanvasFabricVivo(canvas)) {
    try {
      canvas.dispose()
    } catch {}
  }
}

export const FUENTES_DISPONIBLES = [
  { id: 'Comic Relief', label: 'Comic Relief' },
  { id: 'Bangers', label: 'Bangers' },
  { id: 'Comic Neue', label: 'Comic Neue' },
  { id: 'Oswald', label: 'Oswald' },
  { id: 'Chango', label: 'Chango' },
  { id: 'Cinzel', label: 'Cinzel' },
  { id: 'Bebas Neue', label: 'Bebas Neue' },
  { id: 'Playfair Display', label: 'Playfair Display' },
  { id: 'Georgia', label: 'Georgia' },
  { id: 'Inter', label: 'Inter' },
  { id: 'Arial', label: 'Arial' },
]

export const COLORES_PRESET = [
  '#000000',
  '#FFFFFF',
  '#E53E3E',
  '#2563EB',
  '#16A34A',
  '#D97706',
  '#7C3AED'
]

// Helper: detectar si un objeto Fabric es un marco/viñeta (Rect, Polygon, Circle, Ellipse o Path)
export const esObjetoMarco = (obj) => {
  if (!obj) return false
  const t = obj.data?.tipo || obj.data?.type
  return t === 'vineta' || t === 'panel'
}

// Helper: normalizar URL de imagen del backend/uploads
const normalizarUrlImagen = (imagenSrc) => {
  if (typeof imagenSrc !== 'string' || !imagenSrc) return ''
  if (imagenSrc.startsWith('http://') || imagenSrc.startsWith('https://') || imagenSrc.startsWith('data:') || imagenSrc.startsWith('blob:')) {
    return imagenSrc
  }
  const backendBase = import.meta.env.VITE_API_URL || 'http://127.0.0.1:8000'
  return `${backendBase}${imagenSrc.startsWith('/') ? '' : '/'}${imagenSrc}`
}

// Cargador infalible de imágenes para Fabric.js:
// 1. Intenta fetch(mode: 'cors', cache: 'no-store') -> Blob -> DataURL (evita bloqueos CORS/caché con localhost:8000/uploads y mantiene canvas untainted + serializable)
// 2. Fallback a fabric.Image.fromURL con crossOrigin: 'anonymous'
// 3. Último fallback a fabric.Image.fromURL sin crossOrigin
export const cargarImagenFabricSegura = (imagenSrc, onLoaded) => {
  const srcFinal = normalizarUrlImagen(imagenSrc)
  if (!srcFinal) return

  const intentarFromURL = (url, conCors, onFail) => {
    fabric.Image.fromURL(
      url,
      (img) => {
        const w = img?.width || img?.getElement?.()?.naturalWidth || 0
        const h = img?.height || img?.getElement?.()?.naturalHeight || 0
        if (img && w > 0 && h > 0) {
          onLoaded?.(img)
        } else {
          onFail?.()
        }
      },
      conCors ? { crossOrigin: 'anonymous' } : undefined
    )
  }

  if (srcFinal.startsWith('data:') || srcFinal.startsWith('blob:')) {
    intentarFromURL(srcFinal, false, () => {})
    return
  }

  // Estrategia 1: fetch -> Blob -> ObjectURL (rápido, sin taint CORS, inmune al caché sin-CORS de <img>)
  fetch(srcFinal, { mode: 'cors', cache: 'no-store' })
    .then((resp) => {
      if (!resp.ok) throw new Error(`HTTP ${resp.status}`)
      return resp.blob()
    })
    .then(
      (blob) =>
        new Promise((resolve, reject) => {
          const reader = new FileReader()
          reader.onloadend = () => (reader.result ? resolve(reader.result) : reject(new Error('Empty dataURL')))
          reader.onerror = reject
          reader.readAsDataURL(blob)
        })
    )
    .then((dataUrl) => {
      intentarFromURL(dataUrl, false, () => {
        intentarFromURL(srcFinal, true, () => intentarFromURL(srcFinal, false, () => {}))
      })
    })
    .catch(() => {
      // Estrategia 2: fromURL con crossOrigin anonymous -> Fallback 3: sin crossOrigin
      const sep = srcFinal.includes('?') ? '&' : '?'
      const urlCacheBust = `${srcFinal}${sep}mep_cors=1`
      intentarFromURL(urlCacheBust, true, () => {
        intentarFromURL(srcFinal, false, () => {})
      })
    })
}

// Helper: descomponer transformación global real de un marco (funciona tanto solo como dentro de ActiveSelection)
const obtenerTransformGlobalMarco = (marcoObj) => {
  const inGroup = Boolean(marcoObj.group)
  if (inGroup && typeof marcoObj.calcTransformMatrix === 'function') {
    const m = marcoObj.calcTransformMatrix()
    const d = fabric.util.qrDecompose(m)
    const rawW = marcoObj.width || (marcoObj.radius ? marcoObj.radius * 2 : (marcoObj.rx || 0) * 2) || 1
    const rawH = marcoObj.height || (marcoObj.radius ? marcoObj.radius * 2 : (marcoObj.ry || 0) * 2) || 1
    return {
      cx: d.translateX,
      cy: d.translateY,
      scaleX: Math.abs(d.scaleX || 1),
      scaleY: Math.abs(d.scaleY || 1),
      angle: d.angle || 0,
      scaledW: Math.max(1, rawW * Math.abs(d.scaleX || 1)),
      scaledH: Math.max(1, rawH * Math.abs(d.scaleY || 1)),
    }
  }
  marcoObj.setCoords()
  const centro = marcoObj.getCenterPoint()
  return {
    cx: centro.x,
    cy: centro.y,
    scaleX: marcoObj.scaleX || 1,
    scaleY: marcoObj.scaleY || 1,
    angle: marcoObj.angle || 0,
    scaledW: Math.max(
      1,
      marcoObj.getScaledWidth ? marcoObj.getScaledWidth() : (marcoObj.width || 1) * (marcoObj.scaleX || 1)
    ),
    scaledH: Math.max(
      1,
      marcoObj.getScaledHeight ? marcoObj.getScaledHeight() : (marcoObj.height || 1) * (marcoObj.scaleY || 1)
    ),
  }
}

// Helper: construir clipPath clonando la forma exacta del marco (Rect, Polygon, Circle, Ellipse o Path)
export const crearClipPathDesdeMarco = (marcoObj) => {
  if (!marcoObj) return null
  const tf = obtenerTransformGlobalMarco(marcoObj)
  const common = {
    left: tf.cx,
    top: tf.cy,
    originX: 'center',
    originY: 'center',
    scaleX: tf.scaleX,
    scaleY: tf.scaleY,
    angle: tf.angle,
    fill: '#000000',
    strokeWidth: 0,
    absolutePositioned: true,
  }

  if (marcoObj.type === 'rect') {
    return new fabric.Rect({
      ...common,
      width: marcoObj.width,
      height: marcoObj.height,
      rx: marcoObj.rx || 0,
      ry: marcoObj.ry || 0,
    })
  }
  if (marcoObj.type === 'circle') {
    return new fabric.Circle({
      ...common,
      radius: marcoObj.radius,
    })
  }
  if (marcoObj.type === 'ellipse') {
    return new fabric.Ellipse({
      ...common,
      rx: marcoObj.rx,
      ry: marcoObj.ry,
    })
  }
  if (marcoObj.type === 'polygon' && Array.isArray(marcoObj.points)) {
    return new fabric.Polygon(
      marcoObj.points.map((p) => ({ x: p.x, y: p.y })),
      common
    )
  }
  if (marcoObj.type === 'path' && marcoObj.path) {
    return new fabric.Path(marcoObj.path, common)
  }

  const bbox = marcoObj.getBoundingRect(true, true)
  return new fabric.Rect({
    left: bbox.left + bbox.width / 2,
    top: bbox.top + bbox.height / 2,
    originX: 'center',
    originY: 'center',
    width: Math.max(1, bbox.width),
    height: Math.max(1, bbox.height),
    fill: '#000000',
    strokeWidth: 0,
    absolutePositioned: true,
  })
}

// Helper: sincronizar clipPath y encuadre interno (siempre centrado originX/Y: 'center' y cover exacto)
export const sincronizarImagenConMarco = (canvas, marcoObj, imgOverride = null) => {
  if (!canvas || !marcoObj) return
  const marcoId = marcoObj.data?.panelId || marcoObj.data?.id || marcoObj.marcoId || marcoObj.mepId
  if (!marcoId) return

  const img =
    imgOverride ||
    canvas.getObjects().find(
      (o) =>
        (o.data?.tipo === 'panel_image' || o.data?.type === 'panel_image' || o.isPanelImage) &&
        (o.data?.panelId === marcoId || o.marcoId === marcoId)
    )
  if (!img) return

  const tf = obtenerTransformGlobalMarco(marcoObj)
  const marcoW = tf.scaledW
  const marcoH = tf.scaledH

  const imgW = Math.max(1, img.width || img.getElement?.()?.naturalWidth || 1)
  const imgH = Math.max(1, img.height || img.getElement?.()?.naturalHeight || 1)
  const baseScale = Math.max(marcoW / imgW, marcoH / imgH)
  const zoomFactor = Math.max(0.5, Math.min(3.5, img.data?.imageZoom ?? img.zoomFactor ?? 1))
  const offsetX = img.data?.imageOffsetX ?? img.offsetX ?? 0
  const offsetY = img.data?.imageOffsetY ?? img.offsetY ?? 0
  const effectiveScale = baseScale * zoomFactor

  img.set({
    originX: 'center',
    originY: 'center',
    left: tf.cx + offsetX,
    top: tf.cy + offsetY,
    scaleX: effectiveScale,
    scaleY: effectiveScale,
    angle: tf.angle,
    marcoId,
    isPanelImage: true,
    zoomFactor,
    offsetX,
    offsetY,
    baseScale,
    dirty: true,
    data: {
      ...(img.data || {}),
      tipo: 'panel_image',
      type: 'panel_image',
      panelId: marcoId,
      baseCoverScale: baseScale,
      imageZoom: zoomFactor,
      imageOffsetX: offsetX,
      imageOffsetY: offsetY,
    },
  })

  img.clipPath = crearClipPathDesdeMarco(marcoObj)
  img.setCoords()
}

// Rehidratación obligatoria post-restore (Ctrl+Z / Ctrl+Y / loadFromJSON):
// Restaura clipPath exacto, vínculos marco↔imagen, overlays FX vinculados y orden Z limpio
export const rehidratarVinculosPostRestore = (canvas) => {
  if (!esCanvasFabricVivo(canvas)) return
  const objetos = canvas.getObjects()

  // 1. Indexar todos los marcos por panelId/marcoId
  const marcosPorId = new Map()
  objetos.forEach((obj) => {
    if (esObjetoMarco(obj) || obj.isPanelFrame) {
      const pid = obj.data?.panelId || obj.data?.id || obj.marcoId || obj.mepId
      if (pid) {
        obj.set({
          selectable: true,
          evented: true,
          hasControls: true,
          marcoId: pid,
          isPanelFrame: true,
          data: { ...(obj.data || {}), tipo: 'vineta', type: 'panel', panelId: pid, id: pid },
        })
        obj.setCoords()
        marcosPorId.set(pid, obj)
      }
    }
  })

  // 2. Re-vincular cada panel_image a su marco, reconstruir su clipPath y colocarla justo debajo del marco
  const imgsVinculadas = objetos.filter(
    (o) => o.data?.tipo === 'panel_image' || o.data?.type === 'panel_image' || o.isPanelImage
  )
  imgsVinculadas.forEach((img) => {
    const pid = img.data?.panelId || img.marcoId
    const marco = pid ? marcosPorId.get(pid) : null
    if (marco) {
      img.set({
        selectable: false,
        evented: false,
        hasControls: false,
      })
      marco.set({ fill: 'rgba(255,255,255,0.001)' })
      sincronizarImagenConMarco(canvas, marco, img)
      const marcoIdx = canvas.getObjects().indexOf(marco)
      if (marcoIdx >= 0) {
        canvas.moveTo(img, marcoIdx)
      }
    }
  })

  // 3. Re-sincronizar overlays FX vinculados a un marco
  objetos.forEach((o) => {
    const t = o.data?.tipo || o.data?.type
    if ((t === 'fx_layer' || t === 'kinetic_fx') && o.data?.panelId) {
      const marco = marcosPorId.get(o.data.panelId)
      if (marco) {
        o.clipPath = crearClipPathDesdeMarco(marco)
        o.dirty = true
        o.setCoords()
      }
    }
  })

  // 4. Re-establecer orden Z limpio: siluetas de bocadillo -> textos de bocadillo -> textos libres y SFX arriba
  const shapesBocadillo = []
  const textosBocadillo = []
  const textosLibresYSfx = []
  canvas.getObjects().forEach((o) => {
    const t = o.data?.tipo || o.data?.type
    if (t === 'balloon_shape' || o.isBalloonShape) {
      shapesBocadillo.push(o)
    } else if (t === 'balloon_text' || o.isBalloonText) {
      textosBocadillo.push(o)
    } else if (['free_text', 'sfx', 'sfx_text', 'onomatopeya', 'balloon'].includes(t)) {
      textosLibresYSfx.push(o)
    }
  })

  shapesBocadillo.forEach((o) => canvas.bringToFront(o))
  textosBocadillo.forEach((o) => canvas.bringToFront(o))
  textosLibresYSfx.forEach((o) => canvas.bringToFront(o))

  canvas.discardActiveObject()
  safeRequestRenderAll(canvas)
}

// Función auxiliar para auto-renderizar marcos de plantilla de forma atómica en Fabric.js (adaptable a cualquier tamaño de página)
export const instanciarMarcosPlantilla = (canvas, plantillaKey = 'grid_4_regular') => {
  if (!esCanvasFabricVivo(canvas)) return []
  const cW = canvas.getWidth() || CANVAS_W
  const cH = canvas.getHeight() || CANVAS_H
  const plantilla = pageTemplatesData[plantillaKey] ||
    (plantillaKey === 'grid_5_dynamic' ? pageTemplatesData['grid_5_action'] :
    (plantillaKey === 'grid_3_horizontal' ? pageTemplatesData['grid_3_classic'] :
    (pageTemplatesData['grid_4_regular'] || Object.values(pageTemplatesData)[0])))
  if (!plantilla?.vinetas) return []

  const nuevosMarcos = []
  plantilla.vinetas.forEach((vin, idx) => {
    const left = Math.round(vin.x * cW)
    const top = Math.round(vin.y * cH)
    const width = Math.round(vin.w * cW)
    const height = Math.round(vin.h * cH)
    const panelId = vin.id || `panel_${Date.now()}_${idx}`

    const rect = new fabric.Rect({
      left,
      top,
      width,
      height,
      rx: 0,
      ry: 0,
      fill: 'rgba(255,255,255,0.001)',
      stroke: '#000000',
      strokeWidth: 4,
      strokeUniform: true,
      selectable: true,
      hasControls: true,
      cornerColor: '#E5A93C',
      cornerStyle: 'circle',
      cornerSize: 8,
      transparentCorners: false,
      data: {
        tipo: 'vineta',
        type: 'panel',
        panelId,
        id: panelId,
      },
    })
    canvas.add(rect)
    nuevosMarcos.push(rect)
  })

  safeRenderAll(canvas)
  return nuevosMarcos
}

// Algoritmo infalible de escalado cover absoluto, encuadre centrado y recorte exacto para cualquier marco vectorial
export const insertarImagenEnVineta = (canvas, imagenSrc, marcoObj, onDone = null) => {
  if (!esCanvasFabricVivo(canvas) || !marcoObj) return

  const marcoId = marcoObj.data?.panelId || marcoObj.data?.id || `panel_${Date.now()}`
  if (!marcoObj.data?.panelId) {
    marcoObj.set('data', { ...(marcoObj.data || {}), tipo: 'vineta', type: 'panel', panelId: marcoId, id: marcoId })
  }

  // 1. Eliminar cualquier imagen previa de este marco
  const prevImg = canvas.getObjects().find(
    (o) => (o.data?.tipo === 'panel_image' || o.data?.type === 'panel_image') && o.data?.panelId === marcoId
  )
  if (prevImg) canvas.remove(prevImg)

  cargarImagenFabricSegura(imagenSrc, (img) => {
    if (!img || !esCanvasFabricVivo(canvas)) return

    img.set({
      originX: 'center',
      originY: 'center',
      selectable: false,
      evented: false,
      hasControls: false,
      data: {
        tipo: 'panel_image',
        type: 'panel_image',
        panelId: marcoId,
        srcOriginal: imagenSrc,
        imageZoom: 1,
        imageOffsetX: 0,
        imageOffsetY: 0,
      },
    })

    canvas.add(img)
    sincronizarImagenConMarco(canvas, marcoObj)

    // Colocar la imagen justo debajo de su marco para conservar el orden de capas entre marcos
    const marcoIndex = canvas.getObjects().indexOf(marcoObj)
    if (marcoIndex >= 0) {
      canvas.moveTo(img, marcoIndex)
    } else {
      canvas.sendToBack(img)
    }

    marcoObj.set({ fill: 'rgba(255,255,255,0.001)' })

    // Mantener bocadillos, textos, onomatopeyas y efectos siempre por encima
    canvas.getObjects().forEach((o) => {
      const t = o.data?.tipo || o.data?.type
      if (
        [
          'balloon',
          'balloon_text',
          'free_text',
          'sfx',
          'sfx_text',
          'kinetic_fx',
          'balloon_shape',
          'fx_layer',
          'onomatopeya',
        ].includes(t)
      ) {
        canvas.bringToFront(o)
      }
    })

    canvas.setActiveObject(marcoObj)
    safeRequestRenderAll(canvas)
    onDone?.()
  })
}

// Colores de borde para los diferentes tipos de objetos
const COLORES = {
  vineta:                '#444444',
  bocadillo_dialogo:     '#4A90E2',
  bocadillo_pensamiento: '#9B59B6',
  bocadillo_narracion:   '#27AE60',
  texto:                 '#F0F0F0',
}

const MangaCanvas = forwardRef(function MangaCanvas({
  paginaActiva,
  plantillaActiva,
  herramientaActiva,
  onGuardar,
  onHistorialCambio,
  onVinetaSeleccionada = null,
  snappingConfig = CONFIG_SNAPPING_DEFAULT,
  zoom: zoomProp,
  onZoomChange,
  onTextoSeleccionadoChange = null,
  onObjetoSeleccionadoChange = null,
  onPageDimsChange = null,
  onHerramientaChange = null,
}, canvasRef) {

  const workspaceRef = useRef(null)
  const elementoCanvasRef = useRef(null)
  const fabricRef = useRef(null)
  const snappingConfigRef = useRef(snappingConfig)
  const guardadoTimerRef = useRef(null)
  const pageFormatRef = useRef({ ...CANVAS_DIMENSIONES })
  const [pageDimsLocal, setPageDimsLocal] = useState({ ...CANVAS_DIMENSIONES })
  const [zoomInterno, setZoomInterno] = useState(0.75)
  const zoomActual = zoomProp !== undefined ? zoomProp : zoomInterno
  const zoomActualRef = useRef(zoomActual)
  const [propiedadesTexto, setPropiedadesTexto] = useState(null)

  useEffect(() => {
    zoomActualRef.current = zoomActual
  }, [zoomActual])

  // Auto-Fit real: calcula el zoom óptimo para que el 100% de la página quepa con 32px de margen alrededor
  const ajustarVistaAutoFit = useCallback((dimsOverride = null) => {
    const el = workspaceRef.current
    if (!el) return
    const cW = dimsOverride?.width || fabricRef.current?.getWidth() || pageFormatRef.current.width || CANVAS_W
    const cH = dimsOverride?.height || fabricRef.current?.getHeight() || pageFormatRef.current.height || CANVAS_H
    const availW = Math.max(180, el.clientWidth - 64)
    const availH = Math.max(180, el.clientHeight - 64)
    const fit = Math.max(0.25, Math.min(1.5, Math.min(availW / cW, availH / cH)))
    const rounded = Math.round(fit * 100) / 100
    setZoomInterno(rounded)
    onZoomChange?.(rounded)
  }, [onZoomChange])

  // ResizeObserver sobre el área central: dispara Auto-Fit al abrir, redimensionar ventana o colapsar/expandir cajón
  useEffect(() => {
    const el = workspaceRef.current
    if (!el) return
    let rafId = null
    const triggerFit = () => {
      if (rafId) cancelAnimationFrame(rafId)
      rafId = requestAnimationFrame(() => ajustarVistaAutoFit())
    }
    triggerFit()
    if (typeof ResizeObserver === 'undefined') return () => { if (rafId) cancelAnimationFrame(rafId) }
    const ro = new ResizeObserver(() => triggerFit())
    ro.observe(el)
    return () => {
      ro.disconnect()
      if (rafId) cancelAnimationFrame(rafId)
    }
  }, [ajustarVistaAutoFit])

  // Zoom con Ctrl + rueda sobre el espacio de trabajo
  useEffect(() => {
    const el = workspaceRef.current
    if (!el) return
    const handleWheel = (e) => {
      if (!e.ctrlKey && !e.metaKey) return
      e.preventDefault()
      const delta = e.deltaY < 0 ? 0.08 : -0.08
      const next = Math.max(0.25, Math.min(2.0, Math.round((zoomActualRef.current + delta) * 100) / 100))
      setZoomInterno(next)
      onZoomChange?.(next)
    }
    el.addEventListener('wheel', handleWheel, { passive: false })
    return () => el.removeEventListener('wheel', handleWheel)
  }, [onZoomChange])

  // Construye resumen serializable para ContextualTopBar
  const construirResumenSeleccion = useCallback((obj) => {
    const canvas = fabricRef.current
    if (!canvas || !obj) return null
    const tipo = obj.data?.type || obj.data?.tipo || obj.tipo || ''

    // 1. Marco / Viñeta (Rect, Circle, Ellipse, Polygon o Path)
    if (tipo === 'panel' || tipo === 'vineta' || (obj.type === 'rect' && !obj.data?.balloonId)) {
      const panelId = obj.data?.panelId || obj.data?.id
      const img = panelId
        ? canvas.getObjects().find(
            (o) => (o.data?.tipo === 'panel_image' || o.data?.type === 'panel_image') && o.data?.panelId === panelId
          )
        : null
      return {
        kind: 'panel',
        panelId,
        shapeType: obj.type,
        width: obj.getScaledWidth ? obj.getScaledWidth() : obj.width * (obj.scaleX || 1),
        height: obj.getScaledHeight ? obj.getScaledHeight() : obj.height * (obj.scaleY || 1),
        angle: obj.angle || 0,
        strokeWidth: obj.strokeWidth ?? 4,
        stroke: typeof obj.stroke === 'string' ? obj.stroke : '#000000',
        fill: typeof obj.fill === 'string' ? obj.fill : '#FFFFFF',
        rx: obj.rx || 0,
        hasImage: Boolean(img),
        imageZoom: img?.data?.imageZoom ?? 1,
        imageOffsetX: img?.data?.imageOffsetX ?? 0,
        imageOffsetY: img?.data?.imageOffsetY ?? 0,
      }
    }

    // 2. Bocadillo (shape o text vinculado por balloonId)
    if (tipo === 'balloon_shape' || tipo === 'balloon_text' || tipo === 'balloon' || obj.data?.balloonId) {
      const bId = obj.data?.balloonId
      const shapeObj =
        tipo === 'balloon_shape'
          ? obj
          : canvas.getObjects().find((o) => o.data?.type === 'balloon_shape' && o.data?.balloonId === bId)
      const textObj =
        tipo === 'balloon_text' || obj.type === 'i-text' || obj.type === 'textbox'
          ? obj
          : canvas.getObjects().find((o) => o.data?.type === 'balloon_text' && o.data?.balloonId === bId)
      const txtStr = textObj?.text || ''
      return {
        kind: 'balloon',
        balloonId: bId,
        fontFamily: textObj?.fontFamily || 'Comic Neue',
        fontSize: textObj?.fontSize || 18,
        textColor: typeof textObj?.fill === 'string' ? textObj.fill : '#111111',
        textAlign: textObj?.textAlign || 'center',
        isBold: textObj?.fontWeight === 'bold' || textObj?.fontWeight === 700 || textObj?.fontWeight === '700',
        isItalic: textObj?.fontStyle === 'italic',
        isUppercase: Boolean(txtStr) && txtStr === txtStr.toUpperCase() && txtStr !== txtStr.toLowerCase(),
        textStroke: typeof textObj?.stroke === 'string' && textObj.stroke ? textObj.stroke : '#000000',
        textStrokeWidth: textObj?.strokeWidth || 0,
        lineHeight: textObj?.lineHeight ?? 1.15,
        shapeFill: typeof shapeObj?.fill === 'string' ? shapeObj.fill : '#FFFFFF',
        shapeStroke: typeof shapeObj?.stroke === 'string' ? shapeObj.stroke : '#111111',
        shapeStrokeWidth: shapeObj?.strokeWidth ?? 3,
        angle: shapeObj?.angle ?? obj.angle ?? 0,
      }
    }

    // 3. Onomatopeya SFX
    if (tipo === 'sfx_text' || tipo === 'onomatopeya') {
      const txtStr = obj.text || ''
      return {
        kind: 'sfx',
        fontFamily: obj.fontFamily || 'Bangers',
        fontSize: obj.fontSize || 44,
        textColor: typeof obj.fill === 'string' ? obj.fill : '#E53E3E',
        textAlign: obj.textAlign || 'center',
        isBold: obj.fontWeight === 'bold' || obj.fontWeight === 700 || obj.fontWeight === '700',
        isItalic: obj.fontStyle === 'italic',
        isUppercase: Boolean(txtStr) && txtStr === txtStr.toUpperCase() && txtStr !== txtStr.toLowerCase(),
        textStroke: typeof obj.stroke === 'string' && obj.stroke ? obj.stroke : '#000000',
        textStrokeWidth: obj.strokeWidth || 0,
        lineHeight: obj.lineHeight ?? 1.15,
        opacity: obj.opacity ?? 1,
        angle: obj.angle || 0,
      }
    }

    // 4. Overlay FX
    if (tipo === 'fx_layer' || tipo === 'kinetic_fx') {
      return {
        kind: 'fx',
        opacity: obj.opacity ?? 1,
        angle: obj.angle || 0,
      }
    }

    // 5. Imagen libre (o imagen de marco en modo reencuadre) / texto libre
    if (obj.type === 'image') {
      return {
        kind: 'image',
        isPanelImage: tipo === 'panel_image',
        opacity: obj.opacity ?? 1,
        strokeWidth: obj.strokeWidth ?? 0,
        stroke: typeof obj.stroke === 'string' ? obj.stroke : '#000000',
        angle: obj.angle || 0,
      }
    }
    if (obj.type === 'i-text' || obj.type === 'textbox' || obj.type === 'text') {
      const txtStr = obj.text || ''
      return {
        kind: 'text',
        fontFamily: obj.fontFamily || 'Comic Neue',
        fontSize: obj.fontSize || 20,
        textColor: typeof obj.fill === 'string' ? obj.fill : '#111111',
        textAlign: obj.textAlign || 'center',
        isBold: obj.fontWeight === 'bold' || obj.fontWeight === 700 || obj.fontWeight === '700',
        isItalic: obj.fontStyle === 'italic',
        isUppercase: Boolean(txtStr) && txtStr === txtStr.toUpperCase() && txtStr !== txtStr.toLowerCase(),
        textStroke: typeof obj.stroke === 'string' && obj.stroke ? obj.stroke : '#000000',
        textStrokeWidth: obj.strokeWidth || 0,
        lineHeight: obj.lineHeight ?? 1.15,
        opacity: obj.opacity ?? 1,
        angle: obj.angle || 0,
      }
    }
    return null
  }, [])

  const notificarSeleccion = useCallback((obj) => {
    onObjetoSeleccionadoChange?.(construirResumenSeleccion(obj))
  }, [construirResumenSeleccion, onObjetoSeleccionadoChange])

  // Hook dedicado de historial (Ctrl+Z / Ctrl+Y)
  const {
    guardarEstado,
    deshacer: historyUndo,
    rehacer: historyRedo,
    reiniciarHistorial,
    setRestoringHistory,
    puedeDeshacer,
    puedeRehacer,
  } = useCanvasHistory(30)

  const ejecutarPostRestore = useCallback(
    (c, meta = null) => {
      rehidratarVinculosPostRestore(c)
      if (meta?.width && meta?.height) {
        const pf = { width: meta.width, height: meta.height, formatId: pageFormatRef.current?.formatId || 'personalizado' }
        pageFormatRef.current = pf
        setPageDimsLocal(pf)
        onPageDimsChange?.(pf)
      }
      notificarSeleccion(null)
    },
    [notificarSeleccion, onPageDimsChange]
  )

  // ─── GESTIÓN DE PROPIEDADES TIPOGRÁFICAS (INSPECTOR & TOOLBAR) ─────────────

  const obtenerTextoActivo = () => {
    const canvas = fabricRef.current
    if (!canvas) return null
    const obj = canvas.getActiveObject()
    if (!obj) return null

    let textObj = null
    let shapeObj = null

    if (obj.type === 'textbox' || obj.type === 'i-text' || obj.type === 'text') {
      textObj = obj
      if (obj.data?.balloonId) {
        shapeObj = canvas.getObjects().find(o => o.data?.type === 'balloon_shape' && o.data?.balloonId === obj.data.balloonId)
      }
    } else if (obj.data?.type === 'balloon_shape') {
      shapeObj = obj
      textObj = canvas.getObjects().find(o => o.data?.type === 'balloon_text' && o.data?.balloonId === obj.data.balloonId)
    } else if (obj.type === 'group' && (obj.data?.type === 'balloon' || obj.data?.tipo === 'bocadillo' || obj.data?.tipo?.startsWith('bocadillo'))) {
      textObj = obj.getObjects().find(o => o.type === 'i-text' || o.type === 'textbox' || o.type === 'text')
      shapeObj = obj.getObjects().find(o => o !== textObj)
    }

    if (textObj) {
      return {
        targetObj: obj,
        textObj,
        shapeObj,
        fontFamily: textObj.fontFamily || 'Comic Relief',
        fontSize: Math.round(textObj.fontSize || 18),
        isBold: textObj.fontWeight === 'bold' || textObj.fontWeight === 700 || textObj.fontWeight === '700',
        isItalic: textObj.fontStyle === 'italic',
        textAlign: textObj.textAlign || 'center',
        color: typeof textObj.fill === 'string' ? textObj.fill : '#000000',
        stroke: typeof textObj.stroke === 'string' ? textObj.stroke : '#000000',
        strokeWidth: textObj.strokeWidth || 0,
        hasShadow: !!textObj.shadow,
        shapeFill: shapeObj?.fill || '#FFFFFF',
        shapeStroke: shapeObj?.stroke || '#000000',
        shapeStrokeWidth: shapeObj?.strokeWidth || 2,
        isBalloon: !!shapeObj || obj.data?.type === 'balloon_text' || obj.data?.type === 'balloon_shape',
        isSFX: obj.data?.type === 'sfx_text' || obj.data?.tipo === 'onomatopeya'
      }
    }
    return null
  }

  const actualizarPropiedadTexto = (propiedad, valor) => {
    const info = obtenerTextoActivo()
    if (!info || !fabricRef.current) return
    const canvas = fabricRef.current
    const { targetObj, textObj } = info
    if (!textObj) return

    textObj.set(propiedad, valor)
    if (propiedad === 'stroke' || propiedad === 'strokeWidth') {
      textObj.set('paintFirst', 'stroke')
    }
    if (targetObj && targetObj.type === 'group') {
      targetObj.addWithUpdate()
    }
    canvas.renderAll()
    guardarEstado(canvas)

    const updated = {
      ...info,
      [propiedad === 'fontWeight' ? 'isBold' : propiedad === 'fontStyle' ? 'isItalic' : propiedad]:
        propiedad === 'fontWeight' ? (valor === 'bold' || valor === 700 || valor === '700') :
        propiedad === 'fontStyle' ? (valor === 'italic') : valor,
      fontSize: propiedad === 'fontSize' ? valor : info.fontSize,
      fontFamily: propiedad === 'fontFamily' ? valor : info.fontFamily,
      textAlign: propiedad === 'textAlign' ? valor : info.textAlign,
      color: propiedad === 'fill' ? valor : info.color,
      stroke: propiedad === 'stroke' ? valor : info.stroke,
      strokeWidth: propiedad === 'strokeWidth' ? valor : info.strokeWidth,
    }
    setPropiedadesTexto(updated)
    onTextoSeleccionadoChange?.(updated)
    notificarSeleccion(info.targetObj)
  }

  const setTextStroke = (color, width) => {
    const info = obtenerTextoActivo()
    if (!info || !fabricRef.current) return
    const canvas = fabricRef.current
    const { textObj } = info
    if (!textObj) return

    if (color !== undefined) textObj.set('stroke', color)
    if (width !== undefined) textObj.set('strokeWidth', width)
    textObj.set('paintFirst', 'stroke')
    canvas.renderAll()
    guardarEstado(canvas)

    const updated = {
      ...info,
      stroke: color !== undefined ? color : info.stroke,
      strokeWidth: width !== undefined ? width : info.strokeWidth
    }
    setPropiedadesTexto(updated)
    onTextoSeleccionadoChange?.(updated)
    notificarSeleccion(info.targetObj)
  }

  const setTextShadow = (tipo = 'none') => {
    const info = obtenerTextoActivo()
    if (!info || !fabricRef.current) return
    const canvas = fabricRef.current
    const { textObj } = info
    if (!textObj) return

    if (tipo === 'none') {
      textObj.set('shadow', null)
    } else if (tipo === 'sutil') {
      textObj.set('shadow', new fabric.Shadow({
        color: 'rgba(0,0,0,0.35)',
        blur: 4,
        offsetX: 2,
        offsetY: 2
      }))
    } else if (tipo === 'impacto') {
      textObj.set('shadow', new fabric.Shadow({
        color: 'rgba(0,0,0,0.7)',
        blur: 8,
        offsetX: 3,
        offsetY: 3
      }))
    } else if (tipo === 'fuerte') {
      textObj.set('shadow', new fabric.Shadow({
        color: 'rgba(0,0,0,0.85)',
        blur: 14,
        offsetX: 4,
        offsetY: 4
      }))
    }
    canvas.renderAll()
    guardarEstado(canvas)

    const updated = {
      ...info,
      hasShadow: tipo !== 'none'
    }
    setPropiedadesTexto(updated)
    onTextoSeleccionadoChange?.(updated)
    notificarSeleccion(info.targetObj)
  }

  const setShapeFill = (color) => {
    const info = obtenerTextoActivo()
    if (!info || !fabricRef.current) return
    const canvas = fabricRef.current
    const { shapeObj, targetObj } = info
    const target = shapeObj || (targetObj?.data?.type === 'balloon_shape' ? targetObj : null)
    if (!target) return

    target.set('fill', color)
    if (target.type === 'group' && target.getObjects) {
      target.getObjects().forEach(o => o.set('fill', color))
    }
    canvas.renderAll()
    guardarEstado(canvas)

    const updated = {
      ...info,
      shapeFill: color
    }
    setPropiedadesTexto(updated)
    onTextoSeleccionadoChange?.(updated)
    notificarSeleccion(info.targetObj)
  }

  const setShapeStroke = (color, width) => {
    const info = obtenerTextoActivo()
    if (!info || !fabricRef.current) return
    const canvas = fabricRef.current
    const { shapeObj, targetObj } = info
    const target = shapeObj || (targetObj?.data?.type === 'balloon_shape' ? targetObj : null)
    if (!target) return

    if (color !== undefined) {
      target.set('stroke', color)
      if (target.type === 'group' && target.getObjects) {
        target.getObjects().forEach(o => o.set('stroke', color))
      }
    }
    if (width !== undefined) {
      target.set('strokeWidth', width)
      if (target.type === 'group' && target.getObjects) {
        target.getObjects().forEach(o => o.set('strokeWidth', width))
      }
    }
    target.set('strokeUniform', true)
    canvas.renderAll()
    guardarEstado(canvas)

    const updated = {
      ...info,
      shapeStroke: color !== undefined ? color : info.shapeStroke,
      shapeStrokeWidth: width !== undefined ? width : info.shapeStrokeWidth
    }
    setPropiedadesTexto(updated)
    onTextoSeleccionadoChange?.(updated)
    notificarSeleccion(info.targetObj)
  }

  const cambiarTamanoTexto = (delta) => {
    const info = obtenerTextoActivo()
    if (!info) return
    const actual = info.fontSize || 18
    const nuevo = Math.max(10, Math.min(120, actual + delta))
    actualizarPropiedadTexto('fontSize', nuevo)
  }

  const toggleNegrita = () => {
    const info = obtenerTextoActivo()
    if (!info) return
    const nuevoValor = info.isBold ? 'normal' : 'bold'
    actualizarPropiedadTexto('fontWeight', nuevoValor)
  }

  const toggleCursiva = () => {
    const info = obtenerTextoActivo()
    if (!info) return
    const nuevoValor = info.isItalic ? 'normal' : 'italic'
    actualizarPropiedadTexto('fontStyle', nuevoValor)
  }

  const toggleMayusculas = () => {
    const info = obtenerTextoActivo()
    if (!info || !fabricRef.current) return
    const canvas = fabricRef.current
    const { textObj, targetObj } = info
    if (!textObj) return
    const currentText = textObj.text || ''
    const isCurrentlyUpper = Boolean(currentText) && currentText === currentText.toUpperCase() && currentText !== currentText.toLowerCase()
    if (isCurrentlyUpper) {
      const restored = textObj.data?.originalText || (currentText.charAt(0).toUpperCase() + currentText.slice(1).toLowerCase())
      textObj.set('text', restored)
    } else {
      textObj.set('data', { ...(textObj.data || {}), originalText: currentText })
      textObj.set('text', currentText.toUpperCase())
    }
    textObj.setCoords()
    canvas.renderAll()
    guardarEstado(canvas)
    notificarSeleccion(targetObj)
  }

  const setLineHeight = (valor) => {
    const lh = Math.max(0.8, Math.min(2.5, Number(valor) || 1.15))
    actualizarPropiedadTexto('lineHeight', lh)
  }

  // Helper interno: bloquear cualquier panel_image que estuviera en modo reencuadre interactivo
  const finalizarReencuadreActivo = useCallback((canvas, ignorarObj = null) => {
    if (!canvas) return
    let huboCambio = false
    canvas.getObjects().forEach((o) => {
      if ((o.data?.tipo === 'panel_image' || o.data?.type === 'panel_image') && o.selectable && o !== ignorarObj) {
        const panelId = o.data?.panelId
        const marco = canvas.getObjects().find((m) => esObjetoMarco(m) && (m.data?.panelId === panelId || m.data?.id === panelId))
        if (marco) {
          const centro = marco.getCenterPoint()
          const baseScale = o.data?.baseCoverScale || Math.max(
            marco.getScaledWidth() / Math.max(1, o.width || 1),
            marco.getScaledHeight() / Math.max(1, o.height || 1)
          )
          const nextZoom = Math.max(0.5, Math.min(3.5, (o.scaleX || baseScale) / Math.max(0.0001, baseScale)))
          o.set({
            selectable: false,
            evented: false,
            hasControls: false,
            data: {
              ...(o.data || {}),
              imageZoom: nextZoom,
              imageOffsetX: (o.left || centro.x) - centro.x,
              imageOffsetY: (o.top || centro.y) - centro.y,
            },
          })
          sincronizarImagenConMarco(canvas, marco)
          const marcoIdx = canvas.getObjects().indexOf(marco)
          if (marcoIdx >= 0) canvas.moveTo(o, marcoIdx)
        } else {
          o.set({ selectable: false, evented: false, hasControls: false })
        }
        huboCambio = true
      }
    })
    if (huboCambio) {
      canvas.requestRenderAll()
    }
  }, [])

  useEffect(() => {
    snappingConfigRef.current = snappingConfig
  }, [snappingConfig])

  useEffect(() => {
    onHistorialCambio?.({ puedeDeshacer, puedeRehacer })
  }, [puedeDeshacer, puedeRehacer, onHistorialCambio])

  // ─── INICIALIZAR FABRIC.JS ──────────────────────────────────────────────

  useEffect(() => {
    if (!elementoCanvasRef.current) return 

    const canvas = new fabric.Canvas(elementoCanvasRef.current, { 
      width: CANVAS_W,
      height: CANVAS_H,
      backgroundColor: '#FFFFFF',
      selection: true,
      selectionKey: ['ctrlKey', 'shiftKey'],
      preserveObjectStacking: true,
    })

    // Envolver renderAll / requestRenderAll / clear en la instancia para blindar
    // también los callbacks internos de requestAnimationFrame de Fabric tras unmount
    const origRenderAll = canvas.renderAll.bind(canvas)
    canvas.renderAll = (...args) => {
      if (!esCanvasFabricVivo(canvas)) return canvas
      return origRenderAll(...args)
    }
    canvas.renderAllBound = canvas.renderAll.bind(canvas)

    const origRequestRenderAll = canvas.requestRenderAll.bind(canvas)
    canvas.requestRenderAll = (...args) => {
      if (!esCanvasFabricVivo(canvas)) return canvas
      return origRequestRenderAll(...args)
    }

    const origClear = canvas.clear.bind(canvas)
    canvas.clear = (...args) => {
      if (!esCanvasFabricVivo(canvas)) return canvas
      return origClear(...args)
    }

    fabricRef.current = canvas

    // Helper: sincronizar marcos (incluidos los que estén dentro de una ActiveSelection múltiple)
    const sincronizarTargetOMultiple = (target) => {
      if (!target) return
      if (target.type === 'activeSelection' && typeof target.getObjects === 'function') {
        target.getObjects().forEach((child) => {
          if (esObjetoMarco(child)) {
            sincronizarImagenConMarco(canvas, child)
          }
        })
      } else if (esObjetoMarco(target)) {
        sincronizarImagenConMarco(canvas, target)
      }
    }

    // Guardar estado inicial en historial
    reiniciarHistorial(canvas)

    // Evento: cambios en el canvas (sincronizar clipPath de marco único o ActiveSelection múltiple + 1 paso de historial)
    const alModificar = (e) => {
      limpiarGuias(canvas)
      const target = e?.target
      if (target && (esObjetoMarco(target) || target.type === 'activeSelection')) {
        sincronizarTargetOMultiple(target)
      } else if (target && (target.data?.tipo === 'panel_image' || target.data?.type === 'panel_image')) {
        const panelId = target.data?.panelId
        const marco = canvas.getObjects().find((m) => esObjetoMarco(m) && (m.data?.panelId === panelId || m.data?.id === panelId))
        if (marco) {
          const centro = marco.getCenterPoint()
          const baseScale = target.data?.baseCoverScale || Math.max(
            marco.getScaledWidth() / Math.max(1, target.width || 1),
            marco.getScaledHeight() / Math.max(1, target.height || 1)
          )
          target.set('data', {
            ...(target.data || {}),
            imageZoom: Math.max(0.5, Math.min(3.5, (target.scaleX || baseScale) / Math.max(0.0001, baseScale))),
            imageOffsetX: (target.left || centro.x) - centro.x,
            imageOffsetY: (target.top || centro.y) - centro.y,
          })
          target.dirty = true
        }
      }
      if (target) {
        notificarSeleccion(target)
      }
      guardarEstado(canvas)
    }

    canvas.on('object:modified', alModificar)
    canvas.on('path:created', () => {
      guardarEstado(canvas)
    })

    // Snapping y sincronización de marcos (clipPath) + bocadillos durante movimiento (simple o múltiple)
    canvas.on('object:moving', (e) => {
      const target = e.target
      if (!target) return
      const esImgReencuadre = target.data?.tipo === 'panel_image' || target.data?.type === 'panel_image'
      if (snappingConfigRef.current && !esImgReencuadre) {
        procesarSnapping(canvas, target, snappingConfigRef.current)
      }
      if (esObjetoMarco(target) || target.type === 'activeSelection') {
        sincronizarTargetOMultiple(target)
      }
      // Sincronizar posición entre silueta y caja de texto desacoplada
      if (target.data?.type === 'balloon_shape') {
        const textObj = canvas.getObjects().find(o => o.data?.type === 'balloon_text' && o.data?.balloonId === target.data.balloonId)
        if (textObj) {
          textObj.set({ left: target.left, top: target.top })
          textObj.setCoords()
        }
      } else if (target.data?.type === 'balloon_text') {
        const shapeObj = canvas.getObjects().find(o => o.data?.type === 'balloon_shape' && o.data?.balloonId === target.data.balloonId)
        if (shapeObj) {
          shapeObj.set({ left: target.left, top: target.top })
          shapeObj.setCoords()
        }
      }
    })

    // Sincronización al escalar marco (simple o múltiple) o bocadillo
    canvas.on('object:scaling', (e) => {
      const target = e.target
      if (!target) return
      if (esObjetoMarco(target) || target.type === 'activeSelection') {
        sincronizarTargetOMultiple(target)
        notificarSeleccion(target)
      }
      if (target.data?.type === 'balloon_shape') {
        const textObj = canvas.getObjects().find(o => o.data?.type === 'balloon_text' && o.data?.balloonId === target.data.balloonId)
        if (textObj) {
          const currentW = target.width * target.scaleX
          const usableW = Math.max(70, currentW * 0.72)
          textObj.set({
            left: target.left,
            top: target.top,
            width: usableW,
            scaleX: 1,
            scaleY: 1
          })
          textObj.setCoords()
        }
      }
    })

    canvas.on('object:rotating', (e) => {
      const target = e.target
      if (!target) return
      if (esObjetoMarco(target) || target.type === 'activeSelection') {
        sincronizarTargetOMultiple(target)
      }
      if (target.data?.type === 'balloon_shape') {
        const textObj = canvas.getObjects().find(o => o.data?.type === 'balloon_text' && o.data?.balloonId === target.data.balloonId)
        if (textObj) {
          textObj.set({ angle: target.angle || 0 })
          textObj.setCoords()
        }
      }
      notificarSeleccion(target)
    })

    canvas.on('mouse:up', () => {
      limpiarGuias(canvas)
    })

    // Doble clic: editar texto inline O activar reencuadre suave de imagen dentro de un marco
    const alHacerDobleClic = (e) => {
      const target = e.target
      if (!target) return
      const canvasActual = fabricRef.current
      if (!canvasActual) return

      // 0. Doble clic sobre marco con imagen -> activar reencuadre interactivo suave
      if (esObjetoMarco(target)) {
        const pId = target.data?.panelId || target.data?.id
        const img = pId
          ? canvasActual.getObjects().find(
              (o) => (o.data?.tipo === 'panel_image' || o.data?.type === 'panel_image') && o.data?.panelId === pId
            )
          : null
        if (img) {
          finalizarReencuadreActivo(canvasActual, img)
          img.set({
            selectable: true,
            evented: true,
            hasControls: true,
            lockRotation: true,
            cornerColor: '#38BDF8',
            borderColor: '#38BDF8',
            cornerStyle: 'circle',
            cornerSize: 8,
            transparentCorners: false,
          })
          canvasActual.setActiveObject(img)
          canvasActual.requestRenderAll()
          notificarSeleccion(img)
        }
        return
      }

      // Edición nativa inmediata en Textbox o IText
      if (target.type === 'textbox' || target.type === 'i-text' || target.type === 'text') {
        if (target.enterEditing) {
          canvasActual.setActiveObject(target)
          target.enterEditing()
          if (target.selectAll) target.selectAll()
          canvasActual.renderAll()
        }
        return
      }

      // Si hace doble clic en la silueta, transferir foco a su caja de texto vinculada
      if (target.data?.type === 'balloon_shape') {
        const textObj = canvasActual.getObjects().find(o => o.data?.type === 'balloon_text' && o.data?.balloonId === target.data.balloonId)
        if (textObj && textObj.enterEditing) {
          canvasActual.setActiveObject(textObj)
          textObj.enterEditing()
          if (textObj.selectAll) textObj.selectAll()
          canvasActual.renderAll()
        }
        return
      }

      // Compatibilidad con bocadillos legacy agrupados en fabric.Group
      const esBocadillo = target.type === 'group' && (
        target.data?.type === 'balloon' || 
        target.data?.tipo === 'bocadillo' || 
        target.data?.tipo?.startsWith('bocadillo')
      )

      if (esBocadillo) {
        const textObj = target.getObjects().find(o => o.type === 'i-text' || o.type === 'textbox' || o.type === 'text')
        if (!textObj) return

        const savedData = { ...(target.data || {}) }
        const savedIndex = canvasActual.getObjects().indexOf(target)
        const objects = target.getObjects()
        const otherObjs = objects.filter(o => o !== textObj)

        target.toActiveSelection()
        canvasActual.discardActiveObject()

        otherObjs.forEach(o => {
          o.selectable = false
          o.evented = false
        })

        textObj.selectable = true
        textObj.evented = true
        canvasActual.setActiveObject(textObj)

        if (textObj.enterEditing) {
          textObj.enterEditing()
          if (textObj.selectAll) {
            textObj.selectAll()
          }
        }
        canvasActual.renderAll()

        const alSalirEdicion = () => {
          textObj.off('editing:exited', alSalirEdicion)

          otherObjs.forEach(o => {
            o.selectable = true
            o.evented = true
          })

          const allObjs = [...otherObjs, textObj]
          const sel = new fabric.ActiveSelection(allObjs, { canvas: canvasActual })
          canvasActual.setActiveObject(sel)
          const newGroup = sel.toGroup()

          newGroup.set({
            cornerColor: '#E5A93C',
            cornerStyle: 'circle',
            borderColor: '#E5A93C',
            cornerSize: 8,
            transparentCorners: false,
            data: savedData
          })

          if (savedIndex >= 0) {
            newGroup.moveTo(savedIndex)
          }

          canvasActual.setActiveObject(newGroup)
          canvasActual.renderAll()
          guardarEstado(canvasActual)
        }

        textObj.on('editing:exited', alSalirEdicion)
      }
    }
    canvas.on('mouse:dblclick', alHacerDobleClic)

    // Listener para notificar al padre qué viñeta está seleccionada y gestionar los inspectores
    const comprobarSeleccion = (e) => {
      const obj = e.selected?.[0]
      finalizarReencuadreActivo(canvas, obj)
      const tipoObjeto = obj?.data?.type || obj?.data?.tipo || obj?.tipo

      if (obj && (tipoObjeto === 'panel' || tipoObjeto === 'vineta' || (obj.type === 'rect' && !obj.data?.balloonId)) && onVinetaSeleccionada) {
        onVinetaSeleccionada(obj)
      } else if (onVinetaSeleccionada) {
        onVinetaSeleccionada(null)
      }

      notificarSeleccion(obj || null)

      // Detectar objeto de texto o bocadillo para barra contextual / inspector superior
      const info = obtenerTextoActivo()
      if (info) {
        setPropiedadesTexto(info)
        onTextoSeleccionadoChange?.(info)
      } else {
        setPropiedadesTexto(null)
        onTextoSeleccionadoChange?.(null)
      }
    }

    canvas.on('selection:created', comprobarSeleccion)
    canvas.on('selection:updated', comprobarSeleccion)
    canvas.on('selection:cleared', () => {
      limpiarGuias(canvas)
      finalizarReencuadreActivo(canvas, null)
      if (onVinetaSeleccionada) onVinetaSeleccionada(null)
      setPropiedadesTexto(null)
      onTextoSeleccionadoChange?.(null)
      notificarSeleccion(null)
    })

    // Atajos de teclado completos estilo Canva (Supr, Ctrl+Z/Y, Ctrl+D, flechas 1px / Shift+flecha 10px)
    const handleKeyDown = (e) => {
      if (['INPUT', 'TEXTAREA', 'SELECT'].includes(e.target?.tagName)) return
      const activeObj = fabricRef.current?.getActiveObject()
      if (activeObj?.isEditing) return

      if (e.key === 'Delete' || e.key === 'Backspace') {
        e.preventDefault()
        _eliminarSeleccion()
        return
      }
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'z' && !e.shiftKey) {
        e.preventDefault()
        historyUndo(canvas, ejecutarPostRestore)
        return
      }
      if (
        ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'y') ||
        ((e.ctrlKey || e.metaKey) && e.shiftKey && e.key.toLowerCase() === 'z')
      ) {
        e.preventDefault()
        historyRedo(canvas, ejecutarPostRestore)
        return
      }
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'd') {
        e.preventDefault()
        canvasRef?.current?.duplicarSeleccion?.()
        return
      }

      if (activeObj && ['ArrowUp', 'ArrowDown', 'ArrowLeft', 'ArrowRight'].includes(e.key)) {
        e.preventDefault()
        const step = e.shiftKey ? 10 : 1
        const dx = e.key === 'ArrowLeft' ? -step : e.key === 'ArrowRight' ? step : 0
        const dy = e.key === 'ArrowUp' ? -step : e.key === 'ArrowDown' ? step : 0
        activeObj.set({
          left: (activeObj.left || 0) + dx,
          top: (activeObj.top || 0) + dy,
        })
        activeObj.setCoords()

        if (activeObj.type === 'activeSelection' && typeof activeObj.getObjects === 'function') {
          activeObj.getObjects().forEach((child) => {
            if (esObjetoMarco(child)) {
              sincronizarImagenConMarco(canvas, child)
            }
          })
        } else if (activeObj.data?.tipo === 'vineta' || activeObj.data?.type === 'panel') {
          sincronizarImagenConMarco(canvas, activeObj)
        }
        if (activeObj.data?.type === 'balloon_shape') {
          const textObj = canvas.getObjects().find(
            (o) => o.data?.type === 'balloon_text' && o.data?.balloonId === activeObj.data.balloonId
          )
          if (textObj) {
            textObj.set({ left: (textObj.left || 0) + dx, top: (textObj.top || 0) + dy })
            textObj.setCoords()
          }
        } else if (activeObj.data?.type === 'balloon_text') {
          const shapeObj = canvas.getObjects().find(
            (o) => o.data?.type === 'balloon_shape' && o.data?.balloonId === activeObj.data.balloonId
          )
          if (shapeObj) {
            shapeObj.set({ left: (shapeObj.left || 0) + dx, top: (shapeObj.top || 0) + dy })
            shapeObj.setCoords()
          }
        }

        canvas.renderAll()
        guardarEstado(canvas)
      }
    }
    document.addEventListener('keydown', handleKeyDown)

    return () => {
      document.removeEventListener('keydown', handleKeyDown)
      if (guardadoTimerRef.current) {
        clearInterval(guardadoTimerRef.current)
        guardadoTimerRef.current = null
      }
      fabricRef.current = null
      safeDisposeCanvas(canvas)
    }
  }, [])

  // ─── CARGAR CANVAS GUARDADO / AUTO-RENDERIZAR PLANTILLA ───────────────────

  useEffect(() => {
    if (!esCanvasFabricVivo(fabricRef.current)) return

    const canvas = fabricRef.current
    setRestoringHistory(true)
    canvas.clear()
    canvas.backgroundColor = '#FFFFFF'

    const plantillaId = paginaActiva?.layout_template || plantillaActiva || 'grid_4_regular'

    if (paginaActiva?.canvas_json) {
      let rawJson = paginaActiva.canvas_json
      let parsedObj = null
      try {
        parsedObj = typeof rawJson === 'string' ? JSON.parse(rawJson) : rawJson
      } catch {
        parsedObj = null
      }

      // Restaurar formato y dimensiones personalizadas guardadas de la página
      if (parsedObj?.pageFormat?.width && parsedObj?.pageFormat?.height) {
        const pf = {
          width: Number(parsedObj.pageFormat.width) || CANVAS_W,
          height: Number(parsedObj.pageFormat.height) || CANVAS_H,
          formatId: parsedObj.pageFormat.formatId || 'personalizado',
        }
        pageFormatRef.current = pf
        setPageDimsLocal(pf)
        canvas.setDimensions({ width: pf.width, height: pf.height })
        onPageDimsChange?.(pf)
        requestAnimationFrame(() => ajustarVistaAutoFit(pf))
      }

      const bgGuardado = parsedObj?.background || parsedObj?.backgroundColor || '#FFFFFF'

      // Cargar canvas guardado y rehidratar todos los vínculos marco↔imagen + clipPath
      canvas.loadFromJSON(parsedObj || rawJson, () => {
        if (!esCanvasFabricVivo(canvas)) return
        canvas.setBackgroundColor(bgGuardado, () => {
          if (!esCanvasFabricVivo(canvas)) return
          const objetos = canvas.getObjects().filter(o => !o.data?.esGuiaAlineacion)
          if (objetos.length === 0 && plantillaId !== 'blank') {
            instanciarMarcosPlantilla(canvas, plantillaId)
          }
          rehidratarVinculosPostRestore(canvas)
          safeRequestRenderAll(canvas)
          reiniciarHistorial(canvas)
          setRestoringHistory(false)
        })
      })
    } else if (paginaActiva?.coverConfig) {
      // Modo Portada Oficial: ajustar dimensiones exactas de portada + cargar ilustración base ocupando el 100% del lienzo
      const cw = Number(paginaActiva.coverConfig.width) || 832
      const ch = Number(paginaActiva.coverConfig.height) || 1216
      const pf = { width: cw, height: ch, formatId: 'personalizado' }
      pageFormatRef.current = pf
      setPageDimsLocal(pf)
      canvas.setDimensions({ width: cw, height: ch })
      onPageDimsChange?.(pf)
      requestAnimationFrame(() => ajustarVistaAutoFit(pf))

      const baseUrl = paginaActiva.coverConfig.baseImageUrl
      const rotulacionInicial = paginaActiva.coverConfig.rotulacion || null

      const finalizarHidratacionPortada = async () => {
        if (!esCanvasFabricVivo(canvas)) return
        await hidratarTextosRotulacionPortada(canvas, rotulacionInicial, cw, ch)
        if (!esCanvasFabricVivo(canvas)) return
        safeRequestRenderAll(canvas)
        reiniciarHistorial(canvas)
        setRestoringHistory(false)
      }

      if (baseUrl) {
        cargarImagenFabricSegura(baseUrl, (img) => {
          if (!esCanvasFabricVivo(canvas)) return
          const imgW = Math.max(1, img.width || img.getElement?.()?.naturalWidth || cw)
          const imgH = Math.max(1, img.height || img.getElement?.()?.naturalHeight || ch)
          const coverScale = Math.max(cw / imgW, ch / imgH)
          img.set({
            originX: 'center',
            originY: 'center',
            left: cw / 2,
            top: ch / 2,
            scaleX: coverScale,
            scaleY: coverScale,
            selectable: true,
            evented: true,
            hasControls: true,
            name: 'Ilustración Base Portada',
            data: {
              tipo: 'cover_background',
              type: 'cover_background',
              nombre: 'Ilustración Base Portada',
            },
          })
          canvas.add(img)
          canvas.sendToBack(img)
          finalizarHidratacionPortada()
        })
      } else {
        finalizarHidratacionPortada()
      }
    } else {
      // Página nueva: aplicar formato activo y auto-instanciar plantilla como paso 0 del historial
      const pf = pageFormatRef.current || { ...CANVAS_DIMENSIONES }
      setPageDimsLocal(pf)
      canvas.setDimensions({ width: pf.width, height: pf.height })
      onPageDimsChange?.(pf)
      requestAnimationFrame(() => ajustarVistaAutoFit(pf))
      if (plantillaId !== 'blank') {
        instanciarMarcosPlantilla(canvas, plantillaId)
      }
      safeRequestRenderAll(canvas)
      reiniciarHistorial(canvas)
      setRestoringHistory(false)
    }

    // Iniciar guardado automático cada 30 segundos (solo para páginas de capítulo, no para portada)
    if (guardadoTimerRef.current) clearInterval(guardadoTimerRef.current)
    if (paginaActiva && !paginaActiva.esPortada) {
      guardadoTimerRef.current = setInterval(() => {
        _guardarAhora()
      }, 30000)
    }
  }, [
    paginaActiva?.id,
    paginaActiva?.layout_template,
    paginaActiva?.coverConfig?.baseImageUrl,
    paginaActiva?.coverConfig?.width,
    paginaActiva?.coverConfig?.height,
    plantillaActiva,
  ])

  // ─── CAMBIAR HERRAMIENTA ────────────────────────────────────────────────

  useEffect(() => {
    if (!fabricRef.current) return
    const canvas = fabricRef.current

    if (herramientaActiva === 'seleccionar') {
      canvas.isDrawingMode = false
      canvas.defaultCursor = 'default'
      canvas.selection = true
      canvas.forEachObject(obj => {
        if (!obj.data?.esGuiaAlineacion) {
          obj.selectable = true
          obj.evented = true
        }
      })
      return
    }

    if (herramientaActiva === 'mano') {
      canvas.isDrawingMode = false
      canvas.selection = false
      canvas.defaultCursor = 'grab'
      canvas.discardActiveObject()
      canvas.renderAll()

      canvas.forEachObject(obj => {
        obj.selectable = false
        obj.evented = false
      })

      let isDragging = false
      let lastPosX = 0
      let lastPosY = 0

      const onMouseDownPan = (opt) => {
        isDragging = true
        canvas.defaultCursor = 'grabbing'
        lastPosX = opt.e.clientX
        lastPosY = opt.e.clientY
      }

      const onMouseMovePan = (opt) => {
        if (!isDragging) return
        const vpt = canvas.viewportTransform
        vpt[4] += opt.e.clientX - lastPosX
        vpt[5] += opt.e.clientY - lastPosY
        canvas.requestRenderAll()
        lastPosX = opt.e.clientX
        lastPosY = opt.e.clientY
      }

      const onMouseUpPan = () => {
        isDragging = false
        canvas.defaultCursor = 'default'
        canvas.selection = true
        canvas.setViewportTransform(canvas.viewportTransform)
        canvas.forEachObject(obj => {
          if (!obj.data?.esGuiaAlineacion) {
            obj.selectable = true
            obj.evented = true
          }
        })
        canvas.renderAll()
        onHerramientaChange?.('seleccionar')
      }

      canvas.on('mouse:down', onMouseDownPan)
      canvas.on('mouse:move', onMouseMovePan)
      canvas.on('mouse:up', onMouseUpPan)

      return () => {
        if (!esCanvasFabricVivo(canvas)) return
        canvas.defaultCursor = 'default'
        canvas.selection = true
        canvas.off('mouse:down', onMouseDownPan)
        canvas.off('mouse:move', onMouseMovePan)
        canvas.off('mouse:up', onMouseUpPan)
        canvas.forEachObject(obj => {
          if (!obj.data?.esGuiaAlineacion) {
            obj.selectable = true
            obj.evented = true
          }
        })
        safeRenderAll(canvas)
      }
    }

    if (herramientaActiva === 'texto') {
      canvas.isDrawingMode = false
      canvas.selection = false
      canvas.defaultCursor = 'text'

      const onClickTexto = (opt) => {
        if (opt.target && (opt.target.type === 'i-text' || opt.target.type === 'text' || opt.target.type === 'textbox')) {
          return
        }
        const pointer = canvas.getPointer(opt.e)
        const PADDING_SEGURIDAD = 16
        const textW = 180
        const textH = 40
        const clampedX = Math.max(PADDING_SEGURIDAD, Math.min(CANVAS_W - PADDING_SEGURIDAD - textW, pointer.x))
        const clampedY = Math.max(PADDING_SEGURIDAD, Math.min(CANVAS_H - PADDING_SEGURIDAD - textH, pointer.y))

        const nuevoTexto = new fabric.Textbox('Escribe tu texto aquí...', {
          left: clampedX,
          top: clampedY,
          fontFamily: 'Comic Relief',
          fontSize: 18,
          fill: '#000000',
          stroke: '',
          strokeWidth: 0,
          width: 180,
          splitByGrapheme: false,
          originX: 'left',
          originY: 'top',
          editable: true,
          selectable: true,
          cornerColor: '#E5A93C',
          cornerStyle: 'circle',
          borderColor: '#E5A93C',
          cornerSize: 8,
          transparentCorners: false,
          data: { tipo: 'free_text', type: 'free_text' }
        })
        canvas.add(nuevoTexto)
        canvas.setActiveObject(nuevoTexto)
        if (nuevoTexto.enterEditing) {
          nuevoTexto.enterEditing()
          if (nuevoTexto.selectAll) nuevoTexto.selectAll()
        }
        canvas.renderAll()
        guardarEstado(canvas)
        onHerramientaChange?.('seleccionar')
      }

      canvas.on('mouse:down', onClickTexto)
      return () => {
        canvas.off('mouse:down', onClickTexto)
        canvas.selection = true
        canvas.defaultCursor = 'default'
      }
    }

    if (herramientaActiva === 'pincel') {
      canvas.isDrawingMode = true
      canvas.selection = false
      if (!canvas.freeDrawingBrush) {
        canvas.freeDrawingBrush = new fabric.PencilBrush(canvas)
      }
      canvas.freeDrawingBrush.color = '#111111'
      canvas.freeDrawingBrush.width = 3
      return () => {
        canvas.isDrawingMode = false
      }
    }

    // Herramientas de inserción (viñeta, bocadillos, etc.)
    canvas.isDrawingMode = false
    canvas.defaultCursor = 'crosshair'
    canvas.selection = false

    let origenX = 0, origenY = 0
    let objetoTemp = null
    let dibujando = false

    const onMouseDown = (opt) => {
      if (opt.target) return  // Click sobre objeto existente
      const pointer = canvas.getPointer(opt.e)
      origenX = pointer.x
      origenY = pointer.y
      dibujando = true

      if (herramientaActiva === 'vineta') {
        objetoTemp = new fabric.Rect({
          left: origenX, top: origenY,
          width: 1, height: 1,
          fill: 'transparent',
          stroke: COLORES.vineta,
          strokeWidth: 2,
          selectable: true,
          hasControls: true,
          data: { tipo: 'vineta' }
        })
        canvas.add(objetoTemp)
      }
    }

    const onMouseMove = (opt) => {
      if (!dibujando || !objetoTemp) return
      const pointer = canvas.getPointer(opt.e)

      if (herramientaActiva === 'vineta') {
        const w = Math.abs(pointer.x - origenX)
        const h = Math.abs(pointer.y - origenY)
        objetoTemp.set({
          left: Math.min(pointer.x, origenX),
          top: Math.min(pointer.y, origenY),
          width: w < 10 ? 10 : w,
          height: h < 10 ? 10 : h,
        })
        canvas.renderAll()
      }
    }

    const onMouseUp = (opt) => {
      if (!dibujando) return
      dibujando = false

      if (herramientaActiva !== 'vineta' && herramientaActiva !== 'seleccionar') {
        const pointer = canvas.getPointer(opt.e)
        _crearElementoEn(pointer.x, pointer.y, herramientaActiva)
      }

      if (objetoTemp) {
        if (objetoTemp.width < 20 || objetoTemp.height < 20) {
          canvas.remove(objetoTemp)
        } else {
          canvas.setActiveObject(objetoTemp)
        }
      }

      objetoTemp = null
    }

    canvas.on('mouse:down', onMouseDown)
    canvas.on('mouse:move', onMouseMove)
    canvas.on('mouse:up', onMouseUp)

    return () => {
      canvas.off('mouse:down', onMouseDown)
      canvas.off('mouse:move', onMouseMove)
      canvas.off('mouse:up', onMouseUp)
    }
  }, [herramientaActiva])

  // ─── FUNCIONES INTERNAS ─────────────────────────────────────────────────

  const _crearElementoEn = (x, y, tipo) => {
    const canvas = fabricRef.current
    if (!canvas) return

    if (tipo === 'texto') {
      const texto = new fabric.IText('Escribe aquí', {
        left: x - 60, top: y - 15,
        fontSize: 14,
        fill: '#1A1A1A',
        fontFamily: 'Arial',
        editable: true,
        selectable: true,
        data: { tipo: 'texto' }
      })
      canvas.add(texto)
      canvas.setActiveObject(texto)
      texto.enterEditing()
      canvas.renderAll()
      return
    }

    // Bocadillos
    const ancho = 160
    const alto = 70
    const izq = x - ancho / 2
    const arr = y - alto / 2

    let bocadillo

    if (tipo === 'bocadillo_dialogo') {
      // Elipse con borde azul
      bocadillo = new fabric.Group([
        new fabric.Ellipse({
          rx: ancho / 2, ry: alto / 2,
          fill: 'white',
          stroke: COLORES.bocadillo_dialogo,
          strokeWidth: 2,
          originX: 'center', originY: 'center',
        }),
        new fabric.IText('—Diálogo—', {
          fontSize: 12,
          fill: '#1A1A1A',
          fontFamily: 'Arial',
          originX: 'center', originY: 'center',
          textAlign: 'center',
        })
      ], {
        left: izq, top: arr,
        selectable: true,
        data: { tipo: 'bocadillo_dialogo' }
      })

    } else if (tipo === 'bocadillo_pensamiento') {
      bocadillo = new fabric.Group([
        new fabric.Ellipse({
          rx: ancho / 2, ry: alto / 2,
          fill: 'white',
          stroke: COLORES.bocadillo_pensamiento,
          strokeWidth: 2,
          strokeDashArray: [5, 3],
          originX: 'center', originY: 'center',
        }),
        new fabric.IText('...pensamiento...', {
          fontSize: 11,
          fill: '#555555',
          fontFamily: 'Arial',
          fontStyle: 'italic',
          originX: 'center', originY: 'center',
          textAlign: 'center',
        })
      ], {
        left: izq, top: arr,
        selectable: true,
        data: { tipo: 'bocadillo_pensamiento' }
      })

    } else if (tipo === 'bocadillo_narracion') {
      bocadillo = new fabric.Group([
        new fabric.Rect({
          width: ancho, height: alto,
          fill: '#F8F8F0',
          stroke: COLORES.bocadillo_narracion,
          strokeWidth: 2,
          rx: 4, ry: 4,
          originX: 'center', originY: 'center',
        }),
        new fabric.IText('Narración...', {
          fontSize: 11,
          fill: '#1A1A1A',
          fontFamily: 'Arial',
          originX: 'center', originY: 'center',
          textAlign: 'center',
        })
      ], {
        left: izq, top: arr,
        selectable: true,
        data: { tipo: 'bocadillo_narracion' }
      })
    }

    if (bocadillo) {
      canvas.add(bocadillo)
      canvas.setActiveObject(bocadillo)
      canvas.renderAll()
    }
  }

  const _aplicarPlantilla = (plantilla) => {
    const canvas = fabricRef.current
    if (!canvas) return

    const vinetas = plantilla.generarVinetas()
    vinetas.forEach(v => {
      const rect = new fabric.Rect({
        left: v.left, top: v.top,
        width: v.width, height: v.height,
        fill: 'transparent',
        stroke: '#333333',
        strokeWidth: 2,
        selectable: true,
        data: { tipo: 'vineta' }
      })
      canvas.add(rect)
    })
    canvas.renderAll()
  }

  const _eliminarSeleccion = () => {
    const canvas = fabricRef.current
    if (!canvas) return
    const activos = canvas.getActiveObjects()
    if (!activos.length) return
    const extras = new Set()
    activos.forEach((obj) => {
      // Si se borra un marco, eliminar también su imagen recortada ligada
      if (obj.data?.tipo === 'vineta' || obj.data?.type === 'panel') {
        const pid = obj.data?.panelId || obj.data?.id
        if (pid) {
          canvas.getObjects().forEach((o) => {
            if ((o.data?.tipo === 'panel_image' || o.data?.type === 'panel_image') && o.data?.panelId === pid) {
              extras.add(o)
            }
          })
        }
      }
      // Si se borra parte de un bocadillo vinculado, eliminar su pareja
      if (obj.data?.balloonId) {
        const bid = obj.data.balloonId
        canvas.getObjects().forEach((o) => {
          if (o !== obj && o.data?.balloonId === bid) {
            extras.add(o)
          }
        })
      }
    })
    activos.forEach((obj) => canvas.remove(obj))
    extras.forEach((obj) => canvas.remove(obj))
    canvas.discardActiveObject()
    canvas.renderAll()
    notificarSeleccion(null)
    guardarEstado(canvas)
  }

  const _guardarAhora = useCallback(() => {
    const canvas = fabricRef.current
    if (!esCanvasFabricVivo(canvas) || !paginaActiva) return
    const json = JSON.stringify({
      ...canvas.toJSON(MEP_CUSTOM_PROPS),
      pageFormat: {
        width: canvas.getWidth() || pageFormatRef.current.width || CANVAS_W,
        height: canvas.getHeight() || pageFormatRef.current.height || CANVAS_H,
        formatId: pageFormatRef.current.formatId || 'a4_eu',
      },
    })
    onGuardar?.(json)
  }, [paginaActiva, onGuardar])

  const aplicarPlantillaExterna = (plantilla) => {
    const canvas = fabricRef.current
    if (!canvas) return
    if (!confirm('¿Aplicar plantilla? Se borrarán los elementos actuales.')) return
    canvas.clear()
    canvas.backgroundColor = '#FFFFFF'
    _aplicarPlantilla(plantilla)
    reiniciarHistorial(canvas)
  }

  // Exponer métodos al componente padre via ref
  useImperativeHandle(canvasRef, () => ({
    getFabricCanvas: () => fabricRef.current,
    registrarEstadoHistorial: () => {
      if (fabricRef.current) guardarEstado(fabricRef.current)
    },
    ajustarVistaAutoFit,
    setPageBackground: (color) => {
      const canvas = fabricRef.current
      if (!canvas) return
      canvas.setBackgroundColor(color || '#FFFFFF', () => {
        canvas.renderAll()
        guardarEstado(canvas)
      })
    },
    getCanvasJSON: () => {
      const canvas = fabricRef.current
      if (!canvas) return null
      const json = canvas.toJSON(MEP_CUSTOM_PROPS)
      return {
        ...json,
        pageFormat: {
          width: canvas.getWidth() || pageFormatRef.current.width || CANVAS_W,
          height: canvas.getHeight() || pageFormatRef.current.height || CANVAS_H,
          formatId: pageFormatRef.current.formatId || 'a4_eu',
        },
      }
    },

    // Restablecer el lienzo en Modo Portada con la ilustración base limpia al 100%
    reconstruirFondoPortada: (baseImageUrl, width = 832, height = 1216) => {
      const canvas = fabricRef.current
      if (!esCanvasFabricVivo(canvas)) return
      const cw = Number(width) || 832
      const ch = Number(height) || 1216
      const pf = { width: cw, height: ch, formatId: 'personalizado' }
      pageFormatRef.current = pf
      setPageDimsLocal(pf)
      canvas.clear()
      canvas.backgroundColor = '#FFFFFF'
      canvas.setDimensions({ width: cw, height: ch })
      onPageDimsChange?.(pf)
      requestAnimationFrame(() => ajustarVistaAutoFit(pf))
      if (baseImageUrl) {
        cargarImagenFabricSegura(baseImageUrl, (img) => {
          if (!esCanvasFabricVivo(canvas)) return
          const imgW = Math.max(1, img.width || img.getElement?.()?.naturalWidth || cw)
          const imgH = Math.max(1, img.height || img.getElement?.()?.naturalHeight || ch)
          const coverScale = Math.max(cw / imgW, ch / imgH)
          img.set({
            originX: 'center',
            originY: 'center',
            left: cw / 2,
            top: ch / 2,
            scaleX: coverScale,
            scaleY: coverScale,
            selectable: true,
            evented: true,
            hasControls: true,
            name: 'Ilustración Base Portada',
            data: { tipo: 'cover_background', type: 'cover_background', nombre: 'Ilustración Base Portada' },
          })
          canvas.add(img)
          canvas.sendToBack(img)
          safeRequestRenderAll(canvas)
          reiniciarHistorial(canvas)
        })
      } else {
        safeRequestRenderAll(canvas)
        reiniciarHistorial(canvas)
      }
    },

    // Redimensionar página dinámicamente conservando todo el contenido existente + Auto-Fit inmediato
    redimensionarPagina: (width, height, formatId = 'personalizado') => {
      const canvas = fabricRef.current
      if (!canvas) return
      const w = Math.max(300, Math.min(3000, Math.round(Number(width) || CANVAS_W)))
      const h = Math.max(300, Math.min(5000, Math.round(Number(height) || CANVAS_H)))
      const pf = { width: w, height: h, formatId }
      pageFormatRef.current = pf
      setPageDimsLocal(pf)
      canvas.setDimensions({ width: w, height: h })
      canvas.getObjects().forEach((o) => {
        if (o.data?.tipo === 'vineta' || o.data?.type === 'panel') {
          sincronizarImagenConMarco(canvas, o)
        }
      })
      canvas.renderAll()
      onPageDimsChange?.(pf)
      requestAnimationFrame(() => ajustarVistaAutoFit(pf))
      guardarEstado(canvas)
    },

    // Añadir un marco/viñeta editable e independiente manualmente (+ Añadir Marco)
    anadirMarcoManual: () => {
      const canvas = fabricRef.current
      if (!canvas) return null
      const cW = canvas.getWidth() || CANVAS_W
      const cH = canvas.getHeight() || CANVAS_H
      const marcosExistentes = canvas.getObjects().filter(
        (o) => o.data?.tipo === 'vineta' || o.data?.type === 'panel'
      )
      const offset = (marcosExistentes.length % 6) * 28
      const w = Math.round(Math.min(cW * 0.44, 340))
      const h = Math.round(Math.min(cH * 0.28, 300))
      const left = Math.min(cW - w - 20, 36 + offset)
      const top = Math.min(cH - h - 20, 36 + offset)
      const panelId = `panel_${Date.now()}_${Math.random().toString(36).slice(2, 6)}`

      const rect = new fabric.Rect({
        left: Math.max(16, left),
        top: Math.max(16, top),
        width: w,
        height: h,
        rx: 0,
        ry: 0,
        fill: '#FFFFFF',
        stroke: '#000000',
        strokeWidth: 4,
        strokeUniform: true,
        selectable: true,
        hasControls: true,
        cornerColor: '#E5A93C',
        cornerStyle: 'circle',
        cornerSize: 8,
        transparentCorners: false,
        data: {
          tipo: 'vineta',
          type: 'panel',
          panelId,
          id: panelId,
        },
      })
      canvas.add(rect)
      canvas.setActiveObject(rect)
      canvas.renderAll()
      notificarSeleccion(rect)
      guardarEstado(canvas)
      return rect
    },

    // Añadir cualquiera de los 9 marcos con forma vectorial estilo Canva (100% compatibles con clipPath + cover)
    anadirMarcoConForma: (formaId = 'rectangulo') => {
      const canvas = fabricRef.current
      if (!canvas) return null
      const cW = canvas.getWidth() || CANVAS_W
      const cH = canvas.getHeight() || CANVAS_H
      const marcosExistentes = canvas.getObjects().filter((o) => esObjetoMarco(o))
      const offset = (marcosExistentes.length % 6) * 24

      const baseOpts = (panelId, shapeId) => ({
        fill: '#FFFFFF',
        stroke: '#000000',
        strokeWidth: 4,
        strokeUniform: true,
        selectable: true,
        hasControls: true,
        cornerColor: '#E5A93C',
        cornerStyle: 'circle',
        cornerSize: 8,
        transparentCorners: false,
        data: {
          tipo: 'vineta',
          type: 'panel',
          panelId,
          id: panelId,
          shapeId,
        },
      })

      // Caso especial 9: Tira 3 Paneles (inserta 3 marcos alineados listos para rellenar)
      if (formaId === 'tira_3') {
        const margin = 28
        const gutter = 14
        const totalW = cW - margin * 2
        const panelW = Math.floor((totalW - gutter * 2) / 3)
        const panelH = Math.round(Math.min(cH * 0.28, 300))
        const topY = Math.min(cH - panelH - margin, Math.max(margin, 60 + offset))
        let ultimo = null
        for (let i = 0; i < 3; i++) {
          const pid = `panel_${Date.now()}_${i}_${Math.random().toString(36).slice(2, 5)}`
          const r = new fabric.Rect({
            left: margin + i * (panelW + gutter),
            top: topY,
            width: panelW,
            height: panelH,
            rx: 0,
            ry: 0,
            ...baseOpts(pid, 'tira_3'),
          })
          canvas.add(r)
          ultimo = r
        }
        if (ultimo) {
          canvas.setActiveObject(ultimo)
          notificarSeleccion(ultimo)
        }
        canvas.requestRenderAll()
        guardarEstado(canvas)
        return ultimo
      }

      const w = Math.round(Math.min(cW * 0.46, 360))
      const h = Math.round(Math.min(cH * 0.28, 280))
      const cx = Math.min(cW - w / 2 - 24, Math.max(w / 2 + 24, cW / 2 + offset - 36))
      const cy = Math.min(cH - h / 2 - 24, Math.max(h / 2 + 24, cH / 2 + offset - 36))
      const panelId = `panel_${Date.now()}_${Math.random().toString(36).slice(2, 6)}`
      let shape = null

      if (formaId === 'redondeado') {
        shape = new fabric.Rect({
          left: cx,
          top: cy,
          originX: 'center',
          originY: 'center',
          width: w,
          height: h,
          rx: 24,
          ry: 24,
          ...baseOpts(panelId, 'redondeado'),
        })
      } else if (formaId === 'paralelogramo') {
        const skew = Math.round(w * 0.16)
        shape = new fabric.Polygon(
          [
            { x: skew, y: 0 },
            { x: w, y: 0 },
            { x: w - skew, y: h },
            { x: 0, y: h },
          ],
          {
            left: cx,
            top: cy,
            originX: 'center',
            originY: 'center',
            ...baseOpts(panelId, 'paralelogramo'),
          }
        )
      } else if (formaId === 'trapecio') {
        shape = new fabric.Polygon(
          [
            { x: 0, y: 0 },
            { x: w, y: 0 },
            { x: w, y: Math.round(h * 0.68) },
            { x: 0, y: h },
          ],
          {
            left: cx,
            top: cy,
            originX: 'center',
            originY: 'center',
            ...baseOpts(panelId, 'trapecio'),
          }
        )
      } else if (formaId === 'triangulo') {
        shape = new fabric.Polygon(
          [
            { x: 0, y: 0 },
            { x: w, y: 0 },
            { x: 0, y: h },
          ],
          {
            left: cx,
            top: cy,
            originX: 'center',
            originY: 'center',
            ...baseOpts(panelId, 'triangulo'),
          }
        )
      } else if (formaId === 'circulo') {
        const radius = Math.round(Math.min(w, h) * 0.52)
        shape = new fabric.Circle({
          left: cx,
          top: cy,
          originX: 'center',
          originY: 'center',
          radius,
          ...baseOpts(panelId, 'circulo'),
        })
      } else if (formaId === 'ovalo') {
        shape = new fabric.Ellipse({
          left: cx,
          top: cy,
          originX: 'center',
          originY: 'center',
          rx: Math.round(w * 0.5),
          ry: Math.round(h * 0.42),
          ...baseOpts(panelId, 'ovalo'),
        })
      } else if (formaId === 'rasgado') {
        const pts = [
          { x: 0.03 * w, y: 0.06 * h },
          { x: 0.19 * w, y: 0.01 * h },
          { x: 0.36 * w, y: 0.07 * h },
          { x: 0.53 * w, y: 0.01 * h },
          { x: 0.72 * w, y: 0.06 * h },
          { x: 0.96 * w, y: 0.02 * h },
          { x: 0.94 * w, y: 0.27 * h },
          { x: 0.99 * w, y: 0.51 * h },
          { x: 0.93 * w, y: 0.76 * h },
          { x: 0.97 * w, y: 0.95 * h },
          { x: 0.76 * w, y: 0.99 * h },
          { x: 0.58 * w, y: 0.93 * h },
          { x: 0.39 * w, y: 0.99 * h },
          { x: 0.20 * w, y: 0.94 * h },
          { x: 0.04 * w, y: 0.98 * h },
          { x: 0.01 * w, y: 0.71 * h },
          { x: 0.06 * w, y: 0.45 * h },
          { x: 0.01 * w, y: 0.22 * h },
        ]
        shape = new fabric.Polygon(pts, {
          left: cx,
          top: cy,
          originX: 'center',
          originY: 'center',
          ...baseOpts(panelId, 'rasgado'),
        })
      } else {
        // Rectángulo Clásico
        shape = new fabric.Rect({
          left: cx,
          top: cy,
          originX: 'center',
          originY: 'center',
          width: w,
          height: h,
          rx: 0,
          ry: 0,
          ...baseOpts(panelId, 'rectangulo'),
        })
      }

      canvas.add(shape)
      canvas.setActiveObject(shape)
      canvas.requestRenderAll()
      notificarSeleccion(shape)
      guardarEstado(canvas)
      return shape
    },

    // Activar modo reencuadre interactivo para un marco con imagen (alternativa al doble clic)
    activarReencuadreMarco: (panelId) => {
      const canvas = fabricRef.current
      if (!canvas || !panelId) return
      const img = canvas.getObjects().find(
        (o) => (o.data?.tipo === 'panel_image' || o.data?.type === 'panel_image') && o.data?.panelId === panelId
      )
      if (!img) return
      finalizarReencuadreActivo(canvas, img)
      img.set({
        selectable: true,
        evented: true,
        hasControls: true,
        lockRotation: true,
        cornerColor: '#38BDF8',
        borderColor: '#38BDF8',
        cornerStyle: 'circle',
        cornerSize: 8,
        transparentCorners: false,
      })
      canvas.setActiveObject(img)
      canvas.requestRenderAll()
      notificarSeleccion(img)
    },

    // Actualizar propiedades de un marco seleccionado (ancho, alto, giro, borde 0-12px, color, fondo, radio)
    actualizarPropiedadMarco: (props = {}) => {
      const canvas = fabricRef.current
      if (!canvas) return
      const obj = canvas.getActiveObject()
      if (!obj || (!esObjetoMarco(obj) && obj.type !== 'rect')) return

      if (props.width !== undefined && obj.type === 'rect') {
        obj.set({ width: Number(props.width), scaleX: 1 })
      }
      if (props.height !== undefined && obj.type === 'rect') {
        obj.set({ height: Number(props.height), scaleY: 1 })
      }
      if (props.angle !== undefined) {
        obj.set('angle', Number(props.angle))
      }
      if (props.strokeWidth !== undefined) {
        obj.set('strokeWidth', Math.max(0, Math.min(12, Number(props.strokeWidth))))
      }
      if (props.stroke !== undefined) {
        obj.set('stroke', props.stroke)
      }
      if (props.fill !== undefined) {
        const panelId = obj.data?.panelId || obj.data?.id
        const tieneImg = canvas.getObjects().some(
          (o) => (o.data?.tipo === 'panel_image' || o.data?.type === 'panel_image') && o.data?.panelId === panelId
        )
        if (!tieneImg) {
          obj.set('fill', props.fill)
        }
      }
      if (props.rx !== undefined && obj.type === 'rect') {
        const r = Math.max(0, Math.min(40, Number(props.rx)))
        obj.set({ rx: r, ry: r })
      }
      obj.setCoords()
      sincronizarImagenConMarco(canvas, obj)
      canvas.requestRenderAll()
      notificarSeleccion(obj)
      guardarEstado(canvas)
    },

    // Ajustar zoom interno y posición (pan) de la imagen recortada dentro de un marco
    ajustarImagenEnMarco: (panelId, { zoomFactor, offsetX, offsetY, resetCover } = {}) => {
      const canvas = fabricRef.current
      if (!canvas || !panelId) return
      const marco = canvas.getObjects().find(
        (o) => (o.data?.tipo === 'vineta' || o.data?.type === 'panel') && (o.data?.panelId === panelId || o.data?.id === panelId)
      )
      const img = canvas.getObjects().find(
        (o) => (o.data?.tipo === 'panel_image' || o.data?.type === 'panel_image') && o.data?.panelId === panelId
      )
      if (!marco || !img) return

      const nextData = { ...(img.data || {}) }
      if (resetCover) {
        nextData.imageZoom = 1
        nextData.imageOffsetX = 0
        nextData.imageOffsetY = 0
      } else {
        if (zoomFactor !== undefined) {
          nextData.imageZoom = Math.max(0.5, Math.min(3.0, Number(zoomFactor)))
        }
        if (offsetX !== undefined) {
          nextData.imageOffsetX = Number(offsetX)
        }
        if (offsetY !== undefined) {
          nextData.imageOffsetY = Number(offsetY)
        }
      }
      img.set('data', nextData)
      sincronizarImagenConMarco(canvas, marco)
      canvas.renderAll()
      notificarSeleccion(marco)
      guardarEstado(canvas)
    },

    // Inserción garantizada en 1 clic estilo Canva: dentro del marco seleccionado o como imagen libre centrada
    insertarImagenCanva: (imagenSrc) => {
      const canvas = fabricRef.current
      if (!canvas || !imagenSrc) return
      const activo = canvas.getActiveObject()
      if (activo && (activo.data?.tipo === 'vineta' || activo.data?.type === 'panel')) {
        insertarImagenEnVineta(canvas, imagenSrc, activo, () => {
          notificarSeleccion(activo)
          guardarEstado(canvas)
        })
      } else {
        canvasRef?.current?.insertarImagenLibre?.(imagenSrc)
      }
    },

    // Inserción rápida desde el panel Texto y Títulos
    insertarTextoRapido: (modo = 'texto_libre') => {
      const canvas = fabricRef.current
      if (!canvas) return
      const cW = canvas.getWidth() || CANVAS_W
      const cH = canvas.getHeight() || CANVAS_H

      if (modo === 'cartela_narrativa') {
        canvasRef?.current?.insertarBocadilloVectorial?.('narracion', 'Mientras tanto...')
        return
      }

      if (modo === 'titulo_capitulo') {
        const titulo = new fabric.IText('CAPÍTULO I', {
          left: cW / 2,
          top: Math.min(120, Math.round(cH * 0.14)),
          originX: 'center',
          originY: 'center',
          fontFamily: 'Cinzel',
          fontSize: 52,
          fontWeight: 'bold',
          fill: '#FFFFFF',
          stroke: '#111111',
          strokeWidth: 4,
          paintFirst: 'stroke',
          textAlign: 'center',
          shadow: new fabric.Shadow({
            color: 'rgba(0,0,0,0.45)',
            blur: 8,
            offsetX: 2,
            offsetY: 3,
          }),
          editable: true,
          selectable: true,
          hasControls: true,
          cornerColor: '#E5A93C',
          cornerStyle: 'circle',
          cornerSize: 8,
          transparentCorners: false,
          data: { tipo: 'free_text', type: 'free_text', nombre: 'Título de Capítulo' },
        })
        canvas.add(titulo)
        canvas.bringToFront(titulo)
        canvas.setActiveObject(titulo)
        canvas.renderAll()
        notificarSeleccion(titulo)
        guardarEstado(canvas)
        return
      }

      const libre = new fabric.IText('Escribe aquí...', {
        left: cW / 2,
        top: cH / 2,
        originX: 'center',
        originY: 'center',
        fontFamily: 'Comic Neue',
        fontSize: 24,
        fill: '#111111',
        textAlign: 'center',
        editable: true,
        selectable: true,
        hasControls: true,
        cornerColor: '#E5A93C',
        cornerStyle: 'circle',
        cornerSize: 8,
        transparentCorners: false,
        data: { tipo: 'free_text', type: 'free_text', nombre: 'Texto Libre' },
      })
      canvas.add(libre)
      canvas.bringToFront(libre)
      canvas.setActiveObject(libre)
      canvas.renderAll()
      notificarSeleccion(libre)
      guardarEstado(canvas)
    },

    // Duplicar selección actual (Ctrl+D): soporta marcos, imágenes, textos y bocadillos vinculados (shape+text)
    duplicarSeleccion: () => {
      const canvas = fabricRef.current
      if (!canvas) return
      const active = canvas.getActiveObject()
      if (!active) return

      // Caso especial: Bocadillo vinculado (clonar shape + text con nuevo balloonId)
      if (active.data?.balloonId) {
        const oldId = active.data.balloonId
        const newId = `balloon_${Date.now()}_${Math.random().toString(36).slice(2, 6)}`
        const shapeObj = canvas.getObjects().find((o) => o.data?.type === 'balloon_shape' && o.data?.balloonId === oldId)
        const textObj = canvas.getObjects().find((o) => o.data?.type === 'balloon_text' && o.data?.balloonId === oldId)
        if (shapeObj && textObj) {
          shapeObj.clone((clonedShape) => {
            clonedShape.set({
              left: (shapeObj.left || 0) + 24,
              top: (shapeObj.top || 0) + 24,
              data: { ...(shapeObj.data || {}), balloonId: newId },
            })
            textObj.clone((clonedText) => {
              clonedText.set({
                left: (textObj.left || 0) + 24,
                top: (textObj.top || 0) + 24,
                data: { ...(textObj.data || {}), balloonId: newId },
              })
              canvas.add(clonedShape)
              canvas.add(clonedText)
              canvas.bringToFront(clonedShape)
              canvas.bringToFront(clonedText)
              canvas.setActiveObject(clonedShape)
              canvas.renderAll()
              notificarSeleccion(clonedShape)
              guardarEstado(canvas)
            }, ['data', 'tipo', 'nombre', 'srcOriginal'])
          }, ['data', 'tipo', 'nombre', 'srcOriginal'])
          return
        }
      }

      active.clone((cloned) => {
        if (cloned.type === 'activeSelection') {
          cloned.canvas = canvas
          const nuevos = []
          cloned.forEachObject((o) => {
            const nextData = { ...(o.data || {}) }
            if (nextData.tipo === 'vineta' || nextData.type === 'panel') {
              const newPanelId = `panel_${Date.now()}_${Math.random().toString(36).slice(2, 6)}`
              nextData.panelId = newPanelId
              nextData.id = newPanelId
              o.set({ marcoId: newPanelId, isPanelFrame: true })
            }
            o.set({
              left: (o.left || 0) + 24,
              top: (o.top || 0) + 24,
              evented: true,
              data: nextData,
            })
            canvas.add(o)
            nuevos.push(o)
          })
          canvas.discardActiveObject()
          if (nuevos.length > 0) {
            const sel = new fabric.ActiveSelection(nuevos, { canvas })
            canvas.setActiveObject(sel)
          }
          canvas.requestRenderAll()
          notificarSeleccion(null)
          guardarEstado(canvas)
          return
        }

        const nextData = { ...(active.data || {}) }
        if (nextData.tipo === 'vineta' || nextData.type === 'panel') {
          const newPanelId = `panel_${Date.now()}_${Math.random().toString(36).slice(2, 6)}`
          nextData.panelId = newPanelId
          nextData.id = newPanelId
        }
        cloned.set({
          left: (active.left || 0) + 24,
          top: (active.top || 0) + 24,
          evented: true,
          data: nextData,
        })
        canvas.add(cloned)
        canvas.setActiveObject(cloned)
        canvas.requestRenderAll()
        notificarSeleccion(cloned)
        guardarEstado(canvas)
      }, MEP_CUSTOM_PROPS)
    },

    // Insertar imagen libre sobre el lienzo (cuando no hay marco seleccionado o se suelta fuera de marcos)
    insertarImagenLibre: (imagenSrc, posX = null, posY = null) => {
      const canvas = fabricRef.current
      if (!canvas || !imagenSrc) return
      const cW = canvas.getWidth() || CANVAS_W
      const cH = canvas.getHeight() || CANVAS_H

      cargarImagenFabricSegura(imagenSrc, (img) => {
        if (!img || !img.width || !img.height) return
        const maxW = Math.min(cW * 0.55, 420)
        if (img.width > maxW) img.scaleToWidth(maxW)
        img.set({
          left: posX !== null && posX !== undefined ? posX : cW / 2,
          top: posY !== null && posY !== undefined ? posY : cH / 2,
          originX: 'center',
          originY: 'center',
          selectable: true,
          hasControls: true,
          cornerColor: '#E5A93C',
          cornerStyle: 'circle',
          cornerSize: 8,
          transparentCorners: false,
          data: { tipo: 'free_image', type: 'free_image', srcOriginal: imagenSrc },
        })
        canvas.add(img)
        canvas.setActiveObject(img)
        canvas.requestRenderAll()
        notificarSeleccion(img)
        guardarEstado(canvas)
      })
    },

    // Insertar cualquiera de los 7 bocadillos vectoriales nativos + IText editable con doble clic
    insertarBocadilloVectorial: (tipoId = 'dialogo', textoInicial = '', posX = null, posY = null) => {
      const canvas = fabricRef.current
      if (!canvas) return
      const def = VECTOR_BALLOONS.find((b) => b.id === tipoId) || VECTOR_BALLOONS[0]
      const cW = canvas.getWidth() || CANVAS_W
      const cH = canvas.getHeight() || CANVAS_H
      const x = posX !== null && posX !== undefined ? posX : cW / 2
      const y = posY !== null && posY !== undefined ? posY : cH / 2
      const balloonId = `balloon_${Date.now()}_${Math.random().toString(36).slice(2, 6)}`

      const shape = new fabric.Path(def.path, {
        left: x,
        top: y,
        originX: 'center',
        originY: 'center',
        fill: def.fill,
        stroke: def.stroke,
        strokeWidth: def.strokeWidth,
        strokeDashArray: def.strokeDashArray || undefined,
        strokeLineJoin: 'round',
        strokeUniform: true,
        selectable: true,
        hasControls: true,
        cornerColor: '#E5A93C',
        cornerStyle: 'circle',
        borderColor: '#E5A93C',
        cornerSize: 8,
        transparentCorners: false,
        data: {
          type: 'balloon_shape',
          tipo: 'balloon_shape',
          balloonId,
          balloonKind: def.id,
        },
      })

      const textoObj = new fabric.IText(textoInicial || def.defaultText, {
        left: x,
        top: def.id === 'narracion' ? y : y - 10,
        originX: 'center',
        originY: 'center',
        fontFamily: def.fontFamily || 'Comic Neue',
        fontSize: def.fontSize || 19,
        fill: def.textColor || '#111111',
        textAlign: 'center',
        editable: true,
        selectable: true,
        hasControls: true,
        cornerColor: '#E5A93C',
        cornerStyle: 'circle',
        borderColor: '#E5A93C',
        cornerSize: 8,
        transparentCorners: false,
        data: {
          type: 'balloon_text',
          tipo: 'balloon_text',
          balloonId,
          balloonKind: def.id,
        },
      })

      canvas.add(shape)
      canvas.add(textoObj)
      canvas.bringToFront(shape)
      canvas.bringToFront(textoObj)
      canvas.setActiveObject(shape)
      canvas.renderAll()
      notificarSeleccion(shape)
      guardarEstado(canvas)
    },

    // Editar propiedades de un bocadillo seleccionado (sin invertir el texto al hacer Flip X/Y en la cola)
    actualizarPropiedadBocadillo: (props = {}) => {
      const canvas = fabricRef.current
      if (!canvas) return
      const active = canvas.getActiveObject()
      if (!active) return
      const bId = active.data?.balloonId
      const shapeObj =
        active.data?.type === 'balloon_shape'
          ? active
          : canvas.getObjects().find((o) => o.data?.type === 'balloon_shape' && o.data?.balloonId === bId)
      const textObj =
        active.data?.type === 'balloon_text' || active.type === 'i-text' || active.type === 'textbox'
          ? active
          : canvas.getObjects().find((o) => o.data?.type === 'balloon_text' && o.data?.balloonId === bId)

      if (textObj) {
        if (props.fontFamily !== undefined) textObj.set('fontFamily', props.fontFamily)
        if (props.fontSize !== undefined) textObj.set('fontSize', Number(props.fontSize))
        if (props.textColor !== undefined) textObj.set('fill', props.textColor)
        if (props.textAlign !== undefined) textObj.set('textAlign', props.textAlign)
        if (props.angle !== undefined) textObj.set('angle', Number(props.angle))
        textObj.setCoords()
      }
      if (shapeObj) {
        if (props.shapeFill !== undefined) shapeObj.set('fill', props.shapeFill)
        if (props.shapeStroke !== undefined) shapeObj.set('stroke', props.shapeStroke)
        if (props.shapeStrokeWidth !== undefined) shapeObj.set('strokeWidth', Number(props.shapeStrokeWidth))
        if (props.toggleFlipX) shapeObj.set('flipX', !shapeObj.flipX)
        if (props.toggleFlipY) shapeObj.set('flipY', !shapeObj.flipY)
        if (props.angle !== undefined) shapeObj.set('angle', Number(props.angle))
        shapeObj.setCoords()
      }
      canvas.renderAll()
      notificarSeleccion(active)
      const info = obtenerTextoActivo()
      if (info) {
        setPropiedadesTexto(info)
        onTextoSeleccionadoChange?.(info)
      }
      guardarEstado(canvas)
    },

    // Actualizar propiedades genéricas de FX overlays, imágenes libres o SFX (opacidad, rotación, flip, borde)
    actualizarObjetoActivo: (props = {}) => {
      const canvas = fabricRef.current
      if (!canvas) return
      const active = canvas.getActiveObject()
      if (!active) return
      if (props.opacity !== undefined) active.set('opacity', Math.max(0.05, Math.min(1, Number(props.opacity))))
      if (props.angle !== undefined) active.set('angle', Number(props.angle))
      if (props.toggleFlipX) active.set('flipX', !active.flipX)
      if (props.toggleFlipY) active.set('flipY', !active.flipY)
      if (props.strokeWidth !== undefined) {
        active.set({
          strokeWidth: Math.max(0, Math.min(12, Number(props.strokeWidth))),
          strokeUniform: true,
        })
      }
      if (props.stroke !== undefined) active.set('stroke', props.stroke)
      active.setCoords()
      canvas.renderAll()
      notificarSeleccion(active)
      guardarEstado(canvas)
    },

    deshacer: () => {
      if (fabricRef.current) historyUndo(fabricRef.current, ejecutarPostRestore)
    },
    rehacer: () => {
      if (fabricRef.current) historyRedo(fabricRef.current, ejecutarPostRestore)
    },
    eliminarSeleccion: _eliminarSeleccion,
    limpiar: () => {
      const canvas = fabricRef.current
      if (!canvas) return
      if (!confirm('¿Limpiar todo el lienzo?')) return
      canvas.clear()
      canvas.backgroundColor = '#FFFFFF'
      canvas.renderAll()
      guardarEstado(canvas)
    },
    limpiarMarcoSeleccionado: () => {
      const canvas = fabricRef.current
      if (!canvas) return
      const activo = canvas.getActiveObject()
      if (!activo) {
        alert('Por favor selecciona una viñeta para vaciar su contenido.')
        return
      }

      const esPanel = activo.data?.type === 'panel' || activo.data?.tipo === 'vineta' || activo.type === 'rect'
      const esImagen = activo.data?.type === 'panel_image' || activo.data?.tipo === 'imagen_generada' || activo.type === 'image'

      if (esPanel) {
        const targetPanelId = activo.data?.panelId || activo.data?.id
        const imagenes = canvas.getObjects().filter(o => {
          if (o.data?.type === 'panel_image' || o.data?.tipo === 'imagen_generada') {
            if (targetPanelId && o.data?.panelId === targetPanelId) return true
            const pb = activo.getBoundingRect(true)
            const ib = o.getBoundingRect(true)
            return Math.abs(ib.left - pb.left) < 25 && Math.abs(ib.top - pb.top) < 25
          }
          return false
        })
        imagenes.forEach(img => canvas.remove(img))
        activo.set('fill', '#FFFFFF')
        canvas.renderAll()
        notificarSeleccion(activo)
        guardarEstado(canvas)
      } else if (esImagen) {
        const panelId = activo.data?.panelId
        if (panelId) {
          const panel = canvas.getObjects().find(o => 
            (o.data?.type === 'panel' || o.data?.tipo === 'vineta' || o.type === 'rect') &&
            o.data?.panelId === panelId
          )
          if (panel) panel.set('fill', '#FFFFFF')
        }
        canvas.remove(activo)
        canvas.renderAll()
        notificarSeleccion(null)
        guardarEstado(canvas)
      } else {
        canvas.remove(activo)
        canvas.renderAll()
        notificarSeleccion(null)
        guardarEstado(canvas)
      }
    },
    guardarAhora: _guardarAhora,
    aplicarPlantilla: aplicarPlantillaExterna,

    // Traer elemento seleccionado al frente
    traerAlFrente: () => {
      const canvas = fabricRef.current
      if (!canvas) return
      const activo = canvas.getActiveObject()
      if (activo) {
        canvas.bringToFront(activo)
        canvas.renderAll()
        guardarEstado(canvas)
      }
    },

    // Enviar elemento seleccionado al fondo
    enviarAlFondo: () => {
      const canvas = fabricRef.current
      if (!canvas) return
      const activo = canvas.getActiveObject()
      if (activo) {
        canvas.sendToBack(activo)
        canvas.renderAll()
        guardarEstado(canvas)
      }
    },

    // Control de Zoom
    setZoom: (nuevoZoom) => {
      setZoomInterno(nuevoZoom)
      onZoomChange?.(nuevoZoom)
    },
    getZoom: () => zoomActual,

    // Aplicar plantilla estructurada desde JSON (pageTemplates.json)
    aplicarPlantillaDesdeJson: (plantilla) => {
      const canvas = fabricRef.current
      if (!canvas || !plantilla) return

      const objetosExistentes = canvas.getObjects().filter(o => 
        !o.data?.esGuiaAlineacion && (o.data?.type === 'panel' || o.data?.tipo === 'vineta' || o.data?.tipo === 'imagen_generada')
      )
      if (objetosExistentes.length > 0) {
        const confirmar = window.confirm('¿Aplicar plantilla? Se borrarán las viñetas y el contenido actual del lienzo.')
        if (!confirmar) return
      }

      canvas.clear()
      canvas.backgroundColor = '#FFFFFF'

      const cW = canvas.getWidth() || CANVAS_W
      const cH = canvas.getHeight() || CANVAS_H
      const vinetas = plantilla.vinetas || []
      vinetas.forEach((vin, idx) => {
        const left = Math.round(vin.x * cW)
        const top = Math.round(vin.y * cH)
        const width = Math.round(vin.w * cW)
        const height = Math.round(vin.h * cH)
        const panelId = vin.id || `panel_${Date.now()}_${idx}`

        const rect = new fabric.Rect({
          left,
          top,
          width,
          height,
          rx: 0,
          ry: 0,
          fill: 'rgba(255,255,255,0.001)',
          stroke: '#000000',
          strokeWidth: 4,
          strokeUniform: true,
          selectable: true,
          hasControls: true,
          cornerColor: '#E5A93C',
          cornerStyle: 'circle',
          cornerSize: 8,
          transparentCorners: false,
          data: {
            tipo: 'vineta',
            type: 'panel',
            panelId,
            id: panelId
          }
        })
        canvas.add(rect)
      })

      canvas.renderAll()
      guardarEstado(canvas)
    },

    // Insertar Bocadillo Inteligente Desacoplado (Silueta Vectorial + Textbox con word-wrap)
    insertarBocadilloPreset: (preset, posX = null, posY = null, textoInicial = '') => {
      const canvas = fabricRef.current
      if (!canvas || !preset) return

      const x = posX !== null && posX !== undefined ? posX : CANVAS_W / 2
      const y = posY !== null && posY !== undefined ? posY : CANVAS_H / 2

      const fontPrincipal = preset.fontFamily ? preset.fontFamily.split(',')[0].replace(/['"]/g, '').trim() : 'Comic Relief'
      const textoPorDefecto = textoInicial || (preset.tipo === 'caption' ? 'Texto de narración...' : '¡Escribe aquí!')
      const balloonId = `balloon_${Date.now()}_${Math.random().toString(36).substring(2, 6)}`

      fabric.loadSVGFromURL(
        preset.svg,
        (objects, options) => {
          if (!objects || objects.length === 0) return

          // Silueta SVG con strokeUniform true en todos los elementos para mantener grosor al escalar
          objects.forEach(o => {
            o.set({
              strokeUniform: true,
            })
          })

          const svgShape = fabric.util.groupSVGElements(objects, options)
          const shapeW = (svgShape.width || 120) * (svgShape.scaleX || 1)
          const shapeH = (svgShape.height || 80) * (svgShape.scaleY || 1)

          // Margen de seguridad estricto de 16px respecto a los 4 bordes del lienzo
          const PADDING_SEGURIDAD = 16
          const halfW = shapeW / 2
          const halfH = shapeH / 2
          const minX = PADDING_SEGURIDAD + halfW
          const maxX = Math.max(minX, CANVAS_W - PADDING_SEGURIDAD - halfW)
          const minY = PADDING_SEGURIDAD + halfH
          const maxY = Math.max(minY, CANVAS_H - PADDING_SEGURIDAD - halfH)
          const finalX = Math.max(minX, Math.min(maxX, x))
          const finalY = Math.max(minY, Math.min(maxY, y))

          svgShape.set({
            left: finalX,
            top: finalY,
            originX: 'center',
            originY: 'center',
            strokeUniform: true,
            selectable: true,
            hasControls: true,
            cornerColor: '#E5A93C',
            cornerStyle: 'circle',
            borderColor: '#E5A93C',
            cornerSize: 8,
            transparentCorners: false,
            data: {
              type: 'balloon_shape',
              balloonId,
              presetId: preset.id,
              balloonType: preset.tipo
            }
          })

          const usableTextWidth = Math.max(90, shapeW * 0.72)

          // Caja de texto desacoplada e inteligente (fabric.Textbox con auto word-wrap)
          const textBox = new fabric.Textbox(textoPorDefecto, {
            left: finalX,
            top: finalY,
            originX: 'center',
            originY: 'center',
            width: usableTextWidth,
            fontFamily: fontPrincipal,
            fontSize: preset.fontSize || 18,
            fill: preset.textColor || '#000000',
            textAlign: 'center',
            splitByGrapheme: false,
            editable: true,
            selectable: true,
            hasControls: true,
            cornerColor: '#E5A93C',
            cornerStyle: 'circle',
            borderColor: '#E5A93C',
            cornerSize: 8,
            transparentCorners: false,
            data: {
              type: 'balloon_text',
              balloonId,
              presetId: preset.id
            }
          })

          canvas.add(svgShape)
          canvas.add(textBox)
          canvas.setActiveObject(textBox)
          canvas.renderAll()
          guardarEstado(canvas)
        },
        null,
        { crossOrigin: 'anonymous' }
      )
    },

    // Insertar Bocadillo de Diálogo rápido con arquitectura desacoplada
    insertarBocadilloDialogo: (texto, posX = null, posY = null) => {
      const canvas = fabricRef.current
      if (!canvas) return

      let targetX = posX
      let targetY = posY

      if (targetX === null || targetX === undefined || targetY === null || targetY === undefined) {
        const activo = canvas.getActiveObject()
        let vinetaDestino = null
        if (activo && (activo.data?.type === 'panel' || activo.data?.tipo === 'vineta' || activo.type === 'rect')) {
          vinetaDestino = activo
        }
        if (!vinetaDestino) {
          vinetaDestino = canvas.getObjects().find(o => o.data?.type === 'panel' || o.data?.tipo === 'vineta')
        }

        if (vinetaDestino) {
          const destW = vinetaDestino.width * (vinetaDestino.scaleX || 1)
          const destH = vinetaDestino.height * (vinetaDestino.scaleY || 1)
          targetX = vinetaDestino.left + destW / 2
          targetY = vinetaDestino.top + destH * 0.38
        } else {
          targetX = CANVAS_W / 2
          targetY = CANVAS_H / 2
        }
      }

      const preset = balloonPresetsData?.speech1 || {
        id: 'speech1',
        tipo: 'speech',
        svg: '/assets/editor/balloons/speech1.svg',
        fontFamily: 'Comic Relief, Bangers, cursive',
        fontSize: 18,
        textColor: '#000000'
      }

      const fontPrincipal = preset.fontFamily ? preset.fontFamily.split(',')[0].replace(/['"]/g, '').trim() : 'Comic Relief'
      const textoFinal = texto || '¡Escribe aquí!'
      const balloonId = `balloon_${Date.now()}_${Math.random().toString(36).substring(2, 6)}`
      const PADDING_SEGURIDAD = 16

      fabric.loadSVGFromURL(
        preset.svg,
        (objects, options) => {
          if (!objects || objects.length === 0) {
            const ancho = Math.max(160, Math.min(260, textoFinal.length * 8 + 40))
            const alto = 70
            const halfW = ancho / 2
            const halfH = alto / 2
            const minX = PADDING_SEGURIDAD + halfW
            const maxX = Math.max(minX, CANVAS_W - PADDING_SEGURIDAD - halfW)
            const minY = PADDING_SEGURIDAD + halfH
            const maxY = Math.max(minY, CANVAS_H - PADDING_SEGURIDAD - halfH)
            const finalX = Math.max(minX, Math.min(maxX, targetX))
            const finalY = Math.max(minY, Math.min(maxY, targetY))

            const elipse = new fabric.Ellipse({
              left: finalX,
              top: finalY,
              rx: halfW,
              ry: halfH,
              fill: '#FFFFFF',
              stroke: '#000000',
              strokeWidth: 3,
              strokeUniform: true,
              originX: 'center',
              originY: 'center',
              selectable: true,
              hasControls: true,
              cornerColor: '#E5A93C',
              cornerStyle: 'circle',
              cornerSize: 8,
              data: {
                type: 'balloon_shape',
                balloonId,
                presetId: 'speech_fallback'
              }
            })

            const textBox = new fabric.Textbox(textoFinal, {
              left: finalX,
              top: finalY,
              originX: 'center',
              originY: 'center',
              width: ancho * 0.75,
              fontSize: 16,
              fill: '#000000',
              fontFamily: fontPrincipal,
              textAlign: 'center',
              splitByGrapheme: false,
              editable: true,
              selectable: true,
              cornerColor: '#E5A93C',
              cornerStyle: 'circle',
              cornerSize: 8,
              data: {
                type: 'balloon_text',
                balloonId,
                presetId: 'speech_fallback'
              }
            })

            canvas.add(elipse)
            canvas.add(textBox)
            canvas.setActiveObject(textBox)
            canvas.renderAll()
            guardarEstado(canvas)
            return
          }

          objects.forEach(o => o.set({ strokeUniform: true }))
          const svgShape = fabric.util.groupSVGElements(objects, options)
          const shapeW = (svgShape.width || 140) * (svgShape.scaleX || 1)
          const shapeH = (svgShape.height || 90) * (svgShape.scaleY || 1)
          const halfW = shapeW / 2
          const halfH = shapeH / 2
          const minX = PADDING_SEGURIDAD + halfW
          const maxX = Math.max(minX, CANVAS_W - PADDING_SEGURIDAD - halfW)
          const minY = PADDING_SEGURIDAD + halfH
          const maxY = Math.max(minY, CANVAS_H - PADDING_SEGURIDAD - halfH)
          const finalX = Math.max(minX, Math.min(maxX, targetX))
          const finalY = Math.max(minY, Math.min(maxY, targetY))

          svgShape.set({
            left: finalX,
            top: finalY,
            originX: 'center',
            originY: 'center',
            strokeUniform: true,
            selectable: true,
            hasControls: true,
            cornerColor: '#E5A93C',
            cornerStyle: 'circle',
            borderColor: '#E5A93C',
            cornerSize: 8,
            transparentCorners: false,
            data: {
              type: 'balloon_shape',
              balloonId,
              presetId: preset.id,
              balloonType: preset.tipo
            }
          })

          const usableTextWidth = Math.max(90, shapeW * 0.72)

          const textBox = new fabric.Textbox(textoFinal, {
            left: finalX,
            top: finalY,
            originX: 'center',
            originY: 'center',
            width: usableTextWidth,
            fontFamily: fontPrincipal,
            fontSize: preset.fontSize || 18,
            fill: preset.textColor || '#000000',
            textAlign: 'center',
            splitByGrapheme: false,
            editable: true,
            selectable: true,
            hasControls: true,
            cornerColor: '#E5A93C',
            cornerStyle: 'circle',
            borderColor: '#E5A93C',
            cornerSize: 8,
            transparentCorners: false,
            data: {
              type: 'balloon_text',
              balloonId,
              presetId: preset.id
            }
          })

          canvas.add(svgShape)
          canvas.add(textBox)
          canvas.setActiveObject(textBox)
          canvas.renderAll()
          guardarEstado(canvas)
        },
        null,
        { crossOrigin: 'anonymous' }
      )
    },

    // Insertar Onomatopeya / SFX con estilo tipográfico y ángulo dinámico
    insertarSFX: (sfx, posX = null, posY = null) => {
      const canvas = fabricRef.current
      if (!canvas || !sfx) return

      const PADDING_SEGURIDAD = 16
      const x = posX !== null && posX !== undefined ? posX : CANVAS_W / 2
      const y = posY !== null && posY !== undefined ? posY : CANVAS_H / 2
      const finalX = Math.max(PADDING_SEGURIDAD + 40, Math.min(CANVAS_W - PADDING_SEGURIDAD - 40, x))
      const finalY = Math.max(PADDING_SEGURIDAD + 25, Math.min(CANVAS_H - PADDING_SEGURIDAD - 25, y))

      const sfxObj = new fabric.IText(sfx.texto, {
        left: finalX,
        top: finalY,
        originX: 'center',
        originY: 'center',
        fontFamily: sfx.fontFamily || 'Bangers',
        fontSize: sfx.fontSize || 44,
        fill: sfx.fill || '#E53E3E',
        stroke: sfx.stroke || '#000000',
        strokeWidth: sfx.strokeWidth || 3,
        paintFirst: 'stroke',
        angle: sfx.angle || 0,
        shadow: new fabric.Shadow({
          color: sfx.shadowColor || 'rgba(0,0,0,0.6)',
          blur: sfx.shadowBlur || 8,
          offsetX: 3,
          offsetY: 3
        }),
        editable: true,
        selectable: true,
        hasControls: true,
        cornerColor: '#E5A93C',
        cornerStyle: 'circle',
        borderColor: '#E5A93C',
        cornerSize: 8,
        transparentCorners: false,
        data: {
          type: 'sfx_text',
          tipo: 'onomatopeya',
          sfxId: sfx.id
        }
      })

      canvas.add(sfxObj)
      canvas.bringToFront(sfxObj)
      canvas.setActiveObject(sfxObj)
      canvas.renderAll()
      guardarEstado(canvas)
    },

    // Restablecer el lienzo a plantilla limpia activa (purgando borradores corruptos)
    reconstruirPlantilla: (plantillaKey = null) => {
      const canvas = fabricRef.current
      if (!canvas) return
      canvas.clear()
      canvas.backgroundColor = '#FFFFFF'
      const targetPlantilla = plantillaKey || paginaActiva?.layout_template || plantillaActiva || 'grid_4_regular'
      instanciarMarcosPlantilla(canvas, targetPlantilla)
      canvas.renderAll()
      guardarEstado(canvas)
      if (typeof window !== 'undefined' && window.localStorage) {
        try {
          Object.keys(localStorage).forEach(k => {
            if (k.startsWith('editor_draft_')) {
              localStorage.removeItem(k)
            }
          })
        } catch (_) {}
      }
      if (typeof window !== 'undefined') {
        window.dispatchEvent(new CustomEvent('mep:draft-saved', { detail: { cleared: true } }))
      }
      if (onGuardar) {
        onGuardar()
      }
    },

    // Exportar el canvas como dataURL PNG en alta resolución sin controles de selección
    exportCanvas: (multiplier = 2) => {
      const canvas = fabricRef.current
      if (!canvas) return null
      finalizarReencuadreActivo(canvas, null)
      const activo = canvas.getActiveObject()
      canvas.discardActiveObject()
      canvas.renderAll()
      let dataUrl = null
      try {
        dataUrl = canvas.toDataURL({
          format: 'png',
          multiplier: multiplier || 2,
          quality: 1,
        })
      } catch (err) {
        console.warn('No se pudo exportar dataURL del canvas:', err)
      }
      if (activo) {
        canvas.setActiveObject(activo)
        canvas.renderAll()
      }
      return dataUrl
    },

    // Alias para preview de página compuesta (usado al Guardar y abrir Modo Leer)
    exportarDataURL: (multiplier = 1.2) => {
      const canvas = fabricRef.current
      if (!canvas) return null
      finalizarReencuadreActivo(canvas, null)
      const activo = canvas.getActiveObject()
      canvas.discardActiveObject()
      canvas.renderAll()
      let dataUrl = null
      try {
        dataUrl = canvas.toDataURL({
          format: 'png',
          multiplier: multiplier || 1.2,
          quality: 0.92,
        })
      } catch (err) {
        console.warn('No se pudo generar preview exportarDataURL:', err)
      }
      if (activo) {
        canvas.setActiveObject(activo)
        canvas.renderAll()
      }
      return dataUrl
    },

    // Inserción infalible de imagen en viñeta con modo cover y clipPath
    insertarImagenEnVineta: async (imagenSrc, targetObjOrVineta = null, coords = null) => {
      const canvas = fabricRef.current
      if (!canvas) return

      let marcoDestino = null

      // 1. Coordenadas directas (p.ej. de Drop)
      if (coords) {
        marcoDestino = canvas.getObjects().find(o => {
          if (o.data?.tipo !== 'vineta' && o.data?.type !== 'panel') return false
          const left = o.left
          const top = o.top
          const right = left + o.getScaledWidth()
          const bottom = top + o.getScaledHeight()
          return coords.x >= left && coords.x <= right && coords.y >= top && coords.y <= bottom
        })
      }

      // 2. Si hay un marco actualmente seleccionado en el canvas
      if (!marcoDestino) {
        const activo = canvas.getActiveObject()
        if (activo && (activo.data?.tipo === 'vineta' || activo.data?.type === 'panel')) {
          marcoDestino = activo
        }
      }

      // 3. Si targetObjOrVineta ya es un objeto Fabric de viñeta
      if (!marcoDestino && targetObjOrVineta && (targetObjOrVineta.type || targetObjOrVineta.getScaledWidth)) {
        if (targetObjOrVineta.data?.tipo === 'vineta' || targetObjOrVineta.data?.type === 'panel') {
          marcoDestino = targetObjOrVineta
        }
      }

      // 4. Si no hay marco seleccionado, buscar un marco vacío; si no existe ninguno, insertar como imagen libre
      if (!marcoDestino) {
        const marcos = canvas.getObjects().filter(o => o.data?.tipo === 'vineta' || o.data?.type === 'panel')
        const imagenes = canvas.getObjects().filter(o => o.data?.tipo === 'panel_image' || o.data?.type === 'panel_image')
        const marcoVacio = marcos.find(m => {
          const mId = m.data?.panelId || m.data?.id
          return !imagenes.some(img => (img.data?.panelId || img.data?.id) === mId)
        })
        marcoDestino = marcoVacio || null
      }

      if (marcoDestino) {
        insertarImagenEnVineta(canvas, imagenSrc, marcoDestino, () => {
          notificarSeleccion(marcoDestino)
          guardarEstado(canvas)
        })
      } else {
        canvasRef?.current?.insertarImagenLibre?.(imagenSrc, coords?.x ?? null, coords?.y ?? null)
      }
    },

    // Métodos tipográficos y de formato (accesibles desde EditorToolbar)
    actualizarPropiedadTexto,
    setTextStroke,
    setTextShadow,
    setShapeFill,
    setShapeStroke,
    cambiarTamanoTexto,
    toggleNegrita,
    toggleCursiva,
    toggleMayusculas,
    setLineHeight,
    setAlineacion: (align) => actualizarPropiedadTexto('textAlign', align),
    setColor: (color) => actualizarPropiedadTexto('fill', color),
    setFontFamily: (font) => actualizarPropiedadTexto('fontFamily', font),
    setFontSize: (size) => actualizarPropiedadTexto('fontSize', size),
    getFabricCanvas: () => fabricRef.current,
    canvas: fabricRef.current,
  }))

  // Conversión exacta de coordenadas (clientX, clientY) a coordenadas lógicas del canvas a cualquier zoom
  const obtenerCoordenadasDrop = (canvas, e) => {
    const cW = canvas.getWidth() || CANVAS_W
    const cH = canvas.getHeight() || CANVAS_H
    const upperEl = canvas.upperCanvasEl
    if (!upperEl) return { x: cW / 2, y: cH / 2 }
    const rect = upperEl.getBoundingClientRect()
    if (!rect.width || !rect.height) return { x: cW / 2, y: cH / 2 }
    const scaleX = rect.width / cW || zoomActualRef.current || 1
    const scaleY = rect.height / cH || zoomActualRef.current || 1
    const rawX = (e.clientX - rect.left) / scaleX
    const rawY = (e.clientY - rect.top) / scaleY
    return {
      x: Math.max(0, Math.min(cW, rawX)),
      y: Math.max(0, Math.min(cH, rawY)),
    }
  }

  return (
    <div
      ref={workspaceRef}
      className="relative w-full h-full overflow-auto bg-[var(--mep-bg)] flex select-none"
      onDragOver={(e) => {
        e.preventDefault()
        e.dataTransfer.dropEffect = 'copy'
      }}
      onDrop={(e) => {
        e.preventDefault()
        e.stopPropagation()
        const canvas = fabricRef.current
        if (!canvas) return

        const pointer = obtenerCoordenadasDrop(canvas, e)

        // 1. Detección de preset de bocadillo vectorial, legacy o SFX (JSON)
        const jsonStr = e.dataTransfer.getData('application/json')
        if (jsonStr) {
          try {
            const parsed = JSON.parse(jsonStr)
            if (parsed.type === 'vector_balloon' && parsed.balloonType) {
              canvasRef?.current?.insertarBocadilloVectorial?.(parsed.balloonType, parsed.texto, pointer.x, pointer.y)
              return
            }
            if (parsed.type === 'balloon_preset' && parsed.preset) {
              canvasRef?.current?.insertarBocadilloPreset?.(parsed.preset, pointer.x, pointer.y, parsed.texto)
              return
            }
            if ((parsed.type === 'sfx_preset' || parsed.tipo === 'sfx') && parsed.sfx) {
              canvasRef?.current?.insertarSFX?.(parsed.sfx, pointer.x, pointer.y)
              return
            }
          } catch (_) {}
        }

        // 2. Viñeta o imagen arrastrada (application/x-mep-image -> JSON -> text/plain)
        let imgSrc = e.dataTransfer.getData('application/x-mep-image') || ''
        if (!imgSrc && jsonStr) {
          try {
            const parsed = JSON.parse(jsonStr)
            imgSrc = parsed.url || parsed.imagen_url || ''
          } catch (_) {}
        }
        if (!imgSrc) {
          imgSrc = e.dataTransfer.getData('text/plain') || ''
        }
        if (!imgSrc) return

        const fabricPoint = new fabric.Point(pointer.x, pointer.y)
        // Buscar el marco superior bajo el puntero (recorriendo de delante hacia atrás con containsPoint + bbox)
        const objetos = [...canvas.getObjects()].reverse()
        const marcoDestino = objetos.find((o) => {
          if (!esObjetoMarco(o)) return false
          o.setCoords()
          if (typeof o.containsPoint === 'function' && o.containsPoint(fabricPoint)) {
            return true
          }
          const bbox = o.getBoundingRect(true, true)
          return (
            pointer.x >= bbox.left &&
            pointer.x <= bbox.left + bbox.width &&
            pointer.y >= bbox.top &&
            pointer.y <= bbox.top + bbox.height
          )
        })

        if (marcoDestino) {
          insertarImagenEnVineta(canvas, imgSrc, marcoDestino, () => {
            notificarSeleccion(marcoDestino)
            guardarEstado(canvas)
          })
        } else {
          canvasRef?.current?.insertarImagenLibre?.(imgSrc, pointer.x, pointer.y)
        }
      }}
    >
      <div className="m-auto p-8 flex items-center justify-center flex-shrink-0">
        <div
          style={{
            width: Math.round((pageDimsLocal.width || CANVAS_W) * zoomActual),
            height: Math.round((pageDimsLocal.height || CANVAS_H) * zoomActual),
            position: 'relative',
          }}
          className="shadow-2xl ring-1 ring-black/20 dark:ring-white/10 transition-[width,height] duration-100 ease-out"
        >
          <div
            style={{
              width: pageDimsLocal.width || CANVAS_W,
              height: pageDimsLocal.height || CANVAS_H,
              transform: `scale(${zoomActual})`,
              transformOrigin: 'top left',
            }}
          >
            <canvas ref={elementoCanvasRef} />
          </div>
        </div>
      </div>
    </div>
  )
})

export default MangaCanvas