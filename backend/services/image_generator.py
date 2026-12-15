# services/image_generator.py
# Motor exclusivo de generación de imágenes en LOCAL-FIRST mediante ComfyUI (http://127.0.0.1:8188).
# Integración de 4 Workflows API (base, facedetailer, controlnet, character) + 26 LoRAs + 19 Poses.
# Si ComfyUI no está encendido, devuelve HTTP 503 con diagnóstico explícito en español.

import os
import time
import uuid
import json
import copy
import hashlib
import logging
from typing import Optional, Dict, Any, Tuple, List
from pathlib import Path
import httpx
from fastapi import HTTPException, status
from dotenv import load_dotenv
from data.style_bibles import obtener_prefijo_estilo_sdxl, estilo_tiene_lora_real

env_path = Path(__file__).resolve().parent.parent / ".env"
load_dotenv(dotenv_path=env_path)
load_dotenv()

logger = logging.getLogger("mep.image_generator")

COMFYUI_BASE_URL = os.getenv("COMFYUI_BASE_URL", "http://127.0.0.1:8188").rstrip("/")
COMFYUI_DEFAULT_CHECKPOINT = os.getenv("COMFYUI_CHECKPOINT", "animagineXL40_v4Opt.safetensors")
MEP_LAB_DIR = os.getenv("MEP_LAB_DIR", r"C:\AI_Lab\MEP_LoRA_Lab")

# Rutas base para workflows y registros
WORKFLOWS_DIR_PRIMARY = Path(MEP_LAB_DIR) / "workflows"
WORKFLOWS_DIR_BACKUP = Path(__file__).resolve().parent.parent.parent / "frontend" / "public" / "comfyui" / "workflows"

STYLES_REGISTRY_PRIMARY = Path(MEP_LAB_DIR) / "mep_styles_registry.json"
STYLES_REGISTRY_BACKUP = Path(__file__).resolve().parent.parent.parent / "frontend" / "public" / "comfyui" / "mep_styles_registry.json"

POSES_REGISTRY_FILE = Path(__file__).resolve().parent.parent.parent / "frontend" / "public" / "comfyui" / "mep_poses_registry.json"
STYLE_REFS_DIR = Path(MEP_LAB_DIR) / "style_refs"

ASPECT_RATIO_MAP: Dict[str, Tuple[int, int]] = {
    "3:4": (832, 1216),
    "1:1": (1024, 1024),
    "16:9": (1216, 832),
    "2:3": (832, 1216),
    "9:16": (768, 1344),
    "4:3": (1152, 896),
}

DEFAULT_NEGATIVE_PROMPT = (
    "multiple panels, comic strip, comic page, split screen, panel borders, grid layout, "
    "speech bubbles, text, watermark, letters, signature, logo, title, speech bubble, "
    "blurry, low quality, lowres, bad anatomy, deformed limbs, extra fingers, distorted, ugly"
)

RAICES_DE_CENIZA_RESIDUE_TOKENS = (
    "raices_de_ceniza",
    "isabel y antonio",
    "isabel",
    "galeon",
    "galeón",
    "gemini_generated_image",
    "antonio.png",
    "duarte.png",
)

ESTILOS_GRUPO_ANIME = frozenset({
    "kodomo_aventura",
    "shonen_legendario",
    "shojo_mistico",
    "isekai_fantasia",
    "mecha_clasico",
    "anime_pastoral",
    "belleza_melancolica",
    "cosmos_mitologico",
    "gotico_vampirico",
    "cyberpunk_90s",
    "cyberpunk_209x",
    "seinen_psicologico",
})

ESTILOS_GRUPO_COMIC_OCCIDENTAL = frozenset({
    "humor_bruguera",
    "mortadela_y_salchichon",
    "bande_dessinee_gala",
    "galos_y_druidas",
    "franco_belga",
    "superheroe_cotidiano",
    "superperez",
    "barabaros",
    "espada_y_brujeria",
    "superheroes_moderno",
    "heroe_miltru",
    "comic_americano",
    "hero_vintage_modern",
    "us_vintage",
    "el_capitan_rayo",
    "vigilante_nocturno",
    "reloj_del_juicio",
    "indie_underground",
    "noir_detective",
})

ESTILOS_2D_SIN_JUGGERNAUT = ESTILOS_GRUPO_ANIME | ESTILOS_GRUPO_COMIC_OCCIDENTAL

ESTILOS_RETRO_ANIME_FUERTE = frozenset({
    "cosmos_mitologico",
    "mecha_clasico",
    "shonen_legendario",
    "shojo_mistico",
    "cyberpunk_90s",
    "cyberpunk_209x",
    "anime_pastoral",
})

CHECKPOINTS_ANIME_PRIORIDAD = (
    "animagine",
    "noobai",
    "kohaku",
    "illustrious",
    "counterfeit",
    "albedobase",
    "anime",
    "manga",
)

CHECKPOINTS_OCCIDENTAL_PRIORIDAD = (
    "albedobase",
    "comic",
)

ANIMAGINE_QUALITY_PREFIX = "masterpiece, high score, great score, absurdres"
ANIMAGINE_NEGATIVE_TAGS = (
    "lowres, bad anatomy, bad hands, worst quality, low quality, "
    "low score, bad score, average score, flat coloring, unfinished, "
    "rough sketch, simple flat sticker, jpeg artifacts"
)


def _es_residuo_raices_de_ceniza(valor: Any) -> bool:
    """Detecta cualquier archivo, LoRA o trigger residual del proyecto privado raices_de_ceniza."""
    if not isinstance(valor, str) or not valor.strip():
        return False
    low = valor.replace("\\", "/").strip().lower()
    return any(tok in low for tok in RAICES_DE_CENIZA_RESIDUE_TOKENS)

# Mapeo de respaldo estático de las 2 imágenes de referencia para cada uno de los 26 estilos
STYLE_REFS_STATIC_MAP: Dict[str, Tuple[str, ...]] = {
    "anime_pastoral": ("ghibli1.webp", "ghibli5.webp"),
    "barabaros": ("Barbar Conan 1_0004.png", "conan-la-leyenda-d6ed23_0031.png"),
    "belleza_melancolica": ("violetevengarden.webp", "violetevengarden6.webp"),
    "cosmos_mitologico": ("zodiaco10.webp", "zodiaco13.webp"),
    "cyberpunk_209X": ("akira21.webp", "ghost15.webp"),
    "el_capitan_rayo": ("capitantrueno.png", "El Capitán Trueno (Edición Histórica) 051 - Zerdak - El Jíba_0016.png"),
    "fantasia_oscura": ("titanes40.webp", "titanes6.webp"),
    "franco_belga": ("tintin12.webp", "tintin13.webp"),
    "galos_y_druidas": ("asterixyobelix16.webp", "asterixyobelix6.webp"),
    "gotico_vampirico": ("hellsing28.webp", "hellsing7.webp"),
    "heroe_miltru": ("invencible2.webp", "invencible23.webp"),
    "hero_vintage_modern": ("marvel1.webp", "marvel5.png"),
    "indie_underground": ("crumb.png", "crumb3.png"),
    "isekai_fantasia": ("frieren1.webp", "frieren4.webp"),
    "jidaigeki_samurai": ("ninjas5.webp", "ninjas7.webp"),
    "kodomo_aventura": ("pokemon17.png", "pokemon18.webp"),
    "mecha_clasico": ("daiapollon3.webp", "mazinger1.webp"),
    "mortadela_y_salchichon": (
        "satira_iberica_1.jpeg",
        "satira_iberica_2.jpeg",
        "satira_iberica_3.jpeg",
        "satira_iberica_4.jpeg",
    ),
    "raices_de_ceniza": ("Gemini_Generated_Image_i55zuzi55zuzi55z.png", "Isabel y Antonio junto al Galeón.png"),
    "reloj_del_juicio": ("watchmen18.webp", "watchmen6.png"),
    "seinen_psicologico": ("deathnote19.webp", "deathnote5.webp"),
    "shojo_mistico": ("sailormoon2.webp", "sailormoon26.webp"),
    "shonen_legendario": ("dragonball14.webp", "dragonball19.webp"),
    "superperez": ("superlopez26.png", "superlopez29.png"),
    "us_vintage": ("marvelretro.webp", "marvelretro29.png"),
    "vigilante_nocturno": ("dc.webp", "dc7.webp"),
}

# Cachés en memoria
_cached_styles_registry: Optional[Dict[str, Any]] = None
_cached_poses_registry: Optional[Dict[str, Any]] = None
_cached_workflow_templates: Dict[str, Dict[str, Any]] = {}
_cached_loadimage_list: List[str] = []
_cached_loadimage_ts: float = 0.0
LOADIMAGE_CACHE_TTL_SEC: float = 60.0


def get_comfyui_base_url() -> str:
    return os.getenv("COMFYUI_BASE_URL", COMFYUI_BASE_URL).rstrip("/")


# ─── GESTIÓN DE REGISTROS (ESTILOS Y POSES) ──────────────────────────────────

def obtener_styles_registro() -> Dict[str, Any]:
    """Carga el registro completo de estilos desde el Lab o el respaldo frontend."""
    global _cached_styles_registry
    if _cached_styles_registry is not None:
        return _cached_styles_registry

    rutas = [STYLES_REGISTRY_PRIMARY, STYLES_REGISTRY_BACKUP]
    for ruta in rutas:
        if ruta.exists():
            try:
                with open(ruta, "r", encoding="utf-8-sig") as f:
                    _cached_styles_registry = json.load(f)
                    return _cached_styles_registry
            except Exception as e:
                logger.warning(f"Error cargando registro de estilos de {ruta}: {e}")

    _cached_styles_registry = {}
    return _cached_styles_registry


def obtener_estilo_de_registro(style_id: str) -> Optional[Dict[str, Any]]:
    """Obtiene la configuración de un estilo específico."""
    registro = obtener_styles_registro()
    if not style_id:
        return None
    clave = style_id.replace("legendario_", "").replace("aleatorio_", "").strip()
    if clave == "humor_bruguera":
        clave = "mortadela_y_salchichon"
    return registro.get(clave)


def _parse_owner_emails(value: Any) -> set:
    """Normaliza uno o varios correos de propietario (string separado por comas o lista)."""
    if not value:
        return set()
    if isinstance(value, (list, tuple, set)):
        raw_items = [str(v) for v in value]
    else:
        raw_items = str(value).split(",")
    return {item.strip().lower() for item in raw_items if item and item.strip()}


def _obtener_owner_emails_raices_defecto() -> set:
    """Devuelve los correos propietarios configurados para el estilo privado raices_de_ceniza."""
    raw = os.getenv("MEP_PRIVATE_STYLE_OWNER_EMAIL", "admin2@mep.dev")
    return _parse_owner_emails(raw)


