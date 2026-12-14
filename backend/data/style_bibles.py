"""
Servicio Maestro de Biblias de Estilo (MEP) - 25 Estilos Canónicos de Cómic.
Conecta de forma nativa con style_bibles.json y gestiona las referencias visuales
alojadas en backend/data/style_references/{style_id}/.
"""

import json
import os
import re
import shutil
from pathlib import Path
from typing import Dict, Any, List, Optional

BASE_DATA_DIR = Path(__file__).resolve().parent
JSON_FILE = BASE_DATA_DIR / "style_bibles.json"
REFS_DIR = BASE_DATA_DIR / "style_references"
BACKEND_DIR = BASE_DATA_DIR.parent
REPO_ROOT = BACKEND_DIR.parent
MEP_LAB_DIR = Path(os.getenv("MEP_LAB_DIR", r"C:\AI_Lab\MEP_LoRA_Lab"))

CONTAMINACION_BRUGUERA_TOKENS = (
    "escuela bruguera",
    "francisco ibanez",
    "francisco ibáñez",
    "mortadela_y_salchichon",
    "mortadelo",
    "humor bruguera",
)


def esta_contaminado_bruguera(texto: Optional[str]) -> bool:
    """Detecta si un texto de estilo contiene tokens filtrados de Humor Bruguera."""
    if not texto or not isinstance(texto, str):
        return False
    low = texto.lower()
    return any(tok in low for tok in CONTAMINACION_BRUGUERA_TOKENS)


# ─── MOTOR ICEBERG v1: CONSTANTES Y HELPERS COMPARTIDOS ──────────────────────

ESTILOS_CARICATURA_CHIBI = frozenset({
    "humor_bruguera",
    "mortadela_y_salchichon",
    "kodomo_aventura",
    "bande_dessinee_gala",
    "galos_y_druidas",
    "superheroe_cotidiano",
    "superperez",
})

ADULT_PROPORTIONS_POSITIVE = (
    "adult proportions, natural 7.5-head body ratio, well-proportioned anatomy"
)
ADULT_PROPORTIONS_NEGATIVE = (
    "chibi, big head, bobblehead, short legs, stunted proportions, "
    "childlike body, bad anatomy, distorted limbs"
)
SOLO_ANTI_CLONE_NEGATIVE = (
    "2girls, 2boys, couple, two people, multiple people, crowd, "
    "hug, embrace, holding each other, extra person, clone, twin"
)
PAIR_ANTI_CLONE_NEGATIVE = (
    "clone, identical twins, merged bodies, fused limbs"
)
MALE_ONLY_PANEL_NEGATIVE = (
    "1girl, girl, woman, female, feminine face, breasts, cleavage, skirt, dress"
)
FEMALE_ONLY_PANEL_NEGATIVE = (
    "1boy, boy, man, male, beard, mustache"
)
ELDERLY_MALE_SUBJECT_PREFIX = "old man, elderly male, mature angular face"
_EDAD_MADURA_ANCIANA_RE = re.compile(
    r"\b(?:ancian[oa]s?|viej[oa]s?|arrugad[oa]s?|arrugas?|mayor(?:es)?|elderly|old\s+man|old\s+woman|"
    r"wrinkl\w*|aged|middle-aged|veteran[oa]?|canos[oa]s?|white\s+beard|gray\s+beard|grey\s+beard)\b",
    flags=re.IGNORECASE,
)
_EDAD_NUMERICA_RE = re.compile(
    r"\b(?:(\d{1,3})\s*(?:a[ñn]os|years?\s*old|-year-old)|(?:edad|age)\s*[:=]?\s*(\d{1,3}))\b",
    flags=re.IGNORECASE,
)
ANIME_ANTI_WESTERN_NEGATIVE = (
    "western comic book, heavy black crosshatching, thick ink shadows, "
    "semi-realistic oil painting, 3d render"
)
ESTILOS_ANIME_SIN_DERIVA_OCCIDENTAL = frozenset({
    "isekai_fantasia",
    "anime_pastoral",
    "belleza_melancolica",
    "shojo_mistico",
    "kodomo_aventura",
    "shonen_legendario",
    "cosmos_mitologico",
})

_FEMENINO_FUERTE_RE = re.compile(
    r"\b(mujer|chica|niña|nina|amiga|compañera|companera|vestido|falda|blusa|ella|femenina|"
    r"muchacha|anciana|abuela|madre|hermana|hija|novia|esposa|princesa|reina|dama|doncella|"
    r"woman|girl|female|dress|skirt|she|her|feminine)\b",
    flags=re.IGNORECASE,
)
_FEMENINO_PERSONAJE_RE = re.compile(
    r"\b(hechicera|guerrera|bruja|sacerdotisa|devoradora|esbelta|cazadora|asesina|heroína|heroina|"
    r"curandera|pescadora|pelirroja|exploradora|aprendiza|doctora|profesora|maestra|"
    r"sorceress|witch|priestess|princess|queen|lady|maiden)\b",
    flags=re.IGNORECASE,
)
_MASCULINO_FUERTE_RE = re.compile(
    r"\b(hombre|chico|niño|nino|varón|varon|amigo|compañero|companero|masculino|"
    r"muchacho|anciano|abuelo|padre|hermano|hijo|novio|esposo|señor|senor|barba|bigote|"
    r"man|male|boy|old man|his|he|beard|bearded|mustache)\b",
    flags=re.IGNORECASE,
)
_MASCULINO_PERSONAJE_RE = re.compile(
    r"\b(inquisidor|pescador|caballero|guerrero|monje|sacerdote|príncipe|principe|rey|"
    r"inquisitor|fisherman|knight|warrior|monk|priest|father|lord)\b",
    flags=re.IGNORECASE,
)


