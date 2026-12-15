# backend/services/ai_router.py
# Servicio centralizado de enrutamiento IA con FreeLLMAPI (estándar OpenAI).
# Soporta generación de guiones/diálogos con LLMs gratuitos y viñetas/portadas de alta fidelidad con FLUX (FLUX.1 Dev y FLUX.1 [schnell]).

import os
import time
import json
import uuid
import logging
import base64
import httpx
import re
import urllib.parse
import contextvars
from typing import Any, Dict, List, Optional, Tuple, Union
from pathlib import Path

_ACTIVE_STYLE_CONTEXT: contextvars.ContextVar[Optional[str]] = contextvars.ContextVar(
    "mep_active_style_context", default=None
)


def set_active_style_context(estilo_id: Optional[str]):
    """Fija el estilo visual activo para la expansión de viñetas sin romper firmas de mocks."""
    return _ACTIVE_STYLE_CONTEXT.set(estilo_id)


def reset_active_style_context(token):
    """Restaura el contexto previo de estilo visual."""
    try:
        _ACTIVE_STYLE_CONTEXT.reset(token)
    except Exception:
        pass
from typing import Any, Dict, List, Optional, Tuple, Union, List
from dotenv import load_dotenv
from openai import OpenAI, APIConnectionError
from fastapi import HTTPException, status

# Asegurar carga de variables de entorno
env_path = Path(__file__).resolve().parent.parent / ".env"
load_dotenv(dotenv_path=env_path)
load_dotenv()

logger = logging.getLogger("mep.ai_router")

PORTADAS_DIR = Path(__file__).resolve().parent.parent / "uploads" / "portadas"

# ─── CONFIGURACIÓN LOCAL-FIRST (OLLAMA + COMFYUI) ────────────────────────────
HEALTHY_TEXT_MODELS = ["qwen3:14b", "gemma3:12b", "phi4-mini:latest"]

_last_image_telemetry = {
    "provider": "comfyui-local",
    "model": os.getenv("COMFYUI_CHECKPOINT", "animagineXL40_v4Opt.safetensors"),
    "latency_ms": 0
}
_last_text_telemetry = {
    "provider": "ollama-local",
    "model": os.getenv("OLLAMA_MODEL_PRIMARY", "qwen3:14b"),
    "latency_ms": 0
}


def get_ai_provider_mode() -> str:
    """Devuelve el modo de proveedor IA activo ('local' por defecto)."""
    return (os.getenv("AI_PROVIDER_MODE", "local") or "local").strip().lower()


