// TextTitlesPanel.jsx
// Pestaña "Texto y Títulos" estilo Canva con 3 botones de inserción rápida:
// + Título de Capítulo, + Cartela Narrativa y + Texto Libre.

import React from 'react'
import { Type, Heading1, SquareStack, AlignLeft } from 'lucide-react'

export default function TextTitlesPanel({ canvasRef }) {
  return (
    <div className="flex flex-col h-full bg-[var(--mep-surface)] text-[var(--mep-text)]">
      <div className="p-3 border-b border-[var(--mep-border)] space-y-1 flex-shrink-0">
        <div className="flex items-center gap-2">
          <Type className="w-4 h-4 text-[var(--mep-accent)]" />
          <h3 className="font-titulo text-xs font-black uppercase tracking-wider">
            Texto y Títulos
          </h3>
        </div>
        <p className="text-[11px] text-[var(--mep-text-muted)] leading-tight">
          Inserta texto editorial en un clic y haz doble clic en el lienzo para editarlo.
        </p>
      </div>

      <div className="flex-1 overflow-y-auto p-3 space-y-3">
        {/* 1. + Título de Capítulo */}
        <button
          type="button"
          onClick={() => canvasRef?.current?.insertarTextoRapido?.('titulo_capitulo')}
          className="w-full text-left p-4 rounded-xl border border-[var(--mep-border)] bg-[var(--mep-bg)] hover:border-[var(--mep-accent)] transition-all cursor-pointer group space-y-1.5"
        >
          <div className="flex items-center justify-between">
            <span className="inline-flex items-center gap-1.5 text-[11px] font-bold text-[var(--mep-accent)]">
              <Heading1 className="w-4 h-4" />
              <span>+ Título de Capítulo</span>
            </span>
            <span className="text-[10px] font-mono text-[var(--mep-text-muted)]">Cinzel · Contorno</span>
          </div>
          <p
            className="text-xl font-black tracking-wide text-[var(--mep-text)] group-hover:text-[var(--mep-accent)] transition-colors"
            style={{ fontFamily: '"Cinzel", Georgia, serif' }}
          >
            CAPÍTULO I
          </p>
          <p className="text-[10px] text-[var(--mep-text-muted)]">
            Titular grande con trazo grueso y sombra editorial para cabeceras de página.
          </p>
        </button>

        {/* 2. + Cartela Narrativa */}
        <button
          type="button"
          onClick={() => canvasRef?.current?.insertarTextoRapido?.('cartela_narrativa')}
          className="w-full text-left p-4 rounded-xl border border-[var(--mep-border)] bg-[var(--mep-bg)] hover:border-[var(--mep-accent)] transition-all cursor-pointer group space-y-2"
        >
          <div className="flex items-center justify-between">
            <span className="inline-flex items-center gap-1.5 text-[11px] font-bold text-[var(--mep-accent)]">
              <SquareStack className="w-4 h-4" />
              <span>+ Cartela Narrativa</span>
            </span>
            <span className="text-[10px] font-mono text-[var(--mep-text-muted)]">Caja limpia</span>
          </div>
          <div className="px-3 py-2 rounded border-2 border-slate-900 bg-[#FEF3C7] text-[#0F172A] text-xs font-serif font-semibold">
            «Aquella noche cambió el destino del puerto...»
          </div>
          <p className="text-[10px] text-[var(--mep-text-muted)]">
            Caja de voz en off / narrador con relleno crema y texto editable.
          </p>
        </button>

        {/* 3. + Texto Libre */}
        <button
          type="button"
          onClick={() => canvasRef?.current?.insertarTextoRapido?.('texto_libre')}
          className="w-full text-left p-4 rounded-xl border border-[var(--mep-border)] bg-[var(--mep-bg)] hover:border-[var(--mep-accent)] transition-all cursor-pointer group space-y-1.5"
        >
          <div className="flex items-center justify-between">
            <span className="inline-flex items-center gap-1.5 text-[11px] font-bold text-[var(--mep-accent)]">
              <AlignLeft className="w-4 h-4" />
              <span>+ Texto Libre</span>
            </span>
            <span className="text-[10px] font-mono text-[var(--mep-text-muted)]">IText editable</span>
          </div>
          <p className="text-sm font-medium text-[var(--mep-text)]" style={{ fontFamily: '"Comic Neue", sans-serif' }}>
            Añade un subtítulo, nota o diálogo libre...
          </p>
          <p className="text-[10px] text-[var(--mep-text-muted)]">
            Sin marco ni relleno; personaliza fuente, color y alineación en la barra superior.
          </p>
        </button>
      </div>
    </div>
  )
}
