// VinetasCapituloPanel.jsx
// Pestaña "Viñetas y Uploads" estilo Canva (cuadrícula 2 columnas):
// - Selector de capítulo ("Todos" o capítulo concreto)
// - Botón "+ Subir imagen desde PC" funcional (accept="image/*" multiple)
// - 1 clic garantizado: si hay marco seleccionado encaja con clipPath; si no, inserta como imagen libre al centro
// - Drag & Drop real con application/x-mep-image y setDragImage limpio (solo la miniatura)

import React, { useEffect, useState, useMemo, useRef } from 'react'
import {
  Image as ImageIcon,
  RefreshCw,
  Film,
  FolderUp,
  MessageSquare,
} from 'lucide-react'
import useProjectStore from '../../store/projectStore'
import useEditorStore from '../../store/editorStore'
import { obtenerUrlImagen } from '../../services/api'
import Spinner from '../UI/Spinner'

export default function VinetasCapituloPanel({ canvasRef }) {
  const {
    proyectoActivo,
    cargarVinetasCatalogo,
    subirImagenesCapitulo,
    getVinetasCapitulo,
    cargandoVinetasCatalogo,
    vinetasCatalogo,
    vinetasCatalogoProyectoId,
    vinetasEstudio,
  } = useProjectStore()

  const { capitulos, capituloActivo } = useEditorStore()

  const [capituloSeleccionado, setCapituloSeleccionado] = useState('todos')
  const [subiendo, setSubiendo] = useState(false)
  const [uploadsLocales, setUploadsLocales] = useState([])
  const fileInputRef = useRef(null)

  useEffect(() => {
    if (proyectoActivo?.id) {
      cargarVinetasCatalogo(proyectoActivo.id)
    }
  }, [proyectoActivo?.id, cargarVinetasCatalogo])

  // Subir imágenes desde PC (persiste en backend y ofrece preview/inserción inmediata)
  const handleSeleccionarArchivos = async (e) => {
    const files = e.target.files
    if (!files || files.length === 0) return
    const fileArr = Array.from(files)
    const capTarget =
      capituloSeleccionado === 'todos' ? capituloActivo?.numero || 1 : Number(capituloSeleccionado)

    setSubiendo(true)
    try {
      if (proyectoActivo?.id) {
        await subirImagenesCapitulo(proyectoActivo.id, capTarget, files)
      } else {
        throw new Error('Sin proyecto activo')
      }
    } catch (err) {
      console.warn('Fallback local para imágenes subidas:', err)
      fileArr.forEach((file, idx) => {
        const reader = new FileReader()
        reader.onload = (ev) => {
          const dataUrl = ev.target?.result
          if (!dataUrl) return
          setUploadsLocales((prev) => [
            {
              id: `local_${Date.now()}_${idx}`,
              imagen_url: dataUrl,
              capitulo_num: capTarget,
              pagina_num: 0,
              vineta_num: prev.length + 1,
              label: file.name,
            },
            ...prev,
          ])
        }
        reader.readAsDataURL(file)
      })
    } finally {
      setSubiendo(false)
      if (fileInputRef.current) fileInputRef.current.value = ''
    }
  }

  // Combinar viñetas de BD + memoria + subidas locales (estrictamente filtradas por proyectoActivo.id)
  const vinetas = useMemo(() => {
    const activeProjId = proyectoActivo?.id ? Number(proyectoActivo.id) : null
    if (!activeProjId) return uploadsLocales.filter((v) => Boolean(v?.imagen_url))

    const base =
      capituloSeleccionado === 'todos'
        ? (() => {
            const vistos = new Set()
            const todas = []
            const add = (v) => {
              if (!v?.imagen_url) return
              const key = `${v.imagen_url}`
              if (!vistos.has(key)) {
                vistos.add(key)
                todas.push(v)
              }
            }
            const catalogoValido =
              vinetasCatalogoProyectoId === null || Number(vinetasCatalogoProyectoId) === activeProjId
                ? (vinetasCatalogo || []).filter((v) => v.proyecto_id === undefined || Number(v.proyecto_id) === activeProjId)
                : []
            catalogoValido.forEach(add)
            const prefijo = `${activeProjId}_`
            Object.entries(vinetasEstudio || {}).forEach(([clave, v]) => {
              if (String(clave).startsWith(prefijo)) add(v)
            })
            return todas
          })()
        : getVinetasCapitulo(Number(capituloSeleccionado), activeProjId)

    const merged = [...uploadsLocales, ...(base || [])]
    return merged.filter((v) => Boolean(v?.imagen_url))
  }, [proyectoActivo?.id, capituloSeleccionado, vinetasCatalogo, vinetasCatalogoProyectoId, vinetasEstudio, uploadsLocales, getVinetasCapitulo])

  // 1 clic garantizado: dentro del marco seleccionado o como imagen libre en el centro
  const handleClicImagen = (vin) => {
    const urlAbs = obtenerUrlImagen(vin.imagen_url)
    if (!urlAbs) return
    if (canvasRef?.current?.insertarImagenCanva) {
      canvasRef.current.insertarImagenCanva(urlAbs)
    } else if (canvasRef?.current?.insertarImagenEnVineta) {
      canvasRef.current.insertarImagenEnVineta(urlAbs)
    }
  }

  return (
    <div className="flex flex-col h-full bg-[var(--mep-surface)] text-[var(--mep-text)]">
      {/* ── Cabecera ── */}
      <div className="p-3 border-b border-[var(--mep-border)] space-y-2 flex-shrink-0">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2">
            <Film className="w-4 h-4 text-[var(--mep-accent)]" />
            <h3 className="font-titulo text-xs font-black uppercase tracking-wider">
              Viñetas y Uploads
            </h3>
          </div>
          <button
            type="button"
            onClick={() => proyectoActivo?.id && cargarVinetasCatalogo(proyectoActivo.id)}
            disabled={cargandoVinetasCatalogo || subiendo}
            className="text-[var(--mep-text-muted)] hover:text-[var(--mep-accent)] p-1 rounded cursor-pointer disabled:opacity-50"
            title="Recargar catálogo"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${cargandoVinetasCatalogo || subiendo ? 'animate-spin' : ''}`} />
          </button>
        </div>

        {/* Selector de capítulo */}
        <select
          value={capituloSeleccionado}
          onChange={(e) => {
            const val = e.target.value
            setCapituloSeleccionado(val === 'todos' ? 'todos' : Number(val))
          }}
          className="w-full text-xs py-1.5 px-2.5 rounded-lg border border-[var(--mep-border)] bg-[var(--mep-bg)] text-[var(--mep-text)] font-titulo font-bold focus:outline-none focus:border-[var(--mep-accent)]"
        >
          <option value="todos" style={{ backgroundColor: 'var(--mep-surface)', color: 'var(--mep-text)' }}>Todos los capítulos</option>
          {(capitulos || []).map((c) => (
            <option key={c.id || c.numero} value={c.numero} style={{ backgroundColor: 'var(--mep-surface)', color: 'var(--mep-text)' }}>
              Capítulo {c.numero} {c.titulo ? `— ${c.titulo}` : ''}
            </option>
          ))}
        </select>

        {/* Subida local funcional */}
        <input
          type="file"
          ref={fileInputRef}
          multiple
          accept="image/*"
          className="hidden"
          onChange={handleSeleccionarArchivos}
        />
        <button
          type="button"
          onClick={() => fileInputRef.current?.click()}
          disabled={subiendo}
          className="w-full py-2 px-3 rounded-xl bg-[var(--mep-accent)] hover:opacity-90 text-[var(--mep-accent-text)] font-titulo font-black text-xs flex items-center justify-center gap-1.5 shadow-xs transition-opacity cursor-pointer disabled:opacity-50"
        >
          {subiendo ? (
            <>
              <RefreshCw className="w-3.5 h-3.5 animate-spin" />
              <span>Subiendo...</span>
            </>
          ) : (
            <>
              <FolderUp className="w-3.5 h-3.5" />
              <span>+ Subir imagen desde PC</span>
            </>
          )}
        </button>

        <p className="text-[10px] text-[var(--mep-text-muted)] leading-tight">
          Clic para insertar (en marco seleccionado o libre). Arrastra sobre un marco para encajar.
        </p>
      </div>

      {/* ── Cuadrícula de 2 columnas con miniaturas limpias ── */}
      <div className="flex-1 overflow-y-auto p-2.5">
        {cargandoVinetasCatalogo ? (
          <div className="py-10 text-center">
            <Spinner texto="Cargando viñetas..." size="sm" />
          </div>
        ) : vinetas.length === 0 ? (
          <div className="p-4 text-center rounded-xl border border-dashed border-[var(--mep-border)] bg-[var(--mep-bg)] space-y-2 mt-2">
            <ImageIcon className="w-7 h-7 text-[var(--mep-text-muted)] mx-auto opacity-45" />
            <p className="font-titulo text-xs font-bold text-[var(--mep-text)]">Sin imágenes todavía</p>
            <p className="text-[11px] text-[var(--mep-text-muted)]">
              Genera viñetas en el Estudio o sube imágenes desde tu PC.
            </p>
          </div>
        ) : (
          <div className="grid grid-cols-2 gap-2">
            {vinetas.map((vin, idx) => {
              const urlAbs = obtenerUrlImagen(vin.imagen_url)
              const etiqueta =
                vin.label ||
                `C${vin.capitulo_num || 1}·P${vin.pagina_num || 1}·V${vin.vineta_num || idx + 1}`

              return (
                <div
                  key={`${vin.id || idx}_${vin.imagen_url}`}
                  onClick={() => handleClicImagen(vin)}
                  className="group relative rounded-xl border border-[var(--mep-border)] hover:border-[var(--mep-accent)] bg-[var(--mep-bg)] overflow-hidden cursor-pointer transition-all shadow-xs"
                  title="Clic para insertar · Arrastra sobre el lienzo"
                >
                  <div className="aspect-square w-full bg-[var(--mep-surface)] overflow-hidden">
                    <img
                      src={urlAbs}
                      alt={etiqueta}
                      crossOrigin="anonymous"
                      draggable={true}
                      onDragStart={(e) => {
                        e.dataTransfer.setData('application/x-mep-image', urlAbs)
                        e.dataTransfer.setData('text/plain', urlAbs)
                        e.dataTransfer.effectAllowed = 'copy'
                        if (e.dataTransfer.setDragImage) {
                          e.dataTransfer.setDragImage(e.currentTarget, 40, 40)
                        }
                      }}
                      className="w-full h-full object-cover group-hover:scale-105 transition-transform duration-200 cursor-grab active:cursor-grabbing"
                      loading="lazy"
                    />
                  </div>
                  <div className="px-1.5 py-1 flex items-center justify-between gap-1 bg-[var(--mep-surface)]">
                    <span className="text-[10px] font-mono font-bold text-[var(--mep-text)] truncate">
                      {etiqueta}
                    </span>
                    {vin.dialogo && (
                      <button
                        type="button"
                        onClick={(e) => {
                          e.stopPropagation()
                          canvasRef?.current?.insertarBocadilloVectorial?.('dialogo', vin.dialogo)
                        }}
                        className="p-0.5 rounded text-[var(--mep-accent)] hover:bg-[var(--mep-bg)] cursor-pointer"
                        title={`Insertar bocadillo: "${vin.dialogo}"`}
                      >
                        <MessageSquare className="w-3 h-3" />
                      </button>
                    )}
                  </div>
                </div>
              )
            })}
          </div>
        )}
      </div>
    </div>
  )
}
