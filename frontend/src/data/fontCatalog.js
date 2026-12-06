// fontCatalog.js
// Catálogo agrupado de tipografías de cómic, Art Nouveau, fantasía/gótico y editorial
// compartido por ContextualTopBar (Editor de Páginas) y PortadaStudio (Portadas).

export const FONT_GROUPS = [
  {
    categoria: 'Cómic',
    fuentes: [
      { id: 'Comic Neue', label: 'Comic Neue — Cómic limpio', css: '"Comic Neue", cursive, sans-serif', weight: 700, uppercase: false, tracking: 0.02 },
      { id: 'Patrick Hand', label: 'Patrick Hand — Rotulación manual', css: '"Patrick Hand", cursive, sans-serif', weight: 400, uppercase: false, tracking: 0.02 },
      { id: 'Architects Daughter', label: 'Architects Daughter — Trazo cómic', css: '"Architects Daughter", cursive, sans-serif', weight: 400, uppercase: false, tracking: 0.03 },
      { id: 'Kalam', label: 'Kalam — Caligrafía expresiva', css: '"Kalam", cursive, sans-serif', weight: 700, uppercase: false, tracking: 0.02 },
      { id: 'Bangers', label: 'Bangers — Impacto SFX / Acción', css: '"Bangers", Impact, cursive', weight: 400, uppercase: true, tracking: 0.06 },
      { id: 'Permanent Marker', label: 'Permanent Marker — Rotulador grueso', css: '"Permanent Marker", cursive', weight: 400, uppercase: true, tracking: 0.04 },
    ],
  },
  {
    categoria: 'Títulos y Fantasía',
    fuentes: [
      { id: 'Cinzel Decorative', label: 'Cinzel Decorative — Art Nouveau / Épica', css: '"Cinzel Decorative", Georgia, serif', weight: 700, uppercase: true, tracking: 0.06 },
      { id: 'Cinzel', label: 'Cinzel — Serif épica clásica', css: '"Cinzel", Georgia, serif', weight: 800, uppercase: true, tracking: 0.08 },
      { id: 'Uncial Antiqua', label: 'Uncial Antiqua — Fantasía medieval', css: '"Uncial Antiqua", Georgia, serif', weight: 400, uppercase: false, tracking: 0.04 },
      { id: 'Almendra Display', label: 'Almendra Display — Gótica ornamental', css: '"Almendra Display", Georgia, serif', weight: 400, uppercase: false, tracking: 0.05 },
      { id: 'IM Fell English SC', label: 'IM Fell English SC — Grabado histórico', css: '"IM Fell English SC", Georgia, serif', weight: 400, uppercase: false, tracking: 0.05 },
      { id: 'Pirata One', label: 'Pirata One — Blackletter / Aventura', css: '"Pirata One", Georgia, serif', weight: 400, uppercase: false, tracking: 0.05 },
      { id: 'Playfair Display', label: 'Playfair Display — Dramática editorial', css: '"Playfair Display", Georgia, serif', weight: 800, uppercase: false, tracking: 0.03 },
      { id: 'Bebas Neue', label: 'Bebas Neue — Titular condensado', css: '"Bebas Neue", Impact, sans-serif', weight: 700, uppercase: true, tracking: 0.09 },
      { id: 'Oswald', label: 'Oswald — Póster moderno', css: '"Oswald", Impact, sans-serif', weight: 700, uppercase: true, tracking: 0.06 },
      { id: 'Creepster', label: 'Creepster — Terror / Pulpa', css: '"Creepster", cursive', weight: 400, uppercase: true, tracking: 0.05 },
    ],
  },
  {
    categoria: 'Editorial',
    fuentes: [
      { id: 'Georgia', label: 'Georgia — Clásica editorial', css: 'Georgia, "Times New Roman", serif', weight: 700, uppercase: false, tracking: 0.03 },
      { id: 'Inter', label: 'Inter — Moderna limpia', css: '"Inter", system-ui, sans-serif', weight: 800, uppercase: true, tracking: 0.06 },
    ],
  },
]

export const ALL_FONTS = FONT_GROUPS.flatMap((g) => g.fuentes)
