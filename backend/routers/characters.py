# routers/characters.py
# CRUD completo de personajes para MEP — Manga Editor Pro.
# Vincula la información narrativa con la generación de retratos de alta fidelidad (FLUX.1 Dev) y Firma Visual.

import io
import os
import uuid
import json
from pathlib import Path
from typing import List, Optional, Any
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, status
from PIL import Image, ImageOps, UnidentifiedImageError
from sqlalchemy import func
from sqlalchemy.orm import Session

from database.database import get_db
from database.models import Personaje, Proyecto, Usuario
from models.schemas import (
    PersonajeCrearCompleto,
    PersonajeActualizar,
    PersonajeRespuestaCompleta,
    GenerarAvatarPersonajeRequest,
    MensajeRespuesta
)
from services.text_engine import (
    text_engine,
    construir_contexto_narrativo,
    es_texto_placeholder_personaje,
)
from utils.dependencies import get_current_user
from data.style_bibles import (
    es_estilo_caricatura_o_chibi,
    detectar_genero_personaje,
    obtener_prefijo_estilo_sdxl,
    estilo_tiene_lora_real,
    es_trigger_fantasma_estilo,
    get_style_negative_tokens,
    normalizar_prompt_sdxl,
    ADULT_PROPORTIONS_POSITIVE,
    ADULT_PROPORTIONS_NEGATIVE,
)

router = APIRouter(tags=["Personajes"])

PERSONAJES_UPLOAD_DIR = Path(__file__).resolve().parent.parent / "uploads" / "personajes"
EXTENSIONES_RETRATO_PERMITIDAS = {".png", ".jpg", ".jpeg", ".webp"}
MIMES_RETRATO_PERMITIDOS = {"image/png", "image/jpeg", "image/jpg", "image/webp"}
MAX_PORTRAIT_BYTES = 10 * 1024 * 1024  # 10 MB
MAX_PORTRAIT_DIMENSION = 2048


async def _generar_ficha_tecnica(
    personaje_data: dict,
    nombre_proyecto: str,
    system_prompt_estilo: str = None,
    modo: str = "cloud_free"
) -> str:
    """
    Genera la Ficha Técnica IA del personaje usando el motor textual configurado.
    """
    return await text_engine.generar_ficha_tecnica(
        personaje_data=personaje_data,
        nombre_proyecto=nombre_proyecto,
        system_prompt_estilo=system_prompt_estilo,
        modo=modo
    )


# ─── CREACIÓN DE PERSONAJES ──────────────────────────────────────────────────

@router.post("/projects/{proyecto_id}/personajes",
             response_model=PersonajeRespuestaCompleta,
             status_code=status.HTTP_201_CREATED)
@router.post("/characters/{proyecto_id}",
             response_model=PersonajeRespuestaCompleta,
             status_code=status.HTTP_201_CREATED)
