# services/ai_orchestrator.py
# Orquestador de destilación visual Local-First (Ollama qwen3:14b -> gemma3:12b) y telemetría IA para MEP.
# Destila la Sinopsis General y los personajes canónicos en una escena visual cohesiva 100% en inglés,
# sin mezclas de español, sin títulos, sin texto y con los tokens de la Firma Visual calibrada.

import os
import re
import time
import logging
from typing import Tuple, Dict, Any, Optional
from fastapi import HTTPException, status

logger = logging.getLogger("mep.ai_orchestrator")

PROHIBITED_WORDS = [
    r"\bcover text\b",
    r"\btitle text space\b",
    r"\btitle text\b",
    r"\btitle space\b",
    r"\bbook title\b",
    r"\bcomic title\b",
    r"\btitle\b",
    r"\btypography\b",
    r"\bspeech bubbles?\b",
    r"\btext space\b",
    r"\bwatermark\b",
    r"\bportada de impacto para c[oó]mic:?\b",
    r"\bportada de impacto:?\b",
    r"\bportada de c[oó]mic:?\b",
    r"\bportada:?\b",
    r"\bhistoria [eé]pica de:?\b",
    r"\bcomic cover art\b",
]

EDITORIAL_COVER_DIRECTIVE = (
    "illustrated graphic novel cover art, wide environmental composition, "
    "dramatic composition, clean upper third for title"
)
COVER_NEGATIVE_GUARDRAILS = (
    "giant foreground face, giant floating head, disembodied head, disembodied head in sky, "
    "floating head, close-up bust blocking background, "
    "close-up face, single character headshot, portrait, "
    "static standing portrait, mugshot, passport photo, frontal headshot looking at camera, "
    "plain studio backdrop, montage, collage, double exposure, split panel, horizontal split, split screen, two panels, "
    "camera, holding camera, photographer, tripod, "
    "romantic embrace, close-up portrait, "
    "comic book title, header text, masthead, magazine logo, giant lettering, banner text, embedded title, "
    "text, letters, typography, watermark, speech bubbles"
)
COVER_SYSTEM_PROMPT_BASE = (
    "You are an expert SDXL / ComfyUI graphic novel cover prompt engineer. "
    "Convert the provided story synopsis into an ULTRA-COMPACT, LITERAL, CONCRETE comma-separated visual prompt in 100% pure English "
    "(MAXIMUM 45 to 55 words total to stay inside SDXL CLIP's primary 75-token window; NEVER write a novelistic paragraph). "
    "MANDATORY EXACT COMPACT ORDER (CRITICAL FOR SDXL ACTION PRIORITY & ANTI-ATTRIBUTE-BLEEDING):\n"
    "1. CENTRAL DRAMATIC ACTION WITH SUBJECTS (20 to 28 words): Start IMMEDIATELY with the central dramatic action involving "
    "STRICTLY 1 or 2 focal characters MAXIMUM (<main_protagonist_visual>, max 5 distinctive visual words; optional <antagonist_visual>, "
    "max 5 distinctive visual words; NEVER 3+ characters). "
    "FORBIDDEN TO PASTE FULL VISUAL DNA PARAGRAPHS of 2 characters: synthesize ONLY 2 to 3 iconic traits per character "
    "(species/age, 1 dominant visual trait or hair color, and 1 primary outfit) to avoid SDXL attribute bleeding. "
    "STRICTLY FORBIDDEN: NEVER generate a giant foreground face, close-up bust, static standing portrait, headshot, or mugshot.\n"
    "2. CONCRETE SETTING (4 to 6 words): Follow with <story_setting> in 4 to 6 concrete visual words drawn strictly from the synopsis.\n"
    "3. COHERENT LIGHTING & UPPER THIRD (3 to 8 words): Close with coherent lighting in 3 words and an uncluttered atmospheric upper third "
    "(dark vaulted ceiling/mist ONLY for indoor or underground scenes, open sky ONLY for outdoor scenes; NEVER mix daylight/sunlit with dark misty sky or night sky). "
    "Use ONLY positive visual phrasing (NEVER write negative clauses like 'without open sky' or 'no sky' in the prompt, and NEVER write the words 'title' or 'for title').\n"
    "STRICT FIDELITY RULES:\n"
    "- SINGLE COHERENT SETTING: Choose ONE single coherent location (either an outdoor deck/sea/park/landscape OR an indoor hallway/cavern/ruins — STRICTLY FORBIDDEN to mix outdoor decks/skies with indoor corridors/depths in the same prompt).\n"
    "- FAITHFUL TRANSLATION (NO FALSE FRIENDS): Translate Spanish idiomatic words by their true visual meaning (e.g., 'trifulca' = 'chaotic brawl', NEVER 'truffle'; 'bodega' = 'wooden ship hold').\n"
    "- DO NOT LITERALLY TRANSLATE INVENTED PROPER NAMES: Keep invented project/ship/character/place names untranslated or describe their visual object cleanly (e.g., NEVER turn 'Alemanix' into 'German ship', and NEVER produce Spanglish hybrids like 'Oceanic Galés').\n"
    "- Use ONLY elements, characters, props, and environments explicitly present in the current project's synopsis and cast; STRICTLY FORBIDDEN to invent archetypes, creatures, magic, weapons, or settings foreign to the active genre.\n"
    "- Output ONLY comma-separated literal visual phrases in 100% pure English (45 to 55 words max). ZERO Spanish or Spanglish: translate every narrative concept and epithet into concrete visual English.\n"
    "{regla_metaforas}"
    "- NEVER include Spanish words, book names, quoted words, logos, letters, typography, or speech bubbles.\n"
    "- NEVER use the words 'title', 'text', 'cover text', 'comic cover', 'comic style', 'comic page', 'caption', or 'watermark'.\n"
    "- No preamble, no numbering, no labels, no markdown, no poetic prose."
)

MANDATORY_SUFFIX = ", purely visual illustration, high detail"

SDXL_LITERAL_METAPHORS = [
    r"\bchaotic embrace\b",
    r"\bembracing\b",
    r"\bembraced\b",
    r"\bembrace\b",
    r"\bkissing\b",
    r"\bkissed\b",
    r"\bkiss\b",
    r"\bdancing\b",
    r"\bdanced\b",
    r"\bdance\b",
    r"\bcaressing\b",
    r"\bcaressed\b",
    r"\bcaress\b",
    r"\bhugging\b",
    r"\bhugged\b",
    r"\bhug\b",
]


def _purgar_metaforas_sdxl(texto: str, genero: str = "") -> str:
    """Elimina metáforas literarias que SDXL interpreta literalmente (embrace, kiss, dance, caress, hug) salvo en Romance."""
    if not texto:
        return ""
    if "roman" in (genero or "").lower():
        return texto
    res = texto
    for pat in SDXL_LITERAL_METAPHORS:
        res = re.sub(pat, "", res, flags=re.IGNORECASE)
    res = re.sub(r"\s*,\s*,+", ", ", res)
    res = re.sub(r"\s+", " ", res)
    return res.strip().strip(",").strip()


def _sanitizar_preposiciones_colgantes(texto: str) -> str:
    """
    Elimina preposiciones o artículos huérfanos que quedan colgando antes de comas, puntos
    o al final del prompt tras purgar palabras prohibidas o truncar (ej. 'for ,', 'of ,', 'with ,').
    """
    if not texto:
        return ""
    res = texto
    patron_colgante = re.compile(
        r"\b(?:for|of|with|in|on|at|to|from|by|into|onto|upon|about|as|the|a|an|and|or)\s*(?=[,.;:]|$)",
        flags=re.IGNORECASE,
    )
    for _ in range(4):
        nuevo = patron_colgante.sub("", res)
        nuevo = re.sub(r"\s+([,.;:])", r"\1", nuevo)
        nuevo = re.sub(r"([,;:])\s*[,;:]+", r"\1", nuevo)
        nuevo = re.sub(r"\s{2,}", " ", nuevo).strip().strip(",;:").strip()
        if nuevo == res:
            break
        res = nuevo
    return res


