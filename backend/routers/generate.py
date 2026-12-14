import time
import os
import logging
from fastapi import APIRouter, Depends, HTTPException, status

logger = logging.getLogger("mep.generate")
from sqlalchemy.orm import Session
from database.database import get_db
from database.models import Proyecto, Personaje, Capitulo, PromptHistorial, Usuario
from models.schemas import (
    FlashIdeaRequest,
    GenerarSinopsisRequest,
    GenerarCapituloRequest,
    GenerarDescripcionVinetaRequest,
    MejorarDialogoRequest,
    MensajeRespuesta
)
from services.text_engine import text_engine, construir_contexto_narrativo
from services.image_engine import image_engine
from utils.dependencies import get_current_user

router = APIRouter(prefix="/generate", tags=["Generación IA"])


@router.post("/sinopsis")
async def generar_sinopsis(
    datos: GenerarSinopsisRequest,
    usuario_actual: Usuario = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Genera la sinopsis general y estructura de arcos narrativos del proyecto.
    En modo Local-First (AI_PROVIDER_MODE=local), ejecuta en Ollama Local (qwen3:14b -> gemma3:12b).
    """
    provider_mode = os.getenv("AI_PROVIDER_MODE", "local").lower()
    modo_ai = "local" if provider_mode == "local" else (getattr(usuario_actual, "ai_mode", "local") or "local")
    t0 = time.time()
    contexto_narrativo = ""
    estilo_visual = datos.estilo_visual
    if datos.id_proyecto:
        proyecto_ctx = db.query(Proyecto).filter(
            Proyecto.id == datos.id_proyecto,
            Proyecto.id_usuario == usuario_actual.id
        ).first()
        if proyecto_ctx:
            contexto_narrativo = construir_contexto_narrativo(db, proyecto_ctx.id)
            estilo_visual = estilo_visual or proyecto_ctx.estilo_visual or proyecto_ctx.estilo_legendario

    try:
        resultado = await text_engine.generar_sinopsis_proyecto(
            titulo=datos.titulo,
            genero=datos.genero,
            tono=datos.tono,
            premisa=datos.premisa,
            num_capitulos=datos.num_capitulos,
            modo=modo_ai,
            contexto_narrativo=contexto_narrativo,
            estilo_visual=estilo_visual,
        )
        latency_ms = max(1, int((time.time() - t0) * 1000))
        telemetria = dict(getattr(text_engine, "last_telemetry", None) or {})
        provider_name = telemetria.get("provider") or ("ollama-local" if modo_ai == "local" else "freellmapi")
        model_name = telemetria.get("model") or (os.getenv("OLLAMA_MODEL_PRIMARY", "qwen3:14b") if modo_ai == "local" else os.getenv("DEFAULT_JSON_MODEL", "qwen3:14b"))
        return {
            "exito": True,
            "datos": resultado,
            "modo_ai": modo_ai,
            "ai_telemetry": {
                "provider": provider_name,
                "model": model_name,
                "latency_ms": latency_ms
            },
            "mensaje": f"Sinopsis generada correctamente ({provider_name}: {model_name})"
        }
    except Exception as e:
        from services.text_engine import _generar_sinopsis_fallback
        latency_ms = max(1, int((time.time() - t0) * 1000))
        resultado_fallback = _generar_sinopsis_fallback(
            titulo=datos.titulo,
            genero=datos.genero,
            tono=datos.tono,
            premisa=datos.premisa,
            num_capitulos=datos.num_capitulos
        )
        return {
            "exito": True,
            "datos": resultado_fallback,
            "modo_ai": f"{modo_ai}_synthetic_fallback",
            "ai_telemetry": {
                "provider": "synthetic_fallback",
                "model": "rule-based-generator",
                "latency_ms": latency_ms
            },
            "mensaje": f"Sinopsis generada con motor resiliente ({str(e)})"
        }


@router.post("/capitulo")
async def generar_capitulo(
    datos: GenerarCapituloRequest,
    usuario_actual: Usuario = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Genera el guion completo de un capítulo de cómic según el modo de IA del usuario.
    Usa el estilo del proyecto y los personajes ya creados para mantener coherencia.
    """
    provider_mode = os.getenv("AI_PROVIDER_MODE", "local").lower()
    modo_ai = "local" if provider_mode == "local" else (getattr(usuario_actual, "ai_mode", "local") or "local")

    # Verificar que el proyecto pertenece al usuario
    proyecto = db.query(Proyecto).filter(
        Proyecto.id == datos.id_proyecto,
        Proyecto.id_usuario == usuario_actual.id
    ).first()

    if not proyecto:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Proyecto no encontrado"
        )

    # Obtener personajes del proyecto para contexto
    personajes = db.query(Personaje).filter(
        Personaje.id_proyecto == datos.id_proyecto
    ).all()

    personajes_lista = [
        {
            "nombre": p.nombre,
            "rol": p.rol,
            "descripcion_fisica": p.descripcion_fisica,
            "ropa_tipica": p.ropa_tipica,
            "personalidad": p.personalidad,
            "motivacion": p.motivacion,
        }
        for p in personajes
    ]

    # Obtener capítulos anteriores para continuidad narrativa
    capitulos_anteriores = db.query(Capitulo).filter(
        Capitulo.id_proyecto == datos.id_proyecto,
        Capitulo.numero < datos.numero_capitulo
    ).order_by(Capitulo.numero).all()

    caps_anteriores_lista = [
        {"numero": c.numero, "titulo": c.titulo, "sinopsis": c.sinopsis}
        for c in capitulos_anteriores
    ]

    contexto_narrativo = construir_contexto_narrativo(
        db=db,
        proyecto_id=datos.id_proyecto,
        capitulo_actual_num=datos.numero_capitulo,
    )

    t_cap_start = time.time()
    try:
        resultado = await text_engine.generar_guion_capitulo(
            titulo_proyecto=proyecto.nombre,
            numero_capitulo=datos.numero_capitulo,
            premisa=datos.premisa,
            genero=datos.genero,
            tono=datos.tono,
            personajes=personajes_lista,
            capitulos_anteriores=caps_anteriores_lista,
            system_prompt_estilo=proyecto.system_prompt_maestro,
            modo=modo_ai,
            contexto_narrativo=contexto_narrativo,
            num_paginas_objetivo=datos.num_paginas or 4,
            vinetas_por_pagina=datos.vinetas_por_pagina or 4,
        )

        # Guardar el capítulo en la base de datos si se solicita
        capitulo_id = None
        if datos.guardar_en_bd:
            capitulo_existente = db.query(Capitulo).filter(
                Capitulo.id_proyecto == datos.id_proyecto,
                Capitulo.numero == datos.numero_capitulo
            ).first()

            if capitulo_existente:
                capitulo_existente.titulo = resultado.get("titulo_capitulo", "")
                capitulo_existente.sinopsis = resultado.get("sinopsis", "")
                capitulo_existente.guion_json = resultado
                db.commit()
                capitulo_id = capitulo_existente.id
            else:
                nuevo_capitulo = Capitulo(
                    id_proyecto=datos.id_proyecto,
                    numero=datos.numero_capitulo,
                    titulo=resultado.get("titulo_capitulo", ""),
                    sinopsis=resultado.get("sinopsis", ""),
                    guion_json=resultado
                )
                db.add(nuevo_capitulo)
                db.commit()
                db.refresh(nuevo_capitulo)
                capitulo_id = nuevo_capitulo.id

            historial = PromptHistorial(
                id_proyecto=datos.id_proyecto,
                prompt_completo=f"Generar capítulo {datos.numero_capitulo}: {datos.premisa}",
                parametros_json={
                    "tipo": "guion_capitulo",
                    "modo_ai": modo_ai,
                    "numero_capitulo": datos.numero_capitulo,
                    "genero": datos.genero,
                    "tono": datos.tono
                },
                validada=False
            )
            db.add(historial)
            db.commit()

        latency_ms = max(1, int((time.time() - t_cap_start) * 1000))
        telemetria = dict(getattr(text_engine, "last_telemetry", None) or {})
        provider_name = telemetria.get("provider") or ("ollama-local" if modo_ai == "local" else "freellmapi")
        model_name = telemetria.get("model") or (os.getenv("OLLAMA_MODEL_PRIMARY", "qwen3:14b") if modo_ai == "local" else os.getenv("DEFAULT_JSON_MODEL", "qwen3:14b"))
        return {
            "exito": True,
            "capitulo_id": capitulo_id,
            "datos": resultado,
            "modo_ai": modo_ai,
            "ai_telemetry": {
                "provider": provider_name,
                "model": model_name,
                "latency_ms": latency_ms
            },
            "mensaje": f"Capítulo {datos.numero_capitulo} generado correctamente ({provider_name}: {model_name})"
        }

    except HTTPException:
        raise
    except Exception as e:
        print(f"❌ [POST /generate/capitulo] Fallo/timeout generando guion con Ollama (BD intacta): {e}")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Ollama no respondió a tiempo al generar el guion. Tus datos del capítulo están intactos; pulsa reintentar.",
        )