def es_estilo_caricatura_o_chibi(style_id: Optional[str]) -> bool:
    """Devuelve True para estilos caricaturescos/chibi excluidos del refuerzo de proporciones adultas."""
    clean = _limpiar_id(style_id)
    if not clean:
        return False
    if clean in ESTILOS_CARICATURA_CHIBI:
        return True
    return any(
        tok in clean
        for tok in (
            "bruguera",
            "kodomo",
            "chibi",
            "caricatura",
            "mortadela",
            "superperez",
            "galos_y_druidas",
            "bande_dessinee_gala",
            "superheroe_cotidiano",
        )
    )


def detectar_genero_personaje(personaje=None, texto_extra: str = "") -> str:
    """
    Detecta el género de un personaje ('female', 'male' o 'neutral')
    ponderando TODAS las señales de sus campos (nombre, rol, descripción, ADN, vestimenta, personalidad)
    para evitar que una palabra aislada contradiga múltiples pistas claras de vestimenta/personalidad.
    """
    partes: List[str] = []
    if texto_extra:
        partes.append(str(texto_extra))
    if personaje is not None:
        if isinstance(personaje, dict):
            for k in ("nombre", "rol", "adn_visual", "descripcion_fisica", "ropa_tipica", "vestimenta", "personalidad"):
                val = personaje.get(k)
                if val:
                    partes.append(str(val))
        else:
            for attr in ("nombre", "rol", "adn_visual", "descripcion_fisica", "ropa_tipica", "vestimenta", "personalidad"):
                val = getattr(personaje, attr, None)
                if val:
                    partes.append(str(val))
    texto = " ".join(partes).lower()
    if not texto.strip():
        return "neutral"

    # Evitar que una palabra repetida por concatenación (ej. texto_extra + campo) domine artificialmente:
    # ponderamos términos únicos detectados (+2 señales fuertes, +1 señales de rol/arquetipo).
    fem_fuertes = {m.lower() for m in _FEMENINO_FUERTE_RE.findall(texto)}
    fem_otras = {m.lower() for m in _FEMENINO_PERSONAJE_RE.findall(texto)} - fem_fuertes
    masc_fuertes = {m.lower() for m in _MASCULINO_FUERTE_RE.findall(texto)}
    masc_otras = {m.lower() for m in _MASCULINO_PERSONAJE_RE.findall(texto)} - masc_fuertes

    score_fem = len(fem_fuertes) * 2 + len(fem_otras)
    score_masc = len(masc_fuertes) * 2 + len(masc_otras)

    if score_fem == 0 and score_masc == 0:
        return "neutral"
    if score_fem > score_masc:
        return "female"
    if score_masc > score_fem:
        return "male"

    # En empate exacto (>0), priorizar señales de vestimenta/personalidad si existen en el objeto personaje
    if personaje is not None:
        texto_contexto = " ".join(
            str(getattr(personaje, a, "") or "")
            for a in ("ropa_tipica", "vestimenta", "personalidad")
        ).lower()
        ctx_fem = len({m.lower() for m in _FEMENINO_FUERTE_RE.findall(texto_contexto)})
        ctx_masc = len({m.lower() for m in _MASCULINO_FUERTE_RE.findall(texto_contexto)})
        if ctx_fem > ctx_masc:
            return "female"
        if ctx_masc > ctx_fem:
            return "male"
    return "female" if len(fem_fuertes) >= len(masc_fuertes) else "male"


def es_personaje_mayor_o_anciano(personaje=None, texto_extra: str = "") -> bool:
    """
    Detecta si un personaje es maduro/anciano leyendo EXCLUSIVAMENTE su descripción física
    y ADN visual (nunca personalidad/rol/vínculo donde podría mencionarse a un mentor o abuelo).
    Si hay edad numérica explícita en el texto físico, prevalece sobre palabras vagas (< 45 -> False, >= 45 -> True).
    """
    desc_fis = ""
    adn_vis = ""
    if personaje is not None:
        if isinstance(personaje, dict):
            desc_fis = str(personaje.get("descripcion_fisica") or "").strip()
            adn_vis = str(personaje.get("adn_visual") or "").strip()
        else:
            desc_fis = str(getattr(personaje, "descripcion_fisica", None) or "").strip()
            adn_vis = str(getattr(personaje, "adn_visual", None) or "").strip()

    # Priorizar edad numérica explícita en descripcion_fisica -> adn_visual -> texto_extra
    fuentes_ordenadas = [f for f in (desc_fis, adn_vis, (texto_extra or "").strip()) if f]
    if not fuentes_ordenadas:
        return False

    for fuente in fuentes_ordenadas:
        for m_edad in _EDAD_NUMERICA_RE.finditer(fuente):
            raw_num = m_edad.group(1) or m_edad.group(2)
            if not raw_num:
                continue
            try:
                return int(raw_num) >= 45
            except Exception:
                continue

    texto_fisico = " ".join(fuentes_ordenadas).lower()
    return bool(_EDAD_MADURA_ANCIANA_RE.search(texto_fisico))


