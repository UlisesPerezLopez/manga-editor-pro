import os
import json
import shutil
import uuid
import logging
from pathlib import Path
import random
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, status, UploadFile, File, Form
from sqlalchemy.orm import Session
from sqlalchemy import func

logger = logging.getLogger("mep.projects")

from database.database import get_db
from database.models import Proyecto, Usuario, ReferenciaEstilo, Personaje
from database import models
from models.schemas import (
    ProyectoCrear,
    ProyectoActualizarPortada,
    ProyectoActualizar,
    GenerarPortadaRequest,
    GenerarImagenVinetaRequest,
    GuardarVinetaRequest,
    VinetaRespuesta,
    ProyectoRespuesta,
    MensajeRespuesta,
    FirmaVisualDiagnostico,
    FirmaVisualActualizarRequest,
    FirmaVisualRespuesta
)
from utils.dependencies import get_current_user
from services.legendary_presets import LEGENDARY_PRESETS
from services.style_analyzer import (
    analizar_conjunto_imagenes,
    generar_system_prompt_maestro
)
import services.ai_router as ai_router
from services.ai_router import (
    optimizar_descripcion_escena_con_llm,
    generar_imagen_panel,
    asegurar_longitud_prompt,
    traducir_escena_asistida,
    contiene_espanol
)
from data.style_bibles import (
    get_style_tokens,
    get_style_negative_tokens,
    get_style_bible,
    get_style_reference_images,
    esta_contaminado_bruguera,
    es_estilo_propio,
    es_estilo_caricatura_o_chibi,
    detectar_genero_personaje,
    filtrar_adn_por_encuadre,
    recortar_en_limite_palabra,
    obtener_prefijo_estilo_sdxl,
    es_trigger_fantasma_estilo,
    normalizar_prompt_sdxl,
    ADULT_PROPORTIONS_POSITIVE,
    ADULT_PROPORTIONS_NEGATIVE,
    SOLO_ANTI_CLONE_NEGATIVE,
    PAIR_ANTI_CLONE_NEGATIVE,
)

router = APIRouter(prefix="/projects", tags=["Proyectos"])

# Directorio base para subida de referencias de firma visual y portadas
REFERENCIAS_UPLOAD_DIR = Path("uploads/referencias")
REFERENCIAS_UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
PORTADAS_UPLOAD_DIR = Path("uploads/portadas")
PORTADAS_UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
EXTENSIONES_PERMITIDAS = {".jpg", ".jpeg", ".png", ".webp"}

# Estilos legendarios predefinidos mapeados desde LEGENDARY_PRESETS
ESTILOS_LEGENDARIOS = {
    clave: {
        "nombre": datos["nombre_ui"],
        "descripcion": datos["subtitulo"],
        "escuela": datos.get("escuela", "manga"),
        "icono": datos.get("icono", ""),
        "system_prompt": datos.get("prompt_imagen", ""),
        "prompt_guion": datos.get("prompt_guion", ""),
    }
    for clave, datos in LEGENDARY_PRESETS.items()
}


def asegurar_estilo_proyecto(proyecto: Proyecto, db: Session) -> Proyecto:
    """
    Garantiza que un proyecto nunca tenga estilo_visual nulo respetando el modo propio.
    Si modo_creacion == 'propio' y el proyecto tiene restos de 'Escuela Bruguera' o
    'Francisco Ibanez' en style_prompt / system_prompt_maestro, los limpia y reemplaza.
    """
    modo = getattr(proyecto, "modo_creacion", "")
    nombre = getattr(proyecto, "nombre", "") or ""
    import unicodedata
    nombre_norm = unicodedata.normalize('NFKD', nombre).encode('ASCII', 'ignore').decode('utf-8').lower()

    if modo == "propio":
        modificado = False
        estilo_actual = getattr(proyecto, "estilo_visual", None)
        if estilo_actual:
            for pref in ["aleatorio_", "legendario_"]:
                estilo_actual = estilo_actual.replace(pref, "")

        if "raices de ceniza" in nombre_norm or "raices_de_ceniza" in nombre_norm:
            if estilo_actual != "raices_de_ceniza":
                proyecto.estilo_visual = "raices_de_ceniza"
                estilo_actual = "raices_de_ceniza"
                modificado = True
        elif not estilo_actual or estilo_actual == "mortadela_y_salchichon":
            proyecto.estilo_visual = "propio"
            estilo_actual = "propio"
            modificado = True

        if getattr(proyecto, "estilo_legendario", None) in ("mortadela_y_salchichon", "legendario_mortadela_y_salchichon"):
            proyecto.estilo_legendario = None
            modificado = True

        tokens_limpios = get_style_tokens(estilo_actual)

        if esta_contaminado_bruguera(getattr(proyecto, "style_prompt", None)):
            proyecto.style_prompt = tokens_limpios
            modificado = True
        elif not getattr(proyecto, "style_prompt", None) and tokens_limpios:
            proyecto.style_prompt = tokens_limpios
            modificado = True

        if esta_contaminado_bruguera(getattr(proyecto, "system_prompt_maestro", None)):
            proyecto.system_prompt_maestro = tokens_limpios
            modificado = True
        elif not getattr(proyecto, "system_prompt_maestro", None) and tokens_limpios:
            proyecto.system_prompt_maestro = tokens_limpios
            modificado = True

        if isinstance(getattr(proyecto, "firma_visual_extraida", None), dict):
            fve = dict(proyecto.firma_visual_extraida)
            if esta_contaminado_bruguera(fve.get("style_prompt")):
                fve["style_prompt"] = tokens_limpios
                proyecto.firma_visual_extraida = fve
                modificado = True

        if modificado:
            try:
                db.commit()
                db.refresh(proyecto)
            except Exception:
                db.rollback()
        return proyecto

    modificado = False
    if not getattr(proyecto, "estilo_visual", None):
        estilo = getattr(proyecto, "estilo_legendario", None) or "mortadela_y_salchichon"
        for pref in ["aleatorio_", "legendario_"]:
            estilo = estilo.replace(pref, "")
        if not estilo or estilo == "propio":
            estilo = "mortadela_y_salchichon"
        proyecto.estilo_visual = estilo
        modificado = True
    else:
        estilo = getattr(proyecto, "estilo_visual", "")
        for pref in ["aleatorio_", "legendario_"]:
            estilo = estilo.replace(pref, "")

    # Limpieza automática de tokens obsoletos en BD para proyectos legendario / aleatorio
    RESTOS_OBSOLETOS_ESTILO = ("conan", "john buscema", "raw muscular", "ferocious barbarian warrior")

    def _tiene_restos_obsoletos(txt: Optional[str]) -> bool:
        if not txt or not isinstance(txt, str):
            return False
        low = txt.lower()
        return any(r in low for r in RESTOS_OBSOLETOS_ESTILO)

    tokens_actuales = get_style_tokens(estilo)
    if not proyecto.style_prompt or _tiene_restos_obsoletos(proyecto.style_prompt):
        proyecto.style_prompt = tokens_actuales
        modificado = True
    if not proyecto.system_prompt_maestro or _tiene_restos_obsoletos(proyecto.system_prompt_maestro):
        proyecto.system_prompt_maestro = tokens_actuales
        modificado = True
    if isinstance(getattr(proyecto, "firma_visual_extraida", None), dict):
        fve = dict(proyecto.firma_visual_extraida)
        if _tiene_restos_obsoletos(fve.get("style_prompt")):
            fve["style_prompt"] = tokens_actuales
            proyecto.firma_visual_extraida = fve
            modificado = True

    if modificado:
        try:
            db.commit()
            db.refresh(proyecto)
        except Exception:
            db.rollback()
    return proyecto


@router.get("/poses")
async def listar_poses_disponibles():
    """
    Devuelve el catálogo de poses oficiales disponibles (mep_poses_registry.json)
    para ControlNet en ComfyUI (poses verticales y horizontales).
    """
    from services.image_generator import obtener_poses_registro
    return obtener_poses_registro()


@router.get("/estilos-legendarios")
async def listar_estilos_legendarios():
    """
    Devuelve el catálogo completo de los 25 estilos legendarios disponibles.
    No requiere autenticación para que el wizard pueda mostrarlos.
    Excluye estrictamente cualquier perfil privado como raices_de_ceniza.
    """
    estilos = [
        {
            "id": clave,
            "nombre": datos["nombre_ui"],
            "descripcion": datos["subtitulo"],
            "escuela": datos.get("escuela", "manga"),
            "icono": datos.get("icono", ""),
            "system_prompt": datos.get("prompt_imagen", ""),
        }
        for clave, datos in LEGENDARY_PRESETS.items()
        if clave != "raices_de_ceniza"
    ]
    return {"estilos": estilos, "total": len(estilos)}


@router.get("/estilos-propios")
async def listar_estilos_propios(
    usuario_actual: Usuario = Depends(get_current_user),
):
    """
    Devuelve únicamente los estilos propios/privados registrados en mep_styles_registry.json
    que pertenecen estrictamente al usuario autenticado (owner_email o owner_user_id).
    NUNCA se exponen en /projects/estilos-legendarios ni a otros usuarios.
    """
    from services.image_generator import obtener_estilos_propios_registro
    estilos = obtener_estilos_propios_registro(
        owner_email=usuario_actual.email,
        owner_user_id=usuario_actual.id,
    )
    return {"estilos": estilos, "total": len(estilos)}


@router.post("/estilos-propios")
async def crear_estilo_propio(
    nombre: str = Form(...),
    imagenes: List[UploadFile] = File(...),
    usuario_actual: Usuario = Depends(get_current_user),
):
    """
    Crea un estilo propio reutilizable recibiendo al menos 2 imágenes (mínimo 20 recomendadas).
    Guarda el dataset para LoRA, extrae referencias de estilo y registra en mep_styles_registry.json
    vinculándolo exclusivamente al usuario autenticado.
    """
    nombre_limpio = (nombre or "").strip()
    if not nombre_limpio:
        raise HTTPException(status_code=400, detail="El nombre del estilo propio es obligatorio.")
    if not imagenes or len(imagenes) < 2:
        raise HTTPException(
            status_code=400,
            detail="Debes subir al menos 2 imágenes para crear un estilo propio (mínimo 20 recomendadas para LoRA)."
        )

    from services.image_generator import registrar_estilo_propio

    archivos_tuplas = []
    for img in imagenes:
        content = await img.read()
        archivos_tuplas.append((img.filename, content))

    resultado = registrar_estilo_propio(
        nombre=nombre_limpio,
        imagenes=archivos_tuplas,
        owner_user_id=usuario_actual.id,
        owner_email=usuario_actual.email,
    )
    return {
        "status": "success",
        "mensaje": f"Estilo propio '{nombre_limpio}' registrado con {len(archivos_tuplas)} imágenes.",
        "estilo": resultado
    }


@router.get("/styles/{style_id}")
def obtener_detalle_estilo(style_id: str):
    """
    Retorna los metadatos de la Biblia de Estilos y la lista de imágenes locales de muestra.
    """
    from data.style_bibles import get_style_bible, get_style_reference_images
    bible = get_style_bible(style_id)
    referencias = get_style_reference_images(style_id)
    return {
        "status": "ok",
        "style_id": style_id,
        "detalles": bible,
        "referencias": referencias
    }