def obtener_estilos_propios_registro(
    owner_email: Optional[str] = None,
    owner_user_id: Optional[int] = None,
) -> List[Dict[str, Any]]:
    """
    Devuelve los estilos registrados como propios/privados
    (is_private: True, id == 'raices_de_ceniza', o category in ('custom', 'estilo_propio')).
    Si se proporciona owner_email o owner_user_id, filtra estrictamente por propietario.
    """
    registro = obtener_styles_registro()
    estilos_propios = []

    comfy_loras_dir = Path(r"C:\Users\titou\StabilityMatrix\Data\Packages\ComfyUI\models\loras")
    mep_loras_dir = Path(MEP_LAB_DIR) / "loras"

    filtrar_por_propietario = owner_email is not None or owner_user_id is not None
    user_email_norm = (owner_email or "").strip().lower()
    env_private_owners = os.getenv("MEP_PRIVATE_STYLE_OWNER_EMAIL")

    for clave, datos in registro.items():
        is_private = bool(datos.get("is_private"))
        categoria = datos.get("category", "")
        if not (is_private or clave == "raices_de_ceniza" or categoria in ("custom", "estilo_propio")):
            continue

        entry_emails = _parse_owner_emails(datos.get("owner_email"))
        entry_user_id = datos.get("owner_user_id")

        if clave == "raices_de_ceniza":
            if not entry_emails:
                entry_emails = _obtener_owner_emails_raices_defecto()
            elif env_private_owners:
                entry_emails |= _parse_owner_emails(env_private_owners)

        if filtrar_por_propietario:
            email_match = bool(user_email_norm and user_email_norm in entry_emails)
            id_match = (
                owner_user_id is not None
                and entry_user_id is not None
                and str(entry_user_id) == str(owner_user_id)
            )
            if not (email_match or id_match):
                continue

        # Comprobar si existe LoRA entrenado
        lora_name = datos.get("lora_filename") or datos.get("lora_file")
        has_lora = False
        if lora_name:
            try:
                if (comfy_loras_dir / lora_name).exists() or (mep_loras_dir / lora_name).exists():
                    has_lora = True
            except Exception:
                pass

        if not has_lora and clave == "raices_de_ceniza":
            try:
                save_dir = Path(MEP_LAB_DIR) / "outputs_lora" / "raices_de_ceniza" / "save"
                if save_dir.exists() and any(save_dir.glob("*.safetensors")):
                    has_lora = True
            except Exception:
                pass

        # Número de imágenes de dataset
        num_images = 0
        try:
            dataset_path = Path(datos.get("dataset_path") or (Path(MEP_LAB_DIR) / "datasets" / clave))
            if dataset_path.exists() and dataset_path.is_dir():
                num_images = len([f for f in dataset_path.iterdir() if f.is_file() and f.suffix.lower() in ('.png', '.jpg', '.jpeg', '.webp')])
        except Exception:
            pass

        if num_images == 0:
            local_ds = Path("uploads/datasets") / clave
            if local_ds.exists() and local_ds.is_dir():
                num_images = len([f for f in local_ds.iterdir() if f.is_file() and f.suffix.lower() in ('.png', '.jpg', '.jpeg', '.webp')])

        if num_images == 0:
            num_images = int(datos.get("image_count", 0))

        # Referencias para previsualización
        preview_refs = []
        local_refs_dir = Path("uploads/style_refs") / clave
        if local_refs_dir.exists() and local_refs_dir.is_dir():
            for f in sorted(local_refs_dir.iterdir()):
                if f.is_file() and f.suffix.lower() in ('.png', '.jpg', '.jpeg', '.webp'):
                    preview_refs.append(f"/uploads/style_refs/{clave}/{f.name}")

        if not preview_refs:
            lab_refs_dir = Path(MEP_LAB_DIR) / "style_refs" / clave
            if lab_refs_dir.exists() and lab_refs_dir.is_dir():
                for f in sorted(lab_refs_dir.iterdir()):
                    if f.is_file() and f.suffix.lower() in ('.png', '.jpg', '.jpeg', '.webp'):
                        try:
                            local_refs_dir.mkdir(parents=True, exist_ok=True)
                            import shutil
                            shutil.copy2(f, local_refs_dir / f.name)
                        except Exception:
                            pass
                        preview_refs.append(f"/uploads/style_refs/{clave}/{f.name}")

        if not preview_refs and datos.get("preview_refs"):
            preview_refs = datos.get("preview_refs")

        estado = "lora_ready" if has_lora else "ipadapter_only"
        nombre = datos.get("nombre") or datos.get("project_name") or clave.replace("_", " ").title()

        estilos_propios.append({
            "id": clave,
            "nombre": nombre,
            "has_lora": has_lora,
            "num_dataset_images": num_images,
            "preview_refs": preview_refs[:4],
            "estado": estado,
            "category": "custom",
            "trigger_word": datos.get("trigger_word", f"mep_{clave}_style"),
            "owner_email": datos.get("owner_email") or (", ".join(sorted(entry_emails)) if entry_emails else None),
            "owner_user_id": entry_user_id,
        })

    return estilos_propios