_MICRO_FACIAL_ADN_RE = re.compile(
    r"\b(?:oval|round|sharp|angular|heart-shaped|delicate|expressive|weathered|scarred|slender|small|large|bright|piercing|wide|almond|narrow|thick|thin|full|soft|determined|smiling|serious|freckled)?\s*"
    r"(?:face|eyes?|eyebrows?|eyelashes?|nose|nostrils?|lips?|mouth|freckles?|cheekbones?|cheeks?|chin|jawline|jaw|forehead|pupils?|iris|dimples?|wrinkles?|eyelids?)\b",
    flags=re.IGNORECASE,
)

_MICRO_FACIAL_CLAUSULA_RE = re.compile(
    r"\b(oval face|round face|sharp face|angular face|face|eyes?|eyebrows?|eyelashes?|nose|freckles?|lips?|cheekbones?|cheeks?|jawline|chin|pupils?|dimples?)\b",
    flags=re.IGNORECASE,
)


def recortar_en_limite_palabra(texto: str, max_chars: int) -> str:
    """
    Recorta `texto` a <= max_chars cortando SIEMPRE en límite de coma o espacio de palabra
    completa (NUNCA a mitad de palabra como 'headp'), eliminando paréntesis abiertos sin cerrar,
    preposiciones huérfanas y comas colgantes al final.
    """
    s = (texto or "").strip()
    if not s or max_chars <= 0:
        return ""
    if len(s) <= max_chars:
        return s.rstrip(" ,;:-")

    # Si habrá un paréntesis abierto sin cerrar dentro del recorte, reservar 1 char para ')'
    ventana_prev = s[:max_chars]
    necesita_cierre_par = ventana_prev.count("(") > ventana_prev.count(")")
    limite_efectivo = max(1, max_chars - 1) if necesita_cierre_par else max_chars

    ventana_ext = s[: limite_efectivo + 1]
    if len(ventana_ext) <= limite_efectivo or ventana_ext[-1].isspace() or ventana_ext[-1] in ",;.)]}":
        corte = s[:limite_efectivo]
    else:
        base = s[:limite_efectivo]
        idx_coma = base.rfind(",")
        idx_esp = base.rfind(" ")
        if idx_coma >= int(limite_efectivo * 0.55):
            corte = base[:idx_coma]
        elif idx_esp > 0:
            corte = base[:idx_esp]
        else:
            corte = base

    corte = corte.rstrip(" ,;:-(")
    corte = re.sub(
        r"\b(?:with|and|or|of|in|on|at|to|from|by|the|a|an|wearing)\s*$",
        "",
        corte,
        flags=re.IGNORECASE,
    ).strip(" ,;:-(")

    if corte.count("(") > corte.count(")"):
        ultimo_abre = corte.rfind("(")
        contenido_par = corte[ultimo_abre + 1 :].strip(" ,;:-")
        if contenido_par:
            corte = f"{corte.rstrip(' ,;:-')})"
        else:
            corte = corte[:ultimo_abre].rstrip(" ,;:-")

    return corte.strip(" ,;:-")


def _recortar_palabras_adn(texto: str, max_palabras: int) -> str:
    palabras = texto.split()
    if len(palabras) <= max_palabras:
        return texto.strip(" ,.;")
    recorte = " ".join(palabras[:max_palabras]).strip(" ,.;")
    # Evitar dejar preposición, artículo o paréntesis abierto colgando al final
    recorte = re.sub(r"\b(with|and|of|in|on|the|a|an|wearing)\s*$", "", recorte, flags=re.IGNORECASE).strip(" ,.;(")
    if recorte.count("(") > recorte.count(")"):
        ultimo_abre = recorte.rfind("(")
        contenido_par = recorte[ultimo_abre + 1 :].strip(" ,;:-")
        recorte = f"{recorte.rstrip(' ,;:-')})" if contenido_par else recorte[:ultimo_abre].rstrip(" ,;:-")
    return recorte


