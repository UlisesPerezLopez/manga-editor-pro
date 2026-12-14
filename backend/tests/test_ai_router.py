# backend/tests/test_ai_router.py
# Pruebas unitarias y de integración mockeadas para el enrutamiento Local-First (Ollama + ComfyUI)
# y compatibilidad del modo secundario Cloud (FreeLLMAPI).

import os
import pytest
from unittest.mock import patch, MagicMock
from fastapi import HTTPException
from fastapi.testclient import TestClient
from main import app
from services.ai_router import (
    generar_texto_guion,
    generar_imagen_panel,
    is_connection_error,
    limpiar_etiquetas_razonamiento,
)


@pytest.fixture
def client():
    return TestClient(app)


def test_limpiar_etiquetas_razonamiento():
    """Verifica que los bloques <think>...</think> de qwen3/deepseek-r1 se purguen limpiamente."""
    raw = "<think>Razonamiento interno extenso\ncon saltos de línea.</think>\n{\"titulo\": \"Manga Pro\"}"
    assert limpiar_etiquetas_razonamiento(raw) == '{"titulo": "Manga Pro"}'


@patch("services.ai_router.ollama_chat_sync")
def test_api_ai_test_chat_endpoint_local(mock_ollama, client):
    """Prueba que /api/ai/test-chat opere en modo ollama-local con timeout estricto (<= 3s) sin bloquearse."""
    import time

    mock_ollama.return_value = (
        "¡Hola Mangaka! Ollama Local conectado con éxito a MEP.",
        {"provider": "ollama-local", "model": "qwen3:14b", "latency_ms": 120},
    )

    t0 = time.monotonic()
    with patch.dict(os.environ, {"AI_PROVIDER_MODE": "local", "AI_TEST_CHAT_TIMEOUT": "3.0"}):
        response = client.post("/api/ai/test-chat", json={
            "prompt": "Responde con una sola palabra: 'Conectado'"
        })
    elapsed = time.monotonic() - t0
    assert elapsed < 3.0, f"/api/ai/test-chat tardó demasiado ({elapsed:.2f}s)"
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert data["provider"] == "ollama-local"
    assert data["result"] == "¡Hola Mangaka! Ollama Local conectado con éxito a MEP."
    mock_ollama.assert_called_once()
    assert float(mock_ollama.call_args.kwargs.get("timeout", 999.0)) <= 3.0


@patch("services.image_generator.generar_imagen_comfyui_local")
def test_api_ai_test_image_endpoint_local(mock_comfy, client):
    """Prueba que /api/ai/test-image opere en modo comfyui-local por defecto."""
    mock_comfy.return_value = (
        "/uploads/portadas/cover_local123456.png",
        {"provider": "comfyui-local", "model": "animagineXL40_v4Opt.safetensors", "latency_ms": 1500},
    )

    with patch.dict(os.environ, {"AI_PROVIDER_MODE": "local"}):
        response = client.post("/api/ai/test-image", json={
            "prompt": "Un boceto simple de rostro manga",
            "size": "1024x1024"
        })
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert data["provider"] == "comfyui-local"
    assert data["image_url"] == "/uploads/portadas/cover_local123456.png"


@patch("services.ai_router.ollama_chat_sync")
def test_generar_texto_guion_json_mode_local(mock_ollama):
    """Prueba unitaria para generar_texto_guion en modo JSON con Ollama Local."""
    mock_ollama.return_value = (
        '{"titulo": "Aventura Épica", "arcos": ["Origen", "Clímax"]}',
        {"provider": "ollama-local", "model": "qwen3:14b", "latency_ms": 210},
    )

    with patch.dict(os.environ, {"AI_PROVIDER_MODE": "local"}):
        resultado = generar_texto_guion(
            prompt="Genera arcos narrativos",
            json_mode=True
        )
    assert isinstance(resultado, dict)
    assert resultado["titulo"] == "Aventura Épica"
    assert len(resultado["arcos"]) == 2


