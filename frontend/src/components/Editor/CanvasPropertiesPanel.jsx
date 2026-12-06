// CanvasPropertiesPanel.jsx
// Inspector contextual de propiedades para Canvas Studio v2:
// Edita Marcos (tamaño, rotación, borde, radio, encuadre/zoom interno de imagen),
// Bocadillos (fuente, tamaño, colores, grosor de borde, Flip X/Y de cola, rotación),
// SFX y Overlays (opacidad, trazo, rotación).

import React from 'react'
import {
  Sliders,
  FlipHorizontal2,
  FlipVertical2,
  RotateCw,
  ZoomIn,
  Move,
  Trash2,
  Maximize2,
  Square,
  MessageSquare,
  Sparkles,
  Image as ImageIcon,
} from 'lucide-react'

const FUENTES_INSPECTOR = [
  'Comic Relief',
  'Bangers',
  'Comic Neue',
  'Oswald',
  'Chango',
  'Cinzel',
  'Bebas Neue',
  'Playfair Display',
  'Georgia',
  'Inter',
  'Arial',
]

export default function CanvasPropertiesPanel({ objetoSeleccionado, canvasRef }) {
  if (!objetoSeleccionado) return null

  const { kind } = objetoSeleccionado

  return (
    <div className="border-t border-rdc-border bg-rdc-primary/90 p-3 space-y-2.5 flex-shrink-0 max-h-[46%] overflow-y-auto">
      <div className="flex items-center justify-between gap-2 pb-1.5 border-b border-rdc-border/70">
        <div className="flex items-center gap-1.5 text-[11px] font-titulo font-black uppercase tracking-wider text-amber-400">
          {kind === 'panel' && <Square className="w-3.5 h-3.5" />}
          {kind === 'balloon' && <MessageSquare className="w-3.5 h-3.5" />}
          {(kind === 'sfx' || kind === 'text') && <Sparkles className="w-3.5 h-3.5" />}
          {(kind === 'fx' || kind === 'image') && <ImageIcon className="w-3.5 h-3.5" />}
          <span>
            {kind === 'panel'
              ? 'Propiedades del Marco'
              : kind === 'balloon'
                ? 'Propiedades del Bocadillo'
                : kind === 'sfx'
                  ? 'Propiedades SFX'
                  : kind === 'fx'
                    ? 'Overlay / Efecto'
                    : 'Imagen / Elemento'}
          </span>
        </div>
        <Sliders className="w-3.5 h-3.5 text-rdc-muted" />
      </div>

      {/* ── PROPIEDADES DE MARCO / VIÑETA ── */}
      {kind === 'panel' && (
        <div className="space-y-2.5 text-[11px]">
          <div className="grid grid-cols-2 gap-2">
            <div>
              <label className="text-[10px] text-rdc-muted block mb-0.5">Ancho (px)</label>
              <input
                type="number"
                min={40}
                max={2400}
                value={Math.round(objetoSeleccionado.width || 200)}
                onChange={(e) =>
                  canvasRef.current?.actualizarPropiedadMarco?.({
                    width: Math.max(40, parseInt(e.target.value, 10) || 40),
                  })
                }
                className="w-full px-2 py-1 rounded-lg border border-rdc-border bg-rdc-secondary text-rdc-text font-mono text-xs"
              />
            </div>
            <div>
              <label className="text-[10px] text-rdc-muted block mb-0.5">Alto (px)</label>
              <input
                type="number"
                min={40}
                max={3000}
                value={Math.round(objetoSeleccionado.height || 200)}
                onChange={(e) =>
                  canvasRef.current?.actualizarPropiedadMarco?.({
                    height: Math.max(40, parseInt(e.target.value, 10) || 40),
                  })
                }
                className="w-full px-2 py-1 rounded-lg border border-rdc-border bg-rdc-secondary text-rdc-text font-mono text-xs"
              />
            </div>
          </div>

          <div className="grid grid-cols-2 gap-2">
            <div>
              <label className="text-[10px] text-rdc-muted flex justify-between mb-0.5">
                <span>Borde</span>
                <span className="font-mono text-amber-400">{objetoSeleccionado.strokeWidth ?? 4}px</span>
              </label>
              <input
                type="range"
                min={1}
                max={12}
                step={1}
                value={objetoSeleccionado.strokeWidth ?? 4}
                onChange={(e) =>
                  canvasRef.current?.actualizarPropiedadMarco?.({
                    strokeWidth: Number(e.target.value),
                  })
                }
                className="w-full accent-amber-500 cursor-pointer"
              />
            </div>
            <div>
              <label className="text-[10px] text-rdc-muted flex justify-between mb-0.5">
                <span>Radio</span>
                <span className="font-mono text-amber-400">{objetoSeleccionado.rx ?? 0}px</span>
              </label>
              <input
                type="range"
                min={0}
                max={40}
                step={1}
                value={objetoSeleccionado.rx ?? 0}
                onChange={(e) =>
                  canvasRef.current?.actualizarPropiedadMarco?.({
                    rx: Number(e.target.value),
                  })
                }
                className="w-full accent-amber-500 cursor-pointer"
              />
            </div>
          </div>

          <div className="grid grid-cols-3 gap-2 items-center">
            <div>
              <label className="text-[10px] text-rdc-muted block mb-0.5">Color borde</label>
              <input
                type="color"
                value={objetoSeleccionado.stroke || '#000000'}
                onChange={(e) =>
                  canvasRef.current?.actualizarPropiedadMarco?.({ stroke: e.target.value })
                }
                className="w-full h-7 rounded border border-rdc-border bg-rdc-secondary cursor-pointer p-0.5"
              />
            </div>
            <div>
              <label className="text-[10px] text-rdc-muted block mb-0.5">Fondo</label>
              <input
                type="color"
                value={
                  objetoSeleccionado.fill && objetoSeleccionado.fill.startsWith('#')
                    ? objetoSeleccionado.fill
                    : '#FFFFFF'
                }
                onChange={(e) =>
                  canvasRef.current?.actualizarPropiedadMarco?.({ fill: e.target.value })
                }
                className="w-full h-7 rounded border border-rdc-border bg-rdc-secondary cursor-pointer p-0.5"
              />
            </div>
            <div>
              <label className="text-[10px] text-rdc-muted flex items-center gap-0.5 mb-0.5">
                <RotateCw className="w-2.5 h-2.5" />
                <span>Giro °</span>
              </label>
              <input
                type="number"
                min={-180}
                max={180}
                value={Math.round(objetoSeleccionado.angle || 0)}
                onChange={(e) =>
                  canvasRef.current?.actualizarPropiedadMarco?.({
                    angle: parseInt(e.target.value, 10) || 0,
                  })
                }
                className="w-full px-1.5 py-1 rounded border border-rdc-border bg-rdc-secondary text-rdc-text font-mono text-xs"
              />
            </div>
          </div>

          {/* ── ENCUADRE INTERNO DE IMAGEN DENTRO DEL MARCO ── */}
          {objetoSeleccionado.hasImage && (
            <div className="pt-2 border-t border-rdc-border/70 space-y-2">
              <div className="flex items-center justify-between">
                <span className="text-[10px] font-bold uppercase tracking-wider text-sky-400 flex items-center gap-1">
                  <ZoomIn className="w-3 h-3" />
                  Encuadre de Imagen
                </span>
                <div className="flex items-center gap-1">
                  <button
                    type="button"
                    onClick={() =>
                      canvasRef.current?.ajustarImagenEnMarco?.(objetoSeleccionado.panelId, {
                        resetCover: true,
                      })
                    }
                    className="px-1.5 py-0.5 rounded bg-rdc-card hover:bg-rdc-accent hover:text-white border border-rdc-border text-[10px] font-semibold cursor-pointer"
                    title="Reajustar imagen al marco (Cover)"
                  >
                    <Maximize2 className="w-2.5 h-2.5 inline mr-0.5" />
                    Cover
                  </button>
                  <button
                    type="button"
                    onClick={() => canvasRef.current?.limpiarMarcoSeleccionado?.()}
                    className="px-1.5 py-0.5 rounded bg-red-500/15 hover:bg-red-500 text-red-400 hover:text-white border border-red-500/30 text-[10px] font-semibold cursor-pointer"
                    title="Quitar imagen del marco"
                  >
                    <Trash2 className="w-2.5 h-2.5 inline" />
                  </button>
                </div>
              </div>

              <div>
                <label className="text-[10px] text-rdc-muted flex justify-between mb-0.5">
                  <span>Zoom interno</span>
                  <span className="font-mono text-sky-400">
                    {Math.round((objetoSeleccionado.imageZoom || 1) * 100)}%
                  </span>
                </label>
                <input
                  type="range"
                  min={50}
                  max={300}
                  step={5}
                  value={Math.round((objetoSeleccionado.imageZoom || 1) * 100)}
                  onChange={(e) =>
                    canvasRef.current?.ajustarImagenEnMarco?.(objetoSeleccionado.panelId, {
                      zoomFactor: Number(e.target.value) / 100,
                    })
                  }
                  className="w-full accent-sky-500 cursor-pointer"
                />
              </div>

              <div className="grid grid-cols-2 gap-2">
                <div>
                  <label className="text-[10px] text-rdc-muted flex justify-between">
                    <span className="flex items-center gap-0.5">
                      <Move className="w-2.5 h-2.5" /> Pos X
                    </span>
                    <span className="font-mono">{Math.round(objetoSeleccionado.imageOffsetX || 0)}</span>
                  </label>
                  <input
                    type="range"
                    min={-250}
                    max={250}
                    step={4}
                    value={Math.round(objetoSeleccionado.imageOffsetX || 0)}
                    onChange={(e) =>
                      canvasRef.current?.ajustarImagenEnMarco?.(objetoSeleccionado.panelId, {
                        offsetX: Number(e.target.value),
                      })
                    }
                    className="w-full accent-sky-500 cursor-pointer"
                  />
                </div>
                <div>
                  <label className="text-[10px] text-rdc-muted flex justify-between">
                    <span className="flex items-center gap-0.5">
                      <Move className="w-2.5 h-2.5" /> Pos Y
                    </span>
                    <span className="font-mono">{Math.round(objetoSeleccionado.imageOffsetY || 0)}</span>
                  </label>
                  <input
                    type="range"
                    min={-250}
                    max={250}
                    step={4}
                    value={Math.round(objetoSeleccionado.imageOffsetY || 0)}
                    onChange={(e) =>
                      canvasRef.current?.ajustarImagenEnMarco?.(objetoSeleccionado.panelId, {
                        offsetY: Number(e.target.value),
                      })
                    }
                    className="w-full accent-sky-500 cursor-pointer"
                  />
                </div>
              </div>
            </div>
          )}
        </div>
      )}

      {/* ── PROPIEDADES DE BOCADILLO ── */}
      {kind === 'balloon' && (
        <div className="space-y-2 text-[11px]">
          <div className="grid grid-cols-2 gap-2">
            <div>
              <label className="text-[10px] text-rdc-muted block mb-0.5">Tipografía</label>
              <select
                value={objetoSeleccionado.fontFamily || 'Comic Relief'}
                onChange={(e) =>
                  canvasRef.current?.actualizarPropiedadBocadillo?.({ fontFamily: e.target.value })
                }
                className="w-full px-2 py-1 rounded-lg border border-rdc-border bg-rdc-secondary text-rdc-text text-xs"
              >
                {FUENTES_INSPECTOR.map((f) => (
                  <option key={f} value={f}>
                    {f}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="text-[10px] text-rdc-muted block mb-0.5">Tamaño texto</label>
              <input
                type="number"
                min={10}
                max={72}
                value={Math.round(objetoSeleccionado.fontSize || 18)}
                onChange={(e) =>
                  canvasRef.current?.actualizarPropiedadBocadillo?.({
                    fontSize: Math.max(10, parseInt(e.target.value, 10) || 18),
                  })
                }
                className="w-full px-2 py-1 rounded-lg border border-rdc-border bg-rdc-secondary text-rdc-text font-mono text-xs"
              />
            </div>
          </div>

          <div className="grid grid-cols-3 gap-2">
            <div>
              <label className="text-[10px] text-rdc-muted block mb-0.5">Texto</label>
              <input
                type="color"
                value={objetoSeleccionado.textColor || '#111111'}
                onChange={(e) =>
                  canvasRef.current?.actualizarPropiedadBocadillo?.({ textColor: e.target.value })
                }
                className="w-full h-7 rounded border border-rdc-border bg-rdc-secondary cursor-pointer p-0.5"
              />
            </div>
            <div>
              <label className="text-[10px] text-rdc-muted block mb-0.5">Relleno</label>
              <input
                type="color"
                value={objetoSeleccionado.shapeFill || '#FFFFFF'}
                onChange={(e) =>
                  canvasRef.current?.actualizarPropiedadBocadillo?.({ shapeFill: e.target.value })
                }
                className="w-full h-7 rounded border border-rdc-border bg-rdc-secondary cursor-pointer p-0.5"
              />
            </div>
            <div>
              <label className="text-[10px] text-rdc-muted block mb-0.5">Borde</label>
              <input
                type="color"
                value={objetoSeleccionado.shapeStroke || '#111111'}
                onChange={(e) =>
                  canvasRef.current?.actualizarPropiedadBocadillo?.({ shapeStroke: e.target.value })
                }
                className="w-full h-7 rounded border border-rdc-border bg-rdc-secondary cursor-pointer p-0.5"
              />
            </div>
          </div>

          <div className="grid grid-cols-2 gap-2">
            <div>
              <label className="text-[10px] text-rdc-muted flex justify-between mb-0.5">
                <span>Grosor borde</span>
                <span className="font-mono text-amber-400">
                  {objetoSeleccionado.shapeStrokeWidth ?? 3}px
                </span>
              </label>
              <input
                type="range"
                min={1}
                max={10}
                step={0.5}
                value={objetoSeleccionado.shapeStrokeWidth ?? 3}
                onChange={(e) =>
                  canvasRef.current?.actualizarPropiedadBocadillo?.({
                    shapeStrokeWidth: Number(e.target.value),
                  })
                }
                className="w-full accent-amber-500 cursor-pointer"
              />
            </div>
            <div>
              <label className="text-[10px] text-rdc-muted flex justify-between mb-0.5">
                <span>Rotación</span>
                <span className="font-mono text-amber-400">
                  {Math.round(objetoSeleccionado.angle || 0)}°
                </span>
              </label>
              <input
                type="range"
                min={-180}
                max={180}
                step={1}
                value={Math.round(objetoSeleccionado.angle || 0)}
                onChange={(e) =>
                  canvasRef.current?.actualizarPropiedadBocadillo?.({
                    angle: Number(e.target.value),
                  })
                }
                className="w-full accent-amber-500 cursor-pointer"
              />
            </div>
          </div>

          <div className="grid grid-cols-2 gap-2 pt-0.5">
            <button
              type="button"
              onClick={() => canvasRef.current?.actualizarPropiedadBocadillo?.({ toggleFlipX: true })}
              className="py-1.5 px-2 rounded-lg bg-rdc-card hover:bg-rdc-accent hover:text-white border border-rdc-border text-[11px] font-titulo font-bold flex items-center justify-center gap-1 cursor-pointer transition-colors"
            >
              <FlipHorizontal2 className="w-3.5 h-3.5" />
              <span>Flip Cola X</span>
            </button>
            <button
              type="button"
              onClick={() => canvasRef.current?.actualizarPropiedadBocadillo?.({ toggleFlipY: true })}
              className="py-1.5 px-2 rounded-lg bg-rdc-card hover:bg-rdc-accent hover:text-white border border-rdc-border text-[11px] font-titulo font-bold flex items-center justify-center gap-1 cursor-pointer transition-colors"
            >
              <FlipVertical2 className="w-3.5 h-3.5" />
              <span>Flip Cola Y</span>
            </button>
          </div>
          <p className="text-[10px] text-rdc-muted">
            Doble clic sobre el globo para editar el texto directamente.
          </p>
        </div>
      )}

      {/* ── PROPIEDADES DE FX OVERLAY / IMAGEN LIBRE / SFX ── */}
      {(kind === 'fx' || kind === 'image' || kind === 'sfx' || kind === 'text') && (
        <div className="space-y-2 text-[11px]">
          <div>
            <label className="text-[10px] text-rdc-muted flex justify-between mb-0.5">
              <span>Opacidad</span>
              <span className="font-mono text-amber-400">
                {Math.round((objetoSeleccionado.opacity ?? 1) * 100)}%
              </span>
            </label>
            <input
              type="range"
              min={10}
              max={100}
              step={5}
              value={Math.round((objetoSeleccionado.opacity ?? 1) * 100)}
              onChange={(e) =>
                canvasRef.current?.actualizarObjetoActivo?.({
                  opacity: Number(e.target.value) / 100,
                })
              }
              className="w-full accent-amber-500 cursor-pointer"
            />
          </div>

          <div>
            <label className="text-[10px] text-rdc-muted flex justify-between mb-0.5">
              <span>Rotación</span>
              <span className="font-mono text-amber-400">
                {Math.round(objetoSeleccionado.angle || 0)}°
              </span>
            </label>
            <input
              type="range"
              min={-180}
              max={180}
              step={1}
              value={Math.round(objetoSeleccionado.angle || 0)}
              onChange={(e) =>
                canvasRef.current?.actualizarObjetoActivo?.({
                  angle: Number(e.target.value),
                })
              }
              className="w-full accent-amber-500 cursor-pointer"
            />
          </div>

          <div className="grid grid-cols-2 gap-2">
            <button
              type="button"
              onClick={() => canvasRef.current?.actualizarObjetoActivo?.({ toggleFlipX: true })}
              className="py-1 px-2 rounded-lg bg-rdc-card hover:bg-rdc-accent hover:text-white border border-rdc-border text-[10px] font-bold flex items-center justify-center gap-1 cursor-pointer"
            >
              <FlipHorizontal2 className="w-3 h-3" />
              <span>Flip X</span>
            </button>
            <button
              type="button"
              onClick={() => canvasRef.current?.actualizarObjetoActivo?.({ toggleFlipY: true })}
              className="py-1 px-2 rounded-lg bg-rdc-card hover:bg-rdc-accent hover:text-white border border-rdc-border text-[10px] font-bold flex items-center justify-center gap-1 cursor-pointer"
            >
              <FlipVertical2 className="w-3 h-3" />
              <span>Flip Y</span>
            </button>
          </div>
        </div>
      )}
    </div>
  )
}
