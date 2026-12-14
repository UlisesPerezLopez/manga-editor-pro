# text_engine.py
# Motor textual unificado y modular para MEP — Manga Editor Pro.
# Soporta:
# 1. Modo 'local': Inferencia local con Ollama (Qwen 2.5 7B/14B) en http://127.0.0.1:11434
# 2. Modo 'cloud_free': Endpoints públicos/gratuitos sin coste con respuesta JSON estructurada
# 3. Resiliencia total y fallback sintético ante errores 503/429 y desconexión externa.

import os
import json
import re
import random
import time
import asyncio
from typing import Optional, List, Dict, Any
from pathlib import Path
import httpx
from dotenv import load_dotenv

env_path = Path(__file__).resolve().parent.parent / ".env"
load_dotenv(dotenv_path=env_path)
load_dotenv()

# Configuración de endpoints y modelos (Local-First con Ollama)
OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434").rstrip("/")
OLLAMA_MODEL_PRIMARY = os.getenv("OLLAMA_MODEL_PRIMARY", "qwen3:14b")
OLLAMA_MODEL_SECONDARY = os.getenv("OLLAMA_MODEL_SECONDARY", "gemma3:12b")
OLLAMA_MODEL_FAST = os.getenv("OLLAMA_MODEL_FAST", "phi4-mini:latest")
OLLAMA_MODEL_TEXT = OLLAMA_MODEL_PRIMARY
POLLINATIONS_TEXT_URL = os.getenv("POLLINATIONS_TEXT_URL", "https://text.pollinations.ai").rstrip("/")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()


def _limpiar_json(texto: str) -> str:
    """Elimina etiquetas <think>...</think> y extrae/normaliza bloques JSON dentro de respuestas de modelos."""
    if not texto:
        return "{}"

    # Limpieza obligatoria de bloques de razonamiento (<think>...</think>)
    texto = re.sub(r'<think>.*?</think>', '', texto, flags=re.DOTALL).strip()

    # Buscar bloque delimitado por ```json ... ```
    match = re.search(r'```(?:json)?\s*([\s\S]*?)\s*```', texto, re.IGNORECASE)
    if match:
        texto = match.group(1)

    texto = texto.strip()

    # Si contiene llaves o corchetes JSON, extraer el bloque principal
    inicio_obj = texto.find('{')
    inicio_arr = texto.find('[')
    if inicio_arr != -1 and (inicio_obj == -1 or inicio_arr < inicio_obj):
        fin_arr = texto.rfind(']')
        if fin_arr != -1 and fin_arr > inicio_arr:
            texto = texto[inicio_arr:fin_arr + 1]
    elif inicio_obj != -1:
        fin_obj = texto.rfind('}')
        if fin_obj != -1 and fin_obj > inicio_obj:
            texto = texto[inicio_obj:fin_obj + 1]

    # Eliminar posibles comas colgantes antes de llaves o corchetes de cierre
    texto = re.sub(r',\s*([\}\]])', r'\1', texto)
    return texto


def _escapar_saltos_en_strings_json(texto: str) -> str:
    """Escapa saltos de línea y tabuladores crudos dentro de cadenas JSON."""
    resultado: List[str] = []
    en_cadena = False
    escapado = False
    for ch in texto:
        if escapado:
            resultado.append(ch)
            escapado = False
            continue
        if ch == '\\':
            resultado.append(ch)
            if en_cadena:
                escapado = True
            continue
        if ch == '"':
            en_cadena = not en_cadena
            resultado.append(ch)
            continue
        if en_cadena:
            if ch == '\n':
                resultado.append('\\n')
                continue
            if ch == '\r':
                continue
            if ch == '\t':
                resultado.append('\\t')
                continue
        resultado.append(ch)
    return ''.join(resultado)


def _cerrar_json_truncado(texto: str) -> str:
    """Repara un JSON cortado a mitad de stream cerrando cadenas, objetos y arrays abiertos."""
    s = texto.strip()
    if not s:
        return "{}"

    pila: List[str] = []
    en_cadena = False
    escapado = False
    for ch in s:
        if escapado:
            escapado = False
            continue
        if ch == '\\':
            if en_cadena:
                escapado = True
            continue
        if ch == '"':
            en_cadena = not en_cadena
            continue
        if not en_cadena:
            if ch in '{[':
                pila.append('}' if ch == '{' else ']')
            elif ch in '}]' and pila and pila[-1] == ch:
                pila.pop()

    reparado = s
    if en_cadena:
        if reparado.endswith('\\'):
            reparado = reparado[:-1]
        reparado += '"'

    # Limpiar fragmentos truncados justo al final (p. ej. `,"clave":` o `,`)
    reparado = re.sub(r',\s*"[^"]*"\s*:\s*$', '', reparado)
    reparado = re.sub(r',\s*"[^"]*"\s*$', '', reparado)
    reparado = re.sub(r'[:,]\s*$', '', reparado)
    reparado = re.sub(r',\s*([\}\]])', r'\1', reparado)

    # Recalcular la pila tras la poda final
    pila_final: List[str] = []
    en_cadena = False
    escapado = False
    for ch in reparado:
        if escapado:
            escapado = False
            continue
        if ch == '\\':
            if en_cadena:
                escapado = True
            continue
        if ch == '"':
            en_cadena = not en_cadena
            continue
        if not en_cadena:
            if ch in '{[':
                pila_final.append('}' if ch == '{' else ']')
            elif ch in '}]' and pila_final and pila_final[-1] == ch:
                pila_final.pop()

    if pila_final:
        reparado += ''.join(reversed(pila_final))
    return reparado


def _reparar_y_parsear_json(raw_texto: str) -> Any:
    """
    Limpia markdown/<think>, escapa saltos crudos dentro de strings, elimina comas
    colgantes y repara cortes mid-stream antes de parsear JSON.
    """
    if not raw_texto or not isinstance(raw_texto, str):
        raise ValueError("Respuesta JSON vacía.")

    texto = re.sub(r'<think>.*?</think>', '', raw_texto, flags=re.DOTALL).strip()
    # Si un bloque <think> quedó abierto por corte, eliminarlo también
    texto = re.sub(r'<think>[\s\S]*$', '', texto).strip()

    # Extraer bloque dentro de ```json ... ``` (cerrado o abierto por truncamiento)
    match_cerrado = re.search(r'```(?:json)?\s*([\s\S]*?)\s*```', texto, re.IGNORECASE)
    if match_cerrado:
        texto = match_cerrado.group(1).strip()
    else:
        match_abierto = re.search(r'```(?:json)?\s*([\s\S]+)$', texto, re.IGNORECASE)
        if match_abierto:
            texto = match_abierto.group(1).strip()

    inicio_obj = texto.find('{')
    inicio_arr = texto.find('[')
    if inicio_arr != -1 and (inicio_obj == -1 or inicio_arr < inicio_obj):
        texto = texto[inicio_arr:]
    elif inicio_obj != -1:
        texto = texto[inicio_obj:]

    candidato_base = _escapar_saltos_en_strings_json(texto)
    candidato_base = re.sub(r',\s*([\}\]])', r'\1', candidato_base).strip()

    # Intento 1: parseo directo tras limpieza básica
    try:
        return json.loads(candidato_base)
    except Exception:
        pass

    # Intento 2: recortar basura tras la última llave/corchete de cierre
    candidato_recortado = _limpiar_json(candidato_base)
    try:
        return json.loads(candidato_recortado)
    except Exception:
        pass

    # Intento 3: cerrar estructuras truncadas mid-stream
    candidato_cerrado = _cerrar_json_truncado(candidato_base)
    try:
        return json.loads(candidato_cerrado)
    except Exception:
        pass

    # Intento 4: retroceder progresivamente hasta el último objeto/coma válido y cerrar
    pos = len(candidato_base)
    for _ in range(8):
        idx_corte = max(
            candidato_base.rfind('},', 0, pos),
            candidato_base.rfind('],', 0, pos),
            candidato_base.rfind(',', 0, pos),
        )
        if idx_corte <= 0:
            break
        parcial = candidato_base[:idx_corte]
        if candidato_base[idx_corte:idx_corte + 2] in ('},', '],'):
            parcial = candidato_base[:idx_corte + 1]
        pos = idx_corte
        try:
            return json.loads(_cerrar_json_truncado(parcial))
        except Exception:
            continue

    # Último intento para propagar el error original de json.loads con detalle útil
    return json.loads(candidato_cerrado)


_PLANOS_CANONICOS_MAP: Dict[str, str] = {
    "gran plano general": "Gran plano general",
    "plano panoramico": "Gran plano general",
    "plano panorámico": "Gran plano general",
    "plano general": "Plano general",
    "plano entero": "Plano entero",
    "plano americano": "Plano americano",
    "plano medio corto": "Plano medio corto",
    "plano medio": "Plano medio",
    "primerisimo primer plano": "Primerísimo primer plano",
    "primerísimo primer plano": "Primerísimo primer plano",
    "primer plano": "Primer plano",
    "plano detalle": "Plano detalle",
    "contrapicado": "Contrapicado",
    "plano contrapicado": "Contrapicado",
    "picado": "Picado",
    "plano picado": "Picado",
    "plano cenital": "Plano cenital",
    "cenital": "Plano cenital",
    "plano nadir": "Plano nadir",
    "nadir": "Plano nadir",
    "plano holandes": "Plano holandés",
    "plano holandés": "Plano holandés",
    "plano holandés / aberrante": "Plano holandés",
    "plano holandes / aberrante": "Plano holandés",
}

_PATRON_PREFIJO_PLANO_VINETA = re.compile(
    r"^\s*(Gran plano general|Plano general|Plano entero|Plano americano|Plano medio corto|"
    r"Plano medio|Primer[íi]simo primer plano|Primer plano|Plano detalle|Plano contrapicado|"
    r"Contrapicado|Plano picado|Picado|Plano cenital|Plano nadir|Plano holand[ée]s(?:\s*/\s*aberrante)?)"
    r"\s*:\s*",
    flags=re.IGNORECASE,
)


def _normalizar_nombre_plano(valor: Optional[str]) -> str:
    """Devuelve el nombre canónico del plano de cámara o cadena vacía si no se reconoce."""
    if not valor or not isinstance(valor, str):
        return ""
    limpio = re.sub(r"\s+", " ", valor.strip())
    if not limpio:
        return ""
    clave = limpio.lower()
    if clave in _PLANOS_CANONICOS_MAP:
        return _PLANOS_CANONICOS_MAP[clave]
    return limpio[0].upper() + limpio[1:]


def _extraer_y_normalizar_plano_vineta(vineta: dict) -> dict:
    """
    Sincroniza los campos `plano` y `angulo_camara` de una viñeta y limpia cualquier
    prefijo redundante de cámara al inicio de `descripcion_visual` (ej. 'Contrapicado: ...').
    """
    if not isinstance(vineta, dict):
        return vineta

    resultado = dict(vineta)
    desc = str(resultado.get("descripcion_visual") or "").strip()
    plano_actual = _normalizar_nombre_plano(
        resultado.get("plano") or resultado.get("angulo_camara") or ""
    )

    plano_extraido = ""
    if desc:
        match = _PATRON_PREFIJO_PLANO_VINETA.match(desc)
        if match:
            plano_extraido = _normalizar_nombre_plano(match.group(1))
            desc = desc[match.end():].strip()
            resultado["descripcion_visual"] = desc

    if plano_extraido and (
        not plano_actual
        or plano_actual.lower() in ("plano general", "plano medio")
        or plano_actual.lower() != plano_extraido.lower()
    ):
        plano_final = plano_extraido
    elif plano_actual:
        plano_final = plano_actual
    else:
        plano_final = "Plano general"

    resultado["plano"] = plano_final
    resultado["angulo_camara"] = plano_final
    return resultado


_HTML_TAG_RE = re.compile(
    r"</?(?:p|br|div|span|b|strong|i|em|u|s|ul|ol|li|h[1-6]|a|img|pre|code|"
    r"blockquote|table|tr|td|th|hr|small|sup|sub|mark|section|article|header|footer|think)\b[^>]*>",
    flags=re.IGNORECASE,
)


def limpiar_html_texto(texto: Any) -> str:
    """
    Elimina etiquetas HTML literales (<p>, </p>, <br>, <b>, etc.) y corchetes angulares
    huérfanos (`<` / `>`) tanto al inicio/final de línea como en mitad de párrafo (ej. '.<El secreto...').
    """
    if not isinstance(texto, str):
        return "" if texto is None else str(texto)
    s = texto
    s = re.sub(r"</p>\s*<p[^>]*>", "\n\n", s, flags=re.IGNORECASE)
    s = re.sub(r"<br\s*/?>", "\n", s, flags=re.IGNORECASE)
    s = _HTML_TAG_RE.sub("", s)
    # Limpiar etiquetas incompletas o corchetes angulares huérfanos al inicio, en mitad o al final de cada línea
    lineas_limpias = []
    for linea in s.splitlines():
        l = re.sub(r"^\s*<+\s*", "", linea)
        l = re.sub(r"\s*>+\s*$", "", l)
        # Purgar '<' huérfanos pegados tras puntuación o espacios antes de una letra o comilla (ej. '.<El secreto')
        l = re.sub(r'([.!?;:\s])<+(?=[A-Za-zÁÉÍÓÚÜÑáéíóúüñ¡¿"])', r"\1 ", l)
        # Purgar '>' huérfanos pegados a texto/puntuación sin apertura '<' correspondiente (preserva '1 < 2', '2 > 1' y '->')
        if "<" not in l and ">" in l:
            l = re.sub(r'(?<=[A-Za-zÁÉÍÓÚÜÑáéíóúüñ.!?;:"»)])>+', "", l)
        l = re.sub(r"[ \t]{2,}", " ", l).strip()
        lineas_limpias.append(l)
    s = "\n".join(lineas_limpias)
    s = re.sub(r"\n{3,}", "\n\n", s)
    return s.strip()


# ─── MOTOR NARRATIVO PROFUNDO v2: REGLAS EDITORIALES COMPARTIDAS ───────────────

REGLA_ESPANOL_IMPECABLE = (
    "Escribe SIEMPRE en español natural, correcto y fluido. "
    "Prohibido inventar palabras, cortar vocablos o mezclar anglicismos/galicismos sin traducir."
)

REGLAS_EDITORIALES_PROFUNDIDAD_V2 = (
    "REGLAS EDITORIALES ESTRICTAS DE PROFUNDIDAD NARRATIVA: "
    "1) PROHIBIDOS los nombres genéricos de arquetipo ('El Mentor', 'El Mentor Desaparecido', 'La Víctima', "
    "'La Víctima Oculta', 'El Sabio', 'La Entidad', 'La Entidad de los Juramentos', 'El Acusado', 'El Guardián'): "
    "TODO personaje con peso en la historia DEBE tener un nombre propio acorde a la ambientación acompañado de su ocupación o rol concreto. "
    "2) PROHIBIDAS las abstracciones vacías ('verdad oculta', 'capas del engaño', 'oscuro secreto', 'fuerzas misteriosas' sin concretar): "
    "exige siempre HECHOS TANGIBLES (un crimen o incidente específico del pasado, una prueba material concreta, "
    "un lugar reconocible y una consecuencia real e irreversible)."
)

DIRECTIVA_DIALOGOS_SUBTEXTO_V2 = (
    "Al menos el 75 % de las viñetas DEBEN llevar diálogo, pensamiento o cartela narrativa con subtexto, fricción y sustancia "
    "(entre 10 y 30 palabras cuando hay réplica o intercambio, permitiendo intercambios breves de 2 intervenciones "
    "'Personaje A: \"...\" / Personaje B: \"...\"' en viñetas de conversación). "
    "PROHIBIDAS las frases vacías o de relleno ('¡Vamos!', '¿Estás bien?', 'Ten cuidado' sin contexto) "
    "y prohibido que los personajes expliquen la trama o sus sentimientos de forma robótica o expositiva."
)


def _directiva_voz_por_genero(genero: str = "", tono: str = "", estilo_info: str = "") -> str:
    """Devuelve una guía concreta de tono verbal y réplicas adaptada al género/estilo activo."""
    clave = f"{genero or ''} {tono or ''} {estilo_info or ''}".lower()
    if any(k in clave for k in ("bruguera", "mortadela", "superperez", "humor", "comedia", "slapstick", "galos", "cómico", "comico", "satír", "satir")):
        return (
            "ADAPTACIÓN DE VOZ (Comedia / Humor Bruguera): diálogos ágiles con malentendidos encadenados, "
            "exageración castiza, réplicas mordaces, piques entre personajes y remate slapstick en la última viñeta."
        )
    if any(k in clave for k in ("noir", "seinen", "psicolog", "vigilante", "reloj_del_juicio", "misterio", "thriller", "detective", "suspense", "indie")):
        return (
            "ADAPTACIÓN DE VOZ (Noir / Seinen / Misterio): subtexto cortante, cinismo seco, "
            "preguntas incómodas que ocultan segundas intenciones y silencios cargados de sospecha."
        )
    if any(k in clave for k in ("shojo", "shōjo", "romance", "slice of life", "pastoral", "melanc", "drama", "recuentos")):
        return (
            "ADAPTACIÓN DE VOZ (Shōjo / Drama / Romance): matiz emocional, conflicto interno, "
            "réplicas cargadas de vulnerabilidad contenida y frases que revelan lo que el personaje no se atreve a admitir."
        )
    if any(k in clave for k in ("terror", "sobrenatural", "gótico", "gotico", "vampir", "fantasia_oscura", "fantasía oscura")):
        return (
            "ADAPTACIÓN DE VOZ (Terror / Fantasía Oscura): presagio opresivo, desesperación contenida, "
            "juramentos graves y diálogos tensos donde cada palabra tiene coste."
        )
    return (
        "ADAPTACIÓN DE VOZ (Shōnen / Acción / Aventura): tensión vibrante, determinación, "
        "camaradería, réplicas con pulso épico y contraste claro entre la voz de cada personaje."
    )


# ─── MOTOR NARRATIVO COHERENTE v1: PLACEHOLDERS, SEMILLAS Y CONTEXTO UNIFICADO ─

_PLACEHOLDER_PATTERNS = (
    "personaje que aparece en el capítulo",
    "personaje que aparece en el capitulo",
    "atuendo acorde a la escena",
    "diseño narrativo conceptual:",
    "diseno narrativo conceptual:",
    "sin descripción",
    "sin descripcion",
)


def es_texto_placeholder_personaje(texto: Optional[str]) -> bool:
    """Detecta textos genéricos/placeholder que nunca deben persistirse en fichas de personajes."""
    if not texto or not isinstance(texto, str):
        return True
    low = texto.strip().lower()
    if not low:
        return True
    return any(pat in low for pat in _PLACEHOLDER_PATTERNS)


def _extraer_sinopsis_texto(sinopsis_raw: Optional[str], guion_json: Any = None) -> str:
    """Normaliza la sinopsis guardada en BD (sea texto plano o JSON serializado)."""
    if sinopsis_raw and isinstance(sinopsis_raw, str):
        s = sinopsis_raw.strip()
        if s.startswith("{"):
            try:
                parsed = json.loads(s)
                if isinstance(parsed, dict):
                    cand = (
                        parsed.get("sinopsis_contraportada")
                        or parsed.get("sinopsis_general")
                        or parsed.get("sinopsis")
                        or ""
                    )
                    if isinstance(cand, str) and cand.strip():
                        return cand.strip()
            except Exception:
                pass
        if s:
            return s

    if isinstance(guion_json, str) and guion_json.strip().startswith("{"):
        try:
            guion_json = json.loads(guion_json)
        except Exception:
            guion_json = None
    if isinstance(guion_json, dict):
        cand = (
            guion_json.get("sinopsis_contraportada")
            or guion_json.get("sinopsis_general")
            or guion_json.get("sinopsis")
            or ""
        )
        if isinstance(cand, str) and cand.strip():
            return cand.strip()
    return ""


def _parsear_guion_proyecto(proyecto) -> dict:
    """Extrae el dict estructurado de guion_json o sinopsis JSON del proyecto si existe."""
    for attr in ("guion_json", "sinopsis"):
        val = getattr(proyecto, attr, None)
        if isinstance(val, dict):
            return val
        if isinstance(val, str) and val.strip().startswith("{"):
            try:
                parsed = json.loads(val)
                if isinstance(parsed, dict):
                    return parsed
            except Exception:
                pass
    return {}