@patch("services.image_generator.verificar_comfyui_disponible", return_value=False)
def test_generar_imagen_panel_comfyui_offline_503(mock_check):
    """Prueba que si ComfyUI local está apagado lance HTTP 503 con diagnóstico claro en español."""
    with patch.dict(os.environ, {"AI_PROVIDER_MODE": "local"}):
        with pytest.raises(HTTPException) as exc_info:
            generar_imagen_panel(prompt="Guerrero en combate", size="3:4")

    assert exc_info.value.status_code == 503
    assert "ComfyUI no está activo en http://127.0.0.1:8188" in exc_info.value.detail


@patch("services.ai_router.get_openai_client")
def test_generar_imagen_panel_cloud_dev_ok(mock_get_client):
    """Prueba compatibilidad del modo secundario Cloud (AI_PROVIDER_MODE=cloud)."""
    mock_openai = MagicMock()
    mock_item = MagicMock()
    mock_item.url = None
    mock_item.b64_json = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="
    mock_response = MagicMock()
    mock_response.data = [mock_item]
    mock_openai.images.generate.return_value = mock_response
    mock_get_client.return_value = mock_openai

    with patch.dict(os.environ, {"AI_PROVIDER_MODE": "cloud"}):
        url = generar_imagen_panel(prompt="Guerrero en combate", size="768x1024", proyecto_id=42)
    assert url.startswith("/uploads/portadas/42_")
    mock_openai.images.generate.assert_called_once_with(
        model="black-forest-labs/flux-1-dev",
        prompt="Guerrero en combate",
        size="768x1024",
        timeout=90.0
    )


@patch("services.ai_router.get_openai_client")
def test_generar_imagen_panel_cloud_fallback_schnell(mock_get_client):
    """Prueba fallback secundario en modo Cloud cuando FLUX.1 Dev falla."""
    mock_openai = MagicMock()
    mock_item = MagicMock()
    mock_item.url = None
    mock_item.b64_json = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="
    mock_resp_schnell = MagicMock()
    mock_resp_schnell.data = [mock_item]

    mock_openai.images.generate.side_effect = [
        Exception("Model overloaded / Rate limit exceeded"),
        mock_resp_schnell
    ]
    mock_get_client.return_value = mock_openai

    with patch.dict(os.environ, {"AI_PROVIDER_MODE": "cloud"}):
        url = generar_imagen_panel(prompt="Portada Shonen", size="768x1024")
    assert url.startswith("/uploads/portadas/cover_")
    assert mock_openai.images.generate.call_count == 2


@patch("httpx.Client")
@patch("services.ai_router.get_openai_client")
def test_generar_imagen_panel_download_remote_url(mock_get_client, mock_httpx_cls):
    """Prueba descarga local de URL remota en modo secundario Cloud."""
    mock_openai = MagicMock()
    mock_item = MagicMock()
    mock_item.url = "https://images.freellmapi.local/generated/12345.png"
    mock_item.b64_json = None
    mock_response = MagicMock()
    mock_response.data = [mock_item]
    mock_openai.images.generate.return_value = mock_response
    mock_get_client.return_value = mock_openai

    mock_http_inst = MagicMock()
    mock_dl_resp = MagicMock()
    mock_dl_resp.status_code = 200
    mock_dl_resp.content = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDRfake_png_data"
    mock_http_inst.get.return_value = mock_dl_resp
    mock_http_inst.__enter__.return_value = mock_http_inst
    mock_http_inst.__exit__.return_value = False
    mock_httpx_cls.return_value = mock_http_inst

    with patch.dict(os.environ, {"AI_PROVIDER_MODE": "cloud"}):
        url = generar_imagen_panel(prompt="Heroe épico", size="1024x1024", proyecto_id=99)
    assert url.startswith("/uploads/portadas/99_")
    mock_http_inst.get.assert_called_once_with("https://images.freellmapi.local/generated/12345.png")


def test_is_connection_error_helper():
    """Valida la detección precisa de errores de conexión y socket en is_connection_error."""
    from openai import APIConnectionError
    import httpx

    assert is_connection_error(APIConnectionError(request=MagicMock())) is True
    assert is_connection_error(ConnectionRefusedError("Connection refused")) is True
    assert is_connection_error(httpx.ConnectError("Connection failed")) is True
    assert is_connection_error(Exception("[WinError 10061] No connection could be made")) is True
    assert is_connection_error(Exception("Target machine actively refused it")) is True
    assert is_connection_error(ValueError("Invalid json format")) is False