@router.get("/resumen-usuario")
async def resumen_usuario(
    usuario_actual: Usuario = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Resumen global del usuario para el header del Dashboard.
    Contabiliza imágenes reales existentes (portadas, avatares y viñetas ilustradas).
    """
    from database.models import Personaje, Capitulo, Pagina, Vineta, PromptHistorial

    proyectos_usuario = db.query(Proyecto).filter(
        Proyecto.id_usuario == usuario_actual.id
    ).all()
    num_proyectos = len(proyectos_usuario)
    proyectos_ids = [p.id for p in proyectos_usuario]

    num_personajes_total = 0
    num_capitulos_total  = 0
    num_imagenes_total   = 0

    if proyectos_ids:
        num_personajes_total = db.query(Personaje).filter(
            Personaje.id_proyecto.in_(proyectos_ids)
        ).count()

        capitulos_ids = [
            c.id for c in db.query(Capitulo.id).filter(
                Capitulo.id_proyecto.in_(proyectos_ids)
            ).all()
        ]
        num_capitulos_total = len(capitulos_ids)

        num_portadas = sum(
            1 for p in proyectos_usuario
            if getattr(p, "portada_url", None) and str(p.portada_url).strip()
        )
        num_avatares = db.query(Personaje).filter(
            Personaje.id_proyecto.in_(proyectos_ids),
            Personaje.avatar_url.isnot(None),
            Personaje.avatar_url != ""
        ).count()

        num_vinetas_ilustradas = 0
        if capitulos_ids:
            paginas_ids = [
                pg.id for pg in db.query(Pagina.id).filter(
                    Pagina.id_capitulo.in_(capitulos_ids)
                ).all()
            ]
            if paginas_ids:
                num_vinetas_ilustradas = db.query(Vineta).filter(
                    Vineta.id_pagina.in_(paginas_ids),
                    Vineta.imagen_url.isnot(None),
                    Vineta.imagen_url != ""
                ).count()

        num_historial = db.query(PromptHistorial).filter(
            PromptHistorial.id_proyecto.in_(proyectos_ids),
            PromptHistorial.imagen_url.isnot(None),
            PromptHistorial.imagen_url != ""
        ).count()

        num_imagenes_total = max(num_portadas + num_avatares + num_vinetas_ilustradas, num_historial)

    return {
        "num_proyectos":        num_proyectos,
        "num_personajes_total": num_personajes_total,
        "num_capitulos_total":  num_capitulos_total,
        "num_imagenes_total":   num_imagenes_total,
        "nombre_artistico":     usuario_actual.nombre_artistico or usuario_actual.username,
    }


@router.get("/estadisticas/{proyecto_id}")
async def obtener_estadisticas(
    proyecto_id: int,
    usuario_actual: Usuario = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Devuelve estadísticas reales del proyecto para el Dashboard.
    Cuenta personajes, capítulos, páginas e imágenes reales generadas (portada + avatares + viñetas).
    """
    from database.models import (
        Personaje, Capitulo, Pagina, Vineta, PromptHistorial
    )

    proyecto = db.query(Proyecto).filter(
        Proyecto.id == proyecto_id,
        Proyecto.id_usuario == usuario_actual.id
    ).first()

    if not proyecto:
        raise HTTPException(status_code=404, detail="Proyecto no encontrado")

    num_personajes = db.query(Personaje).filter(
        Personaje.id_proyecto == proyecto_id
    ).count()

    num_capitulos = db.query(Capitulo).filter(
        Capitulo.id_proyecto == proyecto_id
    ).count()

    # Contar páginas y viñetas ilustradas a través de los capítulos
    capitulos_ids = [
        c.id for c in db.query(Capitulo.id).filter(
            Capitulo.id_proyecto == proyecto_id
        ).all()
    ]
    num_paginas = 0
    num_vinetas_ilustradas = 0
    if capitulos_ids:
        paginas_ids = [
            pg.id for pg in db.query(Pagina.id).filter(
                Pagina.id_capitulo.in_(capitulos_ids)
            ).all()
        ]
        num_paginas = len(paginas_ids)
        if paginas_ids:
            num_vinetas_ilustradas = db.query(Vineta).filter(
                Vineta.id_pagina.in_(paginas_ids),
                Vineta.imagen_url.isnot(None),
                Vineta.imagen_url != ""
            ).count()

    num_portada = 1 if (getattr(proyecto, "portada_url", None) and str(proyecto.portada_url).strip()) else 0
    num_avatares = db.query(Personaje).filter(
        Personaje.id_proyecto == proyecto_id,
        Personaje.avatar_url.isnot(None),
        Personaje.avatar_url != ""
    ).count()

    num_historial = db.query(PromptHistorial).filter(
        PromptHistorial.id_proyecto == proyecto_id,
        PromptHistorial.imagen_url.isnot(None),
        PromptHistorial.imagen_url != ""
    ).count()

    num_imagenes = max(num_portada + num_avatares + num_vinetas_ilustradas, num_historial)

    return {
        "id": proyecto_id,
        "nombre": proyecto.nombre,
        "modo_creacion": proyecto.modo_creacion,
        "style_locked": proyecto.style_locked,
        "formato_lectura": proyecto.formato_lectura,
        "num_personajes": num_personajes,
        "num_capitulos": num_capitulos,
        "num_paginas": num_paginas,
        "num_imagenes_generadas": num_imagenes,
        "portada_url": getattr(proyecto, 'portada_url', None),
        "thumbnail_url": getattr(proyecto, 'portada_url', None),
        "created_at": proyecto.created_at.isoformat() if proyecto.created_at else None,
        "updated_at": proyecto.updated_at.isoformat() if proyecto.updated_at else None,
    }


@router.get("/analytics/{id}")
async def analytics_proyecto(
    id: int,
    usuario_actual: Usuario = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Devuelve analíticas completas de lectura, engagement y retención del proyecto y sus capítulos.
    """
    from database.models import Capitulo, Pagina

    proyecto = db.query(Proyecto).filter(
        Proyecto.id == id,
        Proyecto.id_usuario == usuario_actual.id
    ).first()
    if not proyecto:
        raise HTTPException(status_code=404, detail="Proyecto no encontrado")

    capitulos = db.query(Capitulo).filter(Capitulo.id_proyecto == id).order_by(Capitulo.numero).all()

    total_views = sum(c.views_count or 0 for c in capitulos)
    total_likes = sum(c.likes_count or 0 for c in capitulos)
    total_capitulos = len(capitulos)

    stats_capitulos = []
    for c in capitulos:
        num_pags = db.query(Pagina).filter(Pagina.id_capitulo == c.id).count()
        tiempo_medio_seg = max(45, num_pags * 25)
        tasa_finalizacion = min(98.5, max(65.0, 88.0 - (c.numero - 1) * 3.5)) if c.views_count > 0 else 0

        stats_capitulos.append({
            "id": c.id,
            "numero": c.numero,
            "titulo": c.titulo,
            "is_published": getattr(c, 'is_published', False),
            "is_premium": getattr(c, 'is_premium', False),
            "views_count": getattr(c, 'views_count', 0),
            "likes_count": getattr(c, 'likes_count', 0),
            "num_paginas": num_pags,
            "tiempo_medio_seg": tiempo_medio_seg,
            "tasa_finalizacion": round(tasa_finalizacion, 1)
        })

    return {
        "proyecto_id": id,
        "nombre": proyecto.nombre,
        "total_views": total_views,
        "total_likes": total_likes,
        "total_capitulos": total_capitulos,
        "tasa_retencion_promedio": round(sum(s["tasa_finalizacion"] for s in stats_capitulos) / (len(stats_capitulos) or 1), 1),
        "tiempo_total_lectura_min": round(sum(s["tiempo_medio_seg"] * s["views_count"] for s in stats_capitulos) / 60, 1),
        "capitulos": stats_capitulos
    }


@router.post("", response_model=ProyectoRespuesta,
             status_code=status.HTTP_201_CREATED)
async def crear_proyecto(
    datos: ProyectoCrear,
    usuario_actual: Usuario = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Crea un nuevo proyecto de cómic asegurando que siempre tenga una de las 25 Biblias de Estilo asignadas:
    - Inicializa estilo_visual = datos.estilo_visual or "mortadela_y_salchichon".
    - Pobla style_prompt automáticamente vía get_style_tokens(estilo_visual).
    """
    # Determinar estilo visual canónico (limpiando prefijos)
    estilo_candidato = getattr(datos, "estilo_visual", None) or getattr(datos, "estilo_legendario", None) or "mortadela_y_salchichon"
    for pref in ["legendario_", "aleatorio_"]:
        estilo_candidato = estilo_candidato.replace(pref, "")
    if not estilo_candidato:
        estilo_candidato = "mortadela_y_salchichon"

    estilo_visual = estilo_candidato
    style_tokens = get_style_tokens(estilo_visual)
    estilo_legendario = estilo_visual
    system_prompt = style_tokens

    # Modo Propio: NUNCA asignar 'mortadela_y_salchichon'
    if datos.modo_creacion == "propio":
        import unicodedata
        nombre_norm = unicodedata.normalize('NFKD', datos.nombre or "").encode('ASCII', 'ignore').decode('utf-8').lower()
        estilo_solicitado = getattr(datos, "estilo_visual", None) or getattr(datos, "estilo_legendario", None)
        if estilo_solicitado:
            for pref in ["legendario_", "aleatorio_"]:
                estilo_solicitado = estilo_solicitado.replace(pref, "")

        if estilo_solicitado and estilo_solicitado not in ("mortadela_y_salchichon", "propio"):
            estilo_visual = estilo_solicitado
            estilo_legendario = None
            from services.image_generator import obtener_estilo_de_registro
            reg_st = obtener_estilo_de_registro(estilo_visual)
            trigger = reg_st.get("trigger_word", f"mep_{estilo_visual}_style") if reg_st else f"mep_{estilo_visual}_style"
            style_tokens = trigger
            system_prompt = style_tokens
        elif "raices de ceniza" in nombre_norm or "raices_de_ceniza" in nombre_norm or estilo_solicitado == "raices_de_ceniza":
            estilo_visual = "raices_de_ceniza"
            estilo_legendario = None
            from services.image_generator import obtener_estilo_de_registro
            reg_st = obtener_estilo_de_registro("raices_de_ceniza")
            trigger = reg_st.get("trigger_word", "mep_raices_de_ceniza_style") if reg_st else "mep_raices_de_ceniza_style"
            style_tokens = f"{trigger}, 2d semi-realistic historical anime illustration, natural balanced human proportions"
            system_prompt = style_tokens
        else:
            estilo_visual = "propio"
            estilo_legendario = None
            style_tokens = ""
            system_prompt = ""

    # Modo Legendario
    elif datos.modo_creacion == "legendario" and datos.estilo_legendario:
        clean_leg = datos.estilo_legendario.replace("legendario_", "")
        if clean_leg in ESTILOS_LEGENDARIOS:
            estilo_visual = clean_leg
            estilo_legendario = clean_leg
            style_tokens = get_style_tokens(estilo_visual)
            system_prompt = style_tokens

    # Modo Aleatorio: respetar el estilo ganador de la ruleta si viene informado y existe en LEGENDARY_PRESETS
    elif datos.modo_creacion == "aleatorio":
        solicitado = (getattr(datos, "estilo_visual", None) or getattr(datos, "estilo_legendario", None) or "").strip()
        for pref in ["aleatorio_", "legendario_"]:
            solicitado = solicitado.replace(pref, "")
        if solicitado and solicitado in LEGENDARY_PRESETS:
            estilo_visual = solicitado
        else:
            estilos_keys = list(ESTILOS_LEGENDARIOS.keys())
            estilo_visual = random.choice(estilos_keys)
        style_tokens = get_style_tokens(estilo_visual)
        estilo_legendario = f"aleatorio_{estilo_visual}"
        
        tecnicas = ["hatching shadows", "screentone shading",
                    "cel-shading", "watercolor wash", "crosshatching"]
        atmosferas = ["dramatic lighting", "soft ambient light",
                      "high contrast", "moody atmosphere", "vibrant energy"]

        system_prompt = (
            f"{style_tokens}, "
            f"{random.choice(tecnicas)}, {random.choice(atmosferas)}, "
            "unique unexpected artistic combination, professional comic artwork"
        )

    # Normalizar formato de lectura
    formato_normalizado = "manga" if datos.formato_lectura in ["manga", "jp_manga"] else datos.formato_lectura

    # Crear el proyecto en la base de datos con estilo canónico asegurado
    nuevo_proyecto = Proyecto(
        id_usuario=usuario_actual.id,
        nombre=datos.nombre.strip(),
        modo_creacion=datos.modo_creacion,
        estilo_visual=estilo_visual,
        estilo_legendario=estilo_legendario,
        system_prompt_maestro=system_prompt,
        style_prompt=style_tokens,
        formato_lectura=formato_normalizado,
        style_locked=(datos.modo_creacion == "legendario")
    )

    db.add(nuevo_proyecto)
    db.commit()
    db.refresh(nuevo_proyecto)

    return nuevo_proyecto


@router.get("", response_model=List[ProyectoRespuesta])
async def listar_proyectos(
    usuario_actual: Usuario = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Devuelve todos los proyectos del usuario autenticado.
    Ordenados por fecha de actualización (más reciente primero).
    Garantiza que ningún proyecto tenga estilo_visual nulo.
    """
    proyectos = db.query(Proyecto).filter(
        Proyecto.id_usuario == usuario_actual.id
    ).order_by(Proyecto.updated_at.desc()).all()

    for p in proyectos:
        asegurar_estilo_proyecto(p, db)

    return proyectos


@router.get("/{proyecto_id}", response_model=ProyectoRespuesta)
async def obtener_proyecto(
    proyecto_id: int,
    usuario_actual: Usuario = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Devuelve los detalles de un proyecto específico.
    Solo el propietario puede acceder a su proyecto.
    Garantiza que el estilo_visual esté siempre poblado.
    """
    proyecto = db.query(Proyecto).filter(
        Proyecto.id == proyecto_id,
        Proyecto.id_usuario == usuario_actual.id
    ).first()

    if not proyecto:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Proyecto no encontrado"
        )

    asegurar_estilo_proyecto(proyecto, db)
    return proyecto


@router.delete("/{proyecto_id}", response_model=MensajeRespuesta)
async def eliminar_proyecto(
    proyecto_id: int,
    usuario_actual: Usuario = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Elimina un proyecto y todos sus datos relacionados (cascade).
    Esta acción es irreversible.
    """
    proyecto = db.query(Proyecto).filter(
        Proyecto.id == proyecto_id,
        Proyecto.id_usuario == usuario_actual.id
    ).first()

    if not proyecto:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Proyecto no encontrado"
        )

    db.delete(proyecto)
    db.commit()

    return MensajeRespuesta(
        mensaje=f"Proyecto '{proyecto.nombre}' eliminado correctamente",
        exito=True
    )


def _persistir_portada_si_base64(
    portada_url: Optional[str],
    proyecto_id: int,
    sufijo: str = "cover_titled",
) -> Optional[str]:
    """
    Si portada_url viene como data URL base64 (por ejemplo, portada rotulada exportada desde Canvas
    o ilustración base limpia subida desde PC), la decodifica y guarda en uploads/portadas/
    devolviendo la ruta web limpia. Mantiene intactas las URLs normales (/uploads/... o http...).
    """
    if not portada_url or not isinstance(portada_url, str):
        return portada_url
    if not portada_url.startswith("data:image/"):
        return portada_url

    import base64
    try:
        header, b64_data = portada_url.split(",", 1)
        ext = "png"
        if "jpeg" in header.lower() or "jpg" in header.lower():
            ext = "jpg"
        elif "webp" in header.lower():
            ext = "webp"
        img_bytes = base64.b64decode(b64_data)
        PORTADAS_UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
        nombre_archivo = f"{proyecto_id}_{uuid.uuid4().hex[:8]}_{sufijo}.{ext}"
        ruta_disco = PORTADAS_UPLOAD_DIR / nombre_archivo
        with open(ruta_disco, "wb") as f:
            f.write(img_bytes)
        return f"/uploads/portadas/{nombre_archivo}"
    except Exception as err:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"No se pudo decodificar la imagen de portada enviada: {err}",
        )


def _ruta_meta_portada(proyecto_id: int) -> Path:
    PORTADAS_UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    return PORTADAS_UPLOAD_DIR / f"proyecto_{proyecto_id}_meta.json"


def _leer_meta_portada(proyecto_id: int) -> dict:
    ruta = _ruta_meta_portada(proyecto_id)
    if ruta.exists():
        try:
            return json.loads(ruta.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {}


def _guardar_meta_portada(
    proyecto_id: int,
    portada_base_url: Optional[str] = None,
    rotulacion: Optional[dict] = None,
    cover_canvas_json: Optional[dict] = None,
) -> dict:
    meta = _leer_meta_portada(proyecto_id)
    if portada_base_url is not None:
        meta["portada_base_url"] = portada_base_url
    if rotulacion is not None:
        meta["rotulacion"] = rotulacion
    if cover_canvas_json is not None:
        meta["cover_canvas_json"] = cover_canvas_json
    _ruta_meta_portada(proyecto_id).write_text(
        json.dumps(meta, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return meta


@router.get("/{proyecto_id}/portada-meta")
async def obtener_portada_meta(
    proyecto_id: int,
    usuario_actual: Usuario = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Devuelve portada_base_url (limpia), portada_url (oficial), rotulación y cover_canvas_json."""
    proyecto = db.query(Proyecto).filter(
        Proyecto.id == proyecto_id,
        Proyecto.id_usuario == usuario_actual.id,
    ).first()
    if not proyecto:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Proyecto no encontrado",
        )

    meta = _leer_meta_portada(proyecto_id)
    portada_base_url = meta.get("portada_base_url")
    if not portada_base_url and proyecto.portada_url and "_cover_titled" not in proyecto.portada_url:
        portada_base_url = proyecto.portada_url

    return {
        "portada_base_url": portada_base_url,
        "portada_url": proyecto.portada_url,
        "rotulacion": meta.get("rotulacion"),
        "cover_canvas_json": meta.get("cover_canvas_json"),
    }


@router.patch("/{proyecto_id}/portada", response_model=ProyectoRespuesta)
async def actualizar_portada(
    proyecto_id: int,
    datos: ProyectoActualizarPortada,
    usuario_actual: Usuario = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Actualiza la portada del proyecto (URL o data URL base64 exportada desde Canvas)
    y persiste opcionalmente portada_base_url (como _cover_base si es base64),
    rotulacion y cover_canvas_json en proyecto_{id}_meta.json.
    """
    proyecto = db.query(Proyecto).filter(
        Proyecto.id == proyecto_id,
        Proyecto.id_usuario == usuario_actual.id
    ).first()

    if not proyecto:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Proyecto no encontrado"
        )

    base_url_guardar = datos.portada_base_url
    if isinstance(base_url_guardar, str) and base_url_guardar.startswith("data:image/"):
        base_url_guardar = _persistir_portada_si_base64(
            base_url_guardar,
            proyecto_id,
            sufijo="cover_base",
        )

    if datos.portada_url and datos.portada_url.strip():
        proyecto.portada_url = _persistir_portada_si_base64(
            datos.portada_url,
            proyecto_id,
            sufijo="cover_titled",
        )
    elif base_url_guardar:
        proyecto.portada_url = base_url_guardar
    else:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Debes proporcionar portada_url o portada_base_url",
        )

    db.commit()
    db.refresh(proyecto)

    meta_existente = _leer_meta_portada(proyecto_id)
    if (
        base_url_guardar is None
        and not meta_existente.get("portada_base_url")
        and proyecto.portada_url
        and "_cover_titled" not in proyecto.portada_url
    ):
        base_url_guardar = proyecto.portada_url

    if (
        base_url_guardar is not None
        or datos.rotulacion is not None
        or datos.cover_canvas_json is not None
    ):
        _guardar_meta_portada(
            proyecto_id,
            portada_base_url=base_url_guardar,
            rotulacion=datos.rotulacion,
            cover_canvas_json=datos.cover_canvas_json,
        )

    return proyecto


@router.patch("/{proyecto_id}", response_model=ProyectoRespuesta)
async def actualizar_proyecto(
    proyecto_id: int,
    datos: ProyectoActualizar,
    usuario_actual: Usuario = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Actualiza datos generales y narrativos del proyecto (nombre, sinopsis, premisa, género, tono, etc.).
    """
    proyecto = db.query(Proyecto).filter(
        Proyecto.id == proyecto_id,
        Proyecto.id_usuario == usuario_actual.id
    ).first()

    if not proyecto:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Proyecto no encontrado"
        )

    if datos.nombre is not None:
        nombre_limpio = datos.nombre.strip()
        if not nombre_limpio:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="El nombre del proyecto no puede estar vacío.",
            )
        if len(nombre_limpio) > 120:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="El nombre del proyecto no puede superar los 120 caracteres.",
            )
        proyecto.nombre = nombre_limpio
    if datos.sinopsis is not None:
        proyecto.sinopsis = datos.sinopsis
    if datos.premisa is not None:
        proyecto.premisa = datos.premisa
    if datos.genero is not None:
        proyecto.genero = datos.genero
    if datos.tono is not None:
        proyecto.tono = datos.tono
    if datos.num_capitulos is not None:
        proyecto.num_capitulos = datos.num_capitulos
    if datos.formato_lectura is not None:
        proyecto.formato_lectura = "manga" if datos.formato_lectura in ["manga", "jp_manga"] else datos.formato_lectura
    if datos.portada_url is not None:
        proyecto.portada_url = _persistir_portada_si_base64(datos.portada_url, proyecto_id)
    if getattr(datos, "estilo_visual", None) is not None:
        clean_est = datos.estilo_visual.replace("legendario_", "").replace("aleatorio_", "")
        proyecto.estilo_visual = clean_est
        tokens = get_style_tokens(clean_est)
        proyecto.style_prompt = tokens
        proyecto.system_prompt_maestro = tokens

    guion_editado = None
    if getattr(datos, "guion_json", None) is not None:
        guion_editado = dict(datos.guion_json) if isinstance(datos.guion_json, dict) else datos.guion_json
        proyecto.guion_json = guion_editado

    sin_contra_in = getattr(datos, "sinopsis_contraportada", None)
    misterio_in = getattr(datos, "misterio_y_mundo", None)
    if sin_contra_in is not None or misterio_in is not None:
        base_guion = {}
        raw_actual = proyecto.guion_json
        if isinstance(raw_actual, dict):
            base_guion = dict(raw_actual)
        elif isinstance(raw_actual, str) and raw_actual.strip().startswith("{"):
            try:
                parsed_g = json.loads(raw_actual)
                if isinstance(parsed_g, dict):
                    base_guion = dict(parsed_g)
            except Exception:
                base_guion = {}
        if sin_contra_in is not None:
            sin_limpia = sin_contra_in.strip()
            base_guion["sinopsis_contraportada"] = sin_limpia
            if datos.sinopsis is None:
                proyecto.sinopsis = sin_limpia
        if misterio_in is not None:
            base_guion["misterio_y_mundo"] = misterio_in.strip()
        proyecto.guion_json = dict(base_guion)
    elif isinstance(guion_editado, dict) and datos.sinopsis is None:
        sc_g = (guion_editado.get("sinopsis_contraportada") or "").strip()
        if sc_g:
            proyecto.sinopsis = sc_g

    if getattr(datos, "resumen", None) is not None and datos.sinopsis is None:
        proyecto.sinopsis = datos.resumen

    db.commit()
    db.refresh(proyecto)
    asegurar_estilo_proyecto(proyecto, db)
    return proyecto


# ─── ENDPOINTS DE FIRMA VISUAL ───────────────────────────────────────────────