def construir_contexto_narrativo(
    db,
    proyecto_id: Optional[int],
    capitulo_actual_num: Optional[int] = None,
) -> str:
    """
    Fuente Única de Verdad Narrativa para todos los motores textuales.
    Reúne y formatea:
    1) Identidad editorial (nombre del proyecto, estilo_visual, tono narrativo de style_bibles.py)
    2) Biblia de historia (género, tono, premisa inicial, sinopsis oficial guardada)
    3) Elenco registrado en BD (nombres exactos, rol, físico, ropa, personalidad, motivación)
    4) Continuidad de capítulos (títulos y resúmenes previos + gancho/arco del capítulo actual)
    """
    if db is None or not proyecto_id:
        return ""

    from database.models import Proyecto, Personaje, Capitulo
    from data.style_bibles import get_style_bible, get_narrative_tone

    proyecto = db.query(Proyecto).filter(Proyecto.id == proyecto_id).first()
    if not proyecto:
        return ""

    estilo_id = (
        getattr(proyecto, "estilo_visual", None)
        or getattr(proyecto, "estilo_legendario", None)
        or getattr(proyecto, "modo_creacion", None)
        or "propio"
    )
    biblia_estilo = get_style_bible(estilo_id) or {}
    nombre_estilo = biblia_estilo.get("nombre_oficial") or estilo_id
    tono_narrativo_estilo = get_narrative_tone(estilo_id)

    secciones: List[str] = []

    # 1. Identidad editorial
    secciones.append(
        "=== IDENTIDAD EDITORIAL ===\n"
        f"- Proyecto: {proyecto.nombre}\n"
        f"- Estilo visual: {nombre_estilo} ({estilo_id})\n"
        f"- Tono narrativo y ambientación del estilo: {tono_narrativo_estilo}"
    )

    # 2. Biblia de historia
    guion_proyecto = _parsear_guion_proyecto(proyecto)
    sinopsis_oficial = _extraer_sinopsis_texto(getattr(proyecto, "sinopsis", None), guion_proyecto)
    premisa_inicial = (getattr(proyecto, "premisa", None) or "").strip()
    genero_proj = (getattr(proyecto, "genero", None) or "").strip() or "No especificado"
    tono_proj = (getattr(proyecto, "tono", None) or "").strip() or "No especificado"

    biblia_lineas = [
        "=== BIBLIA DE HISTORIA ===",
        f"- Género: {genero_proj} | Tono: {tono_proj}",
    ]
    if premisa_inicial:
        biblia_lineas.append(f"- Premisa inicial: {premisa_inicial}")
    if sinopsis_oficial and sinopsis_oficial != premisa_inicial:
        biblia_lineas.append(f"- Sinopsis oficial guardada: {sinopsis_oficial}")
    misterio_mundo = (
        guion_proyecto.get("misterio_y_mundo")
        if isinstance(guion_proyecto, dict)
        else None
    )
    if isinstance(misterio_mundo, str) and misterio_mundo.strip():
        biblia_lineas.append(f"- Trasfondo, reglas del mundo y secreto central: {limpiar_html_texto(misterio_mundo)}")
    arco_principal = guion_proyecto.get("arco_principal") if isinstance(guion_proyecto, dict) else None
    if isinstance(arco_principal, dict) and any(arco_principal.values()):
        partes_arco = [f"{k}: {v}" for k, v in arco_principal.items() if v]
        if partes_arco:
            biblia_lineas.append("- Arco principal: " + " | ".join(partes_arco))
    secciones.append("\n".join(biblia_lineas))

    # Mapa de secretos y vínculos guardados en personajes_sugeridos de la Biblia Narrativa
    mapa_meta_sugeridos: Dict[str, dict] = {}
    if isinstance(guion_proyecto, dict) and isinstance(guion_proyecto.get("personajes_sugeridos"), list):
        for ps in guion_proyecto["personajes_sugeridos"]:
            if isinstance(ps, dict) and (ps.get("nombre") or "").strip():
                mapa_meta_sugeridos[ps["nombre"].strip().lower()] = ps

    # 3. Elenco registrado
    personajes = (
        db.query(Personaje)
        .filter(Personaje.id_proyecto == proyecto_id)
        .order_by(Personaje.id)
        .all()
    )
    nombres_en_bd = set()
    if personajes:
        elenco_lineas = ["=== ELENCO REGISTRADO (NOMBRES EXACTOS EN BD) ==="]
        for p in personajes:
            nom_key = (p.nombre or "").strip().lower()
            if nom_key:
                nombres_en_bd.add(nom_key)
            desc_ok = (p.descripcion_fisica or "").strip()
            if es_texto_placeholder_personaje(desc_ok):
                desc_ok = ""
            ropa_ok = (p.ropa_tipica or getattr(p, "vestimenta", None) or "").strip()
            if es_texto_placeholder_personaje(ropa_ok):
                ropa_ok = ""
            partes_p = [f"- {p.nombre} ({p.rol or 'secundario'})"]
            if desc_ok:
                partes_p.append(f"Físico: {desc_ok}")
            if ropa_ok:
                partes_p.append(f"Vestimenta: {ropa_ok}")
            if (p.personalidad or "").strip():
                partes_p.append(f"Personalidad: {p.personalidad.strip()}")
            if (p.motivacion or "").strip():
                partes_p.append(f"Motivación: {p.motivacion.strip()}")
            meta_sug = mapa_meta_sugeridos.get(nom_key) or {}
            vinc_p = (meta_sug.get("vinculo") or "").strip()
            sec_p = (meta_sug.get("secreto") or "").strip()
            if vinc_p:
                partes_p.append(f"Vínculo: {limpiar_html_texto(vinc_p)}")
            if sec_p:
                partes_p.append(f"Secreto: {limpiar_html_texto(sec_p)}")
            elenco_lineas.append(" | ".join(partes_p))
        secciones.append("\n".join(elenco_lineas))
    else:
        secciones.append("=== ELENCO REGISTRADO ===\n- Todavía no hay personajes registrados en la base de datos.")

    # Propagar también secretos/vínculos de personajes_sugeridos de la Biblia aún no registrados en BD
    sug_pendientes_lineas = []
    for nom_k, ps in mapa_meta_sugeridos.items():
        if nom_k in nombres_en_bd:
            continue
        vinc_s = (ps.get("vinculo") or "").strip()
        sec_s = (ps.get("secreto") or "").strip()
        if vinc_s or sec_s:
            partes_s = [f"- {ps.get('nombre', '').strip()} ({ps.get('rol') or 'secundario'})"]
            if vinc_s:
                partes_s.append(f"Vínculo: {limpiar_html_texto(vinc_s)}")
            if sec_s:
                partes_s.append(f"Secreto: {limpiar_html_texto(sec_s)}")
            sug_pendientes_lineas.append(" | ".join(partes_s))
    if sug_pendientes_lineas:
        secciones.append(
            "=== VÍNCULOS Y SECRETOS DEL ELENCO (BIBLIA) ===\n"
            + "\n".join(sug_pendientes_lineas)
        )

    # 4. Continuidad de capítulos
    capitulos = (
        db.query(Capitulo)
        .filter(Capitulo.id_proyecto == proyecto_id)
        .order_by(Capitulo.numero)
        .all()
    )
    cont_lineas = ["=== CONTINUIDAD DE CAPÍTULOS ==="]
    previos = [
        c for c in capitulos
        if capitulo_actual_num is None or (c.numero is not None and c.numero < capitulo_actual_num)
    ]
    if previos:
        cont_lineas.append("Capítulos previos:")
        for c in previos:
            resumen_c = (c.sinopsis or getattr(c, "resumen", None) or "").strip()
            titulo_c = (c.titulo or f"Capítulo {c.numero}").strip()
            cont_lineas.append(f"- Cap. {c.numero} ({titulo_c}): {resumen_c or 'Sin resumen guardado'}")
    else:
        cont_lineas.append("- No hay capítulos previos cerrados.")

    if capitulo_actual_num is not None:
        cap_actual = next((c for c in capitulos if c.numero == capitulo_actual_num), None)
        arco_plan = None
        est_caps = guion_proyecto.get("estructura_capitulos") if isinstance(guion_proyecto, dict) else None
        if isinstance(est_caps, list):
            for item in est_caps:
                if isinstance(item, dict):
                    try:
                        if int(item.get("numero", -1)) == int(capitulo_actual_num):
                            arco_plan = item
                            break
                    except Exception:
                        pass
        info_actual_partes = []
        if cap_actual:
            if cap_actual.titulo:
                info_actual_partes.append(f"Título BD: {cap_actual.titulo}")
            if cap_actual.sinopsis:
                info_actual_partes.append(f"Resumen BD: {cap_actual.sinopsis}")
        if arco_plan:
            if arco_plan.get("titulo"):
                info_actual_partes.append(f"Título planificado: {arco_plan['titulo']}")
            if arco_plan.get("gancho"):
                info_actual_partes.append(f"Gancho del arco: {arco_plan['gancho']}")
        if info_actual_partes:
            cont_lineas.append(
                f"Objetivo planificado para Capítulo {capitulo_actual_num}: " + " | ".join(info_actual_partes)
            )
    secciones.append("\n".join(cont_lineas))

    return "\n\n".join(secciones)


# ─── BANCO COMBINATORIO ANTI-REPETICIÓN DE SEMILLAS (12 × 12 × 12 × 12 POR FAMILIA) ──

_TITULOS_GENERICOS_PLACEHOLDER = frozenset({
    "",
    "sin título",
    "sin titulo",
    "nuevo proyecto",
    "mi proyecto",
    "proyecto nuevo",
    "proyecto sin título",
    "proyecto sin titulo",
    "untitled",
    "borrador",
})