def _limitar_palabras_visuales(texto: str, max_palabras: int = 65) -> str:
    """Mantiene el prompt visual dentro de un presupuesto compacto (~55-65 palabras) para no saturar CLIP SDXL."""
    palabras = (texto or "").split()
    if len(palabras) <= max_palabras:
        return _sanitizar_preposiciones_colgantes(texto.strip().rstrip(",."))
    recorte = " ".join(palabras[:max_palabras])
    # Intentar cerrar en la última coma para preservar frase visual completa
    if "," in recorte and recorte.rfind(",") > len(recorte) * 0.65:
        recorte = recorte[: recorte.rfind(",")]
    return _sanitizar_preposiciones_colgantes(recorte.strip().rstrip(",."))


def _limpiar_texto_sinopsis(texto: str) -> str:
    """Elimina prefijos editoriales y comillas de títulos antes de enviar al LLM."""
    if not texto:
        return ""
    t = texto.strip()
    t = re.sub(
        r"^(?:Portada de impacto para cómic:?|Portada de impacto:?|Portada de cómic:?|Portada:?|Historia épica de:?)\s*",
        "",
        t,
        flags=re.IGNORECASE,
    )
    t = re.sub(r'[\'\"“”«»]', '', t)
    return t.strip()


def _purgar_palabras_prohibidas(texto: str) -> str:
    """Elimina cualquier mención residual de texto, títulos, globos o preposiciones colgantes."""
    res = texto or ""
    # Eliminar cualquier texto entrecomillado (posibles títulos o diálogos)
    res = re.sub(r'["“”«»][^"“”«»]{1,80}["“”«»]', '', res)
    # Eliminar frases editoriales de espacio para título antes de purgar palabras sueltas
    res = re.sub(
        r"\b(?:clear|clean|open|uncluttered|calm)?\s*(?:upper\s+third(?:\s+frame)?|top\s+area)\s+for\s+(?:cover\s+)?(?:title|text|logo)(?:\s+space)?\b",
        "uncluttered atmospheric upper third",
        res,
        flags=re.IGNORECASE,
    )
    for pat in PROHIBITED_WORDS:
        res = re.sub(pat, "", res, flags=re.IGNORECASE)
    res = re.sub(r"\s*,\s*,+", ", ", res)
    res = re.sub(r"\s+", " ", res)
    return _sanitizar_preposiciones_colgantes(res.strip().strip(",").strip())


_PATRON_ESCENARIO_INTERIOR_SUBTERRANEO = re.compile(
    r"\b(underground|subterr[aá]ne[oa]s?|cavern|cave|cueva|tunnel|t[uú]nel|dungeon|mazmorra|"
    r"crypt|cripta|bunker|b[uú]nker|basement|s[oó]tano|indoor|interior|vault|b[oó]veda|"
    r"depths|profundidades|catacombs|catacumbas|sewer|alcantarilla|laboratory|laboratorio|"
    r"corridor|hallway|pasillo|chamber|c[aá]mara\s+oculta)\b",
    flags=re.IGNORECASE,
)

def _purgar_palabras_meta_camara(texto: str) -> str:
    """
    Purga menciones literales a 'camera' / 'cámara' que provocan que SDXL dibuje cámaras físicas,
    sustituyendo 'camera tilted downward'/'camera tilted down' por 'low angle perspective' y
    colapsando duplicaciones accidentales como 'wearing wearing'.
    """
    if not texto or not isinstance(texto, str):
        return texto or ""
    res = texto
    reemplazos_camara = [
        (r"\b(?:with\s+)?(?:the\s+)?camera\s+tilted\s+downwards?\b", "low angle perspective"),
        (r"\b(?:with\s+)?(?:the\s+)?camera\s+tilted\s+down\b", "low angle perspective"),
        (r"\b(?:with\s+)?(?:the\s+)?camera\s+tilting\s+downwards?\b", "low angle perspective"),
        (r"\b(?:with\s+)?(?:the\s+)?camera\s+tilting\s+down\b", "low angle perspective"),
        (r"\b(?:with\s+)?(?:the\s+)?camera\s+angled\s+downwards?\b", "low angle perspective"),
        (r"\b(?:with\s+)?(?:the\s+)?camera\s+angled\s+down\b", "low angle perspective"),
        (r"\b(?:with\s+)?(?:the\s+)?camera\s+tilted\s+upwards?\b", "low angle upward perspective"),
        (r"\b(?:with\s+)?(?:the\s+)?camera\s+tilted\s+up\b", "low angle upward perspective"),
        (r"\b(?:looking|gazing|staring)\s+(?:directly\s+)?(?:at|into|toward|towards)\s+the\s+camera\b", "looking at viewer"),
        (r"\b(?:facing|turned\s+toward|turning\s+toward)\s+the\s+camera\b", "facing viewer"),
        (r"\b(?:toward|towards|at|into|from|in\s+front\s+of|through)\s+the\s+camera\b", ""),
        (r"\b(?:the\s+)?camera\s+(?:pans?|zooms?|tracks?|focuses?(?:\s+on)?|pulls?\s+back|moves?|sweeps?|captures?)\b", ""),
        (r"\bcamera\s+(?:angle|shot|view|lens|perspective|framing)\b", "cinematic perspective"),
        (r"\b(?:the\s+|a\s+)?(?:cameras?|c[áa]maras?)\b", ""),
    ]
    for pat, rep in reemplazos_camara:
        res = re.sub(pat, rep, res, flags=re.IGNORECASE)
    # Colapsar duplicaciones tipo 'wearing wearing'
    res = re.sub(r"\b(wearing)(?:\s+\1)+\b", r"\1", res, flags=re.IGNORECASE)
    res = re.sub(r"\s*,\s*,+", ", ", res)
    res = re.sub(r"\s+([,.;:])", r"\1", res)
    res = re.sub(r"\s{2,}", " ", res).strip(" ,")
    return _sanitizar_preposiciones_colgantes(res)


_PATRON_ESCENARIO_EXTERIOR = re.compile(
    r"\b(ocean|sea|waves?|deck|harbor|harbour|port|ship\s+deck|wooden\s+ship|sailing\s+ship|"
    r"roman\s+galley|stormy\s+weather|stormy\s+sea|rough\s+seas?|high\s+seas|open\s+water|"
    r"beach|coast|forest|mountain|meadow|desert|city\s+street|street|streets|outdoor|outdoors|open\s+sea|at\s+sea|"
    r"galley\s+on|sunlit|(?<!underground\s)(?<!subterranean\s)parks?|garden|gardens|plaza|plazas|market|markets|daylight|"
    r"courtyard|cliff|shoreline|harbor\s+pier|"
    r"skies|tearing\s+skies|stormy\s+skies|torn\s+skies|starry\s+skies|night\s+skies|"
    r"tearing\s+sky|stormy\s+sky|torn\s+sky|starry\s+sky|night\s+sky|starry\s+cosmos)\b",
    flags=re.IGNORECASE,
)

_PATRON_LUZ_NATURAL_EXTERIOR = re.compile(
    r"\b(sky|skies|sunlit|sunlight|daylight|sunny|clouds?|sunset|sunrise|dawn|twilight|moonlight|open\s+air|breeze)\b",
    flags=re.IGNORECASE,
)

