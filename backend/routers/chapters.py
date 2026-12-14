# routers/chapters.py
# CRUD de capítulos y páginas para el editor de cómics.
# Gestiona la estructura narrativa y el guardado del canvas.

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from typing import List, Any
import json

from database.database import get_db
from database.models import Capitulo, Pagina, Proyecto, Usuario
from services.text_engine import _extraer_y_normalizar_plano_vineta
from models.schemas import (
    CapituloCrearRequest,
    CapituloActualizarRequest,
    CapituloRespuesta,
    CapituloConPaginasRespuesta,
    CapituloPublishStatusRequest,
    PaginaCrearRequest,
    PaginaRespuesta,
    PaginaGuardarRequest,
    MensajeRespuesta
)
from utils.dependencies import get_current_user

router = APIRouter(prefix="/chapters", tags=["Capítulos y Páginas"])


def _normalizar_planos_guion_json(guion_raw: Any) -> Any:
    """
    Normaliza prefijos redundantes de plano ('Plano general: ...', 'Primer plano: ...', etc.)
    en guiones ya guardados en BD al cargarlos o guardarlos, sincronizando `plano` y `angulo_camara`.
    """
    if not guion_raw:
        return guion_raw
    era_str = isinstance(guion_raw, str)
    datos = guion_raw
    if era_str:
        try:
            datos = json.loads(guion_raw)
        except Exception:
            return guion_raw
    if not isinstance(datos, dict):
        return guion_raw

    cambiado = False
    for clave_lista in ("escenas", "paginas", "pages"):
        lista = datos.get(clave_lista)
        if not isinstance(lista, list):
            continue
        nuevas_pags = []
        for pag in lista:
            if not isinstance(pag, dict):
                nuevas_pags.append(pag)
                continue
            vinetas = pag.get("vinetas")
            if isinstance(vinetas, list):
                nuevas_vins = []
                for vin in vinetas:
                    if isinstance(vin, dict):
                        norm = _extraer_y_normalizar_plano_vineta(vin)
                        if norm != vin:
                            cambiado = True
                        nuevas_vins.append(norm)
                    else:
                        nuevas_vins.append(vin)
                pag_copia = dict(pag)
                pag_copia["vinetas"] = nuevas_vins
                nuevas_pags.append(pag_copia)
            else:
                nuevas_pags.append(pag)
        datos[clave_lista] = nuevas_pags

    if not cambiado:
        return guion_raw
    return json.dumps(datos, ensure_ascii=False) if era_str else datos


# ─── CAPÍTULOS ───────────────────────────────────────────────────────────────

@router.post("/{proyecto_id}",
             response_model=CapituloRespuesta,
             status_code=status.HTTP_201_CREATED)