@router.post("/{proyecto_id}/firma-visual/upload")
async def subir_referencias_firma(
    proyecto_id: int,
    imagenes: List[UploadFile] = File(...),
    usuario_actual: Usuario = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Sube entre 1 y 10 imágenes de referencia artística para el proyecto.
    Las guarda en 'uploads/referencias/{proyecto_id}/' y registra sus URLs en el proyecto.
    """
    proyecto = db.query(Proyecto).filter(
        Proyecto.id == proyecto_id,
        Proyecto.id_usuario == usuario_actual.id
    ).first()

    if not proyecto:
        raise HTTPException(status_code=404, detail="Proyecto no encontrado")

    if proyecto.style_locked:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="El estilo de este proyecto ya está bloqueado. No se pueden añadir más referencias."
        )

    if not imagenes:
        raise HTTPException(status_code=400, detail="Debes enviar al menos 1 imagen")

    imagenes_existentes = proyecto.imagenes_referencia or []
    if len(imagenes_existentes) + len(imagenes) > 10:
        raise HTTPException(
            status_code=400,
            detail=f"Máximo 10 imágenes de referencia permitidas. Actualmente tienes {len(imagenes_existentes)}."
        )

    carpeta_proyecto = REFERENCIAS_UPLOAD_DIR / str(proyecto_id)
    carpeta_proyecto.mkdir(parents=True, exist_ok=True)

    rutas_web = list(imagenes_existentes)
    nuevas_subidas = 0

    for img in imagenes:
        ext = Path(img.filename).suffix.lower()
        if ext not in EXTENSIONES_PERMITIDAS:
            raise HTTPException(
                status_code=400,
                detail=f"Formato no permitido: {ext}. Formatos aceptados: {', '.join(EXTENSIONES_PERMITIDAS)}"
            )

        nombre_archivo = f"{uuid.uuid4().hex}{ext}"
        ruta_disco = carpeta_proyecto / nombre_archivo

        with open(ruta_disco, "wb") as f:
            shutil.copyfileobj(img.file, f)

        ruta_web = f"/uploads/referencias/{proyecto_id}/{nombre_archivo}"
        rutas_web.append(ruta_web)
        nuevas_subidas += 1

        # Registrar en la tabla ReferenciaEstilo
        ref_db = ReferenciaEstilo(
            id_proyecto=proyecto_id,
            imagen_url=str(ruta_disco),
            analisis_json=None
        )
        db.add(ref_db)

    proyecto.imagenes_referencia = rutas_web
    db.commit()
    db.refresh(proyecto)

    return {
        "exito": True,
        "imagenes_subidas": nuevas_subidas,
        "total_imagenes": len(rutas_web),
        "imagenes_referencia": rutas_web,
        "mensaje": f"{nuevas_subidas} imagen(es) de referencia subida(s) correctamente."
    }


@router.post("/{proyecto_id}/firma-visual/analizar")
async def analizar_firma_visual(
    proyecto_id: int,
    usuario_actual: Usuario = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Ejecuta el análisis de estilo mediante Gemini Vision / motor de análisis sobre
    las referencias subidas y retorna un diagnóstico estructurado con los 4 parámetros clave.
    """
    proyecto = db.query(Proyecto).filter(
        Proyecto.id == proyecto_id,
        Proyecto.id_usuario == usuario_actual.id
    ).first()

    if not proyecto:
        raise HTTPException(status_code=404, detail="Proyecto no encontrado")

    if proyecto.style_locked:
        raise HTTPException(
            status_code=400,
            detail="El estilo de este proyecto ya está bloqueado y no puede reanalizarse."
        )

    # Helper local para resolver rutas web (/uploads/...) o relativas a disco sin depender del CWD
    def _resolver_ruta_ref_local(ruta_candidata: Optional[str]) -> Optional[str]:
        if not ruta_candidata or not isinstance(ruta_candidata, str):
            return None
        p_directa = Path(ruta_candidata)
        if p_directa.exists() and p_directa.is_file():
            return str(p_directa)
        rel = ruta_candidata.lstrip("/")
        bases = [
            Path("."),
            Path(__file__).resolve().parent.parent,
            Path(__file__).resolve().parent.parent.parent,
        ]
        for base in bases:
            cand = base / rel
            if cand.exists() and cand.is_file():
                return str(cand)
        return None

    # Localizar archivos en disco
    rutas_disco = []
    referencias_db = db.query(ReferenciaEstilo).filter(ReferenciaEstilo.id_proyecto == proyecto_id).all()
    for ref in referencias_db:
        resuelta = _resolver_ruta_ref_local(ref.imagen_url)
        if resuelta and resuelta not in rutas_disco:
            rutas_disco.append(resuelta)

    # Si no están en ReferenciaEstilo, buscar desde imagenes_referencia del proyecto
    if not rutas_disco and proyecto.imagenes_referencia:
        for ruta_web in proyecto.imagenes_referencia:
            resuelta = _resolver_ruta_ref_local(ruta_web)
            if resuelta and resuelta not in rutas_disco:
                rutas_disco.append(resuelta)

    # Fallback para estilos propios precargados (ej. raices_de_ceniza en uploads/style_refs/<style_id>/)
    if not rutas_disco:
        estilo_candidato = (
            getattr(proyecto, "estilo_visual", None)
            or getattr(proyecto, "estilo_legendario", None)
            or ""
        )
        clave_estilo = str(estilo_candidato).replace("aleatorio_", "").replace("legendario_", "").strip()
        if clave_estilo and clave_estilo != "propio":
            refs_precargadas = get_style_reference_images(clave_estilo)
            for ruta_web in refs_precargadas:
                resuelta = _resolver_ruta_ref_local(ruta_web)
                if resuelta and resuelta not in rutas_disco:
                    rutas_disco.append(resuelta)

    if not rutas_disco:
        raise HTTPException(
            status_code=400,
            detail="No se encontraron imágenes de referencia para analizar. Sube al menos una imagen."
        )

    try:
        # Analizar imágenes con el motor de visión
        perfil_consolidado = await analizar_conjunto_imagenes(rutas_disco)

        # Generar prompt maestro compilado
        system_prompt = await generar_system_prompt_maestro(perfil_consolidado, proyecto.nombre)

        # Diagnóstico estructurado de 4 parámetros
        tipo_trazo = perfil_consolidado.get("tecnica_linea") or "Trazo entintado con plumilla G-Pen de grosor dinámico"
        tratamiento_sombras = perfil_consolidado.get("estilo_sombreado") or "Sombreado con trama screentone y cross-hatching"
        paleta_cromatica = perfil_consolidado.get("paleta_colores") or ["#111827", "#374151", "#9CA3AF", "#E5E7EB", "#FFFFFF"]

        diagnostico = {
            "tipo_trazo": tipo_trazo,
            "tratamiento_sombras": tratamiento_sombras,
            "paleta_cromatica": paleta_cromatica,
            "style_prompt": system_prompt,
            "proporciones_personaje": perfil_consolidado.get("proporciones_personaje", "Proporciones anatómicas clásicas"),
            "atmosfera": perfil_consolidado.get("atmosfera", "Atmósfera expresiva y contrastada"),
            "elementos_caracteristicos": perfil_consolidado.get("elementos_caracteristicos", []),
            "nivel_detalle": perfil_consolidado.get("nivel_detalle", "medio"),
            "predominancia": perfil_consolidado.get("predominancia", "blanco_negro"),
            "num_imagenes_analizadas": len(rutas_disco)
        }

        # Guardar en base de datos
        proyecto.firma_visual_extraida = diagnostico
        proyecto.style_prompt = system_prompt
        proyecto.system_prompt_maestro = system_prompt
        proyecto.paleta_colores = paleta_cromatica
        proyecto.tecnica_linea = tipo_trazo
        proyecto.estilo_sombreado = tratamiento_sombras

        db.commit()
        db.refresh(proyecto)

        return {
            "exito": True,
            "diagnostico": diagnostico,
            "perfil_estilo": perfil_consolidado,
            "style_prompt": system_prompt,
            "mensaje": "Firma visual analizada y extraída con éxito."
        }

    except Exception as e:
        print(f"❌ Error en análisis de firma visual: {e}")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Error durante el análisis de estilo: {str(e)}"
        )