_PATRONES_INTERIOR_CONTRADICTORIO_EN_EXTERIOR = [
    r"\b(?:cluttered|narrow|dark|dim|wooden|cramped|ship(?:'s)?|underground|stone|indoor)?\s*corridors?\b",
    r"\b(?:dark\s+)?(?:vaulted\s+)?ceiling(?:\s+above)?(?:\s+and\s+atmospheric\s+mist)?(?:\s+above)?(?:\s+without\s+open\s+sky)?\b",
    r"\bceiling\s+mist\b",
    r"\b(?:dark\s+)?vaulted\s+ceiling(?:\s+and\s+atmospheric\s+mist)?(?:\s+above)?\b",
    r"\b(?:dark\s+)?vaulted\s+(?:atmospheric\s+)?mist(?:\s+above)?\b",
    r"\bdark\s+vaulted\s+above\b",
    r"\b(?:dark|dim|wooden|cramped|cluttered|below-deck)?\s*ship\s+hold\b",
    r"\bbelow\s+decks?\b",
    r"\b(?:cluttered|narrow|dark|dim|cramped|indoor)\s+(?:hallways?|chambers?|rooms?|interiors?|passages?)\b",
    r"\bwithout\s+open\s+sky\b",
    r"\bno\s+open\s+sky\b",
]


def _es_escenario_exterior(texto: str) -> bool:
    if not texto:
        return False
    if _PATRON_ESCENARIO_EXTERIOR.search(texto):
        return True
    # `ruins` acompañado de cielo o luz natural cuenta como exterior
    if re.search(r"\bruins?\b", texto, flags=re.IGNORECASE) and _PATRON_LUZ_NATURAL_EXTERIOR.search(texto):
        return True
    return False


_PATRON_DIURNO_EXTERIOR = re.compile(
    r"\b(daylight|sunlit|sunny)\b",
    flags=re.IGNORECASE,
)

_PATRONES_CIELO_OSCURO_EN_DIURNO = [
    r"\bdark\s+(?:misty|stormy|gloomy|brooding|ominous|overcast|cloudy)?\s*sk(?:y|ies)(?:\s+above(?:\s+the\s+[a-z0-9\s]{1,30})?)?\b",
    r"\bnight\s+sk(?:y|ies)(?:\s+above(?:\s+the\s+[a-z0-9\s]{1,30})?)?\b",
    r"\bdark\s+misty\s+(?:upper\s+third|horizon|clouds?)(?:\s+above(?:\s+the\s+[a-z0-9\s]{1,30})?)?\b",
]


def _sanitizar_interiores_en_exteriores(desc_en: str) -> str:
    """
    Post-proceso anti-escenario mixto para portadas:
    1) Si el prompt contiene marcadores claros de exterior o cielo (`sunlit`, `park`, `garden`, `plaza`,
       `market`, `daylight`, `ocean`, `waves`, `wooden ship`, `tearing skies`, `sky`, `ruins` con luz natural),
       elimina frases contradictorias de interior cerrado (`cluttered corridors`, `dark ceiling above`,
       `dark vaulted mist above`, `without open sky`, `ship hold`).
    2) Si el prompt contiene iluminación diurna (`daylight`, `sunlit`, `sunny`), elimina frases contradictorias
       de cielo oscuro/nocturno (`dark misty sky above the ...`, `dark misty sky`, `dark stormy sky`, `night sky`).
    """
    if not desc_en:
        return desc_en
    # Purgar siempre negaciones literales 'without open sky' / 'no open sky' del positivo
    limpio = re.sub(r"\b(?:without|no)\s+open\s+sky\b", "", desc_en, flags=re.IGNORECASE)
    tiene_exterior = _es_escenario_exterior(limpio) or (
        bool(re.search(r"\bsky\b", limpio, flags=re.IGNORECASE))
        and not bool(_PATRON_ESCENARIO_INTERIOR_SUBTERRANEO.search(limpio))
    )
    if tiene_exterior:
        for pat in _PATRONES_INTERIOR_CONTRADICTORIO_EN_EXTERIOR:
            limpio = re.sub(pat, "", limpio, flags=re.IGNORECASE)
    if _PATRON_DIURNO_EXTERIOR.search(limpio):
        for pat_osc in _PATRONES_CIELO_OSCURO_EN_DIURNO:
            limpio = re.sub(pat_osc, "", limpio, flags=re.IGNORECASE)
    limpio = re.sub(r"\s*,\s*,+", ", ", limpio)
    limpio = re.sub(r"\s+", " ", limpio).strip(" ,")
    return _sanitizar_preposiciones_colgantes(limpio)


_PATRON_MICRO_FACIAL_PORTADA = re.compile(
    r"\b(?:(?:sharp|soft|delicate|chiseled|oval|round|angular|weathered|scarred|pale|stern|serious)\s+(?:face|jawline|jaw|cheekbones?|chin)|"
    r"(?:straight|pointed|small|button|sharp|slender)\s+nose|"
    r"(?:red|blue|green|amber|gold|golden|violet|crimson|piercing|bright|dark|brown|emerald|sapphire|glowing|intense|sharp|large|wide|narrow)\s+eyes?|"
    r"(?:layered|swept|parted|messy|long|short|spiky)\s+bangs?|"
    r"freckles?|eyebrows?|eyelashes?|lips?|cheekbones?)\b",
    flags=re.IGNORECASE,
)


def _filtrar_adn_portada_amplia(adn: str) -> str:
    """
    Filtra el ADN visual de un personaje para composición amplia de portada (`Plano General (PG)`):
    conserva género/edad, color de pelo y prenda exterior principal; elimina estrictamente
    micro-rasgos faciales (`angular face`, `straight nose`, `red eyes`, `layered bangs`) que
    fuerzan un busto/primer plano en Animagine.
    """
    if not adn:
        return ""
    from data.style_bibles import filtrar_adn_por_encuadre
    base = filtrar_adn_por_encuadre(adn, "Plano General (PG)") or adn
    clausulas_ok = []
    for seg in re.split(r"[,;]", base):
        s = _PATRON_MICRO_FACIAL_PORTADA.sub("", seg).strip(" ,.")
        s = re.sub(r"\b(?:with|and)\s*$", "", s, flags=re.IGNORECASE).strip(" ,.")
        s = re.sub(r"^\s*(?:and|with)\b", "", s, flags=re.IGNORECASE).strip(" ,.")
        s = re.sub(r"\s{2,}", " ", s).strip(" ,.")
        if s and len(s) >= 3:
            clausulas_ok.append(s)
    res = ", ".join(clausulas_ok)
    return _sanitizar_preposiciones_colgantes(res)


_PATRON_FOTORREALISMO_2D = re.compile(
    r"\b(?:ultra|hyper|photo)[\s-]?realistic(?:\s+(?:textures?|rendering|lighting|details?|style|skin|shading))?\b"
    r"|\b(?:photorealism|hyperrealism)\b",
    flags=re.IGNORECASE,
)

_KEYWORDS_ESTILO_2D_MANGA = (
    "anime", "manga", "seinen", "shonen", "shojo", "kodomo", "isekai", "mecha",
    "cyberpunk", "gotico", "belleza", "cosmos", "bruguera", "mortadela", "superperez",
    "franco_belga", "galos", "bande_dessinee", "comic", "cartoon", "caricatura",
    "2d", "cel", "fantasia_oscura", "jidaigeki", "indie_underground", "barabaros",
    "espada_y_brujeria", "vigilante", "reloj_del_juicio", "heroe_miltru", "hero_vintage",
    "el_capitan_rayo", "us_vintage", "superheroe",
)


