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

_FEMENINO_PERSONAJE_RE = re.compile(
    r"\b(mujer|chica|niña|nina|hechicera|guerrera|bruja|sacerdotisa|princesa|reina|"
    r"dama|doncella|devoradora|esbelta|femenina|cazadora|asesina|heroína|heroina|"
    r"muchacha|anciana|abuela|madre|hermana|hija|novia|esposa|curandera|pescadora|pelirroja|"
    r"woman|girl|female|sorceress|witch|priestess|princess|queen|lady|maiden|she|her|feminine)\b",
    flags=re.IGNORECASE,
)
_MASCULINO_PERSONAJE_RE = re.compile(
    r"\b(hombre|chico|anciano|inquisidor|pescador|caballero|guerrero|monje|sacerdote|"
    r"padre|señor|senor|varón|varon|masculino|muchacho|abuelo|hermano|hijo|novio|esposo|barba|bigote|"
    r"man|male|boy|old man|inquisitor|fisherman|knight|warrior|monk|priest|father|lord|his|he|beard|bearded|mustache)\b",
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
    analizando sus campos de ficha (nombre, rol, descripción, ADN, vestimenta, personalidad).
    """
    partes = [texto_extra or ""]
    if personaje is not None:
        for attr in ("nombre", "rol", "adn_visual", "descripcion_fisica", "ropa_tipica", "vestimenta", "personalidad"):
            val = getattr(personaje, attr, None)
            if val:
                partes.append(str(val))
    texto = " ".join(partes).lower()
    if _FEMENINO_PERSONAJE_RE.search(texto):
        return "female"
    if _MASCULINO_PERSONAJE_RE.search(texto):
        return "male"
    return "neutral"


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

    # 2. Coincidencia exacta en las 25 Biblias Legendarias
    if clean_id and clean_id in STYLE_BIBLES:
        return STYLE_BIBLES[clean_id]

    # 3. Coincidencia parcial en las 25 Biblias Legendarias (solo si clean_id no está vacío)
    if clean_id:
        for k, v in STYLE_BIBLES.items():
            if k in clean_id or clean_id in k:
                return v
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
