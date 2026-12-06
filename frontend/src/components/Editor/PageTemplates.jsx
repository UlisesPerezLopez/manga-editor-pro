// PageTemplates.jsx
// Formatos de página profesionales, plantillas de retícula adaptativas y biblioteca vectorial de bocadillos.

import { useTranslation } from 'react-i18next'

export const FORMATOS_PAGINA = [
  { id: 'a4_eu',        label: 'A4 Europeo / BD',       width: 794,  height: 1123, desc: '794 × 1123 px' },
  { id: 'manga_b5',     label: 'Manga Tankōbon B5',     width: 728,  height: 1030, desc: '728 × 1030 px' },
  { id: 'comic_us',     label: 'Comic Book Americano',  width: 680,  height: 1040, desc: '680 × 1040 px' },
  { id: 'webtoon',      label: 'Webtoon Vertical',      width: 800,  height: 2000, desc: '800 × 2000 px' },
  { id: 'cuadrado',     label: 'Cuadrado / Social',     width: 1080, height: 1080, desc: '1080 × 1080 px' },
  { id: 'personalizado', label: 'Personalizado',        width: 794,  height: 1123, desc: 'Ancho × Alto px' },
]

// Dimensiones por defecto del canvas (A4 Europeo / BD)
const CANVAS_W = 794
const CANVAS_H = 1123
const MARGEN = 24

export const CANVAS_DIMENSIONES = { width: CANVAS_W, height: CANVAS_H, formatId: 'a4_eu' }

// 7 tipos vectoriales nativos de bocadillos (Fabric Path + IText editable con doble clic)
export const VECTOR_BALLOONS = [
  {
    id: 'dialogo',
    nombre: 'Diálogo Ovalado',
    categoria: 'speech',
    descripcion: 'Óvalo blanco con borde negro y cola clásica',
    defaultText: '¡Habla aquí!',
    fill: '#FFFFFF',
    stroke: '#111111',
    strokeWidth: 3,
    strokeDashArray: null,
    textColor: '#111111',
    fontFamily: 'Comic Neue',
    fontSize: 20,
    path: 'M 25,65 C 25,22 72,8 130,8 C 188,8 235,22 235,65 C 235,108 188,122 130,122 C 110,122 92,120 78,116 L 42,148 L 62,108 C 38,98 25,84 25,65 Z',
    viewBox: '0 0 260 160',
  },
  {
    id: 'dialogo_manga',
    nombre: 'Diálogo Manga',
    categoria: 'speech',
    descripcion: 'Rectángulo redondeado estilo manga con cola fina',
    defaultText: 'Esto acaba de empezar...',
    fill: '#FFFFFF',
    stroke: '#111111',
    strokeWidth: 3,
    strokeDashArray: null,
    textColor: '#111111',
    fontFamily: 'Comic Neue',
    fontSize: 19,
    path: 'M 42,12 L 218,12 Q 244,12 244,38 L 244,92 Q 244,118 218,118 L 106,118 L 62,150 L 82,118 L 42,118 Q 16,118 16,92 L 16,38 Q 16,12 42,12 Z',
    viewBox: '0 0 260 160',
  },
  {
    id: 'pensamiento',
    nombre: 'Pensamiento',
    categoria: 'thought',
    descripcion: 'Nube suave con burbujas de pensamiento',
    defaultText: 'Hmm... ¿y si...?',
    fill: '#FFFFFF',
    stroke: '#111111',
    strokeWidth: 3,
    strokeDashArray: null,
    textColor: '#111111',
    fontFamily: 'Comic Neue',
    fontSize: 19,
    path: 'M 58,98 C 30,98 18,80 24,62 C 16,42 36,20 62,24 C 76,8 112,6 130,20 C 150,6 186,10 198,28 C 224,24 244,44 236,66 C 244,86 226,104 198,100 C 184,116 150,118 130,108 C 110,120 74,116 58,98 Z M 64,126 A 9,9 0 1,0 64.1,126 Z M 44,144 A 5.5,5.5 0 1,0 44.1,144 Z',
    viewBox: '0 0 260 160',
  },
  {
    id: 'grito',
    nombre: 'Grito / Acción',
    categoria: 'scream',
    descripcion: 'Estrellado dinámico con picos de impacto',
    defaultText: '¡NO PUEDE SER!',
    fill: '#FFFFFF',
    stroke: '#111111',
    strokeWidth: 3.5,
    strokeDashArray: null,
    textColor: '#111111',
    fontFamily: 'Bangers',
    fontSize: 25,
    path: 'M 130,6 L 148,34 L 184,12 L 182,44 L 228,26 L 208,60 L 252,66 L 214,88 L 246,118 L 198,112 L 202,146 L 160,122 L 136,154 L 116,122 L 72,148 L 80,114 L 28,124 L 56,92 L 10,72 L 54,60 L 30,26 L 78,42 L 82,10 L 114,34 Z',
    viewBox: '0 0 260 160',
  },
  {
    id: 'susurro',
    nombre: 'Susurro',
    categoria: 'whisper',
    descripcion: 'Óvalo con trazo discontinuo para voz baja',
    defaultText: 'psst... escucha...',
    fill: '#FFFFFF',
    stroke: '#334155',
    strokeWidth: 2.5,
    strokeDashArray: [8, 6],
    textColor: '#334155',
    fontFamily: 'Comic Neue',
    fontSize: 17,
    path: 'M 25,65 C 25,22 72,8 130,8 C 188,8 235,22 235,65 C 235,108 188,122 130,122 C 110,122 92,120 78,116 L 44,144 L 62,108 C 38,98 25,84 25,65 Z',
    viewBox: '0 0 260 160',
  },
  {
    id: 'narracion',
    nombre: 'Cartela de Narración',
    categoria: 'caption',
    descripcion: 'Rectángulo crema/amarillo para voz en off',
    defaultText: 'Mientras tanto, en el puerto...',
    fill: '#FEF3C7',
    stroke: '#111111',
    strokeWidth: 3,
    strokeDashArray: null,
    textColor: '#111111',
    fontFamily: 'Georgia',
    fontSize: 18,
    path: 'M 14,18 L 246,18 L 246,136 L 14,136 Z',
    viewBox: '0 0 260 160',
  },
  {
    id: 'electronico',
    nombre: 'Electrónico / Radio',
    categoria: 'speech',
    descripcion: 'Rectángulo biselado con cola eléctrica',
    defaultText: 'BZZT... ¡CAMBIO Y CORTO!',
    fill: '#ECFEFF',
    stroke: '#0F172A',
    strokeWidth: 3,
    strokeDashArray: null,
    textColor: '#0F172A',
    fontFamily: 'Oswald',
    fontSize: 19,
    path: 'M 32,14 L 228,14 L 246,32 L 246,98 L 228,116 L 106,116 L 84,132 L 94,136 L 56,154 L 74,128 L 62,124 L 74,116 L 32,116 L 14,98 L 14,32 Z',
    viewBox: '0 0 260 160',
  },
]