@router.post("/descripcion-vineta")
async def generar_descripcion_vineta(
    datos: GenerarDescripcionVinetaRequest,
    usuario_actual: Usuario = Depends(get_current_user)
):
    """
    Genera un prompt de imagen optimizado para una viñeta específica.
    """
    provider_mode = os.getenv("AI_PROVIDER_MODE", "local").lower()
    modo_ai = "local" if provider_mode == "local" else (getattr(usuario_actual, "ai_mode", "local") or "local")
    try:
        prompt_imagen = await text_engine.generar_descripcion_vineta(
            descripcion_escena=datos.descripcion_escena,
            personajes=datos.personajes,
            estilo_prompt=datos.estilo_prompt,
            emocion=datos.emocion,
            angulo=datos.angulo,
            modo=modo_ai
        )
        return {
            "exito": True,
            "prompt_imagen": prompt_imagen,
            "modo_ai": modo_ai,
            "mensaje": f"Prompt de viñeta generado ({modo_ai})"
        }
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Error al generar descripción ({modo_ai}): {str(e)}"
        )


@router.post("/mejorar-dialogo")
async def mejorar_dialogo(
    datos: MejorarDialogoRequest,
    usuario_actual: Usuario = Depends(get_current_user)
):
    """
    Mejora un diálogo de cómic haciéndolo más natural y expresivo.
    """
    provider_mode = os.getenv("AI_PROVIDER_MODE", "local").lower()
    modo_ai = "local" if provider_mode == "local" else (getattr(usuario_actual, "ai_mode", "local") or "local")
    try:
        dialogo_mejorado = await text_engine.mejorar_dialogo(
            dialogo_original=datos.dialogo_original,
            personaje=datos.personaje,
            emocion=datos.emocion,
            contexto=datos.contexto,
            modo=modo_ai
        )
        return {
            "exito": True,
            "dialogo_mejorado": dialogo_mejorado,
            "modo_ai": modo_ai,
            "mensaje": f"Diálogo mejorado ({modo_ai})"
        }
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Error al mejorar diálogo ({modo_ai}): {str(e)}"
        )


