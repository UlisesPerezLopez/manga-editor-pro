# image_engine.py
# Motor gráfico unificado y modular para MEP — Manga Editor Pro.
# En modo 'local' (por defecto), delega completamente en image_generator.py con ComfyUI Local.
# En modo 'cloud_free', pipeline secundario Pollinations Flux/SDXL.

import os
import json
import base64
import uuid
import urllib.parse
import asyncio
from typing import Optional, Dict, Any, Tuple
from pathlib import Path
import httpx
from dotenv import load_dotenv

env_path = Path(__file__).resolve().parent.parent / ".env"
load_dotenv(dotenv_path=env_path)
load_dotenv()

COMFYUI_BASE_URL = os.getenv("COMFYUI_BASE_URL", "http://127.0.0.1:8188").rstrip("/")
COMFYUI_CHECKPOINT = os.getenv("COMFYUI_CHECKPOINT", "animagineXL40_v4Opt.safetensors")
POLLINATIONS_IMAGE_URL = os.getenv("POLLINATIONS_IMAGE_URL", "https://image.pollinations.ai").rstrip("/")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()


class ImageEngine:
    """
    Motor de generación de imágenes modular para viñetas y arte de manga.
    En modo Local-First delega en image_generator.py (ComfyUI Local API).
    """

    def __init__(self):
        self.comfyui_url = COMFYUI_BASE_URL
        self.checkpoint = COMFYUI_CHECKPOINT
        self.pollinations_url = POLLINATIONS_IMAGE_URL

    # ─── MODO LOCAL: DELEGACIÓN COMPLETA EN IMAGE_GENERATOR ─────────────────

    async def _generar_local_comfyui(
        self,
        prompt: str,
        ancho: int = 1024,
        alto: int = 1024,
        imagen_referencia_b64: Optional[str] = None,
        estilo_id: Optional[str] = None,
        character_image_path: Optional[str] = None,
        pose_path: Optional[str] = None,
        controlnet_mode: str = "openpose",
        workflow_hint: Optional[str] = None,
        proyecto: Optional[Any] = None,
        proyecto_id: Optional[int] = None,
    ) -> Tuple[str, str, Dict[str, Any]]:
        """
        Delega la ejecución en image_generator.generar_imagen_comfyui_local.
        Retorna: (ruta_o_url, tipo, telemetria).
        """
        from services.image_generator import generar_imagen_comfyui_local

        # Si viene imagen_referencia_b64 en vez de ruta de archivo, guardarla temporalmente
        char_path = character_image_path
        if not char_path and imagen_referencia_b64:
            try:
                b64_clean = imagen_referencia_b64.split(",")[-1]
                raw_bytes = base64.b64decode(b64_clean)
                tmp_dir = Path("uploads/temp")
                tmp_dir.mkdir(parents=True, exist_ok=True)
                tmp_file = tmp_dir / f"ref_{uuid.uuid4().hex[:8]}.png"
                with open(tmp_file, "wb") as f:
                    f.write(raw_bytes)
                char_path = str(tmp_file)
            except Exception as e:
                print(f"⚠️ Error procesando imagen_referencia_b64: {e}")

        size_str = f"{ancho}x{alto}"
        ruta_local, telemetry = generar_imagen_comfyui_local(
            prompt=prompt,
            size=size_str,
            proyecto_id=proyecto_id,
            subdirectorio="vinetas",
            estilo_id=estilo_id,
            character_image_path=char_path,
            pose_path=pose_path,
            controlnet_mode=controlnet_mode,
            workflow_hint=workflow_hint,
            proyecto=proyecto,
        )
        return ruta_local, "url", telemetry

    # ─── MODO CLOUD FREE: PIPELINE GRATUITO SIN API KEY ──────────────────────

    async def _generar_cloud_free(
        self,
        prompt: str,
        ancho: int = 1024,
        alto: int = 1024
    ) -> Tuple[str, str]:
        """
        Genera imágenes usando el pipeline gratuito Pollinations Flux / SDXL.
        """
        encoded_prompt = urllib.parse.quote(prompt)
        seed = int(uuid.uuid4().int % 10000000)

        image_url = (
            f"{self.pollinations_url}/prompt/{encoded_prompt}"
            f"?width={ancho}&height={alto}&model=flux&nologo=true&enhance=false&seed={seed}"
        )

        try:
            async with httpx.AsyncClient(timeout=60.0, follow_redirects=True) as client:
                resp = await client.get(image_url)
                if resp.status_code == 200:
                    b64_img = base64.b64encode(resp.content).decode("utf-8")
                    mime = resp.headers.get("content-type", "image/png")
                    return f"data:{mime};base64,{b64_img}", "base64"
                return image_url, "url"
        except Exception as e:
            print(f"⚠️ Pollinations descarga directa con fallback a URL: {e}")
            return image_url, "url"

    # ─── MÉTODO PÚBLICO PRINCIPAL ────────────────────────────────────────────

    async def generar_imagen(
        self,
        prompt: str,
        ancho: int = 1024,
        alto: int = 1024,
        modo: str = "local",
        imagen_referencia_b64: Optional[str] = None,
        estilo_id: Optional[str] = None,
        character_image_path: Optional[str] = None,
        pose_path: Optional[str] = None,
        controlnet_mode: str = "openpose",
        workflow_hint: Optional[str] = None,
        proyecto: Optional[Any] = None,
        proyecto_id: Optional[int] = None,
    ) -> Dict[str, Any]:
        """
        Punto de entrada universal para generación de imágenes en viñetas.
        En modo Local-First (AI_PROVIDER_MODE=local), delega exclusivamente en image_generator.py (ComfyUI Local).
        """
        provider_mode = os.getenv("AI_PROVIDER_MODE", "local").lower()
        usar_local = (provider_mode == "local") or (modo == "local")

        if usar_local:
            from services.image_generator import seleccionar_checkpoint_activo
            self.checkpoint = seleccionar_checkpoint_activo()
            imagen, tipo, telemetry = await self._generar_local_comfyui(
                prompt=prompt,
                ancho=ancho,
                alto=alto,
                imagen_referencia_b64=imagen_referencia_b64,
                estilo_id=estilo_id,
                character_image_path=character_image_path,
                pose_path=pose_path,
                controlnet_mode=controlnet_mode,
                workflow_hint=workflow_hint,
                proyecto=proyecto,
                proyecto_id=proyecto_id,
            )
            return {
                "imagen": imagen,
                "tipo": tipo,
                "proveedor": "comfyui-local",
                "modelo": telemetry.get("model", self.checkpoint),
                "modo": "local",
                "telemetria": telemetry,
            }

        imagen, tipo = await self._generar_cloud_free(prompt=prompt, ancho=ancho, alto=alto)
        return {
            "imagen": imagen,
            "tipo": tipo,
            "proveedor": "pollinations_cloud_free",
            "modo": "cloud_free",
        }

    async def verificar_estado(self, modo: str = "local") -> dict:
        """Verifica la salud y estado de los proveedores gráficos sin realizar llamadas a la nube en modo local."""
        provider_mode = os.getenv("AI_PROVIDER_MODE", "local").lower()
        if modo == "local":
            try:
                async with httpx.AsyncClient(timeout=3.0) as client:
                    resp = await client.get(f"{self.comfyui_url}/system_stats")
                    if resp.status_code == 200:
                        checkpoints = []
                        try:
                            ckpt_resp = await client.get(f"{self.comfyui_url}/object_info/CheckpointLoaderSimple")
                            if ckpt_resp.status_code == 200:
                                info = ckpt_resp.json().get("CheckpointLoaderSimple", {}).get("input", {}).get("required", {}).get("ckpt_name", [])
                                if info and isinstance(info[0], list):
                                    checkpoints = info[0]
                        except Exception:
                            pass
                        ckpt_activo = self.checkpoint if self.checkpoint in checkpoints else (checkpoints[0] if checkpoints else self.checkpoint)
                        self.checkpoint = ckpt_activo
                        return {
                            "estado": "OPERATIVO",
                            "modo": "local",
                            "provider": "comfyui-local",
                            "motor": "ComfyUI Local",
                            "url": self.comfyui_url,
                            "checkpoint": ckpt_activo,
                            "checkpoints_disponibles": checkpoints,
                            "mensaje": f"ComfyUI Local operativo ({ckpt_activo})"
                        }
            except Exception as e:
                return {
                    "estado": "OFFLINE",
                    "modo": "local",
                    "provider": "comfyui-local",
                    "motor": "ComfyUI Local",
                    "url": self.comfyui_url,
                    "error": str(e),
                    "mensaje": f"ComfyUI no está activo en {self.comfyui_url}. Inicia ComfyUI en tu equipo para generar imágenes en local."
                }

        # Cloud Free (suspendido por defecto en modo Local-First)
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
            "motor": "FreeLLMAPI Cloud",
            "mensaje": "Pipeline gráfico Cloud disponible como opción manual secundaria"
        }


# Instancia global singleton
image_engine = ImageEngine()
