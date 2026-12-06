// Modal.jsx
// Componente de modal reutilizable con overlay difuminado y soporte de tema artístico.

import { useEffect } from 'react'

export default function Modal({ abierto, onCerrar, titulo, children, ancho = "max-w-2xl" }) {
  // Cerrar con Escape
  useEffect(() => {
    const handleEsc = (e) => { if (e.key === 'Escape') onCerrar() }
    if (abierto) document.addEventListener('keydown', handleEsc)
    return () => document.removeEventListener('keydown', handleEsc)
  }, [abierto, onCerrar])

  if (!abierto) return null

  return (
    <div
      className="fixed inset-0 z-[9999] flex items-center justify-center p-4 bg-black/60 backdrop-blur-xs overflow-y-auto animate-in fade-in duration-200"
      onClick={onCerrar}
    >
      <div
        className={`relative w-full ${ancho} bg-[var(--mep-surface)] text-[var(--mep-text)] border border-[var(--mep-border)]
                    rounded-2xl shadow-2xl max-h-[90vh] flex flex-col transition-colors duration-300 overflow-hidden animate-in zoom-in-95 duration-200`}
        onClick={(e) => e.stopPropagation()}
      >
        {/* Header del modal */}
        <div className="flex items-center justify-between p-5 border-b border-[var(--mep-border)] transition-colors duration-300 flex-shrink-0">
          <h3 className="font-titulo text-lg text-[var(--mep-text)] font-semibold">{titulo}</h3>
          <button
            onClick={onCerrar}
            className="text-[var(--mep-text-muted)] hover:text-[var(--mep-text)] transition-colors text-lg
                       w-8 h-8 flex items-center justify-center rounded-xl
                       hover:bg-[var(--mep-bg)] cursor-pointer"
          >
            ✕
          </button>
        </div>
        {/* Contenido scrollable */}
        <div className="p-6 overflow-y-auto flex-1">{children}</div>
      </div>
    </div>
  )
}