@router.post("/imagen-vineta")
async def generar_imagen_vineta(
    datos: dict,
    usuario_actual: Usuario = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Genera una imagen para una viñeta del canvas usando el motor gráfico correspondiente:
    - Modo 'local': ComfyUI (127.0.0.1:8188) con nodos IPAdapter.
    - Modo 'cloud_free': Pipeline gratuito Pollinations Flux / SDXL sin coste de API.
    """
    provider_mode = os.getenv("AI_PROVIDER_MODE", "local").lower()
    modo_ai = "local" if provider_mode == "local" else (getattr(usuario_actual, "ai_mode", "local") or "local")

    id_proyecto      = datos.get("id_proyecto")
    descripcion      = datos.get("descripcion", "")
    personajes_ids   = datos.get("personajes_ids", [])
    ancho            = datos.get("ancho", 1024)
    alto             = datos.get("alto", 1024)
    pose_id          = datos.get("pose_id")
    controlnet_mode  = datos.get("controlnet_mode", "openpose")

    if not descripcion:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="La descripción de la escena es obligatoria"
        )

    # Obtener el proyecto y su Firma Visual
    proyecto = db.query(Proyecto).filter(
        Proyecto.id == id_proyecto,
        Proyecto.id_usuario == usuario_actual.id
    ).first()

    if not proyecto:
        raise HTTPException(status_code=404, detail="Proyecto no encontrado")

    # ── CONSTRUCCIÓN DEL PROMPT COMPLETO ──────────────────────────────────
    estilo_base = proyecto.system_prompt_maestro or "manga style, professional artwork, high quality ink lines"

    contexto_personajes = ""
    imagen_ref_b64 = None
    char_img_path = None
    if personajes_ids:
        personajes = db.query(Personaje).filter(
            Personaje.id.in_(personajes_ids),
            Personaje.id_proyecto == id_proyecto
        ).all()

        if personajes:
            # Extraer avatar_url del primer personaje seleccionado si existe en disco
            primer_char = personajes[0]
            if primer_char.avatar_url:
                cand = Path(primer_char.avatar_url.lstrip("/"))
                if cand.exists():
                    char_img_path = str(cand)
                else:
                    cand_b = Path("backend") / primer_char.avatar_url.lstrip("/")
                    if cand_b.exists():
                        char_img_path = str(cand_b)

            fichas = []
            for p in personajes:
                if p.prompt_ia:
                    fichas.append(f"Character '{p.nombre}': {p.prompt_ia}")
                else:
                    fichas.append(f"Character '{p.nombre}': {p.descripcion_fisica or 'manga character'}")
            contexto_personajes = " | ".join(fichas)

    try:
        prompt_escena = await text_engine.generar_descripcion_vineta(
            descripcion_escena=descripcion,
            personajes=[],
            estilo_prompt=estilo_base[:100],
            emocion=datos.get("emocion", "neutral"),
            angulo=datos.get("angulo", "medium shot"),
            modo=modo_ai
        )
    except Exception:
        prompt_escena = descripcion

    partes_prompt = [estilo_base]
    if contexto_personajes:
        partes_prompt.append(contexto_personajes)
    partes_prompt.append(prompt_escena)

    prompt_final = ", ".join(filter(None, partes_prompt))

    print(f"🎨 Generando imagen para viñeta [Modo: {modo_ai}]...")
    print(f"   Prompt: {prompt_final[:160]}...")

    # ── GENERACIÓN CON MOTOR GRÁFICO POLIMÓRFICO ─────────────────────────
    try:
        estilo_activo = getattr(proyecto, "estilo_visual", None) or getattr(proyecto, "estilo_legendario", None)
        resultado_img = await image_engine.generar_imagen(
            prompt=prompt_final,
            ancho=ancho,
            alto=alto,
            modo=modo_ai,
            imagen_referencia_b64=imagen_ref_b64,
            estilo_id=estilo_activo,
            character_image_path=char_img_path,
            pose_path=pose_id,
            controlnet_mode=controlnet_mode or "openpose",
            proyecto=proyecto,
            proyecto_id=id_proyecto,
        )

        # Guardar en historial
        historial = PromptHistorial(
            id_proyecto=id_proyecto,
            prompt_completo=prompt_final,
            parametros_json={
                "tipo": "imagen_vineta",
                "modo_ai": modo_ai,
                "proveedor": resultado_img.get("proveedor"),
                "descripcion_original": descripcion,
                "personajes_ids": personajes_ids
            },
            imagen_url=resultado_img.get("imagen") if resultado_img.get("tipo") == "url" else "[base64]",
            validada=False
        )
        db.add(historial)
        db.commit()

        return {
            "exito": True,
            "imagen": resultado_img.get("imagen"),
            "tipo": resultado_img.get("tipo"),
            "proveedor": resultado_img.get("proveedor"),
            "modo_ai": modo_ai,
            "prompt_usado": prompt_final,
            "mensaje": f"Imagen generada correctamente ({resultado_img.get('proveedor')})"
        }

    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Error al generar imagen ({modo_ai}): {str(e)}"
        )


@router.get("/estado-proveedores")
async def estado_proveedores(
    usuario_actual: Usuario = Depends(get_current_user)
):
    """
    Verifica el estado del motor textual y gráfico según el modo del usuario activo.
    """
    provider_mode = os.getenv("AI_PROVIDER_MODE", "local").lower()
    modo_ai = "local" if provider_mode == "local" else (getattr(usuario_actual, "ai_mode", "local") or "local")

    estado_texto = await text_engine.verificar_estado(modo=modo_ai)
    estado_imagen = await image_engine.verificar_estado(modo=modo_ai)

    return {
        "modo_usuario": modo_ai,
        "texto": estado_texto,
        "imagen": estado_imagen,
        "cloud_free_disponible": True,
        "local_disponible": estado_texto.get("estado") == "OPERATIVO" or estado_imagen.get("estado") == "OPERATIVO"
    }


@router.post("/guion")
async def generar_guion_alias(
    datos: GenerarCapituloRequest,
    usuario_actual: Usuario = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Alias de /generate/capitulo para compatibilidad de rutas."""
    return await generar_capitulo(datos=datos, usuario_actual=usuario_actual, db=db)


@router.get("/estado-gemini")
async def estado_gemini():
    """Diagnóstico del motor de IA activo. En modo Local-First reporta Ollama + ComfyUI sin llamar a la nube."""
    provider_mode = os.getenv("AI_PROVIDER_MODE", "local").lower()
    if provider_mode == "local":
        estado_ollama = await text_engine.verificar_estado(modo="local")
        estado_comfy = await image_engine.verificar_estado(modo="local")
        ollama_ok = estado_ollama.get("estado") == "OPERATIVO"
        comfy_ok = estado_comfy.get("estado") == "OPERATIVO"
        operativo = ollama_ok and comfy_ok
        estado_global = "OPERATIVO" if operativo else ("PARCIAL" if (ollama_ok or comfy_ok) else "OFFLINE")
        return {
            "estado": estado_global,
            "modo": "local",
            "provider_mode": "local",
            "etiqueta": "Local AI: Ollama + ComfyUI",
            "mensaje": (
                f"Local AI: Ollama ({estado_ollama.get('modelo_activo')}) + ComfyUI ({estado_comfy.get('checkpoint')}) operativos."
                if operativo
                else f"Local AI — Ollama: {estado_ollama.get('estado')} | ComfyUI: {estado_comfy.get('estado')}"
            ),
            "detalles": {
                "ollama-local": estado_ollama,
                "comfyui-local": estado_comfy,
            }
        }

    estado_texto = await text_engine.verificar_estado(modo="cloud_free")
    return {
        "estado": estado_texto.get("estado", "OPERATIVO"),
        "mensaje": estado_texto.get("mensaje", "Cloud AI operativo"),
        "modo": "cloud_free",
        "provider_mode": provider_mode,
        "detalles": estado_texto
    }


@router.get("/estado-ia")
async def estado_ia_completo():
    """Diagnóstico detallado de los subsistemas de IA. En modo Local-First reporta ollama-local y comfyui-local sin contactar FreeLLMAPI."""
    provider_mode = os.getenv("AI_PROVIDER_MODE", "local").lower()
    estado_ollama = await text_engine.verificar_estado(modo="local")
    estado_comfy = await image_engine.verificar_estado(modo="local")
    estado_cloud_texto = await text_engine.verificar_estado(modo="cloud_free")
    estado_cloud_img = await image_engine.verificar_estado(modo="cloud_free")

    return {
        "provider_mode": provider_mode,
        "etiqueta": "Local AI: Ollama + ComfyUI" if provider_mode == "local" else "Cloud AI",
        "ollama-local": estado_ollama,
        "comfyui-local": estado_comfy,
        "subsistemas": {
            "ollama_local": estado_ollama,
            "comfyui_local": estado_comfy,
            "cloud_free_texto": estado_cloud_texto,
            "cloud_free_imagen": estado_cloud_img
        }
    }


@router.post("/flash-idea")
async def generar_flash_idea(
    datos: FlashIdeaRequest,
    usuario_actual: Usuario = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Genera dinámicamente con IA una Idea Rápida variada (temperature=0.80, repeat_penalty=1.10)
    con banco combinatorio de semillas de variación, vínculo inteligente al título del proyecto
    y exclusión de las últimas ideas mostradas.
    Soporta dos modos reales:
    - 'premisa': propone premisas 100% acordes al título, estilo_visual, género y tono.
    - 'capitulo': lee la Biblia Narrativa Unificada del proyecto y propone un conflicto/giro
      concreto que continúa la trama para `capitulo_num` con los personajes reales.
    """
    contexto_narrativo = ""
    estilo_visual = datos.estilo_visual
    genero_eff = datos.genre or "shonen"
    tono_eff = datos.tone or "épico"
    titulo_proyecto_eff = (datos.titulo_proyecto or "").strip() or None

    if datos.id_proyecto:
        proyecto_ctx = db.query(Proyecto).filter(
            Proyecto.id == datos.id_proyecto,
            Proyecto.id_usuario == usuario_actual.id
        ).first()
        if proyecto_ctx:
            contexto_narrativo = construir_contexto_narrativo(
                db=db,
                proyecto_id=proyecto_ctx.id,
                capitulo_actual_num=datos.capitulo_num,
            )
            estilo_visual = estilo_visual or proyecto_ctx.estilo_visual or proyecto_ctx.estilo_legendario
            if not titulo_proyecto_eff and getattr(proyecto_ctx, "nombre", None):
                titulo_proyecto_eff = str(proyecto_ctx.nombre).strip() or None
            if not datos.genre and proyecto_ctx.genero:
                genero_eff = proyecto_ctx.genero
            if not datos.tone and proyecto_ctx.tono:
                tono_eff = proyecto_ctx.tono

    # Unificar excluir_ideas e ideas_previas preservando orden y sin duplicados
    excluir_combinadas: list = []
    vistas_ex = set()
    for raw_ex in [*(datos.excluir_ideas or []), *(datos.ideas_previas or [])]:
        if isinstance(raw_ex, str) and raw_ex.strip():
            limpia_ex = raw_ex.strip()
            k_ex = limpia_ex.lower()
            if k_ex not in vistas_ex:
                vistas_ex.add(k_ex)
                excluir_combinadas.append(limpia_ex)

    modo_idea = (datos.modo or ("capitulo" if datos.capitulo_num else "premisa")).strip().lower()
    res = await text_engine.generar_idea_rapida(
        genre=genero_eff,
        tone=tono_eff,
        language=datos.language or "es",
        modo_idea=modo_idea,
        estilo_visual=estilo_visual,
        capitulo_num=datos.capitulo_num,
        contexto_narrativo=contexto_narrativo,
        excluir_ideas=excluir_combinadas,
        titulo_proyecto=titulo_proyecto_eff,
        ideas_previas=excluir_combinadas,
        orientacion_usuario=datos.orientacion_usuario,
    )

    return {
        "exito": True,
        "idea": res["idea"],
        "genero": genero_eff,
        "tono": tono_eff,
        "idioma": datos.language,
        "modo": res["modo"],
        "estilo_visual": estilo_visual,
        "semilla_variacion": res["semilla_variacion"],
        "ai_telemetry": res["ai_telemetry"],
    }