_BANCO_COMBINATORIO_SEMILLAS: Dict[str, Dict[str, List[str]]] = {
    "comedia_bruguera": {
        "escenario": [
            "una verbena popular de barrio con tómbola averiada y cables de farolillos colgando",
            "una mudanza de piano por la fachada de un bloque de pisos lleno de vecinos cotillas",
            "un concurso gastronómico municipal en la plaza mayor bajo un sol abrasador",
            "un tren de cercanías detenido entre dos túneles en plena hora punta de agosto",
            "una peluquería de barrio donde se filtran todos los chismorreos del distrito",
            "una feria de inventos caseros montada en el patio de un colegio",
            "una junta extraordinaria de vecinos en un portal con el ascensor atascado",
            "un balneario destartalado de montaña anunciado como resort de lujo",
            "una subasta vecinal de trastos heredados de un tío excéntrico",
            "un camping familiar abarrotado durante un temporal de viento",
            "una redacción de revista sensacionalista a diez minutos del cierre de imprenta",
            "una academia de baile de salón con la tarima recién encerada a traición",
        ],
        "detonante": [
            "un contrato de alquiler con letra minúscula que obliga a convivir con un gallo premiado",
            "una herencia estrambótica que exige cumplir tres retos ridículos antes del anochecer",
            "un premio de rifa equivocado que entrega un tractor en pleno tercer piso",
            "un televisor viejo que capta por error las conversaciones de la comisaría cercana",
            "una confusión de maletas idénticas en la estación de autobuses interurbana",
            "una apuesta disparatada para demostrar quién organiza mejor una boda exprés",
            "un cupón caducado que el protagonista jura canjear a toda costa por orgullo",
            "un mapa de un supuesto tesoro enterrado bajo el huerto del presidente de la comunidad",
            "una multa municipal absurda por un vehículo que nadie recuerda haber comprado",
            "un artilugio doméstico de fabricación casera que multiplica la espuma sin freno",
            "una carta de amor entregada en el buzón equivocado que desata celos cruzados",
            "una visita inesperada de unos suegros puntillosos cuando la casa está en obras",
        ],
        "conflicto": [
            "fingir normalidad absoluta mientras ocultan el estropicio detrás de cortinas y biombos",
            "recuperar un objeto prestado que ha pasado de mano en mano por medio vecindario",
            "cumplir dos compromisos simultáneos en aceras opuestas cambiando de vestuario a la carrera",
            "convencer a un inspector escrupuloso de que el caos reinante es una tradición local",
            "reconstruir una pieza de coleccionista hecha añicos con pegamento rápido y piezas de reloj",
            "evitar que dos rivales eternos se crucen en el mismo pasillo estrecho",
            "improvisar un banquete de etiqueta con los ingredientes sobrantes de la despensa",
            "desenmascarar a un caradura del barrio sin perder la fianza del alquiler",
            "domar a una cabra terca que se ha encaprichado con los planos originales",
            "ganar un certamen local haciendo trampa tan torpemente que empeoran su propia ventaja",
            "conseguir una firma oficial antes de que cierren la ventanilla a las dos en punto",
            "devolver un cuadro valioso a su pared antes de que termine el descanso de la exposición",
        ],
        "giro": [
            "el objeto tan buscado llevaba todo el día guardado en el bolsillo del propio protagonista",
            "el estropicio monumental fascina al jurado crítico, que lo premia como arte vanguardista",
            "la supuesta víctima del engaño era en realidad quien había tendido la trampa desde el principio",
            "el recibo final demuestra que ambos bandos discutían por un trasto que valía dos monedas",
            "un vecino despistado resuelve el entuerto por pura casualidad al tropezar con un cubo",
            "la inspección resulta ser un ensayo teatral, pero los daños en el edificio sí son reales",
            "el premio prometido consiste en un bono de tareas comunitarias para el mes siguiente",
            "el rival al que intentaban sabotear decide asociarse con ellos y duplica el caos",
            "la solución de última hora funciona cinco segundos antes de provocar una reacción en cadena",
            "un recorte de periódico revela que el abuelo ya había provocado exactamente el mismo lío hace cuarenta años",
            "el personaje más callado del grupo resulta ser el auténtico dueño del local",
            "consiguen salir airosos del embrollo principal solo para provocar otro mayor al celebrarlo",
        ],
    },
    "accion_aventura": {
        "escenario": [
            "un archipiélago de acantilados suspendidos sobre corrientes marinas violentas",
            "un tren blindado de vapor cruzando un paso montañoso nevado",
            "un puerto franco construido sobre cascos de barcos encallados",
            "una ciudadela escalonada excavada en la pared de un cañón rojizo",
            "un puente colgante de hierro sobre una garganta envuelta en niebla",
            "un mercado fronterizo de caravanas bajo tormentas de arena",
            "un astillero fortificado vigilado por reflectores giratorios",
            "una aldea ribereña inundada por la crecida repentina del río",
            "un santuario en ruinas rodeado de bosques de bambú azotados por el viento",
            "un faro descomunal en mitad de un arrecife sembrado de pecios",
            "un coliseo subterráneo donde compiten guerreros de clanes rivales",
            "una fortaleza costera cuya marea baja solo deja dos horas de acceso",
        ],
        "detonante": [
            "el robo de una brújula ancestral capaz de localizar islas que desaparecen",
            "una señal de auxilio lanzada desde un territorio vetado por el tratado de paz",
            "el regreso imprevisto de un campeón exiliado que exige saldar una vieja deuda",
            "la captura de un mensajero que transportaba el salvoconducto de toda una provincia",
            "el derrumbe de un dique que deja al descubierto un paso secreto hacia la capital",
            "una apuesta de honor en pleno torneo que involucra la libertad de un gremio entero",
            "la aparición de un mapa partido en tres fragmentos repartidos entre enemigos",
            "el sabotaje de una expedición diplomática minutos antes de zarpar",
            "el hallazgo de un arma forjada por un maestro desaparecido hace veinte años",
            "una recompensa desorbitada publicada por error con el retrato del protagonista",
            "la fuga coordinada de tres prisioneros que conocen la ubicación de un arsenal",
            "un desafío público lanzado al amanecer en la plaza del puerto",
        ],
        "conflicto": [
            "escoltar un cargamento frágil a través de territorio controlado por corsarios",
            "forjar una tregua tensa con un rival jurado para escapar de una cacería conjunta",
            "cruzar una línea de bloqueo naval antes de que cierre la compuerta de acero",
            "proteger a un testigo vulnerable mientras dos facciones ofrecen oro por su captura",
            "superar tres pruebas físicas consecutivas con el equipo dañado y sin refuerzos",
            "desactivar una emboscada preparada en las alturas del desfiladero",
            "recuperar un estandarte robado sin desatar una guerra abierta entre clanes",
            "escapar de una isla-prisión aprovechando el relevo de la guardia nocturna",
            "reparar una nave averiada bajo fuego constante de perseguidores",
            "desenmascarar al saboteador infiltrado dentro de la propia expedición",
            "sostener un paso estrecho para dar tiempo a que evacuen a los civiles",
            "arrebatar la llave de la esclusa al comandante antes de la pleamar",
        ],
        "giro": [
            "el supuesto mapa del tesoro marca en realidad una prisión sellada bajo el mar",
            "quien financió la expedición busca destruir las pruebas de su propia traición",
            "el enemigo más temido intenta impedir que despierten una amenaza mucho mayor",
            "el rehén que debían rescatar dirige en secreto a la facción rival",
            "el artefacto recuperado solo responde a quien renuncia a usarlo como arma",
            "la ruta de escape acordada fue manipulada para reunir a todos los bandos en una trampa",
            "un aliado silencioso guarda la mitad faltante del pacto original",
            "la victoria parcial activa una señal que atrae a la flota principal",
            "el maestro desaparecido vive oculto entrenando al bando contrario",
            "el contrato de recompensa es falso y sirve para medir la lealtad del protagonista",
            "el puente que deben volar es la única vía de suministros de su propia aldea",
            "el verdadero objetivo del robo no era el cofre sino el mensajero que lo custodiaba",
        ],
    },
    "misterio_noir": {
        "escenario": [
            "una comisaría de distrito bajo una lluvia persistente de madrugada",
            "una hemeroteca municipal silenciosa donde faltan páginas clave",
            "un hotel decadente junto a las vías del ferrocarril con huéspedes sospechosos",
            "un muelle de carga envuelto en niebla y sirenas lejanas",
            "un bufete de abogados de madera oscura lleno de expedientes sellados",
            "una clínica privada aislada en las afueras tras un apagón",
            "un club de jazz semivacío donde todos fingen no conocerse",
            "un teatro antiguo clausurado tras un incendio sin resolver",
            "un bloque de apartamentos con patio interior donde cada ventana oculta una coartada",
            "una estación de metro cerrada por obras pasada la medianoche",
            "un depósito judicial de pruebas con cerradura forzada desde dentro",
            "una imprenta nocturna donde alguien cambió la portada antes de amanecer",
        ],
        "detonante": [
            "una grabación en cinta que describe un delito doce horas antes de que ocurra",
            "un expediente archivado hace quince años que reaparece sobre el escritorio sin remitente",
            "una fotografía antigua donde figura una víctima que oficialmente nunca existió",
            "la desaparición simultánea de dos testigos el mismo día en que se reabre un juicio",
            "una coartada demasiado perfecta respaldada por un recibo con fecha imposible",
            "una llamada anónima desde una cabina desconectada hace meses",
            "un anillo hallado en la escena que pertenece a alguien declarado muerto",
            "una autopsia que contradice por completo la confesión firmada por el detenido",
            "una carta póstuma que acusa directamente al superior del investigador",
            "un reloj detenido a una hora que desarma toda la cronología oficial",
            "un diario cifrado hallado dentro de un instrumento musical empeñado",
            "un incendio quirúrgico que solo destruye una carpeta concreta del archivo",
        ],
        "conflicto": [
            "probar la culpabilidad de un sospechoso intocable sin exponer al único testigo vivo",
            "descubrir qué compañero del equipo está filtrando los movimientos de la investigación",
            "reconstruir seis horas perdidas de la noche del crimen antes de que venza la orden judicial",
            "negociar información con un informante que exige impunidad por otro delito",
            "proteger una prueba material mientras la prensa y el fiscal presionan para cerrar el caso",
            "confrontar dos testimonios opuestos donde ambos testigos dicen una parte de la verdad",
            "seguir el rastro del dinero negro sin alertar al consejo que financia la comisaría",
            "mantener a salvo a un sospechoso inocente al que quieren silenciar en prisión",
            "descifrar el vínculo oculto entre tres accidentes aparentemente fortuitos",
            "resistir un chantaje personal basado en un error antiguo del propio investigador",
            "interceptar un intercambio clandestino sin jurisdicción oficial ni respaldo",
            "demostrar que el primer condenado del caso fue un chivo expiatorio fabricado",
        ],
        "giro": [
            "la presunta víctima fingió su desaparición para obligar a confesar a su cómplice",
            "las pistas fueron sembradas deliberadamente para poner a prueba al investigador",
            "el testigo más sereno manipuló la escena minutos antes de avisar a la policía",
            "el juez que ordenó reabrir el caso intenta localizar una prueba que lo incrimina",
            "el sospechoso principal encubre a un familiar para saldar una culpa del pasado",
            "la grabación había sido editada mezclando dos conversaciones de años distintos",
            "el verdadero crimen ocurrió una semana antes en un edificio diferente",
            "el informante anónimo trabaja desde dentro del despacho del propio fiscal",
            "la firma del documento clave coincide con la caligrafía de un aliado cercano",
            "todos los sospechosos participaron en un pacto de silencio tras el accidente original",
            "la coartada se derrumba por un reflejo inadvertido en el cristal de una fotografía",
            "resolver el caso salva al inocente pero obliga a revelar un secreto propio",
        ],
    },
    "terror_sobrenatural": {
        "escenario": [
            "un sanatorio abandonado entre pinares cubiertos de escarcha",
            "un pueblo costero donde la niebla salina apaga las farolas al anochecer",
            "un internado de piedra aislado por un alud de nieve",
            "una cripta familiar inundada bajo una iglesia románica",
            "un tren nocturno que atraviesa túneles que no figuran en ningún mapa",
            "una biblioteca privada cuyas estanterías cambian de sitio de madrugada",
            "una casa de huéspedes frente a un pantano que cubre una aldea sumergida",
            "un faro apagado donde se oyen pasos metálicos en la escalera de caracol",
            "un cementerio escalonado iluminado solo por cirios que no consumen cera",
            "un teatro de marionetas clausurado tras una función maldita",
            "un invernadero victoriano invadido por enredaderas negras que reaccionan a la voz",
            "una mina de sal sellada hace un siglo por un derrumbe inexplicable",
        ],
        "detonante": [
            "un espejo antiguo que refleja la habitación unos segundos antes de que ocurra cada gesto",
            "una campana hundida bajo el lago que vuelve a tañer a medianoche",
            "un libro de registros donde aparecen escritos los nombres de los huéspedes con fechas futuras",
            "una grabación en magnetófono que recoge una voz respondiendo desde una sala vacía",
            "el hallazgo de una máscara funeraria que nadie recuerda haber colocado en el umbral",
            "una plaga silenciosa de sombras que se separan de sus dueños al caer el sol",
            "una puerta tapiada que amanece entreabierta con huellas húmedas hacia dentro",
            "una melodía de caja de música que induce el mismo sueño colectivo a todo el pueblo",
            "un retrato familiar en el que cada mañana desaparece uno de los presentes",
            "la llegada de un forastero que afirma haber enterrado al protagonista años atrás",
            "una llave de hierro frío encontrada dentro de una herida cerrada sin explicación",
            "un eclipse prolongado durante el cual los relojes retroceden sin detenerse",
        ],
        "conflicto": [
            "romper un pacto heredado antes de que se cumpla la tercera noche de vigilia",
            "distinguir quién del grupo sigue siendo humano y quién fue suplantado",
            "mantener encendidas las lámparas mientras la entidad imita voces queridas",
            "evacuar un edificio cuya arquitectura se pliega sobre sí misma impidiendo salir",
            "recuperar un relicario profanado sin mirar directamente a su custodio",
            "descubrir qué deuda de sangre ató a la familia al lugar hace tres generaciones",
            "impedir que un ritual desesperado abra la grieta de forma irreversible",
            "sobrevivir hasta el alba con un único amuleto que se agrieta con cada uso",
            "rescatar a un niño atraído por susurros hacia el fondo del túnel",
            "sellar una brecha paranormal sabiendo que exige sacrificar un recuerdo vital",
            "desenterrar el verdadero nombre del espectro antes de que complete su posesión",
            "escapar de una aldea cuyas leyes prohíben mencionar a los desaparecidos",
        ],
        "giro": [
            "la entidad no intenta entrar en la casa: está intentando impedir que algo peor salga",
            "el refugio supuestamente sagrado es el núcleo mismo de la maldición",
            "el guía que los ayuda a escapar murió en el incidente original hace décadas",
            "la protección que trazaron alrededor del cuarto los encerró junto al intruso",
            "los avisos anónimos proceden del futuro inmediato del propio protagonista",
            "la reliquia no destierra a la criatura, sino que transfiere su vínculo al portador",
            "el pueblo entero participa en el ritual para mantener dormido al abismo",
            "la sombra hostil protege la única prueba de un crimen humano real",
            "la víctima desaparecida nunca quiso ser rescatada del otro lado",
            "el reloj que intentaban detener era lo único que retrasaba el despertar",
            "el diario de advertencias fue escrito con la propia letra del protagonista",
            "al amanecer escapan del lugar, pero uno de los reflejos se queda atrás",
        ],
    },
    "fantasia_scifi": {
        "escenario": [
            "una metrópoli vertical dividida en niveles según el acceso a la luz solar",
            "una fortaleza de basalto suspendida sobre un mar de nubes eléctricas",
            "una estación orbital en decadencia que orbita un planeta oceánico",
            "un bazar flotante donde se comercia con recuerdos embotellados y piezas robóticas",
            "una biblioteca arcana excavada en el esqueleto de un coloso petrificado",
            "un desierto de cristal roto surcado por veleros de arena impulsados por viento solar",
            "un laboratorio sumergido bajo el casquete polar con reactores inestables",
            "una ciudad-templo corroída por raíces bioluminiscentes y autómatas oxidados",
            "un distrito de chatarreros cibernéticos bajo lluvia ácida de neón",
            "un observatorio astral construido en la cumbre de un volcán dormido",
            "un tren magnético subterráneo que conecta cúpulas aisladas tras el colapso climático",
            "un santuario aéreo custodiado por centinelas mecánicos de bronce antiguo",
        ],
        "detonante": [
            "el hallazgo de un núcleo energético que responde a la voz de un linaje extinto",
            "una transmisión cifrada recibida desde una colonia declarada destruida hace veinte años",
            "el despertar accidental de un autómata antiguo que guarda los planos de la ciudad",
            "una corona rúnica soldada a la muñeca de un mensajero herido",
            "la caída de un satélite arcaico que perfora el escudo protector del distrito",
            "un mercado negro donde subastan una semilla capaz de regenerar tierras yermas",
            "una falla en la red neuronal que devuelve recuerdos prohibidos a un sector entero",
            "un pacto roto entre gremios de alquimistas y corporaciones de energía",
            "la aparición de una grieta dimensional en mitad del mercado central",
            "un prototipo robótico que rechaza su directiva de combate para proteger a un civil",
            "el robo de una reliquia estelar que mantiene en órbita la ciudadela",
            "una anomalía temporal que repite los últimos diez minutos de una batalla",
        ],
        "conflicto": [
            "cruzar una zona de exclusión radioactiva o maldita antes del colapso del escudo",
            "forjar una alianza inestable entre un mago renegado y una ingeniera escéptica",
            "proteger a la única persona compatible con el núcleo frente a cazadores corporativos",
            "infiltrarse en la torre central para reescribir el protocolo antes del reinicio",
            "romper una maldición tecnológica que consume la memoria con cada conjuro o descarga",
            "defender un convoy de refugiados frente a mercenarios y bestias sintéticas",
            "descifrar el código ancestral que desactiva las armas autónomas de la fortaleza",
            "elegir entre salvar el reactor de la ciudad o liberar a las conciencias atrapadas en él",
            "recorrer tres distritos hostiles sin poder activar implantes ni hechizos rastreables",
            "arrebatar un grimorio de datos al consejo antes de que borren la historia oficial",
            "sobrevivir a una purga imperial ocultándose en las catacumbas industriales",
            "detener a un antiguo mentor convencido de que reiniciar el mundo es la única salvación",
        ],
        "giro": [
            "la inteligencia artificial que gobierna la ciudad copia en secreto la mente de su fundador",
            "el arma mítica que todos persiguen es en realidad un arca de preservación viva",
            "la magia prohibida y la tecnología antigua provienen exactamente de la misma fuente",
            "el mundo exterior supuestamente inhabitable lleva décadas floreciendo en silencio",
            "el protagonista descubre que sus recuerdos fueron implantados para guiar la misión",
            "el supuesto traidor saboteó el proyecto para impedir la extinción de las colonias bajas",
            "la profecía oficial fue fabricada por el consejo para controlar a los elegidos",
            "el monstruo que acecha el sector es el guardián averiado de la única salida",
            "activar el reactor salva la capital pero apaga para siempre las defensas de la frontera",
            "el aliado sintético esconde en su memoria la prueba de quién destruyó la primera era",
            "el artefacto elige como portador al personaje menos ambicioso del grupo",
            "el mapa estelar conduce de vuelta al punto exacto bajo la casa del protagonista",
        ],
    },
    "drama_romance": {
        "escenario": [
            "una librería de segunda mano con tejado de cristal durante la temporada de lluvias",
            "una estación de tren costera al atardecer donde solo paran dos convoyes al día",
            "un taller de restauración de relojes y cajas de música en un callejón empedrado",
            "una azotea escolar llena de macetas descuidadas con vistas a la bahía",
            "una panadería familiar amenazada por la reforma urbanística del barrio",
            "un conservatorio antiguo en vísperas de las audiciones de invierno",
            "una casa rural junto a arrozales y un santuario cubierto de glicinias",
            "un estudio de animación independiente luchando por terminar su último cortometraje",
            "una cafetería nocturna de seis mesas donde coinciden almas insomnes",
            "un jardín botánico municipal que cierra sus puertas al final del verano",
            "un teatro universitario durante los ensayos caóticos del festival anual",
            "un mirador junto al puente del río donde se cruzan cada mañana sin hablarse",
        ],
        "detonante": [
            "un cuaderno de bocetos extraviado lleno de retratos anónimos que revela un secreto compartido",
            "una carta escrita diez años atrás que llega con retraso tras cerrarse la vieja oficina postal",
            "la obligación de compartir taller durante un mes para salvar el negocio de un abuelo",
            "el reencuentro inesperado con un antiguo rival artístico justo antes de una beca decisiva",
            "una partitura inacabada que solo pueden completar uniendo dos estilos opuestos",
            "un malentendido público en la inauguración de una exposición que los obliga a colaborar",
            "la noticia de una mudanza inminente al extranjero al terminar el trimestre",
            "un intercambio accidental de teléfonos idénticos en la última parada del tren",
            "una promesa de infancia recordada por uno de los dos y borrada por el otro",
            "una colaboración anónima en línea que resulta ser entre dos compañeros que no se soportan",
            "el descubrimiento de una fotografía vieja que vincula el pasado de ambas familias",
            "la herencia compartida de un local deteriorado que ninguno puede mantener solo",
        ],
        "conflicto": [
            "elegir entre una oportunidad profesional irrepetible y el vínculo que acaba de florecer",
            "superar el orgullo y un malentendido del pasado sin herir a un amigo en común",
            "mantener a flote un sueño creativo mientras las familias exigen un camino seguro",
            "ocultar la identidad del colaborador anónimo mientras crece la complicidad diaria",
            "reconstruir la confianza rota tras una verdad callada por miedo al rechazo",
            "competir por la misma plaza única sabiendo que la victoria de uno frena al otro",
            "acompañar a alguien en duelo creativo sin cruzar los límites que se ha impuesto",
            "sacar adelante el festival de barrio en una semana pese a la falta de fondos",
            "atreverse a confesar lo que sienten antes de la partida del último tren de verano",
            "conciliar dos maneras opuestas de entender el arte y el compromiso personal",
            "afrontar el regreso de una expareja que reabre inseguridades no resueltas",
            "sostener una mentira piadosa que cada día complica más la relación",
        ],
        "giro": [
            "descubren que el anónimo que admiraban en secreto ha estado sentado a su lado todo el curso",
            "la carta jamás enviada revela que ambos tomaron la misma decisión por proteger al otro",
            "quien parecía oponerse al proyecto llevaba meses financiándolo en silencio",
            "el cuaderno perdido contiene páginas dibujadas por los dos en momentos distintos de sus vidas",
            "la beca rechazada abre una propuesta conjunta mucho más fiel a su verdadera voz",
            "el rival aparentemente frío esconde el mismo miedo al fracaso que paraliza al protagonista",
            "el recuerdo que creían unilateral fue el motivo por el que el otro volvió a la ciudad",
            "la noche del estreno una tormenta apaga las luces y los obliga a improvisar a corazón abierto",
            "la supuesta despedida definitiva se convierte en un nuevo comienzo compartido",
            "un detalle en la melodía delata quién escribió realmente la dedicatoria oculta",
            "el antiguo negocio familiar se salva gracias a la obra que crearon juntos sin buscar fama",
            "al sincerarse descubren que ambos llevaban meses evitando el mismo cruce por timidez",
        ],
    },
}


def _resolver_familia_combinatoria(estilo_visual: Optional[str] = None, genero: Optional[str] = None) -> str:
    """Mapea estilo_visual + genero a una de las 6 grandes familias combinatorias."""
    clave = f"{estilo_visual or ''} {genero or ''}".lower()
    if any(k in clave for k in ("bruguera", "mortadela", "superperez", "humor", "comedia", "slapstick", "galos", "kodomo")):
        return "comedia_bruguera"
    if any(k in clave for k in ("terror", "sobrenatural", "gótico", "gotico", "vampir")):
        return "terror_sobrenatural"
    if any(k in clave for k in ("seinen", "psicolog", "vigilante", "reloj_del_juicio", "thriller", "misterio", "noir", "indie", "detective", "suspense")):
        return "misterio_noir"
    if any(k in clave for k in ("romance", "slice of life", "drama", "shojo", "shōjo", "pastoral", "melanc", "recuentos")):
        return "drama_romance"
    if any(k in clave for k in ("barabaros", "espada", "brujer", "fantasia", "fantasía", "isekai", "cyberpunk", "sci-fi", "ciencia", "mecha", "distop", "cosmos", "pulp")):
        return "fantasia_scifi"
    return "accion_aventura"


def seleccionar_semilla_variacion(
    estilo_visual: Optional[str] = None,
    genero: Optional[str] = None,
    excluir_ideas: Optional[List[str]] = None,
) -> Dict[str, str]:
    """
    Selecciona una combinación aleatoria fresca (12 × 12 × 12 × 12 = 20.736 combinaciones por familia)
    evitando solapamientos léxicos con `excluir_ideas`.
    """
    familia = _resolver_familia_combinatoria(estilo_visual=estilo_visual, genero=genero)
    banco = _BANCO_COMBINATORIO_SEMILLAS[familia]
    prev_blob = " ".join(
        str(x).lower() for x in (excluir_ideas or []) if isinstance(x, str) and x.strip()
    )
    prev_tokens = {
        w for w in re.findall(r"[a-záéíóúñü]{5,}", prev_blob)
        if w not in {"sobre", "entre", "antes", "hasta", "donde", "cuando", "mientras", "contra", "todos", "todas", "puede", "deben", "tienen", "protagonista"}
    }

    def _elegir_sin_solape(opciones: List[str]) -> str:
        if prev_tokens:
            frescas = [
                op for op in opciones
                if len({w for w in re.findall(r"[a-záéíóúñü]{5,}", op.lower())} & prev_tokens) == 0
            ]
            if frescas:
                return random.choice(frescas)
        return random.choice(opciones)

    return {
        "familia": familia,
        "detonante": _elegir_sin_solape(banco["detonante"]),
        "escenario": _elegir_sin_solape(banco["escenario"]),
        "conflicto": _elegir_sin_solape(banco["conflicto"]),
        "giro": _elegir_sin_solape(banco["giro"]),
    }


def _inferir_genero_por_nombre_y_texto(nombre: str, texto: str = "") -> str:
    """Infiere 'female' o 'male' de forma prudente usando el detector de style_bibles y heurística de nombre."""
    from data.style_bibles import detectar_genero_personaje
    det = detectar_genero_personaje(None, f"{nombre} {texto}")
    if det in ("female", "male"):
        return det
    primer_token = (nombre or "").strip().split(" ")[0].lower().rstrip(".,;:")
    if primer_token in {"elena", "ana", "maría", "maria", "clara", "sofía", "sofia", "lyra", "lina", "aria", "maya", "aoi", "carmen", "lucía", "lucia", "isabel", "inés", "ines", "valeria", "marta", "irina", "nyx", "sara", "alba", "rosa"}:
        return "female"
    if primer_token.endswith("a") and primer_token not in {"luca", "joshua", "borja", "garcía", "garcia", "costa", "nicola", "akira"} and len(primer_token) >= 3:
        return "female"
    return "male"


def _sintetizar_ficha_personaje_sin_placeholder(
    nombre: str,
    rol: str = "secundario",
    estilo_visual: Optional[str] = None,
    pista_escena: str = "",
) -> Dict[str, str]:
    """
    Fallback determinista y rico en detalles físicos/vestimenta acordes al estilo visual.
    NUNCA produce textos placeholder como 'Personaje que aparece en el Capítulo 1' o 'Atuendo acorde a la escena'.
    """
    genero = _inferir_genero_por_nombre_y_texto(nombre, f"{rol} {pista_escena}")
    es_fem = genero == "female"
    estilo_low = (estilo_visual or "").lower()
    rol_norm = (rol or "secundario").strip().lower()
    if rol_norm not in ("protagonista", "coprotagonista", "antagonista", "rival", "mentor", "apoyo", "secundario"):
        rol_norm = "secundario"

    edad = "48 años" if rol_norm == "mentor" else ("36 años" if rol_norm == "antagonista" else "27 años")
    prefijo_gen = f"Mujer de {edad}" if es_fem else f"Hombre de {edad}"

    if any(k in estilo_low for k in ("bruguera", "mortadela", "superperez", "galos")):
        desc = (
            f"{prefijo_gen}, facciones caricaturescas muy expresivas, nariz prominente, cejas arqueadas, "
            f"{'cabello recogido con horquillas torcidas' if es_fem else 'cabello alborotado con mechones rebeldes'} y gestualidad desbordante."
        )
        ropa = (
            "Conjunto urbano castizo de colores vivos, chaqueta algo arrugada, zapatos llamativos y un accesorio estrafalario."
            if es_fem
            else "Traje de oficina arrugado con pajarita torcida, camisa de cuello flojo y zapatos enormes gastados por las carreras."
        )
        pers = "Histriónico, ingenioso a su manera y propenso a enredarse en malentendidos monumentales."
        motiv = "Salir airoso del lío en curso y evitar la bronca monumental de sus superiores."
    elif any(k in estilo_low for k in ("barabaros", "fantasia_oscura", "el_capitan_rayo")):
        desc = (
            f"{prefijo_gen}, complexión atlética y curtida, cicatrices sutiles de batalla, mirada fiera, "
            f"{'melena oscura recogida con tiras de cuero' if es_fem else 'cabello largo revuelto y barba corta de viaje'}."
        )
        ropa = (
            "Cota ligera de cuero curtido con hombreras de bronce desgastado, capa raída de lana gruesa, cinturón con hebilla de hierro y daga curva."
            if es_fem
            else "Jubón de cuero reforzado con placas de acero oscurecido, capa raída por la intemperie, botas altas embarradas y espada bastarda al cinto."
        )
        pers = "Resuelto, desconfiado ante las promesas fáciles y forjado por la supervivencia."
        motiv = "Sobrevivir al asedio de las fuerzas oscuras y cobrarse una vieja deuda de honor."
    elif any(k in estilo_low for k in ("seinen", "vigilante", "reloj_del_juicio", "franco_belga")):
        desc = (
            f"{prefijo_gen}, porte sobrio y facciones realistas, ojeras marcadas, mirada analítica y "
            f"{'cabello castaño cortado a la altura de los hombros' if es_fem else 'cabello oscuro peinado con rigor y mandíbula tensa'}."
        )
        ropa = (
            "Gabardina entallada color gris pizarra, blusa de cuello alto, guantes de piel fina y cartera de cuero con notas."
            if es_fem
            else "Abrigo largo de paño oscuro, camisa ligeramente desabrochada, corbata sobria y zapatos de cuero gastados por la lluvia."
        )
        pers = "Observador, metódico y reservado; desconfía de las versiones oficiales."
        motiv = "Desentrañar la verdad oculta tras la conspiración antes de que silencien las pruebas."
    elif any(k in estilo_low for k in ("cyberpunk", "mecha")):
        desc = (
            f"{prefijo_gen}, constitución ágil, mirada intensa, implante óptico discreto en la sien y "
            f"{'cabello corto asimétrico con mechas metálicas' if es_fem else 'cabello corto despeinado y cicatriz fina junto al pómulo'}."
        )
        ropa = (
            "Chaqueta técnica impermeable con cuello alto, arnés modular con conectores de datos, pantalones tácticos y botas reforzadas."
        )
        pers = "Pragmático, rápido bajo presión y escéptico ante cualquier autoridad corporativa."
        motiv = "Recuperar el control de su destino y exponer el secreto que ocultan las redes de la ciudad."
    else:
        desc = (
            f"{prefijo_gen}, complexión proporcionada y postura decidida, rasgos definidos, ojos expresivos y "
            f"{'cabello oscuro suelto en capas' if es_fem else 'cabello oscuro despeinado y mirada firme'}."
        )
        ropa = (
            "Abrigo de viaje entallado con detalles bordados, botas resistentes de cuero, guantes sin dedos y bandolera práctica."
            if es_fem
            else "Chaqueta reforzada de tela oscura con correas de cuero, camisa sobria, pantalones funcionales y botas altas de marcha."
        )
        pers = "Determinado, leal a los suyos y capaz de mantener la calma en los momentos decisivos."
        motiv = "Enfrentar el conflicto central de la obra y proteger aquello que da sentido a su camino."

    return {
        "nombre": nombre.strip(),
        "rol": rol_norm,
        "descripcion_fisica": desc,
        "ropa_tipica": ropa,
        "personalidad": pers,
        "motivacion": motiv,
    }


