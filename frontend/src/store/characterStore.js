// characterStore.js
// Estado global de personajes del proyecto activo con Zustand.

import { create } from 'zustand'
import { charactersAPI } from '../services/api'

let _personajesLoadSeq = 0

const useCharacterStore = create((set, get) => ({
  personajes: [],
  proyectoIdCargado: null,
  personajeEditando: null,   // personaje abierto en el modal de edición
  cargando: false,
  guardando: false,
  generandoAvatar: false,
  subiendoRetrato: false,
  calibrandoAdnId: null,
  error: null,

  // ─── ACCIONES ──────────────────────────────────────────────────────────

  cargarPersonajes: async (idProyecto) => {
    if (!idProyecto) return []
    const idNum = Number(idProyecto)
    const seq = ++_personajesLoadSeq
    const cambiaProyecto = Number(get().proyectoIdCargado) !== idNum

    set({
      ...(cambiaProyecto ? { personajes: [], personajeEditando: null } : {}),
      proyectoIdCargado: idNum,
      cargando: true,
      error: null,
    })
    try {
      const r = await charactersAPI.listar(idNum)
      if (seq !== _personajesLoadSeq) return []
      const lista = r?.data || []
      set({ personajes: lista, proyectoIdCargado: idNum, cargando: false })
      return lista
    } catch (e) {
      if (seq !== _personajesLoadSeq) return []
      set({ error: 'Error al cargar personajes', cargando: false })
      return []
    }
  },

  crearPersonaje: async (idProyecto, datos) => {
    set({ guardando: true, error: null })
    try {
      const r = await charactersAPI.crear(idProyecto, datos)
      const nuevo = r?.data
      if (nuevo) {
        set(state => ({
          personajes: [...state.personajes, nuevo],
          guardando: false
        }))
      }
      return { exito: true, personaje: nuevo }
    } catch (e) {
      const msg = e.response?.data?.detail || 'Error al crear personaje'
      set({ error: msg, guardando: false })
      return { exito: false, error: msg }
    }
  },

  actualizarPersonaje: async (idProyecto, idPersonaje, datos, regenerarFicha = false) => {
    set({ guardando: true, error: null })
    try {
      const r = await charactersAPI.actualizar(idProyecto, idPersonaje, datos, regenerarFicha)
      const actualizado = r?.data
      if (actualizado) {
        set(state => ({
          personajes: state.personajes.map(p =>
            p.id === idPersonaje ? actualizado : p
          ),
          personajeEditando: state.personajeEditando?.id === idPersonaje ? actualizado : state.personajeEditando,
          guardando: false
        }))
      }
      return { exito: true, personaje: actualizado }
    } catch (e) {
      const msg = e.response?.data?.detail || 'Error al actualizar'
      set({ error: msg, guardando: false })
      return { exito: false, error: msg }
    }
  },

  eliminarPersonaje: async (idProyecto, idPersonaje) => {
    try {
      await charactersAPI.eliminar(idProyecto, idPersonaje)
      set(state => ({
        personajes: state.personajes.filter(p => p.id !== idPersonaje),
        personajeEditando: state.personajeEditando?.id === idPersonaje ? null : state.personajeEditando
      }))
      return { exito: true }
    } catch (e) {
      return { exito: false, error: 'Error al eliminar personaje' }
    }
  },

  generarAvatar: async (idProyecto, idPersonaje, datos = {}) => {
    set({ generandoAvatar: true, error: null })
    try {
      const r = await charactersAPI.generarAvatar(idProyecto, idPersonaje, datos)
      const data = r?.data || {}
      if (data?.exito && data?.personaje) {
        set(state => ({
          personajes: state.personajes.map(p =>
            p.id === idPersonaje ? data.personaje : p
          ),
          personajeEditando: state.personajeEditando?.id === idPersonaje ? data.personaje : state.personajeEditando,
          generandoAvatar: false
        }))
      } else {
        set({ generandoAvatar: false })
      }
      return { exito: true, data }
    } catch (e) {
      const msg = e.response?.data?.detail || e.message || 'Error al generar avatar con Firma Visual'
      set({ error: msg, generandoAvatar: false })
      return { exito: false, error: msg }
    }
  },

  subirRetrato: async (idPersonaje, archivo) => {
    set({ subiendoRetrato: true, error: null })
    try {
      const formData = new FormData()
      formData.append('file', archivo)
      const r = await charactersAPI.subirRetrato(idPersonaje, formData)
      const data = r?.data || {}
      const actualizado = data?.personaje
      const nuevaUrl = data?.avatar_url || data?.portrait_url || actualizado?.avatar_url
      if (actualizado || nuevaUrl) {
        set(state => ({
          personajes: state.personajes.map(p =>
            p.id === idPersonaje
              ? (actualizado ? { ...p, ...actualizado } : { ...p, avatar_url: nuevaUrl })
              : p
          ),
          personajeEditando: state.personajeEditando?.id === idPersonaje
            ? (actualizado ? { ...state.personajeEditando, ...actualizado } : { ...state.personajeEditando, avatar_url: nuevaUrl })
            : state.personajeEditando,
          subiendoRetrato: false,
        }))
      } else {
        set({ subiendoRetrato: false })
      }
      return { exito: true, data }
    } catch (e) {
      const msg = e.response?.data?.detail || e.message || 'Error al subir retrato externo'
      set({ error: msg, subiendoRetrato: false })
      return { exito: false, error: msg }
    }
  },

  importarPersonajesDelGuion: async (idProyecto, datos = {}) => {
    set({ cargando: true, error: null })
    try {
      const r = await charactersAPI.importarDelGuion(idProyecto, datos)
      const data = r?.data || {}
      if (data?.personajes) {
        set({ personajes: data.personajes, cargando: false })
      } else {
        set({ cargando: false })
      }
      return { exito: true, data }
    } catch (e) {
      const msg = e.response?.data?.detail || 'Error al importar personajes'
      set({ error: msg, cargando: false })
      return { exito: false, error: msg }
    }
  },

  regenerarFicha: async (idProyecto, idPersonaje) => {
    set({ guardando: true, error: null })
    try {
      const r = await charactersAPI.regenerarFicha(idProyecto, idPersonaje)
      const data = r?.data
      if (data) {
        set(state => ({
          personajes: state.personajes.map(p =>
            p.id === idPersonaje ? data : p
          ),
          guardando: false
        }))
      }
      return { exito: true, personaje: data }
    } catch (e) {
      const msg = e.response?.data?.detail || 'Error al regenerar ficha'
      set({ error: msg, guardando: false })
      return { exito: false, error: msg }
    }
  },

  calibrarAdnVision: async (idProyecto, idPersonaje) => {
    set({ calibrandoAdnId: idPersonaje, error: null })
    try {
      const r = await charactersAPI.calibrarAdnVision(idProyecto, idPersonaje)
      const data = r?.data || {}
      if (data?.adn_visual) {
        set(state => ({
          personajes: state.personajes.map(p =>
            p.id === idPersonaje ? { ...p, adn_visual: data.adn_visual } : p
          ),
          personajeEditando: state.personajeEditando?.id === idPersonaje
            ? { ...state.personajeEditando, adn_visual: data.adn_visual }
            : state.personajeEditando,
          calibrandoAdnId: null
        }))
      } else {
        set({ calibrandoAdnId: null })
      }
      return { exito: true, data }
    } catch (e) {
      const msg = e.response?.data?.detail || e.message || 'Error al calibrar ADN con Visión IA'
      set({ error: msg, calibrandoAdnId: null })
      return { exito: false, error: msg }
    }
  },

  setPersonajeEditando: (personaje) => set({ personajeEditando: personaje }),
  limpiarError: () => set({ error: null }),
}))

export default useCharacterStore