def es_estilo_2d_o_manga(estilo_id: Optional[str]) -> bool:
    """Detecta si el estilo activo pertenece al grupo anime/manga/cómic 2D."""
    if not estilo_id or not isinstance(estilo_id, str):
        return False
    limpio = estilo_id.replace("legendario_", "").replace("aleatorio_", "").strip().lower()
    if not limpio:
        return False
    try:
        from services.image_generator import ESTILOS_2D_SIN_JUGGERNAUT
        if limpio in ESTILOS_2D_SIN_JUGGERNAUT:
            return True
    except Exception:
        pass
    return any(kw in limpio for kw in _KEYWORDS_ESTILO_2D_MANGA)


def purgar_fotorrealismo_si_2d(texto: str, estilo_id: Optional[str] = None) -> str:
    """
    Elimina `photorealistic`, `photorealistic texture`, `hyperrealistic` y variantes
    cuando el estilo activo pertenece al grupo anime/manga/cómic 2D para no ensuciar el trazo.
    """
    if not texto or not isinstance(texto, str):
        return texto or ""
    if estilo_id and not es_estilo_2d_o_manga(estilo_id):
        return texto
    limpio = _PATRON_FOTORREALISMO_2D.sub("", texto)
    limpio = re.sub(r"\s*,\s*,+", ", ", limpio)
    limpio = re.sub(r"\s+([,.;:])", r"\1", limpio)
    limpio = re.sub(r"\s{2,}", " ", limpio).strip(" ,")
    return _sanitizar_preposiciones_colgantes(limpio)


_PATRON_ANIME_EN_OCCIDENTAL = [
    (r"\bdetailed\s+anime\s+style\b", "comic book art style"),
    (r"\banime\s+art\s+style\b", "comic book art style"),
    (r"\banime\s+style\b", "comic book art style"),
    (r"\bmanga\s+art\s+style\b", "comic book art style"),
    (r"\bmanga\s+style\b", "comic book art style"),
    (r"\bjapanese\s+anime(?:\s+art)?(?:\s+style)?\b", "comic book art style"),
    (r"\bstudio\s+anime\s+key\s+visual\b", "comic book character portrait, clean graphic novel illustration"),
]


def es_estilo_occidental(estilo_id: Optional[str]) -> bool:
    """Devuelve True si el estilo pertenece al grupo de cómic occidental / noir / europeo / superhéroes."""
    if not estilo_id or not isinstance(estilo_id, str):
        return False
    limpio = estilo_id.replace("legendario_", "").replace("aleatorio_", "").strip().lower()
    if not limpio:
        return False
    try:
        from services.image_generator import ESTILOS_GRUPO_COMIC_OCCIDENTAL
        return limpio in ESTILOS_GRUPO_COMIC_OCCIDENTAL
    except Exception:
        return False


def sanitizar_estilo_occidental_si_aplica(texto: str, estilo_id: Optional[str] = None) -> str:
    """
    Post-proceso para estilos occidentales/noir (`ESTILOS_GRUPO_COMIC_OCCIDENTAL`):
    sustituye cualquier mención residual a `detailed anime style` / `anime style` / `manga style`
    por `comic book art style` para evitar deriva hacia estética manga.
    """
    if not texto or not isinstance(texto, str):
        return texto or ""
    if not es_estilo_occidental(estilo_id):
        return texto
    res = texto
    for pat, rep in _PATRON_ANIME_EN_OCCIDENTAL:
        res = re.sub(pat, rep, res, flags=re.IGNORECASE)
    res = re.sub(r"\s*,\s*,+", ", ", res)
    res = re.sub(r"\s{2,}", " ", res).strip(" ,")
    return res


def expandir_prompt_vineta(prompt_escena: str, estilo_id: Optional[str] = None) -> str:
    """
    Limpia y prepara el prompt expandido de una viñeta purgando `photorealistic` /
    `photorealistic texture` / `hyperrealistic` en estilos 2D/manga y sustituyendo
    `anime style` por `comic book art style` en estilos occidentales/noir.
    """
    limpio = purgar_fotorrealismo_si_2d((prompt_escena or "").strip(), estilo_id=estilo_id)
    return sanitizar_estilo_occidental_si_aplica(limpio, estilo_id=estilo_id)


def _prefijo_genero_edad_portada(personaje_obj: Any, texto_ctx: str = "") -> Tuple[str, str]:
    """
    Deriva el prefijo explícito de género y edad en inglés (`teen girl`/`teen boy`,
    `young woman`/`young man`, `mature woman`/`mature man`, `older woman`/`older man`)
    leyendo la edad EXCLUSIVAMENTE de `descripcion_fisica` (o `adn_visual` si está vacía,
    NUNCA `personalidad`/`vinculo`/`rol`) para evitar contaminación cruzada entre personajes
    o falsos positivos por cabello blanco en jóvenes de anime.
    Retorna: (prefijo_en, genero_clave) donde genero_clave es 'male' | 'female' | 'neutral'.
    """
    from data.style_bibles import detectar_genero_personaje

    if isinstance(personaje_obj, dict):
        nom = str(personaje_obj.get("nombre") or "").strip()
        desc_fis = str(personaje_obj.get("descripcion_fisica") or "").strip()
        adn_vis = str(personaje_obj.get("adn_visual") or "").strip()
    elif personaje_obj is not None:
        nom = str(getattr(personaje_obj, "nombre", "") or "").strip()
        desc_fis = str(getattr(personaje_obj, "descripcion_fisica", "") or "").strip()
        adn_vis = str(getattr(personaje_obj, "adn_visual", "") or "").strip()
    else:
        nom, desc_fis, adn_vis = "", "", ""

    ctx_full = f"{nom} {texto_ctx or ''}".strip()
    genero = detectar_genero_personaje(personaje_obj, ctx_full)
    if genero not in ("male", "female"):
        try:
            from services.text_engine import _inferir_genero_por_nombre_y_texto
            genero = _inferir_genero_por_nombre_y_texto(nom, ctx_full)
        except Exception:
            genero = "neutral"

    if genero not in ("male", "female"):
        return "", "neutral"

    # Leer edad EXCLUSIVAMENTE de descripcion_fisica (y adn_visual solo si descripcion_fisica está vacía;
    # si ambos están vacíos y solo hay texto_ctx explícito, usarlo como fallback)
    fuente_edad = desc_fis if desc_fis else (adn_vis if adn_vis else (texto_ctx or "").strip())
    fuente_edad_low = fuente_edad.lower()

    # 1. Edad numérica explícita (tiene prioridad absoluta sobre cualquier palabra clave)
    # Comprobar primero descripcion_fisica; si no trae número explícito, comprobar adn_visual antes de palabras clave
    edad_num: Optional[int] = None
    patron_num_edad = re.compile(
        r"\b(?:(\d{1,2})\s*(?:a[ñn]os|years?\s*old|-year-old)|(?:edad|age)\s*[:=]?\s*(\d{1,2}))\b",
        flags=re.IGNORECASE,
    )
    for cand_num in [c for c in (desc_fis, adn_vis, "" if (desc_fis or adn_vis) else (texto_ctx or "")) if c]:
        m_ed = patron_num_edad.search(cand_num)
        if m_ed:
            raw_n = m_ed.group(1) or m_ed.group(2)
            try:
                edad_num = int(raw_n)
                break
            except Exception:
                pass

    banda = "young"
    if edad_num is not None:
        if edad_num < 20:
            banda = "teen"
        elif edad_num <= 38:
            banda = "young"
        elif edad_num <= 54:
            banda = "mature"
        else:
            banda = "older"
    else:
        # 2. Palabras clave explícitas de edad (sin inferir 'older' por 'white hair'/'silver hair' en anime)
        if re.search(
            r"\b(elderly|older\s+man|older\s+woman|old\s+man|old\s+woman|aged|anciano|anciana|viejo|vieja|wrinkled|arrugad[oa]s?|white\s+beard|gray\s+beard|grey\s+beard)\b",
            fuente_edad_low,
        ):
            banda = "older"
        elif re.search(
            r"\b(middle-aged|veteran|veterano|veterana|maduro|madura|mediana\s+edad|cuarent[oó]n|cuarentona)\b",
            fuente_edad_low,
        ):
            banda = "mature"
        elif re.search(
            r"\b(teen|teenager|teenage|adolescente|schoolgirl|schoolboy|estudiante\s+de\s+secundaria)\b",
            fuente_edad_low,
        ):
            banda = "teen"
        else:
            banda = "young"

    if genero == "male":
        mapa_m = {
            "teen": "teen boy",
            "young": "young man",
            "mature": "mature man",
            "older": "older man",
        }
        return mapa_m[banda], "male"
    mapa_f = {
        "teen": "teen girl",
        "young": "young woman",
        "mature": "mature woman",
        "older": "older woman",
    }
    return mapa_f[banda], "female"