export const PLANTILLAS = {
  blank: {
    id: 'blank',
    nombre: 'En blanco',
    emoji: '⬜',
    descripcion: 'Canvas vacío para diseño libre',
    generarVinetas: () => [],
  },

  splash: {
    id: 'splash',
    nombre: 'Splash Page',
    emoji: '🖼️',
    descripcion: 'Una sola viñeta a página completa',
    generarVinetas: (w = CANVAS_W, h = CANVAS_H) => [{
      left: MARGEN,
      top: MARGEN,
      width: w - MARGEN * 2,
      height: h - MARGEN * 2,
    }],
  },

  dos_filas: {
    id: 'dos_filas',
    nombre: '2 Filas iguales',
    emoji: '▬▬',
    descripcion: 'Dos viñetas horizontales',
    generarVinetas: (w = CANVAS_W, h = CANVAS_H) => {
      const alto = (h - MARGEN * 3) / 2
      return [
        { left: MARGEN, top: MARGEN, width: w - MARGEN * 2, height: alto },
        { left: MARGEN, top: MARGEN * 2 + alto, width: w - MARGEN * 2, height: alto },
      ]
    },
  },

  tres_filas: {
    id: 'tres_filas',
    nombre: '3 Filas iguales',
    emoji: '▬▬▬',
    descripcion: 'Tres viñetas horizontales',
    generarVinetas: (w = CANVAS_W, h = CANVAS_H) => {
      const alto = (h - MARGEN * 4) / 3
      return [
        { left: MARGEN, top: MARGEN, width: w - MARGEN * 2, height: alto },
        { left: MARGEN, top: MARGEN * 2 + alto, width: w - MARGEN * 2, height: alto },
        { left: MARGEN, top: MARGEN * 3 + alto * 2, width: w - MARGEN * 2, height: alto },
      ]
    },
  },

  cuatro_panel: {
    id: 'cuatro_panel',
    nombre: '4 Panel (2×2)',
    emoji: '⊞',
    descripcion: 'Cuatro viñetas en cuadrícula',
    generarVinetas: (w = CANVAS_W, h = CANVAS_H) => {
      const ancho = (w - MARGEN * 3) / 2
      const alto = (h - MARGEN * 3) / 2
      return [
        { left: MARGEN, top: MARGEN, width: ancho, height: alto },
        { left: MARGEN * 2 + ancho, top: MARGEN, width: ancho, height: alto },
        { left: MARGEN, top: MARGEN * 2 + alto, width: ancho, height: alto },
        { left: MARGEN * 2 + ancho, top: MARGEN * 2 + alto, width: ancho, height: alto },
      ]
    },
  },

  accion_dinamica: {
    id: 'accion_dinamica',
    nombre: 'Acción dinámica',
    emoji: '⚡',
    descripcion: 'Una viñeta grande arriba y dos pequeñas abajo',
    generarVinetas: (w = CANVAS_W, h = CANVAS_H) => {
      const hGrande = (h - MARGEN * 3) * 0.6
      const hPequena = (h - MARGEN * 3) * 0.4
      const wMitad = (w - MARGEN * 3) / 2
      return [
        { left: MARGEN, top: MARGEN, width: w - MARGEN * 2, height: hGrande },
        { left: MARGEN, top: MARGEN * 2 + hGrande, width: wMitad, height: hPequena },
        { left: MARGEN * 2 + wMitad, top: MARGEN * 2 + hGrande, width: wMitad, height: hPequena },
      ]
    },
  },

  dialogo: {
    id: 'dialogo',
    nombre: 'Diálogo',
    emoji: '💬',
    descripcion: 'Tres viñetas para escenas de conversación',
    generarVinetas: (w = CANVAS_W, h = CANVAS_H) => {
      const h1 = (h - MARGEN * 4) * 0.45
      const wMitad = (w - MARGEN * 3) / 2
      const h2 = (h - MARGEN * 4) * 0.55
      return [
        { left: MARGEN, top: MARGEN, width: wMitad, height: h1 },
        { left: MARGEN * 2 + wMitad, top: MARGEN, width: wMitad, height: h1 },
        { left: MARGEN, top: MARGEN * 2 + h1, width: w - MARGEN * 2, height: h2 },
      ]
    },
  },
}

