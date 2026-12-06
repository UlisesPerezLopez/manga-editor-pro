// ContextualTopBar.jsx
// Zona 2 estilo Canva (h-11): barra contextual dinámica que cambia automáticamente según el objeto seleccionado.
// Incluye catálogo agrupado de tipografías, Negrita (B), Cursiva (I), Mayúsculas (AA), Contorno (0-6px + color),
// Interlineado, y controles de reencuadre (Zoom / Pos X / Pos Y / Cover) para marcos con imagen.

import React from 'react'
import {
  PlusSquare,
  Magnet,
  RotateCcw,
  BringToFront,
  SendToBack,
  Copy,
  Trash2,
  FlipHorizontal2,
  FlipVertical2,
  AlignLeft,
  AlignCenter,
  AlignRight,
  ZoomIn,
  ImageOff,
  Maximize2,
  Palette,
  Bold,
  Italic,
  CaseUpper,
  Move,
} from 'lucide-react'
import { FONT_GROUPS } from '../../data/fontCatalog'

export default function ContextualTopBar({
  objetoSeleccionado,
  canvasRef,
  snappingActivo,
  onToggleSnapping,
  pageBgColor = '#FFFFFF',
  onPageBgColorChange,
  onRestablecer,
}) {
  const kind = objetoSeleccionado?.kind || null

  const BotonesComunes = () => (
    <div className="flex items-center gap-1 pl-2 border-l border-[var(--mep-border)] flex-shrink-0">
      <button
        type="button"
        onClick={() => canvasRef.current?.traerAlFrente?.()}
        className="h-7 px-2 rounded-lg bg-[var(--mep-bg)] hover:border-[var(--mep-accent)] border border-[var(--mep-border)] text-[var(--mep-text)] text-[11px] font-semibold flex items-center gap-1 cursor-pointer"
        title="Traer al frente"
      >
        <BringToFront className="w-3.5 h-3.5 text-[var(--mep-accent)]" />
        <span className="hidden 2xl:inline">Frente</span>
      </button>
      <button
        type="button"
        onClick={() => canvasRef.current?.enviarAlFondo?.()}
        className="h-7 px-2 rounded-lg bg-[var(--mep-bg)] hover:border-[var(--mep-accent)] border border-[var(--mep-border)] text-[var(--mep-text)] text-[11px] font-semibold flex items-center gap-1 cursor-pointer"
        title="Enviar atrás"
      >
        <SendToBack className="w-3.5 h-3.5 text-[var(--mep-accent)]" />
        <span className="hidden 2xl:inline">Atrás</span>
      </button>
      <button
        type="button"
        onClick={() => canvasRef.current?.duplicarSeleccion?.()}
        className="h-7 px-2 rounded-lg bg-[var(--mep-bg)] hover:border-[var(--mep-accent)] border border-[var(--mep-border)] text-[var(--mep-text)] text-[11px] font-semibold flex items-center gap-1 cursor-pointer"
        title="Duplicar (Ctrl+D)"
      >
        <Copy className="w-3.5 h-3.5 text-[var(--mep-accent)]" />
        <span className="hidden xl:inline">Duplicar</span>
      </button>
      <button
        type="button"
        onClick={() => canvasRef.current?.eliminarSeleccion?.()}
        className="h-7 px-2 rounded-lg bg-red-500/10 hover:bg-red-500 text-red-500 hover:text-white border border-red-500/30 text-[11px] font-semibold flex items-center gap-1 cursor-pointer transition-colors"
        title="Eliminar (Supr)"
      >
        <Trash2 className="w-3.5 h-3.5" />
        <span className="hidden xl:inline">Eliminar</span>
      </button>
    </div>
  )

  return (
    <div className="h-11 bg-[var(--mep-surface)] border-b border-[var(--mep-border)] text-[var(--mep-text)] px-3 flex items-center justify-between gap-2 flex-shrink-0 z-20 overflow-x-auto select-none">
      {/* ── SIN SELECCIÓN ── */}
      {!kind && (
        <div className="flex items-center justify-between w-full gap-2">
          <div className="flex items-center gap-2">
            <label
              className="h-7 px-2.5 rounded-lg bg-[var(--mep-bg)] border border-[var(--mep-border)] flex items-center gap-1.5 text-[11px] font-titulo font-semibold text-[var(--mep-text)] cursor-pointer"
              title="Color de fondo de la página"
            >
              <Palette className="w-3.5 h-3.5 text-[var(--mep-accent)]" />
              <span>Fondo</span>
              <input
                type="color"
                value={pageBgColor}
                onChange={(e) => {
                  onPageBgColorChange?.(e.target.value)
                  canvasRef.current?.setPageBackground?.(e.target.value)
                }}
                className="w-4 h-4 rounded border border-[var(--mep-border)] cursor-pointer bg-transparent p-0"
              />
            </label>

            <button
              type="button"
              onClick={() => canvasRef.current?.anadirMarcoManual?.()}
              className="h-7 px-3 rounded-lg bg-[var(--mep-accent)] hover:opacity-90 text-[var(--mep-accent-text)] font-titulo font-black text-[11px] flex items-center gap-1.5 cursor-pointer shadow-xs transition-opacity"
            >
              <PlusSquare className="w-3.5 h-3.5" />
              <span>+ Añadir Marco</span>
            </button>

            <button
              type="button"
              onClick={onToggleSnapping}
              className={`h-7 px-2.5 rounded-lg border text-[11px] font-titulo font-bold flex items-center gap-1.5 cursor-pointer transition-all ${
                snappingActivo
                  ? 'bg-[var(--mep-accent)] border-[var(--mep-accent)] text-[var(--mep-accent-text)] shadow-xs'
                  : 'bg-[var(--mep-bg)] border-[var(--mep-border)] text-[var(--mep-text-muted)] hover:text-[var(--mep-text)]'
              }`}
              title="Activar o desactivar Guías Magnéticas de alineación (umbral 6px)"
            >
              <Magnet className="w-3.5 h-3.5" />
              <span>Guías Magnéticas: {snappingActivo ? 'ON' : 'OFF'}</span>
            </button>
          </div>

          <button
            type="button"
            onClick={onRestablecer}
            className="h-7 px-2.5 rounded-lg bg-[var(--mep-bg)] hover:border-[var(--mep-accent)] border border-[var(--mep-border)] text-[var(--mep-text-muted)] hover:text-[var(--mep-text)] text-[11px] font-titulo font-semibold flex items-center gap-1.5 cursor-pointer transition-colors"
            title="Restablecer página a plantilla limpia"
          >
            <RotateCcw className="w-3.5 h-3.5 text-[var(--mep-accent)]" />
            <span>Restablecer</span>
          </button>
        </div>
      )}

      {/* ── MARCO SELECCIONADO ── */}
      {kind === 'panel' && (
        <div className="flex items-center justify-between w-full gap-2">
          <div className="flex items-center gap-2 flex-shrink-0">
            <span className="text-[10px] font-titulo font-black uppercase tracking-wider px-2 py-0.5 rounded bg-[var(--mep-bg)] text-[var(--mep-accent)] border border-[var(--mep-border)]">
              Marco
            </span>

            {/* Borde 0-12px */}
            <div className="flex items-center gap-1 text-[11px] text-[var(--mep-text-muted)]">
              <span>Borde</span>
              <input
                type="range"
                min={0}
                max={12}
                step={1}
                value={objetoSeleccionado.strokeWidth ?? 4}
                onChange={(e) =>
                  canvasRef.current?.actualizarPropiedadMarco?.({
                    strokeWidth: Number(e.target.value),
                  })
                }
                style={{ accentColor: 'var(--mep-accent)' }}
                className="w-14 cursor-pointer"
              />
              <span className="font-mono text-[10px] text-[var(--mep-text)] w-6">
                {objetoSeleccionado.strokeWidth ?? 4}px
              </span>
            </div>

            {/* Color borde */}
            <label className="flex items-center gap-1 text-[11px] text-[var(--mep-text-muted)] cursor-pointer" title="Color de borde del marco">
              <input
                type="color"
                value={objetoSeleccionado.stroke || '#000000'}
                onChange={(e) =>
                  canvasRef.current?.actualizarPropiedadMarco?.({ stroke: e.target.value })
                }
                className="w-5 h-5 rounded border border-[var(--mep-border)] cursor-pointer bg-transparent p-0"
              />
            </label>

            {/* Radio esquina (solo para rectángulos) */}
            {objetoSeleccionado.shapeType === 'rect' && (
              <div className="flex items-center gap-1 text-[11px] text-[var(--mep-text-muted)]">
                <span>Radio</span>
                <input
                  type="range"
                  min={0}
                  max={40}
                  step={1}
                  value={objetoSeleccionado.rx ?? 0}
                  onChange={(e) =>
                    canvasRef.current?.actualizarPropiedadMarco?.({ rx: Number(e.target.value) })
                  }
                  style={{ accentColor: 'var(--mep-accent)' }}
                  className="w-12 cursor-pointer"
                />
                <span className="font-mono text-[10px] text-[var(--mep-text)] w-5">
                  {objetoSeleccionado.rx ?? 0}
                </span>
              </div>
            )}

            {/* Controles de Imagen Interna: Zoom, Pos X, Pos Y, Reencuadrar, Cover, Quitar */}
            {objetoSeleccionado.hasImage && (
              <div className="flex items-center gap-1.5 pl-2 border-l border-[var(--mep-border)]">
                <ZoomIn className="w-3.5 h-3.5 text-[var(--mep-accent)] flex-shrink-0" />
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
                  style={{ accentColor: 'var(--mep-accent)' }}
                  className="w-16 cursor-pointer"
                  title="Zoom de la imagen dentro del marco"
                />
                <span className="font-mono text-[10px] text-[var(--mep-accent)] w-8">
                  {Math.round((objetoSeleccionado.imageZoom || 1) * 100)}%
                </span>

                {/* Pos X */}
                <div className="flex items-center gap-1 text-[10px] text-[var(--mep-text-muted)]" title="Desplazar imagen horizontalmente (Pos X)">
                  <span>X</span>
                  <input
                    type="range"
                    min={-250}
                    max={250}
                    step={2}
                    value={Math.round(objetoSeleccionado.imageOffsetX || 0)}
                    onChange={(e) =>
                      canvasRef.current?.ajustarImagenEnMarco?.(objetoSeleccionado.panelId, {
                        offsetX: Number(e.target.value),
                      })
                    }
                    style={{ accentColor: 'var(--mep-accent)' }}
                    className="w-14 cursor-pointer"
                  />
                </div>

                {/* Pos Y */}
                <div className="flex items-center gap-1 text-[10px] text-[var(--mep-text-muted)]" title="Desplazar imagen verticalmente (Pos Y)">
                  <span>Y</span>
                  <input
                    type="range"
                    min={-250}
                    max={250}
                    step={2}
                    value={Math.round(objetoSeleccionado.imageOffsetY || 0)}
                    onChange={(e) =>
                      canvasRef.current?.ajustarImagenEnMarco?.(objetoSeleccionado.panelId, {
                        offsetY: Number(e.target.value),
                      })
                    }
                    style={{ accentColor: 'var(--mep-accent)' }}
                    className="w-14 cursor-pointer"
                  />
                </div>

                <button
                  type="button"
                  onClick={() => canvasRef.current?.activarReencuadreMarco?.(objetoSeleccionado.panelId)}
                  className="h-6 px-1.5 rounded bg-[var(--mep-bg)] hover:bg-[var(--mep-accent)] text-[var(--mep-text)] hover:text-[var(--mep-accent-text)] border border-[var(--mep-border)] text-[10px] font-bold flex items-center gap-1 cursor-pointer transition-colors"
                  title="Arrastra la imagen directamente dentro del marco (o haz doble clic en el marco)"
                >
                  <Move className="w-3 h-3" />
                  <span className="hidden lg:inline">Encuadrar</span>
                </button>

                <button
                  type="button"
                  onClick={() =>
                    canvasRef.current?.ajustarImagenEnMarco?.(objetoSeleccionado.panelId, {
                      resetCover: true,
                    })
                  }
                  className="h-6 px-1.5 rounded bg-[var(--mep-bg)] hover:border-[var(--mep-accent)] border border-[var(--mep-border)] text-[10px] font-semibold text-[var(--mep-text)] flex items-center gap-1 cursor-pointer"
                  title="Centrar imagen en Cover"
                >
                  <Maximize2 className="w-3 h-3" />
                  <span>Cover</span>
                </button>

                <button
                  type="button"
                  onClick={() => canvasRef.current?.limpiarMarcoSeleccionado?.()}
                  className="h-6 px-1.5 rounded bg-[var(--mep-bg)] hover:bg-[var(--mep-accent)] text-[var(--mep-text)] hover:text-[var(--mep-accent-text)] border border-[var(--mep-border)] text-[10px] font-bold flex items-center gap-1 cursor-pointer transition-colors"
                  title="Quitar imagen del marco"
                >
                  <ImageOff className="w-3 h-3" />
                  <span className="hidden xl:inline">Quitar</span>
                </button>
              </div>
            )}
          </div>

          <BotonesComunes />
        </div>
      )}

      {/* ── IMAGEN LIBRE SELECCIONADA ── */}
      {kind === 'image' && (
        <div className="flex items-center justify-between w-full gap-2">
          <div className="flex items-center gap-2.5 flex-shrink-0">
            <span className="text-[10px] font-titulo font-black uppercase tracking-wider px-2 py-0.5 rounded bg-[var(--mep-bg)] text-[var(--mep-accent)] border border-[var(--mep-border)]">
              {objetoSeleccionado.isPanelImage ? 'Reencuadre' : 'Imagen'}
            </span>

            {objetoSeleccionado.isPanelImage ? (
              <span className="text-[11px] text-[var(--mep-accent)] font-titulo">
                Arrastra o escala la imagen dentro del marco · Haz clic fuera para fijar
              </span>
            ) : (
              <>
                <div className="flex items-center gap-1.5 text-[11px] text-[var(--mep-text-muted)]">
                  <span>Opacidad</span>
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
                    style={{ accentColor: 'var(--mep-accent)' }}
                    className="w-20 cursor-pointer"
                  />
                  <span className="font-mono text-[10px] text-[var(--mep-text)] w-8">
                    {Math.round((objetoSeleccionado.opacity ?? 1) * 100)}%
                  </span>
                </div>

                <button
                  type="button"
                  onClick={() => canvasRef.current?.actualizarObjetoActivo?.({ toggleFlipX: true })}
                  className="h-7 px-2 rounded-lg bg-[var(--mep-bg)] hover:border-[var(--mep-accent)] border border-[var(--mep-border)] text-[11px] font-semibold text-[var(--mep-text)] flex items-center gap-1 cursor-pointer"
                  title="Voltear Horizontal"
                >
                  <FlipHorizontal2 className="w-3.5 h-3.5" />
                  <span>H</span>
                </button>
                <button
                  type="button"
                  onClick={() => canvasRef.current?.actualizarObjetoActivo?.({ toggleFlipY: true })}
                  className="h-7 px-2 rounded-lg bg-[var(--mep-bg)] hover:border-[var(--mep-accent)] border border-[var(--mep-border)] text-[11px] font-semibold text-[var(--mep-text)] flex items-center gap-1 cursor-pointer"
                  title="Voltear Vertical"
                >
                  <FlipVertical2 className="w-3.5 h-3.5" />
                  <span>V</span>
                </button>

                <div className="flex items-center gap-1.5 text-[11px] text-[var(--mep-text-muted)] pl-1 border-l border-[var(--mep-border)]">
                  <span>Borde</span>
                  <input
                    type="range"
                    min={0}
                    max={12}
                    step={1}
                    value={objetoSeleccionado.strokeWidth ?? 0}
                    onChange={(e) =>
                      canvasRef.current?.actualizarObjetoActivo?.({
                        strokeWidth: Number(e.target.value),
                        stroke: objetoSeleccionado.stroke || '#000000',
                      })
                    }
                    style={{ accentColor: 'var(--mep-accent)' }}
                    className="w-16 cursor-pointer"
                  />
                  <span className="font-mono text-[10px] text-[var(--mep-text)] w-6">
                    {objetoSeleccionado.strokeWidth ?? 0}px
                  </span>
                </div>
              </>
            )}
          </div>

          {!objetoSeleccionado.isPanelImage && <BotonesComunes />}
        </div>
      )}

      {/* ── BOCADILLO / TEXTO / SFX SELECCIONADO ── */}
      {(kind === 'balloon' || kind === 'text' || kind === 'sfx') && (
        <div className="flex items-center justify-between w-full gap-2">
          <div className="flex items-center gap-1.5 flex-shrink-0">
            <span className="text-[10px] font-titulo font-black uppercase tracking-wider px-2 py-0.5 rounded bg-[var(--mep-bg)] text-[var(--mep-accent)] border border-[var(--mep-border)]">
              {kind === 'balloon' ? 'Bocadillo' : kind === 'sfx' ? 'SFX' : 'Texto'}
            </span>

            {/* Catálogo Agrupado de Tipografías */}
            <select
              value={objetoSeleccionado.fontFamily || 'Comic Neue'}
              onChange={(e) => {
                if (kind === 'balloon') {
                  canvasRef.current?.actualizarPropiedadBocadillo?.({ fontFamily: e.target.value })
                } else {
                  canvasRef.current?.setFontFamily?.(e.target.value)
                }
              }}
              className="h-7 px-2 min-w-[140px] max-w-[175px] rounded-lg border border-[var(--mep-border)] bg-[var(--mep-bg)] text-[var(--mep-text)] text-xs font-semibold cursor-pointer"
              title="Tipografía"
            >
              {FONT_GROUPS.map((grupo) => (
                <optgroup key={grupo.categoria} label={grupo.categoria}>
                  {grupo.fuentes.map((f) => (
                    <option key={f.id} value={f.id} style={{ fontFamily: f.css, backgroundColor: 'var(--mep-surface)', color: 'var(--mep-text)' }}>
                      {f.id}
                    </option>
                  ))}
                </optgroup>
              ))}
            </select>

            {/* Tamaño */}
            <input
              type="number"
              min={10}
              max={140}
              value={Math.round(objetoSeleccionado.fontSize || 20)}
              onChange={(e) => {
                const sz = Math.max(10, Math.min(140, parseInt(e.target.value, 10) || 18))
                if (kind === 'balloon') {
                  canvasRef.current?.actualizarPropiedadBocadillo?.({ fontSize: sz })
                } else {
                  canvasRef.current?.setFontSize?.(sz)
                }
              }}
              className="w-12 h-7 px-1 rounded-lg border border-[var(--mep-border)] bg-[var(--mep-bg)] text-[var(--mep-text)] font-mono text-xs text-center"
              title="Tamaño de fuente (px)"
            />

            {/* Botones rápidos estilo Canva: B, I, AA */}
            <div className="flex items-center gap-0.5 bg-[var(--mep-bg)] border border-[var(--mep-border)] rounded-lg p-0.5">
              <button
                type="button"
                onClick={() => canvasRef.current?.toggleNegrita?.()}
                className={`w-6 h-6 rounded flex items-center justify-center cursor-pointer transition-colors ${
                  objetoSeleccionado.isBold
                    ? 'bg-[var(--mep-accent)] text-[var(--mep-accent-text)]'
                    : 'text-[var(--mep-text-muted)] hover:text-[var(--mep-text)]'
                }`}
                title="Negrita (B)"
              >
                <Bold className="w-3 h-3" />
              </button>
              <button
                type="button"
                onClick={() => canvasRef.current?.toggleCursiva?.()}
                className={`w-6 h-6 rounded flex items-center justify-center cursor-pointer transition-colors ${
                  objetoSeleccionado.isItalic
                    ? 'bg-[var(--mep-accent)] text-[var(--mep-accent-text)]'
                    : 'text-[var(--mep-text-muted)] hover:text-[var(--mep-text)]'
                }`}
                title="Cursiva (I)"
              >
                <Italic className="w-3 h-3" />
              </button>
              <button
                type="button"
                onClick={() => canvasRef.current?.toggleMayusculas?.()}
                className={`w-6 h-6 rounded flex items-center justify-center cursor-pointer transition-colors ${
                  objetoSeleccionado.isUppercase
                    ? 'bg-[var(--mep-accent)] text-[var(--mep-accent-text)]'
                    : 'text-[var(--mep-text-muted)] hover:text-[var(--mep-text)]'
                }`}
                title="Mayúsculas / Minúsculas (AA)"
              >
                <CaseUpper className="w-3.5 h-3.5" />
              </button>
            </div>

            {/* Color texto */}
            <label className="flex items-center gap-0.5 text-[11px] font-bold text-[var(--mep-text-muted)] cursor-pointer" title="Color de texto">
              <span>A</span>
              <input
                type="color"
                value={objetoSeleccionado.textColor || '#111111'}
                onChange={(e) => {
                  if (kind === 'balloon') {
                    canvasRef.current?.actualizarPropiedadBocadillo?.({ textColor: e.target.value })
                  } else {
                    canvasRef.current?.setColor?.(e.target.value)
                  }
                }}
                className="w-5 h-5 rounded border border-[var(--mep-border)] cursor-pointer bg-transparent p-0"
              />
            </label>

            {/* Contorno / Stroke de texto (0-6px + color) */}
            <div className="flex items-center gap-1 pl-1 border-l border-[var(--mep-border)] text-[10px] text-[var(--mep-text-muted)]" title="Contorno del texto (0–6px)">
              <span>Trazo</span>
              <input
                type="range"
                min={0}
                max={6}
                step={0.5}
                value={objetoSeleccionado.textStrokeWidth ?? 0}
                onChange={(e) =>
                  canvasRef.current?.setTextStroke?.(
                    objetoSeleccionado.textStroke || '#000000',
                    Number(e.target.value)
                  )
                }
                style={{ accentColor: 'var(--mep-accent)' }}
                className="w-12 cursor-pointer"
              />
              <input
                type="color"
                value={objetoSeleccionado.textStroke || '#000000'}
                onChange={(e) =>
                  canvasRef.current?.setTextStroke?.(
                    e.target.value,
                    objetoSeleccionado.textStrokeWidth > 0 ? objetoSeleccionado.textStrokeWidth : 2
                  )
                }
                className="w-4 h-4 rounded border border-[var(--mep-border)] cursor-pointer bg-transparent p-0"
                title="Color del contorno del texto"
              />
            </div>

            {/* Interlineado */}
            <div className="flex items-center gap-1 pl-1 border-l border-[var(--mep-border)] text-[10px] text-[var(--mep-text-muted)]" title="Interlineado">
              <span>↕</span>
              <input
                type="range"
                min={0.85}
                max={2.0}
                step={0.05}
                value={objetoSeleccionado.lineHeight ?? 1.15}
                onChange={(e) => canvasRef.current?.setLineHeight?.(Number(e.target.value))}
                style={{ accentColor: 'var(--mep-accent)' }}
                className="w-12 cursor-pointer"
              />
            </div>

            {/* Relleno y borde de bocadillo */}
            {kind === 'balloon' && (
              <div className="flex items-center gap-1.5 pl-1 border-l border-[var(--mep-border)]">
                <label className="flex items-center gap-0.5 text-[10px] text-[var(--mep-text-muted)] cursor-pointer" title="Color de relleno del bocadillo">
                  <span>Fondo</span>
                  <input
                    type="color"
                    value={objetoSeleccionado.shapeFill || '#FFFFFF'}
                    onChange={(e) =>
                      canvasRef.current?.actualizarPropiedadBocadillo?.({ shapeFill: e.target.value })
                    }
                    className="w-4 h-4 rounded border border-[var(--mep-border)] cursor-pointer bg-transparent p-0"
                  />
                </label>
                <label className="flex items-center gap-0.5 text-[10px] text-[var(--mep-text-muted)] cursor-pointer" title="Color de borde del bocadillo">
                  <span>Borde</span>
                  <input
                    type="color"
                    value={objetoSeleccionado.shapeStroke || '#111111'}
                    onChange={(e) =>
                      canvasRef.current?.actualizarPropiedadBocadillo?.({ shapeStroke: e.target.value })
                    }
                    className="w-4 h-4 rounded border border-[var(--mep-border)] cursor-pointer bg-transparent p-0"
                  />
                </label>
              </div>
            )}

            {/* Alineación */}
            <div className="flex items-center bg-[var(--mep-bg)] border border-[var(--mep-border)] rounded-lg p-0.5">
              {[
                { id: 'left', icon: AlignLeft },
                { id: 'center', icon: AlignCenter },
                { id: 'right', icon: AlignRight },
              ].map(({ id, icon: Icon }) => (
                <button
                  key={id}
                  type="button"
                  onClick={() => {
                    if (kind === 'balloon') {
                      canvasRef.current?.actualizarPropiedadBocadillo?.({ textAlign: id })
                    } else {
                      canvasRef.current?.setAlineacion?.(id)
                    }
                  }}
                  className={`w-6 h-6 rounded flex items-center justify-center cursor-pointer ${
                    objetoSeleccionado.textAlign === id
                      ? 'bg-[var(--mep-accent)] text-[var(--mep-accent-text)]'
                      : 'text-[var(--mep-text-muted)] hover:text-[var(--mep-text)]'
                  }`}
                  title={`Alinear ${id}`}
                >
                  <Icon className="w-3 h-3" />
                </button>
              ))}
            </div>

            {/* Flip Cola X/Y (sin invertir el texto) */}
            {kind === 'balloon' && (
              <div className="flex items-center gap-1 pl-1 border-l border-[var(--mep-border)]">
                <button
                  type="button"
                  onClick={() => canvasRef.current?.actualizarPropiedadBocadillo?.({ toggleFlipX: true })}
                  className="h-7 px-1.5 rounded-lg bg-[var(--mep-bg)] hover:bg-[var(--mep-accent)] hover:text-[var(--mep-accent-text)] border border-[var(--mep-border)] text-[10px] font-bold flex items-center gap-1 cursor-pointer"
                  title="Voltear cola horizontalmente (sin invertir texto)"
                >
                  <FlipHorizontal2 className="w-3 h-3" />
                  <span>X</span>
                </button>
                <button
                  type="button"
                  onClick={() => canvasRef.current?.actualizarPropiedadBocadillo?.({ toggleFlipY: true })}
                  className="h-7 px-1.5 rounded-lg bg-[var(--mep-bg)] hover:bg-[var(--mep-accent)] hover:text-[var(--mep-accent-text)] border border-[var(--mep-border)] text-[10px] font-bold flex items-center gap-1 cursor-pointer"
                  title="Voltear cola verticalmente (sin invertir texto)"
                >
                  <FlipVertical2 className="w-3 h-3" />
                  <span>Y</span>
                </button>
              </div>
            )}
          </div>

          <BotonesComunes />
        </div>
      )}

      {/* ── OVERLAY FX SELECCIONADO ── */}
      {kind === 'fx' && (
        <div className="flex items-center justify-between w-full gap-2">
          <div className="flex items-center gap-2.5">
            <span className="text-[10px] font-titulo font-black uppercase tracking-wider px-2 py-0.5 rounded bg-[var(--mep-bg)] text-[var(--mep-accent)] border border-[var(--mep-border)]">
              Efecto FX
            </span>
            <div className="flex items-center gap-1.5 text-[11px] text-[var(--mep-text-muted)]">
              <span>Opacidad</span>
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
                style={{ accentColor: 'var(--mep-accent)' }}
                className="w-24 cursor-pointer"
              />
              <span className="font-mono text-[10px] text-[var(--mep-text)] w-8">
                {Math.round((objetoSeleccionado.opacity ?? 1) * 100)}%
              </span>
            </div>
          </div>

          <BotonesComunes />
        </div>
      )}
    </div>
  )
}