def get_ollama_base_url() -> str:
    return (os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434") or "http://127.0.0.1:11434").rstrip("/")


def get_ollama_model_primary() -> str:
    return (os.getenv("OLLAMA_MODEL_PRIMARY", "qwen3.5:9b") or "qwen3.5:9b").strip()


def get_ollama_model_secondary() -> str:
    return (os.getenv("OLLAMA_MODEL_SECONDARY", "gemma4:e4b") or "gemma4:e4b").strip()


def get_ollama_model_fast() -> str:
    return (os.getenv("OLLAMA_MODEL_FAST", "phi4-mini:latest") or "phi4-mini:latest").strip()


def descargar_vram_ollama(model: Optional[str] = None):
    """
    Descarga silenciosamente modelos activos de la VRAM de Ollama consultando `GET /api/ps`
    y enviando `POST /api/generate` con `keep_alive: 0` (evita contención de VRAM con ComfyUI).
    """
    base_url = get_ollama_base_url()
    try:
        with httpx.Client(timeout=2.5) as client:
            modelos_a_descargar: List[str] = []
            if model:
                modelos_a_descargar.append(model)
            else:
                try:
                    resp_ps = client.get(f"{base_url}/api/ps")
                    if resp_ps.status_code == 200:
                        for item in (resp_ps.json().get("models") or []):
                            nombre = (item.get("name") or item.get("model") or "").strip() if isinstance(item, dict) else ""
                            if nombre and nombre not in modelos_a_descargar:
                                modelos_a_descargar.append(nombre)
                except Exception:
                    pass
            for m in modelos_a_descargar:
                try:
                    client.post(
                        f"{base_url}/api/generate",
                        json={"model": m, "keep_alive": 0}
                    )
                except Exception:
                    pass
    except Exception:
        pass


def limpiar_etiquetas_razonamiento(content: str) -> str:
    """Elimina bloques <think>...</think> de modelos de razonamiento (qwen3, deepseek-r1)."""
    if not content:
        return ""
    limpio = re.sub(r'<think>.*?</think>', '', content, flags=re.DOTALL).strip()
    # Si un modelo dejó un bloque <think> sin cerrar por corte de tokens, eliminarlo también
    if "<think>" in limpio:
        limpio = re.sub(r'<think>.*$', '', limpio, flags=re.DOTALL).strip()
    return limpio


def get_last_image_telemetry() -> dict:
    """Devuelve una copia de la telemetría del último despacho gráfico real."""
    return dict(_last_image_telemetry)


def get_last_text_telemetry() -> dict:
    """Devuelve una copia de la telemetría del último despacho textual real."""
    return dict(_last_text_telemetry)


async def ollama_chat_async(
    messages: List[dict],
    models: Optional[List[str]] = None,
    temperature: float = 0.7,
    json_mode: bool = False,
    timeout: float = 180.0,
    max_tokens: Optional[int] = None,
    repeat_penalty: Optional[float] = None,
):
    """
    Cliente asíncrono limpio contra Ollama Local (`POST /api/chat`).
    Soporta cascada automática de modelos (ej. qwen3:14b -> gemma3:12b) y
    limpieza estricta de etiquetas <think>...</think>.
    Retorna: (texto_limpio, {"provider": "ollama-local", "model": modelo_usado, "latency_ms": latencia})
    """
    global _last_text_telemetry
    base_url = get_ollama_base_url()
    candidatos = models or [get_ollama_model_primary(), get_ollama_model_secondary()]
    candidatos = [m for m in candidatos if m]

    t0 = time.time()
    ultimo_error = None

    async with httpx.AsyncClient(timeout=timeout) as client:
        for modelo in candidatos:
            options: dict = {
                "temperature": temperature,
                "num_ctx": 8192,
            }
            if max_tokens is not None:
                options["num_predict"] = max(64, min(int(max_tokens), 6144))
            elif json_mode:
                options["num_predict"] = 4096
            if repeat_penalty is not None:
                options["repeat_penalty"] = float(repeat_penalty)

            payload: dict = {
                "model": modelo,
                "messages": messages,
                "stream": False,
                "options": options,
                "keep_alive": "45s",
            }
            if json_mode:
                payload["format"] = "json"
            # Desactivar thinking verbose en qwen3 para respuestas rápidas y limpias si aplica
            if "qwen3" in modelo.lower():
                payload["think"] = False

            try:
                t_req = time.time()
                resp = await client.post(f"{base_url}/api/chat", json=payload)
                if resp.status_code != 200:
                    raise RuntimeError(f"Ollama HTTP {resp.status_code}: {resp.text[:250]}")

                data = resp.json()
                raw_content = (data.get("message") or {}).get("content", "") or ""
                clean_content = limpiar_etiquetas_razonamiento(raw_content)

                if clean_content:
                    lat_ms = max(1, int((time.time() - t_req) * 1000))
                    telemetry = {
                        "provider": "ollama-local",
                        "model": data.get("model") or modelo,
                        "latency_ms": lat_ms,
                    }
                    _last_text_telemetry = dict(telemetry)
                    return clean_content, telemetry

                raise RuntimeError(f"Ollama devolvió respuesta vacía para el modelo {modelo}")
            except Exception as err:
                ultimo_error = err
                logger.warning(f"⚠️ [ollama-local] Falló modelo '{modelo}': {err}")
                if is_connection_error(err):
                    break

    raise HTTPException(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        detail=f"Ollama no está disponible en {base_url} ({ultimo_error}). Asegúrate de que Ollama esté en ejecución."
    )


def ollama_chat_sync(
    messages: List[dict],
    models: Optional[List[str]] = None,
    temperature: float = 0.7,
    json_mode: bool = False,
    timeout: float = 180.0,
    max_tokens: Optional[int] = None,
    repeat_penalty: Optional[float] = None,
):
    """
    Cliente síncrono limpio contra Ollama Local (`POST /api/chat`).
    Soporta cascada automática de modelos (ej. qwen3:14b -> gemma3:12b) y
    limpieza estricta de etiquetas <think>...</think>.
    Retorna: (texto_limpio, {"provider": "ollama-local", "model": modelo_usado, "latency_ms": latencia})
    """
    global _last_text_telemetry
    base_url = get_ollama_base_url()
    candidatos = models or [get_ollama_model_primary(), get_ollama_model_secondary()]
    candidatos = [m for m in candidatos if m]

    ultimo_error = None

    with httpx.Client(timeout=timeout) as client:
        for modelo in candidatos:
            options: dict = {
                "temperature": temperature,
                "num_ctx": 8192,
            }
            if max_tokens is not None:
                options["num_predict"] = max(64, min(int(max_tokens), 6144))
            elif json_mode:
                options["num_predict"] = 4096
            if repeat_penalty is not None:
                options["repeat_penalty"] = float(repeat_penalty)

            payload: dict = {
                "model": modelo,
                "messages": messages,
                "stream": False,
                "options": options,
                "keep_alive": "45s",
            }
            if json_mode:
                payload["format"] = "json"
            if "qwen3" in modelo.lower():
                payload["think"] = False

            try:
                t_req = time.time()
                resp = client.post(f"{base_url}/api/chat", json=payload)
                if resp.status_code != 200:
                    raise RuntimeError(f"Ollama HTTP {resp.status_code}: {resp.text[:250]}")

                data = resp.json()
                raw_content = (data.get("message") or {}).get("content", "") or ""
                clean_content = limpiar_etiquetas_razonamiento(raw_content)

                if clean_content:
                    lat_ms = max(1, int((time.time() - t_req) * 1000))
                    telemetry = {
                        "provider": "ollama-local",
                        "model": data.get("model") or modelo,
                        "latency_ms": lat_ms,
                    }
                    _last_text_telemetry = dict(telemetry)
                    return clean_content, telemetry

                raise RuntimeError(f"Ollama devolvió respuesta vacía para el modelo {modelo}")
            except Exception as err:
                ultimo_error = err
                logger.warning(f"⚠️ [ollama-local] Falló modelo '{modelo}': {err}")
                if is_connection_error(err):
                    break

    raise HTTPException(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        detail=f"Ollama no está disponible en {base_url} ({ultimo_error}). Asegúrate de que Ollama esté en ejecución."
    )



def get_openai_client(timeout: float = 90.0, max_retries: int = 2) -> OpenAI:
    """
    Obtiene una instancia de cliente OpenAI configurada con las variables de entorno de FreeLLMAPI.
    """
    base_url = os.getenv("FREELLMAPI_BASE_URL", "http://127.0.0.1:31415/v1")
    api_key = os.getenv("FREELLMAPI_API_KEY", "")
    return OpenAI(
        base_url=base_url,
        api_key=api_key,
        timeout=timeout,
        max_retries=max_retries
    )


def is_connection_error(e: Exception) -> bool:
    """
    Verifica si la excepción corresponde a un fallo de conexión física o socket cerrado
    (puerto 31415 no disponible / WinError 10061).
    """
    if isinstance(e, (APIConnectionError, ConnectionRefusedError, httpx.ConnectError, httpx.NetworkError)):
        return True
    msg = str(e).lower()
    return any(kw in msg for kw in [
        "10061",
        "connection refused",
        "connection error",
        "connect error",
        "failed to establish a new connection",
        "target machine actively refused it",
        "connection reset",
        "remote host closed"
    ])


def _guardar_imagen_local(img_bytes: bytes, proyecto_id: Optional[int] = None, subdirectorio: str = "portadas") -> str:
    """
    Guarda un payload binario de imagen en el subdirectorio especificado de uploads/.
    Devuelve la ruta web servible (/uploads/{subdirectorio}/...).
    """
    directorio = Path(__file__).resolve().parent.parent / "uploads" / subdirectorio
    directorio.mkdir(parents=True, exist_ok=True)
    prefijo = str(proyecto_id) if proyecto_id is not None else ("cover" if subdirectorio == "portadas" else "gen")
    nombre = f"{prefijo}_{uuid.uuid4().hex[:12]}.png"
    destino = directorio / nombre
    with open(destino, "wb") as f:
        f.write(img_bytes)
    return f"/uploads/{subdirectorio}/{nombre}"


def asegurar_longitud_prompt(prompt_base: str, limite_max: int = 1800) -> str:
    """Garantiza que el prompt nunca supere `limite_max` cortando siempre en límite de frase/coma/palabra completa."""
    if not prompt_base or len(prompt_base) <= limite_max:
        return prompt_base or ""

    from data.style_bibles import recortar_en_limite_palabra

    recortado = prompt_base[:limite_max]
    ultimo_punto = recortado.rfind('.')
    if ultimo_punto > limite_max // 2:
        cand = recortado[:ultimo_punto + 1]
        if cand.count("(") == cand.count(")"):
            return cand
    return recortar_en_limite_palabra(prompt_base, limite_max)


# ─── DICCIONARIOS Y AUXILIARES DE TRADUCCIÓN ASISTIDA DE CÓMIC ──────────────

PALABRAS_ESPANOL = {
    "de", "la", "el", "en", "un", "una", "los", "las", "con", "por", "para",
    "sobre", "frente", "al", "del", "mientras", "rodillas", "acera", "lupa",
    "huella", "huellas", "columpio", "columpios", "balancea", "cuerdas",
    "cuerda", "despavoridos", "transeúntes", "transeuntes", "desenvaina",
    "llamas", "espada", "espadas", "templo", "ruinas", "espadachín", "espadachin",
    "callejón", "callejon", "tejado", "edificio", "bosque", "castillo",
    "sombrero", "gabardina", "empuja", "empujando", "mirando", "sostiene",
    "sosteniendo", "corren", "corre", "corriendo", "saltando", "gritando",
    "sonríe", "sonrie", "ojos", "cabello", "pelo", "oscuro", "espaldar",
    "parque", "calle", "ciudad", "arma", "dispara", "disparando",
    "hombre", "mujer", "joven", "anciano", "chico", "chica", "niño", "niña",
    "pescador", "marinero", "fornido", "robusto", "delgado", "alto", "bajo",
    "piel", "bronceada", "morena", "pálida", "palida", "barba", "descuidada",
    "bigote", "rostro", "cara", "cicatriz", "nariz", "gafas", "lentes",
    "castaño", "castano", "marrón", "marron", "rubio", "pelirrojo", "canoso",
    "pañuelo", "panuelo", "cabeza", "camisa", "camiseta", "pantalón", "pantalon",
    "pantalones", "remangada", "remangadas", "remangado", "remangados",
    "descalzo", "descalza", "botas", "sandalias", "zapatos", "capa", "capas", "túnica",
    "tunica", "túnicas", "tunicas", "vestido", "traje", "chaleco", "chaqueta", "armadura", "armaduras",
    "fluida", "fluidas", "fluido", "fluidos", "bronce", "estelar", "estrellado", "astrolabio", "guantes",
    "ligera", "ligeras", "ligero", "ligeros", "heraldo", "heraldos",
    "astrológica", "astrologica", "astrológicas", "astrologicas", "astrológico", "astrologico",
    "siglo", "europeo", "europea", "lleva", "viste", "tiene", "retrato",
    "atuendo", "vestimenta", "ropa", "expresión", "expresion", "mirada",
    "alta", "esbelta", "esbelto", "sombras", "sombra", "devoradora", "carencia",
    "solar", "hechicera", "guerrera", "guerrero", "bruja", "sacerdotisa",
    "princesa", "reina", "dama", "cabellera", "largo", "larga", "corto", "corta",
    "negro", "negra", "negros", "negras", "blanco", "blanca", "rojo", "roja",
    "azul", "verde", "verdes", "dorado", "dorada", "dorados", "plateado", "plateada",
    "morado", "morada", "violeta", "gris", "pálido", "palido", "oscuros", "oscuras",
    "sin", "como", "pero", "más", "mas", "muy", "entre", "hacia", "desde", "hasta",
    "bajo", "tras", "cuerpo", "sonrisa", "manos", "dedos", "hombros", "espalda",
    "pecho", "cintura", "piernas", "pies", "tatuajes", "corona", "daga", "escudo",
    "cuero", "pieles", "su", "sus", "ese", "esa", "este", "esta"
}

DICCIONARIO_FRASES_ES_EN = [
    # Frases compuestas específicas (de más larga a más corta)
    (r"\bde rodillas en la acera\b", "kneeling on the sidewalk"),
    (r"\bexaminando una huella con una lupa\b", "examining a footprint with a magnifying glass"),
    (r"\bexaminando una huella con lupa\b", "examining a footprint with a magnifying glass"),
    (r"\bexaminando una huella\b", "examining a footprint"),
    (r"\bcon una lupa\b", "with a magnifying glass"),
    (r"\bcon lupa\b", "with a magnifying glass"),
    (r"\bcorren despavoridos\b", "running away in panic"),
    (r"\bcorriendo despavoridos\b", "running away in panic"),
    (r"\bcorre despavorido\b", "running away in panic"),
    (r"\bdesenvaina su espada en llamas frente al templo\b", "drawing a flaming sword in front of the temple"),
    (r"\bdesenvaina su espada en llamas\b", "drawing a flaming sword"),
    (r"\bdesenvaina su espada\b", "drawing a sword"),
    (r"\bdesenvaina la espada\b", "drawing the sword"),
    (r"\bfrente al templo\b", "in front of the temple"),
    (r"\bfrente a las ruinas\b", "in front of the ruins"),
    (r"\bfrente al\b", "in front of the"),
    (r"\bfrente a\b", "in front of"),
    (r"\ben llamas\b", "in flames"),
    (r"\ben un columpio\b", "on a swing"),
    (r"\ben el columpio\b", "on the swing"),
    (r"\bbalancea en el columpio\b", "swinging on the swing"),
    (r"\bse balancea en un columpio\b", "swinging on a swing"),
    (r"\bse balancea en el columpio\b", "swinging on the swing"),
    (r"\bsosteniendo las cuerdas\b", "holding the ropes"),
    (r"\bsostiene las cuerdas\b", "holding the ropes"),
    (r"\bmientras empuja el columpio\b", "while pushing the swing"),
    (r"\bempuja el columpio\b", "pushing the swing"),
    (r"\bmientras empuja\b", "while pushing"),
    (r"\bmientras se balancea\b", "while swinging"),
    (r"\bmirando hacia\b", "looking towards"),
    (r"\bmira fijamente\b", "staring intently"),
    (r"\ben medio de\b", "in the middle of"),
    (r"\bbajo la lluvia\b", "under the rain"),
    (r"\ben la noche\b", "at night"),
    (r"\ben el parque\b", "in the park"),
    (r"\ben el tejado\b", "on the rooftop"),
    (r"\ben el callejón\b", "in the alleyway"),
    (r"\ben el callejon\b", "in the alleyway"),
    (r"\ben la acera\b", "on the sidewalk"),
    (r"\ben la calle\b", "in the street"),
    (r"\bde rodillas\b", "kneeling"),
    (r"\bsiglo xvi\b", "16th century"),
    (r"\bsiglo xv\b", "15th century"),
    (r"\bsiglo xvii\b", "17th century"),
    (r"\bpiel bronceada\b", "tanned skin"),
    (r"\bpiel morena\b", "olive tanned skin"),
    (r"\bbarba descuidada\b", "unkempt beard"),
    (r"\bcabello castaño oscuro\b", "dark brown hair"),
    (r"\bpelo castaño oscuro\b", "dark brown hair"),
    (r"\bcabello castaño\b", "brown hair"),
    (r"\bpelo castaño\b", "brown hair"),
    (r"\bpañuelo azul oscuro\b", "dark blue headscarf bandana"),
    (r"\bpanuelo azul oscuro\b", "dark blue headscarf bandana"),
    (r"\bcamisa blanca remangada\b", "rolled-up white shirt"),
    (r"\bpantalones marrones remangados\b", "rolled-up brown trousers"),
    (r"\bpantalón marrón remangado\b", "rolled-up brown trousers"),
    (r"\barmaduras fluidas\b", "flowing armor"),
    (r"\barmadura fluida\b", "flowing armor"),
    (r"\barmaduras ligeras\b", "lightweight armor"),
    (r"\barmadura ligera\b", "lightweight armor"),
    (r"\blight\s+armor\s+ligeras?\b", "lightweight armor"),
    (r"\ben la cabeza\b", "on his head"),
]

DICCIONARIO_TERMINOS_ES_EN = [
    (r"\bacera\b", "sidewalk"),
    (r"\blupa\b", "magnifying glass"),
    (r"\bhuellas\b", "footprints"),
    (r"\bhuella\b", "footprint"),
    (r"\bcolumpios\b", "swings"),
    (r"\bcolumpio\b", "swing"),
    (r"\bbalanceándose\b", "swinging"),
    (r"\bbalanceandose\b", "swinging"),
    (r"\bbalancea\b", "swinging"),
    (r"\bcuerdas\b", "ropes"),
    (r"\bcuerda\b", "rope"),
    (r"\bmientras\b", "while"),
    (r"\btranseúntes\b", "passersby"),
    (r"\btranseuntes\b", "passersby"),
    (r"\bdespavoridos\b", "panicked"),
    (r"\bdespavorido\b", "panicked"),
    (r"\bdespavorida\b", "panicked"),
    (r"\bdesenvaina\b", "draws sword"),
    (r"\bespadas\b", "swords"),
    (r"\bespada\b", "sword"),
    (r"\btemplos\b", "temples"),
    (r"\btemplo\b", "temple"),
    (r"\bruinas\b", "ruins"),
    (r"\bruina\b", "ruin"),
    (r"\bllamas\b", "flames"),
    (r"\bcallejón\b", "alleyway"),
    (r"\bcallejon\b", "alleyway"),
    (r"\btejados\b", "rooftops"),
    (r"\btejado\b", "rooftop"),
    (r"\bparque\b", "park"),
    (r"\bnoche\b", "night"),
    (r"\blluvia\b", "rain"),
    (r"\bbosque\b", "forest"),
    (r"\bcastillo\b", "castle"),
    (r"\bsombrero\b", "hat"),
    (r"\bgabardina\b", "trench coat"),
    (r"\bcorriendo\b", "running"),
    (r"\bcorren\b", "running"),
    (r"\bcorre\b", "running"),
    (r"\bcaminan\b", "walking"),
    (r"\bcamina\b", "walking"),
    (r"\bsaltando\b", "jumping"),
    (r"\bsaltan\b", "jumping"),
    (r"\bsalta\b", "jumping"),
    (r"\bempujando\b", "pushing"),
    (r"\bempujan\b", "pushing"),
    (r"\bempuja\b", "pushing"),
    (r"\bgritando\b", "shouting"),
    (r"\bgritan\b", "shouting"),
    (r"\bgrita\b", "shouting"),
    (r"\bsonriendo\b", "smiling"),
    (r"\bsonríe\b", "smiling"),
    (r"\bsonrie\b", "smiling"),
    (r"\bmirando\b", "looking"),
    (r"\bmiran\b", "looking"),
    (r"\bmira\b", "looking"),
    (r"\bbuscando\b", "searching"),
    (r"\bbuscan\b", "searching"),
    (r"\bbusca\b", "searching"),
    (r"\bsosteniendo\b", "holding"),
    (r"\bsostienen\b", "holding"),
    (r"\bsostiene\b", "holding"),
    (r"\bviento\b", "wind"),
    (r"\bnubes\b", "clouds"),
    (r"\bnube\b", "cloud"),
    (r"\bsol\b", "sun"),
    (r"\bcielo\b", "sky"),
    (r"\boscura\b", "dark"),
    (r"\boscuras\b", "dark"),
    (r"\boscuros\b", "dark"),
    (r"\boscuro\b", "dark"),
    (r"\broja\b", "red"),
    (r"\brojas\b", "red"),
    (r"\brojos\b", "red"),
    (r"\brojo\b", "red"),
    (r"\bazules\b", "blue"),
    (r"\bazul\b", "blue"),
    (r"\bblanca\b", "white"),
    (r"\bblanco\b", "white"),
    (r"\bnegra\b", "black"),
    (r"\bnegro\b", "black"),
    (r"\bojos\b", "eyes"),
    (r"\bcabello\b", "hair"),
    (r"\bpelo\b", "hair"),
    (r"\bpescador\b", "fisherman"),
    (r"\bmarinero\b", "sailor"),
    (r"\bfornido\b", "stocky"),
    (r"\brobusto\b", "sturdy"),
    (r"\beuropeo\b", "European"),
    (r"\beuropea\b", "European"),
    (r"\bhombre\b", "man"),
    (r"\bmujer\b", "woman"),
    (r"\bjoven\b", "young"),
    (r"\bbarba\b", "beard"),
    (r"\bdescuidada\b", "unkempt"),
    (r"\bpiel\b", "skin"),
    (r"\bbronceada\b", "tanned"),
    (r"\bcastaño\b", "brown"),
    (r"\bcastano\b", "brown"),
    (r"\bmarrón\b", "brown"),
    (r"\bmarron\b", "brown"),
    (r"\bmarrones\b", "brown"),
    (r"\bpañuelo\b", "headscarf"),
    (r"\bpanuelo\b", "headscarf"),
    (r"\bcamisa\b", "shirt"),
    (r"\bcamiseta\b", "t-shirt"),
    (r"\bpantalones\b", "trousers"),
    (r"\bpantalón\b", "trousers"),
    (r"\bpantalon\b", "trousers"),
    (r"\bremangada\b", "rolled-up"),
    (r"\bremangadas\b", "rolled-up"),
    (r"\bremangado\b", "rolled-up"),
    (r"\bremangados\b", "rolled-up"),
    (r"\bdescalzo\b", "barefoot"),
    (r"\bdescalza\b", "barefoot"),
    (r"\bcabeza\b", "head"),
    (r"\bcicatriz\b", "scar"),
    (r"\bgafas\b", "glasses"),
    (r"\bbigote\b", "mustache"),
    (r"\btúnica\b", "tunic"),
    (r"\btunica\b", "tunic"),
    (r"\bvestido\b", "dress"),
    (r"\bcapa\b", "cloak"),
    (r"\bbotas\b", "boots"),
    (r"\barmaduras\b", "armor"),
    (r"\barmadura\b", "armor"),
    (r"\bfluidas\b", "flowing"),
    (r"\bfluida\b", "flowing"),
    (r"\bfluidos\b", "flowing"),
    (r"\bfluido\b", "flowing"),
    (r"\bligeras\b", "lightweight"),
    (r"\bligera\b", "lightweight"),
    (r"\bligeros\b", "lightweight"),
    (r"\bligero\b", "lightweight"),
    (r"\bheraldos\b", "heralds"),
    (r"\bheraldo\b", "herald"),
    (r"\bastrológicas\b", "astrological"),
    (r"\bastrologicas\b", "astrological"),
    (r"\bastrológica\b", "astrological"),
    (r"\bastrologica\b", "astrological"),
    (r"\bastrológicos\b", "astrological"),
    (r"\bastrologicos\b", "astrological"),
    (r"\bastrológico\b", "astrological"),
    (r"\bastrologico\b", "astrological"),
    (r"\bcapas\b", "cloaks"),
    (r"\btúnicas\b", "tunics"),
    (r"\btunicas\b", "tunics"),
    (r"\bplateado\b", "silver"),
    (r"\bplateada\b", "silver"),
    (r"\bdorado\b", "golden"),
    (r"\bdorada\b", "golden"),
    (r"\bbronce\b", "bronze"),
    (r"\bestelar\b", "starry"),
    (r"\bastrolabio\b", "astrolabe"),
    (r"\bguantes\b", "gloves"),
    (r"\bchaleco\b", "vest"),
    (r"\bhombreras\b", "shoulder pads"),
    (r"\bcuero\b", "leather"),
    (r"\bcombate\b", "combat"),
    (r"\bámbar\b", "amber"),
    (r"\bambar\b", "amber"),
    (r"\blleva\b", "wearing"),
    (r"\bviste\b", "wearing"),
    (r"\bretrato\b", "portrait"),
    (r"\bespadachín\b", "swordsman"),
    (r"\bespadachin\b", "swordsman"),
    (r"\bde\b", "of"),
    (r"\ben\b", "in"),
    (r"\bcon\b", "with"),
    (r"\bsobre\b", "on"),
    (r"\bpor\b", "through"),
    (r"\bpara\b", "to"),
    (r"\by\b", "and"),
    (r"\bel\b", "the"),
    (r"\bla\b", "the"),
    (r"\blos\b", "the"),
    (r"\blas\b", "the"),
    (r"\bun\b", "a"),
    (r"\buna\b", "a"),
    (r"\bunos\b", "some"),
    (r"\bunas\b", "some"),
    (r"\bsu\b", "their"),
    (r"\bsus\b", "their"),
    (r"\bal\b", "to the"),
    (r"\bdel\b", "of the"),
]


def contiene_espanol(texto: str) -> bool:
    """Detecta si un texto contiene caracteres o palabras comunes en español."""
    if not texto or not isinstance(texto, str):
        return False
    if re.search(r'[áéíóúÁÉÍÓÚñÑ¿¡]', texto):
        return True
    tokens = set(re.findall(r'\b[a-zA-ZáéíóúÁÉÍÓÚñÑ]+\b', texto.lower()))
    return len(tokens.intersection(PALABRAS_ESPANOL)) > 0


def _sanitizar_anti_subvinetas(texto: str, inyectar_si_falta: bool = False) -> str:
    """
    Elimina etiquetas que inducen a SDXL a dividir una viñeta en múltiples sub-viñetas
    ('comic style', 'detailed comic style', 'manga page', 'comic page', 'comic strip', 'multiple panels')
    y las sustituye por 'single scene illustration, full bleed'.
    """
    res = (texto or "").strip()
    if not res:
        return "single scene illustration, full bleed" if inyectar_si_falta else ""

    patron_split = (
        r"\b(?:detailed\s+comic\s+style|comic\s+style|manga\s+page|comic\s+page|"
        r"comic\s+strip|multiple\s+panels|panel\s+grid|split\s+screen)\b"
    )
    tuvo_reemplazo = bool(re.search(patron_split, res, flags=re.IGNORECASE))
    res = re.sub(patron_split, "single scene illustration, full bleed", res, flags=re.IGNORECASE)

    # Limpiar posibles duplicados de 'single scene illustration, full bleed'
    partes = [p.strip() for p in res.split(",") if p.strip()]
    vistas = set()
    limpias = []
    for p in partes:
        low = p.lower()
        if low in ("single scene illustration", "full bleed") and low in vistas:
            continue
        vistas.add(low)
        limpias.append(p)
    res = ", ".join(limpias)

    if (inyectar_si_falta or tuvo_reemplazo) and "single scene illustration" not in res.lower():
        res = f"{res.rstrip(',. ')}, single scene illustration, full bleed" if res else "single scene illustration, full bleed"
    return res.strip(" ,")


def _proteger_nombres_propios(texto: str, nombres_protegidos: Optional[List[str]] = None):
    """Reemplaza nombres propios compuestos por marcadores temporales antes de traducir con regex."""
    marcadores = {}
    res = texto or ""
    candidatos = []
    for n in (nombres_protegidos or []):
        if n and isinstance(n, str) and len(n.strip()) >= 2:
            candidatos.append(n.strip())
    # Detectar automáticamente nombres propios españoles compuestos (ej. Mateo de la Cruz, Clara de los Santos)
    auto_nombres = re.findall(
        r"\b[A-ZÁÉÍÓÚÑ][a-záéíóúñ]+(?:\s+(?:de\s+la|de\s+los|de\s+las|del|de|y)\s+[A-ZÁÉÍÓÚÑ][a-záéíóúñ]+)+\b",
        res,
    )
    for n in auto_nombres:
        if n not in candidatos:
            candidatos.append(n)
    # Ordenar de más largo a más corto para evitar sustituciones parciales
    candidatos.sort(key=len, reverse=True)
    for idx, nombre in enumerate(candidatos):
        token = f"__MEPNAME{idx}__"
        patron = re.escape(nombre)
        if re.search(patron, res):
            res = re.sub(patron, token, res)
            marcadores[token] = nombre
    return res, marcadores


def _proteger_fragmentos_entrecomillados(texto: str):
    """
    Enmascara fragmentos entrecomillados ("...", «...», “...” y '...' no posesivos)
    para que la traducción determinista de artículos sueltos (ej. 'la' -> 'the')
    NUNCA corrompa carteles o citas literales en español.
    """
    marcadores = {}
    patron_citas = re.compile(
        r'("[^"]+"|«[^»]+»|“[^”]+”|(?<![A-Za-z0-9ÁÉÍÓÚáéíóúÑñ])\'[^\']{2,}\'(?![A-Za-z0-9ÁÉÍÓÚáéíóúÑñ]))'
    )

    def _reemplazar(m):
        tok = f"__MEPQUOTE{len(marcadores)}__"
        marcadores[tok] = m.group(0)
        return tok

    res = patron_citas.sub(_reemplazar, texto)
    return res, marcadores


def traducir_escena_asistida(texto: str, nombres_protegidos: Optional[List[str]] = None) -> str:
    """Traduce de forma determinista y asistida escenas de cómic/manga de español a inglés preservando nombres propios y textos entrecomillados."""
    if not texto or not isinstance(texto, str):
        return ""
    res, marcadores_citas = _proteger_fragmentos_entrecomillados(texto)
    res, marcadores = _proteger_nombres_propios(res, nombres_protegidos=nombres_protegidos)
    for patron, reemplazo in DICCIONARIO_FRASES_ES_EN:
        res = re.sub(patron, reemplazo, res, flags=re.IGNORECASE)
    for patron, reemplazo in DICCIONARIO_TERMINOS_ES_EN:
        res = re.sub(patron, reemplazo, res, flags=re.IGNORECASE)
    for token, nombre_original in marcadores.items():
        res = res.replace(token, nombre_original)
    for token, cita_original in marcadores_citas.items():
        res = res.replace(token, cita_original)
    res = re.sub(r"\b(wearing)(?:\s+\1)+\b", r"\1", res, flags=re.IGNORECASE)
    res = re.sub(
        r"\b(?:light\s+armor\s+lightweight|lightweight\s+light\s+armor|lightweight\s+armor\s+lightweight)\b",
        "lightweight armor",
        res,
        flags=re.IGNORECASE,
    )
    res = re.sub(r'\s+', ' ', res).strip()
    return _sanitizar_anti_subvinetas(res, inyectar_si_falta=False)


def traducir_texto(texto: str, sys_prompt: str, timeout: float = 30.0) -> str:
    """Invoca a Ollama Local (por defecto) o FreeLLMAPI (secundario) para traducir y sintetizar texto visual."""
    texto_limpio = (texto or "").strip()
    if not texto_limpio:
        return ""

    # Si ya contiene marcas en inglés de viñeta o model sheet Y NO contiene español, retornar tal cual.
    # NUNCA hacer cortocircuito por indicadores ingleses si contiene_espanol(texto_limpio) es True.
    tiene_espanol = contiene_espanol(texto_limpio)
    if not tiene_espanol and any(indicador in texto_limpio.lower() for indicador in [
        "characters in scene:",
        "characters depicted in panel:",
        "characters in panel:",
        "characters:",
        "comic panel art",
        "character portrait",
        "official character model sheet",
        "wide establishing shot",
        "medium shot",
        "close-up shot",
    ]):
        return texto_limpio

    if get_ai_provider_mode() == "local":
        try:
            content, _ = ollama_chat_sync(
                messages=[
                    {"role": "system", "content": sys_prompt},
                    {"role": "user", "content": texto_limpio}
                ],
                models=[get_ollama_model_primary(), get_ollama_model_secondary()],
                temperature=0.3,
                timeout=max(timeout, 30.0),
            )
            if content and len(content.strip()) > 2:
                return content.strip().strip('"').strip("'")
        except Exception as e:
            logger.warning(f"⚠️ [ollama-local] No se pudo sintetizar prompt ({e}).")
            return texto_limpio

    try:
        modelo_texto = os.getenv("DEFAULT_TEXT_MODEL", "gemini-2.5-flash")
        if not modelo_texto or "3.7" in modelo_texto:
            modelo_texto = "gemini-2.5-flash"
        cli = get_openai_client(timeout=timeout, max_retries=0)
        response = cli.chat.completions.create(
            model=modelo_texto,
            messages=[
                {"role": "system", "content": sys_prompt},
                {"role": "user", "content": texto_limpio}
            ],
            temperature=0.3,
            timeout=timeout
        )
        content = limpiar_etiquetas_razonamiento(response.choices[0].message.content or "")
        if content and len(content.strip()) > 2:
            return content.strip().strip('"').strip("'")
    except Exception as e:
        logger.warning(f"⚠️ No se pudo realizar síntesis LLM del prompt ({e}).")
        return texto_limpio

    return texto_limpio


def _limpiar_relleno_y_planos_prompt(texto: str, quitar_planos: bool = True) -> str:
    """Elimina frases narrativas de relleno y prefijos de plano duplicados para SDXL."""
    res = (texto or "").strip().strip('"').strip("'")
    if not res:
        return ""
    # Eliminar frases narrativas de relleno al inicio
    res = re.sub(
        r"^(?:the scene captures|this illustration shows|this scene shows|this image shows|"
        r"the illustration shows|a comic panel depicting|the panel depicts|the image depicts|"
        r"an illustration of|in this scene|depicting)\s*(?:of\s*)?[:,]?\s*",
        "",
        res,
        flags=re.IGNORECASE,
    ).strip()
    if quitar_planos:
        # Eliminar prefijos de plano redundantes (incluyendo artículo opcional "a/an/the")
        patron_plano = (
            r"^(?:(?:a|an|the)\s+)?(?:wide establishing shot|establishing shot|wide shot|full[\s-]?body shot|"
            r"full shot|medium shot|close[\s-]?up shot|close[\s-]?up|macro detail shot|"
            r"overhead top[\s-]?down shot|dramatic low angle shot|dynamic tilted dutch angle shot)"
            r"(?:\s+of\b|\s*[,.:;-]\s*|\s+)"
        )
        # Aplicar hasta 2 veces por si el LLM encadena dos etiquetas de plano seguidas
        for _ in range(2):
            nuevo = re.sub(patron_plano, "", res, flags=re.IGNORECASE).strip()
            if nuevo == res:
                break
            res = nuevo
    return res.strip(" ,.")


def optimizar_descripcion_escena_con_llm(
    texto_escena_es: str,
    personajes_info: Optional[List[str]] = None,
    plano_en: Optional[str] = None,
    estilo_id: Optional[str] = None,
) -> str:
    """Traduce y condensa fielmente la escena del usuario en etiquetas visuales directas en inglés para SDXL."""
    texto_limpio = (texto_escena_es or "").strip()
    if not texto_limpio:
        return ""

    estilo_efectivo = estilo_id or _ACTIVE_STYLE_CONTEXT.get()
    from services.ai_orchestrator import es_estilo_occidental, sanitizar_estilo_occidental_si_aplica
    es_occ = es_estilo_occidental(estilo_efectivo)

    sys_prompt = (
        "You are an SDXL visual prompt translator and condenser. "
        "Translate EVERY Spanish descriptive word completely into natural English; NEVER leave Spanish words or Spanglish mixed in the output. "
        "NEVER translate proper nouns or character names (keep names like 'Mateo de la Cruz', 'Clara de los Santos', etc. verbatim; NEVER turn 'de la' or 'de los' inside a name into 'of the'). "
        "Return ONLY direct, concise comma-separated visual tags and short visual phrases in English for a single continuous full-bleed illustration. "
        "NEVER write narrative filler prose like 'The scene captures...', 'This illustration shows...', or 'A comic panel depicting...'. "
        "NEVER include 'comic style', 'detailed comic style', 'manga page', 'comic page', 'comic strip', or 'multiple panels' because they cause unwanted split-panel grids. "
        "NEVER include 'photorealistic', 'photorealistic texture', or 'hyperrealistic' for 2D anime, manga, or comic illustrations. "
        "NEVER prepend camera shot types ('wide establishing shot', 'full body shot', 'medium shot', 'close-up shot') because framing is injected separately. "
        "Preserve characters, gender, physical traits, clothing, objects, setting, lighting, and physical actions. "
        "Keep it under 240 characters. Output ONLY the English visual tags without quotes or explanations."
    )
    if es_occ:
        sys_prompt += (
            " WESTERN COMIC / GRAPHIC NOVEL STYLE ACTIVE: use western comic book illustration and graphic novel panel "
            "terminology; STRICTLY FORBIDDEN to write 'anime style', 'detailed anime style', or 'manga style'."
        )
    if personajes_info:
        sys_prompt += f" Proper character names to keep verbatim (do NOT translate): {', '.join(personajes_info)}."
    if plano_en:
        sys_prompt += (
            f" The camera framing is already fixed externally as '{plano_en}'; "
            "do NOT repeat it or add any conflicting shot type."
        )

    resultado = traducir_texto(texto_limpio, sys_prompt, timeout=30.0)
    limpio = _limpiar_relleno_y_planos_prompt(resultado, quitar_planos=True)
    limpio = _sanitizar_anti_subvinetas(limpio, inyectar_si_falta=False)
    return sanitizar_estilo_occidental_si_aplica(limpio, estilo_id=estilo_efectivo)


def traducir_y_optimizar_prompt_flux(
    texto_escena: str = "",
    prompt: str = "",
    style_prompt: str = "",
    seed: Optional[int] = None,
    proyecto: Optional[object] = None,
    personajes_info: Optional[List[str]] = None,
    **kwargs
) -> str:
    """
    Función de compatibilidad que delega directamente en optimizar_descripcion_escena_con_llm.
    Sin interceptores ni plantillas hardcodeadas.
    """
    texto_evaluar = (prompt or texto_escena or "").strip()
    return optimizar_descripcion_escena_con_llm(texto_evaluar, personajes_info=personajes_info)


def generar_texto_guion(
    prompt: str,
    system_prompt: str = None,
    json_mode: bool = False,
    model: str = None,
    timeout: float = 180.0,
):
    """
    Genera texto, sinopsis, arcos o guiones técnicos.
    Por defecto opera 100% en LOCAL mediante Ollama (`qwen3:14b` con fallback a `gemma3:12b`).
    Solo recurre a FreeLLMAPI si `AI_PROVIDER_MODE` se configura explícitamente fuera de 'local'.
    """
    messages = []
    if system_prompt:
        messages.append({"role": "system", "content": system_prompt})
    messages.append({"role": "user", "content": prompt})

    # ─── MODO LOCAL-FIRST (OLLAMA) ────────────────────────────────────────────
    if get_ai_provider_mode() == "local":
        modelos = []
        if model and not any(cloud_tag in str(model).lower() for cloud_tag in ("gemini", "gpt", "claude", "freellm")):
            modelos.append(model)
        if get_ollama_model_primary() not in modelos:
            modelos.append(get_ollama_model_primary())
        if get_ollama_model_secondary() not in modelos:
            modelos.append(get_ollama_model_secondary())

        content, _ = ollama_chat_sync(
            messages=messages,
            models=modelos,
            temperature=0.7,
            json_mode=json_mode,
            timeout=timeout,
        )

        if json_mode:
            try:
                match = re.search(r'```(?:json)?\s*([\s\S]*?)\s*```', content, re.IGNORECASE)
                raw_json = match.group(1).strip() if match else content.strip()
                inicio = raw_json.find('{')
                fin = raw_json.rfind('}')
                if inicio != -1 and fin != -1 and fin > inicio:
                    raw_json = raw_json[inicio:fin + 1]
                return json.loads(raw_json)
            except Exception as e:
                logger.warning(f"Error parseando JSON de respuesta de Ollama: {e}")
                return content

        return content

    # ─── MODO SECUNDARIO CLOUD (FREEELLMAPI) ──────────────────────────────────
    modelo_usar = model or (os.getenv("DEFAULT_JSON_MODEL") if json_mode else os.getenv("DEFAULT_TEXT_MODEL"))
    if not modelo_usar:
        modelo_usar = "Qwen/Qwen3-Coder-480B-A35B-Instruct" if json_mode else "gemini-2.5-flash"
    if modelo_usar and "3.7" in str(modelo_usar):
        modelo_usar = "gemini-2.5-flash"

    params = {
        "model": modelo_usar,
        "messages": messages,
        "temperature": 0.7
    }
    if json_mode:
        params["response_format"] = {"type": "json_object"}
        
    try:
        cli = get_openai_client(timeout=60.0)
        response = cli.chat.completions.create(**params)
        content = limpiar_etiquetas_razonamiento(response.choices[0].message.content or "")
        
        if json_mode:
            try:
                return json.loads(content)
            except Exception as e:
                logger.warning(f"Error parseando JSON de respuesta del modelo {modelo_usar}: {e}")
                return content
                
        return content
    except HTTPException:
        raise
    except Exception as e:
        if is_connection_error(e):
            logger.error(f"❌ Error de conexión con FreeLLMAPI en puerto 31415: {e}")
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="No se pudo conectar con el servidor local de FreeLLMAPI en el puerto 31415. Asegúrate de que la aplicación FreeLLMAPI esté abierta."
            )
        logger.error(f"❌ Error en proveedor de texto FreeLLMAPI ({modelo_usar}): {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Error en proveedor de texto FreeLLMAPI: {str(e)}"
        )


