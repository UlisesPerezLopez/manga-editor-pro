# routers/characters.py
# CRUD completo de personajes para MEP — Manga Editor Pro.
# Vincula la información narrativa con la generación de retratos de alta fidelidad (FLUX.1 Dev) y Firma Visual.

import os
import uuid
import json
from pathlib import Path
from typing import List, Optional, Any
from fastapi import APIRouter, Depends, HTTPException, status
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
from services.text_engine import text_engine
from utils.dependencies import get_current_user
from data.style_bibles import (
    es_estilo_caricatura_o_chibi,
    detectar_genero_personaje,
    ADULT_PROPORTIONS_POSITIVE,
    ADULT_PROPORTIONS_NEGATIVE,
)

router = APIRouter(tags=["Personajes"])

PERSONAJES_UPLOAD_DIR = Path(__file__).resolve().parent.parent / "uploads" / "personajes"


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

    nuevo_personaje = Personaje(
        id_proyecto=proyecto_id,
        nombre=datos.nombre.strip(),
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

    # Extraer trigger word del registro / biblia para colocarlo primero en CLIP
    reg_estilo = obtener_estilo_de_registro(estilo_visual) or {}
    biblia_estilo = get_style_bible(estilo_visual) or {}
    trigger_word = (reg_estilo.get("trigger_word") or biblia_estilo.get("trigger_word") or "").strip()

    if es_modo_propio:
        tokens_estilo = get_style_tokens(estilo_visual)
        sp_limpio = (getattr(proyecto, "style_prompt", None) or "").strip()
        if sp_limpio and not esta_contaminado_bruguera(sp_limpio):
            if not tokens_estilo:
                tokens_estilo = sp_limpio
            elif sp_limpio.lower() not in tokens_estilo.lower() and tokens_estilo.lower() not in sp_limpio.lower():
                tokens_estilo = f"{tokens_estilo}, {sp_limpio}"
    else:
        tokens_estilo = get_style_tokens(estilo_visual)

    # Separar el trigger_word de los descriptores de técnica artística para no duplicarlo al final
    tokens_tecnica = (tokens_estilo or "").strip()
    if trigger_word and tokens_tecnica:
        partes_tec = [
            p.strip()
            for p in tokens_tecnica.split(",")
            if p.strip() and p.strip().lower() != trigger_word.lower()
        ]
        tokens_tecnica = ", ".join(partes_tec)

    # 2. Extraer SOLO la descripción cruda del personaje (ANTES de envolverla en la plantilla inglesa)
    if datos and datos.prompt_personalizado and len(datos.prompt_personalizado.strip()) > 3:
        descripcion_cruda = datos.prompt_personalizado.strip()
        if es_modo_propio and esta_contaminado_bruguera(descripcion_cruda):
            segmentos = [
                seg.strip()
                for seg in descripcion_cruda.split(",")
                if seg.strip() and not esta_contaminado_bruguera(seg)
            ]
            descripcion_cruda = ", ".join(segmentos).strip()
        # Eliminar restos de sesgo de personaje/estilo obsoleto si llegan desde borradores antiguos de UI
        seg_limpios = []
        for seg in descripcion_cruda.split(","):
            s = seg.strip()
            s_low = s.lower()
            if not s:
                continue
            if trigger_word and s_low == trigger_word.lower():
                continue
            if any(b in s_low for b in ("john buscema conan", "ferocious barbarian warrior", "official character concept art sheet")):
                continue
            if tokens_tecnica and s_low in tokens_tecnica.lower() and len(s) > 12:
                continue
            seg_limpios.append(s)
        descripcion_cruda = ", ".join(seg_limpios).strip()
    else:
        descripcion_cruda = ""

    if not descripcion_cruda:
        adn_desc = (personaje.adn_visual or personaje.descripcion_fisica or "").strip()
        vestimenta = (personaje.ropa_tipica or getattr(personaje, 'vestimenta', None) or "").strip()
        if vestimenta and vestimenta.lower() not in adn_desc.lower():
            adn_desc = f"{adn_desc}, {vestimenta}" if adn_desc else vestimenta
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

    # 5. Orden óptimo SDXL CLIP:
    #    [trigger_word] -> [1girl/1boy guardrail] -> [solo character portrait of Nombre, descripción] -> [adult proportions] -> [style_tokens técnica]
    bloques_prompt = []
    if trigger_word:
        bloques_prompt.append(trigger_word)

    if es_personaje_femenino:
        bloques_prompt.append("1girl, solo female character")
    elif es_personaje_masculino:
        bloques_prompt.append("1boy, solo male character")

    desc_low = descripcion_traducida.lower()
    if f"portrait of {personaje.nombre.lower()}" in desc_low or desc_low.startswith("solo character portrait"):
        bloques_prompt.append(descripcion_traducida)
    else:
        bloques_prompt.append(f"solo character portrait of {personaje.nombre}, {descripcion_traducida}")

    if aplicar_proporciones_adultas:
        bloques_prompt.append(ADULT_PROPORTIONS_POSITIVE)

    if tokens_tecnica and tokens_tecnica.lower() not in desc_low:
        bloques_prompt.append(tokens_tecnica)

    prompt_avatar = ", ".join(b.strip(" ,") for b in bloques_prompt if b and b.strip(" ,"))
    prompt_final = ai_router.asegurar_longitud_prompt(prompt_avatar, limite_max=1800)

    bloques_neg = []
    if es_personaje_femenino:
        bloques_neg.append("masculine, bearded man, bare chest")
    elif es_personaje_masculino:
        bloques_neg.append("female, woman, girl, feminine face, breasts, long feminine hair")
    if es_personaje_vestido:
        bloques_neg.append("shirtless, bare chest, topless, loincloth, muscular barbarian")
    if aplicar_proporciones_adultas:
        bloques_neg.append(ADULT_PROPORTIONS_NEGATIVE)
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

    return {
        "exito": True,
        "avatar_url": ruta_web,
        "prompt_usado": prompt_final,
        "prompt": prompt_final,
        "aspect_ratio": aspect_ratio,
        "personaje": personaje
    }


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
    y los añade como fichas de personajes si no existen aún en la base de datos.
    """
    from database.models import Capitulo
    from services.ai_router import generar_texto_guion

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

    candidatos = []
    if datos and isinstance(datos.get("personajes"), list):
        candidatos.extend(datos["personajes"])
    elif datos and isinstance(datos.get("personajes_sugeridos"), list):
        candidatos.extend(datos["personajes_sugeridos"])

    # 1. Intentar extraer de la sinopsis guardada en el proyecto
    if proyecto.sinopsis:
        try:
            data_sinopsis = json.loads(proyecto.sinopsis)
            if isinstance(data_sinopsis, dict) and "personajes_sugeridos" in data_sinopsis:
                candidatos.extend(data_sinopsis["personajes_sugeridos"])
        except Exception:
            pass

    # 2. Intentar extraer de los desgloses guion_json de los capítulos
    capitulos = db.query(Capitulo).filter(Capitulo.id_proyecto == proyecto_id).all()
    texto_capitulos_acumulado = []

    for cap in capitulos:
        if cap.sinopsis:
            texto_capitulos_acumulado.append(f"Capítulo {cap.numero} ({cap.titulo or ''}): {cap.sinopsis}")
        if cap.guion_json:
            try:
                g_data = json.loads(cap.guion_json) if isinstance(cap.guion_json, str) else cap.guion_json
                if isinstance(g_data, dict):
                    if "personajes" in g_data and isinstance(g_data["personajes"], list):
                        candidatos.extend(g_data["personajes"])
                    # Extraer menciones en escenas
                    escenas = g_data.get("escenas", [])
                    for esc in escenas:
                        for vin in esc.get("vinetas", []):
                            pers_vin = vin.get("personajes", [])
                            if isinstance(pers_vin, list):
                                for p_nom in pers_vin:
                                    if isinstance(p_nom, str) and p_nom.strip() and p_nom.strip().lower() not in personajes_existentes:
                                        candidatos.append({
                                            "nombre": p_nom.strip(),
                                            "rol": "secundario",
                                            "descripcion_fisica": f"Personaje que aparece en el Capítulo {cap.numero}",
                                            "ropa_tipica": "Atuendo acorde a la escena"
                                        })
            except Exception:
                pass

    # 3. Si aún no hay candidatos, usar LLM estructurado para extraerlos del contexto
    if not candidatos:
        try:
            contexto_narrativo = f"""Título: {proyecto.nombre}
Premisa: {proyecto.premisa or 'Aventura de manga profesional'}
Sinopsis: {proyecto.sinopsis or 'Historia y personajes de cómic'}
Capítulos: {' | '.join(texto_capitulos_acumulado[:4]) if texto_capitulos_acumulado else 'Capítulo inicial'}"""

            prompt_ext = f"""Analiza el contexto de esta obra manga y extrae la lista de personajes principales, aliados, rivales y antagonistas.

Contexto:
{contexto_narrativo}

Responde ÚNICAMENTE un JSON con este formato exacto:
[
  {{
    "nombre": "Nombre",
    "rol": "protagonista",
    "descripcion_fisica": "Rasgos físicos esenciales",
    "vestimenta": "Ropa característica",
    "personalidad": "Personalidad y actitud",
    "motivacion": "Objetivo principal"
  }}
]"""
            res_llm = generar_texto_guion(
                prompt=prompt_ext,
                system_prompt="Eres un editor manga experto en extracción y diseño de fichas de personajes.",
                json_mode=True
            )
            if isinstance(res_llm, list):
                candidatos.extend(res_llm)
            elif isinstance(res_llm, dict) and "personajes" in res_llm:
                candidatos.extend(res_llm["personajes"])
        except Exception as e_llm:
            print(f"⚠️ Extracción LLM de personajes falló: {e_llm}")

    creados = []
    for cand in candidatos:
        if not isinstance(cand, dict):
            continue
        nom = (cand.get("nombre") or "").strip()
        if not nom or nom.lower() in personajes_existentes:
            continue

        def _es_placeholder_conceptual(txt: Optional[str]) -> bool:
            if not txt or not isinstance(txt, str):
                return True
            t = txt.strip().lower()
            return not t or t.startswith("diseño narrativo conceptual:") or t.startswith("diseno narrativo conceptual:")

        rol_cand = (cand.get("rol") or "secundario").strip()
        personalidad_cand = (cand.get("personalidad") or "").strip()
        motivacion_cand = (cand.get("motivacion") or cand.get("arco") or cand.get("arco_narrativo") or "").strip()
        ropa_cand = (cand.get("ropa_tipica") or cand.get("vestimenta") or cand.get("atuendo") or cand.get("ropa") or "").strip()

        desc_candidatas = [
            cand.get("descripcion_fisica"),
            cand.get("descripcion"),
            cand.get("apariencia"),
            cand.get("aspecto"),
            cand.get("rasgos"),
            cand.get("perfil"),
        ]
        desc_final = next((d.strip() for d in desc_candidatas if not _es_placeholder_conceptual(d)), "")
        if not desc_final:
            partes_ctx = []
            if rol_cand:
                partes_ctx.append(f"Rol: {rol_cand}")
            if personalidad_cand:
                partes_ctx.append(personalidad_cand)
            if motivacion_cand:
                partes_ctx.append(motivacion_cand)
            desc_final = ". ".join(partes_ctx)

        nuevo = Personaje(
            id_proyecto=proyecto_id,
            nombre=nom,
            rol=rol_cand,
            descripcion_fisica=desc_final,
            ropa_tipica=ropa_cand,
            personalidad=personalidad_cand,
            motivacion=motivacion_cand,
            prompt_visual=cand.get("prompt_visual") or None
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
        "mensaje": f"Se han importado {len(creados)} personaje(s) desde el guion.",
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