_PATRON_CIELO_CONTRADICTORIO = re.compile(
    r"\b(?:calm|clear|bright|vast|wide|uncluttered)?\s*(?:open|blue|starry|sunny|evening|twilight)?\s*"
    r"(?:upper\s+third\s+)?sky(?:\s+above)?\b",
    flags=re.IGNORECASE,
)


def _sanitizar_cielo_en_interiores(desc_en: str, sinopsis_es: str = "") -> str:
    """
    Evita contradicciones espaciales (ej. 'Underground park depths' + 'open sky above')
    sustituyendo menciones de cielo abierto por techo/bóveda SOLO si el prompt destilado
    es predominantemente interior/subterráneo y NO contiene marcadores claros de exterior
    (ocean, sea, waves, deck, harbor, forest, mountain, city street, tearing skies, stormy skies).
    """
    if not desc_en:
        return desc_en
    # Purgar siempre negaciones literales tipo 'without open sky'
    limpio_base = re.sub(r"\b(?:without|no)\s+open\s+sky\b", "", desc_en, flags=re.IGNORECASE)
    limpio_base = re.sub(r"\s*,\s*,+", ", ", limpio_base).strip(" ,")
    # Si el prompt destilado describe claramente un exterior (mar, bosque, parque soleado, calle, plaza, etc.),
    # JAMÁS inyectar techo/bóveda aunque la sinopsis general mencione 'corridors'.
    if _es_escenario_exterior(limpio_base):
        return limpio_base
    # Solo actuar si el propio prompt destilado describe un escenario subterráneo/interior
    if not _PATRON_ESCENARIO_INTERIOR_SUBTERRANEO.search(limpio_base):
        return limpio_base
    limpio = _PATRON_CIELO_CONTRADICTORIO.sub("dark vaulted ceiling and atmospheric mist above", limpio_base)
    limpio = re.sub(r"\s*,\s*,+", ", ", limpio)
    limpio = re.sub(r"\s+", " ", limpio).strip(" ,")
    return limpio