def _es_error_429_o_cuota(e: Exception) -> bool:
    """Detecta si la excepción corresponde a error 429 de límite de cuota o neuronas agotadas en Cloudflare."""
    if not e:
        return False
    msg = str(e).lower()
    status_code = getattr(e, "status_code", None)
    if status_code == 429:
        return True
    return any(kw in msg for kw in [
        "429", "quota", "rate limit", "rate_limit", "neurons", "limit reached", "exhausted", "too many requests", "cloudflare"
    ])


def generar_imagen_pollinations_flux_sync(
    prompt: str,
    width: int = 1024,
    height: int = 1024,
    seed: Optional[int] = None
) -> bytes:
    """Fallback gratuito sin límites cuando Cloudflare Workers AI agota sus 10.000 neuronas (versión síncrona)."""
    prompt_encoded = urllib.parse.quote(prompt)
    seed_param = f"&seed={seed}" if seed is not None else ""
    url = f"https://image.pollinations.ai/prompt/{prompt_encoded}?model=flux&width={width}&height={height}&nologo=true{seed_param}"
    logger.info(f"🌐 [POLLINATIONS FLUX.1] Solicitando imagen de respaldo: {url[:100]}...")
    with httpx.Client(timeout=60.0, follow_redirects=True) as client:
        resp = client.get(url)
        if resp.status_code == 200 and len(resp.content) > 1000:
            return resp.content
    raise HTTPException(status_code=502, detail="Todos los proveedores de imagen fallaron (FreeLLMAPI y Pollinations Fallback)")