def filtrar_adn_por_encuadre(adn: str, encuadre: str) -> str:
    """
    Adapta el ADN visual de un personaje al tipo de encuadre para evitar que SDXL haga
    zoom facial indeseado en Planos Generales:
    - Gran Plano General (GPG) / Plano General (PG): elimina rasgos micro-faciales
      (oval face, eyes, nose, freckles, eyebrows, lips, eyelashes) y conserva silueta/edad,
      color/forma de pelo y prenda exterior principal (máx. 15 palabras).
    - Plano Entero (PE) / Plano Americano (PA): elimina micro-rasgos faciales y conserva
      pelo, ropa completa y edad/barba distintiva (máx. 20 palabras).
    - Plano Medio (PM) / Primer Plano (PP) / Primerísimo Primer Plano (PPP): mantiene
      el ADN facial completo.
    """
    limpio = (adn or "").strip()
    if not limpio:
        return ""

    enc_low = (encuadre or "").strip().lower()
    es_plano_cerrado_o_medio = any(
        k in enc_low
        for k in (
            "primerísimo", "primerisimo", "(ppp)", "extreme close",
            "primer plano", "(pp)", "close-up", "closeup",
            "plano medio", "(pm)", "(pmc)", "medium shot", "medium close",
            "detalle", "(pd)", "macro",
        )
    )
    if es_plano_cerrado_o_medio:
        return limpio

    es_plano_general = any(
        k in enc_low
        for k in ("gran plano general", "(gpg)", "plano general", "(pg)", "wide", "panorámic", "panoramic")
    )
    es_plano_cuerpo = any(
        k in enc_low
        for k in ("plano entero", "(pe)", "full body", "full shot", "plano americano", "(pa)", "3/4")
    )

    if not es_plano_general and not es_plano_cuerpo:
        return limpio

    # Filtrar cláusulas separadas por comas eliminando descriptores micro-faciales
    clausulas_filtradas: List[str] = []
    for seg in re.split(r"[,;]", limpio):
        s = seg.strip(" .")
        if not s:
            continue
        if _MICRO_FACIAL_CLAUSULA_RE.search(s):
            # Si la cláusula mezcla rasgos válidos (pelo/ropa/edad) con un rasgo facial ("boy with brown hair and green eyes"),
            # limpiar solo el subsegmento facial preservando el resto.
            sub_limpio = re.sub(
                r"(?:,\s*|\s+and\s+|\s+with\s+)?(?:[a-z]+\s+){0,2}"
                r"(?:oval face|round face|sharp face|angular face|eyes?|eyebrows?|eyelashes?|nose|freckles?|lips?|cheekbones?|jawline|chin|pupils?|dimples?)\b",
                "",
                s,
                flags=re.IGNORECASE,
            )
            sub_limpio = _MICRO_FACIAL_ADN_RE.sub("", sub_limpio)
            sub_limpio = re.sub(r"\bwith\s*(?:and\b)?\s*$", "", sub_limpio, flags=re.IGNORECASE)
            sub_limpio = re.sub(r"\s{2,}", " ", sub_limpio).strip(" ,.;-")
            if len(sub_limpio) >= 4 and not _MICRO_FACIAL_CLAUSULA_RE.search(sub_limpio):
                clausulas_filtradas.append(sub_limpio)
            continue
        clausulas_filtradas.append(s)

    if not clausulas_filtradas:
        # Fallback seguro: limpiar regex directamente sobre el texto completo
        fallback = _MICRO_FACIAL_ADN_RE.sub("", limpio)
        fallback = re.sub(r"\s*,\s*,+", ", ", fallback)
        fallback = re.sub(r"\s{2,}", " ", fallback).strip(" ,.;")
        clausulas_filtradas = [fallback] if fallback else [limpio]

    unido = ", ".join(clausulas_filtradas)
    max_pal = 15 if es_plano_general else 20
    return _recortar_palabras_adn(unido, max_palabras=max_pal)