def _generar_sinopsis_fallback(
    titulo: str,
    genero: str,
    tono: str,
    premisa: str,
    num_capitulos: int = 5
) -> dict:
    """
    Generador sintético determinista de alta calidad para sinopsis y arcos narrativos.
    Se activa si las APIs externas están sobrecargadas (503/429) o fuera de línea.
    """
    nombre_limpio = (titulo or "").strip() or "Crónicas del Destino"
    premisa_limpia = (premisa or "").strip() or f"Una historia legendaria en un mundo de {genero} con tono {tono}."
    
    genero_lower = (genero or "").lower()
    if any(k in genero_lower for k in ["aventura", "fantasía", "fantasia"]):
        prota_nombre = "Kael"
        prota_desc = "Joven de complexión atlética, mirada decidida, cabello castaño despeinado y una cicatriz fina en la ceja."
        prota_vest = "Capa de viaje desgastada color tierra, peto de cuero reforzado, botas altas y espada corta al cinto."
        antag_nombre = "Lord Vesper"
        antag_desc = "Hombre alto de rostro severo, piel cenicienta, ojos grises penetrantes y barba recortada."
        antag_vest = "Túnica negra ceremonial con hombreras de acero oscuro y un emblema solar resquebrajado en el pecho."
        apoyo_nombre = "Lina"
        apoyo_desc = "Mujer ágil de ojos ámbar, rostro expresivo y larga trenza oscura recogida sobre el hombro."
        apoyo_vest = "Abrigo ligero de viajera con correas de cuero, grimorio encuadernado y dos dagas rúnicas en la cintura."
    elif any(k in genero_lower for k in ["ciencia", "sci-fi", "cyber", "meca"]):
        prota_nombre = "Ren 07"
        prota_desc = "Joven piloto de rasgos afilados, cabello negro corto e interfaz neural metálica visible en la sien."
        prota_vest = "Chaqueta táctica ignífuga con ribetes luminosos, guantes de pilotaje y arnés de comunicaciones."
        antag_nombre = "Dr. Valok"
        antag_desc = "Directivo veterano de expresión fría, mirada calculadora y prótesis biomecánica en el brazo izquierdo."
        antag_vest = "Abrigo corporativo impecable de cuello alto, lentes técnicos y bastón con núcleo de energía."
        apoyo_nombre = "Aria"
        apoyo_desc = "Chica delgada de mirada viva, cabello corto teñido en tonos cian y pecas suaves."
        apoyo_vest = "Visor holográfico plegable, chaleco técnico multibolsillo y consola portátil conectada a un dron."
    elif any(k in genero_lower for k in ["terror", "misterio", "thriller", "suspense"]):
        prota_nombre = "Lucas Gray"
        prota_desc = "Hombre de 34 años, investigador forense de expresión cansada, ojeras marcadas, cabello oscuro revuelto y mirada perspicaz."
        prota_vest = "Gabardina oscura desgastada, camisa arrugada, zapatos de cuero y libreta de cuero en el bolsillo."
        antag_nombre = "Víctor Morán"
        antag_desc = "Hombre de 49 años, fiscal veterano de porte rígido, mandíbula angulosa, cabello entrecano peinado hacia atrás y mirada gélida."
        antag_vest = "Abrigo largo de paño negro impecable, traje gris marengo, guantes de cuero oscuro y reloj de bolsillo plateado."
        apoyo_nombre = "Dra. Elena Vance"
        apoyo_desc = "Mujer de 42 años, patóloga forense serena, cabello recogido en un moño pulcro y mirada atenta."
        apoyo_vest = "Gafas redondas de montura fina, abrigo de lana sobrio y bata clínica doblada sobre el brazo."
    elif any(k in genero_lower for k in ["romance", "drama", "recuentos"]):
        prota_nombre = "Haru"
        prota_desc = "Estudiante creativo y reservado de expresión amable, cabello castaño suave y ojos cálidos."
        prota_vest = "Suéter holgado de punto, camisa blanca debajo, mochila de lona y cuaderno de dibujo bajo el brazo."
        antag_nombre = "Kenji"
        antag_desc = "Joven alto y carismático de sonrisa confiada, postura erguida y mirada competitiva."
        antag_vest = "Chaqueta impecable de corte moderno, reloj clásico y bufanda cuidadosamente anudada."
        apoyo_nombre = "Aoi"
        apoyo_desc = "Amiga leal de sonrisa radiante, ojos expresivos y cabello ondulado a la altura de los hombros."
        apoyo_vest = "Cárdigan colorido sobre blusa sencilla, falda cómoda y bolso cruzado lleno de pines."
    else:
        prota_nombre = "Shin"
        prota_desc = "Guerrero disciplinado de complexión firme, cabello negro azabache y mirada serena."
        prota_vest = "Armadura ligera de placas oscuras, brazales de cuero y capa corta rasgada por el viento."
        antag_nombre = "Kurogane"
        antag_desc = "Némesis imponente de mandíbula dura, cicatriz cruzada en la mejilla y expresión implacable."
        antag_vest = "Armadura completa de acero ennegrecido, capa carmesí raída y espada de doble filo."
        apoyo_nombre = "Maya"
        apoyo_desc = "Estratega ágil de rasgos definidos, ojos claros y postura siempre alerta."
        apoyo_vest = "Túnica táctica reforzada, cinturón con pergaminos cartográficos y botas de marcha."

    # Generación de capítulos coherentes (2-3 frases cada uno)
    capitulos = []
    titulos_plantilla = [
        (
            "El Despertar del Llamado",
            f"En el corazón de una región marcada por la incertidumbre, un acontecimiento inesperado altera para siempre la vida de {prota_nombre}. Mientras intenta comprender las señales que lo rodean, descubre la amenaza real que se cierne sobre los suyos. El capítulo concluye cuando decide cruzar el umbral sin garantía de regreso."
        ),
        (
            "Primeros Pasos en las Sombras",
            f"{prota_nombre} y {apoyo_nombre} recorren un territorio hostil buscando pistas sobre el origen de la crisis. Una emboscada sorpresiva pone a prueba su ingenio y revela que el enemigo controla mucho más de lo que imaginaban. Al final, un hallazgo comprometedor obliga a cambiar de rumbo de inmediato."
        ),
        (
            "El Encuentro Decisivo",
            f"En un escenario cargado de tensión, los caminos de {prota_nombre} y {antag_nombre} finalmente se cruzan cara a cara. El enfrentamiento deja al descubierto el verdadero coste personal de oponerse al plan del adversario. La retirada forzosa deja una promesa de revancha en el aire."
        ),
        (
            "La Hora Más Oscura",
            f"Tras una pérdida dolorosa y una traición inesperada, la alianza se tambalea bajo el peso de la duda. {prota_nombre} debe confrontar sus propios miedos mientras {apoyo_nombre} arriesga todo para ganar tiempo. Una verdad oculta emerge justo cuando todo parece perdido."
        ),
        (
            "El Choque de Voluntades",
            f"Todas las piezas convergen en el bastión final donde se decide el destino del mundo de '{nombre_limpio}'. {prota_nombre} enfrenta a {antag_nombre} poniendo en juego sus convicciones más profundas y todo lo que ha sacrificado. El desenlace redefine el equilibrio y abre el horizonte hacia un nuevo destino."
        ),
    ]

    total_caps = max(1, min(20, num_capitulos or 5))
    for i in range(1, total_caps + 1):
        if i <= len(titulos_plantilla):
            t_nom, t_gancho = titulos_plantilla[i - 1]
        else:
            t_nom = f"Fase {i}: El Sendero Hacia la Verdad"
            t_gancho = (
                f"En un nuevo escenario lleno de secretos, {prota_nombre} y {apoyo_nombre} siguen el rastro de {antag_nombre}. "
                f"Una revelación inesperada fractura sus planes y los obliga a tomar una decisión arriesgada. "
                f"El capítulo cierra con una amenaza inminente que eleva el precio de la victoria."
            )
        capitulos.append({
            "numero": i,
            "titulo": f"Capítulo {i}: {t_nom}",
            "gancho": t_gancho
        })

    sinopsis_dos_parrafos = (
        f"En el universo de '{nombre_limpio}', {premisa_limpia} Bajo una atmósfera marcada por el género {genero} y un tono {tono}, "
        f"{prota_nombre} se ve arrastrado a un conflicto que amenaza con destruir todo aquello que daba sentido a su existencia. "
        f"Cada paso hacia la verdad revela una red de intereses oscuros donde nadie es completamente inocente.\n\n"
        f"Mientras {antag_nombre} despliega una ambición capaz de quebrar el equilibrio del mundo, {prota_nombre} solo podrá contar con la astucia de {apoyo_nombre} "
        f"y su propia determinación para resistir. Pero vencer exigirá un coste personal irreversible: renunciar a su pasado y aceptar en quién debe convertirse "
        f"antes de que la última oportunidad se apague para siempre."
    )

    return {
        "sinopsis_contraportada": sinopsis_dos_parrafos,
        "misterio_y_mundo": (
            f"El universo de '{nombre_limpio}' se rige por pactos de silencio donde la facción liderada por {antag_nombre} "
            f"controla los registros oficiales y borra cualquier rastro del incidente original. "
            f"La única prueba física que demuestra el sabotaje —un expediente sellado con firma falsificada— fue escondida "
            f"antes de que el testigo principal desapareciera."
        ),
        "arco_principal": {
            "acto_1": f"Introducción: {prota_nombre} descubre su conexión con los acontecimientos clave y se ve forzado a tomar una decisión crucial.",
            "acto_2": f"Desarrollo: El conflicto escala cuando {antag_nombre} ejecuta su plan, obligando a {prota_nombre} y {apoyo_nombre} a forjar una alianza decisiva.",
            "acto_3": f"Clímax y Resolución: El enfrentamiento cumbre decide el porvenir de los protagonistas, cerrando el arco con una transformación irreversible."
        },
        "personajes_sugeridos": [
            {
                "nombre": prota_nombre,
                "rol": "protagonista",
                "descripcion_fisica": prota_desc,
                "vestimenta": prota_vest,
                "personalidad": f"Valiente, perseverante y leal ante las adversidades del género {genero}.",
                "motivacion": f"Superar la prueba inicial planteada en la premisa y proteger lo que más valora.",
                "vinculo": f"Desconfía inicialmente de {apoyo_nombre}, aunque ambos comparten la pérdida causada por {antag_nombre}.",
                "secreto": f"Firmó años atrás un informe incompleto que permitió a {antag_nombre} eludir el primer juicio."
            },
            {
                "nombre": antag_nombre,
                "rol": "antagonista",
                "descripcion_fisica": antag_desc,
                "vestimenta": antag_vest,
                "personalidad": "Ambicioso, implacable y con una convicción inquebrantable.",
                "motivacion": "Imponer su visión sobre el mundo sin importar las consecuencias colaterales.",
                "vinculo": f"Fue mentor o aliado cercano de {prota_nombre} antes de traicionar su juramento común.",
                "secreto": "Conserva en su caja fuerte el objeto original del crimen para chantajear a sus propios socios."
            },
            {
                "nombre": apoyo_nombre,
                "rol": "apoyo",
                "descripcion_fisica": apoyo_desc,
                "vestimenta": apoyo_vest,
                "personalidad": "Ingeniosa, protectora y con un agudo sentido de la justicia.",
                "motivacion": f"Ayudar a {prota_nombre} a recuperar las pruebas materiales antes de que sean destruidas.",
                "vinculo": f"Protege a {prota_nombre} mientras intenta evitar que repita los errores de su pasado.",
                "secreto": f"Recibe mensajes anónimos desde dentro del círculo de {antag_nombre} que aún no se atreve a mostrar."
            }
        ],
        "estructura_capitulos": capitulos,
        "temas": [genero, tono, "Destino y Superación", "Vínculos Inquebrantables"]
    }


def _generar_guion_fallback(
    titulo_proyecto: str,
    numero_capitulo: int,
    premisa: str,
    genero: str,
    tono: str,
    personajes: Optional[List[dict]] = None,
    capitulos_anteriores: Optional[List[dict]] = None
) -> dict:
    """
    Generador sintético de guion de capítulo cinematográfico estructurado por páginas y viñetas.
    """
    p_nombres = [p.get("nombre", "Protagonista") for p in (personajes or []) if isinstance(p, dict)]
    nombre_p1 = p_nombres[0] if len(p_nombres) > 0 else "Protagonista"
    nombre_p2 = p_nombres[1] if len(p_nombres) > 1 else "Aliado"

    escenas = [
        {
            "numero_pagina": 1,
            "descripcion_pagina": f"Apertura del Capítulo {numero_capitulo}: Establecimiento atmosférico del entorno en tono {tono}.",
            "tipo_layout": "splash",
            "vinetas": [
                {
                    "numero": 1,
                    "descripcion_visual": f"Gran plano general panorámico que muestra el escenario principal bajo una luz dramática.",
                    "personajes": [nombre_p1],
                    "dialogo": "",
                    "narracion": f"El viento susurraba presagios en las tierras de {titulo_proyecto}...",
                    "emocion": "contemplativa",
                    "angulo_camara": "gran plano general"
                },
                {
                    "numero": 2,
                    "descripcion_visual": f"Plano medio de {nombre_p1} ajustando su equipo y mirando fijamente hacia el horizonte.",
                    "personajes": [nombre_p1],
                    "dialogo": "No podemos dar marcha atrás ahora.",
                    "narracion": "",
                    "emocion": "determinación",
                    "angulo_camara": "plano medio"
                },
                {
                    "numero": 3,
                    "descripcion_visual": f"Primer plano intenso de la mirada de {nombre_p1}, reflejando la determinación inquebrantable.",
                    "personajes": [nombre_p1],
                    "dialogo": "Es hora de enfrentar la verdad.",
                    "narracion": "",
                    "emocion": "intensidad",
                    "angulo_camara": "primer plano"
                }
            ]
        },
        {
            "numero_pagina": 2,
            "descripcion_pagina": f"Encuentro y tensión: {nombre_p1} y {nombre_p2} coordinan su siguiente movimiento.",
            "tipo_layout": "dialogue",
            "vinetas": [
                {
                    "numero": 1,
                    "descripcion_visual": f"Plano medio con escorzo donde {nombre_p2} se acerca alertando sobre una presencia cercana.",
                    "personajes": [nombre_p1, nombre_p2],
                    "dialogo": "¿Sientes eso? Algo está cambiando en el aire.",
                    "narracion": "",
                    "emocion": "alerta",
                    "angulo_camara": "plano medio con escorzo"
                },
                {
                    "numero": 2,
                    "descripcion_visual": f"Primer plano de {nombre_p1} preparando su técnica y agudizando los sentidos.",
                    "personajes": [nombre_p1],
                    "dialogo": "Mantente cerca. No bajaremos la guardia.",
                    "narracion": "",
                    "emocion": "tensión",
                    "angulo_camara": "primer plano"
                },
                {
                    "numero": 3,
                    "descripcion_visual": f"Plano americano dinámico de ambos listos para la acción inminente.",
                    "personajes": [nombre_p1, nombre_p2],
                    "dialogo": "¡Listos!",
                    "narracion": "El destino comenzaba a acelerar su marcha...",
                    "emocion": "adrenalina",
                    "angulo_camara": "plano americano"
                }
            ]
        },
        {
            "numero_pagina": 3,
            "descripcion_pagina": f"Clímax del episodio: Revelación o impacto visual que deja al lector en vilo.",
            "tipo_layout": "action",
            "vinetas": [
                {
                    "numero": 1,
                    "descripcion_visual": f"Plano picado rápido que muestra una sombra o poder desatándose a gran velocidad.",
                    "personajes": [nombre_p1],
                    "dialogo": "¡Cuidado!",
                    "narracion": "",
                    "emocion": "sorpresa",
                    "angulo_camara": "plano picado"
                },
                {
                    "numero": 2,
                    "descripcion_visual": f"Gran viñeta de impacto con líneas cinéticas intensas y choque de fuerzas.",
                    "personajes": [nombre_p1, nombre_p2],
                    "dialogo": "—¡¡HAAAH!!—",
                    "narracion": "",
                    "emocion": "impacto",
                    "angulo_camara": "contrapicado dramático"
                },
                {
                    "numero": 3,
                    "descripcion_visual": f"Detalle en primer plano del misterio revelado al disiparse el polvo.",
                    "personajes": [nombre_p1],
                    "dialogo": "Esto... no puede ser verdad.",
                    "narracion": "Continuará en el próximo capítulo...",
                    "emocion": "asombro",
                    "angulo_camara": "primer plano"
                }
            ]
        }
    ]

    return {
        "titulo_capitulo": f"Capítulo {numero_capitulo}: El Eco de la Leyenda",
        "sinopsis": f"En este capítulo, {nombre_p1} y sus aliados dan un paso decisivo ante los eventos de '{titulo_proyecto}'. La tensión se eleva a medida que se desvelan secretos cruciales.",
        "num_paginas": len(escenas),
        "tono_capitulo": tono,
        "escenas": escenas
    }


