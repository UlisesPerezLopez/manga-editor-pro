// projectStore.js
// Estado global del proyecto activo con Zustand.
// Gestiona el proyecto abierto, sus capítulos y el estado de generación.

import { create } from 'zustand'
import { projectsAPI, generateAPI, vinetasAPI } from '../services/api'

let _proyectoLoadSeq = 0
let _catalogoLoadSeq = 0

export function purgarLocalStorageProyecto(idProyecto) {
  if (idProyecto === undefined || idProyecto === null || idProyecto === '') return
  const idStr = String(idProyecto).trim()
  if (!idStr) return
  try {
    const clavesDirectas = [
      `mep_cover_typo_${idStr}`,
      `mep_portada_rotulacion_${idStr}`,
      `mep_cover_base_${idStr}`,
      `mep_portada_base_${idStr}`,
      `mep_portada_prompt_${idStr}`,
      `mep_biblia_ts_${idStr}`,
      `mep_cover_distilled_ts_${idStr}`,
      `mep_cap_biblia_seen_ts_${idStr}`,
    ]
    clavesDirectas.forEach((k) => localStorage.removeItem(k))
    const patronId = new RegExp(`^mep_.*_${idStr.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')}(?:_|$)`)
    const clavesABorrar = []
    for (let i = 0; i < localStorage.length; i += 1) {
      const clave = localStorage.key(i)
      if (clave && patronId.test(clave)) {
        clavesABorrar.push(clave)
      }
    }
    clavesABorrar.forEach((k) => localStorage.removeItem(k))
  } catch {
    // ignore storage errors
  }
}