async def crear_personaje(
    proyecto_id: int,
    datos: PersonajeCrearCompleto,
    usuario_actual: Usuario = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Crea un nuevo personaje en el proyecto.
    Si generar_ficha_ia=True, genera automáticamente la ficha técnica IA.
    """
    provider_mode = os.getenv("AI_PROVIDER_MODE", "local").lower()
    modo_ai = "local" if provider_mode == "local" else (getattr(usuario_actual, "ai_mode", "local") or "local")

    proyecto = db.query(Proyecto).filter(
        Proyecto.id == proyecto_id,
        Proyecto.id_usuario == usuario_actual.id
    ).first()

    if not proyecto:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Proyecto no encontrado"
        )

    ropa = datos.ropa_tipica or datos.vestimenta
    desc_fisica_limpia = (datos.descripcion_fisica or "").strip()
    if desc_fisica_limpia.lower().startswith("diseño narrativo conceptual:") or desc_fisica_limpia.lower().startswith("diseno narrativo conceptual:"):
        partes_reemplazo = [
            f"Rol: {datos.rol}" if datos.rol else "",
            (datos.personalidad or "").strip(),
            (datos.motivacion or "").strip(),
            (datos.arco_narrativo or "").strip(),
        ]
        alternativa = ". ".join(p for p in partes_reemplazo if p)
        if alternativa:
            desc_fisica_limpia = alternativa
    prompt_ia = None

    if datos.generar_ficha_ia and (desc_fisica_limpia or datos.personalidad):
        try:
            prompt_ia = await _generar_ficha_tecnica(
                personaje_data={**datos.model_dump(), "descripcion_fisica": desc_fisica_limpia},
                nombre_proyecto=proyecto.nombre,
                system_prompt_estilo=proyecto.system_prompt_maestro,
                modo=modo_ai
            )
        except Exception as e:
            print(f"⚠️ No se pudo generar Ficha Técnica: {e}")
            prompt_ia = None

    adn = getattr(datos, "adn_visual", None)
    nombre_limpio = datos.nombre.strip()

    # Evitar duplicados por nombre normalizado dentro del mismo proyecto (upsert seguro)
    existente = db.query(Personaje).filter(
        Personaje.id_proyecto == proyecto_id,
        func.lower(func.trim(Personaje.nombre)) == nombre_limpio.lower(),
    ).first()

    if existente:
        desc_nueva = desc_fisica_limpia or datos.descripcion_fisica
        if desc_nueva and (not existente.descripcion_fisica or es_texto_placeholder_personaje(existente.descripcion_fisica)):
            existente.descripcion_fisica = desc_nueva
        if ropa and (not existente.ropa_tipica or es_texto_placeholder_personaje(existente.ropa_tipica)):
            existente.ropa_tipica = ropa
        if datos.personalidad and not (existente.personalidad or "").strip():
            existente.personalidad = datos.personalidad
        if datos.arco_narrativo and not (existente.arco_narrativo or "").strip():
            existente.arco_narrativo = datos.arco_narrativo
        if datos.motivacion and not (existente.motivacion or "").strip():
            existente.motivacion = datos.motivacion
        if datos.rol and not (existente.rol or "").strip():
            existente.rol = datos.rol
        if datos.avatar_url and not (existente.avatar_url or "").strip():
            existente.avatar_url = datos.avatar_url
        if (datos.prompt_visual or prompt_ia) and not (existente.prompt_visual or "").strip():
            existente.prompt_visual = datos.prompt_visual or prompt_ia
        if prompt_ia and not (existente.prompt_ia or "").strip():
            existente.prompt_ia = prompt_ia
        if adn and not (existente.adn_visual or "").strip():
            existente.adn_visual = adn
        db.commit()
        db.refresh(existente)
        return existente

    nuevo_personaje = Personaje(
        id_proyecto=proyecto_id,
        nombre=nombre_limpio,
        rol=datos.rol or "protagonista",
        descripcion_fisica=desc_fisica_limpia or datos.descripcion_fisica,
        ropa_tipica=ropa,
        personalidad=datos.personalidad,
        arco_narrativo=datos.arco_narrativo,
        motivacion=datos.motivacion,
        avatar_url=datos.avatar_url,
        prompt_visual=datos.prompt_visual or prompt_ia,
        prompt_ia=prompt_ia,
        adn_visual=adn
    )

    db.add(nuevo_personaje)
    db.commit()
    db.refresh(nuevo_personaje)

    return nuevo_personaje


# ─── LISTADO Y CONSULTA ─────────────────────────────────────────────────────

@router.get("/projects/{proyecto_id}/personajes",
            response_model=List[PersonajeRespuestaCompleta])
@router.get("/characters/{proyecto_id}",
            response_model=List[PersonajeRespuestaCompleta])
async def listar_personajes(
    proyecto_id: int,
    usuario_actual: Usuario = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Devuelve todos los personajes de un proyecto.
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

    personajes = db.query(Personaje).filter(
        Personaje.id_proyecto == proyecto_id
    ).all()

    return personajes


@router.get("/projects/{proyecto_id}/personajes/{personaje_id}",
            response_model=PersonajeRespuestaCompleta)
@router.get("/characters/{proyecto_id}/{personaje_id}",
            response_model=PersonajeRespuestaCompleta)
async def obtener_personaje(
    proyecto_id: int,
    personaje_id: int,
    usuario_actual: Usuario = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Devuelve los datos completos de un personaje específico."""
    proyecto = db.query(Proyecto).filter(
        Proyecto.id == proyecto_id,
        Proyecto.id_usuario == usuario_actual.id
    ).first()

    if not proyecto:
        raise HTTPException(status_code=404, detail="Proyecto no encontrado")

    personaje = db.query(Personaje).filter(
        Personaje.id == personaje_id,
        Personaje.id_proyecto == proyecto_id
    ).first()

    if not personaje:
        raise HTTPException(status_code=404, detail="Personaje no encontrado")

    return personaje


# ─── ACTUALIZACIÓN Y EDICIÓN ────────────────────────────────────────────────

@router.put("/projects/{proyecto_id}/personajes/{personaje_id}",
            response_model=PersonajeRespuestaCompleta)
@router.put("/characters/{proyecto_id}/{personaje_id}",
            response_model=PersonajeRespuestaCompleta)
@router.patch("/projects/{proyecto_id}/personajes/{personaje_id}",
              response_model=PersonajeRespuestaCompleta)
@router.patch("/characters/{proyecto_id}/{personaje_id}",
              response_model=PersonajeRespuestaCompleta)
async def actualizar_personaje(
    proyecto_id: int,
    personaje_id: int,
    datos: PersonajeActualizar,
    regenerar_ficha: bool = False,
    usuario_actual: Usuario = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Actualiza los datos de la ficha técnica de un personaje.
    """
    provider_mode = os.getenv("AI_PROVIDER_MODE", "local").lower()
    modo_ai = "local" if provider_mode == "local" else (getattr(usuario_actual, "ai_mode", "local") or "local")

    proyecto = db.query(Proyecto).filter(
        Proyecto.id == proyecto_id,
        Proyecto.id_usuario == usuario_actual.id
    ).first()

    if not proyecto:
        raise HTTPException(status_code=404, detail="Proyecto no encontrado")

    personaje = db.query(Personaje).filter(
        Personaje.id == personaje_id,
        Personaje.id_proyecto == proyecto_id
    ).first()

    if not personaje:
        raise HTTPException(status_code=404, detail="Personaje no encontrado")

    datos_actualizacion = datos.model_dump(exclude_unset=True)
    if "vestimenta" in datos_actualizacion and datos_actualizacion["vestimenta"] is not None:
        personaje.ropa_tipica = datos_actualizacion["vestimenta"]
    if "ropa_tipica" in datos_actualizacion and datos_actualizacion["ropa_tipica"] is not None:
        personaje.ropa_tipica = datos_actualizacion["ropa_tipica"]

    for campo, valor in datos_actualizacion.items():
        if campo not in ["vestimenta", "ropa_tipica"] and hasattr(personaje, campo):
            setattr(personaje, campo, valor)

    if regenerar_ficha:
        try:
            personaje_dict = {
                "nombre": personaje.nombre,
                "rol": personaje.rol,
                "descripcion_fisica": personaje.descripcion_fisica,
                "ropa_tipica": personaje.ropa_tipica,
                "personalidad": personaje.personalidad,
                "motivacion": personaje.motivacion,
            }
            personaje.prompt_ia = await _generar_ficha_tecnica(
                personaje_data=personaje_dict,
                nombre_proyecto=proyecto.nombre,
                system_prompt_estilo=proyecto.system_prompt_maestro,
                modo=modo_ai
            )
        except Exception as e:
            print(f"⚠️ Error regenerando Ficha Técnica: {e}")

    db.commit()
    db.refresh(personaje)
    return personaje


# ─── ELIMINACIÓN DE PERSONAJE ───────────────────────────────────────────────

@router.delete("/projects/{proyecto_id}/personajes/{personaje_id}",
               response_model=MensajeRespuesta)
@router.delete("/characters/{proyecto_id}/{personaje_id}",
               response_model=MensajeRespuesta)
async def eliminar_personaje(
    proyecto_id: int,
    personaje_id: int,
    usuario_actual: Usuario = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Elimina un personaje del proyecto."""
    proyecto = db.query(Proyecto).filter(
        Proyecto.id == proyecto_id,
        Proyecto.id_usuario == usuario_actual.id
    ).first()

    if not proyecto:
        raise HTTPException(status_code=404, detail="Proyecto no encontrado")

    personaje = db.query(Personaje).filter(
        Personaje.id == personaje_id,
        Personaje.id_proyecto == proyecto_id
    ).first()

    if not personaje:
        raise HTTPException(status_code=404, detail="Personaje no encontrado")

    nombre = personaje.nombre
    db.delete(personaje)
    db.commit()

    return MensajeRespuesta(
        mensaje=f"Personaje '{nombre}' eliminado correctamente",
        exito=True
    )


# ─── GENERADOR DE RETRATO / AVATAR CON FIRMA VISUAL ─────────────────────────

@router.post("/projects/{proyecto_id}/personajes/{personaje_id}/generar-avatar")
@router.post("/characters/{proyecto_id}/{personaje_id}/generar-avatar")
async def generar_avatar_personaje(
    proyecto_id: int,
    personaje_id: int,
    datos: Optional[GenerarAvatarPersonajeRequest] = None,
    usuario_actual: Usuario = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Genera un retrato/avatar oficial para el personaje aplicando la Firma Visual activa
    del proyecto y los rasgos de la ficha técnica sobre FLUX.1 Dev (FreeLLMAPI).
    Guarda la imagen en 'uploads/personajes/{proyecto_id}_{personaje_id}_{uuid}.png'.
    """
    proyecto = db.query(Proyecto).filter(
        Proyecto.id == proyecto_id,
        Proyecto.id_usuario == usuario_actual.id
    ).first()

    if not proyecto:
        raise HTTPException(status_code=404, detail="Proyecto no encontrado")

    personaje = db.query(Personaje).filter(
        Personaje.id == personaje_id,
        Personaje.id_proyecto == proyecto_id
    ).first()

    if not personaje:
        raise HTTPException(status_code=404, detail="Personaje no encontrado")

    aspect_ratio = datos.aspect_ratio if (datos and datos.aspect_ratio) else "1:1"
    ar_dims = {
        "1:1": "1024x1024",
        "3:4": "832x1216",
        "2:3": "832x1216",
        "9:16": "768x1344",
        "16:9": "1216x832",
        "4:3": "1152x896"
    }
    size_str = ar_dims.get(aspect_ratio, "1024x1024")

    # 1. Limpiar/asegurar estilo del proyecto y recuperar tokens reales (sin contaminación Bruguera en modo propio)
    import re
    from data.style_bibles import get_style_tokens, get_style_bible, esta_contaminado_bruguera
    from services.image_generator import obtener_estilo_de_registro
    from routers.projects import asegurar_estilo_proyecto
    import services.ai_router as ai_router

    asegurar_estilo_proyecto(proyecto, db)

    es_modo_propio = (getattr(proyecto, "modo_creacion", "") == "propio")
    estilo_visual = getattr(proyecto, "estilo_visual", None) or (
        None if es_modo_propio else getattr(proyecto, "estilo_legendario", None)
    )
    if estilo_visual:
        for pref in ["legendario_", "aleatorio_"]:
            estilo_visual = estilo_visual.replace(pref, "")
    if es_modo_propio:
        if not estilo_visual or estilo_visual == "mortadela_y_salchichon":
            estilo_visual = "propio"
    else:
        if not estilo_visual:
            estilo_visual = "mortadela_y_salchichon"

    # Obtener prefijo canónico de estilo SDXL (trigger real solo si existe LoRA propio; si no, style_tokens descriptivos reales)
    prefijo_estilo = obtener_prefijo_estilo_sdxl(estilo_visual)
    tiene_lora = estilo_tiene_lora_real(estilo_visual)

    if es_modo_propio:
        tokens_estilo = get_style_tokens(estilo_visual)
        sp_limpio = (getattr(proyecto, "style_prompt", None) or "").strip()
        if sp_limpio and not esta_contaminado_bruguera(sp_limpio):
            if not tokens_estilo:
                tokens_estilo = sp_limpio
            elif sp_limpio.lower() not in tokens_estilo.lower() and tokens_estilo.lower() not in sp_limpio.lower():
                tokens_estilo = f"{tokens_estilo}, {sp_limpio}"
        if not prefijo_estilo and tokens_estilo:
            prefijo_estilo = tokens_estilo
    else:
        tokens_estilo = get_style_tokens(estilo_visual)

    # Extraer solo tokens extra que no estén ya en prefijo_estilo ni sean triggers fantasma
    tokens_tecnica = ""
    if tokens_estilo:
        pref_low = (prefijo_estilo or "").lower()
        partes_tec = [
            p.strip()
            for p in tokens_estilo.split(",")
            if p.strip()
            and not es_trigger_fantasma_estilo(p.strip(), estilo_visual)
            and p.strip().lower() not in pref_low
        ]
        tokens_tecnica = ", ".join(partes_tec)

    # 2. Extraer SOLO la descripción cruda del personaje (sin apilar sobre prefijos/género/estilos previos)
    if datos and datos.prompt_personalizado and len(datos.prompt_personalizado.strip()) > 3:
        descripcion_cruda = datos.prompt_personalizado.strip()
        if es_modo_propio and esta_contaminado_bruguera(descripcion_cruda):
            segmentos = [
                seg.strip()
                for seg in descripcion_cruda.split(",")
                if seg.strip() and not esta_contaminado_bruguera(seg)
            ]
            descripcion_cruda = ", ".join(segmentos).strip()
        # Limpiar cualquier prefijo previo de estilo/género/retrato y restos obsoletos de UI
        seg_limpios = []
        for seg in descripcion_cruda.split(","):
            s = seg.strip()
            s_low = s.lower()
            if not s:
                continue
            if any(b in s_low for b in ("john buscema conan", "ferocious barbarian warrior", "official character concept art sheet")):
                continue
            seg_limpios.append(s)
        descripcion_cruda = normalizar_prompt_sdxl(
            prefijo_estilo="",
            tags_sujeto=f"1boy, 1girl, solo male character, solo female character, solo character portrait of {personaje.nombre}",
            cuerpo=", ".join(seg_limpios),
        )
        # Retirar las etiquetas sentinela de tags_sujeto para quedarnos únicamente con el cuerpo visual limpio
        _sent = {
            "1boy",
            "1girl",
            "solo male character",
            "solo female character",
            f"solo character portrait of {personaje.nombre.lower()}",
        }
        descripcion_cruda = ", ".join(
            s.strip()
            for s in descripcion_cruda.split(",")
            if s.strip() and s.strip().lower() not in _sent
        ).strip()
    else:
        descripcion_cruda = ""

    if not descripcion_cruda:
        desc_ficha = "" if es_texto_placeholder_personaje(personaje.descripcion_fisica) else (personaje.descripcion_fisica or "").strip()
        vestimenta = "" if es_texto_placeholder_personaje(personaje.ropa_tipica) else (personaje.ropa_tipica or getattr(personaje, 'vestimenta', None) or "").strip()
        if desc_ficha or vestimenta:
            adn_desc = desc_ficha
            if vestimenta and vestimenta.lower() not in adn_desc.lower():
                adn_desc = f"{adn_desc}, {vestimenta}" if adn_desc else vestimenta
        else:
            adn_desc = (personaje.adn_visual or "").strip()
        descripcion_cruda = adn_desc.strip()

    # Guardrail obligatorio: bloquear generación sin descripción física/vestimenta suficiente (< 15 caracteres)
    if len(descripcion_cruda) < 15:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Completa primero los rasgos físicos o la vestimenta del personaje (mínimo 15 caracteres) antes de generar el retrato."
        )

    # 3. Traducir ÚNICAMENTE la descripción cruda del personaje antes de envolverla en la plantilla inglesa
    descripcion_traducida = descripcion_cruda
    if ai_router.contiene_espanol(descripcion_cruda):
        traducido = ai_router.optimizar_descripcion_escena_con_llm(
            texto_escena_es=descripcion_cruda,
            personajes_info=[personaje.nombre]
        )
        if not traducido or ai_router.contiene_espanol(traducido):
            traducido = ai_router.traducir_escena_asistida(traducido or descripcion_cruda)
        descripcion_traducida = (traducido or descripcion_cruda).strip()

    # 4. Detección explícita de género (femenino / masculino) y vestimenta/armadura para neutralizar sesgo del LoRA/IP-Adapter
    texto_analisis = " ".join([
        personaje.nombre or "",
        personaje.rol or "",
        descripcion_cruda or "",
        descripcion_traducida or "",
        personaje.adn_visual or "",
        personaje.descripcion_fisica or "",
        personaje.ropa_tipica or "",
        personaje.personalidad or "",
    ]).lower()
    genero_detectado = detectar_genero_personaje(personaje, texto_analisis)
    es_personaje_femenino = (genero_detectado == "female")
    es_personaje_masculino = (genero_detectado == "male")
    es_personaje_vestido = bool(re.search(
        r"\b(armadura|armaduras|armor|armored|armour|capa|capas|cloak|cape|túnica|tunica|robe|robes|"
        r"camisa|shirt|traje|suit|sombras|sombra|shadows|shadow|silueta|silhouette|"
        r"cubierto|cubierta|covered|vestido|chaqueta|jacket|abrigo|coat|coraza|capucha|hood)\b",
        texto_analisis,
        flags=re.IGNORECASE,
    ))
    estilo_efectivo_avatar = proyecto.estilo_visual or estilo_visual
    aplicar_proporciones_adultas = not es_estilo_caricatura_o_chibi(estilo_efectivo_avatar)

    # 5. Compilación 100 % idempotente (cero duplicados de género/estilo) con acabado de estudio:
    #    <prefijo_estilo>, <tags_sujeto>, <cuerpo limpio + adult proportions + entorno suave + tokens extra>
    _TAGS_PLANOS_PROHIBIDOS_AVATAR = (
        "flat background",
        "minimal shading",
        "clean minimal cel shading",
        "plain white background",
        "simple background",
        "flat sticker",
    )
    desc_sin_plano = ", ".join(
        seg.strip()
        for seg in (descripcion_traducida or "").split(",")
        if seg.strip() and not any(bad in seg.lower() for bad in _TAGS_PLANOS_PROHIBIDOS_AVATAR)
    )

    tags_sujeto_partes = []
    if es_personaje_femenino:
        tags_sujeto_partes.append("1girl, solo female character")
    elif es_personaje_masculino:
        tags_sujeto_partes.append("1boy, solo male character")
    tags_sujeto_partes.append(f"solo character portrait of {personaje.nombre}")
    tags_sujeto_str = ", ".join(tags_sujeto_partes)

    cuerpo_partes = [
        desc_sin_plano,
        "upper body portrait, clear detailed face focus, centered composition",
    ]
    if aplicar_proporciones_adultas:
        cuerpo_partes.append(ADULT_PROPORTIONS_POSITIVE)
    from services.image_generator import (
        ESTILOS_GRUPO_COMIC_OCCIDENTAL,
        ESTILOS_RETRO_ANIME_FUERTE,
        seleccionar_checkpoint_activo,
    )
    clave_est_av = (estilo_efectivo_avatar or "").replace("legendario_", "").replace("aleatorio_", "").strip().lower()
    es_occidental_av = clave_est_av in ESTILOS_GRUPO_COMIC_OCCIDENTAL
    if not es_occidental_av and clave_est_av not in ESTILOS_RETRO_ANIME_FUERTE:
        try:
            ckpt_av = seleccionar_checkpoint_activo(estilo_id=clave_est_av) or ""
            if "albedobase" in ckpt_av.lower():
                es_occidental_av = True
        except Exception:
            pass
    if es_occidental_av:
        cuerpo_partes.append("soft atmospheric background, subtle depth of field, comic book character portrait, clean graphic novel illustration")
    elif clave_est_av in ESTILOS_RETRO_ANIME_FUERTE:
        tokens_decada = f"{prefijo_estilo or ''} {get_style_tokens(clave_est_av) or ''}".lower()
        decada_retro = "1990s" if "1990s" in tokens_decada else "1980s"
        cuerpo_partes.append(f"{decada_retro} anime character sheet, classic cel animation screenshot, clean visible face")
    else:
        cuerpo_partes.append("soft atmospheric background, subtle depth of field, studio anime key visual")
    if tokens_tecnica:
        tec_sin_plano = ", ".join(
            seg.strip()
            for seg in tokens_tecnica.split(",")
            if seg.strip() and not any(bad in seg.lower() for bad in _TAGS_PLANOS_PROHIBIDOS_AVATAR)
        )
        if tec_sin_plano:
            cuerpo_partes.append(tec_sin_plano)

    prompt_avatar = normalizar_prompt_sdxl(
        prefijo_estilo=prefijo_estilo or "",
        tags_sujeto=tags_sujeto_str,
        cuerpo=", ".join(p for p in cuerpo_partes if p and p.strip()),
    )
    prompt_final = ai_router.asegurar_longitud_prompt(prompt_avatar, limite_max=1800)

    bloques_neg = []
    neg_estilo_biblia = get_style_negative_tokens(estilo_efectivo_avatar)
    if neg_estilo_biblia:
        bloques_neg.append(neg_estilo_biblia)
    if es_personaje_femenino:
        bloques_neg.append("masculine, bearded man, bare chest")
    elif es_personaje_masculino:
        bloques_neg.append("female, woman, girl, feminine face, breasts, long feminine hair")
    if es_personaje_vestido:
        bloques_neg.append("shirtless, bare chest, topless, loincloth, muscular barbarian")
    if aplicar_proporciones_adultas:
        bloques_neg.append(ADULT_PROPORTIONS_NEGATIVE)
    bloques_neg.append("full body action leap, tiny distant face, extreme dynamic foreshortening")
    prompt_negativo_avatar = ", ".join(bloques_neg) if bloques_neg else None

    # En estilo barabaros con armadura/túnica/vestimenta, reducir fuerza del LoRA a 0.70 para respetar la ropa
    lora_strength_override = 0.70 if (estilo_visual == "barabaros" and es_personaje_vestido) else None

    print("\n" + "="*70)
    print(f">>> [SDXL/COMFYUI AVATAR INFERENCE] PROMPT FINAL COMPILADO ({len(prompt_final)} chars):")
    print(prompt_final)
    print(f">>> ESTILO ACTIVO: {estilo_visual} | PERSONAJE: {personaje.nombre} | FEMENINO: {es_personaje_femenino} | MASCULINO: {es_personaje_masculino} | VESTIDO: {es_personaje_vestido} | LORA_OVERRIDE: {lora_strength_override}")
    if prompt_negativo_avatar:
        print(f">>> NEGATIVO EXTRA: {prompt_negativo_avatar}")
    print("="*70 + "\n")

    res_raw = ai_router.generar_imagen_panel(
        prompt=prompt_final,
        size=size_str,
        proyecto_id=proyecto_id,
        proyecto=proyecto,
        workflow_hint="facedetailer",
        estilo_id=proyecto.estilo_visual or estilo_visual,
        subdirectorio="personajes",
        prompt_negativo=prompt_negativo_avatar,
        lora_strength_override=lora_strength_override,
    )

    PERSONAJES_UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    nombre_archivo = f"{proyecto_id}_{personaje_id}_{uuid.uuid4().hex[:8]}.png"
    ruta_disco = PERSONAJES_UPLOAD_DIR / nombre_archivo
    ruta_web = f"/uploads/personajes/{nombre_archivo}"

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
        print(f"⚠️ Error guardando avatar local: {err_save}")
        if isinstance(res_raw, str):
            ruta_web = res_raw

    personaje.avatar_url = ruta_web
    personaje.prompt_visual = prompt_final
    db.commit()
    db.refresh(personaje)

    try:
        from services.image_generator import sincronizar_retrato_personaje_comfyui
        sincronizar_retrato_personaje_comfyui(avatar_url=ruta_web, personaje_id=personaje.id)
    except Exception:
        pass

    return {
        "exito": True,
        "avatar_url": ruta_web,
        "prompt_usado": prompt_final,
        "prompt": prompt_final,
        "aspect_ratio": aspect_ratio,
        "personaje": personaje
    }


# ─── SUBIDA / REEMPLAZO DE RETRATO EXTERNO DESDE PC ─────────────────────────

async def _guardar_retrato_externo_personaje(
    personaje: Personaje,
    proyecto: Proyecto,
    archivo: UploadFile,
    db: Session,
) -> dict:
    """
    Valida, normaliza con Pillow (RGB/PNG limpio respetando proporción), guarda en
    `uploads/personajes/`, actualiza `personaje.avatar_url` en BD y sincroniza con
    ComfyUI (`mep_chars`) para IP-Adapter / plus-face en cualquier proyecto.
    """
    nombre_orig = (archivo.filename or "").strip()
    ext = Path(nombre_orig).suffix.lower()
    content_type = (archivo.content_type or "").split(";")[0].strip().lower()

    if ext and ext not in EXTENSIONES_RETRATO_PERMITIDAS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Formato de archivo no válido. Solo se permiten imágenes PNG, JPG, JPEG o WEBP.",
        )

    if content_type and content_type != "application/octet-stream" and content_type not in MIMES_RETRATO_PERMITIDOS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Tipo MIME no permitido ({content_type}). Solo se permiten imágenes PNG, JPG, JPEG o WEBP.",
        )

    if not ext and content_type not in MIMES_RETRATO_PERMITIDOS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Archivo inválido. Sube una imagen en formato PNG, JPG, JPEG o WEBP.",
        )

    raw_bytes = await archivo.read()
    if not raw_bytes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="El archivo de imagen está vacío.",
        )

    if len(raw_bytes) > MAX_PORTRAIT_BYTES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="La imagen supera el tamaño máximo permitido de 10 MB.",
        )

    try:
        with Image.open(io.BytesIO(raw_bytes)) as img_raw:
            img_raw.load()
            img_proc = ImageOps.exif_transpose(img_raw)
            if img_proc.width <= 0 or img_proc.height <= 0:
                raise ValueError("Dimensiones de imagen inválidas")

            # Mantener relación de aspecto exacta sin deformar; acotar solo si supera 2048 px
            if max(img_proc.width, img_proc.height) > MAX_PORTRAIT_DIMENSION:
                img_proc.thumbnail((MAX_PORTRAIT_DIMENSION, MAX_PORTRAIT_DIMENSION), Image.Resampling.LANCZOS)

            if img_proc.mode in ("RGBA", "LA") or (img_proc.mode == "P" and "transparency" in img_proc.info):
                rgba = img_proc.convert("RGBA")
                fondo_rgb = Image.new("RGB", rgba.size, (255, 255, 255))
                fondo_rgb.paste(rgba, mask=rgba.split()[-1])
                img_final = fondo_rgb
            elif img_proc.mode != "RGB":
                img_final = img_proc.convert("RGB")
            else:
                img_final = img_proc.copy()
    except (UnidentifiedImageError, OSError, ValueError):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="El archivo subido no es una imagen válida o está dañado.",
        )

    PERSONAJES_UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    nombre_archivo = f"{proyecto.id}_{personaje.id}_{uuid.uuid4().hex[:8]}.png"
    ruta_disco = PERSONAJES_UPLOAD_DIR / nombre_archivo
    ruta_web = f"/uploads/personajes/{nombre_archivo}"

    img_final.save(ruta_disco, format="PNG", optimize=True)

    personaje.avatar_url = ruta_web
    db.commit()
    db.refresh(personaje)

    comfy_ref = None
    try:
        from services.image_generator import sincronizar_retrato_personaje_comfyui
        comfy_ref = sincronizar_retrato_personaje_comfyui(
            avatar_url=ruta_web,
            personaje_id=personaje.id,
        )
    except Exception as err_sync:
        print(f"⚠️ Aviso sincronizando retrato externo con ComfyUI: {err_sync}")

    personaje_dict = PersonajeRespuestaCompleta.model_validate(personaje).model_dump()
    return {
        "exito": True,
        "avatar_url": ruta_web,
        "portrait_url": ruta_web,
        "comfyui_ref": comfy_ref,
        "personaje": personaje_dict,
        "mensaje": "Retrato externo subido y sincronizado correctamente.",
    }


@router.post("/characters/{character_id}/upload-portrait")
async def subir_retrato_personaje(
    character_id: int,
    file: UploadFile = File(...),
    usuario_actual: Usuario = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Sube o reemplaza el retrato oficial de cualquier personaje desde una imagen externa del PC
    (PNG, JPG, JPEG, WEBP), la guarda en `uploads/personajes/` y la sincroniza con ComfyUI (`mep_chars`).
    """
    personaje = db.query(Personaje).filter(Personaje.id == character_id).first()
    if not personaje:
        raise HTTPException(status_code=404, detail="Personaje no encontrado")

    proyecto = db.query(Proyecto).filter(
        Proyecto.id == personaje.id_proyecto,
        Proyecto.id_usuario == usuario_actual.id,
    ).first()
    if not proyecto:
        raise HTTPException(status_code=404, detail="Personaje no encontrado")

    return await _guardar_retrato_externo_personaje(
        personaje=personaje,
        proyecto=proyecto,
        archivo=file,
        db=db,
    )


@router.post("/projects/{proyecto_id}/personajes/{personaje_id}/upload-portrait")
@router.post("/characters/{proyecto_id}/{personaje_id}/upload-portrait")
async def subir_retrato_personaje_con_proyecto(
    proyecto_id: int,
    personaje_id: int,
    file: UploadFile = File(...),
    usuario_actual: Usuario = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Alias con `proyecto_id` para subir o reemplazar el retrato oficial de un personaje desde el PC.
    """
    proyecto = db.query(Proyecto).filter(
        Proyecto.id == proyecto_id,
        Proyecto.id_usuario == usuario_actual.id,
    ).first()
    if not proyecto:
        raise HTTPException(status_code=404, detail="Proyecto no encontrado")

    personaje = db.query(Personaje).filter(
        Personaje.id == personaje_id,
        Personaje.id_proyecto == proyecto_id,
    ).first()
    if not personaje:
        raise HTTPException(status_code=404, detail="Personaje no encontrado")

    return await _guardar_retrato_externo_personaje(
        personaje=personaje,
        proyecto=proyecto,
        archivo=file,
        db=db,
    )


# ─── CALIBRACIÓN MULTIMODAL DE ADN VISUAL CON GEMINI ─────────────────────────

@router.post("/projects/{proyecto_id}/personajes/{personaje_id}/calibrar-adn-vision")
@router.post("/characters/{proyecto_id}/{personaje_id}/calibrar-adn-vision")
async def calibrar_adn_vision(
    proyecto_id: int,
    personaje_id: int,
    usuario_actual: Usuario = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Analiza multimodalmente la ilustración del avatar oficial del personaje
    mediante Gemini 2.5 Flash y compila su ADN Visual técnico inmutable en inglés.
    Persiste el resultado en 'personaje.adn_visual' en SQLite.
    """
    proyecto = db.query(Proyecto).filter(
        Proyecto.id == proyecto_id,
        Proyecto.id_usuario == usuario_actual.id
    ).first()

    if not proyecto:
        raise HTTPException(status_code=404, detail="Proyecto no encontrado")

    personaje = db.query(Personaje).filter(
        Personaje.id == personaje_id,
        Personaje.id_proyecto == proyecto_id
    ).first()

    if not personaje:
        raise HTTPException(status_code=404, detail="Personaje no encontrado")

    avatar_url = personaje.avatar_url
    if not avatar_url:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="El personaje no tiene un avatar oficial asignado para calibrar."
        )

    from services.ai_router import extraer_adn_visual_multimodal

    adn_extraido = extraer_adn_visual_multimodal(
        ruta_imagen=avatar_url,
        descripcion_base=personaje.descripcion_fisica or "",
        ropa_base=personaje.ropa_tipica or getattr(personaje, "vestimenta", "") or ""
    )

    personaje.adn_visual = adn_extraido
    db.commit()
    db.refresh(personaje)

    return {
        "exito": True,
        "personaje_id": personaje.id,
        "nombre": personaje.nombre,
        "adn_visual": personaje.adn_visual,
        "personaje": personaje,
        "mensaje": "ADN Visual calibrado exitosamente con Gemini Visión Multimodal"
    }


def _compilar_prompt_retrato_sdxl_desde_datos(
    proyecto: Proyecto,
    nombre: str,
    rol: str = "protagonista",
    descripcion_fisica: str = "",
    ropa_tipica: str = "",
    personalidad: str = "",
    adn_visual: str = "",
) -> dict:
    """
    Compila los campos de la ficha del personaje + estilo_visual del proyecto en un prompt SDXL
    limpio en inglés visual (trigger_word, 1girl/1boy, descripción traducida, proporciones y tokens de estilo).
    """
    from services import ai_router
    from data.style_bibles import (
        get_style_tokens,
        get_style_bible,
        esta_contaminado_bruguera,
    )
    from services.image_generator import obtener_estilo_de_registro

    es_modo_propio = (getattr(proyecto, "modo_creacion", None) or "").strip().lower() == "propio"
    estilo_visual = proyecto.estilo_visual or proyecto.estilo_legendario
    if es_modo_propio:
        if not estilo_visual or estilo_visual == "mortadela_y_salchichon":
            estilo_visual = "propio"
    else:
        if not estilo_visual:
            estilo_visual = "shonen_legendario"

    prefijo_estilo = obtener_prefijo_estilo_sdxl(estilo_visual)

    if es_modo_propio:
        tokens_estilo = get_style_tokens(estilo_visual)
        sp_limpio = (getattr(proyecto, "style_prompt", None) or "").strip()
        if sp_limpio and not esta_contaminado_bruguera(sp_limpio):
            if not tokens_estilo:
                tokens_estilo = sp_limpio
            elif sp_limpio.lower() not in tokens_estilo.lower() and tokens_estilo.lower() not in sp_limpio.lower():
                tokens_estilo = f"{tokens_estilo}, {sp_limpio}"
        if not prefijo_estilo and tokens_estilo:
            prefijo_estilo = tokens_estilo
    else:
        tokens_estilo = get_style_tokens(estilo_visual)

    tokens_tecnica = ""
    if tokens_estilo:
        pref_low = (prefijo_estilo or "").lower()
        partes_tec = [
            p.strip()
            for p in tokens_estilo.split(",")
            if p.strip()
            and not es_trigger_fantasma_estilo(p.strip(), estilo_visual)
            and p.strip().lower() not in pref_low
        ]
        tokens_tecnica = ", ".join(partes_tec)

    desc_limpia = "" if es_texto_placeholder_personaje(descripcion_fisica) else (descripcion_fisica or "").strip()
    ropa_limpia = "" if es_texto_placeholder_personaje(ropa_tipica) else (ropa_tipica or "").strip()
    adn_limpio = (adn_visual or "").strip()

    # Compilar SIEMPRE desde los campos canónicos actuales de la ficha (descripcion_fisica + ropa_tipica)
    # para evitar que un adn_visual antiguo con ropa vieja contamine el prompt recompilado.
    partes_crudas = []
    if desc_limpia or ropa_limpia:
        if desc_limpia:
            partes_crudas.append(desc_limpia)
        if ropa_limpia and ropa_limpia.lower() not in desc_limpia.lower():
            partes_crudas.append(ropa_limpia)
    elif adn_limpio:
        partes_crudas.append(adn_limpio)
    descripcion_cruda = ", ".join(p for p in partes_crudas if p).strip()

    descripcion_traducida = descripcion_cruda
    if descripcion_cruda and ai_router.contiene_espanol(descripcion_cruda):
        try:
            traducido = ai_router.optimizar_descripcion_escena_con_llm(
                texto_escena_es=descripcion_cruda,
                personajes_info=[nombre] if nombre else [],
            )
        except Exception:
            traducido = ""
        if not traducido or ai_router.contiene_espanol(traducido):
            traducido = ai_router.traducir_escena_asistida(traducido or descripcion_cruda)
        descripcion_traducida = (traducido or descripcion_cruda).strip()

    texto_analisis = " ".join([
        nombre or "",
        rol or "",
        descripcion_cruda or "",
        descripcion_traducida or "",
        personalidad or "",
    ]).lower()
    genero_detectado = detectar_genero_personaje(None, texto_analisis)
    aplicar_proporciones_adultas = not es_estilo_caricatura_o_chibi(estilo_visual)

    nom_clean = (nombre or "character").strip()
    tags_sujeto_partes = []
    if genero_detectado == "female":
        tags_sujeto_partes.append("1girl, solo female character")
    elif genero_detectado == "male":
        tags_sujeto_partes.append("1boy, solo male character")
    tags_sujeto_partes.append(f"solo character portrait of {nom_clean}")
    tags_sujeto_str = ", ".join(tags_sujeto_partes)

    cuerpo_partes = []
    if descripcion_traducida:
        cuerpo_partes.append(descripcion_traducida)
    cuerpo_partes.append("upper body portrait, clear detailed face focus, centered composition")
    if aplicar_proporciones_adultas:
        cuerpo_partes.append(ADULT_PROPORTIONS_POSITIVE)
    if tokens_tecnica:
        cuerpo_partes.append(tokens_tecnica)

    prompt_compilado = normalizar_prompt_sdxl(
        prefijo_estilo=prefijo_estilo or "",
        tags_sujeto=tags_sujeto_str,
        cuerpo=", ".join(p for p in cuerpo_partes if p and p.strip()),
    )
    prompt_compilado = ai_router.asegurar_longitud_prompt(prompt_compilado, limite_max=1800)

    return {
        "prompt_visual": prompt_compilado,
        "genero_detectado": genero_detectado,
        "estilo_visual": estilo_visual,
    }


@router.post("/projects/{proyecto_id}/personajes/compilar-prompt-retrato")
@router.post("/characters/{proyecto_id}/compilar-prompt-retrato")
async def compilar_prompt_retrato(
    proyecto_id: int,
    datos: Optional[dict] = None,
    usuario_actual: Usuario = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Compila los campos de la Pestaña 1 (descripción física, vestimenta, rol/género y estilo_visual)
    en un prompt SDXL limpio en inglés listo para ComfyUI.
    """
    proyecto = db.query(Proyecto).filter(
        Proyecto.id == proyecto_id,
        Proyecto.id_usuario == usuario_actual.id,
    ).first()
    if not proyecto:
        raise HTTPException(status_code=404, detail="Proyecto no encontrado")

    datos = datos or {}
    compilado = _compilar_prompt_retrato_sdxl_desde_datos(
        proyecto=proyecto,
        nombre=datos.get("nombre") or "Character",
        rol=datos.get("rol") or "protagonista",
        descripcion_fisica=datos.get("descripcion_fisica") or "",
        ropa_tipica=datos.get("ropa_tipica") or datos.get("vestimenta") or "",
        personalidad=datos.get("personalidad") or "",
        adn_visual=datos.get("adn_visual") or "",
    )
    return {
        "exito": True,
        **compilado,
    }


def _recolectar_pista_escena_personaje(db: Session, proyecto_id: int, nombre_personaje: str) -> str:
    """Recoge fragmentos de escenas/sinopsis donde aparece el personaje para guiar su enriquecimiento IA."""
    from database.models import Capitulo

    nom_low = (nombre_personaje or "").strip().lower()
    if not nom_low:
        return ""
    pistas = []
    caps = db.query(Capitulo).filter(Capitulo.id_proyecto == proyecto_id).order_by(Capitulo.numero).all()
    for cap in caps:
        if cap.sinopsis and nom_low in cap.sinopsis.lower():
            pistas.append(f"Cap {cap.numero}: {cap.sinopsis[:160]}")
        if cap.guion_json:
            try:
                g = json.loads(cap.guion_json) if isinstance(cap.guion_json, str) else cap.guion_json
                if isinstance(g, dict):
                    for esc in g.get("escenas") or []:
                        for vin in esc.get("vinetas") or []:
                            pers_v = vin.get("personajes_en_escena") or vin.get("personajes") or []
                            desc_v = vin.get("descripcion_visual") or ""
                            if any(isinstance(x, str) and x.strip().lower() == nom_low for x in pers_v) or nom_low in desc_v.lower():
                                if desc_v:
                                    pistas.append(desc_v[:140])
                                if len(pistas) >= 3:
                                    break
                        if len(pistas) >= 3:
                            break
            except Exception:
                pass
        if len(pistas) >= 3:
            break
    return " | ".join(pistas[:3])


async def _ejecutar_enriquecimiento_personaje(
    db: Session,
    usuario_actual: Usuario,
    personaje: Personaje,
) -> dict:
    proyecto = db.query(Proyecto).filter(
        Proyecto.id == personaje.id_proyecto,
        Proyecto.id_usuario == usuario_actual.id,
    ).first()
    if not proyecto:
        raise HTTPException(status_code=404, detail="Proyecto no encontrado o sin permisos")

    provider_mode = os.getenv("AI_PROVIDER_MODE", "local").lower()
    modo_ai = "local" if provider_mode == "local" else (getattr(usuario_actual, "ai_mode", "local") or "local")
    estilo_visual = proyecto.estilo_visual or proyecto.estilo_legendario or proyecto.modo_creacion
    contexto_narrativo = construir_contexto_narrativo(db, proyecto.id)
    pista_escena = _recolectar_pista_escena_personaje(db, proyecto.id, personaje.nombre)

    enriquecidos = await text_engine.enriquecer_personajes_desde_guion(
        personajes_pendientes=[{
            "nombre": personaje.nombre,
            "rol": personaje.rol or "secundario",
            "descripcion_fisica": "" if es_texto_placeholder_personaje(personaje.descripcion_fisica) else (personaje.descripcion_fisica or ""),
            "ropa_tipica": "" if es_texto_placeholder_personaje(personaje.ropa_tipica) else (personaje.ropa_tipica or ""),
            "personalidad": personaje.personalidad or "",
            "motivacion": personaje.motivacion or "",
            "pista_escena": pista_escena,
        }],
        contexto_narrativo=contexto_narrativo,
        estilo_visual=estilo_visual,
        modo=modo_ai,
    )

    if enriquecidos:
        ficha = enriquecidos[0]
        personaje.rol = ficha.get("rol") or personaje.rol or "secundario"
        personaje.descripcion_fisica = ficha["descripcion_fisica"]
        personaje.ropa_tipica = ficha["ropa_tipica"]
        personaje.personalidad = ficha["personalidad"]
        personaje.motivacion = ficha["motivacion"]

    compilado = _compilar_prompt_retrato_sdxl_desde_datos(
        proyecto=proyecto,
        nombre=personaje.nombre,
        rol=personaje.rol or "secundario",
        descripcion_fisica=personaje.descripcion_fisica or "",
        ropa_tipica=personaje.ropa_tipica or "",
        personalidad=personaje.personalidad or "",
        adn_visual=personaje.adn_visual or "",
    )
    personaje.prompt_visual = compilado["prompt_visual"]
    db.commit()
    db.refresh(personaje)

    return {
        "exito": True,
        "personaje": personaje,
        "prompt_visual": personaje.prompt_visual,
        "genero_detectado": compilado["genero_detectado"],
        "estilo_visual": compilado["estilo_visual"],
        "mensaje": f"Ficha de {personaje.nombre} enriquecida con IA desde la Biblia Narrativa.",
    }


@router.post("/characters/{personaje_id}/enriquecer-ia")
async def enriquecer_personaje_ia_por_id(
    personaje_id: int,
    usuario_actual: Usuario = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Completa o actualiza la ficha de un personaje usando la Biblia Narrativa del proyecto."""
    personaje = db.query(Personaje).filter(Personaje.id == personaje_id).first()
    if not personaje:
        raise HTTPException(status_code=404, detail="Personaje no encontrado")
    return await _ejecutar_enriquecimiento_personaje(db, usuario_actual, personaje)


@router.post("/projects/{proyecto_id}/personajes/{personaje_id}/enriquecer-ia")
@router.post("/characters/{proyecto_id}/{personaje_id}/enriquecer-ia")
async def enriquecer_personaje_ia(
    proyecto_id: int,
    personaje_id: int,
    usuario_actual: Usuario = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Completa o actualiza la ficha de un personaje dentro de un proyecto usando la Biblia Narrativa."""
    personaje = db.query(Personaje).filter(
        Personaje.id == personaje_id,
        Personaje.id_proyecto == proyecto_id,
    ).first()
    if not personaje:
        raise HTTPException(status_code=404, detail="Personaje no encontrado")
    return await _ejecutar_enriquecimiento_personaje(db, usuario_actual, personaje)


# ─── IMPORTACIÓN DE PERSONAJES DESDE EL GUION ────────────────────────────────

@router.post("/projects/{proyecto_id}/personajes/importar-del-guion")
@router.post("/characters/{proyecto_id}/importar-del-guion")
async def importar_personajes_del_guion(
    proyecto_id: int,
    datos: Optional[dict] = None,
    usuario_actual: Usuario = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Importa los personajes sugeridos desde la sinopsis del proyecto o guion de capítulos
    y enriquece con Ollama + Biblia Narrativa cualquier ficha incompleta, erradicando
    completamente placeholders genéricos.
    """
    from database.models import Capitulo
    from services.ai_router import generar_texto_guion

    provider_mode = os.getenv("AI_PROVIDER_MODE", "local").lower()
    modo_ai = "local" if provider_mode == "local" else (getattr(usuario_actual, "ai_mode", "local") or "local")

    proyecto = db.query(Proyecto).filter(
        Proyecto.id == proyecto_id,
        Proyecto.id_usuario == usuario_actual.id
    ).first()

    if not proyecto:
        raise HTTPException(status_code=404, detail="Proyecto no encontrado")

    personajes_existentes = {
        p.nombre.lower().strip(): p
        for p in db.query(Personaje).filter(Personaje.id_proyecto == proyecto_id).all()
    }

    candidatos_por_nombre = {}

    def _registrar_candidato(cand_dict: dict):
        if not isinstance(cand_dict, dict):
            return
        nom = (cand_dict.get("nombre") or "").strip()
        if not nom or nom.lower() in personajes_existentes:
            return
        clave = nom.lower()
        actual = candidatos_por_nombre.get(clave) or {"nombre": nom}
        raw_desc_in = (cand_dict.get("descripcion_fisica") or "").strip().lower()
        if raw_desc_in.startswith("diseño narrativo conceptual:") or raw_desc_in.startswith("diseno narrativo conceptual:"):
            actual["_tenia_placeholder_conceptual"] = True
        for campo_dst, fuentes in (
            ("rol", ("rol",)),
            ("descripcion_fisica", ("descripcion_fisica", "descripcion", "apariencia", "aspecto", "rasgos", "perfil")),
            ("ropa_tipica", ("ropa_tipica", "vestimenta", "atuendo", "ropa")),
            ("personalidad", ("personalidad",)),
            ("motivacion", ("motivacion", "arco", "arco_narrativo")),
            ("prompt_visual", ("prompt_visual",)),
        ):
            existente_val = (actual.get(campo_dst) or "").strip()
            if existente_val and not es_texto_placeholder_personaje(existente_val):
                continue
            for f_key in fuentes:
                val = (cand_dict.get(f_key) or "").strip() if isinstance(cand_dict.get(f_key), str) else ""
                if val and not es_texto_placeholder_personaje(val):
                    actual[campo_dst] = val
                    break
        pista_nueva = (cand_dict.get("pista_escena") or "").strip()
        if pista_nueva:
            pista_prev = actual.get("pista_escena") or ""
            if pista_nueva not in pista_prev:
                actual["pista_escena"] = f"{pista_prev} | {pista_nueva}".strip(" |")[:360]
        candidatos_por_nombre[clave] = actual

    if datos and isinstance(datos.get("personajes"), list):
        for item in datos["personajes"]:
            _registrar_candidato(item)
    elif datos and isinstance(datos.get("personajes_sugeridos"), list):
        for item in datos["personajes_sugeridos"]:
            _registrar_candidato(item)

    # 1. Extraer de la sinopsis / guion_json guardado en el proyecto
    for raw_src in (proyecto.sinopsis, getattr(proyecto, "guion_json", None)):
        if not raw_src:
            continue
        try:
            data_sin = json.loads(raw_src) if isinstance(raw_src, str) else raw_src
            if isinstance(data_sin, dict) and isinstance(data_sin.get("personajes_sugeridos"), list):
                for item in data_sin["personajes_sugeridos"]:
                    _registrar_candidato(item)
        except Exception:
            pass

    # 2. Extraer de los desgloses guion_json de los capítulos (SIN placeholders genéricos)
    capitulos = db.query(Capitulo).filter(Capitulo.id_proyecto == proyecto_id).order_by(Capitulo.numero).all()
    for cap in capitulos:
        if cap.guion_json:
            try:
                g_data = json.loads(cap.guion_json) if isinstance(cap.guion_json, str) else cap.guion_json
                if isinstance(g_data, dict):
                    if isinstance(g_data.get("personajes"), list):
                        for item in g_data["personajes"]:
                            if isinstance(item, dict):
                                _registrar_candidato(item)
                            elif isinstance(item, str) and item.strip():
                                _registrar_candidato({
                                    "nombre": item.strip(),
                                    "pista_escena": (cap.sinopsis or "")[:180],
                                })
                    escenas = g_data.get("escenas", [])
                    for esc in escenas:
                        if not isinstance(esc, dict):
                            continue
                        for vin in esc.get("vinetas", []):
                            if not isinstance(vin, dict):
                                continue
                            pers_vin = vin.get("personajes_en_escena") or vin.get("personajes") or []
                            desc_vin = (vin.get("descripcion_visual") or "").strip()
                            if isinstance(pers_vin, list):
                                for p_nom in pers_vin:
                                    if isinstance(p_nom, str) and p_nom.strip() and p_nom.strip().lower() not in personajes_existentes:
                                        _registrar_candidato({
                                            "nombre": p_nom.strip(),
                                            "rol": "secundario",
                                            "pista_escena": desc_vin[:180] or (cap.sinopsis or "")[:180],
                                        })
            except Exception:
                pass

    contexto_narrativo = construir_contexto_narrativo(db, proyecto_id)
    estilo_visual = proyecto.estilo_visual or proyecto.estilo_legendario or proyecto.modo_creacion

    # 3. Si aún no hay candidatos estructurados, extraer con LLM usando la Biblia Narrativa
    if not candidatos_por_nombre:
        try:
            prompt_ext = f"""Analiza la Biblia Narrativa de esta obra y extrae la lista de personajes principales, aliados, rivales y antagonistas.
Cada personaje DEBE tener descripción física detallada (empezando por género y edad aproximada) y vestimenta concreta fiel al estilo.

{contexto_narrativo}

Responde ÚNICAMENTE un JSON con este formato exacto:
[
  {{
    "nombre": "Nombre",
    "rol": "protagonista",
    "descripcion_fisica": "Hombre/Mujer de XX años, rasgos físicos detallados",
    "vestimenta": "Ropa y accesorios concretos acordes al estilo",
    "personalidad": "Personalidad y actitud",
    "motivacion": "Objetivo principal"
  }}
]"""
            res_llm = generar_texto_guion(
                prompt=prompt_ext,
                system_prompt="Eres un editor jefe experto en extracción y diseño de fichas de personajes de cómic y manga.",
                json_mode=True
            )
            lista_ext = res_llm if isinstance(res_llm, list) else (res_llm.get("personajes", []) if isinstance(res_llm, dict) else [])
            for item in lista_ext:
                _registrar_candidato(item)
        except Exception as e_llm:
            print(f"⚠️ Extracción LLM de personajes falló: {e_llm}")

    # 4. Enriquecer con Ollama + Biblia Narrativa TODOS los candidatos incompletos o sin físico/ropa concreta
    pendientes_enriquecer = []
    for cand in candidatos_por_nombre.values():
        desc_c = (cand.get("descripcion_fisica") or "").strip()
        ropa_c = (cand.get("ropa_tipica") or "").strip()
        if (
            es_texto_placeholder_personaje(desc_c)
            or len(desc_c) < 20
            or es_texto_placeholder_personaje(ropa_c)
            or len(ropa_c) < 12
        ):
            pendientes_enriquecer.append(cand)

    if pendientes_enriquecer:
        enriquecidos_lista = await text_engine.enriquecer_personajes_desde_guion(
            personajes_pendientes=pendientes_enriquecer,
            contexto_narrativo=contexto_narrativo,
            estilo_visual=estilo_visual,
            modo=modo_ai,
        )
        for enr in enriquecidos_lista:
            clave_e = (enr.get("nombre") or "").strip().lower()
            if clave_e in candidatos_por_nombre:
                cand_ref = candidatos_por_nombre[clave_e]
                desc_enr = enr["descripcion_fisica"]
                mot_orig = (cand_ref.get("motivacion") or "").strip()
                if cand_ref.get("_tenia_placeholder_conceptual") and mot_orig and mot_orig.lower() not in desc_enr.lower():
                    desc_enr = f"{desc_enr} Motivación: {mot_orig}"
                cand_ref.update({
                    "rol": enr.get("rol") or cand_ref.get("rol") or "secundario",
                    "descripcion_fisica": desc_enr,
                    "ropa_tipica": enr["ropa_tipica"],
                    "personalidad": enr["personalidad"],
                    "motivacion": mot_orig or enr["motivacion"],
                })

    roles_validos = {"protagonista", "coprotagonista", "antagonista", "rival", "mentor", "apoyo", "secundario"}
    creados = []
    for cand in candidatos_por_nombre.values():
        nom = (cand.get("nombre") or "").strip()
        if not nom or nom.lower() in personajes_existentes:
            continue

        rol_cand = (cand.get("rol") or "secundario").strip().lower()
        if rol_cand not in roles_validos:
            rol_cand = "secundario"

        nuevo = Personaje(
            id_proyecto=proyecto_id,
            nombre=nom,
            rol=rol_cand,
            descripcion_fisica=(cand.get("descripcion_fisica") or "").strip(),
            ropa_tipica=(cand.get("ropa_tipica") or "").strip(),
            personalidad=(cand.get("personalidad") or "").strip(),
            motivacion=(cand.get("motivacion") or "").strip(),
            prompt_visual=cand.get("prompt_visual") or None,
        )
        db.add(nuevo)
        personajes_existentes[nom.lower()] = nuevo
        creados.append(nuevo)

    db.commit()
    for c in creados:
        db.refresh(c)

    todos = db.query(Personaje).filter(Personaje.id_proyecto == proyecto_id).all()
    return {
        "exito": True,
        "importados": len(creados),
        "mensaje": f"Se han importado y enriquecido {len(creados)} personaje(s) desde el guion.",
        "personajes": todos
    }


# ─── GENERADOR DINÁMICO DE IDEAS Y ARQUETIPOS DE PERSONAJES ──────────────────

@router.post("/projects/{proyecto_id}/personajes/generar-idea")
@router.post("/characters/{proyecto_id}/generar-idea")
async def generar_idea_personaje(
    proyecto_id: int,
    datos: Optional[dict] = None,
    usuario_actual: Usuario = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Genera dinámicamente una propuesta estructurada de personaje (nombre, físico, vestimenta, personalidad, motivación)
    coherente con el género, tono y sinopsis del proyecto.
    """
    from services.ai_router import generar_texto_guion

    proyecto = db.query(Proyecto).filter(
        Proyecto.id == proyecto_id,
        Proyecto.id_usuario == usuario_actual.id
    ).first()

    if not proyecto:
        raise HTTPException(status_code=404, detail="Proyecto no encontrado")

    rol = (datos.get("rol_sugerido") if datos else None) or "protagonista"
    genero = proyecto.genero or (datos.get("genero") if datos else "shonen")
    tono = proyecto.tono or (datos.get("tono") if datos else "épico")

    premisa_obra = proyecto.premisa or proyecto.sinopsis or "Historia narrativa visual"
    estilo_visual_obra = getattr(proyecto, "estilo_visual", None) or proyecto.style_prompt or proyecto.estilo_legendario or "Estilo propio"

    # Detección de estilo Escuela Bruguera / Caricatura clásica española
    texto_chequeo = " ".join([
        proyecto.nombre or "",
        premisa_obra,
        estilo_visual_obra,
        proyecto.system_prompt_maestro or "",
    ]).lower()

    es_bruguera = any(k in texto_chequeo for k in [
        "bruguera", "ibañez", "ibáñez", "mortadelo", "mortadela", "salchichon", "salchichón", "tebeo", "caricatura clásica", "caricatura clasica"
    ])

    if es_bruguera:
        prompt_idea = f"""Genera una ficha de personaje de cómic humorístico/slapstick al más puro estilo de la Escuela Bruguera y tebeo clásico español (Francisco Ibáñez).
Título de la obra: {proyecto.nombre}
Premisa/Argumento: {premisa_obra}
Estilo Visual del proyecto: {estilo_visual_obra}
Rol requerido: {rol}

DIRECTRICES ESTRICTAS:
- PROHIBIDO el uso de terminología o estética manga/anime japonés (nada de shonen, ki, ojos gigantes de anime, armaduras fantásticas o tropos nipones).
- El personaje debe pertenecer al universo del tebeo humorístico español y comedia castiza (personajes estrafalarios, narigudos, calvos cómicos, jefes iracundos, científicos locos).

Responde ÚNICAMENTE con un objeto JSON con esta estructura exacta:
{{
  "nombre": "Nombre cómico y castizo del personaje (estilo tebeo clásico español)",
  "rol": "{rol}",
  "descripcion_fisica": "Descripción física caricaturesca y exagerada al estilo tebeo español (nariz prominente, calvicie cómica, bigote ridículo, ojos saltones)",
  "vestimenta": "Ropa estrafalaria, traje arrugado, pajarita torcida o bata chamuscada",
  "personalidad": "Carácter histriónico, propenso a malentendidos, torpe y de genio vivo",
  "arco_narrativo": "Intentará cumplir su cometido pero terminará provocando un caos mayúsculo y una persecución final",
  "motivacion": "Objetivo mundano o disparatado (evitar que el jefe le eche la bronca, cobrar a fin de mes, probar un invento absurdo)"
}}"""
        system_prompt_idea = "Eres un legendario guionista y dibujante de historietas cómicas de la Escuela Bruguera y del tebeo español clásico (al estilo Francisco Ibáñez y Vázquez). Prohibido terminantemente utilizar clichés o tropos de manga japonés."
    else:
        prompt_idea = f"""Genera una ficha de personaje manga original y atractiva para una obra del género '{genero}' y tono '{tono}'.
Título de la obra: {proyecto.nombre}
Premisa/Argumento: {premisa_obra}
Estilo Visual del proyecto: {estilo_visual_obra}
Rol requerido: {rol}

Responde ÚNICAMENTE con un objeto JSON con esta estructura exacta:
{{
  "nombre": "Nombre memorable del personaje",
  "rol": "{rol}",
  "descripcion_fisica": "Descripción física detallada (peinado, color de ojos, complexión, marcas distintivas)",
  "vestimenta": "Ropa y atuendo icónico con estilo manga",
  "personalidad": "Rasgos de personalidad, virtudes, defectos y actitud",
  "arco_narrativo": "Evolución psicológica y conflicto interno del personaje",
  "motivacion": "Objetivo principal que persigue con determinación"
}}"""
        system_prompt_idea = "Eres un guionista y diseñador de personajes manga de primer nivel (Jump/Shonen Magazine)."

    try:
        resultado = generar_texto_guion(
            prompt=prompt_idea,
            system_prompt=system_prompt_idea,
            json_mode=True
        )
        if isinstance(resultado, dict) and "nombre" in resultado:
            return {
                "exito": True,
                "propuesta": resultado
            }
        raise ValueError("Respuesta no estructurada del LLM")
    except Exception as err:
        if es_bruguera:
            ARQUETIPOS_FALLBACK = {
                "protagonista": {
                    "nombre": "Filemón Pi",
                    "rol": "protagonista",
                    "descripcion_fisica": "Hombre enjuto con dos pelos en la cabeza, nariz prominente de patata y expresión de perenne agobio.",
                    "vestimenta": "Camisa blanca con pajarita negra y pantalones oscuros remangados.",
                    "personalidad": "Autoritario, gruñón y convencido de su genialidad, aunque siempre acaba escaldado.",
                    "arco_narrativo": "Intentará resolver un caso de forma impecable pero sus métodos le estallarán en la cara.",
                    "motivacion": "Conservar el empleo y esquivar las iras de su superior."
                },
                "rival": {
                    "nombre": "Agente Torpínez",
                    "rol": "rival",
                    "descripcion_fisica": "Agente rival con gabardina tres tallas más grande y sombrero calado hasta los ojos.",
                    "vestimenta": "Gabardina desgastada, gafas oscuras desalineadas y zapatones enormes.",
                    "personalidad": "Presuntuoso, torpe de solemnidad y envidioso de cualquier mérito ajeno.",
                    "arco_narrativo": "Tratará de boicotear al protagonista y sus trampas siempre le explotarán a él.",
                    "motivacion": "Ganarse el favor del director general a base de chivatazos ridículos."
                },
                "mentor": {
                    "nombre": "Profesor Chiflández",
                    "rol": "mentor",
                    "descripcion_fisica": "Científico anciano con calva reluciente, bata blanca chamuscada y gafas de culo de vaso.",
                    "vestimenta": "Bata de laboratorio deshilachada, pajarita torcida y pantuflas a cuadros.",
                    "personalidad": "Genio despistado, optimista empedernido ante las explosiones catastróficas de sus inventos.",
                    "arco_narrativo": "Creará máquinas inverosímiles que siempre causarán el efecto opuesto al deseado.",
                    "motivacion": "Ganar el premio al invento del siglo sin demoler el vecindario en el intento."
                },
                "antagonista": {
                    "nombre": "El Superintendente Rabietas",
                    "rol": "antagonista",
                    "descripcion_fisica": "Hombre corpulento de mirada fulminante, bigote espeso y rostro encendido de cólera.",
                    "vestimenta": "Traje azul marino de raya diplomática, chaleco abotonado y puro humeante.",
                    "personalidad": "Colérico, despiadado, impaciente y propenso a arrojar mobiliario de oficina.",
                    "arco_narrativo": "Exigirá misiones imposibles y acabará persiguiendo a sus subordinados con un mazo gigante.",
                    "motivacion": "Mantener la disciplina a golpe de gritos y persecuciones implacables."
                }
            }
        else:
            # Fallback inteligente según rol (manga / obra propia estándar)
            ARQUETIPOS_FALLBACK = {
                "protagonista": {
                    "nombre": "Ren Kurogane",
                    "rol": "protagonista",
                    "descripcion_fisica": "Joven de cabello oscuro despeinado, ojos ámbar intensos y cicatriz en la mejilla izquierda.",
                    "vestimenta": "Túnica de combate reforzada con placas de cuero negro y brazales metálicos grabados.",
                    "personalidad": "Determinado, testarudo pero con un inquebrantable sentido de justicia hacia sus compañeros.",
                    "arco_narrativo": "Deberá aprender que la fuerza bruta no compensa la falta de sabiduría y templanza.",
                    "motivacion": "Descubrir la verdad tras la desaparición de su maestro y proteger a su clan."
                },
                "rival": {
                    "nombre": "Kaelen Vane",
                    "rol": "rival",
                    "descripcion_fisica": "Chico esbelto de cabello plateado lacio, mirada fría y calculadora con ojos celestes.",
                    "vestimenta": "Uniforme formal blanco y azul marino con capa corta y guantes de seda.",
                    "personalidad": "Perfeccionista, distante y orgulloso, oculta una profunda inseguridad.",
                    "arco_narrativo": "Comprenderá que el valor de un rival radica en el crecimiento mutuo y no en la destrucción del otro.",
                    "motivacion": "Superar las asfixiantes expectativas de su linaje aristocrático."
                },
                "mentor": {
                    "nombre": "Maestro Jubei",
                    "rol": "mentor",
                    "descripcion_fisica": "Veterano de barba recortada, mirada curtida por la batalla y postura relajada pero alerta.",
                    "vestimenta": "Kimono tradicional desgastado con vendajes en los antebrazos y sandalias de madera.",
                    "personalidad": "Sarcástico, excéntrico y aficionado al té, pero implacable en combate.",
                    "arco_narrativo": "Encontrar la redención entrenando a la próxima generación antes de que su tiempo termine.",
                    "motivacion": "Evitar que la historia repita los sangrientos errores de su juventud."
                },
                "antagonista": {
                    "nombre": "Lord Malakor",
                    "rol": "antagonista",
                    "descripcion_fisica": "Figura imponente de mirada gélida, cabello azabache largo y aura intimidante.",
                    "vestimenta": "Armadura oscura con filigranas doradas y una capa larga color carmesí.",
                    "personalidad": "Carismático, despiadado e ideológicamente convencido de que el fin justifica los medios.",
                    "arco_narrativo": "La caída de un visionario que perdió la empatía en su búsqueda de orden perfecto.",
                    "motivacion": "Reconstruir el mundo erradicando lo que considera debilidades humanas."
                }
            }
        prop = ARQUETIPOS_FALLBACK.get(rol, ARQUETIPOS_FALLBACK["protagonista"])
        return {
            "exito": True,
            "propuesta": prop,
            "nota": "Generado mediante arquetipo rápido"
        }


# ─── REGENERAR FICHA TÉCNICA ────────────────────────────────────────────────

@router.post("/characters/{proyecto_id}/{personaje_id}/regenerar-ficha",
             response_model=PersonajeRespuestaCompleta)
@router.post("/projects/{proyecto_id}/personajes/{personaje_id}/regenerar-ficha",
             response_model=PersonajeRespuestaCompleta)
async def regenerar_ficha_tecnica(
    proyecto_id: int,
    personaje_id: int,
    usuario_actual: Usuario = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Endpoint dedicado para regenerar solo la Ficha Técnica IA
    sin modificar otros datos del personaje.
    """
    provider_mode = os.getenv("AI_PROVIDER_MODE", "local").lower()
    modo_ai = "local" if provider_mode == "local" else (getattr(usuario_actual, "ai_mode", "local") or "local")

    proyecto = db.query(Proyecto).filter(
        Proyecto.id == proyecto_id,
        Proyecto.id_usuario == usuario_actual.id
    ).first()

    if not proyecto:
        raise HTTPException(status_code=404, detail="Proyecto no encontrado")

    personaje = db.query(Personaje).filter(
        Personaje.id == personaje_id,
        Personaje.id_proyecto == proyecto_id
    ).first()

    if not personaje:
        raise HTTPException(status_code=404, detail="Personaje no encontrado")

    if not personaje.descripcion_fisica and not personaje.personalidad:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="El personaje necesita descripción física o personalidad para generar la Ficha Técnica IA"
        )

    try:
        personaje_dict = {
            "nombre": personaje.nombre,
            "rol": personaje.rol,
            "descripcion_fisica": personaje.descripcion_fisica,
            "ropa_tipica": personaje.ropa_tipica,
            "personalidad": personaje.personalidad,
            "motivacion": personaje.motivacion,
        }
        personaje.prompt_ia = await _generar_ficha_tecnica(
            personaje_data=personaje_dict,
            nombre_proyecto=proyecto.nombre,
            system_prompt_estilo=proyecto.system_prompt_maestro,
            modo=modo_ai
        )
        db.commit()
        db.refresh(personaje)
        return personaje

    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Error al regenerar Ficha Técnica ({modo_ai}): {str(e)}"
        )