async def generar_imagen_pollinations_flux(
    prompt: str,
    width: int = 1024,
    height: int = 1024,
    seed: Optional[int] = None
) -> bytes:
    """Fallback gratuito sin límites cuando Cloudflare Workers AI agota sus 10.000 neuronas (versión asíncrona)."""
    prompt_encoded = urllib.parse.quote(prompt)
    seed_param = f"&seed={seed}" if seed is not None else ""
    url = f"https://image.pollinations.ai/prompt/{prompt_encoded}?model=flux&width={width}&height={height}&nologo=true{seed_param}"
    logger.info(f"🌐 [POLLINATIONS FLUX.1] Solicitando imagen de respaldo: {url[:100]}...")
    async with httpx.AsyncClient(timeout=60.0, follow_redirects=True) as client:
        resp = await client.get(url)
        if resp.status_code == 200 and len(resp.content) > 1000:
            return resp.content
    raise HTTPException(status_code=502, detail="Todos los proveedores de imagen fallaron (FreeLLMAPI y Pollinations Fallback)")


def generar_imagen_panel(
    prompt: str,
    size: str = "1024x1024",
    model: str = None,
    proyecto_id: Optional[int] = None,
    seed: Optional[int] = None,
    subdirectorio: str = "portadas",
    proyecto: Optional[object] = None,
    return_telemetry: bool = False,
    estilo_id: Optional[str] = None,
    character_image_path: Optional[str] = None,
    pose_path: Optional[str] = None,
    controlnet_mode: Optional[str] = "openpose",
    workflow_hint: Optional[str] = None,
    num_personajes: Optional[int] = None,
    prompt_negativo: Optional[str] = None,
    lora_strength_override: Optional[float] = None,
    face_ref_path: Optional[str] = None,
    face_ref_personaje_id: Optional[int] = None,
    face_refs_regional: Optional[List[Any]] = None,
    regional_prompts: Optional[List[str]] = None,
    encuadre: Optional[str] = None,
):
    """
    Genera viñetas de cómic/manga y portadas oficiales consumiendo exclusivamente
    los modelos de imagen de alta fidelidad habilitados en FreeLLMAPI:
    - Modelo principal: FLUX.1 Dev (`black-forest-labs/flux-1-dev`)
    - Modelo secundario: FLUX.1 [schnell] (`@cf/black-forest-labs/flux-1-schnell` de Cloudflare)
    - Fallback de contingencia: Pollinations FLUX.1 cuando Cloudflare agota la cuota diaria (429 / 10,000 neurons)
    
    Procesa la respuesta (URL remota o Base64), la almacena localmente en uploads/<subdirectorio>/
    y retorna la URL relativa accesible.

    :param prompt: Prompt descriptivo de la escena/personaje/portada.
    :param size: Dimensiones o aspect ratio de la imagen (ej. 768x1024, 768x1152, 576x1024, 1024x1024).
    :param model: Modelo de difusión opcional. Si no se pasa, intenta FLUX.1 Dev y luego FLUX.1 Schnell.
    :param proyecto_id: ID opcional del proyecto para vincular el nombre del archivo en disco.
    :param seed: Semilla aleatoria opcional para variaciones estocásticas exactas.
    :param subdirectorio: Directorio de destino ('portadas', 'vinetas', 'personajes').
    :param proyecto: Objeto opcional del proyecto para acceder a metadatos de estilo.
    :return: URL relativa servible (/uploads/.../...) o URI base64.
    """
    global _last_image_telemetry
    t_start_total = time.time()
    prompt_final = asegurar_longitud_prompt((prompt or "").strip(), limite_max=1800)

    # ─── MODO LOCAL-FIRST (COMFYUI EXCLUSIVO) ─────────────────────────────────
    if get_ai_provider_mode() == "local":
        from services.image_generator import generar_imagen_comfyui_local
        ruta_local, telemetry = generar_imagen_comfyui_local(
            prompt=prompt_final,
            size=size,
            proyecto_id=proyecto_id,
            seed=seed,
            subdirectorio=subdirectorio,
            estilo_id=estilo_id,
            character_image_path=character_image_path,
            pose_path=pose_path,
            controlnet_mode=controlnet_mode or "openpose",
            workflow_hint=workflow_hint,
            proyecto=proyecto,
            num_personajes=num_personajes,
            prompt_negativo=prompt_negativo,
            lora_strength_override=lora_strength_override,
            face_ref_path=face_ref_path,
            face_ref_personaje_id=face_ref_personaje_id,
            face_refs_regional=face_refs_regional,
            regional_prompts=regional_prompts,
            encuadre=encuadre,
        )
        _last_image_telemetry = dict(telemetry)
        if return_telemetry:
            return ruta_local, telemetry
        return ruta_local

    # ─── MODO SECUNDARIO CLOUD (FREEELLMAPI) ──────────────────────────────────
    modelos_a_intentar: List[str] = []
    if model:
        modelos_a_intentar.append(model)
    else:
        # 1. Modelo principal de alta fidelidad FLUX.1 Dev (NVIDIA NIM / Local)
        modelo_principal = os.getenv("DEFAULT_IMAGE_MODEL", "black-forest-labs/flux-1-dev")
        modelos_a_intentar.append(modelo_principal)
        
        # 2. Modelo secundario / fallback rápido FLUX.1 [schnell] (Cloudflare)
        modelo_secundario = os.getenv("SECONDARY_IMAGE_MODEL", "@cf/black-forest-labs/flux-1-schnell")
        if modelo_secundario not in modelos_a_intentar:
            modelos_a_intentar.append(modelo_secundario)

    cli = get_openai_client(timeout=90.0)
    ultimo_error = None

    for idx, modelo_actual in enumerate(modelos_a_intentar):
        try:
            logger.info(f"🎨 Despachando generación de imagen a FreeLLMAPI [{modelo_actual}] ({size}) [seed={seed}]: {prompt_final[:80]}...")
            
            extra_payload = {}
            if seed is not None:
                extra_payload["seed"] = int(seed)

            gen_kwargs = {
                "model": modelo_actual,
                "prompt": prompt_final,
                "size": size,
                "timeout": 90.0
            }
            if extra_payload:
                gen_kwargs["extra_body"] = extra_payload

            modelo_usar = modelo_actual
            print("\n" + "="*60)
            print(">>> [FLUX.1 INFERENCE] PROMPT FINAL ENVIADO:\n", prompt_final)
            print(f">>> MODELO: {modelo_usar} | SEED: {seed} | SIZE: {size}")
            print("="*60 + "\n")

            t_gen_start = time.time()
            response = cli.images.generate(**gen_kwargs)

            if not response.data or len(response.data) == 0:
                raise ValueError("Respuesta vacía recibida de FreeLLMAPI.")

            lat_real = max(1, int((time.time() - t_start) * 1000)) if 't_start' in locals() else max(1, int((time.time() - t_gen_start) * 1000))
            prov_real = "cloudflare" if "@cf/" in str(modelo_actual) else "freellmapi"
            _last_image_telemetry = {
                "provider": prov_real,
                "model": modelo_actual,
                "latency_ms": lat_real
            }

            item = response.data[0]

            # 1. Procesar respuesta en Base64
            if getattr(item, "b64_json", None) and item.b64_json:
                b64_str = item.b64_json
                if b64_str.startswith("data:image"):
                    b64_str = b64_str.split(",", 1)[-1]
                try:
                    img_bytes = base64.b64decode(b64_str)
                    return _guardar_imagen_local(img_bytes, proyecto_id=proyecto_id, subdirectorio=subdirectorio)
                except Exception as e_dec:
                    logger.warning(f"Error decodificando y guardando Base64 localmente: {e_dec}")
                    return f"data:image/png;base64,{b64_str}"

            # 2. Procesar respuesta en URL
            if getattr(item, "url", None) and item.url:
                url_val = item.url
                if url_val.startswith("data:image"):
                    try:
                        b64_str = url_val.split(",", 1)[-1]
                        img_bytes = base64.b64decode(b64_str)
                        return _guardar_imagen_local(img_bytes, proyecto_id=proyecto_id, subdirectorio=subdirectorio)
                    except Exception:
                        return url_val
                elif url_val.startswith("http://") or url_val.startswith("https://"):
                    try:
                        with httpx.Client(timeout=30.0, follow_redirects=True) as http_client:
                            r = http_client.get(url_val)
                            if r.status_code == 200:
                                return _guardar_imagen_local(r.content, proyecto_id=proyecto_id, subdirectorio=subdirectorio)
                    except Exception as e_dl:
                        logger.warning(f"No se pudo descargar imagen remota {url_val}: {e_dl}")
                    return url_val
                elif url_val.startswith("/uploads/"):
                    return url_val
                return url_val

            raise ValueError("La respuesta de FreeLLMAPI no contiene 'url' ni 'b64_json'")

        except Exception as e:
            ultimo_error = e
            # Si el fallo es de conexión directa al servidor FreeLLMAPI (puerto 31415 apagado / WinError 10061),
            # no tiene sentido reintentar con el modelo secundario ya que el daemon no responde.
            if is_connection_error(e):
                logger.error(f"❌ Conexión rechazada con FreeLLMAPI (puerto 31415): {e}")
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail="Motor de imagen no disponible: No se pudo conectar con el servidor local de FreeLLMAPI en el puerto 31415. Asegúrate de que la aplicación FreeLLMAPI esté abierta y tenga activado FLUX en la sección Modelos > Imagen. Verifica ComfyUI o la API Key."
                )

            logger.warning(f"⚠️ Falló generación con modelo '{modelo_actual}' ({e}). Intentando alternativa...")

    # Fallo explícito: Prohibido recurrir a image.pollinations.ai silenciosamente
    logger.error(f"❌ Motor de imagen no disponible: {ultimo_error}")
    raise HTTPException(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        detail=f"Motor de imagen no disponible: {str(ultimo_error)}. Verifica ComfyUI o la API Key."
    )