def _limpiar_y_acotar_idea_rapida(texto: str, max_chars: int = 420) -> str:
    """
    Limpia etiquetas internas filtradas por el LLM (ej. 'Detonante inesperado:', 'Escenario sugerido:',
    'Conflicto:', 'Giro:', markdown, viñetas) y garantiza una idea concisa (<= max_chars)
    que siempre cierra en punto final sin cortarse a mitad de frase.
    """
    if not texto or not isinstance(texto, str):
        return ""

    t = texto.strip()
    # Eliminar markdown, negritas y comillas envolventes
    t = re.sub(r"[*_`#]+", "", t)
    t = t.strip().strip('"').strip("'").strip("«»“”")

    # Eliminar etiquetas internas al inicio de línea o en mitad del texto
    patron_etiquetas = re.compile(
        r"(?:^|\n|\s*[•\-–—]\s*|\s+)"
        r"(?:detonante(?:\s+(?:inesperado|sugerido|inicial|principal))?|"
        r"escenario(?:\s+(?:sugerido|principal|inicial))?|"
        r"conflicto(?:\s+(?:central|principal|sugerido))?|"
        r"giro(?:\s+(?:dram[aá]tico|inesperado|final|sugerido))?|"
        r"premisa(?:\s+(?:inicial|principal|sugerida))?|"
        r"idea(?:\s+r[aá]pida)?|"
        r"sinopsis|"
        r"resumen|"
        r"propuesta|"
        r"protagonista)"
        r"\s*:\s*",
        flags=re.IGNORECASE,
    )
    t = patron_etiquetas.sub(" ", t)
    # Limpiar viñetas y saltos de línea
    t = re.sub(r"[\r\n]+", " ", t)
    t = re.sub(r"\s*[-•–—]\s+", " ", t)
    t = re.sub(r"\s{2,}", " ", t).strip().strip('"').strip("'").strip("«»“”")

    if not t:
        return ""

    # Acotar a max_chars preservando frases completas cuando sea posible
    if len(t) > max_chars:
        recorte = t[:max_chars]
        # Buscar el último cierre de frase completo (. ! ?) dentro del presupuesto
        ultimo_cierre = max(recorte.rfind("."), recorte.rfind("!"), recorte.rfind("?"))
        if ultimo_cierre >= int(max_chars * 0.45):
            t = recorte[: ultimo_cierre + 1].strip()
        else:
            # Cortar en último espacio limpio sin dejar preposiciones/artículos colgando
            t = recorte.rsplit(" ", 1)[0].strip() if " " in recorte else recorte.strip()
            t = re.sub(
                r"(?:\s+(?:de|del|la|el|los|las|un|una|en|con|por|para|que|y|o|a|al|su|sus|como|cuando|donde|mientras))+$",
                "",
                t,
                flags=re.IGNORECASE,
            ).strip()

    # Garantizar cierre limpio en punto final si el modelo se cortó sin puntuación
    t = t.rstrip(" ,;:-–—")
    if t and t[-1] not in ".!?":
        # Si ya hay una frase completa anterior y el final parece truncado a mitad de cláusula,
        # solo recortamos si el texto original rozaba el límite; en todo caso aseguramos cierre en punto.
        t = f"{t}."

    # Capitalizar la primera letra si quedó en minúscula tras eliminar una etiqueta
    if t and t[0].islower():
        t = t[0].upper() + t[1:]

    return t


