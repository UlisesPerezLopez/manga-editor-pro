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
    "dramatic composition, clean upper third for title, "
    "no static standing portrait, no mugshot"
)
MANDATORY_SUFFIX = ", purely visual illustration, no text, no letters, no watermark, no speech bubbles, high detail"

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


def _limitar_palabras_visuales(texto: str, max_palabras: int = 65) -> str:
    """Mantiene el prompt visual dentro de un presupuesto compacto (~55-65 palabras) para no saturar CLIP SDXL."""
    palabras = (texto or "").split()
    if len(palabras) <= max_palabras:
        return texto.strip().rstrip(",.")
    recorte = " ".join(palabras[:max_palabras])
    # Intentar cerrar en la última coma para preservar frase visual completa
    if "," in recorte and recorte.rfind(",") > len(recorte) * 0.65:
        recorte = recorte[: recorte.rfind(",")]
    return recorte.strip().rstrip(",.")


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
    """Elimina cualquier mención residual de texto, títulos o globos de diálogo."""
    res = texto or ""
    # Eliminar cualquier texto entrecomillado (posibles títulos o diálogos)
    res = re.sub(r'["“”«»][^"“”«»]{1,80}["“”«»]', '', res)
    for pat in PROHIBITED_WORDS:
        res = re.sub(pat, "", res, flags=re.IGNORECASE)
    res = re.sub(r"\s*,\s*,+", ", ", res)
    res = re.sub(r"\s+", " ", res)
    return res.strip().strip(",").strip()