def extraer_adn_visual_multimodal(
    ruta_imagen: str,
    descripcion_base: str = "",
    ropa_base: str = ""
) -> str:
    """
    Analiza visualmente el avatar oficial de un personaje mediante Gemini 2.5 Flash
    (con fallback asistido de traducción y condensación) y extrae su ADN Visual técnico
    inmutable en inglés (< 250 caracteres, tokens separados por comas).
    """
    logger.info(f"👁️ Extrayendo ADN visual multimodal para imagen: {ruta_imagen}")

    img_bytes = None
    mime_type = "image/png"

    ruta_sin_query = (ruta_imagen or "").strip().split("?", 1)[0].split("#", 1)[0]
    posibles_rutas = []
    p_orig = Path(ruta_sin_query)
    if p_orig.is_absolute() and p_orig.exists():
        posibles_rutas.append(p_orig)
    else:
        limpio = ruta_sin_query.lstrip("/").replace("\\", "/")
        posibles_rutas.append(Path(limpio))
        posibles_rutas.append(Path("backend") / limpio)
        posibles_rutas.append(Path(__file__).resolve().parent.parent / limpio)
        posibles_rutas.append(Path(__file__).resolve().parent.parent / "uploads" / "personajes" / Path(limpio).name)

    archivo_encontrado = None
    for pr in posibles_rutas:
        if pr.exists() and pr.is_file():
            archivo_encontrado = pr
            break

    if archivo_encontrado:
        ext = archivo_encontrado.suffix.lower()
        mime_map = {
            ".png": "image/png",
            ".jpg": "image/jpeg",
            ".jpeg": "image/jpeg",
            ".webp": "image/webp"
        }
        mime_type = mime_map.get(ext, "image/png")
        try:
            with open(archivo_encontrado, "rb") as f:
                img_bytes = f.read()
        except Exception as e_read:
            logger.warning(f"No se pudo leer archivo de imagen {archivo_encontrado}: {e_read}")
    elif ruta_imagen.startswith("data:image"):
        try:
            header, b64_str = ruta_imagen.split(",", 1)
            mime_type = header.split(";")[0].split(":")[1]
            img_bytes = base64.b64decode(b64_str)
        except Exception as e_b64:
            logger.warning(f"Error decodificando data URI: {e_b64}")

    system_prompt = (
        "You are a master character designer for comics. "
        "Analyze this 2D character portrait and extract an exact, immutable physical description in English for FLUX.1. "
        "Detail hair color, exact hairstyle, facial shape, eye color, nose shape, and every clothing item. "
        "DO NOT invent items not visible (no glasses unless present). "
        "Keep it under 250 characters, comma-separated tokens. Output ONLY the English tokens."
    )

    # 1. Modo Local-First: Ollama Vision (gemma3:12b) sin salir a la nube
    if img_bytes and get_ai_provider_mode() == "local":
        try:
            b64_img = base64.b64encode(img_bytes).decode("utf-8")
            modelo_vision = get_ollama_model_secondary()
            logger.info(f"👁️ [ollama-local] Analizando retrato con {modelo_vision} para calibrar ADN visual...")
            content, _ = ollama_chat_sync(
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": "Extract the character visual DNA tokens in English.", "images": [b64_img]}
                ],
                models=[modelo_vision],
                temperature=0.2,
                timeout=60.0,
            )
            if content:
                texto = content.strip().strip('"').strip("'")
                if ":" in texto and len(texto.split(":")[0]) < 25:
                    texto = texto.split(":", 1)[1].strip()
                if len(texto) > 250:
                    tokens = [t.strip() for t in texto.split(",") if t.strip()]
                    acc = []
                    for t in tokens:
                        if sum(len(x) + 2 for x in acc) + len(t) <= 245:
                            acc.append(t)
                        else:
                            break
                    texto = ", ".join(acc) if acc else texto[:245]
                if texto:
                    logger.info(f"✅ ADN Visual calibrado con Ollama Vision ({modelo_vision}): {texto}")
                    return texto
        except Exception as e_ollama_v:
            logger.warning(f"Ollama Vision falló al calibrar ADN ({e_ollama_v}). Aplicando fallback...")
    elif img_bytes:
        # Modo Cloud secundario: Gemini 2.5 Flash multimodal
        gemini_key = os.getenv("GEMINI_API_KEY", "").strip()
        if gemini_key:
            try:
                from google import genai
                from google.genai import types
                client = genai.Client(api_key=gemini_key)
                logger.info("Enviando imagen a Gemini 2.5 Flash para calibrar ADN visual...")
                response = client.models.generate_content(
                    model="gemini-2.5-flash",
                    contents=[
                        types.Part.from_bytes(
                            data=img_bytes,
                            mime_type=mime_type
                        ),
                        system_prompt
                    ]
                )
                if response and response.text:
                    texto = response.text.strip().strip('"').strip("'")
                    if ":" in texto and len(texto.split(":")[0]) < 25:
                        texto = texto.split(":", 1)[1].strip()
                    if texto:
                        if len(texto) > 250:
                            tokens = [t.strip() for t in texto.split(",") if t.strip()]
                            acc = []
                            for t in tokens:
                                if sum(len(x) + 2 for x in acc) + len(t) <= 245:
                                    acc.append(t)
                                else:
                                    break
                            texto = ", ".join(acc) if acc else texto[:245]
                        logger.info(f"✅ ADN Visual calibrado con Gemini: {texto}")
                        return texto
            except Exception as e_gemini:
                logger.warning(f"Gemini Vision falló al calibrar ADN ({e_gemini}). Aplicando fallback...")

    # 2. Fallback asistido: traducir y condensar descripcion_base y ropa_base
    base_text = f"{descripcion_base.strip()}, {ropa_base.strip()}".strip(" ,")
    if base_text:
        traduccion = traducir_escena_asistida(base_text)
        tokens_base = [t.strip() for t in traduccion.replace(".", ",").split(",") if t.strip()]
        adn_fallback = ", ".join(tokens_base)[:245].rstrip(", ")
        return adn_fallback or "characteristic comic character appearance, detailed face and attire"

    return "characteristic comic character appearance, detailed 2D comic art"