const useProjectStore = create((set, get) => ({
  // Proyecto actualmente abierto
  proyectoActivo: null,
  proyectoIdCargado: null,
  capitulos: [],
  guionGenerado: null,
  capitulosGuiones: {}, // Mapeo de desglose técnico por número de capítulo (aislado por proyecto activo)
  sinopsisGenerada: null,

  // Mapa indexado por: `${proyectoId}_${capNum}_${pagNum}_${vinNum}`
  vinetasEstudio: {},
  vinetasCatalogo: [],
  vinetasCatalogoProyectoId: null,
  cargandoVinetasCatalogo: false,

  // Telemetría IA visible
  telemetriaSinopsis: null,
  telemetriaCapitulo: null,
  telemetriaPortada: null,
  telemetriaVineta: null,

  // Marca de versión para invalidar borrador de portada cuando cambien sinopsis o personajes
  portadaVersion: 0,
  invalidarBorradorPortada: () => set(state => ({ portadaVersion: state.portadaVersion + 1 })),

  setTelemetriaSinopsis: (t) => set({ telemetriaSinopsis: t }),
  setTelemetriaCapitulo: (t) => set({ telemetriaCapitulo: t }),
  setTelemetriaPortada: (t) => set({ telemetriaPortada: t }),
  setTelemetriaVineta: (t) => set({ telemetriaVineta: t }),

  // Estados de carga
  cargandoProyecto: false,
  generandoGuion: false,
  generandoSinopsis: false,

  // Errores
  errorProyecto: null,
  errorGuion: null,
  errorSinopsis: null,

  // ─── ACCIONES ──────────────────────────────────────────────────────────

  // Purga inmediata del estado acoplado al proyecto anterior al cambiar de proyecto
  resetearEstadoProyecto: (nuevoProyectoId = null) => set((state) => {
    const idNorm = nuevoProyectoId ? Number(nuevoProyectoId) : null
    const cambiaProyecto = idNorm !== null && Number(state.proyectoActivo?.id) !== idNorm
    return {
      proyectoActivo: cambiaProyecto ? null : state.proyectoActivo,
      proyectoIdCargado: idNorm,
      capitulos: [],
      capitulosGuiones: {},
      guionGenerado: null,
      sinopsisGenerada: null,
      vinetasEstudio: {},
      vinetasCatalogo: [],
      vinetasCatalogoProyectoId: null,
      cargandoVinetasCatalogo: false,
      telemetriaSinopsis: null,
      telemetriaCapitulo: null,
      telemetriaPortada: null,
      telemetriaVineta: null,
      errorProyecto: null,
      errorGuion: null,
      errorSinopsis: null,
    }
  }),

  setProyectoActivo: (proyecto) => set((state) => {
    const nuevoId = proyecto?.id ? Number(proyecto.id) : null
    const anteriorId = state.proyectoActivo?.id ? Number(state.proyectoActivo.id) : null
    const cambiaProyecto = nuevoId !== null && anteriorId !== null && nuevoId !== anteriorId
    return {
      proyectoActivo: proyecto,
      proyectoIdCargado: nuevoId,
      cargandoProyecto: false,
      errorProyecto: null,
      ...(cambiaProyecto
        ? {
            capitulos: [],
            capitulosGuiones: {},
            guionGenerado: null,
            sinopsisGenerada: null,
            vinetasEstudio: {},
            vinetasCatalogo: [],
            vinetasCatalogoProyectoId: null,
            cargandoVinetasCatalogo: false,
            telemetriaSinopsis: null,
            telemetriaCapitulo: null,
            telemetriaPortada: null,
            telemetriaVineta: null,
            errorGuion: null,
            errorSinopsis: null,
          }
        : {}),
    }
  }),

  cargarProyecto: async (id) => {
    if (!id) return null
    const idNum = Number(id)
    const seq = ++_proyectoLoadSeq
    const estadoPrevio = get()
    const cambiaProyecto =
      (estadoPrevio.proyectoActivo?.id && Number(estadoPrevio.proyectoActivo.id) !== idNum) ||
      (estadoPrevio.proyectoIdCargado && Number(estadoPrevio.proyectoIdCargado) !== idNum)

    if (cambiaProyecto) {
      get().resetearEstadoProyecto(idNum)
    }

    set({ cargandoProyecto: true, errorProyecto: null, proyectoIdCargado: idNum })
    try {
      const respuesta = await projectsAPI.obtener(idNum)
      // Ignorar respuestas tardías de un proyecto anterior
      if (seq !== _proyectoLoadSeq) return null
      set({
        proyectoActivo: respuesta.data,
        proyectoIdCargado: Number(respuesta.data?.id || idNum),
        cargandoProyecto: false,
      })
      return respuesta.data
    } catch (error) {
      if (seq !== _proyectoLoadSeq) return null
      console.error('Error al cargar proyecto:', error)
      const msg = error.response?.data?.detail || 'Error al cargar proyecto'
      set({ cargandoProyecto: false, errorProyecto: msg })
      return null
    }
  },

  generarSinopsis: async (titulo, genero, tono, premisa, numCapitulos, idProyecto = null, estiloVisual = null) => {
    set({ generandoSinopsis: true, errorSinopsis: null, sinopsisGenerada: null })
    try {
      const payload = {
        titulo, genero, tono, premisa,
        num_capitulos: numCapitulos,
        ...(idProyecto ? { id_proyecto: idProyecto } : {}),
        ...(estiloVisual ? { estilo_visual: estiloVisual } : {}),
      }
      const respuesta = await generateAPI.generarSinopsis(payload)
      const telemetria = respuesta.data?.ai_telemetry || null
      if (idProyecto) {
        try {
          localStorage.setItem(`mep_biblia_ts_${idProyecto}`, String(Date.now()))
        } catch {}
      }
      set(state => ({
        sinopsisGenerada: respuesta.data.datos,
        telemetriaSinopsis: telemetria,
        portadaVersion: state.portadaVersion + 1,
        generandoSinopsis: false
      }))
      return { exito: true, datos: respuesta.data.datos, ai_telemetry: telemetria }
    } catch (error) {
      const status = error.response?.status
      let msg = error.response?.data?.detail
      if (!msg) {
        if (status === 404) msg = 'El endpoint de generación no fue encontrado (404). Verifica que el backend esté actualizado.'
        else if (status === 503) msg = 'El motor de IA está temporalmente no disponible (503). Reintenta en unos instantes.'
        else msg = error.message || 'Error al generar sinopsis'
      }
      set({ errorSinopsis: msg, generandoSinopsis: false })
      return { exito: false, error: msg }
    }
  },

  generarCapitulo: async (
    idProyecto,
    numeroCapitulo,
    premisa,
    genero,
    tono,
    numPaginas = null,
    vinetasPorPagina = null
  ) => {
    set({ generandoGuion: true, errorGuion: null, guionGenerado: null })
    try {
      const payloadCap = {
        id_proyecto: idProyecto,
        numero_capitulo: numeroCapitulo,
        premisa,
        genero,
        tono,
        guardar_en_bd: true
      }
      if (numPaginas && Number(numPaginas) > 0) {
        payloadCap.num_paginas = Number(numPaginas)
      }
      if (vinetasPorPagina && Number(vinetasPorPagina) > 0) {
        payloadCap.vinetas_por_pagina = Math.max(1, Math.min(8, Number(vinetasPorPagina)))
      }
      const respuesta = await generateAPI.generarCapitulo(payloadCap)
      const datosGuion = respuesta.data.datos
      const telemetria = respuesta.data?.ai_telemetry || null
      const guionEtiquetado =
        datosGuion && typeof datosGuion === 'object'
          ? { ...datosGuion, _proyectoId: Number(idProyecto) }
          : datosGuion
      set(state => ({
        guionGenerado: guionEtiquetado,
        telemetriaCapitulo: telemetria,
        capitulosGuiones: {
          ...state.capitulosGuiones,
          [numeroCapitulo]: guionEtiquetado
        },
        generandoGuion: false
      }))
      return { exito: true, datos: datosGuion, ai_telemetry: telemetria }
    } catch (error) {
      const status = error.response?.status
      let msg = error.response?.data?.detail
      if (!msg) {
        if (status === 404) msg = 'El endpoint de guion o el proyecto no fue encontrado (404).'
        else if (status === 503) msg = 'El motor de IA está temporalmente no disponible (503). Reintenta en unos instantes.'
        else msg = error.message || 'Error al generar capítulo'
      }
      set({ errorGuion: msg, generandoGuion: false })
      return { exito: false, error: msg }
    }
  },

  actualizarPortada: async (idProyecto, portadaUrl) => {
    try {
      const res = await projectsAPI.actualizarPortada(idProyecto, portadaUrl)
      if (res?.data) {
        set(state => ({
          proyectoActivo: state.proyectoActivo?.id === idProyecto
            ? { ...state.proyectoActivo, portada_url: portadaUrl }
            : state.proyectoActivo
        }))
        return { exito: true, proyecto: res.data }
      }
    } catch (e) {
      console.warn('Error backend al actualizar portada, aplicando cambio local:', e)
      set(state => ({
        proyectoActivo: state.proyectoActivo?.id === idProyecto
          ? { ...state.proyectoActivo, portada_url: portadaUrl }
          : state.proyectoActivo
      }))
      return { exito: true }
    }
  },

  actualizarProyecto: async (idProyectoOrObj, datos) => {
    if (typeof idProyectoOrObj === 'object' && idProyectoOrObj !== null) {
      const obj = idProyectoOrObj.data || idProyectoOrObj
      set(state => ({
        proyectoActivo: state.proyectoActivo?.id === obj.id
          ? { ...state.proyectoActivo, ...obj }
          : (state.proyectoActivo || obj)
      }))
      return { exito: true, proyecto: obj }
    }
    const idProyecto = idProyectoOrObj
    try {
      const res = await projectsAPI.actualizar(idProyecto, datos)
      if (res?.data) {
        const invalidaPortada = Boolean(datos && ('sinopsis' in datos || 'premisa' in datos || 'guion_json' in datos))
        if (invalidaPortada && idProyecto) {
          try {
            localStorage.setItem(`mep_biblia_ts_${idProyecto}`, String(Date.now()))
          } catch {}
        }
        set(state => ({
          proyectoActivo: state.proyectoActivo?.id === idProyecto
            ? { ...state.proyectoActivo, ...res.data }
            : state.proyectoActivo,
          portadaVersion: invalidaPortada ? state.portadaVersion + 1 : state.portadaVersion
        }))
        return { exito: true, proyecto: res.data }
      }
      return { exito: false }
    } catch (e) {
      console.warn('Error backend al actualizar proyecto, aplicando local:', e)
      set(state => ({
        proyectoActivo: state.proyectoActivo?.id === idProyecto
          ? { ...state.proyectoActivo, ...datos }
          : state.proyectoActivo
      }))
      return { exito: true, local: true }
    }
  },


  setGuionCapitulo: (numeroCapitulo, guion, proyectoIdOverride = null) => set(state => {
    const pid = proyectoIdOverride ?? state.proyectoActivo?.id ?? state.proyectoIdCargado ?? null
    const guionEtiquetado =
      guion && typeof guion === 'object' && pid !== null
        ? { ...guion, _proyectoId: Number(pid) }
        : guion
    return {
      capitulosGuiones: {
        ...state.capitulosGuiones,
        [numeroCapitulo]: guionEtiquetado
      },
      guionGenerado: guionEtiquetado
    }
  }),

  actualizarGuionCapitulo: (numeroCapitulo, updater, proyectoIdOverride = null) => set(state => {
    const pid = proyectoIdOverride ?? state.proyectoActivo?.id ?? state.proyectoIdCargado ?? null
    const actual = state.capitulosGuiones[numeroCapitulo] || null
    const nuevoRaw = typeof updater === 'function' ? updater(actual) : updater
    const nuevo =
      nuevoRaw && typeof nuevoRaw === 'object' && pid !== null
        ? { ...nuevoRaw, _proyectoId: Number(pid) }
        : nuevoRaw
    return {
      capitulosGuiones: {
        ...state.capitulosGuiones,
        [numeroCapitulo]: nuevo
      },
      guionGenerado: nuevo
    }
  }),

  setSinopsisGenerada: (sinopsis) => set({ sinopsisGenerada: sinopsis }),
  setGuionGenerado: (guion) => set({ guionGenerado: guion }),

  actualizarSinopsisGenerada: (updater) => set(state => ({
    sinopsisGenerada: typeof updater === 'function' ? updater(state.sinopsisGenerada) : updater
  })),

  actualizarGuionGenerado: (updater) => set(state => ({
    guionGenerado: typeof updater === 'function' ? updater(state.guionGenerado) : updater
  })),

  setVinetaEstudio: (clave, datos) => set(state => ({
    vinetasEstudio: {
      ...state.vinetasEstudio,
      [clave]: { ...(state.vinetasEstudio[clave] || {}), ...datos }
    }
  })),

  removerImagenVineta: (clave) => set(state => {
    const copiaEstudio = { ...state.vinetasEstudio }
    if (copiaEstudio[clave]) {
      copiaEstudio[clave] = {
        ...copiaEstudio[clave],
        imagen_url: null,
        prompt_usado: '',
        timestamp: Date.now()
      }
    }

    const partes = String(clave || '').split('_')
    const capNum = partes.length >= 4 ? Number(partes[1]) : null
    const pagNum = partes.length >= 4 ? Number(partes[2]) : null
    const vinNum = partes.length >= 4 ? Number(partes[3]) : null

    const nuevoCatalogo = (state.vinetasCatalogo || []).map(v => {
      if (
        capNum !== null &&
        Number(v.capitulo_num) === capNum &&
        Number(v.pagina_num) === pagNum &&
        Number(v.vineta_num) === vinNum
      ) {
        return { ...v, imagen_url: null, prompt_usado: '' }
      }
      return v
    })

    let nuevosGuiones = { ...state.capitulosGuiones }
    if (capNum !== null && nuevosGuiones[capNum]) {
      const g = JSON.parse(JSON.stringify(nuevosGuiones[capNum]))
      const colecciones = [g.paginas, g.escenas].filter(Boolean)
      colecciones.forEach(paginas => {
        paginas.forEach(pag => {
          const numP = pag.numero !== undefined ? pag.numero : pag.numero_pagina
          if (Number(numP) === pagNum) {
            (pag.vinetas || []).forEach(vin => {
              if (Number(vin.numero) === vinNum) {
                vin.imagen_url = null
                vin.prompt_usado = ''
              }
            })
          }
        })
      })
      nuevosGuiones[capNum] = g
    }

    return {
      vinetasEstudio: copiaEstudio,
      vinetasCatalogo: nuevoCatalogo,
      capitulosGuiones: nuevosGuiones
    }
  }),

  limpiarTodasVinetasCapitulo: (proyectoId, capNum) => set(state => {
    const prefijo = `${proyectoId}_${capNum}_`
    const copiaEstudio = { ...state.vinetasEstudio }
    Object.keys(copiaEstudio).forEach(k => {
      if (k.startsWith(prefijo)) {
        copiaEstudio[k] = {
          ...copiaEstudio[k],
          imagen_url: null,
          prompt_usado: '',
          timestamp: Date.now()
        }
      }
    })

    const nuevoCatalogo = (state.vinetasCatalogo || []).map(v => {
      if (Number(v.capitulo_num) === Number(capNum)) {
        return { ...v, imagen_url: null, prompt_usado: '' }
      }
      return v
    })

    let nuevosGuiones = { ...state.capitulosGuiones }
    if (nuevosGuiones[capNum]) {
      const g = JSON.parse(JSON.stringify(nuevosGuiones[capNum]))
      const colecciones = [g.paginas, g.escenas].filter(Boolean)
      colecciones.forEach(paginas => {
        paginas.forEach(pag => {
          (pag.vinetas || []).forEach(vin => {
            vin.imagen_url = null
            vin.prompt_usado = ''
          })
        })
      })
      nuevosGuiones[capNum] = g
    }

    return {
      vinetasEstudio: copiaEstudio,
      vinetasCatalogo: nuevoCatalogo,
      capitulosGuiones: nuevosGuiones
    }
  }),

  // Carga todas las viñetas generadas del proyecto desde SQLite (aislado por proyectoId)
  cargarVinetasCatalogo: async (idProyecto) => {
    if (!idProyecto) return []
    const idNum = Number(idProyecto)
    const seq = ++_catalogoLoadSeq
    const estadoPrevio = get()

    // Si cambiamos de proyecto, purgar catálogo anterior de inmediato antes del fetch
    if (Number(estadoPrevio.vinetasCatalogoProyectoId) !== idNum) {
      set({ vinetasCatalogo: [], vinetasCatalogoProyectoId: idNum, cargandoVinetasCatalogo: true })
    } else {
      set({ cargandoVinetasCatalogo: true })
    }

    try {
      const res = await vinetasAPI.listarVinetas(idNum)
      if (seq !== _catalogoLoadSeq) return []
      const activoActual = get().proyectoIdCargado ?? get().proyectoActivo?.id
      if (activoActual && Number(activoActual) !== idNum) return []

      const rawList = Array.isArray(res?.data) ? res.data : []
      const list = rawList.map(v => ({
        ...v,
        proyecto_id: v.proyecto_id !== undefined ? Number(v.proyecto_id) : idNum,
      }))
      set({ vinetasCatalogo: list, vinetasCatalogoProyectoId: idNum, cargandoVinetasCatalogo: false })
      return list
    } catch (e) {
      if (seq !== _catalogoLoadSeq) return []
      console.warn('[projectStore] Error cargando catálogo de viñetas:', e)
      set({ cargandoVinetasCatalogo: false })
      return []
    }
  },

  // Sube imágenes locales para el capítulo y actualiza el catálogo
  subirImagenesCapitulo: async (idProyecto, capNum, archivos) => {
    if (!idProyecto || !capNum || !archivos || archivos.length === 0) return []
    set({ cargandoVinetasCatalogo: true })
    try {
      const formData = new FormData()
      Array.from(archivos).forEach((archivo) => {
        formData.append('imagenes', archivo)
      })

      const res = await vinetasAPI.subirImagenes(idProyecto, capNum, formData)
      if (res?.data?.exito) {
        await get().cargarVinetasCatalogo(idProyecto)
        return res.data.vinetas || []
      }
      set({ cargandoVinetasCatalogo: false })
      return []
    } catch (e) {
      console.error('[projectStore] Error subiendo imágenes locales:', e)
      set({ cargandoVinetasCatalogo: false })
      throw e
    }
  },

  // Selector que consolida viñetas del capítulo actual (BD + memoria en tiempo real, estrictamente filtrado por proyecto)
  getVinetasCapitulo: (capituloNum, proyectoIdOverride = null) => {
    const state = get()
    const activeProjId = proyectoIdOverride ?? state.proyectoActivo?.id ?? state.proyectoIdCargado ?? null
    if (!activeProjId) return []
    const projIdNum = Number(activeProjId)
    const prefijoProj = `${projIdNum}_`

    const targetCap = capituloNum !== undefined && capituloNum !== null && !isNaN(Number(capituloNum))
      ? Number(capituloNum)
      : null

    // 1. Viñetas de BD con imagen pertenecientes estrictamente al proyecto activo
    const catalogoValido =
      state.vinetasCatalogoProyectoId === null || Number(state.vinetasCatalogoProyectoId) === projIdNum
        ? (state.vinetasCatalogo || [])
        : []

    const deCatalogo = catalogoValido
      .filter(v => {
        if (v.proyecto_id !== undefined && Number(v.proyecto_id) !== projIdNum) return false
        const vCap = Number(v.capitulo_num ?? v.capitulo ?? v.capNum)
        return (targetCap === null || vCap === targetCap) && Boolean(v.imagen_url)
      })
      .map(v => ({
        ...v,
        proyecto_id: projIdNum,
        capitulo_num: Number(v.capitulo_num ?? v.capitulo ?? v.capNum),
        pagina_num: Number(v.pagina_num ?? v.pagina ?? v.pagNum),
        vineta_num: Number(v.vineta_num ?? v.vineta ?? v.vinNum)
      }))

    // 2. Viñetas generadas en memoria durante la sesión en PanelArtStudio (solo claves `${projIdNum}_...`)
    const deEstudio = Object.entries(state.vinetasEstudio || {})
      .filter(([clave]) => String(clave).startsWith(prefijoProj))
      .map(([clave, v]) => {
        const partes = String(clave).split('_')
        const cap = partes.length >= 4 ? Number(partes[1]) : null
        const pag = partes.length >= 4 ? Number(partes[2]) : null
        const vin = partes.length >= 4 ? Number(partes[3]) : null
        return {
          id: `estudio_${clave}`,
          proyecto_id: projIdNum,
          capitulo_num: v.capitulo_num !== undefined ? Number(v.capitulo_num) : cap,
          pagina_num: v.pagina_num !== undefined ? Number(v.pagina_num) : pag,
          vineta_num: v.vineta_num !== undefined ? Number(v.vineta_num) : vin,
          imagen_url: v.imagen_url,
          descripcion_escena: v.descripcion || v.descripcion_escena,
          plano: v.plano,
          dialogo: v.dialogo,
          prompt_usado: v.prompt_usado
        }
      })
      .filter(v => (targetCap === null || Number(v.capitulo_num) === targetCap) && Boolean(v.imagen_url))

    // Mapa unificado indexado por cap_pag_vin (la memoria en vivo prevalece sobre la BD)
    const mapa = new Map()
    deCatalogo.forEach(v => mapa.set(`${v.capitulo_num}_${v.pagina_num}_${v.vineta_num}`, v))
    deEstudio.forEach(v => mapa.set(`${v.capitulo_num}_${v.pagina_num}_${v.vineta_num}`, v))

    return Array.from(mapa.values())
  },

  limpiarGuion: () => set({ guionGenerado: null, errorGuion: null }),
  limpiarSinopsis: () => set({ sinopsisGenerada: null, errorSinopsis: null }),
  renombrarProyecto: async (idProyecto, nuevoNombre) => {
    const idNum = Number(idProyecto)
    const nombreLimpio = String(nuevoNombre ?? '').trim()
    if (!idProyecto || !nombreLimpio) {
      return { exito: false, error: 'El nombre del proyecto no puede estar vacío.' }
    }
    if (nombreLimpio.length > 120) {
      return { exito: false, error: 'El nombre del proyecto no puede superar los 120 caracteres.' }
    }
    try {
      const respuesta = await projectsAPI.actualizar(idProyecto, { nombre: nombreLimpio })
      const proyectoActualizado = respuesta.data
      const nombreFinal = String(proyectoActualizado?.nombre || nombreLimpio).trim()

      // Actualizar proyectoActivo inmediatamente si corresponde al proyecto renombrado
      set((state) => {
        const esActivo =
          Number(state.proyectoActivo?.id) === idNum || Number(state.proyectoIdCargado) === idNum
        if (!esActivo || !state.proyectoActivo) return {}
        return {
          proyectoActivo: {
            ...state.proyectoActivo,
            ...proyectoActualizado,
            nombre: nombreFinal,
          },
        }
      })

      // Actualizar _projectName en borradores de portada de localStorage para que renombrar
      // NUNCA invalide ni borre la portada o rotulación en curso del proyecto
      const idStr = String(idProyecto).trim()
      if (idStr) {
        const clavesPortada = [
          `mep_cover_typo_${idStr}`,
          `mep_portada_prompt_${idStr}`,
        ]
        clavesPortada.forEach((clave) => {
          try {
            const raw = localStorage.getItem(clave)
            if (!raw) return
            const parsed = JSON.parse(raw)
            if (parsed && typeof parsed === 'object' && !Array.isArray(parsed)) {
              parsed._projectName = nombreFinal
              localStorage.setItem(clave, JSON.stringify(parsed))
            }
          } catch {
            // Si la clave contiene texto plano (no JSON), dejarla intacta
          }
        })
      }

      return { exito: true, proyecto: { ...proyectoActualizado, nombre: nombreFinal } }
    } catch (error) {
      const msg = error.response?.data?.detail || error.message || 'Error al renombrar el proyecto'
      return { exito: false, error: msg }
    }
  },
  eliminarProyecto: async (idProyecto) => {
    if (!idProyecto) return { exito: false }
    await projectsAPI.eliminar(idProyecto)
    purgarLocalStorageProyecto(idProyecto)
    const idNum = Number(idProyecto)
    set((state) => {
      const esActivo =
        Number(state.proyectoActivo?.id) === idNum || Number(state.proyectoIdCargado) === idNum
      if (!esActivo) return {}
      return {
        proyectoActivo: null,
        proyectoIdCargado: null,
        capitulos: [],
        capitulosGuiones: {},
        guionGenerado: null,
        sinopsisGenerada: null,
        vinetasEstudio: {},
        vinetasCatalogo: [],
        vinetasCatalogoProyectoId: null,
        errorProyecto: null,
        errorGuion: null,
        errorSinopsis: null,
      }
    })
    return { exito: true }
  },
  limpiarTodo: () => set({
    proyectoActivo: null,
    proyectoIdCargado: null,
    capitulos: [],
    capitulosGuiones: {},
    vinetasEstudio: {},
    vinetasCatalogo: [],
    vinetasCatalogoProyectoId: null,
    cargandoVinetasCatalogo: false,
    guionGenerado: null,
    sinopsisGenerada: null,
    telemetriaSinopsis: null,
    telemetriaCapitulo: null,
    telemetriaPortada: null,
    telemetriaVineta: null,
    errorProyecto: null,
    errorGuion: null,
    errorSinopsis: null
  }),
}))

export default useProjectStore