export const VECTOR_FRAME_SHAPES = [
  {
    id: 'rectangulo',
    nombre: 'Rectángulo',
    descripcion: 'Clásico de viñeta',
    svgType: 'rect',
    svgProps: { x: 8, y: 12, width: 84, height: 56, rx: 0 },
  },
  {
    id: 'redondeado',
    nombre: 'Redondeado',
    descripcion: 'Esquinas suaves (24px)',
    svgType: 'rect',
    svgProps: { x: 8, y: 12, width: 84, height: 56, rx: 14 },
  },
  {
    id: 'paralelogramo',
    nombre: 'Paralelogramo',
    descripcion: 'Acción inclinada manga',
    svgType: 'polygon',
    svgProps: { points: '22,12 94,12 78,68 6,68' },
  },
  {
    id: 'trapecio',
    nombre: 'Trapecio',
    descripcion: 'Corte diagonal dinámico',
    svgType: 'polygon',
    svgProps: { points: '8,12 92,12 92,50 8,68' },
  },
  {
    id: 'triangulo',
    nombre: 'Triángulo',
    descripcion: 'Esquina / corte angular',
    svgType: 'polygon',
    svgProps: { points: '10,12 92,12 10,68' },
  },
  {
    id: 'circulo',
    nombre: 'Círculo',
    descripcion: 'Retrato / foco',
    svgType: 'circle',
    svgProps: { cx: 50, cy: 40, r: 28 },
  },
  {
    id: 'ovalo',
    nombre: 'Óvalo / Píldora',
    descripcion: 'Viñeta panorámica curva',
    svgType: 'ellipse',
    svgProps: { cx: 50, cy: 40, rx: 42, ry: 26 },
  },
  {
    id: 'rasgado',
    nombre: 'Borde Rasgado',
    descripcion: 'Papel orgánico / flashback',
    svgType: 'polygon',
    svgProps: { points: '8,15 22,10 38,16 54,10 72,15 92,11 90,28 94,44 89,64 74,69 58,64 42,70 25,65 10,69 6,48 11,32' },
  },
  {
    id: 'tira_3',
    nombre: 'Tira 3 Paneles',
    descripcion: '3 marcos alineados',
    svgType: 'tira_3',
  },
]

export default function PageTemplates({ onSeleccionar, plantillaActual }) {
  const { t } = useTranslation()

  return (
    <div className="grid grid-cols-2 gap-2 p-3">
      {Object.values(PLANTILLAS).map((p) => (
        <button
          key={p.id}
          onClick={() => onSeleccionar(p.id)}
          className={`p-3 rounded-xl border text-left transition-all duration-200
                      ${
                        plantillaActual === p.id
                          ? 'bg-rdc-accent/20 border-rdc-accent text-rdc-text'
                          : 'bg-rdc-card border-rdc-border text-rdc-muted hover:border-rdc-accent/50 hover:text-rdc-text'
                      }`}
        >
          <span className="text-lg block mb-1">{p.emoji}</span>
          <p className="font-titulo text-xs font-medium leading-tight">
            {t(`editor.templates.${p.id}`) || p.nombre}
          </p>
        </button>
      ))}
    </div>
  )
}