def cargar_biblias() -> Dict[str, Any]:
    """Carga de forma canónica las 25 Biblias de Estilo desde style_bibles.json."""
    if not JSON_FILE.exists():
        return {}
    try:
        with open(JSON_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception as e:
        print(f"⚠️ Error cargando style_bibles.json: {e}")
        return {}


STYLE_BIBLES: Dict[str, Any] = cargar_biblias()

NARRATIVE_TONES_BY_STYLE: Dict[str, str] = {
    "shonen_legendario": "Aventura épica de superación, camaradería, batallas dinámicas, descubrimiento de poder y determinación inquebrantable.",
    "fantasia_oscura": "Fantasía oscura medieval visceral (fortalezas de piedra, antorchas, acero y hechicería ancestral; prohibida tecnología moderna), tragedia despiadada, supervivencia al límite, horrores ancestrales y alto coste moral.",
    "cyberpunk_209X": "Ciencia ficción ciberpunk distópica, megacorporaciones opresivas, lluvia de neón, identidad humana frente a la máquina y conspiración urbana.",
    "anime_pastoral": "Aventura poética y nostálgica, naturaleza viva, magia sutil, crecimiento emocional y calidez humana.",
    "mecha_clasico": "Ciencia ficción bélica con robots gigantes, presión psicológica en pilotos jóvenes, estrategia militar y amenaza existencial.",
    "gotico_vampirico": "Horror gótico estilizado, cazadores nocturnos, linajes vampíricos, catedrales en llamas y violencia teatral.",
    "jidaigeki_samurai": "Drama histórico japonés del periodo Edo (arquitectura de madera, papel shoji, katanas y linternas de aceite; prohibida tecnología moderna), código de honor samurái, duelos precisos, venganza y redención.",
    "shojo_mistico": "Fantasía romántica y mágica, lazos emocionales intensos, destinos entrelazados y lirismo simbólico.",
    "seinen_psicologico": "Thriller psicológico adulto, suspense cerebral, dilemas morales oscuros, investigación meticulosa y tensión emocional contenida.",
    "cosmos_mitologico": "Epopeya heroica mitológica, armaduras legendarias, sacrificios nobles y combates cósmicos.",
    "belleza_melancolica": "Drama íntimo y poético de posguerra, cicatrices emocionales, memoria epistolar y reconstrucción personal.",
    "isekai_fantasia": "Alta fantasía moderna, viaje contemplativo o aventura mágica, gremios, memoria ancestral y compañerismo.",
    "kodomo_aventura": "Aventura juvenil alegre y luminosa, amistad sincera, descubrimiento fantástico y humor blanco.",
    "mortadela_y_salchichon": "Sátira costumbrista ibérica, caricatura exagerada, tinta viva, humor absurdo, slapstick trepidante, equívocos cotidianos, persecuciones cómicas y personajes castizos estrafalarios de tebeo satírico clásico.",
    "humor_bruguera": "Sátira costumbrista ibérica, caricatura exagerada, tinta viva, humor absurdo, slapstick trepidante, equívocos cotidianos, persecuciones cómicas y personajes castizos estrafalarios de tebeo satírico clásico.",
    "superperez": "Parodia satírica de superhéroes urbanos en clave costumbrista española, burocracia absurda, humor cotidiano y aventuras disparatadas.",
    "el_capitan_rayo": "Aventura histórica caballeresca clásica en la Edad Media europea (castillos de piedra, veleros de madera y espadas; prohibida tecnología moderna), gestas medievales, nobleza, camaradería leal y combates heroicos.",
    "galos_y_druidas": "Comedia histórica de aventuras europeo-galas en la Antigüedad clásica (aldeas galas, campamentos romanos y barcos de madera; prohibida tecnología moderna como escaleras mecánicas o robots), ingenio frente a imperios, pócimas, sátira amable y trifulcas cómicas.",
    "bande_dessinee_gala": "Comedia histórica de aventuras europeo-galas en la Antigüedad clásica (aldeas galas, campamentos romanos y barcos de madera; prohibida tecnología moderna como escaleras mecánicas o robots), ingenio frente a imperios, pócimas, sátira amable y trifulcas cómicas.",
    "franco_belga": "Aventura de investigación y misterio en línea clara europea, periodismo, expediciones internacionales e intriga elegante.",
    "indie_underground": "Relato urbano introspectivo y mordaz, antihéroes cotidianos, ironía desencantada y realismo crudo.",
    "hero_vintage_modern": "Cómic clásico de superhéroes con dilemas personales, responsabilidad, acción acrobática y villanos icónicos.",
    "vigilante_nocturno": "Novela negra detectivesca urbana, vigilantes atormentados, corrupción callejera y atmósfera nocturna bajo la lluvia.",
    "reloj_del_juicio": "Deconstrucción realista y política de héroes, conspiración moralmente ambigua y tensión histórica crepuscular.",
    "heroe_miltru": "Acción superheroica moderna visceral y contundente, legado familiar, giros brutales y madurez a golpes.",
    "barabaros": "Fantasía heroica pulp cruda y salvaje (Espada y Brujería en antigüedad mítica de ruinas ciclópeas, bronce, acero y antorchas; prohibida tecnología moderna), reinos primigenios, ruinas malditas, hechicería oscura y supervivencia implacable.",
    "us_vintage": "Aventura pulp cósmica de la Edad de Oro, ciencia prodigiosa, héroes monumentales y amenazas titánicas.",
}


def get_narrative_tone(style_id: Optional[str]) -> str:
    """
    Devuelve una guía concisa de tono narrativo y ambientación coherente con el estilo visual del proyecto.
    """
    clean_id = _limpiar_id(style_id)
    if clean_id in NARRATIVE_TONES_BY_STYLE:
        return NARRATIVE_TONES_BY_STYLE[clean_id]
    if clean_id:
        for key, desc in NARRATIVE_TONES_BY_STYLE.items():
            if key in clean_id or clean_id in key:
                return desc
    bible = get_style_bible(style_id)
    if bible:
        nombre = bible.get("nombre_oficial") or clean_id or "Estilo propio"
        ref = bible.get("referencia_cultural") or ""
        atm = bible.get("atmosphere_backgrounds") or ""
        partes = [p for p in [nombre, ref, atm] if p]
        if partes:
            return f"Narrativa fiel a la identidad visual de {partes[0]} ({'; '.join(partes[1:2])})."
    return "Narrativa gráfica cinematográfica con identidad visual coherente, personajes concretos y tensión dramática clara."


def _limpiar_id(style_id: Optional[str]) -> str:
    """Normaliza identificadores eliminando prefijos de UI."""
    if not style_id:
        return ""
    clean_id = style_id.strip().lower()
    for prefix in ["legendario_", "aleatorio_", "preset_", "style_"]:
        if clean_id.startswith(prefix):
            clean_id = clean_id[len(prefix):]
    return clean_id


def _obtener_entrada_registro(clean_id: str) -> Optional[Dict[str, Any]]:
    """Busca un estilo en mep_styles_registry.json (sin depender del orden de imports)."""
    if not clean_id:
        return None
    try:
        from services.image_generator import obtener_styles_registro
        registro = obtener_styles_registro()
        if isinstance(registro, dict) and clean_id in registro:
            return registro[clean_id]
    except Exception:
        pass

    # Respaldo directo leyendo el JSON del Lab o frontend/public/comfyui
    for ruta in [
        MEP_LAB_DIR / "mep_styles_registry.json",
        REPO_ROOT / "frontend" / "public" / "comfyui" / "mep_styles_registry.json",
    ]:
        if ruta.exists():
            try:
                with open(ruta, "r", encoding="utf-8-sig") as f:
                    reg = json.load(f)
                    if isinstance(reg, dict) and clean_id in reg:
                        return reg[clean_id]
            except Exception:
                continue
    return None


def es_estilo_propio(style_id: Optional[str]) -> bool:
    """Determina si el style_id corresponde a un estilo propio/privado."""
    clean_id = _limpiar_id(style_id)
    if not clean_id:
        return False
    if clean_id in ("propio", "raices_de_ceniza"):
        return True
    reg = _obtener_entrada_registro(clean_id)
    if reg:
        if bool(reg.get("is_private")) or reg.get("category") in ("custom", "estilo_propio"):
            return True
    return False


def _obtener_referencias_estilo_propio(clean_id: str, reg: Optional[Dict[str, Any]] = None) -> List[str]:
    """Obtiene las 2 referencias de estilo propio desde uploads/style_refs/<id>/ o MEP_LoRA_Lab/style_refs/<id>/."""
    if not clean_id or clean_id == "propio":
        return []

    exts = (".png", ".jpg", ".jpeg", ".webp")
    candidatos_locales = [
        Path("uploads/style_refs") / clean_id,
        BACKEND_DIR / "uploads" / "style_refs" / clean_id,
        REPO_ROOT / "uploads" / "style_refs" / clean_id,
    ]
    for carpeta in candidatos_locales:
        if carpeta.exists() and carpeta.is_dir():
            archivos = [f for f in sorted(carpeta.iterdir()) if f.is_file() and f.suffix.lower() in exts]
            if archivos:
                return [f"/uploads/style_refs/{clean_id}/{f.name}" for f in archivos[:2]]

    lab_refs = MEP_LAB_DIR / "style_refs" / clean_id
    try:
        if lab_refs.exists() and lab_refs.is_dir():
            archivos = [f for f in sorted(lab_refs.iterdir()) if f.is_file() and f.suffix.lower() in exts]
            if archivos:
                destino = Path("uploads/style_refs") / clean_id
                try:
                    destino.mkdir(parents=True, exist_ok=True)
                    for f in archivos[:2]:
                        if not (destino / f.name).exists():
                            shutil.copy2(f, destino / f.name)
                except Exception:
                    pass
                return [f"/uploads/style_refs/{clean_id}/{f.name}" for f in archivos[:2]]
    except Exception:
        pass

    if reg and isinstance(reg.get("preview_refs"), list) and reg["preview_refs"]:
        return list(reg["preview_refs"])[:2]

    return []


def _construir_biblia_propia(clean_id: str, reg: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Construye la ficha de metadatos real para un estilo propio sin contaminar con Bruguera."""
    if clean_id == "propio":
        return {
            "id": "propio",
            "nombre_oficial": "Estilo Propio",
            "referencia_cultural": "Estilo Personalizado del Autor",
            "category": "custom",
            "is_private": True,
            "trigger_word": "",
            "positive_prefix": "",
            "prompt_tokens": "",
            "referencias": [],
        }

    reg = reg or {}
    nombre_limpio = (
        reg.get("nombre")
        or reg.get("project_name")
        or clean_id.replace("_", " ").title()
    )
    trigger_word = (reg.get("trigger_word") or f"mep_{clean_id}_style").strip()
    positive_prefix = (reg.get("positive_prefix") or "").strip()

    if positive_prefix:
        if trigger_word and trigger_word.lower() not in positive_prefix.lower():
            prompt_tokens = f"{trigger_word}, {positive_prefix}"
        else:
            prompt_tokens = positive_prefix
    else:
        prompt_tokens = trigger_word

    referencias = _obtener_referencias_estilo_propio(clean_id, reg=reg)

    return {
        "id": clean_id,
        "nombre_oficial": nombre_limpio,
        "referencia_cultural": f"Estilo Propio ({nombre_limpio})",
        "category": reg.get("category") or "custom",
        "is_private": True,
        "trigger_word": trigger_word,
        "positive_prefix": positive_prefix,
        "negative_prompt": (reg.get("negative_prompt") or "").strip(),
        "prompt_tokens": prompt_tokens,
        "referencias": referencias,
    }


def get_style_bible(style_id: Optional[str]) -> Dict[str, Any]:
    """
    Retorna la ficha técnica de la Biblia de Estilo correspondiente.
    Si style_id es 'propio' o un estilo propio/privado en mep_styles_registry.json,
    NUNCA cae en el fallback de 'mortadela_y_salchichon'.
    """
    clean_id = _limpiar_id(style_id)

    if clean_id == "propio":
        return _construir_biblia_propia("propio")

    # 1. Comprobar primero estilos propios/privados en mep_styles_registry.json
    reg = _obtener_entrada_registro(clean_id)
    if reg and (bool(reg.get("is_private")) or clean_id == "raices_de_ceniza" or reg.get("category") in ("custom", "estilo_propio")):
        return _construir_biblia_propia(clean_id, reg=reg)

    if clean_id == "raices_de_ceniza":
        return _construir_biblia_propia(clean_id, reg=reg)

    # 2. Coincidencia exacta (o alias canónico) en las 25 Biblias Legendarias
    _alias_biblias = {
        "humor_bruguera": "mortadela_y_salchichon",
    }
    clave_biblia = _alias_biblias.get(clean_id, clean_id)
    if clave_biblia and clave_biblia in STYLE_BIBLES:
        res = dict(STYLE_BIBLES[clave_biblia])
        res.setdefault("tono_narrativo", NARRATIVE_TONES_BY_STYLE.get(clean_id) or NARRATIVE_TONES_BY_STYLE.get(clave_biblia, ""))
        return res

    # 3. Coincidencia parcial en las 25 Biblias Legendarias (solo si clean_id no está vacío)
    if clean_id:
        for k, v in STYLE_BIBLES.items():
            if k in clean_id or clean_id in k:
                res = dict(v)
                res.setdefault("tono_narrativo", NARRATIVE_TONES_BY_STYLE.get(k, ""))
                return res
        # Si es un estilo custom/desconocido no presente en las 25 biblias, devolver metadatos propios limpios
        return _construir_biblia_propia(clean_id, reg=reg)

    return {}


def get_style_tokens(style_id: Optional[str]) -> str:
    """Retorna la cadena consolidada de tokens visuales para el estilo indicado (sin fallback a Bruguera en estilos propios)."""
    clean_id = _limpiar_id(style_id)
    bible = get_style_bible(style_id)
    if "prompt_tokens" in bible:
        return bible["prompt_tokens"]
    if not clean_id or clean_id == "propio":
        return ""
    return "classic comic illustration, thick ink lines, clean flat colors, dynamic comic panel"


def get_style_negative_tokens(style_id: Optional[str]) -> str:
    """Retorna los negative_tokens específicos del estilo para evitar derivas (ej. cómic occidental o pintura 3D en anime)."""
    clean_id = _limpiar_id(style_id)
    bible = get_style_bible(style_id)
    neg = (bible.get("negative_tokens") or bible.get("negative_prompt") or "").strip()
    if neg:
        return neg
    if clean_id in ESTILOS_ANIME_SIN_DERIVA_OCCIDENTAL:
        return ANIME_ANTI_WESTERN_NEGATIVE
    return ""


def estilo_tiene_lora_real(clave_estilo: Optional[str]) -> bool:
    """
    Determina si un estilo cuenta con un LoRA propio real entrenado y activo
    (ej. 'raices_de_ceniza' o un estilo custom con archivo .safetensors existente en disco
    y recommended_strength > 0).
    Los estilos Legendarios/Aleatorios del catálogo base NO usan triggers fantasma 'mep_<id>_style'.
    """
    clean_id = _limpiar_id(clave_estilo)
    if not clean_id or clean_id == "propio":
        return False

    reg = _obtener_entrada_registro(clean_id) or {}
    lora_name = (reg.get("lora_filename") or reg.get("lora_file") or "").strip()
    try:
        strength_rec = float(reg.get("recommended_strength", 0.65)) if reg else 0.0
    except Exception:
        strength_rec = 0.0

    # Caso canónico: estilo propio privado 'raices_de_ceniza' (LoRA entrenado real)
    if clean_id == "raices_de_ceniza":
        return bool(lora_name or True) and strength_rec >= 0.0

    # Estilos legendarios del catálogo base: solo devolver True si no pertenecen a STYLE_BIBLES
    # (los estilos Legendarios/Aleatorios usan sus style_tokens descriptivos reales, nunca triggers fantasma)
    if clean_id in STYLE_BIBLES:
        return False

    if not lora_name or strength_rec <= 0.0:
        return False

    comfy_loras_dir = Path(r"C:\Users\titou\StabilityMatrix\Data\Packages\ComfyUI\models\loras")
    mep_loras_dir = MEP_LAB_DIR / "loras"
    try:
        if (comfy_loras_dir / lora_name).exists() or (mep_loras_dir / lora_name).exists():
            return True
    except Exception:
        pass
    return False


def es_trigger_fantasma_estilo(token: Optional[str], clave_estilo: Optional[str] = None) -> bool:
    """Detecta tokens fantasma tipo 'mep_<estilo>_style' para estilos sin LoRA real."""
    if not token or not isinstance(token, str):
        return False
    low = token.strip().lower()
    m = re.fullmatch(r"mep_([a-z0-9_]+)_style", low)
    if not m:
        return False
    id_en_token = m.group(1)
    if estilo_tiene_lora_real(id_en_token):
        return False
    return True


def obtener_prefijo_estilo_sdxl(clave_estilo: Optional[str]) -> str:
    """
    Helper único y canónico para obtener el prefijo de estilo que encabeza cualquier prompt SDXL:
    - Si el estilo tiene un LoRA propio real (ej. 'raices_de_ceniza'), devuelve su trigger real
      (ej. 'mep_raices_de_ceniza_style') + positive_prefix si existe.
    - Si el estilo NO tiene LoRA (estilos Legendarios / Aleatorios como 'gotico_vampirico',
      'isekai_fantasia', 'barabaros', etc.), devuelve directamente los style_tokens descriptivos
      reales de style_bibles.json y NUNCA un trigger fantasma 'mep_<id>_style'.
    """
    clean_id = _limpiar_id(clave_estilo)
    if not clean_id or clean_id == "propio":
        return ""

    if estilo_tiene_lora_real(clean_id):
        reg = _obtener_entrada_registro(clean_id) or {}
        biblia = get_style_bible(clean_id) or {}
        trigger = (reg.get("trigger_word") or biblia.get("trigger_word") or f"mep_{clean_id}_style").strip()
        pos_prefix = (reg.get("positive_prefix") or biblia.get("positive_prefix") or "").strip()
        if pos_prefix:
            if trigger.lower() in pos_prefix.lower():
                return pos_prefix
            return f"{trigger}, {pos_prefix}"
        return trigger

    # Sin LoRA real: devolver style_tokens descriptivos reales (eliminando cualquier trigger fantasma residual)
    tokens = get_style_tokens(clean_id) or ""
    partes = [
        p.strip()
        for p in tokens.split(",")
        if p.strip() and not es_trigger_fantasma_estilo(p.strip(), clean_id)
    ]
    return ", ".join(partes)


def _recopilar_clausulas_estilo_conocidas() -> frozenset:
    """Construye el conjunto normalizado de todas las cláusulas de estilo conocidas de style_bibles.json."""
    clausulas = set()
    for biblia in STYLE_BIBLES.values():
        if not isinstance(biblia, dict):
            continue
        toks = biblia.get("prompt_tokens") or ""
        if isinstance(toks, str):
            for seg in toks.split(","):
                s = seg.strip().lower()
                if len(s) >= 8:
                    clausulas.add(s)
    return frozenset(clausulas)


_CLAUSULAS_ESTILO_CONOCIDAS = _recopilar_clausulas_estilo_conocidas()

_TAGS_SUJETO_DUPLICABLES = frozenset({
    "1boy",
    "1girl",
    "2boys",
    "2girls",
    "solo",
    "single character",
    "solo male character",
    "solo female character",
    "solo character portrait",
})

_PATRON_ESTILO_GENERICO_DECADA = re.compile(
    r"^(?:classic|vintage|retro|modern|masterpiece|dark|ethereal|gritty|historical|psychological|ultra-detailed|franco-belgian|indie)\s+"
    r"(?:19[56789]0s\s+)?[a-z0-9\s&-]{2,45}\b(?:art\s+style|illustration\s+style|manga\s+art\s+style|comic\s+book\s+(?:art\s+)?style|comic\s+art(?:\s+style)?|anime\s+art\s+style)$",
    flags=re.IGNORECASE,
)

_PATRON_TRIGGER_MEP = re.compile(r"^mep_[a-z0-9_]+_style$", flags=re.IGNORECASE)
_PATRON_SOLO_PORTRAIT_OF = re.compile(r"^solo\s+character\s+portrait\s+of\s+[^,]+$", flags=re.IGNORECASE)


def normalizar_prompt_sdxl(prefijo_estilo: str, tags_sujeto: str, cuerpo: str) -> str:
    """
    Compilador 100 % idempotente para prompts SDXL:
    - Elimina del `cuerpo` cualquier aparición previa de `prefijo_estilo`, de cualquier otro
      `style_tokens` conocido de style_bibles.json, de triggers `mep_*_style` y de tags
      duplicados de conteo/género (`1boy`, `1girl`, `solo male character`, `solo female character`,
      `solo character portrait of ...`).
    - Deduplica cláusulas separadas por comas (insensible a mayúsculas) preservando el orden
      exacto: `<prefijo_estilo>, <tags_sujeto>, <cuerpo limpio>`.
    - Llamarla N veces seguidas con su propia salida produce un resultado 100 % idéntico.
    """
    pref_segs = [s.strip() for s in (prefijo_estilo or "").split(",") if s.strip()]
    subj_segs = [s.strip() for s in (tags_sujeto or "").split(",") if s.strip()]

    pref_set = {s.lower() for s in pref_segs}
    subj_set = {s.lower() for s in subj_segs}
    tiene_portrait_en_sujeto = any(
        _PATRON_SOLO_PORTRAIT_OF.match(s) or s.lower().startswith("solo character portrait")
        for s in subj_segs
    )
    tiene_genero_en_sujeto = any(
        s.lower() in ("1boy", "1girl", "solo male character", "solo female character")
        for s in subj_segs
    )

    cuerpo_limpio_segs: List[str] = []
    for raw_seg in (cuerpo or "").split(","):
        seg = raw_seg.strip()
        if not seg:
            continue
        low = seg.lower()
        # 1. Eliminar triggers mep_*_style y estilos conocidos/previos dentro del cuerpo
        if _PATRON_TRIGGER_MEP.match(low):
            continue
        if low in pref_set or low in _CLAUSULAS_ESTILO_CONOCIDAS:
            continue
        if _PATRON_ESTILO_GENERICO_DECADA.match(seg):
            continue
        # 2. Eliminar tags duplicados de conteo/género/retrato
        if low in subj_set:
            continue
        if tiene_genero_en_sujeto and low in _TAGS_SUJETO_DUPLICABLES:
            continue
        if tiene_portrait_en_sujeto and _PATRON_SOLO_PORTRAIT_OF.match(seg):
            continue
        # Si un segmento arranca por "solo character portrait of X" pegado a texto sin coma, recortar solo si ya está en tags_sujeto
        if tiene_portrait_en_sujeto and low.startswith("solo character portrait of "):
            continue
        cuerpo_limpio_segs.append(seg)

    # Ensamblar en el orden canónico y deduplicar globalmente (insensible a mayúsculas)
    final_segs: List[str] = []
    vistos = set()
    for seg in (*pref_segs, *subj_segs, *cuerpo_limpio_segs):
        clean = seg.strip(" ,.")
        if not clean:
            continue
        clave = re.sub(r"\s+", " ", clean.lower())
        if clave in vistos:
            continue
        vistos.add(clave)
        final_segs.append(clean)

    return ", ".join(final_segs)


def get_style_reference_images(style_id: Optional[str]) -> List[str]:
    """
    Retorna la lista de URLs de imágenes de muestra:
    - Para estilos propios: las 2 referencias de uploads/style_refs/{clean_id}/ (o MEP_LoRA_Lab/style_refs/{clean_id}/).
    - Para estilos legendarios: backend/data/style_references/{clean_id}/ servidas desde /assets/style_references/.
    Nunca cae en 'mortadela_y_salchichon' cuando style_id es propio o vacío.
    """
    clean_id = _limpiar_id(style_id)
    if not clean_id or clean_id == "propio":
        return []

    reg = _obtener_entrada_registro(clean_id)
    if es_estilo_propio(clean_id):
        return _obtener_referencias_estilo_propio(clean_id, reg=reg)

    folder = REFS_DIR / clean_id
    if not folder.exists():
        # Búsqueda por coincidencia parcial de directorio solo para legendarios
        if REFS_DIR.exists():
            for sub in REFS_DIR.iterdir():
                if sub.is_dir() and (sub.name in clean_id or clean_id in sub.name):
                    folder = sub
                    clean_id = sub.name
                    break
            else:
                # Comprobar también por si existen referencias de estilo propio
                return _obtener_referencias_estilo_propio(clean_id, reg=reg)
        else:
            return _obtener_referencias_estilo_propio(clean_id, reg=reg)

    imagenes = []
    for f in sorted(folder.iterdir()):
        if f.is_file() and f.suffix.lower() in [".webp", ".png", ".jpg", ".jpeg"]:
            imagenes.append(f"/assets/style_references/{clean_id}/{f.name}")

    return imagenes