def registrar_estilo_propio(
    nombre: str,
    imagenes: List[Tuple[str, bytes]],
    owner_user_id: Optional[int] = None,
    owner_email: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Crea un estilo propio guardando el dataset y registrándolo en mep_styles_registry.json,
    vinculándolo al usuario propietario (owner_user_id / owner_email).
    """
    import unicodedata, re
    global _cached_styles_registry

    clean_slug = unicodedata.normalize('NFKD', nombre or "").encode('ASCII', 'ignore').decode('utf-8').lower()
    style_id = re.sub(r'[^a-z0-9_]+', '_', clean_slug).strip('_')
    if not style_id:
        style_id = f"custom_{int(time.time())}"

    # Directorios destino
    lab_dataset_dir = Path(MEP_LAB_DIR) / "datasets" / style_id
    local_dataset_dir = Path("uploads/datasets") / style_id
    lab_refs_dir = Path(MEP_LAB_DIR) / "style_refs" / style_id
    local_refs_dir = Path("uploads/style_refs") / style_id
    comfy_input_dir = Path(r"C:\Users\titou\StabilityMatrix\Data\Packages\ComfyUI\input\mep_styles") / style_id

    for d in [lab_dataset_dir, local_dataset_dir, lab_refs_dir, local_refs_dir]:
        try:
            d.mkdir(parents=True, exist_ok=True)
        except Exception as e:
            logger.warning(f"No se pudo crear carpeta {d}: {e}")

    try:
        if comfy_input_dir.parent.parent.exists():
            comfy_input_dir.mkdir(parents=True, exist_ok=True)
    except Exception:
        pass

    saved_filenames = []
    preview_urls = []

    for idx, (filename, content) in enumerate(imagenes):
        ext = Path(filename).suffix.lower() or ".png"
        clean_name = f"{style_id}_{idx+1:03d}{ext}"

        # Guardar en datasets
        try:
            with open(lab_dataset_dir / clean_name, "wb") as f:
                f.write(content)
        except Exception:
            pass
        try:
            with open(local_dataset_dir / clean_name, "wb") as f:
                f.write(content)
        except Exception:
            pass

        saved_filenames.append(clean_name)

        # Primeras 2 imágenes se guardan como referencias de estilo
        if idx < 2:
            try:
                with open(lab_refs_dir / clean_name, "wb") as f:
                    f.write(content)
            except Exception:
                pass
            try:
                with open(local_refs_dir / clean_name, "wb") as f:
                    f.write(content)
            except Exception:
                pass
            try:
                if comfy_input_dir.exists():
                    with open(comfy_input_dir / clean_name, "wb") as f:
                        f.write(content)
            except Exception:
                pass

            preview_urls.append(f"/uploads/style_refs/{style_id}/{clean_name}")

    # Cargar y actualizar mep_styles_registry.json
    registro = obtener_styles_registro()
    owner_email_norm = (owner_email or "").strip().lower() or None
    new_entry = {
        "trigger_word": f"mep_{style_id}_style",
        "base_checkpoint": "albedobaseXL_v31Large.safetensors",
        "lora_filename": None,
        "recommended_strength": 0.65,
        "image_count": len(saved_filenames),
        "dataset_path": str(lab_dataset_dir),
        "inference_checkpoint": "albedobaseXL_v31Large.safetensors",
        "strength_clip": 0.45,
        "weight_style": 0.55,
        "cfg": 5.0,
        "qa_status": "APROBADO",
        "category": "custom",
        "is_private": True,
        "nombre": nombre,
        "style_refs": saved_filenames[:2],
        "preview_refs": preview_urls,
        "owner_user_id": owner_user_id,
        "owner_email": owner_email_norm,
    }

    registro[style_id] = new_entry
    _cached_styles_registry = registro

    for reg_path in [STYLES_REGISTRY_PRIMARY, STYLES_REGISTRY_BACKUP]:
        try:
            if reg_path.parent.exists():
                with open(reg_path, "w", encoding="utf-8") as f:
                    json.dump(registro, f, indent=2, ensure_ascii=False)
        except Exception as e:
            logger.warning(f"Error guardando registro en {reg_path}: {e}")

    return {
        "id": style_id,
        "nombre": nombre,
        "has_lora": False,
        "num_dataset_images": len(saved_filenames),
        "preview_refs": preview_urls,
        "estado": "ipadapter_only",
        "category": "custom",
        "trigger_word": new_entry["trigger_word"],
        "owner_user_id": owner_user_id,
        "owner_email": owner_email_norm,
    }


def obtener_poses_registro() -> Dict[str, Any]:
    """Carga el registro de poses (verticales y horizontales) con codificación utf-8-sig."""
    global _cached_poses_registry
    if _cached_poses_registry is not None:
        return _cached_poses_registry

    if POSES_REGISTRY_FILE.exists():
        try:
            with open(POSES_REGISTRY_FILE, "r", encoding="utf-8-sig") as f:
                _cached_poses_registry = json.load(f)
                return _cached_poses_registry
        except Exception as e:
            logger.warning(f"Error cargando mep_poses_registry.json: {e}")

    _cached_poses_registry = {"vertical": [], "horizontal": []}
    return _cached_poses_registry


def obtener_pose_por_id(pose_id: str) -> Optional[Dict[str, Any]]:
    """Busca una pose en vertical u horizontal por id o nombre de archivo."""
    if not pose_id:
        return None
    poses_reg = obtener_poses_registro()
    pose_clean = pose_id.strip()
    for cat in ("vertical", "horizontal"):
        for item in poses_reg.get(cat, []):
            if item.get("id") == pose_clean or item.get("file") == pose_clean or item.get("label") == pose_clean:
                return item
    return None


def obtener_imagenes_referencia_estilo(style_id: str) -> Tuple[str, str]:
    r"""
    Retorna las dos rutas relativas mep_styles/<style_id>/<archivo> para los nodos 20 y 48.
    Inspecciona primero C:\AI_Lab\MEP_LoRA_Lab\style_refs y usa el mapa estático como respaldo.
    """
    clave = (style_id or "anime_pastoral").replace("legendario_", "").replace("aleatorio_", "").strip()
    if clave == "humor_bruguera":
        clave = "mortadela_y_salchichon"
    # Para Tebeo Satírico Ibérico, priorizar siempre las láminas limpias satira_iberica_*.jpeg en ComfyUI/input
    if clave == "mortadela_y_salchichon":
        refs_si = STYLE_REFS_STATIC_MAP["mortadela_y_salchichon"]
        return refs_si[0], refs_si[1]

    carpeta_refs = STYLE_REFS_DIR / clave
    if carpeta_refs.exists() and carpeta_refs.is_dir():
        archivos = sorted([f.name for f in carpeta_refs.iterdir() if f.is_file()])
        if len(archivos) >= 2:
            return f"mep_styles/{clave}/{archivos[0]}", f"mep_styles/{clave}/{archivos[1]}"
        elif len(archivos) == 1:
            return f"mep_styles/{clave}/{archivos[0]}", f"mep_styles/{clave}/{archivos[0]}"

    carpeta_local = Path("uploads/style_refs") / clave
    if carpeta_local.exists() and carpeta_local.is_dir():
        archivos = sorted([f.name for f in carpeta_local.iterdir() if f.is_file()])
        if len(archivos) >= 2:
            return f"mep_styles/{clave}/{archivos[0]}", f"mep_styles/{clave}/{archivos[1]}"
        elif len(archivos) == 1:
            return f"mep_styles/{clave}/{archivos[0]}", f"mep_styles/{clave}/{archivos[0]}"

    if clave in STYLE_REFS_STATIC_MAP:
        refs_est = STYLE_REFS_STATIC_MAP[clave]
        img1 = refs_est[0]
        img2 = refs_est[1] if len(refs_est) >= 2 else refs_est[0]
        return f"mep_styles/{clave}/{img1}", f"mep_styles/{clave}/{img2}"

    # Fallback genérico a anime_pastoral
    return "mep_styles/anime_pastoral/ghibli1.webp", "mep_styles/anime_pastoral/ghibli5.webp"


def obtener_imagenes_loadimage_comfyui(timeout: float = 2.0, force_refresh: bool = False) -> List[str]:
    """
    Consulta dinámicamente la lista real de imágenes aceptadas por ComfyUI en LoadImage
    (GET /object_info/LoadImage -> LoadImage.input.required.image[0]).
    Mantiene caché breve en memoria (60s) y se recarga si falla o se fuerza.
    """
    global _cached_loadimage_list, _cached_loadimage_ts
    ahora = time.time()
    if (
        not force_refresh
        and _cached_loadimage_list
        and (ahora - _cached_loadimage_ts) < LOADIMAGE_CACHE_TTL_SEC
    ):
        return list(_cached_loadimage_list)

    base_url = get_comfyui_base_url()
    try:
        with httpx.Client(timeout=timeout) as client:
            resp = client.get(f"{base_url}/object_info/LoadImage")
            if resp.status_code == 200:
                data = resp.json()
                imgs = (
                    data.get("LoadImage", {})
                    .get("input", {})
                    .get("required", {})
                    .get("image", [])
                )
                if imgs and isinstance(imgs[0], list):
                    _cached_loadimage_list = [str(x) for x in imgs[0] if x]
                    _cached_loadimage_ts = ahora
                    return list(_cached_loadimage_list)
    except Exception:
        pass
    return list(_cached_loadimage_list) if _cached_loadimage_list else []


def _extraer_prefijo_stem(filename: str) -> str:
    """Extrae el prefijo base de un nombre de archivo eliminando sufijos numéricos finales."""
    import re
    stem = Path(filename).stem.lower()
    pref = re.sub(r"[\s_-]*\d+$", "", stem).strip(" _-")
    return pref if len(pref) >= 4 else stem


def _buscar_en_disponibles_para_estilo(
    target_path: str,
    disponibles: List[str],
    clave_estilo: Optional[str] = None,
    excluir: Optional[set] = None,
) -> Optional[str]:
    """
    Busca una coincidencia estrictamente contenida en `disponibles` devolviendo
    la cadena EXACTA que ComfyUI espera (respetando `/` o `\\`).
    """
    if not disponibles:
        return None
    excluir = excluir or set()
    target_norm = (target_path or "").replace("\\", "/").strip().lower()
    filename_lower = Path(target_norm).name if target_norm else ""

    # Derivar clave de estilo si viene embebida en mep_styles/<clave>/...
    clave = (clave_estilo or "").replace("legendario_", "").replace("aleatorio_", "").strip().lower()
    if not clave and target_norm.startswith("mep_styles/"):
        partes = target_norm.split("/")
        if len(partes) >= 2:
            clave = partes[1]

    # 1. Coincidencia exacta ignorando '/' vs '\'
    for d in disponibles:
        if d in excluir:
            continue
        if d.replace("\\", "/").strip().lower() == target_norm:
            return d

    # 2. Coincidencia exacta por nombre de archivo
    if filename_lower:
        for d in disponibles:
            if d in excluir:
                continue
            d_norm = d.replace("\\", "/").strip().lower()
            if Path(d_norm).name == filename_lower:
                return d

    # 3. Cualquier archivo dentro de mep_styles/<clave>/ (normalizando / y \)
    if clave:
        prefijo_sub = f"mep_styles/{clave}/"
        for d in disponibles:
            if d in excluir:
                continue
            if d.replace("\\", "/").strip().lower().startswith(prefijo_sub):
                return d

    # 4. Coincidencia por prefijo de stem para archivos planos en ComfyUI input/ (ej. conan-la-leyenda-d6ed23_0031 -> _0007)
    if filename_lower:
        stem_pref = _extraer_prefijo_stem(filename_lower)
        if stem_pref and len(stem_pref) >= 4:
            for d in disponibles:
                if d in excluir:
                    continue
                d_name = Path(d.replace("\\", "/")).name.lower()
                if d_name.startswith(stem_pref):
                    return d

    return None


def resolver_ruta_imagen_comfyui(
    target_path: str,
    disponibles: Optional[List[str]] = None,
    style_id: Optional[str] = None,
) -> str:
    """
    Resuelve la ruta para el nodo LoadImage de ComfyUI adaptándose dinámicamente:
    - Normaliza comparaciones ignorando `/` vs `\\`.
    - Si la lista de ComfyUI está disponible, NUNCA devuelve una ruta fuera de ella.
    - Si style_id != 'raices_de_ceniza', JAMÁS cae en archivos residuales de raices_de_ceniza.
    """
    if not target_path:
        return target_path
    target_clean = target_path.replace("\\", "/")

    if disponibles is None:
        disponibles = obtener_imagenes_loadimage_comfyui()

    if not disponibles:
        return target_clean

    clave_estilo = (style_id or "").replace("legendario_", "").replace("aleatorio_", "").strip().lower()
    permitir_raices = (clave_estilo == "raices_de_ceniza") or _es_residuo_raices_de_ceniza(target_clean)
    pool_seguro = disponibles if permitir_raices else [d for d in disponibles if not _es_residuo_raices_de_ceniza(d)]
    if not pool_seguro:
        pool_seguro = disponibles

    match = _buscar_en_disponibles_para_estilo(target_clean, pool_seguro, clave_estilo=style_id)
    if match is not None:
        return match

    # Último respaldo blindado: garantizar que siempre pertenezca a la lista aceptada (sin residuos de raices_de_ceniza)
    return pool_seguro[0]


def resolver_pose_comfyui_estricta(
    pose_comfy_path: Optional[str],
    disponibles: Optional[List[str]] = None,
) -> Optional[str]:
    """
    Resuelve estrictamente una imagen de pose para el nodo 56 (ControlNet OpenPose/Depth).
    A diferencia de `resolver_ruta_imagen_comfyui`, JAMÁS hace fallback a `disponibles[0]`
    ni a archivos de otros proyectos en ComfyUI/input/.
    - Si `disponibles` está vacío (entorno offline/tests sin ComfyUI activo), devuelve la ruta normalizada.
    - Si `disponibles` está poblado y la pose exacta no existe, devuelve None para desactivar ControlNet.
    """
    if not pose_comfy_path or not isinstance(pose_comfy_path, str):
        return None
    target_clean = pose_comfy_path.replace("\\", "/").strip()
    if not target_clean or _es_residuo_raices_de_ceniza(target_clean):
        return None

    if disponibles is None:
        disponibles = obtener_imagenes_loadimage_comfyui()

    if not disponibles:
        return target_clean

    target_norm = target_clean.lower()
    filename_lower = Path(target_norm).name

    # 1. Coincidencia exacta de ruta normalizando separadores Windows ('\' vs '/')
    for d in disponibles:
        if _es_residuo_raices_de_ceniza(d):
            continue
        d_norm = str(d).replace("\\", "/").strip().lower()
        if d_norm == target_norm:
            return d

    # 2. Coincidencia exacta por nombre de archivo (ej. mep_poses/pose_h14.jpg o mep_poses\pose_h14.jpg)
    if filename_lower:
        for d in disponibles:
            if _es_residuo_raices_de_ceniza(d):
                continue
            d_norm = str(d).replace("\\", "/").strip().lower()
            if Path(d_norm).name == filename_lower:
                return d

    # Nunca caer a disponibles[0] en ControlNet (evita fugas de Depth de otros proyectos)
    logger.warning(
        f"⚠️ [ComfyUI] Pose '{target_clean}' no encontrada en ComfyUI/input/; se desactivará ControlNet."
    )
    return None


def resolver_retrato_comfyui(
    face_comfy_path: Optional[str],
    disponibles: Optional[List[str]] = None,
) -> Optional[str]:
    """
    Resuelve la ruta de un retrato facial (`mep_chars/...`) para nodos `LoadImage` de `plus-face`
    (Niveles 2A y 2B), separado de las poses ControlNet para evitar falsos avisos de ControlNet.
    - Normaliza separadores Windows (`/` vs `\\`) y mayúsculas/minúsculas en ambos lados, devolviendo
      la cadena exacta tal como aparece en `/object_info/LoadImage` si está listada.
    - Si ComfyUI en Windows no lista subcarpetas (`mep_chars/...`) en `/object_info/LoadImage`
      (porque `LoadImage.INPUT_TYPES` solo inspecciona la raíz `input/` o la caché no se actualizó),
      devuelve la ruta confirmada por `/upload/image` (`mep_chars/<archivo>`) que `LoadImage.VALIDATE_INPUTS`
      acepta nativamente mediante `folder_paths.exists_annotated_filepath`.
    """
    if not face_comfy_path or not isinstance(face_comfy_path, str):
        return None
    target_clean = face_comfy_path.replace("\\", "/").strip()
    if not target_clean or _es_residuo_raices_de_ceniza(target_clean):
        return None

    if disponibles is None:
        disponibles = obtener_imagenes_loadimage_comfyui()

    if not disponibles:
        return target_clean

    target_norm = target_clean.lower()
    filename_lower = Path(target_norm).name

    # 1. Coincidencia exacta de ruta normalizando '/' vs '\'
    for d in disponibles:
        if _es_residuo_raices_de_ceniza(d):
            continue
        d_norm = str(d).replace("\\", "/").strip().lower()
        if d_norm == target_norm:
            return d

    # 2. Coincidencia por nombre de archivo exacto (evita fallos cuando /object_info devuelve solo el filename o subcarpeta con '\')
    if filename_lower:
        for d in disponibles:
            if _es_residuo_raices_de_ceniza(d):
                continue
            d_norm = str(d).replace("\\", "/").strip().lower()
            if Path(d_norm).name == filename_lower:
                return d

    # 3. Retrato subido en subcarpeta mep_chars/ (LoadImage.INPUT_TYPES en Windows solo lista archivos de raíz)
    if target_norm.startswith("mep_chars/"):
        logger.info(
            f"🖼️ [ComfyUI] Retrato facial '{target_clean}' no figura en el listado raíz de /object_info/LoadImage; "
            f"se conserva ruta de subcarpeta devuelta por /upload/image."
        )
        return target_clean

    logger.warning(
        f"⚠️ [ComfyUI] Retrato facial '{target_clean}' no encontrado en ComfyUI/input/; se omite plus-face para esta referencia."
    )
    return None


def resolver_par_referencias_estilo_comfyui(
    style_id: str,
    disponibles: Optional[List[str]] = None,
) -> Tuple[str, str]:
    """
    Resuelve el par de referencias de estilo (nodos 20 y 48) validándolas contra
    `/object_info/LoadImage`. Si el estilo solo tiene 1 imagen válida en ComfyUI,
    reutiliza esa misma imagen en ambos nodos para evitar HTTP 400.
    Si style_id != 'raices_de_ceniza', excluye estrictamente cualquier asset de raices_de_ceniza.
    """
    clave = (style_id or "anime_pastoral").replace("legendario_", "").replace("aleatorio_", "").strip()
    raw1, raw2 = obtener_imagenes_referencia_estilo(clave)

    if disponibles is None:
        disponibles = obtener_imagenes_loadimage_comfyui()

    if not disponibles:
        return raw1, raw2

    pool_disponibles = (
        disponibles
        if clave.lower() == "raices_de_ceniza"
        else [d for d in disponibles if not _es_residuo_raices_de_ceniza(d)]
    )
    if not pool_disponibles:
        pool_disponibles = disponibles

    res1 = _buscar_en_disponibles_para_estilo(raw1, pool_disponibles, clave_estilo=clave)
    res2 = _buscar_en_disponibles_para_estilo(
        raw2,
        pool_disponibles,
        clave_estilo=clave,
        excluir={res1} if res1 else None,
    )

    # Si res2 no coincidió con otra imagen pero existe coincidencia directa igual a res1, o solo hay 1 imagen válida del estilo
    if res1 and not res2:
        # Buscar otra imagen de la carpeta mep_styles/<clave>/ si existe
        prefijo_sub = f"mep_styles/{clave.lower()}/"
        alternativa = next(
            (d for d in pool_disponibles if d != res1 and d.replace("\\", "/").strip().lower().startswith(prefijo_sub)),
            None,
        )
        res2 = alternativa or res1
    elif res2 and not res1:
        res1 = res2
    elif not res1 and not res2:
        # Buscar cualquier imagen de mep_styles/<clave>/ o fallback seguro en la lista real de ComfyUI
        prefijo_sub = f"mep_styles/{clave.lower()}/"
        del_estilo = [d for d in pool_disponibles if d.replace("\\", "/").strip().lower().startswith(prefijo_sub)]
        if len(del_estilo) >= 2:
            res1, res2 = del_estilo[0], del_estilo[1]
        elif len(del_estilo) == 1:
            res1, res2 = del_estilo[0], del_estilo[0]
        else:
            res1, res2 = pool_disponibles[0], pool_disponibles[0]

    return res1, res2


# ─── GESTIÓN DE WORKFLOWS JSON API ───────────────────────────────────────────

def cargar_workflow_template(tipo: str) -> Dict[str, Any]:
    r"""
    Carga el grafo de workflow API limpio correspondiente ('base', 'facedetailer', 'controlnet', 'character').
    Primero busca en C:\AI_Lab\MEP_LoRA_Lab\workflows\, y luego en el respaldo frontend.
    """
    tipo_norm = tipo.lower().strip()
    if tipo_norm not in ("base", "facedetailer", "controlnet", "character"):
        tipo_norm = "base"

    nombre_archivo = f"mep_inference_{tipo_norm}_api.json"

    if nombre_archivo in _cached_workflow_templates:
        return copy.deepcopy(_cached_workflow_templates[nombre_archivo])

    rutas = [
        WORKFLOWS_DIR_BACKUP / nombre_archivo,
        WORKFLOWS_DIR_PRIMARY / nombre_archivo,
    ]

    for ruta in rutas:
        if ruta.exists():
            try:
                with open(ruta, "r", encoding="utf-8-sig") as f:
                    wf = json.load(f)
                    _cached_workflow_templates[nombre_archivo] = wf
                    return copy.deepcopy(wf)
            except Exception as e:
                logger.warning(f"Error cargando workflow {ruta}: {e}")

    raise RuntimeError(f"No se pudo cargar el workflow requerido: {nombre_archivo}")


def resolver_dimensiones(size_or_ratio: str = "1024x1024") -> Tuple[int, int]:
    """
    Convierte un aspect ratio ('3:4', '1:1', '16:9', etc.) o 'WxH'
    en dimensiones compatibles con SDXL / ComfyUI (múltiplos de 8).
    """
    valor = (size_or_ratio or "1024x1024").strip()
    if valor in ASPECT_RATIO_MAP:
        return ASPECT_RATIO_MAP[valor]

    if "x" in valor.lower():
        try:
            parts = valor.lower().split("x")
            w, h = int(parts[0]), int(parts[1])
            if (w, h) in ((768, 1024), (768, 1152)):
                return (832, 1216)
            if (w, h) == (576, 1024):
                return (768, 1344)
            w = max(512, min(1536, (w // 8) * 8))
            h = max(512, min(1536, (h // 8) * 8))
            return (w, h)
        except Exception:
            pass

    return (1024, 1024)


def verificar_comfyui_disponible(timeout: float = 2.0) -> bool:
    """Verifica conexión rápida con GET http://127.0.0.1:8188/system_stats."""
    base_url = get_comfyui_base_url()
    try:
        with httpx.Client(timeout=timeout) as client:
            resp = client.get(f"{base_url}/system_stats")
            return resp.status_code == 200
    except Exception:
        return False


def obtener_checkpoints_comfyui(timeout: float = 3.0) -> List[str]:
    """Consulta los checkpoints instalados en ComfyUI vía /object_info/CheckpointLoaderSimple."""
    base_url = get_comfyui_base_url()
    try:
        with httpx.Client(timeout=timeout) as client:
            resp = client.get(f"{base_url}/object_info/CheckpointLoaderSimple")
            if resp.status_code == 200:
                data = resp.json()
                ckpt_info = (
                    data.get("CheckpointLoaderSimple", {})
                    .get("input", {})
                    .get("required", {})
                    .get("ckpt_name", [])
                )
                if ckpt_info and isinstance(ckpt_info[0], list):
                    return [str(c) for c in ckpt_info[0] if c]
    except Exception as e:
        logger.debug(f"No se pudo consultar checkpoints de ComfyUI: {e}")
    return []


def seleccionar_checkpoint_activo(
    checkpoint_preferido: Optional[str] = None,
    estilo_id: Optional[str] = None,
    sin_lora_propio: bool = True,
) -> str:
    """
    Selecciona el mejor checkpoint para la inferencia dividiendo estilos sin LoRA en dos grupos reales:
    - Grupo Anime / Manga / Kodomo -> animagineXL40_v4Opt.safetensors (fallback albedobaseXL_v31Large.safetensors)
    - Grupo Cómic Europeo / Americano / Caricatura Occidental -> albedobaseXL_v31Large.safetensors
      (nunca animagineXL40 ni juggernautXL).
    """
    preferido = checkpoint_preferido or os.getenv("COMFYUI_CHECKPOINT", COMFYUI_DEFAULT_CHECKPOINT)
    disponibles = obtener_checkpoints_comfyui()

    clave_estilo = (estilo_id or "").replace("legendario_", "").replace("aleatorio_", "").strip().lower()

    if sin_lora_propio and clave_estilo in ESTILOS_GRUPO_ANIME:
        if disponibles:
            for kw in CHECKPOINTS_ANIME_PRIORIDAD:
                for ckpt in disponibles:
                    low = ckpt.lower()
                    if kw in low and "juggernaut" not in low:
                        return ckpt
            for ckpt in disponibles:
                if "juggernaut" not in ckpt.lower():
                    return ckpt
            return disponibles[0]
        return "animagineXL40_v4Opt.safetensors"

    if sin_lora_propio and clave_estilo in ESTILOS_GRUPO_COMIC_OCCIDENTAL:
        if disponibles:
            for kw in CHECKPOINTS_OCCIDENTAL_PRIORIDAD:
                for ckpt in disponibles:
                    low = ckpt.lower()
                    if kw in low and "animagine" not in low and "juggernaut" not in low:
                        return ckpt
            for ckpt in disponibles:
                low = ckpt.lower()
                if "animagine" not in low and "juggernaut" not in low:
                    return ckpt
            return disponibles[0]
        return "albedobaseXL_v31Large.safetensors"

    if not disponibles:
        return preferido

    if preferido in disponibles:
        return preferido

    for ckpt in disponibles:
        low = ckpt.lower()
        if any(k in low for k in ("animagine", "anime", "manga", "comic")):
            return ckpt

    return disponibles[0]


# ─── SUBIDA DE IMAGEN DE PERSONAJE A COMFYUI ─────────────────────────────────

def subir_imagen_personaje_comfyui(local_image_path: str, timeout: float = 15.0) -> Optional[str]:
    """
    Sube el archivo local del avatar_url (uploads/personajes/...) a ComfyUI
    vía POST /upload/image con subfolder: 'mep_chars' y overwrite: 'true'.
    Retorna la ruta interna de ComfyUI: 'mep_chars/<filename>'.
    """
    if not local_image_path:
        return None

    # Normalizar ruta a archivo local
    limpia = local_image_path.lstrip("/").replace("/", os.sep)
    path_obj = Path(limpia)
    if not path_obj.exists():
        path_obj = Path("backend") / limpia
        if not path_obj.exists():
            logger.warning(f"Avatar de personaje no encontrado en disco: {local_image_path}")
            return None

    base_url = get_comfyui_base_url()
    try:
        with open(path_obj, "rb") as f:
            file_bytes = f.read()

        filename = path_obj.name
        files = {"image": (filename, file_bytes, "image/png")}
        data = {"subfolder": "mep_chars", "overwrite": "true"}

        with httpx.Client(timeout=timeout) as client:
            resp = client.post(f"{base_url}/upload/image", files=files, data=data)
            if resp.status_code == 200:
                ret_name = resp.json().get("name") or filename
                sub = resp.json().get("subfolder") or "mep_chars"
                comfy_path = f"{sub}/{ret_name}".replace("\\", "/")
                logger.info(f"👤 [ComfyUI] Avatar subido con éxito: {comfy_path}")
                return comfy_path
            else:
                logger.warning(f"Error subiendo avatar a ComfyUI ({resp.status_code}): {resp.text[:200]}")
    except Exception as e:
        logger.warning(f"Error comunicando con ComfyUI /upload/image: {e}")

    return None


def _resolver_archivo_retrato_uploads(avatar_url: Optional[str]) -> Optional[Path]:
    """
    Resuelve un `avatar_url` real en disco bajo `uploads/`, ignorando avatares genéricos,
    URLs externas, data URIs o emojis.
    """
    if not avatar_url or not isinstance(avatar_url, str):
        return None
    raw = avatar_url.strip().split("?", 1)[0].split("#", 1)[0].replace("\\", "/")
    if not raw or raw.startswith(("http://", "https://", "data:")):
        return None
    low = raw.lower()
    if "uploads/" not in low:
        return None
    if any(tok in low for tok in ("/assets/", "default", "placeholder", "emoji")):
        return None

    rel = raw.lstrip("/")
    for cand in (
        Path(rel),
        Path("backend") / rel,
        Path(__file__).resolve().parent.parent / rel,
    ):
        try:
            if cand.exists() and cand.is_file():
                return cand
        except Exception:
            continue
    return None


def subir_retrato_personaje_comfyui(
    avatar_url: Optional[str],
    personaje_id: int,
    timeout: float = 15.0,
) -> Optional[str]:
    """
    Resuelve el archivo oficial del retrato del personaje desde `uploads/` (ignorando
    avatares genéricos o emojis) y lo sube a ComfyUI `/upload/image` bajo
    `mep_chars/char_{personaje_id}_{hash}.png`, devolviendo la ruta exacta lista para `LoadImage`.
    """
    global _cached_loadimage_ts
    path_obj = _resolver_archivo_retrato_uploads(avatar_url)
    if not path_obj:
        return None

    try:
        with open(path_obj, "rb") as f:
            file_bytes = f.read()
    except Exception as e:
        logger.warning(f"No se pudo leer el retrato del personaje {personaje_id}: {e}")
        return None

    if not file_bytes:
        return None

    short_hash = hashlib.sha1(file_bytes).hexdigest()[:8]
    ext = path_obj.suffix.lower() if path_obj.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp") else ".png"
    target_name = f"char_{int(personaje_id)}_{short_hash}{ext}"
    target_comfy = f"mep_chars/{target_name}"

    disponibles = obtener_imagenes_loadimage_comfyui()
    if disponibles:
        target_low = target_comfy.replace("\\", "/").strip().lower()
        name_low = target_name.lower()
        for d in disponibles:
            d_norm = str(d).replace("\\", "/").strip().lower()
            if d_norm == target_low or Path(d_norm).name == name_low:
                return d

    mime = "image/jpeg" if ext in (".jpg", ".jpeg") else ("image/webp" if ext == ".webp" else "image/png")
    base_url = get_comfyui_base_url()
    try:
        files = {"image": (target_name, file_bytes, mime)}
        data = {"subfolder": "mep_chars", "overwrite": "true"}
        with httpx.Client(timeout=timeout) as client:
            resp = client.post(f"{base_url}/upload/image", files=files, data=data)
            if resp.status_code == 200:
                payload_up = resp.json() or {}
                ret_name = str(payload_up.get("name") or target_name).strip()
                sub = str(payload_up.get("subfolder") or "mep_chars").strip().strip("/\\")
                _cached_loadimage_ts = 0.0
                comfy_path = f"{sub}/{ret_name}".replace("\\", "/") if sub else ret_name
                # Revalidar contra /object_info/LoadImage normalizando '/' vs '\' para adoptar el separador exacto de ComfyUI
                disponibles_post = obtener_imagenes_loadimage_comfyui(force_refresh=True)
                if disponibles_post:
                    match_post = resolver_retrato_comfyui(comfy_path, disponibles=disponibles_post)
                    if match_post:
                        comfy_path = match_post
                logger.info(f"🔒 [ComfyUI] Retrato facial subido: {comfy_path}")
                return comfy_path
            logger.warning(f"Error subiendo retrato facial ({resp.status_code}): {resp.text[:200]}")
    except Exception as e:
        logger.warning(f"Error comunicando con ComfyUI /upload/image (retrato facial): {e}")

    return None


def sincronizar_retrato_personaje_comfyui(
    avatar_url: Optional[str],
    personaje_id: int,
    timeout: float = 2.5,
) -> Optional[str]:
    """
    Sincroniza el retrato oficial de un personaje (generado o subido desde PC) con ComfyUI:
    1. Si existe la carpeta local `ComfyUI/input/mep_chars`, copia el archivo con nombre
       determinista `char_{personaje_id}_{sha1[:8]}.png` para disponibilidad inmediata.
    2. Intenta subirlo también vía HTTP `POST /upload/image` (`subfolder=mep_chars`) si ComfyUI
       está activo, devolviendo la ruta interna `mep_chars/<archivo>`.
    Nunca lanza excepción para no bloquear el flujo si ComfyUI está apagado.
    """
    path_obj = _resolver_archivo_retrato_uploads(avatar_url)
    if not path_obj:
        return None

    comfy_ref: Optional[str] = None
    try:
        file_bytes = path_obj.read_bytes()
        if not file_bytes:
            return None
        short_hash = hashlib.sha1(file_bytes).hexdigest()[:8]
        ext = path_obj.suffix.lower() if path_obj.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp") else ".png"
        target_name = f"char_{int(personaje_id)}_{short_hash}{ext}"

        env_input_dir = os.getenv("COMFYUI_INPUT_DIR", "").strip()
        en_test = bool(os.getenv("PYTEST_CURRENT_TEST"))
        comfy_input_root = (
            Path(env_input_dir)
            if env_input_dir
            else (None if en_test else Path(r"C:\Users\titou\StabilityMatrix\Data\Packages\ComfyUI\input"))
        )
        if comfy_input_root and comfy_input_root.exists() and comfy_input_root.is_dir():
            mep_chars_dir = comfy_input_root / "mep_chars"
            mep_chars_dir.mkdir(parents=True, exist_ok=True)
            destino = mep_chars_dir / target_name
            destino.write_bytes(file_bytes)
            comfy_ref = f"mep_chars/{target_name}"
            logger.info(f"👤 [ComfyUI] Retrato sincronizado en carpeta local: {destino}")
    except Exception as e_disk:
        logger.warning(f"No se pudo copiar retrato a carpeta local ComfyUI/input/mep_chars: {e_disk}")

    try:
        subido_http = subir_retrato_personaje_comfyui(
            avatar_url=avatar_url,
            personaje_id=personaje_id,
            timeout=timeout,
        )
        if subido_http:
            comfy_ref = subido_http
    except Exception as e_http:
        logger.warning(f"ComfyUI no disponible al sincronizar retrato HTTP: {e_http}")

    return comfy_ref


def obtener_clip_vision_vit_h_comfyui(timeout: float = 2.0) -> str:
    """
    Consulta `/object_info/CLIPVisionLoader` para devolver el modelo CLIP Vision ViT-H
    instalado (reutilizado por `ip-adapter-plus-face_sdxl_vit-h.safetensors`).
    """
    default_vit_h = "CLIP-ViT-H-14-laion2B-s32B-b79K.safetensors"
    base_url = get_comfyui_base_url()
    try:
        with httpx.Client(timeout=timeout) as client:
            resp = client.get(f"{base_url}/object_info/CLIPVisionLoader")
            if resp.status_code == 200:
                data = resp.json()
                clips = (
                    data.get("CLIPVisionLoader", {})
                    .get("input", {})
                    .get("required", {})
                    .get("clip_name", [])
                )
                if clips and isinstance(clips[0], list):
                    for c in clips[0]:
                        low = str(c).lower()
                        if "vit-h" in low or "h-14" in low or "vit_h" in low:
                            return str(c)
                    if clips[0]:
                        return str(clips[0][0])
    except Exception:
        pass
    return default_vit_h


def _calcular_peso_face_por_encuadre(encuadre: Optional[str]) -> float:
    """
    Calcula el peso equilibrado de `ip-adapter-plus-face_sdxl_vit-h` según encuadre (1 personaje):
    - PP / PPP / PM / PMC -> 0.56 (fidelidad facial sin sobrecargar)
    - PE / PA (cuerpo entero / plano americano) -> 0.46 (mantiene proporciones sin agrandar cabeza)
    """
    enc = (encuadre or "").strip().lower()
    if any(k in enc for k in ("plano entero", "(pe)", "full body", "full shot", "plano americano", "(pa)", "3/4")):
        return 0.46
    if any(
        k in enc
        for k in (
            "primer plano", "(pp)", "primerísimo", "primerisimo", "(ppp)",
            "close-up", "closeup", "plano medio", "(pm)", "(pmc)", "medium",
        )
    ):
        return 0.56
    return 0.46


def _calcular_peso_face_regional_por_encuadre(encuadre: Optional[str]) -> float:
    """
    Calcula el peso equilibrado de `ip-adapter-plus-face_sdxl_vit-h` en modo regional (2 personajes):
    - PE / PA (cuerpo entero / plano americano) -> 0.42
    - PP / PPP / PM / PMC -> 0.48
    """
    enc = (encuadre or "").strip().lower()
    if any(k in enc for k in ("plano entero", "(pe)", "full body", "full shot", "plano americano", "(pa)", "3/4")):
        return 0.42
    return 0.48


def _calcular_cfg_cohesivo(style_info: Dict[str, Any], es_animagine: bool = False) -> float:
    """
    Garantiza que Retratos de Personajes, Portada y Viñetas del mismo proyecto usen
    exactamente el mismo rango cohesivo de `cfg` (5.5–6.0) tanto en KSampler (nodo 12)
    como en FaceDetailer (nodo 49), evitando saltos de acabado entre las 3 vistas.
    """
    cfg_raw = float((style_info or {}).get("cfg", 5.5))
    return max(5.5, min(6.0, cfg_raw))


def subir_pose_comfyui(pose_comfy_path: str, timeout: float = 15.0) -> Optional[str]:
    """
    Asegura que el archivo de pose (ej. mep_poses/pose_v06.jpg) exista en ComfyUI input/mep_poses/
    subiéndolo desde frontend/public/assets/poses/ si aún no aparece en /object_info/LoadImage.
    Evita que LoadImage (nodo 56) caiga por error a otra imagen en input/.
    """
    global _cached_loadimage_ts
    if not pose_comfy_path:
        return None
    filename = Path(pose_comfy_path.replace("\\", "/")).name
    if not filename:
        return None

    disponibles = obtener_imagenes_loadimage_comfyui()
    if disponibles:
        ya_existe = _buscar_en_disponibles_para_estilo(pose_comfy_path, disponibles)
        if ya_existe and Path(ya_existe.replace("\\", "/")).name.lower() == filename.lower():
            return ya_existe

    poses_dir = Path(__file__).resolve().parent.parent.parent / "frontend" / "public" / "assets" / "poses"
    pose_file = poses_dir / filename
    if not pose_file.exists():
        return pose_comfy_path

    base_url = get_comfyui_base_url()
    try:
        with open(pose_file, "rb") as f:
            file_bytes = f.read()
        mime = "image/jpeg" if pose_file.suffix.lower() in (".jpg", ".jpeg") else "image/png"
        files = {"image": (filename, file_bytes, mime)}
        data = {"subfolder": "mep_poses", "overwrite": "true"}
        with httpx.Client(timeout=timeout) as client:
            resp = client.post(f"{base_url}/upload/image", files=files, data=data)
            if resp.status_code == 200:
                ret_name = resp.json().get("name") or filename
                sub = resp.json().get("subfolder") or "mep_poses"
                _cached_loadimage_ts = 0.0
                comfy_path = f"{sub}/{ret_name}".replace("\\", "/")
                logger.info(f"🕺 [ComfyUI] Pose subida con éxito: {comfy_path}")
                return comfy_path
    except Exception as e:
        logger.debug(f"No se pudo subir pose {filename} a ComfyUI: {e}")
    return pose_comfy_path


def _es_escena_multi_personaje(prompt_positivo: str, num_personajes: Optional[int] = None) -> bool:
    """Detecta si una escena involucra a 2 o más personajes para atenuar IP-Adapter Face y evitar clonación."""
    if num_personajes is not None and num_personajes > 1:
        return True
    txt = (prompt_positivo or "").lower()
    if not txt:
        return False
    import re
    if "on the left" in txt and "on the right" in txt:
        return True
    if re.search(
        r"\b(crowd|people|couple|two|three|several|group of|soldiers|villagers|sailors|guards|passersby|men|women)\b",
        txt,
    ):
        return True
    sujetos = re.findall(
        r"\b(woman|girl|man|boy|soldier|fisherman|child|elder|merchant|guard|captain|pirate|knight|lady)\b",
        txt,
    )
    if len(set(sujetos)) >= 2:
        return True
    if len(sujetos) >= 1 and re.search(
        r"\b(behind|beside|next to|talking to|with a|with another|alongside)\b",
        txt,
    ):
        return True
    return False


# ─── INYECCIÓN DINÁMICA DE PARÁMETROS EN LOS 4 WORKFLOWS API ──────────────────

def _verificar_lora_en_disco(lora_name: Optional[str], estilo_id: Optional[str] = None) -> bool:
    """
    Comprueba defensivamente si el archivo `.safetensors` de un LoRA propio existe en disco
    (carpeta de ComfyUI o MEP_LAB_DIR). Mantiene la protección de producción que evita
    activar strength_model > 0 cuando el LoRA aún no está disponible localmente.
    """
    if not lora_name:
        return False
    posibles_rutas = [
        Path(r"C:\Users\titou\StabilityMatrix\Data\Packages\ComfyUI\models\loras") / lora_name,
        Path(MEP_LAB_DIR) / "loras" / lora_name,
    ]
    try:
        if any(p.exists() for p in posibles_rutas):
            return True
    except Exception:
        pass
    if "raices_de_ceniza" in lora_name or "raices_de_ceniza" in (estilo_id or ""):
        try:
            out_save = Path(MEP_LAB_DIR) / "outputs_lora" / "raices_de_ceniza" / "save"
            if out_save.exists() and any(out_save.glob("*.safetensors")):
                return True
        except Exception:
            pass
    return False


def construir_workflow_dinamico(
    tipo_workflow: str,
    prompt_positivo: str,
    prompt_negativo: Optional[str] = None,
    estilo_id: Optional[str] = None,
    ancho: int = 1024,
    alto: int = 1024,
    seed: Optional[int] = None,
    character_comfy_path: Optional[str] = None,
    pose_comfy_path: Optional[str] = None,
    controlnet_mode: str = "openpose",
    num_personajes: Optional[int] = None,
    lora_strength_override: Optional[float] = None,
    pose_path: Optional[str] = None,
    face_ref_path: Optional[str] = None,
    face_refs_regional: Optional[List[str]] = None,
    regional_prompts: Optional[List[str]] = None,
    encuadre: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Inyecta los parámetros dinámicos según el contrato estricto de IDs de nodos:
    - Nodo 15: ckpt_name (del estilo; no forzar animagine si pide albedobase o juggernaut)
    - Nodo 17: lora_name, strength_model, strength_clip
    - Nodos 10/11: CLIPTextEncode positivo (con trigger word) y negativo
    - Nodo 13: EmptyLatentImage (width, height)
    - Nodo 12: KSampler (seed, cfg, steps)
    - Nodo 35: PerturbedAttentionGuidance (scale)
    - Nodos 20 y 48: LoadImage (2 rutas de mep_styles/<style_id>/<img1,2>)
    - Nodo 39: IPAdapterStyleComposition (weight_style, start_at, end_at)
    - Nodo 49: FaceDetailer (seed, denoise, cfg)
    - ControlNet (nodos 56, 54, 55, 52 en controlnet y character)
    - Consistencia Personaje (nodos 58, 61 en character)
    - Salida: nodo 7 en base, 50 en facedetailer/controlnet/character
    """
    wf = cargar_workflow_template(tipo_workflow)
    seed_final = int(seed) if seed is not None else int(uuid.uuid4().int % 2147483647)

    # 1. Recuperar datos del estilo desde el registro
    clave_estilo_norm = (estilo_id or "anime_pastoral").replace("legendario_", "").replace("aleatorio_", "").strip()
    style_info = obtener_estilo_de_registro(clave_estilo_norm) or {}
    pose_target = pose_comfy_path or pose_path

    # Determinar si el estilo propio tiene LoRA disponible en disco
    lora_name = style_info.get("lora_filename") or style_info.get("lora_file")
    has_lora_file = _verificar_lora_en_disco(lora_name, estilo_id)

    es_propio = bool(style_info.get("is_private")) or style_info.get("category") in ("custom", "estilo_propio") or clave_estilo_norm == "raices_de_ceniza"
    sin_lora_disponible = (not lora_name) or (es_propio and not has_lora_file)

    # Checkpoint (evitar juggernautXL en estilos 2D/anime/kodomo/caricatura sin LoRA propio)
    ckpt_target = (
        style_info.get("inference_checkpoint")
        or style_info.get("base_checkpoint")
        or os.getenv("COMFYUI_CHECKPOINT", COMFYUI_DEFAULT_CHECKPOINT)
    )
    ckpt_activo = seleccionar_checkpoint_activo(
        checkpoint_preferido=ckpt_target,
        estilo_id=clave_estilo_norm,
        sin_lora_propio=not (es_propio and has_lora_file),
    )

    # Inyección Nodo 15 (CheckpointLoaderSimple)
    if "15" in wf and "inputs" in wf["15"]:
        wf["15"]["inputs"]["ckpt_name"] = ckpt_activo
    es_animagine = "animagine" in (ckpt_activo or "").lower()

    # Evitar activar un LoRA entrenado sobre AlbedoBase/Juggernaut cuando el checkpoint activo es Animagine
    # (cargarlo sin compatibilidad dejaba strength_model > 0 y apagaba weight_style=0.0 en todas las ejecuciones)
    base_ckpt_lora = (style_info.get("base_checkpoint") or "").lower()
    lora_incompatible_con_animagine = es_animagine and bool(base_ckpt_lora) and ("animagine" not in base_ckpt_lora)
    sin_lora_disponible = sin_lora_disponible or lora_incompatible_con_animagine

    # Detectar si ControlNet con pose estará activo en este workflow
    pose_res_estricta = resolver_pose_comfyui_estricta(pose_target) if pose_target else None
    controlnet_activo = ("52" in wf) and bool(pose_res_estricta)

    # Inyección Nodo 17 (LoraLoader)
    strength_model_efectivo = 0.0
    if "17" in wf and "inputs" in wf["17"]:
        if sin_lora_disponible:
            # Estilo sin archivo LoRA real en disco: fuerza 0.0 para inferencia limpia con style_tokens + IP-Adapter (weight_style=0.42)
            wf["17"]["inputs"]["strength_model"] = 0.0
            wf["17"]["inputs"]["strength_clip"] = 0.0
            wf["17"]["inputs"]["lora_name"] = "mep_anime_pastoral.safetensors"
            strength_model_efectivo = 0.0
        else:
            strength_model = (
                float(lora_strength_override)
                if lora_strength_override is not None
                else float(style_info.get("recommended_strength", 0.65))
            )
            # En portadas (facedetailer) y viñetas (character / controlnet), limitar LoRA a 0.65 (salvo override explícito)
            # para respetar iluminación nocturna, escenarios nuevos y ropa sin sobreajustar al dataset
            if lora_strength_override is None and tipo_workflow in ("character", "controlnet", "facedetailer"):
                strength_model = min(strength_model, 0.65)
            # Iceberg Parte 3: con ControlNet activo y LoRA propio/activo, tope suave 0.58 si no hay override mayor
            if controlnet_activo and strength_model > 0.0 and (
                lora_strength_override is None or float(lora_strength_override) <= 0.58
            ):
                strength_model = min(strength_model, 0.58)
            strength_clip = float(style_info.get("strength_clip", 0.45))
            wf["17"]["inputs"]["lora_name"] = lora_name or "mep_anime_pastoral.safetensors"
            wf["17"]["inputs"]["strength_model"] = strength_model
            wf["17"]["inputs"]["strength_clip"] = strength_clip
            strength_model_efectivo = strength_model

    # Inyección Nodo 10 (CLIPTextEncode Positivo) — sin triggers fantasma para estilos sin LoRA real
    if "10" in wf and "inputs" in wf["10"]:
        import re as _re_node10
        from data.style_bibles import es_trigger_fantasma_estilo
        clave_est_n10 = (estilo_id or "anime_pastoral").replace("legendario_", "").replace("aleatorio_", "").strip()
        tiene_lora_real = estilo_tiene_lora_real(clave_est_n10)
        pos_limpio = (prompt_positivo or "").strip()

        if not tiene_lora_real:
            # Eliminar cualquier trigger fantasma 'mep_<estilo>_style' que pudiera venir en prompt_positivo
            seg_pos = [
                s.strip()
                for s in pos_limpio.split(",")
                if s.strip() and not es_trigger_fantasma_estilo(s.strip(), clave_est_n10)
            ]
            pos_limpio = ", ".join(seg_pos).strip(" ,")
            prefijo_real = obtener_prefijo_estilo_sdxl(clave_est_n10)
            if prefijo_real:
                primer_tok = prefijo_real.split(",")[0].strip().lower()
                if primer_tok and primer_tok not in pos_limpio.lower():
                    pos_limpio = f"{prefijo_real}, {pos_limpio}" if pos_limpio else prefijo_real
            full_pos = pos_limpio
        else:
            trigger = (style_info.get("trigger_word") or "").strip()
            pos_prefix = (style_info.get("positive_prefix") or "").strip()
            prefijos = []
            if trigger and strength_model_efectivo > 0.0 and trigger.lower() not in pos_limpio.lower():
                prefijos.append(trigger)
            if pos_prefix and pos_prefix.lower() not in pos_limpio.lower():
                if trigger and trigger.lower() in pos_prefix.lower():
                    prefijos = [pos_prefix]
                else:
                    prefijos.append(pos_prefix)
            full_pos = f"{', '.join(prefijos)}, {pos_limpio}" if prefijos else pos_limpio
        # Receta nativa Animagine XL 4.0: inyectar tags de calidad al inicio del positivo
        if es_animagine:
            low_fp = full_pos.lower()
            if "high score" not in low_fp and "masterpiece" not in low_fp:
                full_pos = f"{ANIMAGINE_QUALITY_PREFIX}, {full_pos}" if full_pos else ANIMAGINE_QUALITY_PREFIX
        wf["10"]["inputs"]["text"] = full_pos

    # Inyección Nodo 11 (CLIPTextEncode Negativo)
    if "11" in wf and "inputs" in wf["11"]:
        from data.style_bibles import get_style_negative_tokens
        neg_estilo = (style_info.get("negative_prompt") or "").strip()
        neg_biblia = get_style_negative_tokens(estilo_id)
        neg_extra = (prompt_negativo or "").strip()
        bloques_neg = [
            b
            for b in [
                ANIMAGINE_NEGATIVE_TAGS if es_animagine else "",
                neg_estilo,
                neg_biblia,
                neg_extra,
                DEFAULT_NEGATIVE_PROMPT,
            ]
            if b
        ]
        vistos = set()
        etiquetas_neg = []
        for bloque in bloques_neg:
            for tag in [t.strip() for t in bloque.split(",") if t.strip()]:
                low = tag.lower()
                if low not in vistos:
                    vistos.add(low)
                    etiquetas_neg.append(tag)
        wf["11"]["inputs"]["text"] = ", ".join(etiquetas_neg)

    # Inyección Nodo 13 (EmptyLatentImage)
    if "13" in wf and "inputs" in wf["13"]:
        wf["13"]["inputs"]["width"] = ancho
        wf["13"]["inputs"]["height"] = alto

    # Inyección Nodo 12 (KSampler) — mismo rango cohesivo de CFG para Retratos, Portada y Viñetas
    cfg_cohesivo = _calcular_cfg_cohesivo(style_info, es_animagine=es_animagine)
    if "12" in wf and "inputs" in wf["12"]:
        steps_val = int(style_info.get("steps", 28))
        wf["12"]["inputs"]["seed"] = seed_final
        wf["12"]["inputs"]["cfg"] = cfg_cohesivo
        wf["12"]["inputs"]["steps"] = steps_val

    # Inyección Nodo 35 (PerturbedAttentionGuidance)
    if "35" in wf and "inputs" in wf["35"]:
        pag_val = float(style_info.get("pag", 1.0))
        wf["35"]["inputs"]["scale"] = pag_val

    # Inyección Nodos 20 y 48 (LoadImage de Estilo — validados contra /object_info/LoadImage)
    clave_estilo = (estilo_id or "anime_pastoral").replace("legendario_", "").replace("aleatorio_", "").strip()
    img_ref1_res, img_ref2_res = resolver_par_referencias_estilo_comfyui(clave_estilo)
    if "20" in wf and "inputs" in wf["20"]:
        wf["20"]["inputs"]["image"] = img_ref1_res
    if "48" in wf and "inputs" in wf["48"]:
        wf["48"]["inputs"]["image"] = img_ref2_res

    # Pre-resolución de referencias faciales (Nivel 2A single / Nivel 2B regional_2p):
    # - En Animagine XL 4.0: desactivar SIEMPRE ip-adapter-plus-face_sdxl_vit-h (nodos 70-78) para evitar
    #   corrupción/derretimiento de atención al apilarse con IPAdapterStyleComposition + PAG.
    #   Se mantiene `regional_text` (nodos 79-89) intacto para 2 personajes y `weight_style = 0.24` en nodo 39.
    # - En AlbedoBase XL y checkpoints no-Animagine: conservar plus-face (`single_1p` y `regional_2p`) activo.
    regional_res: List[str] = []
    face_ref_res: Optional[str] = None
    if not es_animagine:
        if face_refs_regional and len(face_refs_regional) == 2:
            for item_ref in face_refs_regional:
                raw_r = item_ref[0] if isinstance(item_ref, (list, tuple)) else item_ref
                r_ok = resolver_retrato_comfyui(raw_r) if raw_r else None
                if r_ok:
                    regional_res.append(r_ok)

        if len(regional_res) != 2 and face_ref_path:
            face_ref_res = resolver_retrato_comfyui(face_ref_path)

    plus_face_activo = (not es_animagine) and ((len(regional_res) == 2) or bool(face_ref_res))

    # Inyección Nodo 39 (IPAdapterStyleComposition) con balanceo dinámico según checkpoint y plus-face:
    # - Si hay LoRA activo (strength_model > 0): apagar IP-Adapter Style y Composition (0.0)
    # - Animagine sin LoRA (strength_model == 0.0): siempre 0.24 (plus-face desactivado en Animagine)
    # - AlbedoBase / otros sin LoRA (strength_model == 0.0): 0.36 sin plus-face, 0.25 con plus-face activo
    if "39" in wf and "inputs" in wf["39"]:
        wf["39"]["inputs"]["weight_composition"] = 0.0
        if strength_model_efectivo > 0.0:
            weight_style = 0.0
        elif es_animagine:
            weight_style = 0.24
        else:
            weight_style = 0.25 if plus_face_activo else 0.36
        start_at = float(style_info.get("start_at", 0.0))
        end_at = float(style_info.get("end_at", 0.85))
        wf["39"]["inputs"]["weight_style"] = weight_style
        wf["39"]["inputs"]["start_at"] = start_at
        wf["39"]["inputs"]["end_at"] = end_at

    # Inyección Nodo 49 (FaceDetailer) — comparte el mismo CFG cohesivo (5.5-6.0) y denoise suave (<= 0.45, por defecto 0.40)
    if "49" in wf and "inputs" in wf["49"]:
        wf["49"]["inputs"]["seed"] = seed_final
        wf["49"]["inputs"]["cfg"] = cfg_cohesivo
        wf["49"]["inputs"]["denoise"] = min(0.45, float(style_info.get("fd_denoise", 0.40)))
        wf["49"]["inputs"]["positive"] = ["10", 0]
        wf["49"]["inputs"]["negative"] = ["11", 0]

    # ControlNet (Nodos 56, 54, 55, 52 en 'controlnet' y 'character') + verificación estricta de cableado al KSampler
    if "52" in wf:
        if "55" in wf and "inputs" in wf["55"] and "56" in wf:
            wf["55"]["inputs"]["image"] = ["56", 0]
        if "inputs" in wf["52"]:
            if "55" in wf:
                wf["52"]["inputs"]["image"] = ["55", 0]
            if "54" in wf:
                wf["52"]["inputs"]["control_net"] = ["54", 0]

        if pose_res_estricta:
            is_depth = (str(controlnet_mode or "openpose").strip().lower() == "depth")
            if "12" in wf and "inputs" in wf["12"]:
                wf["12"]["inputs"]["positive"] = ["52", 0]
                wf["12"]["inputs"]["negative"] = ["52", 1]
            if "56" in wf and "inputs" in wf["56"]:
                wf["56"]["inputs"]["image"] = pose_res_estricta
            if "54" in wf and "inputs" in wf["54"]:
                wf["54"]["inputs"]["type"] = "depth" if is_depth else "openpose"
            if "55" in wf and "inputs" in wf["55"]:
                wf["55"]["inputs"]["preprocessor"] = "DepthAnythingV2Preprocessor" if is_depth else "DWPreprocessor"
                wf["55"]["inputs"]["resolution"] = 1024
            if "inputs" in wf["52"]:
                if is_depth:
                    wf["52"]["inputs"]["strength"] = 0.72
                    wf["52"]["inputs"]["start_percent"] = 0.0
                    wf["52"]["inputs"]["end_percent"] = 0.75
                else:
                    wf["52"]["inputs"]["strength"] = 0.90
                    wf["52"]["inputs"]["start_percent"] = 0.0
                    wf["52"]["inputs"]["end_percent"] = 0.85
        else:
            # Sin pose válida en ComfyUI: desactivar ControlNet y puentear KSampler directo a nodos 10/11
            if "inputs" in wf["52"]:
                wf["52"]["inputs"]["strength"] = 0.0
            if "12" in wf and "inputs" in wf["12"]:
                wf["12"]["inputs"]["positive"] = ["10", 0]
                wf["12"]["inputs"]["negative"] = ["11", 0]
            if "56" in wf and "inputs" in wf["56"]:
                wf["56"]["inputs"]["image"] = img_ref1_res

    # Consistencia de Personaje (Nodos 58 y 61 en 'character')
    if "58" in wf and "inputs" in wf["58"]:
        if character_comfy_path:
            char_res = resolver_ruta_imagen_comfyui(character_comfy_path, style_id=clave_estilo)
            wf["58"]["inputs"]["image"] = char_res
        else:
            # Evitar que quede 'Antonio.png' o cualquier avatar residual de plantilla
            wf["58"]["inputs"]["image"] = img_ref1_res
            if "61" in wf and "inputs" in wf["61"]:
                wf["61"]["inputs"]["weight"] = 0.0

    if "61" in wf and "inputs" in wf["61"] and character_comfy_path:
        if _es_escena_multi_personaje(prompt_positivo, num_personajes=num_personajes):
            wf["61"]["inputs"]["weight"] = 0.38
            wf["61"]["inputs"]["end_at"] = 0.65
        else:
            wf["61"]["inputs"]["weight"] = 0.65
            wf["61"]["inputs"]["end_at"] = 0.85

    # Nivel 2B (2 personajes con `attn_mask` regional izquierda/derecha), Nivel 2C (texto regional 79-89)
    # y Nivel 2A (1 personaje):
    # - Si hay 2 `regional_prompts` válidos, se construyen SIEMPRE las máscaras (79-83) y el condicionamiento
    #   de texto regional (84-89) incluso aunque `face_refs_regional` no haya podido resolverse en LoadImage.
    tiene_regional_prompts = bool(
        regional_prompts
        and isinstance(regional_prompts, (list, tuple))
        and len(regional_prompts) == 2
        and all(isinstance(rp, str) and rp.strip() for rp in regional_prompts)
    )

    if len(regional_res) == 2 or tiene_regional_prompts:
        half_w = max(64, int(ancho) // 2)
        # Construcción de máscaras regionales izquierda (82) y derecha complementaria (83) con nodos core de ComfyUI
        wf["79"] = {
            "inputs": {
                "value": 0.0,
                "width": int(ancho),
                "height": int(alto),
            },
            "class_type": "SolidMask",
            "_meta": {"title": "Base Empty Mask Canvas"},
        }
        wf["80"] = {
            "inputs": {
                "value": 1.0,
                "width": half_w,
                "height": int(alto),
            },
            "class_type": "SolidMask",
            "_meta": {"title": "Left Half Solid Mask"},
        }
        wf["81"] = {
            "inputs": {
                "mask": ["80", 0],
                "left": 0,
                "top": 0,
                "right": 32,
                "bottom": 0,
            },
            "class_type": "FeatherMask",
            "_meta": {"title": "Feather Center Seam (32px)"},
        }
        wf["82"] = {
            "inputs": {
                "destination": ["79", 0],
                "source": ["81", 0],
                "x": 0,
                "y": 0,
                "operation": "add",
            },
            "class_type": "MaskComposite",
            "_meta": {"title": "Regional Mask Left"},
        }
        wf["83"] = {
            "inputs": {
                "mask": ["82", 0],
            },
            "class_type": "InvertMask",
            "_meta": {"title": "Regional Mask Right (Complementary)"},
        }

    if len(regional_res) == 2:
        face_weight_reg = _calcular_peso_face_regional_por_encuadre(encuadre)
        clip_vision_vit_h = obtener_clip_vision_vit_h_comfyui()
        if "61" in wf and "inputs" in wf["61"]:
            wf["61"]["inputs"]["weight"] = 0.0
        upstream_model = ["39", 0] if "39" in wf else (["17", 0] if "17" in wf else ["15", 0])

        wf["70"] = {
            "inputs": {
                "ipadapter_file": "ip-adapter-plus-face_sdxl_vit-h.safetensors",
            },
            "class_type": "IPAdapterModelLoader",
            "_meta": {"title": "IPAdapter Model Loader (Plus Face SDXL)"},
        }
        wf["71"] = {
            "inputs": {
                "clip_name": clip_vision_vit_h,
            },
            "class_type": "CLIPVisionLoader",
            "_meta": {"title": "CLIP Vision Loader (ViT-H)"},
        }
        # Rama Izquierda (Personaje 1): 72 -> 73 -> 74
        wf["72"] = {
            "inputs": {
                "image": regional_res[0],
            },
            "class_type": "LoadImage",
            "_meta": {"title": "Load Character 1 Face Reference (Left)"},
        }
        wf["73"] = {
            "inputs": {
                "interpolation": "LANCZOS",
                "crop_position": "top",
                "sharpening": 0.1,
                "image": ["72", 0],
            },
            "class_type": "PrepImageForClipVision",
            "_meta": {"title": "Prep Character 1 Face For ClipVision"},
        }
        wf["74"] = {
            "inputs": {
                "weight": face_weight_reg,
                "weight_type": "ease in-out",
                "combine_embeds": "average",
                "start_at": 0.0,
                "end_at": 0.72,
                "embeds_scaling": "K+V w/ C penalty",
                "model": upstream_model,
                "ipadapter": ["70", 0],
                "clip_vision": ["71", 0],
                "image": ["73", 0],
                "attn_mask": ["82", 0],
            },
            "class_type": "IPAdapterAdvanced",
            "_meta": {"title": "IPAdapter Plus Face Left (Nivel 2B)"},
        }
        # Rama Derecha (Personaje 2): 76 -> 77 -> 78 (encadenada a model=["74", 0])
        wf["76"] = {
            "inputs": {
                "image": regional_res[1],
            },
            "class_type": "LoadImage",
            "_meta": {"title": "Load Character 2 Face Reference (Right)"},
        }
        wf["77"] = {
            "inputs": {
                "interpolation": "LANCZOS",
                "crop_position": "top",
                "sharpening": 0.1,
                "image": ["76", 0],
            },
            "class_type": "PrepImageForClipVision",
            "_meta": {"title": "Prep Character 2 Face For ClipVision"},
        }
        wf["78"] = {
            "inputs": {
                "weight": face_weight_reg,
                "weight_type": "ease in-out",
                "combine_embeds": "average",
                "start_at": 0.0,
                "end_at": 0.72,
                "embeds_scaling": "K+V w/ C penalty",
                "model": ["74", 0],
                "ipadapter": ["70", 0],
                "clip_vision": ["71", 0],
                "image": ["77", 0],
                "attn_mask": ["83", 0],
            },
            "class_type": "IPAdapterAdvanced",
            "_meta": {"title": "IPAdapter Plus Face Right (Nivel 2B)"},
        }
        if "35" in wf and "inputs" in wf["35"]:
            wf["35"]["inputs"]["model"] = ["78", 0]
        elif "12" in wf and "inputs" in wf["12"]:
            wf["12"]["inputs"]["model"] = ["78", 0]
    elif face_ref_res:
        face_weight = _calcular_peso_face_por_encuadre(encuadre)
        clip_vision_vit_h = obtener_clip_vision_vit_h_comfyui()
        # Evitar doble apilamiento si el template era 'character' con nodo 61
        if "61" in wf and "inputs" in wf["61"]:
            wf["61"]["inputs"]["weight"] = 0.0
        upstream_model = ["39", 0] if "39" in wf else (["17", 0] if "17" in wf else ["15", 0])
        wf["70"] = {
            "inputs": {
                "ipadapter_file": "ip-adapter-plus-face_sdxl_vit-h.safetensors",
            },
            "class_type": "IPAdapterModelLoader",
            "_meta": {"title": "IPAdapter Model Loader (Plus Face SDXL)"},
        }
        wf["71"] = {
            "inputs": {
                "clip_name": clip_vision_vit_h,
            },
            "class_type": "CLIPVisionLoader",
            "_meta": {"title": "CLIP Vision Loader (ViT-H)"},
        }
        wf["72"] = {
            "inputs": {
                "image": face_ref_res,
            },
            "class_type": "LoadImage",
            "_meta": {"title": "Load Character Face Reference"},
        }
        wf["73"] = {
            "inputs": {
                "interpolation": "LANCZOS",
                "crop_position": "top",
                "sharpening": 0.1,
                "image": ["72", 0],
            },
            "class_type": "PrepImageForClipVision",
            "_meta": {"title": "Prep Character Face For ClipVision"},
        }
        wf["74"] = {
            "inputs": {
                "weight": face_weight,
                "weight_type": "ease in-out",
                "combine_embeds": "average",
                "start_at": 0.0,
                "end_at": 0.75,
                "embeds_scaling": "K+V w/ C penalty",
                "model": upstream_model,
                "ipadapter": ["70", 0],
                "clip_vision": ["71", 0],
                "image": ["73", 0],
            },
            "class_type": "IPAdapterAdvanced",
            "_meta": {"title": "IPAdapter Plus Face SDXL (Nivel 2A)"},
        }
        if "35" in wf and "inputs" in wf["35"]:
            wf["35"]["inputs"]["model"] = ["74", 0]
        elif "12" in wf and "inputs" in wf["12"]:
            wf["12"]["inputs"]["model"] = ["74", 0]

    # Nivel 2C — Condicionamiento de Texto Regional (ConditioningSetMask + ConditioningCombine):
    # Aísla los rasgos de pelo y ropa de Personaje 1 (mitad izquierda, mask 82) y Personaje 2
    # (mitad derecha, mask 83) incluso si `face_refs_regional` no se pudo resolver.
    if tiene_regional_prompts:
        from data.style_bibles import es_trigger_fantasma_estilo
        clip_source = (
            wf.get("10", {}).get("inputs", {}).get("clip")
            or (["17", 1] if "17" in wf else ["15", 1])
        )
        cleaned_reg_prompts: List[str] = []
        for rp_raw in regional_prompts:
            segs_rp = [
                s.strip()
                for s in rp_raw.strip().split(",")
                if s.strip() and not es_trigger_fantasma_estilo(s.strip(), clave_estilo_norm)
            ]
            rp_clean = ", ".join(segs_rp).strip(" ,")
            if es_animagine and "high score" not in rp_clean.lower() and "masterpiece" not in rp_clean.lower():
                rp_clean = f"{ANIMAGINE_QUALITY_PREFIX}, {rp_clean}" if rp_clean else ANIMAGINE_QUALITY_PREFIX
            cleaned_reg_prompts.append(rp_clean)

        wf["84"] = {
            "inputs": {
                "text": cleaned_reg_prompts[0],
                "clip": clip_source,
            },
            "class_type": "CLIPTextEncode",
            "_meta": {"title": "Regional Prompt Left Character 1 (Nivel 2C)"},
        }
        wf["85"] = {
            "inputs": {
                "text": cleaned_reg_prompts[1],
                "clip": clip_source,
            },
            "class_type": "CLIPTextEncode",
            "_meta": {"title": "Regional Prompt Right Character 2 (Nivel 2C)"},
        }
        wf["86"] = {
            "inputs": {
                "conditioning": ["84", 0],
                "mask": ["82", 0],
                "strength": 1.15,
                "set_cond_area": "mask bounds",
            },
            "class_type": "ConditioningSetMask",
            "_meta": {"title": "Conditioning Set Mask Left (Nivel 2C)"},
        }
        wf["87"] = {
            "inputs": {
                "conditioning": ["85", 0],
                "mask": ["83", 0],
                "strength": 1.15,
                "set_cond_area": "mask bounds",
            },
            "class_type": "ConditioningSetMask",
            "_meta": {"title": "Conditioning Set Mask Right (Nivel 2C)"},
        }
        wf["88"] = {
            "inputs": {
                "conditioning_1": ["10", 0],
                "conditioning_2": ["86", 0],
            },
            "class_type": "ConditioningCombine",
            "_meta": {"title": "Combine Base + Left Character Conditioning (Nivel 2C)"},
        }
        wf["89"] = {
            "inputs": {
                "conditioning_1": ["88", 0],
                "conditioning_2": ["87", 0],
            },
            "class_type": "ConditioningCombine",
            "_meta": {"title": "Combine Base + Left + Right Conditioning (Nivel 2C)"},
        }
        if controlnet_activo and "52" in wf and "inputs" in wf["52"]:
            wf["52"]["inputs"]["positive"] = ["89", 0]
        elif "12" in wf and "inputs" in wf["12"]:
            wf["12"]["inputs"]["positive"] = ["89", 0]
        # En plantilla `facedetailer` (o controlnet/character), propagar también el conditioning regional a FaceDetailer (nodo 49)
        if "49" in wf and "inputs" in wf["49"]:
            wf["49"]["inputs"]["positive"] = ["89", 0]
            wf["49"]["inputs"]["negative"] = ["11", 0]

    # Barrido global de blindaje: cuando el estilo NO es raices_de_ceniza, NINGÚN nodo del JSON
    # puede conservar 'raices_de_ceniza.safetensors', 'Isabel y Antonio...', 'Antonio.png', 'Duarte.png', etc.
    if clave_estilo.lower() != "raices_de_ceniza":
        for _nid, _node in wf.items():
            if not isinstance(_node, dict):
                continue
            _inputs = _node.get("inputs")
            if not isinstance(_inputs, dict):
                continue
            _ctype = str(_node.get("class_type") or "")
            for _k, _v in list(_inputs.items()):
                if not isinstance(_v, str) or not _es_residuo_raices_de_ceniza(_v):
                    continue
                if _ctype == "LoraLoader" or _k == "lora_name":
                    _inputs[_k] = "mep_anime_pastoral.safetensors"
                    _inputs["strength_model"] = 0.0
                    _inputs["strength_clip"] = 0.0
                elif _ctype == "LoadImage" or _k == "image":
                    _inputs[_k] = img_ref1_res
                elif _ctype == "CLIPTextEncode" or _k == "text":
                    import re as _re_san
                    _inputs[_k] = _re_san.sub(r"mep_raices_de_ceniza_style\s*,?\s*", "", _v, flags=_re_san.IGNORECASE).strip(" ,")

    return wf


# Wrapper retrocompatible
def construir_workflow_comfyui(
    prompt_positivo: str,
    checkpoint: str,
    ancho: int = 1024,
    alto: int = 1024,
    seed: Optional[int] = None,
    prompt_negativo: str = DEFAULT_NEGATIVE_PROMPT,
    steps: int = 24,
    cfg: float = 6.5,
) -> Dict[str, Any]:
    """Construye un workflow básico retrocompatible."""
    return construir_workflow_dinamico(
        tipo_workflow="base",
        prompt_positivo=prompt_positivo,
        prompt_negativo=prompt_negativo,
        ancho=ancho,
        alto=alto,
        seed=seed,
    )


def _guardar_bytes_local(img_bytes: bytes, subdirectorio: str = "portadas", proyecto_id: Optional[int] = None) -> str:
    """Almacena bytes PNG en uploads/<subdirectorio>/ y devuelve la ruta web servible."""
    from services.ai_router import _guardar_imagen_local
    return _guardar_imagen_local(img_bytes, proyecto_id=proyecto_id, subdirectorio=subdirectorio)


def descargar_modelos_ollama_vram(timeout: float = 2.5) -> List[str]:
    """
    Consulta `GET /api/ps` en Ollama Local (`127.0.0.1:11434`) y descarga de la VRAM
    cada modelo cargado en memoria enviando `POST /api/generate` con `keep_alive: 0`.
    Falla de forma silenciosa si Ollama está apagado o inalcanzable.
    """
    base_url = (os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434") or "http://127.0.0.1:11434").rstrip("/")
    descargados: List[str] = []
    try:
        with httpx.Client(timeout=timeout) as client:
            resp = client.get(f"{base_url}/api/ps")
            if resp.status_code != 200:
                return descargados
            modelos = resp.json().get("models") or []
            for item in modelos:
                nombre = (item.get("name") or item.get("model") or "").strip() if isinstance(item, dict) else ""
                if not nombre:
                    continue
                try:
                    client.post(
                        f"{base_url}/api/generate",
                        json={"model": nombre, "keep_alive": 0},
                    )
                    descargados.append(nombre)
                except Exception:
                    pass
    except Exception:
        pass
    if descargados:
        logger.info(f"🧹 [VRAM] Modelos descargados de Ollama antes de ComfyUI: {descargados}")
    return descargados


# ─── INFERENCIA PRINCIPAL COMFYUI LOCAL ──────────────────────────────────────

def generar_imagen_comfyui_local(
    prompt: str,
    size: str = "1024x1024",
    proyecto_id: Optional[int] = None,
    seed: Optional[int] = None,
    subdirectorio: str = "portadas",
    timeout_render: float = 300.0,
    estilo_id: Optional[str] = None,
    character_image_path: Optional[str] = None,
    pose_path: Optional[str] = None,
    controlnet_mode: str = "openpose",
    workflow_hint: Optional[str] = None,
    proyecto: Optional[Any] = None,
    num_personajes: Optional[int] = None,
    prompt_negativo: Optional[str] = None,
    lora_strength_override: Optional[float] = None,
    face_ref_path: Optional[str] = None,
    face_ref_personaje_id: Optional[int] = None,
    face_refs_regional: Optional[List[Any]] = None,
    regional_prompts: Optional[List[str]] = None,
    encuadre: Optional[str] = None,
) -> Tuple[str, Dict[str, Any]]:
    """
    Ejecuta la generación de imagen EXCLUSIVAMENTE en ComfyUI Local (http://127.0.0.1:8188).
    1. Verifica conectividad con GET /system_stats. Si no está activo -> HTTP 503.
    2. Libera VRAM de Ollama inmediatamente antes de la inferencia (GET /api/ps -> keep_alive: 0).
    3. Selecciona automáticamente el workflow ('character', 'controlnet', 'facedetailer' o 'base').
    4. Envía workflow API a /prompt, monitorea /history/{prompt_id}, descarga de /view y guarda en local.
    """
    base_url = get_comfyui_base_url()
    t0 = time.time()

    if not verificar_comfyui_disponible(timeout=2.0):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"ComfyUI no está activo en {base_url}. Inicia ComfyUI en tu equipo para generar imágenes en local.",
        )

    # 1. Liberar VRAM de todos los modelos activos en Ollama justo antes de lanzar ComfyUI
    try:
        descargar_modelos_ollama_vram(timeout=2.5)
    except Exception as e:
        logger.debug(f"Liberación de VRAM Ollama omitida o no requerida: {e}")

    # 2. Extraer estilo del proyecto si no se pasa explícito
    estilo_final = estilo_id
    if not estilo_final and proyecto:
        estilo_final = getattr(proyecto, "estilo_visual", None) or getattr(proyecto, "estilo_legendario", None)
    if not estilo_final:
        estilo_final = "anime_pastoral"

    # 3. Subir avatar de personaje a ComfyUI si viene indicado
    character_comfy_path = None
    if character_image_path:
        character_comfy_path = subir_imagen_personaje_comfyui(character_image_path)

    # 3B. Nivel 2A (1 personaje) y Nivel 2B (2 personajes regionales) — Subir retratos oficiales a ComfyUI
    face_ref_comfy_path = None
    face_refs_regional_comfy: Optional[List[str]] = None
    if face_refs_regional and len(face_refs_regional) == 2:
        subidos_reg: List[str] = []
        for item_reg in face_refs_regional:
            av_url, pid = item_reg if isinstance(item_reg, (list, tuple)) else (item_reg, 0)
            sub_r = subir_retrato_personaje_comfyui(avatar_url=av_url, personaje_id=pid or 0)
            if sub_r:
                subidos_reg.append(sub_r)
        if len(subidos_reg) == 2:
            disponibles_face = obtener_imagenes_loadimage_comfyui(force_refresh=True)
            res_reg = [
                resolver_retrato_comfyui(sr, disponibles=disponibles_face) or sr
                for sr in subidos_reg
            ]
            if len(res_reg) == 2 and all(res_reg):
                face_refs_regional_comfy = res_reg
    elif face_ref_path:
        subido_face = subir_retrato_personaje_comfyui(
            avatar_url=face_ref_path,
            personaje_id=face_ref_personaje_id or 0,
        )
        if subido_face:
            disponibles_face = obtener_imagenes_loadimage_comfyui(force_refresh=True)
            face_ref_comfy_path = resolver_retrato_comfyui(
                subido_face,
                disponibles=disponibles_face,
            ) or subido_face

    # 4. Resolver pose y dimensiones
    pose_comfy_path = None
    ancho, alto = resolver_dimensiones(size)

    if pose_path:
        pose_info = obtener_pose_por_id(pose_path)
        if pose_info:
            pose_comfy_path = pose_info.get("comfy_path")
            ancho = pose_info.get("width", ancho)
            alto = pose_info.get("height", alto)
        else:
            pose_comfy_path = pose_path
        if pose_comfy_path:
            subida = subir_pose_comfyui(pose_comfy_path)
            disponibles_post = obtener_imagenes_loadimage_comfyui(force_refresh=True)
            pose_verificada = resolver_pose_comfyui_estricta(
                subida or pose_comfy_path,
                disponibles=disponibles_post,
            )
            if pose_verificada:
                pose_comfy_path = pose_verificada
            else:
                logger.warning(
                    f"⚠️ [ComfyUI] Pose solicitada '{pose_path}' no disponible en ComfyUI; "
                    f"se desactiva ControlNet y se usa flujo sin pose."
                )
                pose_comfy_path = None

    # 5. Selección automática de workflow (portadas usan siempre 'base' para no arrastrar pose_node_img ni character)
    if subdirectorio == "portadas" and workflow_hint == "base":
        workflow_tipo = "base"
        character_comfy_path = None
    elif character_comfy_path:
        workflow_tipo = "character"
    elif pose_comfy_path:
        workflow_tipo = "controlnet"
    elif workflow_hint in ("facedetailer", "character", "base"):
        workflow_tipo = workflow_hint
    elif workflow_hint == "controlnet":
        # Si se pidió controlnet pero la pose no pudo cargarse: en viñetas caer a 'facedetailer' suave; resto 'base'
        workflow_tipo = "facedetailer" if subdirectorio == "vinetas" else "base"
    elif subdirectorio == "personajes":
        workflow_tipo = "facedetailer"
    else:
        workflow_tipo = "base"

    # Construir grafo API según contrato estricto de nodos
    workflow = construir_workflow_dinamico(
        tipo_workflow=workflow_tipo,
        prompt_positivo=prompt,
        prompt_negativo=prompt_negativo,
        estilo_id=estilo_final,
        ancho=ancho,
        alto=alto,
        seed=seed,
        character_comfy_path=character_comfy_path,
        pose_comfy_path=pose_comfy_path,
        controlnet_mode=controlnet_mode or "openpose",
        num_personajes=num_personajes,
        lora_strength_override=lora_strength_override,
        face_ref_path=face_ref_comfy_path,
        face_refs_regional=face_refs_regional_comfy,
        regional_prompts=regional_prompts,
        encuadre=encuadre,
    )

    # Obtener metadatos efectivos inyectados para auditoría en consola
    ckpt_reportado = "animagineXL40_v4Opt.safetensors"
    if "15" in workflow and "inputs" in workflow["15"]:
        ckpt_reportado = workflow["15"]["inputs"].get("ckpt_name", ckpt_reportado)
    pose_node_img = workflow.get("56", {}).get("inputs", {}).get("image") if "56" in workflow else None
    style_ref_20 = workflow.get("20", {}).get("inputs", {}).get("image") if "20" in workflow else None
    style_ref_48 = workflow.get("48", {}).get("inputs", {}).get("image") if "48" in workflow else None
    cn_mode_log = (controlnet_mode or "openpose") if pose_comfy_path else "disabled"

    if "78" in workflow and "74" in workflow:
        face_ref_1 = workflow.get("72", {}).get("inputs", {}).get("image")
        face_ref_2 = workflow.get("76", {}).get("inputs", {}).get("image")
        face_weight_log = workflow.get("74", {}).get("inputs", {}).get("weight", 0.0)
        face_audit_segment = f"face_mode=regional_2p | face_refs=[{face_ref_1}, {face_ref_2}] | face_weight={face_weight_log}"
    elif "74" in workflow:
        face_ref_log = workflow.get("72", {}).get("inputs", {}).get("image")
        face_weight_log = workflow.get("74", {}).get("inputs", {}).get("weight", 0.0)
        face_audit_segment = f"face_mode=single_1p | face_ref={face_ref_log} | face_weight={face_weight_log}"
    else:
        face_audit_segment = "face_mode=disabled | face_ref=none | face_weight=0.0"

    regional_text_log = "on" if ("88" in workflow and "89" in workflow) else "off"
    cfg_log = workflow.get("12", {}).get("inputs", {}).get("cfg", 5.5)
    weight_style_log = workflow.get("39", {}).get("inputs", {}).get("weight_style", 0.0)
    client_id = str(uuid.uuid4())
    log_auditoria = (
        f"[ComfyUI] checkpoint={ckpt_reportado} | workflow={workflow_tipo} | "
        f"cfg={cfg_log} | weight_style={weight_style_log} | "
        f"controlnet_mode={cn_mode_log} | pose_node_img={pose_node_img} | "
        f"style_refs=({style_ref_20}, {style_ref_48}) | {face_audit_segment} | "
        f"regional_text={regional_text_log}"
    )
    logger.info(log_auditoria)
    print(log_auditoria)

    try:
        with httpx.Client(timeout=30.0) as client:
            resp = client.post(
                f"{base_url}/prompt",
                json={"prompt": workflow, "client_id": client_id},
            )
            if resp.status_code != 200:
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail=f"ComfyUI rechazó el workflow ({resp.status_code}): {resp.text[:250]}",
                )

            prompt_id = resp.json().get("prompt_id")
            if not prompt_id:
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail="ComfyUI no devolvió un prompt_id válido.",
                )

            # Polling en /history/{prompt_id}
            deadline = time.time() + timeout_render
            img_bytes: Optional[bytes] = None

            while time.time() < deadline:
                time.sleep(1.0)
                hist_resp = client.get(f"{base_url}/history/{prompt_id}")
                if hist_resp.status_code != 200:
                    continue

                hist_data = hist_resp.json()
                if prompt_id not in hist_data:
                    continue

                entry = hist_data[prompt_id]
                status_info = entry.get("status", {})
                if status_info.get("status_str") == "error":
                    raise HTTPException(
                        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                        detail=f"ComfyUI reportó un error ejecutando el workflow: {status_info}",
                    )

                outputs = entry.get("outputs", {})
                # El nodo de salida es 7 en 'base', 50 en los demás
                target_node = "7" if workflow_tipo == "base" else "50"
                cand_outputs = []
                if target_node in outputs:
                    cand_outputs.append(outputs[target_node])
                cand_outputs.extend([v for k, v in outputs.items() if k != target_node])

                for node_out in cand_outputs:
                    images = node_out.get("images", [])
                    if images:
                        img_meta = images[0]
                        view_resp = client.get(
                            f"{base_url}/view",
                            params={
                                "filename": img_meta.get("filename"),
                                "subfolder": img_meta.get("subfolder", ""),
                                "type": img_meta.get("type", "output"),
                            },
                        )
                        if view_resp.status_code == 200 and view_resp.content:
                            img_bytes = view_resp.content
                            break
                if img_bytes:
                    break

            if not img_bytes:
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail=f"Timeout esperando renderizado en ComfyUI ({int(timeout_render)}s).",
                )

            ruta_local = _guardar_bytes_local(
                img_bytes,
                subdirectorio=subdirectorio,
                proyecto_id=proyecto_id,
            )
            latency_ms = max(1, int((time.time() - t0) * 1000))
            telemetry = {
                "provider": "comfyui-local",
                "model": ckpt_reportado,
                "workflow": workflow_tipo,
                "latency_ms": latency_ms,
            }
            logger.info(
                f"✅ [comfyui-local] Imagen generada en {latency_ms}ms ({workflow_tipo}) -> {ruta_local}"
            )
            return ruta_local, telemetry

    except HTTPException:
        raise
    except (httpx.ConnectError, httpx.NetworkError, ConnectionRefusedError):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"ComfyUI no está activo en {base_url}. Inicia ComfyUI en tu equipo para generar imágenes en local.",
        )
    except Exception as e:
        logger.error(f"❌ [comfyui-local] Error inesperado generando imagen: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Error generando imagen en ComfyUI local: {str(e)}",
        )


def generar_imagen_blindada(
    prompt: str,
    size: str = "1024x1024",
    proyecto_id: Optional[int] = None,
    seed: Optional[int] = None,
    subdirectorio: str = "portadas",
    estilo_id: Optional[str] = None,
    character_image_path: Optional[str] = None,
    pose_path: Optional[str] = None,
    controlnet_mode: str = "openpose",
    workflow_hint: Optional[str] = None,
    proyecto: Optional[Any] = None,
    num_personajes: Optional[int] = None,
    prompt_negativo: Optional[str] = None,
    lora_strength_override: Optional[float] = None,
) -> Tuple[str, Dict[str, Any]]:
    """
    Punto de entrada principal de generación de imágenes en modo Local-First.
    """
    return generar_imagen_comfyui_local(
        prompt=prompt,
        size=size,
        proyecto_id=proyecto_id,
        seed=seed,
        subdirectorio=subdirectorio,
        estilo_id=estilo_id,
        character_image_path=character_image_path,
        pose_path=pose_path,
        controlnet_mode=controlnet_mode,
        workflow_hint=workflow_hint,
        proyecto=proyecto,
        num_personajes=num_personajes,
        prompt_negativo=prompt_negativo,
        lora_strength_override=lora_strength_override,
    )