def construir_prompt_visual_ingles(
    sinopsis_es: str,
    estilo_tokens: str = "",
    tipo: str = "cover",
    personajes: Optional[list] = None,
    genero: str = "",
    estilo_id: Optional[str] = None,
) -> Tuple[str, Dict[str, Any]]:
    """
    Traduce y destila la Sinopsis General y los personajes del proyecto en una escena
    visual cohesiva 100% en inglés usando Ollama Local (`qwen3:14b` con fallback a `gemma3:12b`).
    Elimina bloques `<think>...</think>`, títulos, comillas y palabras prohibidas.
    Concatena la Firma Visual activa y el sufijo mandatorio de ilustración pura.

    Retorna: (prompt_final_ingles, ai_telemetry)
    """
    from services.ai_router import (
        get_ai_provider_mode,
        get_ollama_model_primary,
        get_ollama_model_secondary,
        get_openai_client,
        limpiar_etiquetas_razonamiento,
        ollama_chat_sync,
    )

    sinopsis_limpia = _limpiar_texto_sinopsis(sinopsis_es)
    if not sinopsis_limpia:
        sinopsis_limpia = "A dramatic action manga hero standing at the edge of an atmospheric city skyline at twilight"

    t0 = time.time()
    descripcion_ingles = ""

    # Preparar contexto visual concreto de los personajes (incluyendo ADN visual o físico/ropa traducido para portadas)
    from services import ai_router as _ai_router_orch
    from services.text_engine import es_texto_placeholder_personaje

    bloque_personajes = ""
    personajes_focales_dna = []  # lista de tuplas (nombre, rasgos_en) para máx 2 personajes focales
    if personajes:
        orden_roles = {"protagonista": 0, "coprotagonista": 1, "antagonista": 2, "rival": 3, "mentor": 4, "apoyo": 5}
        def _peso_rol(p):
            r = (p.get("rol", "") if isinstance(p, dict) else getattr(p, "rol", "")) or ""
            return orden_roles.get(str(r).lower().strip(), 9)
        seleccionados = sorted(list(personajes), key=_peso_rol)[:2] if tipo == "cover" else list(personajes)
        chars_lines = []
        for p in seleccionados:
            nom = (p.get("nombre", "") if isinstance(p, dict) else getattr(p, "nombre", "")) or ""
            rol = (p.get("rol", "") if isinstance(p, dict) else getattr(p, "rol", "")) or ""
            adn_raw = (
                (p.get("adn_visual") or "")
                if isinstance(p, dict)
                else (getattr(p, "adn_visual", "") or "")
            ).strip()
            desc_raw = (
                (p.get("descripcion_fisica") or "")
                if isinstance(p, dict)
                else (getattr(p, "descripcion_fisica", "") or "")
            ).strip()
            ropa_raw = (
                (p.get("ropa_tipica") or p.get("vestimenta") or "")
                if isinstance(p, dict)
                else (getattr(p, "ropa_tipica", "") or getattr(p, "vestimenta", "") or "")
            ).strip()

            if es_texto_placeholder_personaje(desc_raw):
                desc_raw = ""
            if es_texto_placeholder_personaje(ropa_raw):
                ropa_raw = ""

            if adn_raw and not es_texto_placeholder_personaje(adn_raw):
                rasgos_base = adn_raw
                # Garantizar que la prenda principal esté incluida si el ADN no la menciona
                if ropa_raw and not any(w in adn_raw.lower() for w in ("wearing", "jumpsuit", "dress", "jacket", "coat", "robe", "armor", "vest", "shirt", "hoodie")):
                    ropa_limpia_cov = re.sub(r"^(?:wearing|lleva|viste)\s+", "", ropa_raw, flags=re.IGNORECASE).strip()
                    rasgos_base = f"{adn_raw}, wearing {ropa_limpia_cov}" if ropa_limpia_cov else adn_raw
            else:
                partes_r = [x for x in (desc_raw, ropa_raw) if x]
                rasgos_base = ", ".join(partes_r)

            rasgos_en = rasgos_base
            if rasgos_en and _ai_router_orch.contiene_espanol(rasgos_en):
                rasgos_en = _ai_router_orch.traducir_escena_asistida(
                    rasgos_en,
                    nombres_protegidos=[nom] if nom else None,
                )
            rasgos_en = _purgar_palabras_meta_camara(_purgar_palabras_prohibidas(rasgos_en))
            if tipo == "cover":
                # En portadas amplias (PG): sintetizar SOLO 2-3 rasgos icónicos (especie/edad, rasgo dominante
                # y prenda principal) para evitar contagio de atributos (attribute bleeding) y respetar CLIP 75 tokens
                rasgos_en = _filtrar_adn_portada_amplia(rasgos_en)
                max_pal_dna_cov = 9 if len(seleccionados) >= 2 else 12
                rasgos_en = _limitar_palabras_visuales(rasgos_en, max_palabras=max_pal_dna_cov)
            if len(rasgos_en) > 120:
                rasgos_en = rasgos_en[:120].rsplit(",", 1)[0].strip(" ,.") or rasgos_en[:120].strip(" ,.")

            # Anteponer SIEMPRE género y edad explícitos ('young man' / 'young woman' / 'older man')
            # antes de los rasgos físicos para evitar inversión de género en Animagine (ej. hombre con gafas)
            ctx_gen_cov = f"{desc_raw} {ropa_raw} {adn_raw} {rasgos_en}"
            prefijo_gen_edad, genero_focal = _prefijo_genero_edad_portada(p, ctx_gen_cov)
            if prefijo_gen_edad:
                _pat_pref_gen_ini = re.compile(
                    r"^\s*(?:(?:young|older|mature|middle-aged|adult|teen(?:age)?)\s+(?:man|woman|boy|girl))\b",
                    flags=re.IGNORECASE,
                )
                if _pat_pref_gen_ini.match(rasgos_en or ""):
                    rasgos_en = _pat_pref_gen_ini.sub(prefijo_gen_edad, rasgos_en, count=1)
                elif not re.match(r"^\s*(?:1boy|1girl)\b", rasgos_en or "", flags=re.IGNORECASE):
                    rasgos_en = f"{prefijo_gen_edad}, {rasgos_en}" if rasgos_en else prefijo_gen_edad

            if rasgos_en and len(personajes_focales_dna) < 2:
                personajes_focales_dna.append((nom.strip(), rasgos_en, genero_focal))

            if rasgos_en:
                chars_lines.append(f"- {nom} ({rol}) — iconic traits (synthesize max 5 visual words: species/age, 1 dominant trait, 1 primary outfit): {rasgos_en}")
            else:
                chars_lines.append(f"- {nom} ({rol})")
        if chars_lines:
            bloque_personajes = (
                "STRICTLY 1 to 2 focal characters MAXIMUM from the active cast "
                "(<main_protagonist_visual> / optional <antagonist_visual>; DO NOT paste full visual DNA paragraphs — "
                "pick ONLY 2-3 iconic traits per character to prevent SDXL attribute bleeding, NEVER add a 3rd character):\n"
                + "\n".join(chars_lines)
                + "\n\n"
            )

    es_romance = "roman" in (genero or "").lower()
    regla_metaforas = (
        ""
        if es_romance
        else "- STRICTLY FORBIDDEN LITERAL METAPHORS: NEVER use words SDXL draws literally as romance/posing such as 'embrace', 'kiss', 'dance', 'caress', 'hug', or poetic/novelistic phrases.\n"
    )

    sys_prompt_completo = COVER_SYSTEM_PROMPT_BASE.format(regla_metaforas=regla_metaforas)

    user_prompt = (
        f"General story synopsis (distill the central dramatic action, setting and lighting):\n{sinopsis_limpia}\n\n"
        f"{bloque_personajes}"
        f"Write ONLY the ultra-compact comma-separated English visual prompt following the exact order: "
        f"[Central dramatic action with Subject A (max 5 visual words) and Subject B (max 5 visual words)], "
        f"[concrete setting in 4-6 words], [coherent lighting in 3 words] (max 45-55 words total):"
    )

    telemetry: Dict[str, Any] = {
        "provider": "ollama-local",
        "model": get_ollama_model_primary(),
        "latency_ms": 1,
    }

    if get_ai_provider_mode() == "local":
        try:
            raw_content, telemetry = ollama_chat_sync(
                messages=[
                    {"role": "system", "content": sys_prompt_completo},
                    {"role": "user", "content": user_prompt},
                ],
                models=[get_ollama_model_primary(), get_ollama_model_secondary()],
                temperature=0.4,
                timeout=90.0,
            )
            descripcion_ingles = limpiar_etiquetas_razonamiento(raw_content).strip().strip('"').strip("'")
        except HTTPException:
            raise
        except Exception as e_ollama:
            logger.error(f"❌ [ai_orchestrator] Error destilando prompt con Ollama local: {e_ollama}")
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=f"Ollama local no pudo destilar el prompt de portada ({e_ollama}). Verifica que Ollama esté activo en http://127.0.0.1:11434.",
            )
    else:
        # Modo Cloud secundario (solo si el usuario desactivó explícitamente el modo local)
        try:
            cli = get_openai_client(timeout=20.0, max_retries=1)
            modelo_cloud = os.getenv("DEFAULT_TEXT_MODEL", "gemini-2.5-flash")
            response = cli.chat.completions.create(
                model=modelo_cloud,
                messages=[
                    {"role": "system", "content": sys_prompt_completo},
                    {"role": "user", "content": user_prompt},
                ],
                temperature=0.4,
                timeout=20.0,
            )
            raw_content = (response.choices[0].message.content or "").strip()
            descripcion_ingles = limpiar_etiquetas_razonamiento(raw_content).strip().strip('"').strip("'")
            telemetry = {
                "provider": "freellmapi",
                "model": getattr(response, "model", modelo_cloud) or modelo_cloud,
                "latency_ms": max(1, int((time.time() - t0) * 1000)),
            }
        except Exception as e_cloud:
            logger.error(f"❌ [ai_orchestrator] Error destilando prompt en Cloud: {e_cloud}")
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=f"El proveedor en la nube no pudo destilar el prompt ({e_cloud}).",
            )

    # Purgar palabras prohibidas, residuos de español/Spanglish y metáforas literales que SDXL interpreta como romance
    desc_purgada = _purgar_palabras_prohibidas(descripcion_ingles)
    if tipo == "cover" and _ai_router_orch.contiene_espanol(desc_purgada):
        desc_purgada = _ai_router_orch.traducir_escena_asistida(desc_purgada)
        desc_purgada = _purgar_palabras_prohibidas(desc_purgada)
    ancla_protagonista_cover = ""
    if tipo == "cover":
        desc_purgada = _purgar_metaforas_sdxl(desc_purgada, genero=genero)
        desc_purgada = _sanitizar_cielo_en_interiores(desc_purgada, sinopsis_es=sinopsis_limpia)
        desc_purgada = _sanitizar_interiores_en_exteriores(desc_purgada)
        # Corregir falsos amigos conocidos del español (ej. 'trifulca' -> 'chaotic brawl', nunca 'truffle')
        if "trifulca" in (sinopsis_limpia or "").lower():
            desc_purgada = re.sub(r"\btruffles?\b", "chaotic brawl", desc_purgada, flags=re.IGNORECASE)
        # Ancla prioritaria del protagonista (género + color de pelo + prenda exterior, SIN micro-rasgos faciales ni male/female focus)
        # SIN duplicarlo nunca (comprueba tanto mención por nombre como descripción coincidente sin nombre):
        _STOPWORDS_DNA = {
            "with", "wearing", "character", "solo", "portrait", "style",
            "year", "years", "long", "short", "hair", "eyes", "explorer",
            "young", "teen", "girl", "boy", "woman", "man", "bright", "dark",
            "light", "small", "tall", "large", "clean", "simple",
        }

        def _focus_genero_portada(gen_code: str, traits_txt: str) -> Tuple[str, str]:
            t_low = (traits_txt or "").lower()
            if gen_code == "male":
                if "older man" in t_low or "elderly" in t_low or "old man" in t_low:
                    return "old man, elderly male", "old man"
                if "mature man" in t_low:
                    return "1boy, mature man", "1boy"
                if "teen boy" in t_low:
                    return "1boy, teen boy", "1boy"
                return "1boy, young man", "1boy"
            if gen_code == "female":
                if "older woman" in t_low or "elderly" in t_low or "old woman" in t_low:
                    return "older woman", "1girl"
                if "mature woman" in t_low:
                    return "1girl, mature woman", "1girl"
                if "teen girl" in t_low:
                    return "1girl, teen girl", "1girl"
                return "1girl, young woman", "1girl"
            return "", ""

        def _protagonista_ya_descrito_sin_nombre(texto_dest: str, traits_txt: str, gen_code: str) -> bool:
            low_d = (texto_dest or "").lower()
            low_t = (traits_txt or "").lower()
            if gen_code == "male":
                tiene_sujeto = bool(re.search(r"\b(?:teen\s+boy|young\s+man|mature\s+man|older\s+man|old\s+man|adult\s+man|1boy|boy|man|warrior|hero)\b", low_d))
            elif gen_code == "female":
                tiene_sujeto = bool(re.search(r"\b(?:teen\s+girl|young\s+woman|mature\s+woman|older\s+woman|old\s+woman|adult\s+woman|1girl|girl|woman|heroine)\b", low_d))
            else:
                tiene_sujeto = bool(re.search(r"\b(?:young\s+man|young\s+woman|teen\s+girl|teen\s+boy|mature\s+man|mature\s+woman|warrior|hero|protagonist)\b", low_d))
            if not tiene_sujeto:
                return False
            # Comprobar coincidencia de color de pelo o prenda principal del protagonista
            colores_pelo = ("silver", "white", "black", "brown", "blonde", "blond", "red", "crimson", "violet", "purple", "blue", "golden", "gray", "grey", "green")
            prendas_clave = ("coat", "armor", "armour", "cloak", "cape", "tunic", "robe", "dress", "jumpsuit", "jacket", "vest", "shirt", "uniform", "sweater")
            colores_protag = [c for c in colores_pelo if re.search(rf"\b{c}\b", low_t)]
            prendas_protag = [g for g in prendas_clave if re.search(rf"\b{g}s?\b", low_t)]
            coincide_pelo = any(re.search(rf"\b{c}\b", low_d) for c in colores_protag) and bool(re.search(r"\b(?:hair|bangs|locks|mane)\b", low_d))
            coincide_prenda = any(re.search(rf"\b{g}s?\b", low_d) for g in prendas_protag)
            return coincide_pelo or coincide_prenda

        # Detectar si la escena destilada involucra a 2 personajes (para NO forzar '1girl'/'1boy' sueltos)
        def _es_escena_dos_personajes_portada(texto_dest: str, focales: list) -> bool:
            low_d = (texto_dest or "").lower()
            if re.search(r"\b(two\s+characters|two\s+friends|two\s+people|two\s+heroes|two\s+rivals|a\s+pair\s+of|duo\b|1boy\s+and\s+1girl|2boys|2girls)\b", low_d):
                return True
            if len(focales) >= 2:
                nom_a = (focales[0][0] or "").strip()
                nom_b = (focales[1][0] or "").strip()
                menc_a = bool(nom_a and re.search(rf"\b{re.escape(nom_a)}\b", texto_dest, flags=re.IGNORECASE))
                menc_b = bool(nom_b and re.search(rf"\b{re.escape(nom_b)}\b", texto_dest, flags=re.IGNORECASE))
                if menc_a and menc_b:
                    return True
                desc_a = menc_a or _protagonista_ya_descrito_sin_nombre(texto_dest, focales[0][1], focales[0][2])
                desc_b = menc_b or _protagonista_ya_descrito_sin_nombre(texto_dest, focales[1][1], focales[1][2])
                if desc_a and desc_b:
                    return True
            tiene_masc = bool(re.search(r"\b(?:young\s+man|mature\s+man|older\s+man|old\s+man|teen\s+boy|man|boy)\b", low_d))
            tiene_fem = bool(re.search(r"\b(?:young\s+woman|mature\s+woman|older\s+woman|old\s+woman|teen\s+girl|woman|girl)\b", low_d))
            return tiene_masc and tiene_fem

        es_escena_2p_portada = _es_escena_dos_personajes_portada(desc_purgada, personajes_focales_dna)

        protag_ya_mencionado = False
        protag_ya_descrito = False
        if personajes_focales_dna:
            nom_p0, traits_p0, gen_p0 = personajes_focales_dna[0]
            traits_p0_compact = _limitar_palabras_visuales(traits_p0, max_palabras=16)
            focus_full_0, focus_short_0 = _focus_genero_portada(gen_p0, traits_p0_compact)
            protag_ya_mencionado = bool(
                nom_p0 and re.search(rf"\b{re.escape(nom_p0)}\b", desc_purgada, flags=re.IGNORECASE)
            )
            protag_ya_descrito = protag_ya_mencionado or _protagonista_ya_descrito_sin_nombre(
                desc_purgada, traits_p0_compact, gen_p0
            )
            if not protag_ya_descrito and traits_p0_compact:
                # Protagonista ausente del texto destilado: anteponer ancla amplia única tras el estilo
                tiene_edad_en_traits = bool(
                    re.match(r"^\s*(?:teen|young|mature|older|old|elderly|middle-aged)\s+(?:man|woman|boy|girl)\b", traits_p0_compact, flags=re.IGNORECASE)
                )
                if es_escena_2p_portada:
                    pref_gen_0 = "" if tiene_edad_en_traits else "two characters"
                else:
                    pref_gen_0 = focus_short_0 if tiene_edad_en_traits else focus_full_0
                partes_anc = [
                    x for x in (
                        pref_gen_0,
                        nom_p0 if (nom_p0 and nom_p0.lower() not in traits_p0_compact.lower()) else "",
                        traits_p0_compact,
                    )
                    if x
                ]
                ancla_protagonista_cover = _purgar_palabras_meta_camara(
                    purgar_fotorrealismo_si_2d(", ".join(partes_anc), estilo_id=estilo_id)
                )
            elif protag_ya_descrito and not protag_ya_mencionado and focus_short_0 and not es_escena_2p_portada:
                # Ya está descrito sin nombre (ej. 'Young man with silver hair wearing dark blue coat') en escena 1P:
                # NO duplicar el bloque; solo anteponer '1boy'/'1girl' si falta para blindar género sin 'male focus'.
                if focus_short_0.lower() not in desc_purgada.lower():
                    desc_purgada = f"{focus_short_0}, {desc_purgada}"

        # Garantía de ADN visual (color de pelo + prenda principal) y género explícito en primera mención para máx 1-2 personajes
        for idx_f, (nom_f, traits_f, gen_f) in enumerate(personajes_focales_dna):
            palabras_dna = [
                w
                for w in re.findall(r"[a-zA-Z]{4,}", traits_f.lower())
                if w not in _STOPWORDS_DNA
            ]
            desc_low = desc_purgada.lower()
            coincidencias = sum(1 for w in set(palabras_dna) if w in desc_low)
            mencionado = bool(nom_f and re.search(rf"\b{re.escape(nom_f)}\b", desc_purgada, flags=re.IGNORECASE))
            tiene_focus_gen = (
                bool(re.search(r"\b(?:1boy|old man|elderly male)\b", desc_low))
                if gen_f == "male"
                else (
                    bool(re.search(r"\b(?:1girl|older woman)\b", desc_low))
                    if gen_f == "female"
                    else True
                )
            )
            tiene_edad_gen = (
                bool(re.search(r"\b(?:teen boy|young man|mature man|older man|old man|adult man|middle-aged man|elderly male)\b", desc_low))
                if gen_f == "male"
                else (
                    bool(re.search(r"\b(?:teen girl|young woman|mature woman|older woman|old woman|adult woman|middle-aged woman)\b", desc_low))
                    if gen_f == "female"
                    else True
                )
            )
            tiene_pelo_vago = bool(
                nom_f
                and re.search(
                    rf"\b{re.escape(nom_f)}\s+with\s+(?:long|short|flowing|messy)\s+hair\b",
                    desc_purgada,
                    flags=re.IGNORECASE,
                )
            )
            focus_full_f, focus_short_f = _focus_genero_portada(gen_f, traits_f)
            traits_compactos = _limitar_palabras_visuales(
                traits_f,
                max_palabras=10 if es_escena_2p_portada else 13,
            )

            if idx_f == 0 and protag_ya_mencionado:
                # El protagonista YA aparece por nombre en `desc_purgada`: enriquecer SOLO su primera mención sin duplicarlo.
                # En escenas de 2 personajes NUNCA inyectar '1girl'/'1boy' sueltos (dejar actuar los descriptores individuales).
                pref_f0 = (
                    ""
                    if es_escena_2p_portada
                    else (focus_short_f if tiene_edad_gen else focus_full_f)
                )
                etiqueta_gen = (
                    ""
                    if es_escena_2p_portada
                    else (f"{focus_short_f}, " if (focus_short_f and not tiene_focus_gen) else "")
                )
                if tiene_pelo_vago:
                    desc_purgada = re.sub(
                        rf"\b{re.escape(nom_f)}\s+with\s+(?:long|short|flowing|messy)\s+hair\b",
                        f"{etiqueta_gen}{nom_f} ({traits_compactos})",
                        desc_purgada,
                        count=1,
                        flags=re.IGNORECASE,
                    )
                elif coincidencias < 2:
                    desc_purgada = re.sub(
                        rf"\b{re.escape(nom_f)}\b",
                        f"{etiqueta_gen}{nom_f} ({traits_compactos})",
                        desc_purgada,
                        count=1,
                        flags=re.IGNORECASE,
                    )
                elif not es_escena_2p_portada and (not tiene_focus_gen or not tiene_edad_gen):
                    if pref_f0:
                        desc_purgada = re.sub(
                            rf"\b{re.escape(nom_f)}\b",
                            f"{pref_f0}, {nom_f}",
                            desc_purgada,
                            count=1,
                            flags=re.IGNORECASE,
                        )
            elif idx_f > 0 and mencionado and (coincidencias < 2 or tiene_pelo_vago):
                if tiene_pelo_vago:
                    desc_purgada = re.sub(
                        rf"\b{re.escape(nom_f)}\s+with\s+(?:long|short|flowing|messy)\s+hair\b",
                        f"{nom_f} ({traits_compactos})",
                        desc_purgada,
                        count=1,
                        flags=re.IGNORECASE,
                    )
                else:
                    desc_purgada = re.sub(
                        rf"\b{re.escape(nom_f)}\b",
                        f"{nom_f} ({traits_compactos})",
                        desc_purgada,
                        count=1,
                        flags=re.IGNORECASE,
                    )
        # En portadas de 2 personajes, purgar cualquier '1girl'/'1boy' suelto que haya podido colarse (sin afectar '1boy and 1girl')
        if es_escena_2p_portada:
            desc_purgada = re.sub(r"(?<!and\s)\b(?:1girl|1boy)\b(?!\s+and\s+(?:1girl|1boy))", "", desc_purgada, flags=re.IGNORECASE)
            desc_purgada = re.sub(r"\s*,\s*,+", ", ", desc_purgada).strip(" ,")
        # Eliminar cualquier micro-rasgo facial y 'male focus'/'female focus' residuales en portadas amplias
        desc_purgada = re.sub(r"\b(?:male|female)\s+focus\b", "", desc_purgada, flags=re.IGNORECASE)
        desc_purgada = _PATRON_MICRO_FACIAL_PORTADA.sub("", desc_purgada)
        desc_purgada = _purgar_palabras_meta_camara(desc_purgada)
        desc_purgada = purgar_fotorrealismo_si_2d(desc_purgada, estilo_id=estilo_id)
        desc_purgada = sanitizar_estilo_occidental_si_aplica(desc_purgada, estilo_id=estilo_id)
        desc_purgada = _limitar_palabras_visuales(desc_purgada, max_palabras=78)
        desc_purgada = _sanitizar_preposiciones_colgantes(desc_purgada)
    if not desc_purgada:
        desc_purgada = "stormy dramatic landscape, cinematic atmospheric lighting, dynamic action scene"

    # Resolver prefijo real de estilo (sin triggers fantasma mep_<id>_style) y colocarlo al PRINCIPIO en portadas
    from data.style_bibles import obtener_prefijo_estilo_sdxl, es_trigger_fantasma_estilo

    prefijo_estilo_raw = obtener_prefijo_estilo_sdxl(estilo_id) if estilo_id else ""
    if not prefijo_estilo_raw:
        prefijo_estilo_raw = estilo_tokens or ""
    elif estilo_tokens:
        # Preservar tokens extra de estilo propio si no están ya en prefijo_estilo_raw ni son triggers fantasma
        extras_st = [
            s.strip()
            for s in estilo_tokens.split(",")
            if s.strip()
            and not es_trigger_fantasma_estilo(s.strip(), estilo_id)
            and s.strip().lower() not in prefijo_estilo_raw.lower()
        ]
        if extras_st:
            prefijo_estilo_raw = f"{prefijo_estilo_raw}, {', '.join(extras_st)}"

    # Purgar triggers fantasma residuales y palabras prohibidas del bloque de estilo
    seg_estilo_limpios = [
        s.strip()
        for s in _purgar_palabras_prohibidas(prefijo_estilo_raw).split(",")
        if s.strip() and not es_trigger_fantasma_estilo(s.strip(), estilo_id)
    ]
    estilo_limpio = ", ".join(seg_estilo_limpios).rstrip(".")

    if tipo == "cover":
        # En portadas SDXL: <style_prefix> -> <género + color de pelo + prenda del protagonista> -> escena/fondo -> directiva editorial
        bloques_cover = []
        if estilo_limpio:
            bloques_cover.append(estilo_limpio)
        if ancla_protagonista_cover:
            bloques_cover.append(ancla_protagonista_cover.rstrip(",."))
        bloques_cover.append(desc_purgada.rstrip(",."))
        bloques_cover.append(EDITORIAL_COVER_DIRECTIVE)
        prompt_ensamblado = ", ".join([b for b in bloques_cover if b])
    else:
        bloques_cover = [desc_purgada]
        if estilo_limpio:
            bloques_cover.append(estilo_limpio)
        prompt_ensamblado = ". ".join([b for b in bloques_cover if b])

    # Añadir sufijo mandatorio estricto
    prompt_final = f"{prompt_ensamblado.rstrip(',.')}{MANDATORY_SUFFIX}"

    # Control de longitud máxima (preservando siempre estilo_limpio al principio)
    if len(prompt_final) > 1800:
        exceso = len(prompt_final) - 1800
        desc_purgada = desc_purgada[:-exceso].rstrip(",. ")
        if tipo == "cover":
            bloques_recorte = [b for b in [estilo_limpio, desc_purgada, EDITORIAL_COVER_DIRECTIVE] if b]
            prompt_final = f"{', '.join(bloques_recorte).rstrip(',.')}{MANDATORY_SUFFIX}"
        else:
            bloques_recorte = [b for b in [desc_purgada, estilo_limpio] if b]
            prompt_final = f"{'. '.join(bloques_recorte).rstrip(',.')}{MANDATORY_SUFFIX}"

    latency_ms = max(1, int((time.time() - t0) * 1000))
    telemetry["latency_ms"] = latency_ms

    logger.info(
        f"✨ [ai_orchestrator] Prompt destilado para {tipo} ({latency_ms}ms | {telemetry['provider']} | {telemetry['model']}):\n{prompt_final[:120]}..."
    )
    return prompt_final, telemetry