async def crear_capitulo(
    proyecto_id: int,
    datos: CapituloCrearRequest,
    usuario_actual: Usuario = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Crea un nuevo capítulo en el proyecto."""
    proyecto = db.query(Proyecto).filter(
        Proyecto.id == proyecto_id,
        Proyecto.id_usuario == usuario_actual.id
    ).first()
    if not proyecto:
        raise HTTPException(status_code=404, detail="Proyecto no encontrado")

    # Normalizar número de capítulo y campos
    num = datos.numero
    if num is None or num <= 0:
        max_cap = db.query(Capitulo.numero).filter(Capitulo.id_proyecto == proyecto_id).order_by(Capitulo.numero.desc()).first()
        num = (max_cap[0] + 1) if max_cap else 1

    sinopsis_val = datos.sinopsis or getattr(datos, 'resumen', None) or ""
    guion_val = datos.guion_json or getattr(datos, 'escenas_json', None)
    titulo_val = datos.titulo or f"Capítulo {num}"

    existente = db.query(Capitulo).filter(
        Capitulo.id_proyecto == proyecto_id,
        Capitulo.numero == num
    ).first()

    if existente:
        if datos.titulo:
            existente.titulo = datos.titulo
        if sinopsis_val:
            existente.sinopsis = sinopsis_val
        if guion_val:
            existente.guion_json = guion_val
        capitulo_obj = existente
    else:
        nuevo = Capitulo(
            id_proyecto=proyecto_id,
            numero=num,
            titulo=titulo_val,
            sinopsis=sinopsis_val,
            guion_json=guion_val
        )
        db.add(nuevo)
        capitulo_obj = nuevo

    # Propagar a nivel de proyecto solo si el proyecto aún no tiene sinopsis / guion oficial guardado
    if sinopsis_val and not (proyecto.sinopsis or "").strip():
        proyecto.sinopsis = sinopsis_val
    if guion_val and not proyecto.guion_json:
        proyecto.guion_json = guion_val

    db.commit()
    db.refresh(capitulo_obj)
    return capitulo_obj


@router.get("/{proyecto_id}",
            response_model=List[CapituloConPaginasRespuesta])
async def listar_capitulos(
    proyecto_id: int,
    usuario_actual: Usuario = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Devuelve todos los capítulos del proyecto con sus páginas incluidas.
    Ordenados por número de capítulo ascendente.
    """
    proyecto = db.query(Proyecto).filter(
        Proyecto.id == proyecto_id,
        Proyecto.id_usuario == usuario_actual.id
    ).first()
    if not proyecto:
        raise HTTPException(status_code=404, detail="Proyecto no encontrado")

    capitulos = db.query(Capitulo).filter(
        Capitulo.id_proyecto == proyecto_id
    ).order_by(Capitulo.numero).all()

    for cap in capitulos:
        if cap.guion_json:
            cap.guion_json = _normalizar_planos_guion_json(cap.guion_json)

    return capitulos


@router.patch("/{proyecto_id}/capitulo/{capitulo_id}",
              response_model=CapituloRespuesta)
async def actualizar_capitulo(
    proyecto_id: int,
    capitulo_id: int,
    datos: CapituloActualizarRequest,
    usuario_actual: Usuario = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Actualiza los datos de un capítulo (título, sinopsis/guion, desglose JSON)."""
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

    if datos.titulo is not None:
        capitulo.titulo = datos.titulo
    sinopsis_val = datos.sinopsis if datos.sinopsis is not None else getattr(datos, 'resumen', None)
    if sinopsis_val is not None:
        capitulo.sinopsis = sinopsis_val
        if not (proyecto.sinopsis or "").strip():
            proyecto.sinopsis = sinopsis_val
    guion_val = datos.guion_json if datos.guion_json is not None else getattr(datos, 'escenas_json', None)
    if guion_val is not None:
        guion_val = _normalizar_planos_guion_json(guion_val)
        capitulo.guion_json = guion_val
        if not proyecto.guion_json:
            proyecto.guion_json = guion_val

    db.commit()
    db.refresh(capitulo)
    return capitulo


@router.delete("/{proyecto_id}/capitulo/{capitulo_id}",
               response_model=MensajeRespuesta)
async def eliminar_capitulo(
    proyecto_id: int,
    capitulo_id: int,
    usuario_actual: Usuario = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Elimina un capítulo y todas sus páginas (cascade)."""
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

    titulo = capitulo.titulo
    db.delete(capitulo)
    db.commit()

    return MensajeRespuesta(
        mensaje=f"Capítulo '{titulo}' eliminado",
        exito=True
    )


# ─── PÁGINAS ─────────────────────────────────────────────────────────────────

@router.post("/{proyecto_id}/capitulo/{capitulo_id}/pagina",
             response_model=PaginaRespuesta,
             status_code=status.HTTP_201_CREATED)
async def crear_pagina(
    proyecto_id: int,
    capitulo_id: int,
    datos: PaginaCrearRequest,
    usuario_actual: Usuario = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Crea una nueva página en un capítulo."""
    # Verificar acceso al proyecto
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

    # Verificar que el número de página no existe ya en este capítulo
    existente = db.query(Pagina).filter(
        Pagina.id_capitulo == capitulo_id,
        Pagina.numero == datos.numero
    ).first()
    if existente:
        raise HTTPException(
            status_code=400,
            detail=f"Ya existe la página {datos.numero} en este capítulo"
        )

    nueva = Pagina(
        id_capitulo=capitulo_id,
        numero=datos.numero,
        layout_template=datos.layout_template or "blank",
        canvas_json=None
    )
    db.add(nueva)
    db.commit()
    db.refresh(nueva)
    return nueva


@router.get("/{proyecto_id}/pagina/{pagina_id}",
            response_model=PaginaRespuesta)
async def obtener_pagina(
    proyecto_id: int,
    pagina_id: int,
    usuario_actual: Usuario = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Devuelve los datos completos de una página, incluido el canvas_json."""
    proyecto = db.query(Proyecto).filter(
        Proyecto.id == proyecto_id,
        Proyecto.id_usuario == usuario_actual.id
    ).first()
    if not proyecto:
        raise HTTPException(status_code=404, detail="Proyecto no encontrado")

    pagina = (
        db.query(Pagina)
        .join(Capitulo, Pagina.id_capitulo == Capitulo.id)
        .filter(
            Pagina.id == pagina_id,
            Capitulo.id_proyecto == proyecto_id
        )
        .first()
    )
    if not pagina:
        raise HTTPException(status_code=404, detail="Página no encontrada")

    return pagina


@router.put("/{proyecto_id}/pagina/{pagina_id}/guardar",
            response_model=MensajeRespuesta)
async def guardar_canvas(
    proyecto_id: int,
    pagina_id: int,
    datos: PaginaGuardarRequest,
    usuario_actual: Usuario = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Guarda el estado del canvas de Fabric.js en la base de datos.
    Este endpoint se llama automáticamente cada 30 segundos
    y también al cerrar la página.
    """
    proyecto = db.query(Proyecto).filter(
        Proyecto.id == proyecto_id,
        Proyecto.id_usuario == usuario_actual.id
    ).first()
    if not proyecto:
        raise HTTPException(status_code=404, detail="Proyecto no encontrado")

    pagina = (
        db.query(Pagina)
        .join(Capitulo, Pagina.id_capitulo == Capitulo.id)
        .filter(
            Pagina.id == pagina_id,
            Capitulo.id_proyecto == proyecto_id
        )
        .first()
    )
    if not pagina:
        raise HTTPException(status_code=404, detail="Página no encontrada")

    # Normalizar canvas_json a string JSON si llega como dict/list
    import base64
    import json
    import time
    from pathlib import Path

    if isinstance(datos.canvas_json, (dict, list)):
        pagina.canvas_json = json.dumps(datos.canvas_json, ensure_ascii=False)
    else:
        pagina.canvas_json = datos.canvas_json

    if datos.thumbnail_url:
        thumb = datos.thumbnail_url.strip()
        if thumb.startswith("data:image/") and "," in thumb:
            try:
                header, b64_data = thumb.split(",", 1)
                ext = "png"
                if "jpeg" in header or "jpg" in header:
                    ext = "jpg"
                elif "webp" in header:
                    ext = "webp"
                paginas_dir = Path("uploads/paginas")
                paginas_dir.mkdir(parents=True, exist_ok=True)
                filename = f"proyecto_{proyecto_id}_pag_{pagina_id}.{ext}"
                (paginas_dir / filename).write_bytes(base64.b64decode(b64_data))
                pagina.thumbnail_url = f"/uploads/paginas/{filename}?v={int(time.time())}"
            except Exception as err:
                print(f"[chapters.guardar_canvas] Aviso decodificando preview base64: {err}")
                pagina.thumbnail_url = thumb
        else:
            pagina.thumbnail_url = thumb

    db.commit()

    return MensajeRespuesta(
        mensaje="Canvas guardado correctamente",
        exito=True,
        datos={"thumbnail_url": pagina.thumbnail_url}
    )


@router.delete("/{proyecto_id}/pagina/{pagina_id}",
               response_model=MensajeRespuesta)
async def eliminar_pagina(
    proyecto_id: int,
    pagina_id: int,
    usuario_actual: Usuario = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Elimina una página y todas sus viñetas (cascade)."""
    proyecto = db.query(Proyecto).filter(
        Proyecto.id == proyecto_id,
        Proyecto.id_usuario == usuario_actual.id
    ).first()
    if not proyecto:
        raise HTTPException(status_code=404, detail="Proyecto no encontrado")

    pagina = db.query(Pagina).filter(
        Pagina.id == pagina_id
    ).first()
    if not pagina:
        raise HTTPException(status_code=404, detail="Página no encontrada")

    db.delete(pagina)
    db.commit()

    return MensajeRespuesta(
        mensaje=f"Página {pagina.numero} eliminada",
        exito=True
    )


# ─── PUBLICACIÓN, MONETIZACIÓN Y ENGAGEMENT ────────────────────────────────

@router.patch("/{proyecto_id}/capitulo/{capitulo_id}/publish-status",
              response_model=CapituloRespuesta)
async def actualizar_estado_publicacion(
    proyecto_id: int,
    capitulo_id: int,
    datos: CapituloPublishStatusRequest,
    usuario_actual: Usuario = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Actualiza si el capítulo es público, premium o acceso anticipado."""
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

    if datos.is_published is not None:
        capitulo.is_published = datos.is_published
    if datos.is_premium is not None:
        capitulo.is_premium = datos.is_premium
    if datos.early_access is not None:
        capitulo.early_access = datos.early_access

    db.commit()
    db.refresh(capitulo)
    return capitulo


@router.post("/{proyecto_id}/capitulo/{capitulo_id}/like",
             response_model=MensajeRespuesta)
async def registrar_like(
    proyecto_id: int,
    capitulo_id: int,
    db: Session = Depends(get_db)
):
    """Incrementa el contador de likes del capítulo."""
    capitulo = db.query(Capitulo).filter(
        Capitulo.id == capitulo_id,
        Capitulo.id_proyecto == proyecto_id
    ).first()
    if not capitulo:
        raise HTTPException(status_code=404, detail="Capítulo no encontrado")

    capitulo.likes_count = (capitulo.likes_count or 0) + 1
    db.commit()

    return MensajeRespuesta(
        mensaje="Like registrado",
        exito=True,
        datos={"likes_count": capitulo.likes_count}
    )


@router.post("/{proyecto_id}/capitulo/{capitulo_id}/view",
             response_model=MensajeRespuesta)
async def registrar_lectura(
    proyecto_id: int,
    capitulo_id: int,
    db: Session = Depends(get_db)
):
    """Incrementa el contador de visualizaciones/lecturas del capítulo."""
    capitulo = db.query(Capitulo).filter(
        Capitulo.id == capitulo_id,
        Capitulo.id_proyecto == proyecto_id
    ).first()
    if not capitulo:
        raise HTTPException(status_code=404, detail="Capítulo no encontrado")

    capitulo.views_count = (capitulo.views_count or 0) + 1
    db.commit()

    return MensajeRespuesta(
        mensaje="Lectura registrada",
        exito=True,
        datos={"views_count": capitulo.views_count}
    )