def construir_prompt_visual_ingles(
    sinopsis_es: str,
    estilo_tokens: str = "",
    tipo: str = "cover",
    personajes: Optional[list] = None,
    genero: str = "",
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

    # Preparar contexto compacto de los personajes (para portadas: SIN listas largas de ropa ni accesorios para no desplazar el escenario)
    bloque_personajes = ""
    if personajes:
        orden_roles = {"protagonista": 0, "coprotagonista": 1, "antagonista": 2, "rival": 3, "mentor": 4, "apoyo": 5}
        def _peso_rol(p):
            r = (p.get("rol", "") if isinstance(p, dict) else getattr(p, "rol", "")) or ""
            return orden_roles.get(str(r).lower().strip(), 9)
        seleccionados = sorted(list(personajes), key=_peso_rol)[:2] if tipo == "cover" else list(personajes)
        chars_lines = []
        for p in seleccionados:
            nom = p.get("nombre", "") if isinstance(p, dict) else getattr(p, "nombre", "")
            rol = p.get("rol", "") if isinstance(p, dict) else getattr(p, "rol", "")
            if tipo == "cover":
                chars_lines.append(f"- {nom} ({rol})")
            else:
                desc = (
                    (p.get("adn_visual") or p.get("descripcion_fisica") or "")
                    if isinstance(p, dict)
                    else (getattr(p, "adn_visual", "") or getattr(p, "descripcion_fisica", ""))
                )
                ropa = (
                    (p.get("ropa_tipica") or p.get("vestimenta") or "")
                    if isinstance(p, dict)
                    else (getattr(p, "ropa_tipica", "") or getattr(p, "vestimenta", ""))
                )
                linea = f"- {nom} ({rol}): {desc}"
                if ropa:
                    linea += f", wearing {ropa}"
                chars_lines.append(linea)
        if chars_lines:
            bloque_personajes = (
                "Key characters to integrate in the background/midground action (at most 2, keep proper names untranslated, DO NOT enumerate clothing or accessory lists):\n"
                + "\n".join(chars_lines)
                + "\n\n"
            )

    es_romance = "roman" in (genero or "").lower()
    regla_metaforas = (
        ""
        if es_romance
        else "- STRICTLY FORBIDDEN LITERAL METAPHORS: NEVER use words SDXL draws literally as romance/posing such as 'embrace', 'kiss', 'dance', 'caress', 'hug', or poetic/novelistic phrases.\n"
    )

    sys_prompt_completo = (
        "You are an expert SDXL / ComfyUI graphic novel cover prompt engineer. "
        "Convert the following story synopsis into CONCISE, LITERAL, CONCRETE comma-separated visual phrases in pure English "
        "(MAXIMUM 50 to 60 words total; NEVER write a novelistic paragraph). "
        "MANDATORY EXACT 3-PART ORDER (CRITICAL FOR SDXL CLIP PRIORITY):\n"
        "1. FIRST 20 to 25 WORDS — MONUMENTAL SETTING & CONFLICT: Start IMMEDIATELY with the monumental environment, architecture, weather, lighting, and central dramatic conflict element from the synopsis "
        "(example: 'Stormy 16th-century stone port at night, burning galleon silhouette, swirling black ash clouds, dramatic lightning'). NEVER start with a person or clothing.\n"
        "2. NEXT 20 to 25 WORDS — CHARACTER ACTION IN SCENE: Describe the physical action and wide/midground positioning of at most 1 to 2 focal characters integrated inside that monumental setting. "
        "STRICTLY FORBIDDEN: DO NOT enumerate clothing inventories, garments, boots, hats, belts, or accessories, and NEVER generate a close-up bust, static standing portrait, headshot, or mugshot.\n"
        "3. CLOSING — EDITORIAL FRAMING: Leave a calmer, uncluttered upper third of the frame for cover title space.\n"
        "STRICT RULES:\n"
        "- Output ONLY comma-separated literal visual phrases in pure English (50 to 60 words max). Zero Spanish.\n"
        f"{regla_metaforas}"
        "- NEVER translate proper character names (keep 'Mateo de la Cruz', 'Clara de los Santos', etc. verbatim).\n"
        "- NEVER include titles, book names, quoted words, logos, letters, typography, or speech bubbles.\n"
        "- NEVER use the words 'title', 'text', 'cover text', 'comic cover', 'comic style', 'comic page', 'caption', or 'watermark'.\n"
        "- No preamble, no numbering, no labels, no markdown, no poetic prose."
    )

    user_prompt = (
        f"General story synopsis (extract the monumental environment, weather, lighting, and central conflict FIRST):\n{sinopsis_limpia}\n\n"
        f"{bloque_personajes}"
        f"Write ONLY the concise comma-separated English visual prompt following the exact Setting -> Character Action order (max 55 words):"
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

    # Purgar palabras prohibidas y metáforas literales que SDXL interpreta como romance, y limitar a <= 65 palabras
    desc_purgada = _purgar_palabras_prohibidas(descripcion_ingles)
    if tipo == "cover":
        desc_purgada = _purgar_metaforas_sdxl(desc_purgada, genero=genero)
        desc_purgada = _limitar_palabras_visuales(desc_purgada, max_palabras=65)
    if not desc_purgada:
        desc_purgada = "stormy dramatic landscape, cinematic atmospheric lighting, dynamic action scene"

    # Ensamblar con estilo_tokens de la Firma Visual calibrada y directiva editorial de portada
    estilo_limpio = _purgar_palabras_prohibidas(estilo_tokens or "")
    bloques_cover = [desc_purgada]
    if estilo_limpio:
        bloques_cover.append(estilo_limpio.rstrip('.'))
    if tipo == "cover":
        bloques_cover.append(EDITORIAL_COVER_DIRECTIVE)
    prompt_ensamblado = ". ".join([b for b in bloques_cover if b])

    # Añadir sufijo mandatorio estricto
    prompt_final = f"{prompt_ensamblado.rstrip(',.')}{MANDATORY_SUFFIX}"

    # Control de longitud máxima
    if len(prompt_final) > 1800:
        exceso = len(prompt_final) - 1800
        desc_purgada = desc_purgada[:-exceso].rstrip(",. ")
        bloques_recorte = [desc_purgada]
        if estilo_limpio:
            bloques_recorte.append(estilo_limpio.rstrip('.'))
        if tipo == "cover":
            bloques_recorte.append(EDITORIAL_COVER_DIRECTIVE)
        prompt_final = f"{'. '.join([b for b in bloques_recorte if b]).rstrip(',.')}{MANDATORY_SUFFIX}"

    latency_ms = max(1, int((time.time() - t0) * 1000))
    telemetry["latency_ms"] = latency_ms

    logger.info(
        f"✨ [ai_orchestrator] Prompt destilado para {tipo} ({latency_ms}ms | {telemetry['provider']} | {telemetry['model']}):\n{prompt_final[:120]}..."
    )
    return prompt_final, telemetry