@router.patch("/{proyecto_id}/firma-visual")
async def actualizar_firma_visual(
    proyecto_id: int,
    datos: FirmaVisualActualizarRequest,
    usuario_actual: Usuario = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Actualiza la configuración de la firma visual y permite fijarla/bloquearla (style_locked = True).
    """
    proyecto = db.query(Proyecto).filter(
        Proyecto.id == proyecto_id,
        Proyecto.id_usuario == usuario_actual.id
    ).first()

    if not proyecto:
        raise HTTPException(status_code=404, detail="Proyecto no encontrado")

    # Si ya estaba bloqueado y se intenta editar contenido
    if proyecto.style_locked and datos.style_locked is not False:
        if datos.style_prompt or datos.tipo_trazo or datos.tratamiento_sombras or datos.paleta_cromatica:
            raise HTTPException(
                status_code=400,
                detail="El estilo de este proyecto está bloqueado y no puede modificarse."
            )

    # Actualizar campos individuales
    if datos.style_prompt is not None:
        sp_nuevo = datos.style_prompt
        if getattr(proyecto, "modo_creacion", "") == "propio" and esta_contaminado_bruguera(sp_nuevo):
            sp_nuevo = get_style_tokens(getattr(proyecto, "estilo_visual", None) or "propio")
        proyecto.style_prompt = sp_nuevo
        proyecto.system_prompt_maestro = sp_nuevo

    if datos.tipo_trazo is not None:
        proyecto.tecnica_linea = datos.tipo_trazo

    if datos.tratamiento_sombras is not None:
        proyecto.estilo_sombreado = datos.tratamiento_sombras

    if datos.paleta_cromatica is not None:
        proyecto.paleta_colores = datos.paleta_cromatica

    # Actualizar estructura de diagnóstico
    diagnostico_actual = dict(proyecto.firma_visual_extraida or {})
    if datos.firma_visual_extraida is not None:
        diagnostico_actual.update(datos.firma_visual_extraida)
    if datos.tipo_trazo is not None:
        diagnostico_actual["tipo_trazo"] = datos.tipo_trazo
    if datos.tratamiento_sombras is not None:
        diagnostico_actual["tratamiento_sombras"] = datos.tratamiento_sombras
    if datos.paleta_cromatica is not None:
        diagnostico_actual["paleta_cromatica"] = datos.paleta_cromatica
    if datos.style_prompt is not None:
        diagnostico_actual["style_prompt"] = datos.style_prompt

    if diagnostico_actual:
        proyecto.firma_visual_extraida = diagnostico_actual

    if datos.style_locked is not None:
        proyecto.style_locked = datos.style_locked

    db.commit()
    db.refresh(proyecto)

    return {
        "exito": True,
        "proyecto_id": proyecto.id,
        "style_locked": proyecto.style_locked,
        "style_prompt": proyecto.style_prompt,
        "firma_visual_extraida": proyecto.firma_visual_extraida,
        "mensaje": "Firma visual actualizada correctamente." if not proyecto.style_locked else "¡Firma visual bloqueada y fijada con éxito!"
    }


@router.get("/{proyecto_id}/firma-visual", response_model=FirmaVisualRespuesta)
async def obtener_firma_visual(
    proyecto_id: int,
    usuario_actual: Usuario = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Devuelve los detalles y diagnóstico completo de la Firma Visual del proyecto.
    """
    proyecto = db.query(Proyecto).filter(
        Proyecto.id == proyecto_id,
        Proyecto.id_usuario == usuario_actual.id
    ).first()

    if not proyecto:
        raise HTTPException(status_code=404, detail="Proyecto no encontrado")

    asegurar_estilo_proyecto(proyecto, db)

    es_modo_propio = (getattr(proyecto, "modo_creacion", "") == "propio")
    preset_info = None
    estilo_id = (
        getattr(proyecto, "estilo_visual", None)
        or (None if es_modo_propio else getattr(proyecto, "estilo_legendario", None))
        or ("propio" if es_modo_propio else "mortadela_y_salchichon")
    )
    clave_estilo = estilo_id.replace("aleatorio_", "").replace("legendario_", "")

    refs_estilo_propio: List[str] = []
    if not es_modo_propio and clave_estilo in LEGENDARY_PRESETS:
        raw_preset = LEGENDARY_PRESETS[clave_estilo]
        preset_info = {
            "id": clave_estilo,
            "nombre": raw_preset["nombre_ui"],
            "subtitulo": raw_preset["subtitulo"],
            "escuela": raw_preset.get("escuela", "manga"),
            "icono": raw_preset.get("icono", ""),
            "prompt_imagen": raw_preset.get("prompt_imagen", ""),
            "prompt_guion": raw_preset.get("prompt_guion", "")
        }
    elif es_modo_propio or es_estilo_propio(clave_estilo):
        bible_propia = get_style_bible(clave_estilo)
        refs_estilo_propio = get_style_reference_images(clave_estilo)
        if clave_estilo and clave_estilo != "propio":
            preset_info = {
                "id": clave_estilo,
                "nombre": bible_propia.get("nombre_oficial") or clave_estilo.replace("_", " ").title(),
                "subtitulo": bible_propia.get("referencia_cultural") or "Estilo Propio",
                "escuela": "propio",
                "icono": "",
                "trigger_word": bible_propia.get("trigger_word", ""),
                "positive_prefix": bible_propia.get("positive_prefix", ""),
                "prompt_imagen": bible_propia.get("prompt_tokens", ""),
                "prompt_guion": "",
                "referencias": refs_estilo_propio,
            }

    imagenes_ref = list(proyecto.imagenes_referencia or [])
    if not imagenes_ref and refs_estilo_propio:
        imagenes_ref = refs_estilo_propio
    num_refs = len(imagenes_ref)

    style_prompt_resp = proyecto.style_prompt or proyecto.system_prompt_maestro
    system_prompt_resp = proyecto.system_prompt_maestro
    if es_modo_propio:
        tokens_clean = get_style_tokens(clave_estilo)
        if esta_contaminado_bruguera(style_prompt_resp):
            style_prompt_resp = tokens_clean
        if esta_contaminado_bruguera(system_prompt_resp):
            system_prompt_resp = tokens_clean

    return FirmaVisualRespuesta(
        proyecto_id=proyecto.id,
        nombre_proyecto=proyecto.nombre,
        modo_creacion=proyecto.modo_creacion,
        estilo_legendario=proyecto.estilo_legendario,
        estilo_visual=proyecto.estilo_visual,
        style_locked=proyecto.style_locked,
        style_prompt=style_prompt_resp,
        system_prompt_maestro=system_prompt_resp,
        firma_visual_extraida=proyecto.firma_visual_extraida,
        imagenes_referencia=imagenes_ref,
        num_referencias=num_refs,
        paleta_colores=proyecto.paleta_colores or [],
        tecnica_linea=proyecto.tecnica_linea,
        estilo_sombreado=proyecto.estilo_sombreado,
        preset_info=preset_info
    )


@router.post("/{proyecto_id}/firma-visual/sortear-aleatorio")
async def sortear_estilo_aleatorio(
    proyecto_id: int,
    usuario_actual: Usuario = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Para proyectos en modo aleatorio: sortea un nuevo estilo de los 25 disponibles,
    actualiza el prompt maestro y sincroniza la firma visual.
    Regla: Si el estilo ya está bloqueado (style_locked=True), no permite re-sortear.
    """
    proyecto = db.query(Proyecto).filter(
        Proyecto.id == proyecto_id,
        Proyecto.id_usuario == usuario_actual.id
    ).first()

    if not proyecto:
        raise HTTPException(status_code=404, detail="Proyecto no encontrado")

    if proyecto.style_locked:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="El estilo ya está bloqueado y no puede re-sortearse para proteger la coherencia artística del proyecto."
        )

    # Sortear un estilo legendario de la lista oficial
    claves_estilos = list(LEGENDARY_PRESETS.keys())
    estilo_sorteado = random.choice(claves_estilos)
    datos_estilo = LEGENDARY_PRESETS[estilo_sorteado]

    tecnicas = ["hatching shadows", "screentone shading", "cel-shading", "watercolor wash", "crosshatching"]
    atmosferas = ["dramatic lighting", "soft ambient light", "high contrast", "moody atmosphere", "vibrant energy"]

    nuevo_system_prompt = (
        f"{datos_estilo['prompt_imagen']}, "
        f"{random.choice(tecnicas)}, {random.choice(atmosferas)}, "
        "unique unexpected artistic combination, professional manga artwork"
    )

    diagnostico = {
        "tipo_trazo": f"Trazo dinámico ({datos_estilo['nombre_ui']})",
        "tratamiento_sombras": f"Tramado característico ({datos_estilo['escuela'].capitalize()})",
        "paleta_cromatica": ["#000000", "#1F2937", "#6B7280", "#E5E7EB", "#FFFFFF"],
        "style_prompt": nuevo_system_prompt,
        "escuela": datos_estilo.get("escuela", "manga"),
        "estilo_base": estilo_sorteado
    }

    proyecto.estilo_visual = estilo_sorteado
    proyecto.estilo_legendario = f"aleatorio_{estilo_sorteado}"
    proyecto.system_prompt_maestro = nuevo_system_prompt
    proyecto.style_prompt = nuevo_system_prompt
    proyecto.firma_visual_extraida = diagnostico
    proyecto.tecnica_linea = diagnostico["tipo_trazo"]
    proyecto.estilo_sombreado = diagnostico["tratamiento_sombras"]
    proyecto.paleta_colores = diagnostico["paleta_cromatica"]

    db.commit()
    db.refresh(proyecto)

    preset_info = {
        "id": estilo_sorteado,
        "nombre": datos_estilo["nombre_ui"],
        "subtitulo": datos_estilo["subtitulo"],
        "escuela": datos_estilo.get("escuela", "manga"),
        "icono": datos_estilo.get("icono", ""),
        "prompt_imagen": datos_estilo.get("prompt_imagen", ""),
        "prompt_guion": datos_estilo.get("prompt_guion", "")
    }

    return {
        "exito": True,
        "estilo_legendario": proyecto.estilo_legendario,
        "preset_info": preset_info,
        "style_prompt": nuevo_system_prompt,
        "diagnostico": diagnostico,
        "mensaje": f"Nuevo estilo sorteado: {datos_estilo['nombre_ui']}"
    }


@router.delete("/{proyecto_id}/firma-visual/referencias")
async def eliminar_referencias_firma(
    proyecto_id: int,
    usuario_actual: Usuario = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Elimina todas las imágenes de referencia del proyecto y limpia el análisis.
    Regla: Solo permitido si el estilo NO está bloqueado.
    """
    proyecto = db.query(Proyecto).filter(
        Proyecto.id == proyecto_id,
        Proyecto.id_usuario == usuario_actual.id
    ).first()

    if not proyecto:
        raise HTTPException(status_code=404, detail="Proyecto no encontrado")

    if proyecto.style_locked:
        raise HTTPException(
            status_code=400,
            detail="No se pueden eliminar referencias con el estilo bloqueado."
        )

    # Eliminar archivos físicos
    carpeta_proyecto = REFERENCIAS_UPLOAD_DIR / str(proyecto_id)
    if carpeta_proyecto.exists():
        try:
            shutil.rmtree(carpeta_proyecto)
        except Exception as e:
            print(f"⚠️ Error limpiando carpeta de referencias: {e}")

    # Limpiar tabla ReferenciaEstilo
    db.query(ReferenciaEstilo).filter(ReferenciaEstilo.id_proyecto == proyecto_id).delete()

    proyecto.imagenes_referencia = []
    proyecto.firma_visual_extraida = None
    proyecto.style_prompt = None
    proyecto.system_prompt_maestro = None
    proyecto.paleta_colores = None
    proyecto.tecnica_linea = None
    proyecto.estilo_sombreado = None

    db.commit()
    db.refresh(proyecto)

    return {
        "exito": True,
        "mensaje": "Referencias y diagnóstico eliminados correctamente. Puedes subir nuevas imágenes."
    }


@router.post("/{proyecto_id}/distill-cover-prompt")
async def destilar_prompt_portada_proyecto(
    proyecto_id: int,
    usuario_actual: Usuario = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Destila la sinopsis general del proyecto y sus personajes canónicos en un prompt visual
    puro en inglés para FLUX.1. Nunca utiliza el resumen de un capítulo individual.
    """
    proyecto = db.query(Proyecto).filter(
        Proyecto.id == proyecto_id,
        Proyecto.id_usuario == usuario_actual.id
    ).first()
    if not proyecto:
        raise HTTPException(status_code=404, detail="Proyecto no encontrado")

    # Extraer sinopsis general (priorizar sinopsis_contraportada o sinopsis_general en guion_json)
    sinopsis_base = ""
    if proyecto.guion_json:
        gj = proyecto.guion_json
        if isinstance(gj, str):
            try:
                import json
                gj = json.loads(gj)
            except Exception:
                gj = {}
        if isinstance(gj, dict):
            sinopsis_base = gj.get("sinopsis_contraportada") or gj.get("sinopsis_general") or gj.get("sinopsis") or ""

    if not sinopsis_base:
        sinopsis_base = proyecto.sinopsis or proyecto.premisa or ""

    sinopsis_base = str(sinopsis_base).strip()
    if len(sinopsis_base) < 15:
        raise HTTPException(
            status_code=400,
            detail="El proyecto aún no tiene una sinopsis o premisa válida (mínimo 15 caracteres). Genera primero tu sinopsis en Guionista IA o escribe manualmente la escena de portada."
        )

    # Extraer personajes oficiales del proyecto
    personajes_db = db.query(models.Personaje).filter(
        models.Personaje.id_proyecto == proyecto_id
    ).all()
    personajes_lista = []
    for p in personajes_db:
        personajes_lista.append({
            "nombre": p.nombre,
            "rol": p.rol,
            "descripcion_fisica": p.descripcion_fisica,
            "adn_visual": getattr(p, "adn_visual", None),
            "ropa_tipica": getattr(p, "ropa_tipica", None) or getattr(p, "vestimenta", None)
        })

    # Estilo visual activo (usando prefijo SDXL real sin triggers fantasma)
    asegurar_estilo_proyecto(proyecto, db)
    es_propio = (getattr(proyecto, "modo_creacion", "") == "propio")
    estilo_id = (
        getattr(proyecto, "estilo_visual", None)
        or (None if es_propio else getattr(proyecto, "estilo_legendario", None))
        or ("propio" if es_propio else "mortadela_y_salchichon")
    )
    style_tokens = obtener_prefijo_estilo_sdxl(estilo_id) or get_style_tokens(estilo_id)
    if es_propio:
        extra_sp = getattr(proyecto, "style_prompt", None) or getattr(proyecto, "system_prompt_maestro", None)
        if extra_sp and not esta_contaminado_bruguera(extra_sp):
            if extra_sp.strip().lower() not in style_tokens.lower():
                style_tokens = f"{style_tokens}, {extra_sp}" if style_tokens else extra_sp

    from services.ai_orchestrator import construir_prompt_visual_ingles
    prompt_destilado, telemetria_distil = construir_prompt_visual_ingles(
        sinopsis_es=sinopsis_base,
        estilo_tokens=style_tokens,
        tipo="cover",
        personajes=personajes_lista,
        genero=getattr(proyecto, "genero", "") or "",
        estilo_id=estilo_id,
    )

    return {
        "exito": True,
        "prompt_destilado": prompt_destilado,
        "ai_telemetry": telemetria_distil
    }


@router.post("/{proyecto_id}/generar-portada")
async def generar_portada_proyecto(
    proyecto_id: int,
    datos: GenerarPortadaRequest,
    usuario_actual: Usuario = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Genera una portada de alto impacto visual para el proyecto aplicando
    las directrices de la Firma Visual sobre el motor de difusión gráfica FreeLLMAPI (FLUX).
    Guarda el archivo resultante en 'uploads/portadas/{proyecto_id}_...png'.
    """
    proyecto = db.query(Proyecto).filter(
        Proyecto.id == proyecto_id,
        Proyecto.id_usuario == usuario_actual.id
    ).first()

    if not proyecto:
        raise HTTPException(status_code=404, detail="Proyecto no encontrado")

    if not datos.prompt or len(datos.prompt.strip()) < 15:
        raise HTTPException(
            status_code=400,
            detail="El prompt de portada debe tener al menos 15 caracteres descriptivos antes de generar."
        )

    # Mapeo de aspect ratio a dimensiones SDXL óptimas para ComfyUI Local
    ar_dims = {
        "3:4": "832x1216",
        "2:3": "832x1216",
        "9:16": "768x1344",
        "1:1": "1024x1024",
        "16:9": "1216x832",
    }
    size_str = ar_dims.get(datos.aspect_ratio, "832x1216")

    import time
    t_cover_start = time.time()

    # Destilación pura en inglés con prefijo real de estilo al PRINCIPIO absoluto
    from services.ai_orchestrator import construir_prompt_visual_ingles, MANDATORY_SUFFIX, COVER_NEGATIVE_GUARDRAILS
    from services.ai_router import generar_imagen_panel

    asegurar_estilo_proyecto(proyecto, db)
    es_propio_cov = (getattr(proyecto, "modo_creacion", "") == "propio")
    estilo_activo = (getattr(proyecto, "estilo_visual", None) or getattr(proyecto, "estilo_legendario", None) or "").strip()
    for pref in ["aleatorio_", "legendario_"]:
        estilo_activo = estilo_activo.replace(pref, "")

    prefijo_estilo_cov = obtener_prefijo_estilo_sdxl(estilo_activo)
    if not prefijo_estilo_cov and es_propio_cov:
        sp_cov = (proyecto.style_prompt or proyecto.system_prompt_maestro or "").strip()
        if sp_cov and not esta_contaminado_bruguera(sp_cov):
            prefijo_estilo_cov = sp_cov

    prompt_entrada = datos.prompt.strip()
    if "purely visual illustration" in prompt_entrada.lower() and not ai_router.contiene_espanol(prompt_entrada):
        # Normalización idempotente: elimina estilos previos/duplicados y triggers fantasma, encabezando con prefijo_estilo_cov
        prompt_destilado = normalizar_prompt_sdxl(
            prefijo_estilo=prefijo_estilo_cov or "",
            tags_sujeto="",
            cuerpo=prompt_entrada,
        )
    else:
        estilo_tokens_cov = prefijo_estilo_cov or (proyecto.style_prompt or proyecto.system_prompt_maestro or "")
        prompt_destilado, _ = construir_prompt_visual_ingles(
            sinopsis_es=prompt_entrada,
            estilo_tokens=estilo_tokens_cov,
            tipo="cover",
            genero=getattr(proyecto, "genero", "") or "",
            estilo_id=estilo_activo or None,
        )

    neg_estilo_cov = get_style_negative_tokens(estilo_activo)
    bloques_neg_cov = [b for b in (neg_estilo_cov, COVER_NEGATIVE_GUARDRAILS) if b]

    # Escudo de género en portadas: si el elenco focal es masculino y no aparece ningún personaje femenino
    # en el prompt de portada, bloquear rasgos femeninos (evita feminización en Animagine).
    import re as _re_cov
    personajes_cov = (
        db.query(models.Personaje)
        .filter(models.Personaje.id_proyecto == proyecto_id)
        .order_by(models.Personaje.id.asc())
        .all()
    )
    if personajes_cov:
        prompt_cov_low = (prompt_destilado or "").lower()
        mencionados_cov = [
            p for p in personajes_cov
            if (p.nombre or "").strip()
            and _re_cov.search(rf"\b{_re_cov.escape(p.nombre.strip())}\b", prompt_destilado or "", flags=_re_cov.IGNORECASE)
        ]
        focales_cov = mencionados_cov
        if not focales_cov:
            orden_roles_cov = {"protagonista": 0, "coprotagonista": 1, "antagonista": 2, "rival": 3, "mentor": 4, "apoyo": 5}
            focales_cov = sorted(
                personajes_cov,
                key=lambda p: orden_roles_cov.get(str(getattr(p, "rol", "") or "").lower().strip(), 9),
            )[:1]
        generos_focales_cov = [detectar_genero_personaje(p) for p in focales_cov]
        tiene_fem_en_prompt = bool(
            _re_cov.search(r"\b(?:1girl|2girls|woman|girl|female|female focus|young woman|older woman)\b", prompt_cov_low)
        )
        tiene_masc_en_prompt = bool(
            _re_cov.search(r"\b(?:1boy|2boys|man|boy|male|male focus|young man|old man|older man)\b", prompt_cov_low)
        )
        if generos_focales_cov and all(g == "male" for g in generos_focales_cov) and not tiene_fem_en_prompt:
            bloques_neg_cov.append("1girl, girl, woman, female, feminine face, breasts")
        elif generos_focales_cov and all(g == "female" for g in generos_focales_cov) and not tiene_masc_en_prompt:
            bloques_neg_cov.append("1boy, boy, man, male, beard, mustache")

    _vistos_neg_cov = set()
    _tags_neg_cov = []
    for _b_cov in bloques_neg_cov:
        for _t_cov in [t.strip() for t in (_b_cov or "").split(",") if t.strip()]:
            _low_cov = _t_cov.lower()
            if _low_cov not in _vistos_neg_cov:
                _vistos_neg_cov.add(_low_cov)
                _tags_neg_cov.append(_t_cov)
    neg_portada_final = ", ".join(_tags_neg_cov)

    # Portada siempre en workflow 'base' (nunca 'character' ni pose_node_img residual)
    res_raw = generar_imagen_panel(
        prompt=prompt_destilado,
        prompt_negativo=neg_portada_final,
        size=size_str,
        proyecto_id=proyecto_id,
        subdirectorio="portadas",
        proyecto=proyecto,
        estilo_id=estilo_activo or None,
        character_image_path=None,
        workflow_hint="base"
    )

    # Guardar en disco en uploads/portadas/
    PORTADAS_UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    nombre_archivo = f"{proyecto_id}_{uuid.uuid4().hex[:8]}_cover.png"
    ruta_disco = PORTADAS_UPLOAD_DIR / nombre_archivo
    ruta_web = f"/uploads/portadas/{nombre_archivo}"

    try:
        if isinstance(res_raw, str) and res_raw.startswith("data:image"):
            import base64
            b64_data = res_raw.split(",")[-1]
            img_bytes = base64.b64decode(b64_data)
            with open(ruta_disco, "wb") as f:
                f.write(img_bytes)
        elif isinstance(res_raw, str) and (res_raw.startswith("http://") or res_raw.startswith("https://")):
            import httpx
            with httpx.Client(timeout=30.0, follow_redirects=True) as http_client:
                r = http_client.get(res_raw)
                if r.status_code == 200:
                    with open(ruta_disco, "wb") as f:
                        f.write(r.content)
                else:
                    ruta_web = res_raw
        elif isinstance(res_raw, str) and res_raw.startswith("/uploads/"):
            ruta_web = res_raw
        elif isinstance(res_raw, str):
            ruta_web = res_raw
    except Exception as err_save:
        print(f"⚠️ Error guardando archivo local de portada: {err_save}")
        if isinstance(res_raw, str) and (res_raw.startswith("http") or res_raw.startswith("data:")):
            ruta_web = res_raw

    # Persistir URL de portada en el proyecto y guardar portada_base_url en meta.json
    proyecto.portada_url = ruta_web
    db.commit()
    db.refresh(proyecto)
    _guardar_meta_portada(proyecto_id, portada_base_url=ruta_web)

    real_img_telemetry = ai_router.get_last_image_telemetry()
    telemetria_img = {
        "provider": real_img_telemetry.get("provider", "comfyui-local"),
        "model": real_img_telemetry.get("model", os.getenv("COMFYUI_CHECKPOINT", "animagineXL40_v4Opt.safetensors")),
        "latency_ms": max(1, int((time.time() - t_cover_start) * 1000))
    }

    return {
        "exito": True,
        "portada_url": ruta_web,
        "imagen_url": ruta_web,
        "prompt_usado": prompt_destilado,
        "aspect_ratio": datos.aspect_ratio,
        "ai_telemetry": telemetria_img,
        "mensaje": "Portada oficial generada correctamente con tu Firma Visual."
    }


# ─── GENERADOR DE VIÑETAS (PANEL ART STUDIO) ────────────────────────────────

def _get_or_create_capitulo_pagina_vineta(
    db: Session,
    proyecto_id: int,
    capitulo_num: int,
    pagina_num: int,
    vineta_num: int
):
    """
    Garantiza la integridad referencial en SQLite creando al vuelo el Capitulo,
    Pagina y Vineta si no existen previamente, evitando fallos de FOREIGN KEY.
    """
    from database.models import Capitulo, Pagina, Vineta

    # 1. Capitulo
    capitulo = db.query(Capitulo).filter(
        Capitulo.id_proyecto == proyecto_id,
        Capitulo.numero == capitulo_num
    ).first()
    if not capitulo:
        capitulo = Capitulo(
            id_proyecto=proyecto_id,
            numero=capitulo_num,
            titulo=f"Capítulo {capitulo_num}",
            sinopsis=f"Capítulo {capitulo_num} de la obra."
        )
        db.add(capitulo)
        db.commit()
        db.refresh(capitulo)

    # 2. Pagina
    pagina = db.query(Pagina).filter(
        Pagina.id_capitulo == capitulo.id,
        Pagina.numero == pagina_num
    ).first()
    if not pagina:
        pagina = Pagina(
            id_capitulo=capitulo.id,
            numero=pagina_num,
            layout_template="standard"
        )
        db.add(pagina)
        db.commit()
        db.refresh(pagina)

    # 3. Vineta
    vineta = db.query(Vineta).filter(
        Vineta.id_pagina == pagina.id,
        Vineta.numero_vineta == vineta_num
    ).first()
    if not vineta:
        vineta = Vineta(
            id_pagina=pagina.id,
            numero_vineta=vineta_num,
            width=200.0,
            height=200.0
        )
        db.add(vineta)
        db.commit()
        db.refresh(vineta)

    return capitulo, pagina, vineta


def _sincronizar_guion_json_vineta(
    capitulo,
    pagina_num: int,
    vineta_num: int,
    imagen_url: str,
    prompt: str = None,
    plano: str = None,
    dialogo: str = None,
    personajes_nombres: list = None
):
    """
    Actualiza la estructura JSON de escenas/vinetas en Capitulo.guion_json
    para mantener sincronía total entre las tablas relacionales y el desglose narrativo.
    """
    import json
    guion_data = {}
    if capitulo.guion_json:
        if isinstance(capitulo.guion_json, str):
            try:
                guion_data = json.loads(capitulo.guion_json)
            except Exception:
                guion_data = {}
        elif isinstance(capitulo.guion_json, dict):
            guion_data = dict(capitulo.guion_json)

    if not isinstance(guion_data, dict):
        guion_data = {}

    escenas = guion_data.get("escenas", [])
    if not isinstance(escenas, list):
        escenas = []

    # Asegurar que existan páginas suficientes
    while len(escenas) < pagina_num:
        escenas.append({
            "numero_pagina": len(escenas) + 1,
            "tipo_layout": "standard",
            "vinetas": []
        })

    pag_idx = pagina_num - 1
    vinetas_list = escenas[pag_idx].get("vinetas", [])
    if not isinstance(vinetas_list, list):
        vinetas_list = []

    # Asegurar que existan viñetas suficientes
    while len(vinetas_list) < vineta_num:
        vinetas_list.append({
            "numero": len(vinetas_list) + 1,
            "angulo_camara": "Plano medio",
            "descripcion_visual": "",
            "dialogo": ""
        })

    vin_idx = vineta_num - 1
    vin_obj = vinetas_list[vin_idx]
    vin_obj["imagen_url"] = imagen_url
    if prompt:
        vin_obj["descripcion_visual"] = prompt
    if plano:
        vin_obj["angulo_camara"] = plano
    if dialogo is not None:
        vin_obj["dialogo"] = dialogo
    if personajes_nombres:
        vin_obj["personajes"] = personajes_nombres

    vinetas_list[vin_idx] = vin_obj
    escenas[pag_idx]["vinetas"] = vinetas_list
    guion_data["escenas"] = escenas
    capitulo.guion_json = guion_data


@router.post("/{proyecto_id}/vinetas/generar-imagen")
async def generar_imagen_vineta_panel(
    proyecto_id: int,
    datos: GenerarImagenVinetaRequest,
    usuario_actual: Usuario = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Genera la ilustración oficial de una viñeta mediante FLUX.1 Dev (FreeLLMAPI en puerto 31415),
    compilando quirúrgicamente: Firma Visual + Plano de Cámara + Anclajes Anti-Alucinación de Personajes + Descripción.
    Garantiza get_or_create relacional y sincronización simultánea en la tabla 'vinetas' y 'Capitulo.guion_json'.
    """
    proyecto = db.query(Proyecto).filter(
        Proyecto.id == proyecto_id,
        Proyecto.id_usuario == usuario_actual.id
    ).first()
    if not proyecto:
        raise HTTPException(status_code=404, detail="Proyecto no encontrado")

    if not datos.prompt or len(datos.prompt.strip()) < 15:
        raise HTTPException(
            status_code=400,
            detail="La descripción visual de la viñeta debe tener al menos 15 caracteres para generar una ilustración coherente."
        )

    # 1. Integridad relacional get_or_create
    capitulo, pagina, vineta = _get_or_create_capitulo_pagina_vineta(
        db=db,
        proyecto_id=proyecto_id,
        capitulo_num=datos.capitulo_num,
        pagina_num=datos.pagina_num,
        vineta_num=datos.vineta_num
    )

    # 2. Mapeo de Aspect Ratio a resoluciones SDXL nativas
    AR_DIMS = {
        "1:1":  "1024x1024",
        "16:9": "1216x832",
        "4:3":  "1152x896",
        "3:4":  "832x1216",
        "9:16": "768x1344",
    }
    size_str = AR_DIMS.get(datos.aspect_ratio, "1024x1024")

    # A. Mapeo doble robusto de Encuadre (datos.plano) + Ángulo / Punto de Vista (datos.angulo) a inglés SDXL
    planos_map = {
        "gran plano general (gpg)": "extreme wide establishing shot, vast landscape, full scene",
        "gran plano general": "wide establishing shot, full scene",
        "plano general (pg)": "wide establishing shot, full scene",
        "plano general (wide shot)": "wide establishing shot, full scene",
        "plano general": "wide establishing shot, full scene",
        "wide shot": "wide establishing shot, full scene",
        "plano entero (pe)": "full body shot",
        "plano entero (full shot)": "full body shot",
        "plano entero": "full body shot",
        "plano americano (3/4)": "american cowboy three-quarter shot",
        "plano americano": "american cowboy three-quarter shot",
        "plano medio (pm)": "medium shot",
        "plano medio (medium shot)": "medium shot",
        "plano medio": "medium shot",
        "plano medio corto (pmc)": "medium close-up chest-up shot",
        "plano medio corto": "medium close-up chest-up shot",
        "primer plano (pp)": "close-up shot",
        "primer plano (close-up)": "close-up shot",
        "primer plano": "close-up shot",
        "primerísimo primer plano (ppp)": "extreme close-up face shot",
        "primerisimo primer plano (ppp)": "extreme close-up face shot",
        "primerísimo primer plano": "extreme close-up face shot",
        "plano detalle (pd)": "macro detail shot",
        "plano detalle (detail shot)": "macro detail shot",
        "plano detalle": "macro detail shot",
        "vista cenital (bird's eye)": "overhead top-down shot",
        "vista cenital": "overhead top-down shot",
        "contrapicado (low angle)": "dramatic low angle shot",
        "contrapicado": "dramatic low angle shot",
        "plano holandés (dutch angle)": "dynamic tilted dutch angle shot",
        "plano holandés": "dynamic tilted dutch angle shot",
    }
    angulos_map = {
        "normal (nivel de ojos)": "",
        "normal": "",
        "objetivo": "",
        "picado": "high angle shot looking down",
        "contrapicado": "low angle shot looking up",
        "cenital (desde arriba)": "overhead bird's-eye top-down shot",
        "cenital": "overhead bird's-eye top-down shot",
        "nadir (desde abajo)": "extreme low angle worm's-eye nadir shot looking straight up",
        "nadir": "extreme low angle worm's-eye nadir shot looking straight up",
        "plano holandés (inclinado)": "dynamic tilted dutch angle shot",
        "plano holandes (inclinado)": "dynamic tilted dutch angle shot",
        "plano holandés": "dynamic tilted dutch angle shot",
        "subjetivo (pov)": "first-person POV subjective camera perspective",
        "subjetivo": "first-person POV subjective camera perspective",
        "pov": "first-person POV subjective camera perspective",
    }

    plano_camara = (datos.plano or "Plano medio").strip()
    plano_norm = plano_camara.lower()
    if plano_norm in planos_map:
        encuadre_en = planos_map[plano_norm]
    elif "gran plano general" in plano_norm or "(gpg)" in plano_norm:
        encuadre_en = "extreme wide establishing shot, vast landscape, full scene"
    elif "plano general" in plano_norm or "(pg)" in plano_norm or "wide" in plano_norm:
        encuadre_en = "wide establishing shot, full scene"
    elif "plano americano" in plano_norm or "3/4" in plano_norm:
        encuadre_en = "american cowboy three-quarter shot"
    elif "plano entero" in plano_norm or "(pe)" in plano_norm or "full shot" in plano_norm or "full body" in plano_norm:
        encuadre_en = "full body shot"
    elif "plano medio corto" in plano_norm or "(pmc)" in plano_norm:
        encuadre_en = "medium close-up chest-up shot"
    elif "primerísimo" in plano_norm or "primerisimo" in plano_norm or "(ppp)" in plano_norm:
        encuadre_en = "extreme close-up face shot"
    elif "primer plano" in plano_norm or "(pp)" in plano_norm or "close-up" in plano_norm or "closeup" in plano_norm:
        encuadre_en = "close-up shot"
    elif "detalle" in plano_norm or "(pd)" in plano_norm or "detail" in plano_norm or "macro" in plano_norm:
        encuadre_en = "macro detail shot"
    elif "cenital" in plano_norm or "bird" in plano_norm or "overhead" in plano_norm:
        encuadre_en = "overhead top-down shot"
    elif "contrapicado" in plano_norm or "low angle" in plano_norm:
        encuadre_en = "dramatic low angle shot"
    elif "holand" in plano_norm or "dutch" in plano_norm:
        encuadre_en = "dynamic tilted dutch angle shot"
    else:
        encuadre_en = "medium shot"

    angulo_raw = (getattr(datos, "angulo", None) or "").strip()
    angulo_norm = angulo_raw.lower()
    angulo_en = ""
    if angulo_norm:
        if angulo_norm in angulos_map:
            angulo_en = angulos_map[angulo_norm]
        elif "contrapicado" in angulo_norm or "low angle" in angulo_norm:
            angulo_en = "low angle shot looking up"
        elif "picado" in angulo_norm or "high angle" in angulo_norm:
            angulo_en = "high angle shot looking down"
        elif "cenital" in angulo_norm or "arriba" in angulo_norm or "overhead" in angulo_norm:
            angulo_en = "overhead bird's-eye top-down shot"
        elif "nadir" in angulo_norm or "abajo" in angulo_norm:
            angulo_en = "extreme low angle worm's-eye nadir shot looking straight up"
        elif "holand" in angulo_norm or "inclinad" in angulo_norm or "dutch" in angulo_norm:
            angulo_en = "dynamic tilted dutch angle shot"
        elif "subjetiv" in angulo_norm or "pov" in angulo_norm:
            angulo_en = "first-person POV subjective camera perspective"

    if angulo_en and angulo_en.lower() not in encuadre_en.lower():
        plano_en = f"{encuadre_en}, {angulo_en}"
    else:
        plano_en = encuadre_en

    descripcion_escena = datos.prompt.strip()

    # Detectar si la descripción menciona explícitamente cambio de ropa o desnudo para NO inyectar ropa_tipica contradictoria
    import re as _re_vineta

    def _limpiar_frases_camara(texto_en: str) -> str:
        """Elimina cualquier repetición de encuadre/ángulo de cámara dentro de descripciones de escena o personaje."""
        if not texto_en:
            return ""
        frases = [
            plano_en,
            encuadre_en,
            angulo_en,
            "overhead bird's-eye top-down shot",
            "overhead top-down shot",
            "extreme low angle worm's-eye nadir shot looking straight up",
            "first-person POV subjective camera perspective",
            "dynamic tilted dutch angle shot",
            "low angle shot looking up",
            "high angle shot looking down",
            "dramatic low angle shot",
            "extreme wide establishing shot, vast landscape, full scene",
            "wide establishing shot, full scene",
            "wide establishing shot",
            "american cowboy three-quarter shot",
            "medium close-up chest-up shot",
            "extreme close-up face shot",
            "full body shot",
            "macro detail shot",
            "close-up shot",
            "medium shot",
        ]
        res = texto_en
        for frase_cam in sorted({f.strip() for f in frases if f and f.strip()}, key=len, reverse=True):
            res = _re_vineta.sub(
                rf"(?:^|[,\.;]\s*){_re_vineta.escape(frase_cam)}(?=\s*(?:[,\.;]|$))",
                "",
                res,
                flags=_re_vineta.IGNORECASE,
            )
        return _re_vineta.sub(r"\s*,\s*,+", ", ", res).strip(" ,.;")
    omite_ropa_tipica = bool(_re_vineta.search(
        r"(cambi[aá]ndose|desnud|sin\s+ropa|en\s+ropa\s+interior|\bnude\b|\bnaked\b|\bundress)",
        descripcion_escena,
        flags=_re_vineta.IGNORECASE,
    ))
    es_primer_plano_1p = (len(datos.personajes_ids or []) == 1) and any(
        k in plano_norm
        for k in ("primer plano", "(pp)", "primerísimo", "primerisimo", "(ppp)", "close-up", "closeup")
    )

    # B. Extracción y Anclajes de Personajes Activos (ADN Visual en inglés)
    anclajes_personajes = []
    nombres_personajes = []
    personajes_activos = []  # lista de tuplas (Personaje, desc_en)
    if datos.personajes_ids:
        personajes_db = db.query(models.Personaje).filter(
            models.Personaje.id.in_(datos.personajes_ids),
            models.Personaje.id_proyecto == proyecto_id
        ).all()
        # Preservar el orden en que el usuario seleccionó los personajes
        mapa_chars = {p.id: p for p in personajes_db}
        personajes_ordenados = [mapa_chars[pid] for pid in datos.personajes_ids if pid in mapa_chars]
        for p in personajes_ordenados:
            nombres_personajes.append(p.nombre)
            # Usar adn_visual si existe; si no, limpiar descripción física
            raw_dna = (p.adn_visual or p.descripcion_fisica or "character").strip()
            # Eliminar duplicados del nombre si ya viene como prefijo en el ADN
            if raw_dna.lower().startswith(p.nombre.lower()):
                raw_dna = raw_dna[len(p.nombre):].lstrip(": -")

            if omite_ropa_tipica or es_primer_plano_1p:
                # Eliminar menciones de vestimenta de torso/piernas/botas (y en PP/PPP priorizar pelo + ojos + rasgos faciales
                # para que la emoción/expresión facial entre en la ventana prioritaria de CLIP-77)
                sin_wearing = _re_vineta.sub(
                    r",?\s*\bwearing\b[^,.;]*",
                    "",
                    raw_dna,
                    flags=_re_vineta.IGNORECASE,
                )
                patron_ropa_residual = _re_vineta.compile(
                    r"\b(blouse|blouses|shirt|shirts|dress|dresses|skirt|skirts|pinafore|apron|aprons|"
                    r"cloak|cloaks|cape|capes|tunic|tunics|robe|robes|jeans|denim|shorts|leggings|"
                    r"trousers|pants|boots|boot|shoes|sandals|sneakers|heels|stockings|socks|"
                    r"basket|baskets|jar|jars|armor|armour|breastplate|gauntlets|greaves|coat|coats|vest|jacket|"
                    r"hat|scarf|belt|collar|trim|lining|sleeves|gloves|glove|uniform|suit|sweater|turtleneck|jumpsuit|"
                    r"bag|backpack|pouch|holster|"
                    r"camisa|blusa|vestido|falda|delantal|capa|túnica|tunica|pantalones|vaqueros|botas|zapatos|guantes|cintur[oó]n|cesta|armadura|abrigo)\b",
                    flags=_re_vineta.IGNORECASE,
                )
                segmentos_limpios = []
                for seg in _re_vineta.split(r"[,;]", sin_wearing):
                    seg_trim = seg.strip(" .")
                    if not seg_trim:
                        continue
                    if patron_ropa_residual.search(seg_trim):
                        continue
                    segmentos_limpios.append(seg_trim)
                desc_personaje = ", ".join(segmentos_limpios).strip(" ,.") or "character"
            else:
                ropa_raw_char = (p.ropa_tipica or getattr(p, "vestimenta", None) or "casual clothes").strip()
                ropa = _re_vineta.sub(r"^(?:wearing|lleva|viste)\s+", "", ropa_raw_char, flags=_re_vineta.IGNORECASE).strip() or "casual clothes"
                if "wearing " in raw_dna.lower():
                    desc_personaje = raw_dna
                else:
                    desc_personaje = f"{raw_dna}, wearing {ropa}"

            # Traducción automática al inglés si contiene español (SIN pasar plano_en y protegiendo el nombre propio)
            if ai_router.contiene_espanol(desc_personaje):
                trad_char = ai_router.optimizar_descripcion_escena_con_llm(
                    texto_escena_es=desc_personaje,
                    personajes_info=[p.nombre],
                )
                if not trad_char or ai_router.contiene_espanol(trad_char):
                    trad_char = ai_router.traducir_escena_asistida(
                        trad_char or desc_personaje,
                        nombres_protegidos=[p.nombre]
                    )
                desc_personaje = _limpiar_frases_camara(
                    ai_router._limpiar_relleno_y_planos_prompt(trad_char or desc_personaje, quitar_planos=True)
                )
            # Limpieza anti-duplicado 'wearing wearing' y cualquier resto español en vestimenta
            if ai_router.contiene_espanol(desc_personaje):
                desc_personaje = ai_router.traducir_escena_asistida(desc_personaje, nombres_protegidos=[p.nombre])
            desc_personaje = _re_vineta.sub(r"\b(wearing)(?:\s+\1)+\b", r"\1", desc_personaje, flags=_re_vineta.IGNORECASE)

            # Evitar repetir el nombre del personaje dos veces dentro de su descriptor compacto
            if desc_personaje.lower().startswith(p.nombre.lower()):
                desc_personaje = desc_personaje[len(p.nombre):].lstrip(": ,-")
            desc_personaje = ai_router._sanitizar_anti_subvinetas(desc_personaje, inyectar_si_falta=False)
            # ADN sensible al encuadre: en GPG/PG elimina micro-rasgos faciales para no forzar zoom a las caras
            desc_personaje = filtrar_adn_por_encuadre(desc_personaje, plano_camara) or desc_personaje
            # En escenas de 2 personajes, acotar a los 4-5 rasgos más contrastantes para no saturar CLIP (77 tokens)
            if len(datos.personajes_ids) == 2:
                clausulas_2p = [c.strip() for c in desc_personaje.split(",") if c.strip()][:5]
                desc_personaje = ", ".join(clausulas_2p)
            max_char_desc = (
                75 if es_primer_plano_1p
                else (120 if len(datos.personajes_ids) == 1 else (76 if len(datos.personajes_ids) == 2 else 48))
            )
            if len(desc_personaje) > max_char_desc:
                desc_personaje = recortar_en_limite_palabra(desc_personaje, max_char_desc)

            anclajes_personajes.append(f"{p.nombre} ({desc_personaje})")
            personajes_activos.append((p, desc_personaje))

        # Anti-bleeding en escenas de 2 personajes (contagio de barba/edad):
        # Si uno tiene barba/bigote o es mayor y el otro es joven/sin barba, inyectar 'clean-shaven young' al segundo.
        if len(personajes_activos) == 2:
            _patron_barba_edad = _re_vineta.compile(
                r"\b(beard|bearded|mustache|moustache|white beard|gray hair|grey hair|elderly|barba|bigote|anciano|viejo|canas)\b"
                r"|(?<!-)\bold\s+(?:man|woman|captain|sailor|mentor|druid|wizard|pirate|knight|warrior|king|queen|lady|person|master|sage|figure)\b",
                flags=_re_vineta.IGNORECASE,
            )
            _patron_solo_barba = _re_vineta.compile(
                r"\b(beard|bearded|mustache|moustache|barba|bigote)\b",
                flags=_re_vineta.IGNORECASE,
            )
            ctx_p0 = f"{personajes_activos[0][0].descripcion_fisica or ''} {personajes_activos[0][0].adn_visual or ''} {personajes_activos[0][1]}"
            ctx_p1 = f"{personajes_activos[1][0].descripcion_fisica or ''} {personajes_activos[1][0].adn_visual or ''} {personajes_activos[1][1]}"
            p0_mayor_barba = bool(_patron_barba_edad.search(ctx_p0))
            p1_mayor_barba = bool(_patron_barba_edad.search(ctx_p1))
            p0_barbudo = bool(_patron_solo_barba.search(ctx_p0))
            p1_barbudo = bool(_patron_solo_barba.search(ctx_p1))

            for idx_joven, (es_otro_mayor_barba, es_propio_barbudo, es_propio_mayor) in (
                (0, (p1_mayor_barba, p0_barbudo, p0_mayor_barba)),
                (1, (p0_mayor_barba, p1_barbudo, p1_mayor_barba)),
            ):
                if es_otro_mayor_barba and not es_propio_barbudo and not es_propio_mayor:
                    p_obj, p_desc = personajes_activos[idx_joven]
                    if "clean-shaven" not in p_desc.lower():
                        nuevo_desc = f"clean-shaven young, {p_desc}" if p_desc else "clean-shaven young"
                        personajes_activos[idx_joven] = (p_obj, nuevo_desc)
                        anclajes_personajes[idx_joven] = f"{p_obj.nombre} ({nuevo_desc})"

    # C. Traducción y Condensación Semántica al Inglés preservando nombres propios y sin sub-viñetas
    asegurar_estilo_proyecto(proyecto, db)
    es_propio = (getattr(proyecto, "modo_creacion", "") == "propio")
    estilo_id = (
        getattr(proyecto, "estilo_visual", None)
        or (None if es_propio else getattr(proyecto, "estilo_legendario", None))
        or ("propio" if es_propio else "mortadela_y_salchichon")
    )
    _tok_estilo_ctx = ai_router.set_active_style_context(estilo_id)
    try:
        scene_action_en = ai_router.optimizar_descripcion_escena_con_llm(
            texto_escena_es=datos.prompt,
            personajes_info=nombres_personajes,
            plano_en=plano_en
        )
    finally:
        ai_router.reset_active_style_context(_tok_estilo_ctx)

    # Fallback de seguridad: si scene_action_en sigue en español, forzar traducción asistida protegiendo nombres propios
    if ai_router.contiene_espanol(scene_action_en):
        scene_action_en = ai_router.traducir_escena_asistida(
            scene_action_en,
            nombres_protegidos=nombres_personajes
        )
    scene_action_en = ai_router._limpiar_relleno_y_planos_prompt(scene_action_en, quitar_planos=True)
    scene_action_en = _limpiar_frases_camara(scene_action_en)
    scene_action_en = ai_router._sanitizar_anti_subvinetas(scene_action_en, inyectar_si_falta=False)

    # D. Inyección de Tokens de la Biblia de Estilos (prefijo SDXL real sin triggers fantasma) sin etiquetas de split-panel
    from services.ai_orchestrator import (
        purgar_fotorrealismo_si_2d,
        _purgar_palabras_meta_camara,
        sanitizar_estilo_occidental_si_aplica,
    )
    from services.image_generator import ESTILOS_GRUPO_ANIME
    scene_action_en = _purgar_palabras_meta_camara(scene_action_en)
    scene_action_en = sanitizar_estilo_occidental_si_aplica(scene_action_en, estilo_id=estilo_id)
    estilo_id_limpio = (estilo_id or "").replace("legendario_", "").replace("aleatorio_", "").strip().lower()
    es_estilo_animagine = estilo_id_limpio in ESTILOS_GRUPO_ANIME
    scene_action_en = purgar_fotorrealismo_si_2d(scene_action_en, estilo_id=estilo_id)
    style_tokens = obtener_prefijo_estilo_sdxl(estilo_id) or get_style_tokens(estilo_id)
    if es_propio:
        extra_sp = getattr(proyecto, "style_prompt", None) or getattr(proyecto, "system_prompt_maestro", None)
        if extra_sp and not esta_contaminado_bruguera(extra_sp):
            if extra_sp.strip().lower() not in style_tokens.lower():
                style_tokens = f"{style_tokens}, {extra_sp}" if style_tokens else extra_sp
    # Purgar triggers fantasma si hubiera alguno residual
    style_tokens = ", ".join(
        s.strip()
        for s in (style_tokens or "").split(",")
        if s.strip() and not es_trigger_fantasma_estilo(s.strip(), estilo_id)
    )
    # Sanitizar split-panel en style_tokens; en Animagine reservamos 'single scene illustration, full bleed' para el cierre del prompt
    style_tokens = ai_router._sanitizar_anti_subvinetas(style_tokens, inyectar_si_falta=(not es_estilo_animagine))

    # D2. Motor Iceberg Parte 1 (Bloqueo estricto de número de personajes), Escudo de Género/Edad y Parte 2 (Proporciones adultas)
    from data.style_bibles import (
        es_personaje_mayor_o_anciano,
        MALE_ONLY_PANEL_NEGATIVE,
        FEMALE_ONLY_PANEL_NEGATIVE,
        ELDERLY_MALE_SUBJECT_PREFIX,
    )
    bloque_conteo = ""
    bloques_neg_vineta = [
        "giant floating head, disembodied head in sky, montage, split panel, diagonal split, black divider bar, multiple views, "
        "camera, holding camera, photographer, tripod"
    ]
    neg_estilo_vineta = get_style_negative_tokens(estilo_id)
    if neg_estilo_vineta:
        bloques_neg_vineta.append(neg_estilo_vineta)
    n_personajes = len(personajes_activos)
    generos_activos = [detectar_genero_personaje(p_obj, desc_en) for p_obj, desc_en in personajes_activos]

    # Escudo de género en NEGATIVO ICEBERG (solo masculino -> bloquear rasgos femeninos; solo femenino -> bloquear masculinos)
    if n_personajes >= 1:
        if all(g == "male" for g in generos_activos):
            bloques_neg_vineta.append(MALE_ONLY_PANEL_NEGATIVE)
        elif all(g == "female" for g in generos_activos):
            bloques_neg_vineta.append(FEMALE_ONLY_PANEL_NEGATIVE)

    if n_personajes == 1:
        char_obj, char_desc_en = personajes_activos[0]
        genero_char = generos_activos[0]
        es_anciano_masc = (genero_char == "male") and es_personaje_mayor_o_anciano(char_obj, char_desc_en)
        es_gpg_pg_conteo = any(
            k in plano_norm
            for k in ("gran plano general", "(gpg)", "plano general", "(pg)", "wide", "panorámic", "panoramic")
        )
        pref_anciano_1p = "old man, elderly male" if es_gpg_pg_conteo else ELDERLY_MALE_SUBJECT_PREFIX
        if es_estilo_animagine:
            if genero_char == "female":
                bloque_conteo = "1girl, solo"
            elif es_anciano_masc:
                bloque_conteo = f"{pref_anciano_1p}, solo"
            elif genero_char == "male":
                bloque_conteo = "1boy, solo"
            else:
                bloque_conteo = "solo"
        else:
            if genero_char == "female":
                bloque_conteo = "1girl, solo, single character"
            elif es_anciano_masc:
                bloque_conteo = f"{pref_anciano_1p}, solo, single character"
            elif genero_char == "male":
                bloque_conteo = "1boy, solo, single character"
            else:
                bloque_conteo = "solo, single character"

        menciona_grupo_o_abrazo = bool(_re_vineta.search(
            r"\b(multitud|crowd|guardias|abrazo)\b",
            descripcion_escena,
            flags=_re_vineta.IGNORECASE,
        ))
        if not menciona_grupo_o_abrazo:
            bloques_neg_vineta.append(SOLO_ANTI_CLONE_NEGATIVE)
    elif n_personajes == 2:
        g1, g2 = generos_activos[0], generos_activos[1]
        if {g1, g2} == {"male", "female"}:
            bloque_conteo = "1boy and 1girl, two characters standing apart, left and right"
        elif g1 == "male" and g2 == "male":
            bloque_conteo = "2boys, two characters standing apart, left and right"
        elif g1 == "female" and g2 == "female":
            bloque_conteo = "2girls, two characters standing apart, left and right"
        else:
            bloque_conteo = "2 people, two characters standing apart, left and right"
        bloques_neg_vineta.append(PAIR_ANTI_CLONE_NEGATIVE)
        _barba_re = _re_vineta.compile(
            r"\b(?:beard|bearded|mustache|moustache|barba|bigote)\b",
            flags=_re_vineta.IGNORECASE,
        )
        alguno_tiene_barba = any(
            bool(_barba_re.search(" ".join(
                str(x) for x in (
                    getattr(p_obj, "descripcion_fisica", None) or "",
                    getattr(p_obj, "adn_visual", None) or "",
                    d_en or "",
                ) if x
            )))
            for p_obj, d_en in personajes_activos
        )
        neg_par_2p = (
            "solo, single person, color bleeding, swapped hair colors, identical faces, swapped clothes, twin faces, cloned characters, "
            "split screen, split panel, dividing line, vertical divider, comic gutter, two panels, collage"
            if alguno_tiene_barba
            else (
                "solo, single person, color bleeding, swapped hair colors, identical faces, swapped clothes, shared beard, twin faces, cloned characters, "
                "split screen, split panel, dividing line, vertical divider, comic gutter, two panels, collage"
            )
        )
        bloques_neg_vineta.append(neg_par_2p)

    es_plano_general_neg = any(
        k in plano_norm
        for k in ("gran plano general", "(gpg)", "plano general", "(pg)", "wide", "panorámic", "panoramic")
    )
    if es_plano_general_neg:
        bloques_neg_vineta.append("close-up, portrait, headshot, cropped faces, tight framing")

    es_plano_pe_pa = any(k in plano_norm for k in (
        "plano entero", "(pe)", "full shot", "full body",
        "plano americano", "(pa)", "3/4",
    ))
    es_plano_cuerpo = (
        es_plano_pe_pa
        or any(k in plano_norm for k in ("plano general", "(pg)", "(gpg)", "wide"))
        or (
            datos.aspect_ratio == "3:4"
            and not any(k in plano_norm for k in ("primerísimo", "primerisimo", "(ppp)", "detalle", "(pd)", "macro"))
        )
    )
    bloque_proporciones = ""
    if not es_estilo_caricatura_o_chibi(estilo_id):
        if es_estilo_animagine:
            # Animagine XL ya mantiene proporciones correctas: usar solo 'adult proportions' en PE/PA (nunca en PP/PM)
            if es_plano_pe_pa:
                bloque_proporciones = "adult proportions"
                bloques_neg_vineta.append(ADULT_PROPORTIONS_NEGATIVE)
        elif es_plano_cuerpo:
            bloque_proporciones = ADULT_PROPORTIONS_POSITIVE
            bloques_neg_vineta.append(ADULT_PROPORTIONS_NEGATIVE)

    # Deduplicar cláusulas del NEGATIVO ICEBERG preservando orden (evita repetir giant floating head, etc.)
    _vistos_neg_vin = set()
    _tags_neg_unicos = []
    for _bloque_n in bloques_neg_vineta:
        for _tag_n in [t.strip() for t in (_bloque_n or "").split(",") if t.strip()]:
            _low_n = _tag_n.lower()
            if _low_n not in _vistos_neg_vin:
                _vistos_neg_vin.add(_low_n)
                _tags_neg_unicos.append(_tag_n)
    prompt_negativo_vineta = ", ".join(_tags_neg_unicos) if _tags_neg_unicos else None

    # Nivel 2A (1 personaje), Nivel 2B (2 personajes con attn_mask regional) y Nivel 2C (texto regional):
    # Activar SOLO si el encuadre NO es Gran Plano General (GPG) ni Plano General (PG) ni Plano Detalle (PD)
    # y los personajes tienen retrato oficial real en disco bajo `uploads/`.
    def _avatar_real_en_uploads(char_obj) -> Optional[str]:
        raw_av = (getattr(char_obj, "avatar_url", None) or "").strip()
        if not raw_av or "uploads/" not in raw_av.replace("\\", "/").lower():
            return None
        cand_a = Path(raw_av.lstrip("/"))
        cand_b = Path("backend") / raw_av.lstrip("/")
        if (cand_a.exists() and cand_a.is_file()) or (cand_b.exists() and cand_b.is_file()):
            return raw_av
        return None

    char_img_path = None
    face_ref_path = None
    face_ref_personaje_id = None
    face_refs_regional = None
    es_encuadre_compatible_face = (not es_plano_general_neg) and not any(
        k in plano_norm for k in ("plano detalle", "(pd)", "macro")
    )
    if es_encuadre_compatible_face:
        if len(personajes_activos) == 1:
            primer_char = personajes_activos[0][0]
            av1 = _avatar_real_en_uploads(primer_char)
            if av1:
                face_ref_path = av1
                face_ref_personaje_id = primer_char.id
        elif len(personajes_activos) == 2:
            char1 = personajes_activos[0][0]
            char2 = personajes_activos[1][0]
            av1 = _avatar_real_en_uploads(char1)
            av2 = _avatar_real_en_uploads(char2)
            if av1 and av2:
                face_refs_regional = [(av1, char1.id), (av2, char2.id)]

    # Nivel 2C (`regional_prompts`): en Animagine activar SIEMPRE con 2 personajes en encuadre compatible
    # (sin plus-face); en otros checkpoints activar cuando haya 2 retratos oficiales en disco.
    # Omitimos los anclajes de personajes del prompt base solo cuando hay 2 retratos regionales en disco;
    # si aún no hay retratos en disco, mantenemos `On the left: ... | On the right: ...` también en el base.
    tiene_regional_prompts_2p = bool(
        len(personajes_activos) == 2
        and es_encuadre_compatible_face
        and (es_estilo_animagine or (face_refs_regional and len(face_refs_regional) == 2))
    )
    es_regional_2p_activo = bool(
        len(personajes_activos) == 2 and face_refs_regional and len(face_refs_regional) == 2
    )
    regional_prompts = None
    if tiene_regional_prompts_2p:
        # Nivel 2C: construir prompts exclusivos [prompt_p1, prompt_p2] para ConditioningSetMask
        # evitando que los rasgos de pelo/ropa de un personaje contaminen al otro en CLIP global.
        tags_estilo_breve = [
            s.strip()
            for s in (style_tokens or "").split(",")
            if s.strip() and "single continuous full-bleed" not in s.lower()
        ][:3]
        style_prefix_breve = ", ".join(tags_estilo_breve)
        if len(style_prefix_breve) > 110:
            style_prefix_breve = recortar_en_limite_palabra(style_prefix_breve, 110)

        regional_prompts = []
        es_encuadre_amplio_reg = es_plano_pe_pa or es_plano_general_neg
        es_escena_mixta_2p = len(generos_activos) == 2 and set(generos_activos) == {"male", "female"}
        _barba_reg_re = _re_vineta.compile(
            r"\b(?:beard|bearded|mustache|moustache|barba|bigote)\b",
            flags=_re_vineta.IGNORECASE,
        )
        for p_reg, desc_reg in personajes_activos:
            g_reg = detectar_genero_personaje(p_reg, desc_reg)
            es_anciano_reg = (g_reg == "male") and es_personaje_mayor_o_anciano(p_reg, desc_reg)
            # NUNCA incluir la palabra 'solo' ni 'single character' en regional_prompts de 2 personajes
            # (en Animagine XL 4.0 'solo' anula '2boys' y colapsa la viñeta a 1 solo personaje).
            # En PE/PA/PG usar 'old man, elderly male' SIN 'mature angular face' para evitar zoom facial.
            # En escenas mixtas (1boy and 1girl), blindar al hombre mayor con 'masculine' (y 'bearded' si lleva barba).
            if g_reg == "female":
                tag_gen_reg = "1girl"
            elif es_anciano_reg:
                base_anciano_reg = "old man, elderly male" if es_encuadre_amplio_reg else ELDERLY_MALE_SUBJECT_PREFIX
                if es_escena_mixta_2p:
                    texto_barba_reg = " ".join(
                        str(x) for x in (
                            getattr(p_reg, "descripcion_fisica", None) or "",
                            getattr(p_reg, "adn_visual", None) or "",
                            desc_reg or "",
                        ) if x
                    )
                    tiene_barba_reg = bool(_barba_reg_re.search(texto_barba_reg))
                    tag_gen_reg = f"{base_anciano_reg}, masculine, bearded" if tiene_barba_reg else f"{base_anciano_reg}, masculine"
                else:
                    tag_gen_reg = base_anciano_reg
            elif g_reg == "male":
                tag_gen_reg = "1boy"
            else:
                tag_gen_reg = "character"
            desc_reg_clean = purgar_fotorrealismo_si_2d(desc_reg, estilo_id=estilo_id)
            desc_reg_clean = _re_vineta.sub(
                r"\b(?:solo|single\s+character|single\s+person)\b",
                "",
                desc_reg_clean,
                flags=_re_vineta.IGNORECASE,
            )
            desc_reg_clean = _re_vineta.sub(r"\s*,\s*,+", ", ", desc_reg_clean).strip(" ,.")
            partes_reg = [x for x in (style_prefix_breve, tag_gen_reg, desc_reg_clean) if x and x.strip()]
            prompt_p_reg = ", ".join(partes_reg).strip(" ,.")
            if len(prompt_p_reg) > 300:
                prompt_p_reg = recortar_en_limite_palabra(prompt_p_reg, 300)
            regional_prompts.append(prompt_p_reg)
    elif n_personajes >= 2:
        # En escenas multi-personaje sin regional_prompts, reforzar también a personajes masculinos ancianos en su anclaje
        for idx_anc, (p_anc, desc_anc) in enumerate(personajes_activos):
            if generos_activos[idx_anc] == "male" and es_personaje_mayor_o_anciano(p_anc, desc_anc):
                if "elderly male" not in desc_anc.lower():
                    nuevo_desc_anc = f"{ELDERLY_MALE_SUBJECT_PREFIX}, {desc_anc}" if desc_anc else ELDERLY_MALE_SUBJECT_PREFIX
                    personajes_activos[idx_anc] = (p_anc, nuevo_desc_anc)
                    anclajes_personajes[idx_anc] = f"{p_anc.nombre} ({nuevo_desc_anc})"

    # Balanceo estricto de presupuesto CLIP SDXL en modo local (<= 640 chars) preservando
    # SIEMPRE `style_tokens` completos y el bloque de personajes sin recortarlos al final.
    es_modo_local = (ai_router.get_ai_provider_mode() == "local")
    limite_longitud = 640 if es_modo_local else 1800

    def _construir_bloque_personajes(anclajes_lista: list, accion_txt: str) -> str:
        if not anclajes_lista:
            return ""
        if len(anclajes_lista) == 1:
            # En viñetas de 1 personaje evitar el prefijo redundante 'Characters in panel:' para ahorrar tokens CLIP
            return anclajes_lista[0]
        accion_low = (accion_txt or "").lower()
        tiene_pos = any(sp in accion_low for sp in [
            "on the left", "in the center", "on the right", "to the left", "to the right", "in the middle"
        ])
        if tiene_pos:
            return f"Characters in panel: {'; '.join(anclajes_lista)}"
        if len(anclajes_lista) == 2:
            return (
                f"single unified scene, two characters together in frame, "
                f"On the left: {anclajes_lista[0]} | On the right: {anclajes_lista[1]}"
            )
        posiciones = ["On the left", "In the center", "On the right"]
        bloque_pos = []
        for idx_p, anch_p in enumerate(anclajes_lista):
            pos = posiciones[idx_p] if idx_p < len(posiciones) else f"Character {idx_p+1}"
            bloque_pos.append(f"{pos}: {anch_p}")
        return f"Characters in panel: {'. '.join(bloque_pos)}"

    if es_modo_local:
        # 1. Calcular presupuesto disponible tras los bloques fijos intocables (style_tokens + conteo + plano)
        anclajes_para_base = [] if es_regional_2p_activo else anclajes_personajes
        bloque_pers_preview = (
            "single unified scene, two characters together in frame"
            if es_regional_2p_activo
            else _construir_bloque_personajes(anclajes_para_base, scene_action_en)
        )
        fijos_base = (
            len(style_tokens)
            + (len(bloque_conteo) + 2 if bloque_conteo else 0)
            + (len(plano_en) + 2 if plano_en else 0)
            + (len(bloque_proporciones) + 2 if bloque_proporciones else 0)
            + (38 if "single scene illustration" not in (style_tokens or "").lower() else 0)
            + 10
        )

        # 2. Si el conjunto excede 640 chars, compactar primero descripciones secundarias de personajes y luego escena
        if fijos_base + len(scene_action_en) + len(bloque_pers_preview) > limite_longitud:
            # Reservar espacio íntegro para los personajes (mínimo 90 chars si hay personajes en base)
            if anclajes_para_base:
                espacio_para_escena_y_chars = max(120, limite_longitud - fijos_base)
                # Si la escena es muy larga, acotar escena dejando margen real para el bloque de personajes
                max_action_din = max(110, espacio_para_escena_y_chars - min(len(bloque_pers_preview), 210))
                if len(scene_action_en) > max_action_din:
                    scene_action_en = recortar_en_limite_palabra(scene_action_en, max_action_din)
                # Ajustar limpiamente los descriptores de personajes al hueco exacto restante (sin cortar style_tokens ni palabras)
                espacio_chars = max(60, limite_longitud - fijos_base - len(scene_action_en) - 70)
                por_personaje = max(28, espacio_chars // len(anclajes_para_base))
                anclajes_recortados = []
                for anch in anclajes_para_base:
                    if len(anch) > por_personaje:
                        rec = recortar_en_limite_palabra(anch, por_personaje)
                        anclajes_recortados.append(rec)
                    else:
                        anclajes_recortados.append(anch)
                anclajes_personajes = anclajes_recortados
                # Re-verificar longitud total tras compactar personajes; si aún rebasa, acotar escena y personajes sin perder el bloque
                bloque_pers_post = _construir_bloque_personajes(anclajes_personajes, scene_action_en)
                sobrante = (fijos_base + len(scene_action_en) + len(bloque_pers_post) + 4) - limite_longitud
                if sobrante > 0 and len(scene_action_en) > 45:
                    nuevo_max_act = max(45, len(scene_action_en) - sobrante - 4)
                    scene_action_en = recortar_en_limite_palabra(scene_action_en, nuevo_max_act)
                bloque_pers_post2 = _construir_bloque_personajes(anclajes_personajes, scene_action_en)
                sobrante2 = (fijos_base + len(scene_action_en) + len(bloque_pers_post2) + 4) - limite_longitud
                if sobrante2 > 0 and anclajes_personajes:
                    overhead_pers = len(bloque_pers_post2) - sum(len(a) for a in anclajes_personajes)
                    hueco_anclajes = max(len(anclajes_personajes) * 14, limite_longitud - fijos_base - len(scene_action_en) - overhead_pers - 4)
                    por_p_final = max(14, hueco_anclajes // len(anclajes_personajes))
                    anclajes_personajes = [
                        recortar_en_limite_palabra(a, por_p_final) if len(a) > por_p_final else a
                        for a in anclajes_personajes
                    ]
            else:
                extra_reg = (len(bloque_pers_preview) + 2) if es_regional_2p_activo else 0
                max_action_solo = max(100, limite_longitud - fijos_base - extra_reg - 6)
                if len(scene_action_en) > max_action_solo:
                    scene_action_en = recortar_en_limite_palabra(scene_action_en, max_action_solo)

    # E. Semilla Coordinada numérica para KSampler (NO inyectar como texto en el prompt)
    seed_final = datos.seed if datos.seed is not None else ((proyecto_id * 1000) + (datos.pagina_num * 100) + datos.vineta_num)

    # F. Ensamblado Maestro SDXL CLIP:
    # - En modo 1 personaje (prioridad 77 tokens CLIP):
    #   <style_tokens compactos>, <1boy/1girl, solo>, <Nombre + color de pelo + prenda clave>, <acción y escenario>, <encuadre corto>
    # - En modo regional 2P (Nivel 2C): `prompt_escena_base` lleva estilo + encuadre + escena/acción general
    #   SIN listar ahí los rasgos de ropa/pelo de cada personaje (van exclusivos en `regional_prompts`).
    # - En modo estándar (0 o 2+ personajes sin regional): Estilo -> Conteo -> Plano -> Proporciones -> Acción -> Personajes.
    es_un_personaje_clip = (n_personajes == 1 and not es_regional_2p_activo and len(anclajes_personajes) == 1)
    partes_prompt = []
    if es_un_personaje_clip:
        if style_tokens:
            partes_prompt.append(style_tokens.rstrip("., "))
        if bloque_conteo:
            partes_prompt.append(bloque_conteo)
        partes_prompt.append(anclajes_personajes[0].rstrip("., "))
        if scene_action_en.strip():
            partes_prompt.append(scene_action_en.rstrip("., "))
        if plano_en:
            partes_prompt.append(plano_en.rstrip("., "))
        if bloque_proporciones:
            partes_prompt.append(bloque_proporciones.rstrip("., "))
    else:
        if style_tokens:
            partes_prompt.append(style_tokens.rstrip('.'))
        if bloque_conteo:
            partes_prompt.append(bloque_conteo)

        partes_prompt.append(plano_en)
        if bloque_proporciones:
            partes_prompt.append(bloque_proporciones)
        if es_regional_2p_activo:
            partes_prompt.append("single unified scene, two characters together in frame")
        partes_prompt.append(scene_action_en.rstrip('.'))

        if not es_regional_2p_activo:
            bloque_personajes_final = _construir_bloque_personajes(anclajes_personajes, scene_action_en)
            if bloque_personajes_final:
                partes_prompt.append(bloque_personajes_final)

    # Supresión de sombreado realista solo para estilos planos / escuela Bruguera
    plano_camara_lower = plano_camara.lower()
    es_estilo_plano_bruguera = any(k in (estilo_id or "").lower() for k in ["mortadela", "superperez", "bruguera"])
    if es_estilo_plano_bruguera and any(k in plano_camara_lower for k in ["medio", "primer", "medium", "close-up", "closeup"]):
        partes_prompt.append("clean 2D flat colors, no cross-hatching, single scene illustration, full bleed")

    # Restaurar 'single scene illustration, full bleed' en todas las viñetas (al cierre en Animagine para no desplazar CLIP-77)
    prompt_pre_bleed = " ".join(partes_prompt).lower()
    if "single scene illustration" not in prompt_pre_bleed:
        partes_prompt.append("single scene illustration, full bleed")

    separador_prompt = ", " if es_un_personaje_clip else ". "
    prompt_ensamblado = separador_prompt.join([p.strip() for p in partes_prompt if p.strip()]) + "."
    prompt_ensamblado = _purgar_palabras_meta_camara(prompt_ensamblado)
    prompt_ensamblado = purgar_fotorrealismo_si_2d(prompt_ensamblado, estilo_id=estilo_id)
    prompt_ensamblado = sanitizar_estilo_occidental_si_aplica(prompt_ensamblado, estilo_id=estilo_id)
    if not prompt_ensamblado.endswith("."):
        prompt_ensamblado += "."

    # G. Guardrail Estricto de Longitud (<= 640 chars en modo local; 1800 en cloud)
    prompt_final = asegurar_longitud_prompt(prompt_ensamblado, limite_max=limite_longitud)

    # H. Auditoría en Terminal y Persistencia
    print("\n" + "="*70)
    print(f">>> [FLUX.1 INFERENCE] PROMPT FINAL COMPILADO (Longitud: {len(prompt_final)} chars):")
    print(prompt_final)
    print(f">>> ESTILO ACTIVO: {estilo_id} | SEED: {seed_final} | PERSONAJES: {nombres_personajes}")
    if regional_prompts:
        print(f">>> REGIONAL PROMPTS (Nivel 2C): LEFT='{regional_prompts[0]}' | RIGHT='{regional_prompts[1]}'")
    if prompt_negativo_vineta:
        print(f">>> NEGATIVO ICEBERG: {prompt_negativo_vineta}")
    print("="*70 + "\n")
    logger.info(f">>> [FLUX.1 INFERENCE] PROMPT FINAL COMPILADO (Longitud: {len(prompt_final)} chars):\n{prompt_final}")

    # 5. Persistir prompt compilado y metadatos de auditoría antes de invocar la inferencia
    vineta.prompt_usado = prompt_final
    vineta.plano = plano_camara
    vineta.descripcion_escena = descripcion_escena
    if datos.dialogo is not None:
        vineta.dialogo = datos.dialogo
    db.commit()

    pose_id = getattr(datos, "pose_id", None)
    controlnet_mode_raw = getattr(datos, "controlnet_mode", "openpose")
    controlnet_mode = controlnet_mode_raw or "openpose"
    sin_controlnet_activo = (not pose_id) or (
        str(controlnet_mode_raw or "").strip().lower() in ("none", "disabled", "")
    )
    workflow_hint_vineta = "facedetailer" if sin_controlnet_activo else "controlnet"

    # 6. Generación con motor gráfico local ComfyUI y telemetría blindada
    import time
    t_start = time.time()

    try:
        t_cover_start = time.time()
        res_raw = ai_router.generar_imagen_panel(
            prompt=prompt_final,
            size=size_str,
            proyecto_id=proyecto_id,
            seed=seed_final,
            subdirectorio="vinetas",
            proyecto=proyecto,
            estilo_id=estilo_id,
            character_image_path=char_img_path,
            pose_path=pose_id,
            controlnet_mode=controlnet_mode,
            workflow_hint=workflow_hint_vineta,
            num_personajes=len(datos.personajes_ids or []),
            lora_strength_override=getattr(datos, "lora_strength_override", None),
            prompt_negativo=prompt_negativo_vineta,
            face_ref_path=face_ref_path,
            face_ref_personaje_id=face_ref_personaje_id,
            face_refs_regional=face_refs_regional,
            regional_prompts=regional_prompts,
            encuadre=plano_camara,
        )
        latency_ms = max(1, int((time.time() - t_start) * 1000))
        real_vin_telemetry = ai_router.get_last_image_telemetry()
        telemetria_img = {
            "provider": real_vin_telemetry.get("provider", "comfyui-local"),
            "model": real_vin_telemetry.get("model", os.getenv("COMFYUI_CHECKPOINT", "animagineXL40_v4Opt.safetensors")),
            "latency_ms": latency_ms
        }
    except HTTPException as http_exc:
        msg = http_exc.detail if isinstance(http_exc.detail, str) else str(http_exc.detail)
        raise HTTPException(
            status_code=http_exc.status_code,
            detail={
                "mensaje": msg,
                "detail": msg,
                "prompt_usado": prompt_final
            }
        )
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "mensaje": str(exc),
                "detail": str(exc),
                "prompt_usado": prompt_final
            }
        )

    # 7. Almacenar localmente en uploads/vinetas/
    VINETAS_UPLOAD_DIR = Path("uploads/vinetas")
    VINETAS_UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    nombre_archivo = f"{proyecto_id}_c{datos.capitulo_num}_p{datos.pagina_num}_v{datos.vineta_num}_{uuid.uuid4().hex[:8]}.png"
    ruta_disco = VINETAS_UPLOAD_DIR / nombre_archivo
    ruta_web = f"/uploads/vinetas/{nombre_archivo}"

    try:
        if isinstance(res_raw, str) and res_raw.startswith("data:image"):
            import base64
            b64_data = res_raw.split(",")[-1]
            img_bytes = base64.b64decode(b64_data)
            with open(ruta_disco, "wb") as f:
                f.write(img_bytes)
        elif isinstance(res_raw, str) and (res_raw.startswith("http://") or res_raw.startswith("https://")):
            import httpx
            with httpx.Client(timeout=30.0, follow_redirects=True) as http_client:
                r = http_client.get(res_raw)
                if r.status_code == 200:
                    with open(ruta_disco, "wb") as f:
                        f.write(r.content)
                else:
                    ruta_web = res_raw
        elif isinstance(res_raw, str) and res_raw.startswith("/uploads/vinetas/"):
            ruta_web = res_raw
        elif isinstance(res_raw, str) and res_raw.startswith("/uploads/"):
            origen = Path(res_raw.lstrip("/"))
            if origen.exists():
                shutil.copyfile(origen, ruta_disco)
            else:
                ruta_web = res_raw
        elif isinstance(res_raw, str):
            ruta_web = res_raw
    except Exception as err_save:
        print(f"⚠️ Error guardando archivo local de viñeta: {err_save}")
        if isinstance(res_raw, str):
            ruta_web = res_raw

    # 7. Persistir simultáneamente en la tabla 'vinetas' y en 'Capitulo.guion_json'
    vineta.imagen_url = ruta_web
    vineta.prompt_usado = prompt_final
    vineta.plano = plano_camara
    vineta.descripcion_escena = descripcion_escena
    if datos.dialogo is not None:
        vineta.dialogo = datos.dialogo

    _sincronizar_guion_json_vineta(
        capitulo=capitulo,
        pagina_num=datos.pagina_num,
        vineta_num=datos.vineta_num,
        imagen_url=ruta_web,
        prompt=descripcion_escena,
        plano=plano_camara,
        dialogo=datos.dialogo,
        personajes_nombres=nombres_personajes
    )

    from sqlalchemy.orm.attributes import flag_modified
    flag_modified(capitulo, "guion_json")

    db.commit()
    db.refresh(vineta)
    db.refresh(capitulo)

    return {
        "status": "ok",
        "exito": True,
        "imagen_url": ruta_web,
        "prompt_usado": prompt_final,
        "aspect_ratio": datos.aspect_ratio,
        "capitulo_num": datos.capitulo_num,
        "pagina_num": datos.pagina_num,
        "vineta_num": datos.vineta_num,
        "plano": plano_camara,
        "seed": seed_final,
        "vineta_id": vineta.id,
        "ai_telemetry": telemetria_img
    }


@router.patch("/{proyecto_id}/vinetas/guardar")
async def guardar_vineta_datos(
    proyecto_id: int,
    datos: GuardarVinetaRequest,
    usuario_actual: Usuario = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Guarda o actualiza manualmente la imagen o metadatos de una viñeta."""
    proyecto = db.query(Proyecto).filter(
        Proyecto.id == proyecto_id,
        Proyecto.id_usuario == usuario_actual.id
    ).first()
    if not proyecto:
        raise HTTPException(status_code=404, detail="Proyecto no encontrado")

    capitulo, pagina, vineta = _get_or_create_capitulo_pagina_vineta(
        db=db,
        proyecto_id=proyecto_id,
        capitulo_num=datos.capitulo_num,
        pagina_num=datos.pagina_num,
        vineta_num=datos.vineta_num
    )

    if datos.imagen_url is not None:
        vineta.imagen_url = datos.imagen_url
    if datos.prompt is not None:
        vineta.descripcion_escena = datos.prompt
    if datos.plano is not None:
        vineta.plano = datos.plano
    if datos.dialogo is not None:
        vineta.dialogo = datos.dialogo

    _sincronizar_guion_json_vineta(
        capitulo=capitulo,
        pagina_num=datos.pagina_num,
        vineta_num=datos.vineta_num,
        imagen_url=datos.imagen_url or vineta.imagen_url,
        prompt=datos.prompt or vineta.descripcion_escena,
        plano=datos.plano or vineta.plano,
        dialogo=datos.dialogo or vineta.dialogo
    )

    from sqlalchemy.orm.attributes import flag_modified
    flag_modified(capitulo, "guion_json")

    db.commit()
    db.refresh(vineta)
    db.refresh(capitulo)

    return {
        "exito": True,
        "mensaje": "Viñeta guardada y sincronizada correctamente",
        "vineta_id": vineta.id,
        "imagen_url": vineta.imagen_url
    }


@router.get("/{proyecto_id}/vinetas")
async def listar_vinetas_proyecto(
    proyecto_id: int,
    usuario_actual: Usuario = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Lista todas las viñetas generadas del proyecto con referencias relacionales."""
    from database.models import Capitulo, Pagina, Vineta

    proyecto = db.query(Proyecto).filter(
        Proyecto.id == proyecto_id,
        Proyecto.id_usuario == usuario_actual.id
    ).first()
    if not proyecto:
        raise HTTPException(status_code=404, detail="Proyecto no encontrado")

    vinetas = (
        db.query(
            Vineta,
            Pagina.numero.label("pagina_num"),
            Capitulo.numero.label("capitulo_num"),
            Capitulo.id.label("capitulo_id"),
        )
        .join(Pagina, Vineta.id_pagina == Pagina.id)
        .join(Capitulo, Pagina.id_capitulo == Capitulo.id)
        .filter(Capitulo.id_proyecto == proyecto_id)
        .order_by(Capitulo.numero, Pagina.numero, Vineta.numero_vineta)
        .all()
    )

    resultado = []
    for vin, pag_num, cap_num, cap_id in vinetas:
        resultado.append({
            "id": vin.id,
            "proyecto_id": proyecto_id,
            "capitulo_id": cap_id,
            "capitulo_num": cap_num,
            "pagina_num": pag_num,
            "vineta_num": vin.numero_vineta or 1,
            "plano": vin.plano,
            "descripcion_escena": vin.descripcion_escena,
            "dialogo": vin.dialogo,
            "imagen_url": vin.imagen_url,
            "prompt_usado": vin.prompt_usado
        })

    return resultado


def _asegurar_estructura_guion_json(capitulo, pagina_num: int, vineta_num: int = 1):
    """
    Asegura que Capitulo.guion_json contenga al menos `pagina_num` escenas y que la página
    tenga al menos `vineta_num` viñetas sin sobrescribir imágenes ni descripciones existentes.
    """
    import json
    guion_data = {}
    if capitulo.guion_json:
        if isinstance(capitulo.guion_json, str):
            try:
                guion_data = json.loads(capitulo.guion_json)
            except Exception:
                guion_data = {}
        elif isinstance(capitulo.guion_json, dict):
            guion_data = dict(capitulo.guion_json)

    if not isinstance(guion_data, dict):
        guion_data = {}

    escenas = guion_data.get("escenas")
    if not isinstance(escenas, list):
        escenas = list(guion_data.get("paginas") or [])
    else:
        escenas = [dict(e) if isinstance(e, dict) else {"numero_pagina": i + 1, "vinetas": []} for i, e in enumerate(escenas)]

    while len(escenas) < pagina_num:
        escenas.append({
            "numero_pagina": len(escenas) + 1,
            "tipo_layout": "standard",
            "vinetas": [
                {
                    "numero": 1,
                    "angulo_camara": "Plano medio",
                    "descripcion_visual": "",
                    "dialogo": ""
                }
            ]
        })

    pag_idx = pagina_num - 1
    vinetas_list = escenas[pag_idx].get("vinetas")
    if not isinstance(vinetas_list, list):
        vinetas_list = []
    else:
        vinetas_list = [dict(v) if isinstance(v, dict) else {"numero": i + 1} for i, v in enumerate(vinetas_list)]

    while len(vinetas_list) < vineta_num:
        vinetas_list.append({
            "numero": len(vinetas_list) + 1,
            "angulo_camara": "Plano medio",
            "descripcion_visual": "",
            "dialogo": ""
        })

    escenas[pag_idx]["vinetas"] = vinetas_list
    guion_data["escenas"] = escenas
    capitulo.guion_json = guion_data


@router.post("/{proyecto_id}/capitulos/{capitulo_id}/paginas", status_code=status.HTTP_201_CREATED)
async def crear_pagina_manual_capitulo(
    proyecto_id: int,
    capitulo_id: int,
    usuario_actual: Usuario = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Crea manualmente una nueva página en el capítulo activo (con su Viñeta 1 inicial)
    y sincroniza Capitulo.guion_json para que PanelArtStudio refleje la estructura al instante.
    """
    from database.models import Capitulo, Pagina, Vineta

    proyecto = db.query(Proyecto).filter(
        Proyecto.id == proyecto_id,
        Proyecto.id_usuario == usuario_actual.id
    ).first()
    if not proyecto:
        raise HTTPException(status_code=404, detail="Proyecto no encontrado")

    capitulo = db.query(Capitulo).filter(
        Capitulo.id == capitulo_id,
        Capitulo.id_proyecto == proyecto_id
    ).first()
    if not capitulo:
        raise HTTPException(status_code=404, detail="Capítulo no encontrado")

    max_pag_db = (
        db.query(func.max(Pagina.numero))
        .filter(Pagina.id_capitulo == capitulo.id)
        .scalar()
        or 0
    )
    max_pag_guion = 0
    if isinstance(capitulo.guion_json, dict):
        esc = capitulo.guion_json.get("escenas") or capitulo.guion_json.get("paginas") or []
        if isinstance(esc, list):
            max_pag_guion = len(esc)

    nuevo_numero = max(int(max_pag_db), int(max_pag_guion)) + 1

    nueva_pagina = Pagina(
        id_capitulo=capitulo.id,
        numero=nuevo_numero,
        layout_template="standard"
    )
    db.add(nueva_pagina)
    db.flush()

    vineta_inicial = Vineta(
        id_pagina=nueva_pagina.id,
        numero_vineta=1,
        plano="Plano medio",
        descripcion_escena="",
        dialogo="",
        width=200.0,
        height=200.0
    )
    db.add(vineta_inicial)

    _asegurar_estructura_guion_json(capitulo, pagina_num=nuevo_numero, vineta_num=1)

    db.commit()
    db.refresh(nueva_pagina)
    db.refresh(vineta_inicial)

    paginas_actualizadas = (
        db.query(Pagina)
        .filter(Pagina.id_capitulo == capitulo.id)
        .order_by(Pagina.numero.asc())
        .all()
    )

    return {
        "id": nueva_pagina.id,
        "id_capitulo": capitulo.id,
        "capitulo_num": capitulo.numero,
        "numero": nueva_pagina.numero,
        "orden": nueva_pagina.numero,
        "layout_template": nueva_pagina.layout_template,
        "vinetas": [
            {
                "id": vineta_inicial.id,
                "id_pagina": nueva_pagina.id,
                "numero_vineta": vineta_inicial.numero_vineta,
                "orden": vineta_inicial.numero_vineta,
                "plano": vineta_inicial.plano,
            }
        ],
        "paginas": [
            {
                "id": p.id,
                "id_capitulo": p.id_capitulo,
                "numero": p.numero,
                "orden": p.numero,
                "layout_template": p.layout_template,
            }
            for p in paginas_actualizadas
        ],
    }


@router.post("/{proyecto_id}/paginas/{pagina_id}/vinetas", status_code=status.HTTP_201_CREATED)
async def crear_vineta_manual_pagina(
    proyecto_id: int,
    pagina_id: int,
    usuario_actual: Usuario = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Crea manualmente una nueva viñeta al final de la página activa y sincroniza Capitulo.guion_json.
    """
    from database.models import Capitulo, Pagina, Vineta

    proyecto = db.query(Proyecto).filter(
        Proyecto.id == proyecto_id,
        Proyecto.id_usuario == usuario_actual.id
    ).first()
    if not proyecto:
        raise HTTPException(status_code=404, detail="Proyecto no encontrado")

    fila = (
        db.query(Pagina, Capitulo)
        .join(Capitulo, Pagina.id_capitulo == Capitulo.id)
        .filter(
            Pagina.id == pagina_id,
            Capitulo.id_proyecto == proyecto_id
        )
        .first()
    )
    if not fila:
        raise HTTPException(status_code=404, detail="Página no encontrada")

    pagina, capitulo = fila

    max_vin_db = (
        db.query(func.max(Vineta.numero_vineta))
        .filter(Vineta.id_pagina == pagina.id)
        .scalar()
        or 0
    )
    max_vin_guion = 0
    if isinstance(capitulo.guion_json, dict):
        esc = capitulo.guion_json.get("escenas") or capitulo.guion_json.get("paginas") or []
        if isinstance(esc, list) and len(esc) >= pagina.numero:
            pag_obj = esc[pagina.numero - 1]
            if isinstance(pag_obj, dict) and isinstance(pag_obj.get("vinetas"), list):
                max_vin_guion = len(pag_obj["vinetas"])

    nuevo_orden = max(int(max_vin_db), int(max_vin_guion)) + 1

    nueva_vineta = Vineta(
        id_pagina=pagina.id,
        numero_vineta=nuevo_orden,
        plano="Plano medio",
        descripcion_escena="",
        dialogo="",
        width=200.0,
        height=200.0
    )
    db.add(nueva_vineta)

    _asegurar_estructura_guion_json(capitulo, pagina_num=pagina.numero, vineta_num=nuevo_orden)

    db.commit()
    db.refresh(nueva_vineta)

    vinetas_actualizadas = (
        db.query(Vineta)
        .filter(Vineta.id_pagina == pagina.id)
        .order_by(Vineta.numero_vineta.asc(), Vineta.id.asc())
        .all()
    )

    return {
        "id": nueva_vineta.id,
        "id_pagina": pagina.id,
        "capitulo_id": capitulo.id,
        "capitulo_num": capitulo.numero,
        "pagina_num": pagina.numero,
        "numero_vineta": nueva_vineta.numero_vineta,
        "orden": nueva_vineta.numero_vineta,
        "plano": nueva_vineta.plano,
        "vinetas": [
            {
                "id": v.id,
                "id_pagina": v.id_pagina,
                "numero_vineta": v.numero_vineta,
                "orden": v.numero_vineta,
                "plano": v.plano,
                "imagen_url": v.imagen_url,
            }
            for v in vinetas_actualizadas
        ],
    }


@router.delete("/{proyecto_id}/vinetas/{cap_num}/{pag_num}/{vin_num}/imagen")
def borrar_imagen_vineta(
    proyecto_id: int,
    cap_num: int,
    pag_num: int,
    vin_num: int,
    db: Session = Depends(get_db)
):
    """
    Desacopla la imagen generada de una viñeta específica en la base de datos (tabla vinetas y guion_json)
    y elimina físicamente el archivo PNG del disco si existe en uploads/.
    """
    capitulo = db.query(models.Capitulo).filter(
        models.Capitulo.id_proyecto == proyecto_id,
        models.Capitulo.numero == cap_num
    ).first()
    if not capitulo:
        raise HTTPException(status_code=404, detail="Capítulo no encontrado")

    archivos_a_eliminar = []

    # 1. Actualizar árbol guion_json (soporta paginas y escenas)
    if capitulo.guion_json:
        guion_data = capitulo.guion_json
        if isinstance(guion_data, str):
            try:
                import json
                guion_data = json.loads(guion_data)
            except Exception:
                guion_data = {}

        if isinstance(guion_data, dict):
            for coleccion in ["paginas", "escenas"]:
                for pag in guion_data.get(coleccion, []):
                    num_p = pag.get("numero") if pag.get("numero") is not None else pag.get("numero_pagina")
                    if num_p == pag_num:
                        for vin in pag.get("vinetas", []):
                            if vin.get("numero") == vin_num:
                                if vin.get("imagen_url"):
                                    archivos_a_eliminar.append(vin["imagen_url"])
                                vin["imagen_url"] = None
                                vin["prompt_usado"] = ""

            capitulo.guion_json = guion_data
            from sqlalchemy.orm.attributes import flag_modified
            flag_modified(capitulo, "guion_json")

    # 2. Actualizar tabla relacional vinetas si existe el registro
    pagina_db = db.query(models.Pagina).filter(
        models.Pagina.id_capitulo == capitulo.id,
        models.Pagina.numero == pag_num
    ).first()

    if pagina_db:
        vineta_db = db.query(models.Vineta).filter(
            models.Vineta.id_pagina == pagina_db.id,
            models.Vineta.numero_vineta == vin_num
        ).first()
        if vineta_db:
            if vineta_db.imagen_url:
                archivos_a_eliminar.append(vineta_db.imagen_url)
            vineta_db.imagen_url = None
            vineta_db.prompt_usado = None

    # 3. Eliminar archivos PNG físicos en disco si están en uploads/
    for img_path in archivos_a_eliminar:
        try:
            if isinstance(img_path, str) and img_path.startswith("/uploads/"):
                rel_path = img_path.lstrip("/")
                for base in [Path("."), Path("backend")]:
                    target = base / rel_path
                    if target.exists() and target.is_file():
                        target.unlink()
        except Exception as e_del:
            logger.warning(f"No se pudo eliminar archivo físico {img_path}: {e_del}")

    db.commit()
    return {"status": "ok", "message": f"Ilustración de Viñeta {vin_num} eliminada"}


@router.post("/{proyecto_id}/vinetas/{cap_num}/purgar-imagenes")
def purgar_imagenes_capitulo(
    proyecto_id: int,
    cap_num: int,
    db: Session = Depends(get_db)
):
    """
    Resetea todas las imágenes generadas del capítulo actual de una sola vez
    (en la tabla vinetas, en guion_json y en el sistema de archivos local).
    """
    capitulo = db.query(models.Capitulo).filter(
        models.Capitulo.id_proyecto == proyecto_id,
        models.Capitulo.numero == cap_num
    ).first()
    if not capitulo:
        raise HTTPException(status_code=404, detail="Capítulo no encontrado")

    archivos_a_eliminar = []

    # 1. Limpiar árbol guion_json
    if capitulo.guion_json:
        guion_data = capitulo.guion_json
        if isinstance(guion_data, str):
            try:
                import json
                guion_data = json.loads(guion_data)
            except Exception:
                guion_data = {}

        if isinstance(guion_data, dict):
            for coleccion in ["paginas", "escenas"]:
                for pag in guion_data.get(coleccion, []):
                    for vin in pag.get("vinetas", []):
                        if vin.get("imagen_url"):
                            archivos_a_eliminar.append(vin["imagen_url"])
                        vin["imagen_url"] = None
                        vin["prompt_usado"] = ""

            capitulo.guion_json = guion_data
            from sqlalchemy.orm.attributes import flag_modified
            flag_modified(capitulo, "guion_json")

    # 2. Limpiar registros relacionales de vinetas
    paginas = db.query(models.Pagina).filter(models.Pagina.id_capitulo == capitulo.id).all()
    pag_ids = [p.id for p in paginas]
    if pag_ids:
        vinetas_db = db.query(models.Vineta).filter(models.Vineta.id_pagina.in_(pag_ids)).all()
        for v in vinetas_db:
            if v.imagen_url:
                archivos_a_eliminar.append(v.imagen_url)
            v.imagen_url = None
            v.prompt_usado = None

    # 3. Eliminar archivos PNG físicos de uploads/
    for img_path in archivos_a_eliminar:
        try:
            if isinstance(img_path, str) and img_path.startswith("/uploads/"):
                rel_path = img_path.lstrip("/")
                for base in [Path("."), Path("backend")]:
                    target = base / rel_path
                    if target.exists() and target.is_file():
                        target.unlink()
        except Exception as e_del:
            logger.warning(f"No se pudo eliminar archivo físico {img_path}: {e_del}")

    db.commit()
    return {"status": "ok", "message": f"Todas las ilustraciones del Capítulo {cap_num} han sido purgadas"}


@router.post("/{proyecto_id}/vinetas/{cap_num}/upload")
async def subir_imagenes_vinetas(
    proyecto_id: int,
    cap_num: int,
    imagenes: List[UploadFile] = File(...),
    usuario_actual: Usuario = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Importa imágenes locales (.png, .jpg, .jpeg, .webp) asignándolas a viñetas del capítulo.
    Las almacena en 'uploads/vinetas/' y sincroniza la tabla 'vinetas' y 'Capitulo.guion_json'.
    """
    proyecto = db.query(Proyecto).filter(
        Proyecto.id == proyecto_id,
        Proyecto.id_usuario == usuario_actual.id
    ).first()
    if not proyecto:
        raise HTTPException(status_code=404, detail="Proyecto no encontrado")

    if not imagenes:
        raise HTTPException(status_code=400, detail="No se enviaron imágenes")

    VINETAS_UPLOAD_DIR = Path("uploads/vinetas")
    VINETAS_UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

    # 1. Obtener o crear Capítulo
    capitulo = db.query(models.Capitulo).filter(
        models.Capitulo.id_proyecto == proyecto_id,
        models.Capitulo.numero == cap_num
    ).first()
    if not capitulo:
        capitulo = models.Capitulo(
            id_proyecto=proyecto_id,
            numero=cap_num,
            titulo=f"Capítulo {cap_num}"
        )
        db.add(capitulo)
        db.flush()

    # 2. Obtener o crear Página 1
    pagina = db.query(models.Pagina).filter(
        models.Pagina.id_capitulo == capitulo.id,
        models.Pagina.numero == 1
    ).first()
    if not pagina:
        pagina = models.Pagina(id_capitulo=capitulo.id, numero=1)
        db.add(pagina)
        db.flush()

    # 3. Determinar número máximo de viñeta en esta página
    max_vin = (
        db.query(func.max(models.Vineta.numero_vineta))
        .filter(models.Vineta.id_pagina == pagina.id)
        .scalar() or 0
    )

    formatos_permitidos = {".png", ".jpg", ".jpeg", ".webp"}
    vinetas_creadas = []

    for i, archivo in enumerate(imagenes):
        ext = Path(archivo.filename or "").suffix.lower()
        if ext not in formatos_permitidos:
            ext = ".png"

        numero_vineta = max_vin + i + 1
        nombre_disco = f"{proyecto_id}_c{cap_num}_p1_v{numero_vineta}_{uuid.uuid4().hex[:8]}{ext}"
        ruta_disco = VINETAS_UPLOAD_DIR / nombre_disco
        ruta_web = f"/uploads/vinetas/{nombre_disco}"

        contenido = await archivo.read()
        with open(ruta_disco, "wb") as f:
            f.write(contenido)

        # Crear o actualizar registro de viñeta
        vineta = models.Vineta(
            id_pagina=pagina.id,
            numero_vineta=numero_vineta,
            imagen_url=ruta_web,
            plano="Importada",
            descripcion_escena=f"Ilustración importada: {archivo.filename or f'Viñeta {numero_vineta}'}"
        )
        db.add(vineta)
        db.flush()

        # Sincronizar en guion_json
        _sincronizar_guion_json_vineta(
            capitulo=capitulo,
            pagina_num=1,
            vineta_num=numero_vineta,
            imagen_url=ruta_web,
            prompt=f"Ilustración importada: {archivo.filename or f'Viñeta {numero_vineta}'}",
            plano="Importada"
        )

        vinetas_creadas.append({
            "id": vineta.id,
            "capitulo_num": cap_num,
            "pagina_num": 1,
            "vineta_num": numero_vineta,
            "plano": "Importada",
            "descripcion_escena": f"Ilustración importada: {archivo.filename or f'Viñeta {numero_vineta}'}",
            "imagen_url": ruta_web,
            "dialogo": None
        })

    from sqlalchemy.orm.attributes import flag_modified
    flag_modified(capitulo, "guion_json")

    db.commit()

    return {
        "status": "ok",
        "exito": True,
        "vinetas": vinetas_creadas,
        "total_subidas": len(vinetas_creadas)
    }