class TextEngine:
    """
    Motor textual polimórfico para guiones, fichas de personajes,
    análisis de estilo y diálogos de cómic/manga.
    """

    def __init__(self):
        self.ollama_url = OLLAMA_BASE_URL
        self.ollama_model = OLLAMA_MODEL_PRIMARY
        self.ollama_model_secondary = OLLAMA_MODEL_SECONDARY
        self.ollama_model_fast = OLLAMA_MODEL_FAST
        self.pollinations_url = POLLINATIONS_TEXT_URL
        self.last_telemetry: Dict[str, Any] = {
            "provider": "ollama-local",
            "model": self.ollama_model,
            "latency_ms": 0
        }

    async def _generar_local(
        self,
        prompt: str,
        system_prompt: Optional[str] = None,
        formato_json: bool = False,
        temperature: float = 0.7,
        repeat_penalty: Optional[float] = None,
        max_tokens: Optional[int] = None,
        usar_modelo_rapido: bool = False,
        timeout: float = 180.0,
    ) -> str:
        """
        Ejecuta la inferencia en la instancia local de Ollama (`/api/chat`) con
        cascada automática qwen3:14b -> gemma3:12b (o phi4-mini -> gemma3:12b en modo rápido)
        y limpieza de <think>...</think>.
        """
        from services.ai_router import (
            ollama_chat_async,
            get_ollama_model_primary,
            get_ollama_model_secondary,
            get_ollama_model_fast,
        )

        messages = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": prompt})

        modelos = (
            [get_ollama_model_fast(), get_ollama_model_secondary()]
            if usar_modelo_rapido
            else [get_ollama_model_primary(), get_ollama_model_secondary()]
        )

        try:
            content, telemetry = await ollama_chat_async(
                messages=messages,
                models=modelos,
                temperature=temperature,
                json_mode=formato_json,
                timeout=timeout,
                max_tokens=max_tokens,
                repeat_penalty=repeat_penalty,
            )
            self.last_telemetry = dict(telemetry)
            return content
        except Exception as e:
            raise Exception(f"Error en motor textual local (Ollama): {str(e)}")

    async def _generar_cloud_free(
        self,
        prompt: str,
        system_prompt: Optional[str] = None,
        formato_json: bool = False,
        temperature: float = 0.7,
        repeat_penalty: Optional[float] = None,
        max_tokens: Optional[int] = None,
    ) -> str:
        """
        Ejecuta la inferencia en proveedores Cloud sin coste con reintentos y backoff:
        1. Google Gemini Free Tier (si GEMINI_API_KEY está configurado)
        2. Fallback público gratuito vía Pollinations (Qwen 2.5 / OpenAI format)
        """
        # Intento 1: Gemini Free Tier si existe API Key
        if GEMINI_API_KEY:
            try:
                from services.gemini_service import gemini_service
                prompt_completo = f"{system_prompt}\n\n{prompt}" if system_prompt else prompt
                return await gemini_service._llamar_con_retry(prompt_completo, usar_cache=False)
            except Exception as e:
                print(f"[WARN] Gemini Cloud Free fallo o agoto cuota ({e}). Probando fallback Pollinations Qwen...")

        # Intento 2: Pollinations Text API con 2 reintentos y 1.5s backoff
        ultimo_err = None
        for intento in range(2):
            try:
                messages = []
                if system_prompt:
                    messages.append({"role": "system", "content": system_prompt})
                messages.append({"role": "user", "content": prompt})

                payload = {
                    "messages": messages,
                    "model": "qwen",
                    "temperature": temperature,
                    "jsonMode": formato_json
                }

                async with httpx.AsyncClient(timeout=45.0) as client:
                    resp = await client.post(
                        f"{self.pollinations_url}/",
                        json=payload,
                        headers={"Content-Type": "application/json"}
                    )
                    if resp.status_code == 200 and resp.text.strip():
                        return resp.text
                    
                    # Fallback con GET simple
                    resp_get = await client.get(
                        f"{self.pollinations_url}/{httpx.URL(prompt).raw_path.decode('utf-8', errors='ignore')}",
                        params={"model": "qwen", "system": system_prompt or ""}
                    )
                    if resp_get.status_code == 200 and resp_get.text.strip():
                        return resp_get.text

                    raise Exception(f"Pollinations devolvio codigo {resp.status_code}")

            except Exception as err:
                ultimo_err = err
                print(f"[WARN] Intento {intento + 1}/2 fallo en Pollinations ({err}).")
                if intento < 1:
                    await asyncio.sleep(1.5)

        raise Exception(f"Error en motor textual Cloud Free: {str(ultimo_err)}")

    async def generar_texto(
        self,
        prompt: str,
        system_prompt: Optional[str] = None,
        formato_json: bool = False,
        modo: str = "local",
        temperature: float = 0.7,
        repeat_penalty: Optional[float] = None,
        max_tokens: Optional[int] = None,
        usar_modelo_rapido: bool = False,
        timeout: float = 180.0,
    ) -> str:
        """Genera texto enrutando por defecto a Ollama Local (AI_PROVIDER_MODE=local)."""
        provider_mode = os.getenv("AI_PROVIDER_MODE", "local").lower()
        if provider_mode == "local" or modo == "local":
            return await self._generar_local(
                prompt,
                system_prompt,
                formato_json,
                temperature=temperature,
                repeat_penalty=repeat_penalty,
                max_tokens=max_tokens,
                usar_modelo_rapido=usar_modelo_rapido,
                timeout=timeout,
            )
        return await self._generar_cloud_free(
            prompt,
            system_prompt,
            formato_json,
            temperature=temperature,
            repeat_penalty=repeat_penalty,
            max_tokens=max_tokens,
        )

    # ─── MÉTODOS DE DOMINIO MANGA / CÓMIC CON BLINDAJE Y RETRY ───────────────

    async def generar_idea_rapida(
        self,
        genre: str = "shonen",
        tone: str = "épico",
        language: str = "es",
        modo_idea: str = "premisa",
        estilo_visual: Optional[str] = None,
        capitulo_num: Optional[int] = None,
        contexto_narrativo: str = "",
        excluir_ideas: Optional[List[str]] = None,
        titulo_proyecto: Optional[str] = None,
        ideas_previas: Optional[List[str]] = None,
        orientacion_usuario: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Brújula Creativa / Asistente de Premisa (Logline de 3 pilares) con español natural impecable
        (temperature=0.80, repeat_penalty=1.10).
        - Caso A (con `orientacion_usuario`): NO inyecta semillas aleatorias; estructura la orientación
          del autor + título + género/tono en una premisa coherente de serie/cómic (2-3 frases, 40-70 palabras).
        - Caso B (sin `orientacion_usuario`): selecciona como máximo 1 único detonante/eje temático
          coherente (nunca apila 4 elementos aleatorios inconexos) y lo combina con el título y la fórmula de Logline.
        - Modo 'capitulo': lee la Biblia Narrativa Unificada y propone un conflicto/giro en continuidad.
        """
        from data.style_bibles import get_style_bible, get_narrative_tone
        from services.ai_router import (
            get_ai_provider_mode,
            get_ollama_model_fast,
            get_ollama_model_secondary,
            get_openai_client,
            limpiar_etiquetas_razonamiento,
            ollama_chat_async,
        )

        t0 = time.time()
        lang_map = {
            "es": "Español natural e idiomático",
            "de": "Deutsch",
            "en": "English",
            "fr": "Français",
            "it": "Italiano",
            "ja": "日本語",
            "zh": "中文",
        }
        lang_code = (language or "es").split("-")[0].lower()
        idioma_nombre = lang_map.get(lang_code, language or "Español")

        modo_norm = (modo_idea or "premisa").strip().lower()
        if modo_norm not in ("premisa", "capitulo"):
            modo_norm = "premisa"

        biblia_estilo = get_style_bible(estilo_visual) if estilo_visual else {}
        nombre_estilo = biblia_estilo.get("nombre_oficial") or estilo_visual or "Estilo propio"
        tono_estilo = get_narrative_tone(estilo_visual) if estilo_visual else ""

        # Fusionar excluir_ideas e ideas_previas (últimas 5 únicas)
        excluir_limpias: List[str] = []
        vistas_ex = set()
        for raw_ex in [*(excluir_ideas or []), *(ideas_previas or [])]:
            if isinstance(raw_ex, str) and raw_ex.strip():
                limpia = raw_ex.strip()
                k = limpia.lower()
                if k not in vistas_ex:
                    vistas_ex.add(k)
                    excluir_limpias.append(limpia)
        excluir_limpias = excluir_limpias[-5:]

        orientacion_limpia = (orientacion_usuario or "").strip()
        tiene_orientacion = bool(orientacion_limpia)

        # Caso A (orientacion_usuario presente): CERO semillas aleatorias que contaminen al autor.
        # Caso B (sin orientacion_usuario): sortear banco para extraer COMO MÁXIMO 1 único detonante/eje temático.
        semilla: Dict[str, str] = {}
        if not tiene_orientacion:
            semilla = seleccionar_semilla_variacion(
                estilo_visual=estilo_visual,
                genero=genre,
                excluir_ideas=excluir_limpias,
            )

        titulo_limpio = (titulo_proyecto or "").strip()
        tiene_titulo_real = bool(titulo_limpio and titulo_limpio.lower() not in _TITULOS_GENERICOS_PLACEHOLDER)
        bloque_titulo = ""
        if tiene_titulo_real:
            bloque_titulo = (
                f"\nVÍNCULO OBLIGATORIO CON EL TÍTULO DEL PROYECTO:\n"
                f"El proyecto se titula '{titulo_limpio}'. "
                "Si el título contiene nombres propios de persona o un dúo, úsalos OBLIGATORIAMENTE como "
                "protagonistas de la premisa sin cambiarlos ni sustituirlos por otros nombres inventados. "
                "Si el título alude a un lugar, objeto o concepto, intégralo como núcleo central de la trama.\n"
            )

        bloque_orientacion = ""
        if tiene_orientacion:
            bloque_orientacion = (
                "\nORIENTACIÓN CREATIVA DEL AUTOR (BASE PRINCIPAL OBLIGATORIA — RESPETA LITERALMENTE "
                "TODOS LOS NOMBRES, PROFESIONES, AMBIENTACIÓN Y CONFLICTOS INDICADOS; COMPLETA CON CRITERIO "
                "SOLO LO QUE FALTE Y PROHIBIDO INTRODUCIR OBJETOS O TRAMAS ALEATORIAS AJENAS):\n"
                f"{orientacion_limpia}\n"
            )

        bloque_exclusiones = ""
        if excluir_limpias:
            lista_ex = "\n".join(f"- {item[:180]}" for item in excluir_limpias)
            bloque_exclusiones = (
                "\nPROPUESTAS PREVIAS YA MOSTRADAS EN ESTA SESIÓN "
                "(PROHIBIDO REPETIR EL MISMO ENFOQUE, ESCENARIOS, OBJETOS, GAGS O TRAMAS SIMILARES):\n"
                f"{lista_ex}\n"
            )

        bloque_semilla = ""
        if not tiene_orientacion and semilla.get("detonante"):
            bloque_semilla = (
                "\nSEMILLA DE VARIACIÓN CREATIVA (1 ÚNICO EJE DETONANTE — intégralo de forma orgánica y coherente "
                "sin apilar otros objetos ni gags inconexos; PROHIBIDO escribir etiquetas como 'Detonante:', 'Escenario:' o 'Giro:'):\n"
                f"- Único detonante central sugerido: {semilla['detonante']}\n"
            )

        formula_logline = (
            "FÓRMULA OBLIGATORIA DE PREMISA BASE (LOGLINE DE SERIE/CÓMIC, 2-3 FRASES CLARAS, 40-70 PALABRAS):\n"
            "1) Quiénes son y dónde están (nombres propios, oficio/rol y relación clara entre ellos).\n"
            "2) Un único detonante central que rompe su rutina (NUNCA una lista de 3 gags u objetos inconexos).\n"
            "3) El choque de motivaciones o dilema principal que sostendrá todo el cómic "
            "(ej. dos caracteres opuestos ante un mismo hallazgo o crisis: uno quiere hacer lo correcto y el otro aprovecharlo).\n"
            "PROHIBICIONES ESTRICTAS:\n"
            "- Prohibido describir una única escena o viñeta aislada o mezclar múltiples objetos/gags sin relación.\n"
            "- Prohibido cerrar con frases moralizantes o de ensayo ('resalta los absurdos de...', 'demuestra el valor de...', 'refleja la importancia de...').\n"
        )

        if modo_norm == "capitulo":
            cap_label = capitulo_num or 1
            system_prompt = (
                "Eres un editor y guionista jefe de cómic y manga experto en continuidad narrativa. "
                "Escribe ÚNICAMENTE un párrafo conciso de 2 a 3 frases completas (40-70 palabras, máximo 380 caracteres) "
                "proponiendo un único conflicto concreto y su dilema principal para continuar la historia en el capítulo indicado, "
                "respetando la sinopsis del proyecto, su título, su estilo editorial y los NOMBRES REALES del elenco registrado. "
                f"{REGLA_ESPANOL_IMPECABLE} "
                f"{REGLAS_EDITORIALES_PROFUNDIDAD_V2} "
                "Prohibido cerrar con frases moralizantes o de ensayo ('resalta los absurdos de...', 'demuestra el valor de...', 'refleja la importancia de...'). "
                "PROHIBIDO mencionar, escribir o concatenar el nombre o ID técnico del estilo visual dentro del relato "
                "(nunca escribas 'cosmosmitologico', 'seinenpsicologico', 'shonen_legendario' ni el identificador del estilo en la historia). "
                "PROHIBIDO imprimir encabezados o etiquetas ('Detonante:', 'Escenario:', 'Conflicto:', 'Giro:', 'Premisa:'), "
                "viñetas, comillas, markdown o repetir palabras en bucle. Termina siempre con punto final. "
                f"CRÍTICO: Escribe el 100% de la respuesta en {idioma_nombre}."
            )
            ctx_bloque = contexto_narrativo.strip() or (
                f"Estilo visual: {nombre_estilo}. Tono del estilo: {tono_estilo}. Género: {genre}. Tono: {tone}."
            )
            user_prompt = (
                f"Genera una propuesta breve y coherente (2-3 frases completas, 40-70 palabras, máx. 380 caracteres) para el Capítulo {cap_label} "
                f"que continúe de forma orgánica la trama del proyecto.\n"
                f"{bloque_titulo}"
                f"{bloque_orientacion}\n"
                f"CONTEXTO NARRATIVO DEL PROYECTO:\n{ctx_bloque}\n"
                f"{bloque_semilla}"
                f"{bloque_exclusiones}"
                "\nDevuelve ÚNICAMENTE el párrafo final en prosa fluida (2-3 frases completas, máx. 380 caracteres), sin etiquetas ni títulos."
            )
        else:
            system_prompt = (
                "Eres un creador galardonado de cómic y manga experto en construir premisas (loglines) claras, sólidas y fieles a su género. "
                "Escribe ÚNICAMENTE una premisa coherente de serie/cómic de 2 a 3 frases completas (40 a 70 palabras, máximo 400 caracteres) "
                "siguiendo la estructura de 3 pilares: (1) quiénes son y dónde están, (2) un único detonante central, "
                "y (3) el choque de motivaciones o dilema principal que sostiene toda la obra. "
                "Prohibido describir una sola escena/viñeta aislada, mezclar múltiples gags u objetos inconexos o cerrar con frases moralizantes "
                "o de ensayo ('resalta los absurdos de...', 'demuestra el valor de...', 'refleja la importancia de...'). "
                f"{REGLA_ESPANOL_IMPECABLE} "
                f"{REGLAS_EDITORIALES_PROFUNDIDAD_V2} "
                "PROHIBIDO mencionar, escribir o concatenar el nombre o ID técnico del estilo visual dentro del relato "
                "(nunca escribas 'cosmosmitologico', 'seinenpsicologico', 'shonen_legendario' ni el identificador del estilo en la historia). "
                "PROHIBIDO imprimir encabezados o etiquetas ('Detonante:', 'Detonante inesperado:', 'Escenario:', 'Escenario sugerido:', 'Conflicto:', 'Giro:', 'Premisa:'), "
                "listas, comillas, markdown o repetir palabras en bucle. Termina siempre con punto final. "
                f"CRÍTICO: Escribe el 100% de la respuesta en {idioma_nombre}."
            )
            ctx_editorial = f"\nCONTEXTO DEL PROYECTO:\n{contexto_narrativo.strip()}\n" if contexto_narrativo.strip() else ""
            user_prompt = (
                f"Redacta una premisa (logline) coherente y fiel a estos parámetros editoriales:\n"
                f"- Estilo visual: {nombre_estilo}\n"
                f"- Identidad narrativa del estilo: {tono_estilo or 'Cómic profesional con identidad propia'}\n"
                f"- Género: {genre or 'shonen'}\n"
                f"- Tono: {tone or 'épico'}\n"
                f"{bloque_titulo}"
                f"{bloque_orientacion}"
                f"{ctx_editorial}"
                f"{bloque_semilla}"
                f"\n{formula_logline}"
                f"{bloque_exclusiones}"
                "\nDevuelve ÚNICAMENTE el párrafo final (2-3 frases claras, 40-70 palabras, máx. 400 caracteres), sin etiquetas, sin comillas y sin cierre moralizante."
            )

        idea_texto = ""
        provider = "ollama-local"
        modelo_utilizado = get_ollama_model_fast()

        def _es_bucle_lexico(txt: str) -> bool:
            palabras = re.findall(r"[a-zA-ZáéíóúÁÉÍÓÚñÑüÜ]{4,}", txt.lower())
            if len(palabras) >= 6:
                for i in range(len(palabras) - 1):
                    if palabras[i] == palabras[i + 1]:
                        return True
                from collections import Counter
                top_w, top_c = Counter(palabras).most_common(1)[0]
                if top_c >= max(4, int(len(palabras) * 0.35)):
                    return True
            return False

        if get_ai_provider_mode() == "local":
            try:
                content, telemetry = await ollama_chat_async(
                    messages=[
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt},
                    ],
                    models=[get_ollama_model_fast(), get_ollama_model_secondary()],
                    temperature=0.80,
                    repeat_penalty=1.10,
                    timeout=30.0,
                    max_tokens=220,
                )
                c = _limpiar_y_acotar_idea_rapida(content, max_chars=420)
                if len(c) > 20 and not _es_bucle_lexico(c):
                    idea_texto = c
                    provider = telemetry.get("provider", "ollama-local")
                    modelo_utilizado = telemetry.get("model", get_ollama_model_fast())
            except Exception as err_local:
                print(f"[WARN] [ollama-local] Falló generar_idea_rapida: {err_local}")
        else:
            provider = "freellmapi"
            try:
                cli = get_openai_client(timeout=10.0)
                m = os.getenv("DEFAULT_TEXT_MODEL", "gemini-2.5-flash")
                resp = cli.chat.completions.create(
                    model=m,
                    messages=[
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt},
                    ],
                    temperature=0.80,
                    max_tokens=220,
                    timeout=10.0,
                )
                if resp.choices and resp.choices[0].message.content:
                    c = _limpiar_y_acotar_idea_rapida(
                        limpiar_etiquetas_razonamiento(resp.choices[0].message.content),
                        max_chars=420,
                    )
                    if len(c) > 20 and not _es_bucle_lexico(c):
                        idea_texto = c
                        modelo_utilizado = m
            except Exception as err_m:
                print(f"[WARN] Error generando flash idea en Cloud: {err_m}")

        latency_ms = max(1, int((time.time() - t0) * 1000))

        if not idea_texto:
            # Fallback sintético coherente (sin apilar 4 semillas aleatorias)
            excluir_norm = {e.lower() for e in excluir_limpias}
            det_unico = semilla.get("detonante") or "un hallazgo inesperado que altera el equilibrio de su rutina"
            if tiene_orientacion:
                base_or = orientacion_limpia.rstrip(".!?")
                if tiene_titulo_real and titulo_limpio.lower() not in base_or.lower():
                    candidatas_fb = [
                        f"En '{titulo_limpio}', {base_or}. El choque entre sus decisiones opuestas desencadena una escalada de conflictos que pondrá a prueba su relación.",
                        f"Partiendo de la premisa de '{titulo_limpio}', {base_or}. Cada intento por salirse con la suya complica el dilema central y arrastra a quienes los rodean.",
                    ]
                else:
                    candidatas_fb = [
                        f"{base_or}. El choque entre sus motivaciones opuestas desata una cadena de decisiones arriesgadas que pondrá a prueba su vínculo.",
                        f"{base_or}. A medida que intentan imponer su postura, el dilema central se complica y los obliga a enfrentarse a consecuencias imprevistas.",
                    ]
            elif modo_norm == "capitulo":
                cap_label = capitulo_num or 1
                nombres_detectados = re.findall(r"^- ([^(\n|]+)\s*\(", contexto_narrativo, flags=re.MULTILINE)
                nombres_detectados = [n.strip() for n in nombres_detectados if n.strip() and "Todavía" not in n]
                p1 = nombres_detectados[0] if len(nombres_detectados) >= 1 else (titulo_limpio if tiene_titulo_real else "el protagonista")
                p2 = nombres_detectados[1] if len(nombres_detectados) >= 2 else "su aliado más cercano"
                candidatas_fb = [
                    f"En el Capítulo {cap_label}, {p1} y {p2} ven alterados sus planes por {det_unico}. Mientras uno apuesta por actuar con prudencia y el otro por arriesgarlo todo, su choque de criterios amenaza con quebrar su alianza.",
                    f"Tras lo ocurrido en el capítulo anterior, {det_unico} obliga a {p1} y {p2} a tomar partido antes de que sea tarde. Sus objetivos enfrentados desatan una crisis que redefine el rumbo de la historia.",
                ]
            else:
                if lang_code == "en":
                    subj_en = titulo_limpio if tiene_titulo_real else "two contrasting partners"
                    candidatas_fb = [
                        f"In a {genre or 'comic'} series with a {tone or 'dramatic'} tone, {subj_en} face {det_unico}. Torn between opposing motivations, every choice pushes their uneasy alliance to the brink.",
                    ]
                elif lang_code == "de":
                    candidatas_fb = [
                        f"In einer {genre or 'Comic'}-Geschichte mit {tone or 'dramatischem'} Ton stehen ungleiche Gefährten vor einem unerwarteten Auslöser, der ihre gegensätzlichen Ziele auf eine harte Probe stellt.",
                    ]
                else:
                    if tiene_titulo_real:
                        candidatas_fb = [
                            f"La rutina de {titulo_limpio} salta por los aires a raíz de {det_unico}. Atrapados en un mismo dilema con intereses opuestos, cada decisión complica su alianza y eleva las consecuencias.",
                            f"Cuando {det_unico} irrumpe en la vida cotidiana de {titulo_limpio}, sus formas opuestas de afrontar el problema chocan de frente. Lo que empieza como un pequeño desacuerdo se convierte en el motor de todo el conflicto.",
                        ]
                    else:
                        candidatas_fb = [
                            f"Dos personajes de caracteres opuestos ven alterada su vida cotidiana por {det_unico}. Mientras uno intenta hacer lo correcto y el otro busca sacar partido, su choque de intereses desata un conflicto imparable.",
                            f"Un dúo improbable se ve envuelto en {det_unico} en el peor momento posible. Sus motivaciones enfrentadas convierten cada intento de solución en una crisis mayor.",
                        ]
            elegidas = [c for c in candidatas_fb if c.lower() not in excluir_norm]
            idea_texto = _limpiar_y_acotar_idea_rapida(elegidas[0] if elegidas else candidatas_fb[0], max_chars=420)
            provider = "local_fallback"
            modelo_utilizado = "logline-fallback"

        return {
            "idea": idea_texto,
            "semilla_variacion": semilla,
            "modo": modo_norm,
            "ai_telemetry": {
                "provider": provider,
                "model": modelo_utilizado,
                "latency_ms": latency_ms,
            },
        }

    async def enriquecer_personajes_desde_guion(
        self,
        personajes_pendientes: List[dict],
        contexto_narrativo: str = "",
        estilo_visual: Optional[str] = None,
        modo: str = "local",
    ) -> List[dict]:
        """
        Enriquece con Ollama + Biblia Narrativa una lista de personajes extraídos del guion o incompletos.
        Garantiza género y edad explícitos, descripción física concreta, vestimenta fiel al estilo/época,
        personalidad y motivación, y prohíbe rotundamente placeholders genéricos.
        """
        if not personajes_pendientes:
            return []

        from data.style_bibles import get_style_bible, get_narrative_tone

        biblia_estilo = get_style_bible(estilo_visual) if estilo_visual else {}
        nombre_estilo = biblia_estilo.get("nombre_oficial") or estilo_visual or "Estilo propio"
        tono_estilo = get_narrative_tone(estilo_visual) if estilo_visual else ""

        resumen_pendientes = []
        for item in personajes_pendientes:
            if not isinstance(item, dict) or not (item.get("nombre") or "").strip():
                continue
            partes = [f"- Nombre exacto: {item['nombre'].strip()}"]
            if item.get("rol"):
                partes.append(f"Rol sugerido: {item['rol']}")
            if item.get("descripcion_fisica") and not es_texto_placeholder_personaje(item.get("descripcion_fisica")):
                partes.append(f"Rasgos conocidos: {item['descripcion_fisica']}")
            if item.get("ropa_tipica") and not es_texto_placeholder_personaje(item.get("ropa_tipica")):
                partes.append(f"Ropa conocida: {item['ropa_tipica']}")
            if item.get("pista_escena"):
                partes.append(f"Aparición en guion: {str(item['pista_escena'])[:260]}")
            resumen_pendientes.append(" | ".join(partes))

        if not resumen_pendientes:
            return []

        system_prompt = (
            "Eres un director de arte y editor jefe de cómic y manga. "
            "Tu misión es redactar fichas completas, concretas y visualmente dibujables para cada personaje solicitado. "
            f"{REGLA_ESPANOL_IMPECABLE} "
            "REGLA ESTRICTA DE COHERENCIA DE GÉNERO: el género gramatical de 'descripcion_fisica', 'ropa_tipica' y 'personalidad' "
            "DEBE coincidir al 100% con cómo se menciona al personaje en la sinopsis y capítulos; PROHIBIDO etiquetar como "
            "'varón', 'hombre' o 'chico' a un personaje descrito como 'amiga', 'compañera', 'chica', 'ella' o con 'vestido'/'falda', y viceversa. "
            "Todo personaje recurrente con peso en la historia (acusado, mentor, cómplice) debe llevar nombre propio y ficha coherente. "
            "PROHIBIDO devolver frases genéricas o placeholders como 'Personaje que aparece en el Capítulo 1' o 'Atuendo acorde a la escena'. "
            "Responde ÚNICAMENTE con un JSON válido (objeto con clave 'personajes' que contiene un array)."
        )

        prompt = f"""Enriquece la ficha visual y narrativa de los siguientes personajes respetando fielmente la obra y su estilo visual.

ESTILO EDITORIAL:
- Estilo visual: {nombre_estilo} ({estilo_visual or 'propio'})
- Tono y ambientación del estilo: {tono_estilo}

CONTEXTO NARRATIVO DE LA OBRA:
{contexto_narrativo or 'Obra de cómic original.'}

PERSONAJES A ENRIQUECER:
{chr(10).join(resumen_pendientes)}

REQUISITOS OBLIGATORIOS PARA CADA PERSONAJE:
1. "nombre": EXACTAMENTE el mismo nombre proporcionado.
2. "rol": uno de protagonista|coprotagonista|antagonista|rival|mentor|apoyo|secundario.
3. "descripcion_fisica": DEBE comenzar indicando explícitamente género y edad aproximada (ej. "Hombre de 38 años...", "Mujer de 25 años..."), seguido de complexión, rostro, peinado, color de ojos y rasgos distintivos coherentes con el estilo {nombre_estilo}. Mínimo 15 palabras.
4. "ropa_tipica": vestimenta completa, materiales, colores, calzado y accesorios/armas coherentes con la época y el estilo {nombre_estilo}. Mínimo 10 palabras.
5. "personalidad": rasgos psicológicos concretos y actitud dominante.
6. "motivacion": objetivo específico del personaje dentro de la trama descrita.

Responde ÚNICAMENTE con este JSON:
{{
  "personajes": [
    {{
      "nombre": "Nombre exacto",
      "rol": "protagonista",
      "descripcion_fisica": "Hombre/Mujer de XX años, ...",
      "ropa_tipica": "Descripción detallada de ropa y accesorios...",
      "personalidad": "Rasgos concretos...",
      "motivacion": "Objetivo dentro de la historia..."
    }}
  ]
}}"""

        mapa_enriquecidos: Dict[str, dict] = {}
        try:
            raw = await self.generar_texto(
                prompt,
                system_prompt,
                formato_json=True,
                modo=modo,
                temperature=0.65,
                repeat_penalty=1.10,
                timeout=90.0,
            )
            parsed = _reparar_y_parsear_json(raw)
            lista_llm = []
            if isinstance(parsed, dict) and isinstance(parsed.get("personajes"), list):
                lista_llm = parsed["personajes"]
            elif isinstance(parsed, list):
                lista_llm = parsed
            for entry in lista_llm:
                if isinstance(entry, dict) and (entry.get("nombre") or "").strip():
                    mapa_enriquecidos[entry["nombre"].strip().lower()] = entry
        except Exception as e:
            print(f"[WARN] enriquecer_personajes_desde_guion fallback local ({e})")

        resultado: List[dict] = []
        roles_validos = {"protagonista", "coprotagonista", "antagonista", "rival", "mentor", "apoyo", "secundario"}
        for orig in personajes_pendientes:
            if not isinstance(orig, dict) or not (orig.get("nombre") or "").strip():
                continue
            nom = orig["nombre"].strip()
            llm_item = mapa_enriquecidos.get(nom.lower()) or {}
            fallback = _sintetizar_ficha_personaje_sin_placeholder(
                nombre=nom,
                rol=llm_item.get("rol") or orig.get("rol") or "secundario",
                estilo_visual=estilo_visual,
                pista_escena=str(orig.get("pista_escena") or ""),
            )

            rol_raw = (llm_item.get("rol") or orig.get("rol") or fallback["rol"]).strip().lower()
            rol_final = rol_raw if rol_raw in roles_validos else fallback["rol"]

            desc_cand = (
                llm_item.get("descripcion_fisica")
                or llm_item.get("descripcion")
                or orig.get("descripcion_fisica")
                or ""
            ).strip()
            if es_texto_placeholder_personaje(desc_cand) or len(desc_cand) < 20:
                desc_final = fallback["descripcion_fisica"]
            else:
                desc_final = desc_cand

            ropa_cand = (
                llm_item.get("ropa_tipica")
                or llm_item.get("vestimenta")
                or orig.get("ropa_tipica")
                or orig.get("vestimenta")
                or ""
            ).strip()
            if es_texto_placeholder_personaje(ropa_cand) or len(ropa_cand) < 12:
                ropa_final = fallback["ropa_tipica"]
            else:
                ropa_final = ropa_cand

            pers_cand = (llm_item.get("personalidad") or orig.get("personalidad") or "").strip()
            pers_final = pers_cand if len(pers_cand) >= 8 else fallback["personalidad"]

            mot_cand = (llm_item.get("motivacion") or orig.get("motivacion") or "").strip()
            mot_final = mot_cand if len(mot_cand) >= 8 else fallback["motivacion"]

            resultado.append({
                "nombre": nom,
                "rol": rol_final,
                "descripcion_fisica": desc_final,
                "ropa_tipica": ropa_final,
                "vestimenta": ropa_final,
                "personalidad": pers_final,
                "motivacion": mot_final,
            })

        return resultado

    async def generar_sinopsis_proyecto(
        self,
        titulo: str,
        genero: str,
        tono: str,
        premisa: str,
        num_capitulos: int = 5,
        modo: str = "cloud_free",
        contexto_narrativo: str = "",
        estilo_visual: Optional[str] = None,
    ) -> dict:
        """Genera la sinopsis general y estructura de arcos narrativos con tolerancia a fallos."""
        from data.style_bibles import get_narrative_tone

        tono_estilo_txt = get_narrative_tone(estilo_visual) if estilo_visual else ""
        bloque_contexto = ""
        if contexto_narrativo and contexto_narrativo.strip():
            bloque_contexto = f"\nBIBLIA NARRATIVA DEL PROYECTO (RESPETAR IDENTIDAD Y ELENCO EXISTENTE):\n{contexto_narrativo.strip()}\n"
        elif tono_estilo_txt:
            bloque_contexto = f"\nESTILO VISUAL Y TONO EDITORIAL:\n- Estilo: {estilo_visual}\n- Guía narrativa: {tono_estilo_txt}\n"

        premisa_limpia = (premisa or "").strip()
        es_premisa_rica = len(premisa_limpia) >= 350
        bloque_fidelidad_estricta = ""
        if es_premisa_rica:
            bloque_fidelidad_estricta = (
                "\nMODO FIDELIDAD ESTRICTA AL AUTOR (PREMISA DETALLADA >= 350 CARACTERES — PRIORIDAD ABSOLUTA):\n"
                "- PROHIBIDO contradecir el género, el tono o el género gramatical de los personajes definidos por el autor.\n"
                "- PROHIBIDO renombrar o alterar lugares, facciones u objetos clave escritos por el autor (conserva su nombre exacto literal).\n"
                "- PROHIBIDO inventar sistemas de magia, ciencia ficción o tecnología (gravedad flotante, servidores digitales, algoritmos, teletransporte) que no estén en la premisa del autor.\n"
                "- CONSISTENCIA ESTRICTA DE ELENCO: todos los personajes con nombre propio que aparezcan en los resúmenes de los capítulos DEBEN figurar obligatoriamente en 'personajes_sugeridos' (prohibido inventar nombres nuevos en los capítulos que no estén en la lista de personajes).\n"
                "- CONTINUIDAD DE ARCO INICIAL: en proyectos pensados para continuar o centrados en una gran búsqueda, el último capítulo del arco inicial debe cerrar este primer arco con un clímax sólido y dejar abierta la puerta a futuros capítulos.\n"
            )

        nota_sys_fidelidad = (
            "MODO FIDELIDAD ESTRICTA AL AUTOR ACTIVO: respeta al pie de la letra tono, nombres de lugares/objetos, "
            "reglas realistas o propias del mundo y elenco cerrado sin inventar tecnología/magia ajena ni personajes sueltos en capítulos. "
            if es_premisa_rica
            else ""
        )

        system_prompt = (
            "Eres un editor jefe y guionista profesional de manga y cómic con 20 años de experiencia. "
            f"{REGLA_ESPANOL_IMPECABLE} "
            "Utiliza ÚNICAMENTE elementos presentes en la premisa, la sinopsis y el elenco del proyecto actual; "
            "prohibido inventar arquetipos, ambientaciones o géneros ajenos al género activo. "
            "FIDELIDAD ESTRICTA A LA PREMISA DEL AUTOR: conserva literalmente todos los nombres propios, lugares, "
            "organizaciones y conflictos concretos que haya escrito el autor en su premisa; prohibido reemplazarlos o ignorarlos. "
            f"{nota_sys_fidelidad}"
            f"{REGLAS_EDITORIALES_PROFUNDIDAD_V2} "
            "Genera respuestas exclusivamente en formato JSON válido, sin explicaciones ni markdown."
        )
        prompt = f"""Desarrolla la estructura narrativa completa y detallada para un cómic llamado "{titulo}".

DATOS DEL PROYECTO:
- Género: {genero}
- Tono: {tono}
- Premisa del autor (FIDELIDAD OBLIGATORIA): {premisa}
- Número de capítulos: {num_capitulos}
{bloque_contexto}{bloque_fidelidad_estricta}
REQUISITOS ESTRICTOS DE CALIDAD, PROFUNDIDAD Y CONTINUIDAD:
1. FIDELIDAD AL AUTOR Y HECHOS TANGIBLES: Conserva intactos todos los nombres propios, lugares, organizaciones y conflictos de la premisa. Sustituye cualquier abstracción vacía ("verdad oculta", "capas del engaño", "oscuro secreto", "fuerzas misteriosas") por hechos tangibles: un crimen o incidente específico del pasado, una prueba material concreta, un lugar reconocible y una consecuencia real.
2. "sinopsis_contraportada": debe tener 2 párrafos completos separados por salto de línea (entre 120 y 180 palabras en total), cubriendo ambientación, conflicto central, coste personal para el protagonista y gancho dramático final.
3. "misterio_y_mundo": 2 a 3 frases concretando las reglas reales del entorno, la facción o antagonismo activo y el hecho/secreto central tangible que articula la historia.
4. "personajes_sugeridos": devuelve entre 3 y 5 personajes principales coherentes con la premisa y el estilo editorial. PROHIBIDO usar etiquetas genéricas de arquetipo ('El Mentor', 'La Víctima', 'El Sabio', 'La Entidad', 'El Acusado', 'El Guardián'): cada personaje DEBE llevar nombre propio acorde a la ambientación + ocupación o rol concreto. REGLA INQUEBRANTABLE DE ELENCO COMPLETO: TODO nombre propio de persona citado en "sinopsis_contraportada", "misterio_y_mundo", "arco_principal", "estructura_capitulos" o dentro del campo "vinculo"/"secreto" de cualquier personaje DEBE figurar obligatoriamente en "personajes_sugeridos" (si es un secundario irrelevante sin ficha, elimínalo o descríbelo sin nombre propio). Para cada personaje devuelve OBLIGATORIAMENTE POR SEPARADO:
   - "descripcion_fisica": DEBE empezar siempre indicando explícitamente género y edad aproximada (<género y edad>, rostro, complexión, cabello, ojos y rasgos distintivos).
   - "vestimenta": vestimenta completa, materiales, calzado y accesorios propios de la época y el género del proyecto (NUNCA dejar vacío ni usar frases genéricas).
   - "personalidad": rasgos psicológicos concretos E INDISPENSABLEMENTE su **rasgo de voz y actitud al hablar** (registro verbal, ironía, timidez, verborrea, frialdad o coletilla característica) para que se refleje luego en los diálogos.
   - "vinculo": relación personal, deuda o fricción concreta con otro personaje nombrado del elenco (y cómo se tratan al hablar entre sí).
   - "secreto": hecho material o pasado concreto que oculta al resto del elenco y cuya revelación alteraría la trama.
5. "estructura_capitulos": genera exactamente {num_capitulos} capítulos progresivos y sustanciosos donde:
   - Cada capítulo tiene un "titulo" ÚNICO y evocador (PROHIBIDO repetir títulos entre capítulos).
   - Cada campo "gancho" DEBE ser un desarrollo sustancioso de **4 a 5 frases completas** que mencione explícitamente por nombre a los personajes de "personajes_sugeridos" (y del elenco registrado si existe) y cubra OBLIGATORIAMENTE los 4 pilares:
     (1) **Escenario y situación inicial** concreta del episodio;
     (2) **Conflicto o enredo principal** con acciones físicas y decisiones concretas de los personajes (nunca abstracciones);
     (3) **Subtrama, complicación o revelación intermedia** que tuerce el plan inicial;
     (4) **Clímax del capítulo y gancho/remate final** que enlace directamente con el siguiente capítulo.
6. TODO el texto debe estar en español natural e impecable, sin neologismos, palabras cortadas ni anglicismos/galicismos sin traducir.

Responde ÚNICAMENTE con esta estructura JSON:
{{
  "sinopsis_contraportada": "<párrafo 1 con ambientación y conflicto central>\\n\\n<párrafo 2 con coste personal, fuerzas enfrentadas y gancho dramático (120-180 palabras)>",
  "misterio_y_mundo": "<2-3 frases concretando reglas del entorno, facción/antagonismo real y hecho/secreto central tangible>",
  "arco_principal": {{
    "acto_1": "<presentación y detonante tangible>",
    "acto_2": "<escalada del conflicto, subtramas y punto de quiebre>",
    "acto_3": "<clímax, revelación de secretos y resolución con coste real>"
  }},
  "personajes_sugeridos": [
    {{
      "nombre": "<nombre propio acorde a la ambientación>",
      "rol": "protagonista|antagonista|apoyo",
      "descripcion_fisica": "<género y edad aproximada, rostro, complexión, cabello, ojos y rasgos físicos detallados>",
      "vestimenta": "<vestimenta y accesorios coherentes con la época y género>",
      "personalidad": "<rasgos de carácter + rasgo distintivo de voz y actitud al hablar>",
      "motivacion": "<qué busca y cuál es su coste personal>",
      "vinculo": "<relación personal o tensa con otro personaje nombrado y tono en sus diálogos>",
      "secreto": "<hecho concreto que oculta al resto del elenco>"
    }}
  ],
  "estructura_capitulos": [
    {{
      "numero": 1,
      "titulo": "<título único y evocador del capítulo>",
      "gancho": "<desarrollo sustancioso de 4 a 5 frases completas con nombres del elenco: (1) escenario y situación inicial, (2) conflicto/enredo principal con acciones físicas, (3) subtrama o complicación intermedia que tuerce el plan, y (4) clímax y gancho/remate final enlazado al siguiente capítulo>"
    }}
  ],
  "temas": ["<tema 1>", "<tema 2>", "<tema 3>"]
}}"""

        for intento in range(2):
            try:
                raw = await self.generar_texto(
                    prompt,
                    system_prompt,
                    formato_json=True,
                    modo=modo,
                    temperature=0.72,
                    repeat_penalty=1.10,
                    max_tokens=4200,
                )
                datos = _reparar_y_parsear_json(raw)
                if isinstance(datos, dict) and ("sinopsis_contraportada" in datos or "arco_principal" in datos or "personajes_sugeridos" in datos):
                    # Limpiar cualquier etiqueta HTML (<p>, </p>, <br>, <b>) devuelta por el LLM
                    for k_txt in ("sinopsis_contraportada", "sinopsis_general", "sinopsis", "misterio_y_mundo"):
                        if isinstance(datos.get(k_txt), str):
                            datos[k_txt] = limpiar_html_texto(datos[k_txt])
                    arco = datos.get("arco_principal")
                    if isinstance(arco, dict):
                        for ak, av in list(arco.items()):
                            if isinstance(av, str):
                                arco[ak] = limpiar_html_texto(av)
                    pers_sug = datos.get("personajes_sugeridos")
                    if isinstance(pers_sug, list):
                        for p_item in pers_sug:
                            if not isinstance(p_item, dict):
                                continue
                            for pk in ("nombre", "descripcion_fisica", "vestimenta", "ropa_tipica", "personalidad", "motivacion", "vinculo", "secreto"):
                                if isinstance(p_item.get(pk), str):
                                    p_item[pk] = limpiar_html_texto(p_item[pk])
                    # Normalizar alias 'capitulos' -> 'estructura_capitulos', unicidad de títulos y HTML
                    if "estructura_capitulos" not in datos and isinstance(datos.get("capitulos"), list):
                        datos["estructura_capitulos"] = datos["capitulos"]
                    caps = datos.get("estructura_capitulos")
                    if isinstance(caps, list):
                        titulos_vistos = set()
                        for idx_c, cap_item in enumerate(caps, start=1):
                            if not isinstance(cap_item, dict):
                                continue
                            num_c = cap_item.get("numero") or idx_c
                            cap_item["numero"] = num_c
                            tit = limpiar_html_texto(cap_item.get("titulo") or f"Capítulo {num_c}") or f"Capítulo {num_c}"
                            if tit.lower() in titulos_vistos:
                                tit = f"{tit} (Parte {num_c})"
                            titulos_vistos.add(tit.lower())
                            cap_item["titulo"] = tit
                            if isinstance(cap_item.get("gancho"), str):
                                cap_item["gancho"] = limpiar_html_texto(cap_item["gancho"])
                            elif isinstance(cap_item.get("resumen"), str):
                                cap_item["gancho"] = limpiar_html_texto(cap_item["resumen"])
                    return datos
            except Exception as e:
                print(f"[WARN] Intento {intento + 1}/2 fallo en generar sinopsis ({modo}): {e}")
                if intento < 1:
                    await asyncio.sleep(1.5)

        # Fallback sintético local ante cualquier fallo externo o 503
        print(f"[INFO] Activando generador sintetico de sinopsis de alta calidad (fallback local resiliente)...")
        return _generar_sinopsis_fallback(titulo, genero, tono, premisa, num_capitulos)

    async def generar_guion_capitulo(
        self,
        titulo_proyecto: str,
        numero_capitulo: int,
        premisa: str,
        genero: str,
        tono: str,
        personajes: Optional[List[dict]] = None,
        capitulos_anteriores: Optional[List[dict]] = None,
        system_prompt_estilo: Optional[str] = None,
        modo: str = "cloud_free",
        contexto_narrativo: str = "",
        num_paginas_objetivo: int = 4,
        vinetas_por_pagina: int = 4,
    ) -> dict:
        """
        Genera el guion completo de un capítulo con viñetas ricas, mini-arco por página y diálogos elaborados.
        Usa un esquema JSON compacto y genera en lotes seguros para evitar truncamientos:
        - vinetas_por_pagina >= 5 -> 1 página por llamada (máx. 1 página, max_tokens >= 3200)
        - vinetas_por_pagina <= 4 -> máx. 2 páginas por llamada
        Incluye reintento único de página incompleta/truncada antes del relleno de emergencia y puente anti-bucle.
        """
        total_paginas = max(1, min(24, int(num_paginas_objetivo or 4)))
        target_vinetas = max(1, min(8, int(vinetas_por_pagina or 4)))
        nombres_elenco: List[str] = []
        contexto_personajes = ""
        if personajes:
            lineas_p = []
            for p in personajes:
                if not isinstance(p, dict):
                    continue
                nom = (p.get("nombre") or "").strip()
                if not nom:
                    continue
                nombres_elenco.append(nom)
                rol_p = (p.get("rol") or "secundario").strip()
                desc_p = (p.get("descripcion_fisica") or "").strip()
                ropa_p = (p.get("ropa_tipica") or p.get("vestimenta") or "").strip()
                pers_p = (p.get("personalidad") or "").strip()
                mot_p = (p.get("motivacion") or "").strip()
                detalles = [f"- {nom} ({rol_p})"]
                if desc_p and not es_texto_placeholder_personaje(desc_p):
                    detalles.append(f"Físico: {desc_p}")
                if ropa_p and not es_texto_placeholder_personaje(ropa_p):
                    detalles.append(f"Ropa: {ropa_p}")
                if pers_p:
                    detalles.append(f"Personalidad: {pers_p}")
                if mot_p:
                    detalles.append(f"Motivación: {mot_p}")
                lineas_p.append(" | ".join(detalles))
            if lineas_p:
                contexto_personajes = (
                    "\nELENCO CERRADO REGISTRADO DEL PROYECTO (USA EXACTAMENTE ESTOS NOMBRES):\n"
                    + "\n".join(lineas_p)
                    + "\nREGLA INQUEBRANTABLE DE ELENCO: Usa EXCLUSIVAMENTE los nombres exactos de esta lista "
                    f"({', '.join(nombres_elenco)}). PROHIBIDO inventar protagonistas sustitutos o renombrar personajes existentes."
                )

        contexto_anterior = ""
        if capitulos_anteriores:
            contexto_anterior = (
                "\nCONTINUIDAD OBLIGATORIA — RESUMEN DE CAPÍTULOS ANTERIORES:\n"
                + "\n".join(
                    [
                        f"- Cap {c['numero']} ({c.get('titulo') or 'Sin título'}): {c.get('sinopsis') or 'Sin resumen'}"
                        for c in capitulos_anteriores
                        if isinstance(c, dict)
                    ]
                )
                + "\nREGLA DE CONTINUIDAD: Este capítulo DEBE continuar directamente las consecuencias, heridas, pistas y conflictos abiertos en los capítulos anteriores."
            )

        nota_estilo = f"\nESTILO VISUAL: {system_prompt_estilo[:240]}" if system_prompt_estilo else ""
        bloque_biblia = f"\nBIBLIA NARRATIVA UNIFICADA:\n{contexto_narrativo.strip()}\n" if contexto_narrativo and contexto_narrativo.strip() else ""
        directiva_voz = _directiva_voz_por_genero(
            genero=genero,
            tono=tono,
            estilo_info=f"{system_prompt_estilo or ''} {contexto_narrativo[:300] if contexto_narrativo else ''}",
        )

        system_prompt = (
            "Eres un guionista profesional de manga y cómic (mangaka) obsesivo con la continuidad, el ritmo de página y los diálogos vivos. "
            f"{REGLA_ESPANOL_IMPECABLE} "
            "Escribe guiones cinematográficos ricos con descripciones visuales detalladas (acción concreta + expresión corporal/facial + detalle del entorno) "
            "y diálogos elaborados con réplica y carácter propio. "
            f"{REGLAS_EDITORIALES_PROFUNDIDAD_V2} "
            f"{DIRECTIVA_DIALOGOS_SUBTEXTO_V2} "
            f"{directiva_voz} "
            "ESTRUCTURA DRAMÁTICA OBLIGATORIA POR PÁGINA: cada página debe construir un mini-arco narrativo completo "
            "(viñetas iniciales de situación/tensión -> desarrollo/escalada central -> remate visual o verbal en la última viñeta: "
            "gag cómico en Comedia/Bruguera, revelación o cliffhanger en Drama/Misterio/Acción). "
            "En cada viñeta, coloca el encuadre exacto en el campo 'plano' (y 'angulo_camara') usando uno de: "
            "'Gran plano general', 'Plano general', 'Plano entero', 'Plano americano', 'Plano medio', 'Primer plano', "
            "'Plano detalle', 'Picado', 'Contrapicado'; y NUNCA empieces 'descripcion_visual' con el nombre del plano "
            "(prohibido escribir 'Primer plano: ...' o 'Contrapicado: ...' dentro de 'descripcion_visual'). "
            "PROHIBIDO mencionar la palabra 'cámara' dentro de 'descripcion_visual' (nunca escribas 'mira a la cámara', "
            "'hacia la cámara' ni 'la cámara se mueve'; usa 'mira al frente' o describe directamente la acción física). "
            "Utiliza ÚNICAMENTE elementos presentes en la sinopsis y el elenco del proyecto actual; "
            "prohibido inventar arquetipos o ambientaciones ajenas al género activo. "
            "Responde estrictamente en JSON válido, compacto y sin markdown."
        )

        ejemplo_pers = nombres_elenco[0] if nombres_elenco else "<nombre_del_elenco>"
        mapa_canonico = {n.lower(): n for n in nombres_elenco}

        def _normalizar_escenas_lote(escenas_raw: list, pag_inicio: int, pag_fin_lote: int) -> List[dict]:
            planos_rotacion = [
                "Plano general",
                "Plano medio",
                "Plano americano",
                "Primer plano",
                "Plano detalle",
                "Contrapicado",
                "Picado",
                "Plano entero",
            ]
            escenas_norm: List[dict] = []
            num_esperado_lote = max(1, pag_fin_lote - pag_inicio + 1)
            for idx_e, esc in enumerate(escenas_raw[:num_esperado_lote]):
                if not isinstance(esc, dict):
                    continue
                esc_copia = dict(esc)
                esc_copia["numero_pagina"] = pag_inicio + idx_e
                vinetas_norm = []
                for idx_v, vin in enumerate((esc_copia.get("vinetas") or [])[:target_vinetas], start=1):
                    if not isinstance(vin, dict):
                        continue
                    vin_copia = dict(vin)
                    vin_copia["numero"] = idx_v
                    raw_list = vin_copia.get("personajes_en_escena") or vin_copia.get("personajes") or []
                    if isinstance(raw_list, str):
                        raw_list = [x.strip() for x in raw_list.split(",") if x.strip()]
                    norm_list = []
                    for item in raw_list:
                        if not isinstance(item, str) or not item.strip():
                            continue
                        nom_clean = mapa_canonico.get(item.strip().lower(), item.strip())
                        if nom_clean not in norm_list:
                            norm_list.append(nom_clean)
                    desc_v = (vin_copia.get("descripcion_visual") or "").lower()
                    for n_low, n_real in mapa_canonico.items():
                        if n_low and n_low in desc_v and n_real not in norm_list:
                            norm_list.append(n_real)
                    vin_copia["personajes"] = norm_list
                    vin_copia["personajes_en_escena"] = list(norm_list)
                    for vk in ("descripcion_visual", "dialogo", "narracion"):
                        if isinstance(vin_copia.get(vk), str):
                            vin_copia[vk] = limpiar_html_texto(vin_copia[vk])
                    vin_copia = _extraer_y_normalizar_plano_vineta(vin_copia)
                    vinetas_norm.append(vin_copia)

                desc_pag_limpia = limpiar_html_texto(esc_copia.get("descripcion_pagina") or "")
                esc_copia["descripcion_pagina"] = desc_pag_limpia

                # Garantizar exactamente `target_vinetas` viñetas por página si el LLM devolvió menos
                while len(vinetas_norm) < target_vinetas:
                    n_v = len(vinetas_norm) + 1
                    plano_pad = planos_rotacion[(n_v - 1) % len(planos_rotacion)]
                    pers_pad = list(vinetas_norm[-1].get("personajes") or ([nombres_elenco[0]] if nombres_elenco else [])) if vinetas_norm else ([nombres_elenco[0]] if nombres_elenco else [])
                    base_desc = desc_pag_limpia or f"Continuación de la escena en la página {esc_copia['numero_pagina']}."
                    vinetas_norm.append({
                        "numero": n_v,
                        "plano": plano_pad,
                        "angulo_camara": plano_pad,
                        "descripcion_visual": f"{base_desc} Transición visual de la acción (viñeta {n_v}).",
                        "personajes": pers_pad,
                        "personajes_en_escena": list(pers_pad),
                        "dialogo": "",
                        "narracion": "",
                        "emocion": "tensión",
                    })

                esc_copia["vinetas"] = vinetas_norm
                escenas_norm.append(esc_copia)

            # Si el LLM devolvió menos páginas de las solicitadas en el lote, completar el tramo
            while len(escenas_norm) < num_esperado_lote:
                p_num = pag_inicio + len(escenas_norm)
                pers_fb = [nombres_elenco[0]] if nombres_elenco else []
                escenas_norm.append({
                    "numero_pagina": p_num,
                    "descripcion_pagina": f"Desarrollo narrativo de la página {p_num} del Capítulo {numero_capitulo}.",
                    "tipo_layout": "standard",
                    "vinetas": [
                        {
                            "numero": idx_p,
                            "plano": planos_rotacion[(idx_p - 1) % len(planos_rotacion)],
                            "angulo_camara": planos_rotacion[(idx_p - 1) % len(planos_rotacion)],
                            "descripcion_visual": f"Escena de continuidad en la página {p_num}, viñeta {idx_p}.",
                            "personajes": list(pers_fb),
                            "personajes_en_escena": list(pers_fb),
                            "dialogo": "",
                            "narracion": "",
                            "emocion": "tensión",
                        }
                        for idx_p in range(1, target_vinetas + 1)
                    ],
                })
            return escenas_norm

        def _dialogo_parece_truncado(texto_dial: Any) -> bool:
            if not isinstance(texto_dial, str):
                return False
            d = texto_dial.strip()
            if not d:
                return False
            # Comillas dobles sin cerrar
            if d.count('"') % 2 == 1:
                return True
            # Si termina en puntuación de cierre natural, está completo
            if d[-1] in '.!?…»"”\'—)':
                return False
            # Sin puntuación final y acaba en conector/palabra corta colgante o frase larga cortada
            ultimo_tok = re.findall(r"[A-Za-zÁÉÍÓÚÜÑáéíóúüñ]+", d.lower())
            conectores_colgantes = {
                "si", "que", "de", "del", "la", "el", "los", "las", "un", "una",
                "en", "con", "por", "para", "y", "o", "a", "al", "pero", "porque",
                "cuando", "donde", "como", "mi", "tu", "su", "me", "te", "se", "le", "lo",
            }
            if ultimo_tok and ultimo_tok[-1] in conectores_colgantes:
                return True
            return len(d) >= 14

        def _pagina_necesita_reintento(esc_raw: Any) -> bool:
            if not isinstance(esc_raw, dict):
                return True
            vinetas_raw = [v for v in (esc_raw.get("vinetas") or []) if isinstance(v, dict)]
            min_vinetas_ok = max(1, int(target_vinetas * 0.7 + 0.9999))  # ceil(0.7 * target_vinetas)
            if len(vinetas_raw) < min_vinetas_ok:
                return True
            for v in vinetas_raw[:target_vinetas]:
                if _dialogo_parece_truncado(v.get("dialogo")):
                    return True
            return False

        # Dividir en lotes seguros para evitar truncado JSON y viñetas clonadas:
        # - vinetas_por_pagina >= 5 -> 1 página por llamada (holgura total para 5-8 viñetas ricas)
        # - vinetas_por_pagina <= 4 -> máx. 2 páginas por llamada
        max_pags_lote = 1 if target_vinetas >= 5 else 2
        lotes: List[tuple] = []
        pag_actual = 1
        while pag_actual <= total_paginas:
            pag_fin = min(pag_actual + max_pags_lote - 1, total_paginas)
            lotes.append((pag_actual, pag_fin))
            pag_actual = pag_fin + 1

        titulo_final = ""
        sinopsis_final = ""
        tono_final = tono
        escenas_totales: List[dict] = []
        resumenes_paginas_previas: List[str] = []
        puente_continuidad = ""

        def _construir_prompt_tramo(
            pag_ini: int,
            pag_fin_tramo: int,
            lote_num: int,
            total_lotes: int,
            puente_txt: str,
            resumenes_prev: List[str],
            es_reintento_pagina: bool = False,
        ) -> str:
            num_pags_tramo = pag_fin_tramo - pag_ini + 1
            bloque_lote = ""
            if total_lotes > 1 or es_reintento_pagina:
                etiqueta_tramo = (
                    f"REINTENTO DE PÁGINA {pag_ini} (entrega TODAS las {target_vinetas} viñetas completas con diálogos cerrados)"
                    if es_reintento_pagina
                    else f"Lote {lote_num}/{total_lotes}"
                )
                bloque_lote = (
                    f"\nTRAMO ACTIVO DEL CAPÍTULO: {etiqueta_tramo} — "
                    f"genera EXACTAMENTE {num_pags_tramo} {'página numerada' if num_pags_tramo == 1 else 'páginas numeradas'} "
                    f"del {pag_ini} al {pag_fin_tramo} (de un capítulo total de {total_paginas} páginas)."
                )
            if resumenes_prev or puente_txt:
                bloque_prev = ""
                if resumenes_prev:
                    bloque_prev = (
                        "\nRESUMEN CRONOLÓGICO DE PÁGINAS YA GENERADAS EN ESTE CAPÍTULO:\n"
                        + "\n".join(resumenes_prev)
                    )
                bloque_lote += (
                    f"{bloque_prev}"
                    f"\nPUENTE DE CONTINUIDAD INMEDIATA (CONTINÚA JUSTO DESPUÉS DE ESTA ACCIÓN Y ESTADO EMOCIONAL):\n"
                    f"{puente_txt}\n"
                    "REGLA ANTI-BUCLE OBLIGATORIA: PROHIBIDO reiniciar la escena o repetir ataques/eventos que ya "
                    "ocurrieron en páginas anteriores. Avanza obligatoriamente al siguiente paso cronológico del capítulo."
                )

            return f"""Crea el guion cinematográfico y elaborado del Capítulo {numero_capitulo} para el cómic "{titulo_proyecto}".

INFORMACIÓN DEL EPISODIO:
- Género: {genero} | Tono: {tono}
- Premisa / Foco del Capítulo {numero_capitulo}: {premisa}
- Páginas a generar en esta respuesta: EXACTAMENTE {num_pags_tramo} páginas (numeradas de {pag_ini} a {pag_fin_tramo}).
- Viñetas por página: EXACTAMENTE {target_vinetas} viñetas en CADA página (numeradas de 1 a {target_vinetas}).
{bloque_lote}
{bloque_biblia}
{contexto_personajes}
{contexto_anterior}
{nota_estilo}

REGLAS ESTRICTAS DE ESTRUCTURA, DIÁLOGOS ELABORADOS Y DISEÑO VISUAL:
- Genera EXACTAMENTE {num_pags_tramo} páginas en "escenas" (páginas {pag_ini} a {pag_fin_tramo}), con EXACTAMENTE {target_vinetas} viñetas en cada página.
- MINI-ARCO OBLIGATORIO POR PÁGINA: cada página DEBE tener inicio de situación/tensión en las primeras viñetas, desarrollo/escalada en las centrales y un **remate visual o verbal contundente** en la última viñeta de la página (gag cómico en Comedia/Bruguera, revelación o cliffhanger en Drama/Misterio/Acción).
- CADA VIÑETA debe indicar el encuadre exacto en "plano" y "angulo_camara" ("Gran plano general", "Plano general", "Plano entero", "Plano americano", "Plano medio", "Primer plano", "Plano detalle", "Picado", "Contrapicado"), variando los planos según el ritmo dramático.
- DESCRIPCIÓN VISUAL CINEMATOGRÁFICA: en "descripcion_visual" redacta 1 a 2 frases ricas que incluyan OBLIGATORIAMENTE **acción física concreta + expresión corporal/facial + detalle reconocible del entorno** y los NOMBRES EXACTOS de los personajes en cuadro. PROHIBIDO empezar o repetir el nombre del plano dentro de "descripcion_visual" (ej. NO escribir "Primer plano: ...").
- PROHIBIDO REFERENCIAS A LA CÁMARA: en "descripcion_visual" NUNCA escribas "mira a la cámara", "hacia la cámara" ni "la cámara se mueve" (usa "mira al frente" o describe directamente la acción).
- EVITA TEXTO LITERAL EN IMÁGENES: en "descripcion_visual" evita pedir frases largas escritas dentro de carteles, pantallas o letreros (SDXL deforma texto largo); coloca ese texto en "dialogo" o en la cartela "narracion".
- DIÁLOGOS ELABORADOS CON RÉPLICA Y CUOTA >= 75 %: al menos el 75 % de las viñetas DEBEN incluir diálogo con sustancia en "dialogo" o cartela narrativa en "narracion" (**entre 10 y 30 palabras** cuando hay réplica o intercambio, permitiendo intercambios breves de 2 intervenciones `Personaje A: "..." / Personaje B: "..."` en viñetas de conversación). PROHIBIDAS las frases vacías o telegráficas ("¡Vamos!", "¿Estás bien?", "Ten cuidado" sin contexto).
- {directiva_voz}
- Aprovecha los secretos, vínculos, voces de personaje y reglas del mundo presentes en la Biblia Narrativa para añadir tensión, subtramas y un cierre con giro o cliffhanger.
- CADA VIÑETA debe incluir "personajes" y "personajes_en_escena" con los nombres exactos del elenco registrado que aparecen físicamente en esa viñeta.
- Utiliza ÚNICAMENTE elementos presentes en la sinopsis y el elenco del proyecto actual; prohibido inventar arquetipos ajenos al género activo o protagonistas sustitutos.

Responde ÚNICAMENTE en JSON válido y compacto con este formato:
{{
  "titulo_capitulo": "<título único del capítulo>",
  "sinopsis": "<resumen concreto de 2-3 frases del capítulo en continuidad>",
  "num_paginas": {total_paginas},
  "tono_capitulo": "{tono}",
  "escenas": [
    {{
      "numero_pagina": {pag_ini},
      "descripcion_pagina": "<mini-arco de la página: situación, escalada y remate final>",
      "tipo_layout": "splash|dialogue|action|transition",
      "vinetas": [
        {{
          "numero": 1,
          "plano": "Gran plano general|Plano general|Plano entero|Plano americano|Plano medio|Primer plano|Plano detalle|Picado|Contrapicado",
          "descripcion_visual": "<1-2 frases cinematográficas sin prefijo de plano ni menciones a la cámara: acción concreta, expresión corporal/facial, detalle del entorno y nombre exacto del personaje>",
          "personajes": ["{ejemplo_pers}"],
          "personajes_en_escena": ["{ejemplo_pers}"],
          "dialogo": "<diálogo elaborado de 10-30 palabras o intercambio breve de 2 intervenciones con voz propia>",
          "narracion": "",
          "emocion": "<emoción>",
          "angulo_camara": "Gran plano general|Plano general|Plano entero|Plano americano|Plano medio|Primer plano|Plano detalle|Picado|Contrapicado"
        }}
      ]
    }}
  ]
}}"""

        for idx_lote, (pag_inicio, pag_fin) in enumerate(lotes):
            prompt = _construir_prompt_tramo(
                pag_ini=pag_inicio,
                pag_fin_tramo=pag_fin,
                lote_num=idx_lote + 1,
                total_lotes=len(lotes),
                puente_txt=puente_continuidad,
                resumenes_prev=resumenes_paginas_previas,
            )

            ultimo_error: Optional[Exception] = None
            datos_lote: Optional[dict] = None
            for intento in range(2):
                try:
                    raw = await self.generar_texto(
                        prompt,
                        system_prompt,
                        formato_json=True,
                        modo=modo,
                        temperature=0.72,
                        repeat_penalty=1.10,
                        max_tokens=3600,
                    )
                    datos = _reparar_y_parsear_json(raw)
                    if isinstance(datos, dict) and ("titulo_capitulo" in datos or "escenas" in datos):
                        datos_lote = datos
                        break
                    ultimo_error = ValueError("Respuesta JSON incompleta al generar el guion del capítulo.")
                except Exception as e:
                    ultimo_error = e
                    print(f"[WARN] Intento {intento + 1}/2 fallo en generar guion lote {idx_lote + 1}/{len(lotes)} ({modo}): {e}")
                    if intento < 1:
                        await asyncio.sleep(1.5)

            if datos_lote is None:
                # Prohibido devolver plantillas genéricas que sobrescriban el capítulo real del usuario
                raise RuntimeError(
                    f"Ollama no respondió a tiempo al generar el guion del capítulo ({ultimo_error})."
                )

            if not titulo_final and (datos_lote.get("titulo_capitulo") or "").strip():
                titulo_final = str(datos_lote["titulo_capitulo"]).strip()
            if not sinopsis_final and (datos_lote.get("sinopsis") or "").strip():
                sinopsis_final = str(datos_lote["sinopsis"]).strip()
            if datos_lote.get("tono_capitulo"):
                tono_final = str(datos_lote["tono_capitulo"]).strip()

            escenas_raw_lote = list(datos_lote.get("escenas")) if isinstance(datos_lote.get("escenas"), list) else []

            # Reintento único por página aislada antes del relleno de emergencia si llegó con < 70 % de viñetas
            # o con diálogo truncado sin cerrar.
            num_esperado_lote = max(1, pag_fin - pag_inicio + 1)
            escenas_verificadas_raw: List[dict] = []
            for offset_p in range(num_esperado_lote):
                p_obj_num = pag_inicio + offset_p
                esc_cand = escenas_raw_lote[offset_p] if offset_p < len(escenas_raw_lote) else None
                if _pagina_necesita_reintento(esc_cand):
                    try:
                        prompt_reintento = _construir_prompt_tramo(
                            pag_ini=p_obj_num,
                            pag_fin_tramo=p_obj_num,
                            lote_num=idx_lote + 1,
                            total_lotes=len(lotes),
                            puente_txt=puente_continuidad,
                            resumenes_prev=resumenes_paginas_previas,
                            es_reintento_pagina=True,
                        )
                        raw_retry = await self.generar_texto(
                            prompt_reintento,
                            system_prompt,
                            formato_json=True,
                            modo=modo,
                            temperature=0.72,
                            repeat_penalty=1.10,
                            max_tokens=3600,
                        )
                        datos_retry = _reparar_y_parsear_json(raw_retry)
                        escs_retry = datos_retry.get("escenas") if isinstance(datos_retry, dict) else None
                        if isinstance(escs_retry, list) and escs_retry and isinstance(escs_retry[0], dict):
                            v_orig = len(esc_cand.get("vinetas") or []) if isinstance(esc_cand, dict) else 0
                            v_new = len(escs_retry[0].get("vinetas") or [])
                            if v_new >= v_orig or not _pagina_necesita_reintento(escs_retry[0]):
                                esc_cand = escs_retry[0]
                    except Exception as err_retry:
                        print(f"[WARN] Reintento aislado de página {p_obj_num} falló ({err_retry}); aplicando normalización.")
                if isinstance(esc_cand, dict):
                    escenas_verificadas_raw.append(esc_cand)

            escenas_lote = _normalizar_escenas_lote(
                escenas_verificadas_raw,
                pag_inicio=pag_inicio,
                pag_fin_lote=pag_fin,
            )
            escenas_totales.extend(escenas_lote)

            # Registrar resumen de 1 línea por cada página generada para el puente anti-bucle
            for esc_gen in escenas_lote:
                p_num_g = esc_gen.get("numero_pagina")
                desc_g = (esc_gen.get("descripcion_pagina") or "").strip()
                vins_g = esc_gen.get("vinetas") or []
                ult_v_g = vins_g[-1] if vins_g else {}
                cierre_g = (ult_v_g.get("descripcion_visual") or "").strip()[:140]
                emo_g = (ult_v_g.get("emocion") or "").strip()
                linea_res = f"- Pág. {p_num_g}: {desc_g or cierre_g}"
                if cierre_g and cierre_g.lower() not in linea_res.lower():
                    linea_res += f" (Cierre: {cierre_g})"
                if emo_g:
                    linea_res += f" [{emo_g}]"
                resumenes_paginas_previas.append(linea_res)

            if escenas_lote:
                ultima_esc = escenas_lote[-1]
                ultima_vin = (ultima_esc.get("vinetas") or [{}])[-1] if ultima_esc.get("vinetas") else {}
                estado_emocional = (ultima_vin.get("emocion") or "").strip()
                narr_final = (ultima_vin.get("narracion") or "").strip()
                puente_partes = [
                    f"Última página generada (Pág. {ultima_esc.get('numero_pagina')}): {ultima_esc.get('descripcion_pagina') or ''}.",
                    f"Última acción visual: {ultima_vin.get('descripcion_visual') or ''}",
                ]
                if estado_emocional:
                    puente_partes.append(f"Estado emocional/narrativo: {estado_emocional}.")
                if (ultima_vin.get("dialogo") or "").strip():
                    puente_partes.append(f"Último diálogo: {ultima_vin.get('dialogo')}")
                if narr_final:
                    puente_partes.append(f"Última narración: {narr_final}")
                puente_continuidad = " ".join(p for p in puente_partes if p).strip()

        return {
            "titulo_capitulo": limpiar_html_texto(titulo_final) or f"Capítulo {numero_capitulo}",
            "sinopsis": limpiar_html_texto(sinopsis_final or premisa),
            "num_paginas": len(escenas_totales) or total_paginas,
            "tono_capitulo": tono_final,
            "escenas": escenas_totales,
        }

    async def generar_ficha_tecnica(
        self,
        personaje_data: dict,
        nombre_proyecto: str,
        system_prompt_estilo: Optional[str] = None,
        modo: str = "cloud_free"
    ) -> str:
        """Genera la Ficha Técnica IA (prompt maestro de personaje) para consistencia visual."""
        estilo_ctx = f"\nESTILO DEL PROYECTO: {system_prompt_estilo[:150]}..." if system_prompt_estilo else ""

        system_prompt = (
            "You are an expert prompt engineer specialized in character consistency for AI manga generation. "
            "Generate only the final descriptive prompt in English."
        )

        prompt = f"""Create a master character consistency prompt for the manga character "{personaje_data.get('nombre')}" in project "{nombre_proyecto}".

CHARACTER SPECS:
- Role: {personaje_data.get('rol', 'protagonist')}
- Physical description: {personaje_data.get('descripcion_fisica', '')}
- Typical outfit: {personaje_data.get('ropa_tipica', '')}
- Personality & Mood: {personaje_data.get('personalidad', '')}
{estilo_ctx}

GUIDELINES:
- Output a single concise prompt in English (max 90 words).
- Detail exact hair style/color, eye shape/color, facial features, outfit, body proportions.
- Output ONLY the prompt string, without markdown or extra commentary."""

        try:
            resultado = await self.generar_texto(prompt, system_prompt, formato_json=False, modo=modo)
            return resultado.strip().strip('"').strip("'")
        except Exception:
            return (
                f"master character portrait of {personaje_data.get('nombre', 'character')}, "
                f"{personaje_data.get('descripcion_fisica', 'anime style character')}, "
                f"{personaje_data.get('ropa_tipica', 'detailed costume')}, "
                f"sharp lineart, clean manga aesthetic, highly detailed face and expressive eyes"
            )

    async def generar_descripcion_vineta(
        self,
        descripcion_escena: str,
        personajes: List[str],
        estilo_prompt: str,
        emocion: str = "neutral",
        angulo: str = "plano medio",
        modo: str = "cloud_free"
    ) -> str:
        """Genera un prompt de imagen optimizado para una viñeta."""
        personajes_str = ", ".join(personajes) if personajes else "characters"
        prompt = f"""Convert this scene into an ultra-detailed single-frame image generation prompt.

Scene: {descripcion_escena}
Characters present: {personajes_str}
Emotion: {emocion} | Camera angle: {angulo}
Art Style: {estilo_prompt}

Rules: Output only a single line English prompt (under 85 words), focused on visual composition, lighting, linework, and character placement. NEVER translate proper character names. NEVER output 'comic style', 'comic page', 'manga page', or multiple panels; describe a single scene illustration, full bleed. For 2D anime/manga/comic styles, NEVER output 'photorealistic', 'photorealistic texture', or 'hyperrealistic'."""

        from services.ai_orchestrator import purgar_fotorrealismo_si_2d
        try:
            raw_vin = (await self.generar_texto(prompt, modo=modo)).strip()
            return purgar_fotorrealismo_si_2d(raw_vin, estilo_id=estilo_prompt)
        except Exception:
            fb_vin = f"single scene illustration, full bleed depicting {descripcion_escena}, {personajes_str}, {angulo}, {emocion} emotion, {estilo_prompt}"
            return purgar_fotorrealismo_si_2d(fb_vin, estilo_id=estilo_prompt)

    def destilar_prompt_portada(
        self,
        sinopsis_es: str,
        estilo_tokens: str = "",
        personajes: Optional[List[dict]] = None,
        genero: str = "",
    ):
        """
        Destila la sinopsis y máximo 1-2 personajes clave en frases visuales literales y concretas
        separadas por comas (máx. 55-65 palabras), priorizando el escenario dramático y la acción física
        (illustrated graphic novel cover art, dramatic composition, clean upper third for title).
        """
        from services.ai_orchestrator import construir_prompt_visual_ingles
        return construir_prompt_visual_ingles(
            sinopsis_es=sinopsis_es,
            estilo_tokens=estilo_tokens,
            tipo="cover",
            personajes=personajes,
            genero=genero,
        )

    async def mejorar_dialogo(
        self,
        dialogo_original: str,
        personaje: str,
        emocion: str,
        contexto: str,
        modo: str = "cloud_free"
    ) -> str:
        """Mejora un diálogo haciéndolo más natural y expresivo para bocadillos de cómic."""
        prompt = f"""Mejora este diálogo de manga para que sea natural, expresivo y con subtexto.

Contexto: {contexto}
Personaje: {personaje} (Emoción: {emocion})
Diálogo original: "{dialogo_original}"

Reglas: {REGLA_ESPANOL_IMPECABLE} Máximo 2-3 líneas para bocadillo. Devuelve SOLO el diálogo mejorado sin comillas ni explicaciones."""

        try:
            return (
                await self.generar_texto(
                    prompt,
                    modo=modo,
                    temperature=0.72,
                    repeat_penalty=1.10,
                )
            ).strip().strip('"')
        except Exception:
            return dialogo_original

    async def verificar_estado(self, modo: str = "local") -> dict:
        """Verifica la conectividad y disponibilidad del motor textual sin consultar la nube en modo local."""
        provider_mode = os.getenv("AI_PROVIDER_MODE", "local").lower()
        if modo == "local":
            try:
                async with httpx.AsyncClient(timeout=3.0) as client:
                    resp = await client.get(f"{self.ollama_url}/api/tags")
                    if resp.status_code == 200:
                        modelos = [m.get("name") for m in resp.json().get("models", [])]
                        return {
                            "estado": "OPERATIVO",
                            "modo": "local",
                            "provider": "ollama-local",
                            "motor": "Ollama Local",
                            "url": self.ollama_url,
                            "modelo_activo": self.ollama_model,
                            "modelo_secundario": self.ollama_model_secondary,
                            "modelo_rapido": self.ollama_model_fast,
                            "modelos_disponibles": modelos,
                            "mensaje": f"Ollama Local operativo ({self.ollama_model} / {self.ollama_model_fast})"
                        }
            except Exception as e:
                return {
                    "estado": "OFFLINE",
                    "modo": "local",
                    "provider": "ollama-local",
                    "motor": "Ollama Local",
                    "url": self.ollama_url,
                    "error": str(e),
                    "mensaje": f"Ollama no responde en {self.ollama_url}"
                }

        # Modo Cloud Free (suspendido por defecto en modo Local-First)
        if provider_mode == "local":
            return {
                "estado": "SUSPENDIDO",
                "modo": "cloud_free",
                "provider": "cloud_suspended",
                "motor": "Cloud API (Suspendido en modo Local-First)",
                "mensaje": "Conexiones en la nube suspendidas por defecto (AI_PROVIDER_MODE=local)"
            }

        return {
            "estado": "OPERATIVO",
            "modo": "cloud_free",
            "motor": "FreeLLMAPI / Gemini Cloud",
            "gemini_disponible": bool(GEMINI_API_KEY),
            "mensaje": "Inferencia Cloud disponible como opción manual secundaria"
        }


# Instancia global singleton
text_engine = TextEngine()
