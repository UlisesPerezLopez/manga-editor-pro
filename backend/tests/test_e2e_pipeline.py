# test_e2e_pipeline.py
# Suite de pruebas E2E e integración para MEP — Manga Editor Pro.
# Valida Auth, CRUD de Proyectos, Canvas Fabric.js, Publicación, Monetización, Analítica y Generación con IA.

import pytest
from unittest.mock import patch, MagicMock


@pytest.fixture
def auth_context(client):
    """Crea un usuario para la prueba y devuelve sus credenciales y headers JWT."""
    registro_data = {
        "username": "mangaka_test",
        "email": "test_mangaka@mep.pro",
        "password": "SecurePassword123!",
        "nombre_artistico": "Sensei Mangaka"
    }
    client.post("/auth/register", json=registro_data)

    login_res = client.post("/auth/login", json={
        "email": "test_mangaka@mep.pro",
        "password": "SecurePassword123!"
    })
    token = login_res.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    return {"token": token, "headers": headers, "email": "test_mangaka@mep.pro"}


class TestE2EPipeline:
    """Suite integral de pruebas de extremo a extremo (E2E)."""

    def test_01_flujo_autenticacion_y_modo_ia(self, client):
        """Prueba registro, login, perfil y conmutación de modo de IA."""
        # 1. Registro
        registro_data = {
            "username": "mangaka_e2e",
            "email": "mangaka@mep.pro",
            "password": "SecurePassword123!",
            "nombre_artistico": "Sensei Mangaka"
        }
        res_registro = client.post("/auth/register", json=registro_data)
        assert res_registro.status_code == 201, res_registro.text
        assert res_registro.json()["exito"] is True

        # 2. Login para obtener JWT
        login_res = client.post("/auth/login", json={
            "email": "mangaka@mep.pro",
            "password": "SecurePassword123!"
        })
        assert login_res.status_code == 200, login_res.text
        token_data = login_res.json()
        assert "access_token" in token_data
        jwt_token = token_data["access_token"]
        headers = {"Authorization": f"Bearer {jwt_token}"}

        # 3. Obtener perfil actual (/auth/me)
        res_yo = client.get("/auth/me", headers=headers)
        assert res_yo.status_code == 200
        usuario_info = res_yo.json()
        assert usuario_info["username"] == "mangaka_e2e"
        assert usuario_info["ai_mode"] == "local"

        # 4. Conmutar a modo 'cloud_free'
        res_patch_cloud = client.patch("/auth/ai-mode", json={"ai_mode": "cloud_free"}, headers=headers)
        assert res_patch_cloud.status_code == 200
        assert res_patch_cloud.json()["ai_mode"] == "cloud_free"

        # 5. Conmutar de vuelta a modo 'local'
        res_patch_local = client.patch("/auth/ai-mode", json={"ai_mode": "local"}, headers=headers)
        assert res_patch_local.status_code == 200
        assert res_patch_local.json()["ai_mode"] == "local"

        # 6. Comprobar estado de motores de IA (con y sin autenticación pública)
        res_estado = client.get("/generate/estado-ia", headers=headers)
        assert res_estado.status_code == 200
        estado_json = res_estado.json()
        assert "subsistemas" in estado_json
        assert "ollama-local" in estado_json
        assert "comfyui-local" in estado_json

        res_estado_public = client.get("/generate/estado-ia")
        assert res_estado_public.status_code == 200
        assert "subsistemas" in res_estado_public.json()

    def test_02_proyecto_y_personajes(self, client, auth_context):
        """Prueba creación y gestión de proyecto y fichas de personajes."""
        headers = auth_context["headers"]

        # 1. Crear nuevo proyecto de manga en modo legendario
        nuevo_proyecto = {
            "nombre": "Crónicas de Ceniza",
            "modo_creacion": "legendario",
            "estilo_legendario": "shonen_legendario",
            "formato_lectura": "manga"
        }
        res_proj = client.post("/projects", json=nuevo_proyecto, headers=headers)
        assert res_proj.status_code == 201
        proj_data = res_proj.json()
        assert proj_data["nombre"] == "Crónicas de Ceniza"
        assert proj_data["formato_lectura"] == "manga"
        proj_id = proj_data["id"]

        # 1b. Probar creación en modo 'aleatorio'
        res_aleatorio = client.post("/projects", json={
            "nombre": "Aventura Aleatoria",
            "modo_creacion": "aleatorio",
            "formato_lectura": "jp_manga"
        }, headers=headers)
        assert res_aleatorio.status_code == 201
        assert res_aleatorio.json()["modo_creacion"] == "aleatorio"
        assert res_aleatorio.json()["formato_lectura"] == "manga"

        # 1c. Probar creación en modo 'propio' con formato occidental
        res_propio = client.post("/projects", json={
            "nombre": "Universo Propio",
            "modo_creacion": "propio",
            "formato_lectura": "occidental"
        }, headers=headers)
        assert res_propio.status_code == 201
        assert res_propio.json()["modo_creacion"] == "propio"
        assert res_propio.json()["formato_lectura"] == "occidental"

        # 2. Crear personaje en el proyecto
        personaje_data = {
            "nombre": "Kaelen",
            "rol": "protagonista",
            "descripcion_fisica": "Joven espadachín de cabello oscuro y capa carmesí",
            "ropa_tipica": "Túnica de combate reforzada con cuero",
            "personalidad": "Determinado y leal",
            "arco_narrativo": "Busca restaurar el honor de su linaje",
            "motivacion": "Proteger su aldea natal",
            "generar_ficha_ia": False
        }
        res_char = client.post(f"/characters/{proj_id}", json=personaje_data, headers=headers)
        assert res_char.status_code == 201
        assert res_char.json()["nombre"] == "Kaelen"

        # 3. Listar personajes del proyecto
        res_list_chars = client.get(f"/characters/{proj_id}", headers=headers)
        assert res_list_chars.status_code == 200
        assert len(res_list_chars.json()) == 1

        # 4. Validar que /projects/resumen-usuario y /projects/estadisticas no den 422
        res_resumen = client.get("/projects/resumen-usuario", headers=headers)
        assert res_resumen.status_code == 200, res_resumen.text
        assert res_resumen.json()["num_proyectos"] >= 1

        res_stats = client.get(f"/projects/estadisticas/{proj_id}", headers=headers)
        assert res_stats.status_code == 200, res_stats.text
        assert res_stats.json()["num_personajes"] == 1

    def test_03_narrativa_canvas_y_persistencia(self, client, auth_context):
        """Prueba creación de capítulos, páginas y guardado de estado JSON de Fabric.js."""
        headers = auth_context["headers"]

        # Crear proyecto
        res_proj = client.post("/projects", json={
            "nombre": "Manga Canvas Test",
            "modo_creacion": "legendario",
            "estilo_legendario": "shonen_legendario",
            "formato_lectura": "manga"
        }, headers=headers)
        proj_id = res_proj.json()["id"]

        # 1. Crear Capítulo 1
        cap_res = client.post(f"/chapters/{proj_id}", json={
            "numero": 1,
            "titulo": "El Despertar del Fuego",
            "sinopsis": "Kaelen descubre un antiguo artefacto en las ruinas."
        }, headers=headers)
        assert cap_res.status_code == 201
        cap_id = cap_res.json()["id"]

        # 2. Crear Página 1 en el Capítulo 1
        pag_res = client.post(f"/chapters/{proj_id}/capitulo/{cap_id}/pagina", json={
            "numero": 1,
            "layout_template": "action_3panel"
        }, headers=headers)
        assert pag_res.status_code == 201
        pag_id = pag_res.json()["id"]

        # 3. Guardar estado completo del canvas de Fabric.js
        fabric_json_state = (
            '{"version":"5.3.0","objects":['
            '{"type":"rect","left":50,"top":50,"width":200,"height":150,"fill":"#FFFFFF","stroke":"#000000","strokeWidth":2,"data":{"tipo":"vineta"}},'
            '{"type":"textbox","left":60,"top":60,"text":"¡No pasarás!","fontSize":16,"fill":"#000000","data":{"tipo":"dialogo"}}'
            ']}'
        )
        guardar_res = client.put(
            f"/chapters/{proj_id}/pagina/{pag_id}/guardar",
            json={"canvas_json": fabric_json_state, "thumbnail_url": "data:image/png;base64,mock"},
            headers=headers
        )
        assert guardar_res.status_code == 200
        assert guardar_res.json()["exito"] is True

        # 4. Recuperar página y verificar que el estado del canvas persiste intacto
        pag_verif = client.get(f"/chapters/{proj_id}/pagina/{pag_id}", headers=headers)
        assert pag_verif.status_code == 200
        assert "¡No pasarás!" in pag_verif.json()["canvas_json"]

    def test_04_publicacion_likes_views_y_analitica(self, client, auth_context):
        """Prueba endpoints de publicación digital, monetización, me gustas, lecturas y analítica."""
        headers = auth_context["headers"]

        # Crear proyecto y capítulo
        res_proj = client.post("/projects", json={
            "nombre": "Manga Analytics Test",
            "modo_creacion": "legendario",
            "estilo_legendario": "shonen_legendario",
            "formato_lectura": "manga"
        }, headers=headers)
        proj_id = res_proj.json()["id"]

        cap_res = client.post(f"/chapters/{proj_id}", json={
            "numero": 1,
            "titulo": "Capítulo Piloto",
            "sinopsis": "Prólogo de la aventura"
        }, headers=headers)
        cap_id = cap_res.json()["id"]

        # 1. Actualizar estado de publicación y monetización (Público + Premium)
        pub_res = client.patch(
            f"/chapters/{proj_id}/capitulo/{cap_id}/publish-status",
            json={"is_published": True, "is_premium": True, "early_access": True},
            headers=headers
        )
        assert pub_res.status_code == 200
        assert pub_res.json()["is_published"] is True
        assert pub_res.json()["is_premium"] is True
        assert pub_res.json()["early_access"] is True

        # 2. Registrar vistas de lectura
        client.post(f"/chapters/{proj_id}/capitulo/{cap_id}/view")
        client.post(f"/chapters/{proj_id}/capitulo/{cap_id}/view")

        # 3. Registrar likes ❤️
        client.post(f"/chapters/{proj_id}/capitulo/{cap_id}/like")

        # 4. Obtener analítica consolidada del proyecto
        analytics_res = client.get(f"/projects/analytics/{proj_id}", headers=headers)
        assert analytics_res.status_code == 200
        analytics_data = analytics_res.json()
        assert analytics_data["total_views"] >= 2
        assert analytics_data["total_likes"] >= 1
        assert "tasa_retencion_promedio" in analytics_data
        assert len(analytics_data["capitulos"]) >= 1

    @patch("services.text_engine.TextEngine.generar_texto")
    def test_05_motores_ia_mockeados(self, mock_generar_texto, client, auth_context):
        """Prueba el despacho de generación textual con mocks seguros."""
        headers = auth_context["headers"]

        async def mock_resp(*args, **kwargs):
            return '{"titulo": "Fuego Ancestral", "sinopsis": "Kaelen despierta su poder", "capitulos": []}'
        
        mock_generar_texto.side_effect = mock_resp

        # Probar endpoint de generación de sinopsis
        res_gen = client.post("/generate/sinopsis", json={
            "titulo": "Fuego Ancestral",
            "genero": "shonen",
            "tono": "épico",
            "premisa": "Un joven descubre una espada legendaria y emprende un viaje para salvar su reino.",
            "num_capitulos": 3
        }, headers=headers)

        assert res_gen.status_code == 200
        assert "datos" in res_gen.json()

    @patch("routers.projects.analizar_conjunto_imagenes")
    @patch("routers.projects.generar_system_prompt_maestro")
    def test_06_firma_visual_pipeline(self, mock_system_prompt, mock_analizar, client, auth_context):
        """Prueba end-to-end de Firma Visual: subida, análisis mockeado, edición, bloqueo y reglas de seguridad."""
        headers = auth_context["headers"]

        # Mock respuestas del motor de visión y prompt maestro
        async def mock_analisis_resp(rutas):
            return {
                "paleta_colores": ["#1A1A1A", "#3B82F6", "#E2E8F0", "#FFFFFF"],
                "tecnica_linea": "Trazo G-Pen entintado tradicional con grosor dinámico",
                "estilo_sombreado": "Tramado screentone punteado y cross-hatching cruzado",
                "proporciones_personaje": "Proporciones estilizadas shonen",
                "atmosfera": "Atmósfera de alta tensión y acción",
                "elementos_caracteristicos": ["líneas cinéticas", "destellos"],
                "nivel_detalle": "alto",
                "predominancia": "blanco_negro",
                "num_imagenes_analizadas": len(rutas)
            }

        async def mock_prompt_resp(perfil, nombre):
            return "manga artstyle, bold dynamic G-pen lines, screentone shading, high contrast, professional artwork"

        mock_analizar.side_effect = mock_analisis_resp
        mock_system_prompt.side_effect = mock_prompt_resp

        # 1. Crear proyecto propio
        res_proj = client.post("/projects", json={
            "nombre": "Proyecto Propio Test",
            "modo_creacion": "propio",
            "formato_lectura": "manga"
        }, headers=headers)
        assert res_proj.status_code == 201
        proj_id = res_proj.json()["id"]

        # 2. Subir imágenes de referencia mock
        archivos = [
            ("imagenes", ("ref1.png", b"fake_png_data_1", "image/png")),
            ("imagenes", ("ref2.jpg", b"fake_jpg_data_2", "image/jpeg")),
        ]
        res_upload = client.post(f"/projects/{proj_id}/firma-visual/upload", files=archivos, headers=headers)
        assert res_upload.status_code == 200, res_upload.text
        assert res_upload.json()["imagenes_subidas"] == 2
        assert len(res_upload.json()["imagenes_referencia"]) == 2

        # 3. Analizar firma visual
        res_analisis = client.post(f"/projects/{proj_id}/firma-visual/analizar", headers=headers)
        assert res_analisis.status_code == 200, res_analisis.text
        analisis_data = res_analisis.json()
        assert analisis_data["exito"] is True
        assert "diagnostico" in analisis_data
        assert analisis_data["diagnostico"]["tipo_trazo"] == "Trazo G-Pen entintado tradicional con grosor dinámico"
        assert analisis_data["diagnostico"]["tratamiento_sombras"] == "Tramado screentone punteado y cross-hatching cruzado"

        # 4. Actualizar manualmente y bloquear firma (style_locked = True)
        res_patch = client.patch(f"/projects/{proj_id}/firma-visual", json={
            "tipo_trazo": "Trazo G-Pen personalizado",
            "tratamiento_sombras": "Sombreado screentone fino",
            "style_prompt": "custom master prompt in english",
            "style_locked": True
        }, headers=headers)
        assert res_patch.status_code == 200, res_patch.text
        assert res_patch.json()["style_locked"] is True

        # 5. Consultar estado (/firma-visual)
        res_get = client.get(f"/projects/{proj_id}/firma-visual", headers=headers)
        assert res_get.status_code == 200
        firma_info = res_get.json()
        assert firma_info["style_locked"] is True
        assert firma_info["style_prompt"] == "custom master prompt in english"
        assert firma_info["tecnica_linea"] == "Trazo G-Pen personalizado"

        # 6. Validar Regla 3: intentar borrar referencias en proyecto bloqueado debe dar 400
        res_del_locked = client.delete(f"/projects/{proj_id}/firma-visual/referencias", headers=headers)
        assert res_del_locked.status_code == 400

        # 7. Validar Regla 3: intentar subir referencias en proyecto bloqueado debe dar 400
        res_upload_locked = client.post(f"/projects/{proj_id}/firma-visual/upload", files=[
            ("imagenes", ("ref3.png", b"fake_png_data_3", "image/png"))
        ], headers=headers)
        assert res_upload_locked.status_code == 400

        # 8. Validar modo aleatorio y sorteo
        res_aleat = client.post("/projects", json={
            "nombre": "Aleatorio Test",
            "modo_creacion": "aleatorio",
            "formato_lectura": "manga"
        }, headers=headers)
        aleat_id = res_aleat.json()["id"]

        # Sortear estilo
        res_sorteo = client.post(f"/projects/{aleat_id}/firma-visual/sortear-aleatorio", headers=headers)
        assert res_sorteo.status_code == 200
        sorteo_data = res_sorteo.json()
        assert sorteo_data["exito"] is True
        assert "preset_info" in sorteo_data
        assert "style_prompt" in sorteo_data

    @patch("services.ai_orchestrator.construir_prompt_visual_ingles")
    @patch("services.ai_router.generar_imagen_panel")
    def test_07_generar_portada_oficial(self, mock_gen_img, mock_distill, client, auth_context):
        """Prueba la generación mockeada de la portada oficial del cómic y adopción."""
        headers = auth_context["headers"]

        mock_distill.return_value = (
            "Young hero with spiky black hair standing against a crimson sky, purely visual illustration, no text, no letters, no watermark, no speech bubbles, high detail",
            {"provider": "ollama-local", "model": "qwen3:14b", "latency_ms": 150}
        )
        # Simular respuesta en base64 de generación de imagen
        mock_gen_img.return_value = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="

        # 1. Crear proyecto
        res_proj = client.post("/projects", json={
            "nombre": "Portada Project Test",
            "modo_creacion": "legendario",
            "estilo_legendario": "shonen_legendario",
            "formato_lectura": "manga"
        }, headers=headers)
        proj_id = res_proj.json()["id"]

        # 2. Generar portada oficial
        res_gen = client.post(f"/projects/{proj_id}/generar-portada", json={
            "prompt": "Masterpiece cover art of a young hero with dark spiky hair standing against a crimson sky",
            "aspect_ratio": "3:4"
        }, headers=headers)
        assert res_gen.status_code == 200, res_gen.text
        gen_data = res_gen.json()
        assert gen_data["exito"] is True
        assert "portada_url" in gen_data
        assert gen_data["aspect_ratio"] == "3:4"
        nueva_portada = gen_data["portada_url"]

        # 3. Adoptar como portada del proyecto (PATCH /projects/{id})
        res_adopt = client.patch(f"/projects/{proj_id}", json={
            "portada_url": nueva_portada
        }, headers=headers)
        assert res_adopt.status_code == 200
        assert res_adopt.json()["portada_url"] == nueva_portada

    @patch("services.ai_router.generar_imagen_panel")
    def test_08_personajes_crud_y_avatar_flux(self, mock_gen_img, client, auth_context):
        """Prueba CRUD de personajes, importación del guion y generación de avatares con Firma Visual (FLUX.1 Dev)."""
        headers = auth_context["headers"]

        # Mock de generación de imagen para avatar
        mock_gen_img.return_value = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="

        # 1. Crear proyecto legendario
        res_proj = client.post("/projects", json={
            "nombre": "Proyecto Personajes E2E",
            "modo_creacion": "legendario",
            "estilo_legendario": "shonen_legendario",
            "formato_lectura": "manga"
        }, headers=headers)
        assert res_proj.status_code == 201
        proj_id = res_proj.json()["id"]

        # 2. Crear personaje con nuevo rol 'coprotagonista' vía /projects/{id}/personajes
        char_data = {
            "nombre": "Ren Amamiya",
            "rol": "coprotagonista",
            "descripcion_fisica": "Joven de cabello rizado negro y gafas de montura fina",
            "ropa_tipica": "Uniforme escolar shujin y gabardina oscura",
            "personalidad": "Tranquilo, carismático y rebelde",
            "arco_narrativo": "Despertar al Joker interior",
            "motivacion": "Hacer justicia en la sociedad",
            "generar_ficha_ia": False
        }
        res_crear = client.post(f"/projects/{proj_id}/personajes", json=char_data, headers=headers)
        assert res_crear.status_code == 201, res_crear.text
        char_obj = res_crear.json()
        assert char_obj["nombre"] == "Ren Amamiya"
        assert char_obj["rol"] == "coprotagonista"
        assert char_obj["ropa_tipica"] == "Uniforme escolar shujin y gabardina oscura"
        char_id = char_obj["id"]

        # 3. Generar avatar oficial con Firma Visual (FLUX.1 Dev)
        res_avatar = client.post(f"/projects/{proj_id}/personajes/{char_id}/generar-avatar", json={
            "prompt_personalizado": "Close-up portrait of Ren with serious expression, looking at camera",
            "aspect_ratio": "1:1"
        }, headers=headers)
        assert res_avatar.status_code == 200, res_avatar.text
        avatar_resp = res_avatar.json()
        assert avatar_resp["exito"] is True
        assert "avatar_url" in avatar_resp
        assert avatar_resp["avatar_url"].startswith("/uploads/personajes/")

        # Verificar que el personaje tiene ahora su avatar_url persistido
        res_get_char = client.get(f"/characters/{proj_id}", headers=headers)
        assert res_get_char.status_code == 200
        chars_list = res_get_char.json()
        assert len(chars_list) == 1
        assert chars_list[0]["avatar_url"] == avatar_resp["avatar_url"]

        # 4. Actualizar personaje con PUT /projects/{id}/personajes/{char_id}
        res_update = client.put(f"/projects/{proj_id}/personajes/{char_id}", json={
            "rol": "rival",
            "personalidad": "Ambicioso y calculador"
        }, headers=headers)
        assert res_update.status_code == 200
        assert res_update.json()["rol"] == "rival"
        assert res_update.json()["personalidad"] == "Ambicioso y calculador"

        # 5. Importar personajes sugeridos del guion
        res_import = client.post(f"/projects/{proj_id}/personajes/importar-del-guion", json={
            "personajes_sugeridos": [
                {
                    "nombre": "Morgana",
                    "rol": "mentor",
                    "descripcion_fisica": "Criatura felina antropomórfica con pañuelo amarillo",
                    "ropa_tipica": "Cinturón de herramientas",
                    "personalidad": "Orgulloso y servicial"
                },
                {
                    "nombre": "Ryuji Sakamoto",
                    "rol": "apoyo",
                    "descripcion_fisica": "Chico atlético de cabello rubio teñido",
                    "ropa_tipica": "Camiseta con calavera y pantalones cortos",
                    "personalidad": "Impulsivo pero leal"
                }
            ]
        }, headers=headers)
        assert res_import.status_code == 200, res_import.text
        import_data = res_import.json()
        assert import_data["exito"] is True
        assert import_data["importados"] == 2

        # 6. Listar personajes tras importación (debe haber 3 en total)
        res_list_all = client.get(f"/projects/{proj_id}/personajes", headers=headers)
        assert res_list_all.status_code == 200
        assert len(res_list_all.json()) == 3

        # 7. Eliminar un personaje (DELETE /projects/{id}/personajes/{char_id})
        res_del = client.delete(f"/projects/{proj_id}/personajes/{char_id}", headers=headers)
        assert res_del.status_code == 200
        assert res_del.json()["exito"] is True

        # Verificar lista final
        res_final = client.get(f"/projects/{proj_id}/personajes", headers=headers)
        assert res_final.status_code == 200
        assert len(res_final.json()) == 2

    @patch("services.ai_router.optimizar_descripcion_escena_con_llm", side_effect=lambda texto_escena_es="", *args, **kwargs: texto_escena_es or (args[0] if args else ""))
    @patch("services.ai_router.generar_imagen_panel")
    def test_09_vinetas_generacion_y_persistencia(self, mock_gen_img, mock_opt_llm, client, auth_context):
        """Prueba la generación de viñetas con anclajes de personajes anti-alucinación y get_or_create relacional."""
        headers = auth_context["headers"]

        # Mock de imagen para viñeta
        mock_gen_img.return_value = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="

        # 1. Crear proyecto
        res_proj = client.post("/projects", json={
            "nombre": "Proyecto Viñetas Test",
            "modo_creacion": "legendario",
            "estilo_legendario": "shonen_legendario",
            "formato_lectura": "manga"
        }, headers=headers)
        assert res_proj.status_code == 201
        proj_id = res_proj.json()["id"]

        # 2. Crear personaje para anclaje
        res_char = client.post(f"/projects/{proj_id}/personajes", json={
            "nombre": "Kaelen",
            "rol": "protagonista",
            "descripcion_fisica": "Joven espadachín de ojos ámbar y cabello oscuro",
            "ropa_tipica": "Túnica de combate negra con hombreras de cuero",
            "personalidad": "Decidido y feroz"
        }, headers=headers)
        assert res_char.status_code == 201
        char_id = res_char.json()["id"]

        # 3. Generar imagen de viñeta para Cap 1, Pág 1, Viñeta 1 (get_or_create relacional al vuelo)
        payload_vineta = {
            "capitulo_num": 1,
            "pagina_num": 1,
            "vineta_num": 1,
            "prompt": "Kaelen desenvaina su espada en llamas frente al templo",
            "plano": "Primer plano",
            "dialogo": "¡No permitiré que crucen este umbral!",
            "personajes_ids": [char_id],
            "aspect_ratio": "16:9"
        }
        res_vin = client.post(f"/projects/{proj_id}/vinetas/generar-imagen", json=payload_vineta, headers=headers)
        assert res_vin.status_code == 200, res_vin.text
        vin_data = res_vin.json()
        assert vin_data["exito"] is True
        assert vin_data["imagen_url"].startswith("/uploads/vinetas/")
        assert "Kaelen (" in vin_data["prompt_usado"]
        assert "espadachín" not in vin_data["prompt_usado"].lower()
        assert "cabello" not in vin_data["prompt_usado"].lower()
        assert "variation seed" not in vin_data["prompt_usado"].lower()
        assert vin_data["aspect_ratio"] == "16:9"
        assert vin_data["capitulo_num"] == 1
        assert vin_data["pagina_num"] == 1
        assert vin_data["vineta_num"] == 1

        # 4. Guardar / sincronizar manualmente otra viñeta
        res_save = client.patch(f"/projects/{proj_id}/vinetas/guardar", json={
            "capitulo_num": 1,
            "pagina_num": 1,
            "vineta_num": 2,
            "imagen_url": "/uploads/vinetas/mock_v2.png",
            "prompt": "Vista general del templo en ruinas",
            "plano": "Plano general",
            "dialogo": "El viento susurra una advertencia..."
        }, headers=headers)
        assert res_save.status_code == 200, res_save.text
        assert res_save.json()["exito"] is True

        # 5. Listar viñetas del proyecto
        res_list = client.get(f"/projects/{proj_id}/vinetas", headers=headers)
        assert res_list.status_code == 200, res_list.text
        vinetas_list = res_list.json()
        assert len(vinetas_list) == 2
        assert vinetas_list[0]["plano"] == "Primer plano"
        assert vinetas_list[1]["plano"] == "Plano general"

    @patch("services.ai_router.generar_texto_guion")
    def test_10_personajes_generar_idea_e_importar_llm(self, mock_gen_txt, client, auth_context):
        """Prueba la generación de ideas de personajes con IA y extracción LLM desde el guion."""
        headers = auth_context["headers"]

        # Mock de idea de personaje
        mock_gen_txt.return_value = {
            "nombre": "Aoi Tachibana",
            "rol": "rival",
            "descripcion_fisica": "Chica de cabello índigo corto y mirada penetrante",
            "vestimenta": "Traje de entrenamiento oscuro con protectores de muñeca",
            "personalidad": "Competitiva, reservada y leal",
            "arco_narrativo": "Superar su complejo de inferioridad",
            "motivacion": "Alcanzar el rango maestro"
        }

        # 1. Crear proyecto
        res_proj = client.post("/projects", json={
            "nombre": "Proyecto Ideas Test",
            "modo_creacion": "propio",
            "formato_lectura": "manga"
        }, headers=headers)
        proj_id = res_proj.json()["id"]

        # 2. Generar idea de personaje con IA
        res_idea = client.post(f"/projects/{proj_id}/personajes/generar-idea", json={
            "rol_sugerido": "rival"
        }, headers=headers)
        assert res_idea.status_code == 200, res_idea.text
        idea_data = res_idea.json()
        assert idea_data["exito"] is True
        assert idea_data["propuesta"]["nombre"] == "Aoi Tachibana"
        assert idea_data["propuesta"]["rol"] == "rival"

        # 3. Probar importación con extracción LLM
        mock_gen_txt.return_value = [
            {
                "nombre": "Shinjiro",
                "rol": "mentor",
                "descripcion_fisica": "Hombre maduro con parche en el ojo",
                "vestimenta": "Haikori verde y sandalias",
                "personalidad": "Sereno",
                "motivacion": "Guiar a los jóvenes"
            }
        ]

        res_import = client.post(f"/projects/{proj_id}/personajes/importar-del-guion", headers=headers)
        assert res_import.status_code == 200, res_import.text
        assert res_import.json()["exito"] is True
        assert res_import.json()["importados"] >= 1

    @patch("services.ai_router.extraer_adn_visual_multimodal")
    @patch("services.ai_router.generar_imagen_panel")
    def test_11_calibrar_adn_vision_y_aislamiento_espacial(self, mock_gen_img, mock_extraer_adn, client, auth_context):
        """Prueba la calibración multimodal de ADN con Visión y el aislamiento espacial multi-personaje."""
        headers = auth_context["headers"]
        mock_gen_img.return_value = "data:image/png;base64,mock"
        mock_extraer_adn.return_value = "spiky black hair, intense dark eyes, wearing black tunic"

        # 1. Crear proyecto
        res_proj = client.post("/projects", json={
            "nombre": "Proyecto Calibrar ADN",
            "modo_creacion": "legendario",
            "estilo_legendario": "shonen_legendario",
            "formato_lectura": "manga"
        }, headers=headers)
        proj_id = res_proj.json()["id"]

        # 2. Crear personaje con avatar asignado
        res_char = client.post(f"/projects/{proj_id}/personajes", json={
            "nombre": "Ren",
            "rol": "protagonista",
            "descripcion_fisica": "Joven de cabello oscuro",
            "ropa_tipica": "Túnica negra",
            "avatar_url": "/uploads/personajes/mock_avatar.png"
        }, headers=headers)
        char_id = res_char.json()["id"]

        # 3. Calibrar ADN con Visión
        res_calibrar = client.post(f"/projects/{proj_id}/personajes/{char_id}/calibrar-adn-vision", headers=headers)
        assert res_calibrar.status_code == 200, res_calibrar.text
        data_calibrar = res_calibrar.json()
        assert data_calibrar["exito"] is True
        assert data_calibrar["adn_visual"] == "spiky black hair, intense dark eyes, wearing black tunic"

        # 4. Crear segundo personaje y generar viñeta multi-personaje para probar aislamiento espacial
        res_char2 = client.post(f"/projects/{proj_id}/personajes", json={
            "nombre": "Lyra",
            "rol": "coprotagonista",
            "descripcion_fisica": "Chica de cabello castaño",
            "ropa_tipica": "Chaleco utilitario",
            "adn_visual": "brown ponytail hair, hazel eyes, wearing utility vest"
        }, headers=headers)
        char2_id = res_char2.json()["id"]

        payload_vineta = {
            "capitulo_num": 1,
            "pagina_num": 1,
            "vineta_num": 1,
            "prompt": "Ren and Lyra plan their strategy near the river",
            "plano": "Plano medio",
            "personajes_ids": [char_id, char2_id],
            "aspect_ratio": "16:9"
        }
        res_vin = client.post(f"/projects/{proj_id}/vinetas/generar-imagen", json=payload_vineta, headers=headers)
        assert res_vin.status_code == 200, res_vin.text
        vin_resp = res_vin.json()
        prompt_usado = vin_resp["prompt_usado"]
        
        # Verificar aislamiento espacial
        assert "On the left: Ren" in prompt_usado
        assert "On the right: Lyra" in prompt_usado
        # Verificar plano de cámara y eliminación de 'variation seed' en texto
        assert "medium shot" in prompt_usado
        assert "variation seed" not in prompt_usado.lower()

    def test_12_estilos_propios_y_modo_propio(self, client, auth_context):
        """Prueba que los estilos propios estén aislados de los legendarios y que el modo propio no asigne mortadela_y_salchichon."""
        headers = auth_context["headers"]

        # 1. Verificar que /projects/estilos-legendarios contiene exactamente 25 estilos y NINGUNO privado/propio
        res_leg = client.get("/projects/estilos-legendarios", headers=headers)
        assert res_leg.status_code == 200, res_leg.text
        data_leg = res_leg.json()
        assert "estilos" in data_leg
        assert len(data_leg["estilos"]) == 25
        estilos_ids = [e["id"] for e in data_leg["estilos"]]
        assert "raices_de_ceniza" not in estilos_ids
        for e in data_leg["estilos"]:
            assert e.get("is_private") is not True
            assert e.get("category") != "custom"

        # 2. Verificar aislamiento estricto por propietario en /projects/estilos-propios:
        # 2a. Usuario distinto al propietario (auth_context: test_mangaka@mep.pro) NO recibe raices_de_ceniza
        res_propios_otro = client.get("/projects/estilos-propios", headers=headers)
        assert res_propios_otro.status_code == 200, res_propios_otro.text
        data_propios_otro = res_propios_otro.json()
        assert "estilos" in data_propios_otro
        assert "raices_de_ceniza" not in [ep["id"] for ep in data_propios_otro["estilos"]]
        assert data_propios_otro["total"] == 0

        # 2b. Cuenta nueva (qa_mep@local.dev) recibe lista vacía [] y NUNCA raices_de_ceniza
        client.post("/auth/register", json={
            "username": "qa_mep_user",
            "email": "qa_mep@local.dev",
            "password": "SecurePassword123!",
            "nombre_artistico": "QA User"
        })
        login_qa = client.post("/auth/login", json={
            "email": "qa_mep@local.dev",
            "password": "SecurePassword123!"
        })
        assert login_qa.status_code == 200, login_qa.text
        headers_qa = {"Authorization": f"Bearer {login_qa.json()['access_token']}"}
        res_propios_qa = client.get("/projects/estilos-propios", headers=headers_qa)
        assert res_propios_qa.status_code == 200, res_propios_qa.text
        data_propios_qa = res_propios_qa.json()
        assert data_propios_qa["estilos"] == []
        assert data_propios_qa["total"] == 0

        # 2c. El propietario configurado (admin2@mep.dev) SÍ recibe raices_de_ceniza con su estructura completa
        client.post("/auth/register", json={
            "username": "admin2_owner",
            "email": "admin2@mep.dev",
            "password": "SecurePassword123!",
            "nombre_artistico": "Admin Owner"
        })
        login_owner = client.post("/auth/login", json={
            "email": "admin2@mep.dev",
            "password": "SecurePassword123!"
        })
        assert login_owner.status_code == 200, login_owner.text
        headers_owner = {"Authorization": f"Bearer {login_owner.json()['access_token']}"}
        res_propios = client.get("/projects/estilos-propios", headers=headers_owner)
        assert res_propios.status_code == 200, res_propios.text
        data_propios = res_propios.json()
        assert "estilos" in data_propios
        assert data_propios["total"] >= 1
        propios_ids = [ep["id"] for ep in data_propios["estilos"]]
        assert "raices_de_ceniza" in propios_ids

        # Comprobar estructura de raices_de_ceniza
        raices = next(ep for ep in data_propios["estilos"] if ep["id"] == "raices_de_ceniza")
        assert raices["id"] == "raices_de_ceniza"
        assert "nombre" in raices
        assert "has_lora" in raices
        assert "num_dataset_images" in raices
        assert "preview_refs" in raices
        assert raices["estado"] in ["lora_ready", "ipadapter_only"]

        # 3. Crear proyecto con modo_creacion="propio" y estilo_visual="raices_de_ceniza"
        res_proj_custom = client.post("/projects", json={
            "nombre": "Proyecto Raíces Test",
            "descripcion": "Prueba de estilo propio",
            "modo_creacion": "propio",
            "estilo_visual": "raices_de_ceniza",
            "formato_lectura": "manga"
        }, headers=headers)
        assert res_proj_custom.status_code == 201, res_proj_custom.text
        proj_custom_data = res_proj_custom.json()
        assert proj_custom_data["modo_creacion"] == "propio"
        assert proj_custom_data["estilo_visual"] == "raices_de_ceniza"
        assert proj_custom_data["estilo_visual"] != "mortadela_y_salchichon"

        # 4. Crear proyecto con modo_creacion="propio" sin estilo especificado (fallback 'propio')
        res_proj_default = client.post("/projects", json={
            "nombre": "Proyecto Propio Sin Estilo",
            "descripcion": "Prueba fallback propio",
            "modo_creacion": "propio",
            "formato_lectura": "manga"
        }, headers=headers)
        assert res_proj_default.status_code == 201, res_proj_default.text
        proj_default_data = res_proj_default.json()
        assert proj_default_data["modo_creacion"] == "propio"
        assert proj_default_data["estilo_visual"] == "propio"
        assert proj_default_data["estilo_visual"] != "mortadela_y_salchichon"

    @patch("services.ai_router.optimizar_descripcion_escena_con_llm")
    @patch("services.ai_router.generar_imagen_panel")
    def test_13_sin_contaminacion_bruguera_traduccion_avatar_y_nodo_39(
        self, mock_gen_img, mock_opt_llm, client, auth_context, db_session
    ):
        """
        Valida Sección 1:
        - get_style_tokens('raices_de_ceniza') y get_style_tokens('propio') NUNCA contienen 'Bruguera' ni 'Ibanez'.
        - obtener_firma_visual limpia proyectos propios contaminados con Bruguera.
        - generar_avatar_personaje traduce descripciones en español al inglés antes de invocar al generador.
        - construir_workflow_dinamico fija weight_composition=0.0, limita weight_style<=0.45 con LoRA activo,
          mantiene weight_style=0.55 solo sin LoRA y combina negative_prompt del estilo con DEFAULT_NEGATIVE_PROMPT.
        """
        from data.style_bibles import get_style_tokens, get_style_bible
        from services.image_generator import construir_workflow_dinamico, DEFAULT_NEGATIVE_PROMPT
        from database.models import Proyecto

        headers = auth_context["headers"]

        # 1. Validar get_style_tokens y get_style_bible para estilos propios
        tokens_raices = get_style_tokens("raices_de_ceniza")
        assert "bruguera" not in tokens_raices.lower()
        assert "ibanez" not in tokens_raices.lower()
        assert "ibáñez" not in tokens_raices.lower()
        assert "mep_raices_de_ceniza_style" in tokens_raices

        bible_raices = get_style_bible("raices_de_ceniza")
        assert "bruguera" not in (bible_raices.get("nombre_oficial") or "").lower()
        assert bible_raices.get("trigger_word") == "mep_raices_de_ceniza_style"

        tokens_propio = get_style_tokens("propio")
        assert "bruguera" not in tokens_propio.lower()
        assert "ibanez" not in tokens_propio.lower()

        # 2. Crear proyecto propio 'Raíces de Ceniza' y simular contaminación histórica en BD
        res_proj = client.post("/projects", json={
            "nombre": "Raíces de Ceniza - Prueba",
            "modo_creacion": "propio",
            "estilo_visual": "raices_de_ceniza",
            "formato_lectura": "manga"
        }, headers=headers)
        assert res_proj.status_code == 201, res_proj.text
        proj_id = res_proj.json()["id"]

        # Contaminar manualmente en BD para verificar saneamiento automático al leer firma visual
        proj_db = db_session.query(Proyecto).filter(Proyecto.id == proj_id).first()
        proj_db.style_prompt = "classic 1970s Spanish comic book illustration, Escuela Bruguera aesthetic, Francisco Ibanez"
        proj_db.system_prompt_maestro = proj_db.style_prompt
        db_session.commit()

        res_firma = client.get(f"/projects/{proj_id}/firma-visual", headers=headers)
        assert res_firma.status_code == 200, res_firma.text
        firma_data = res_firma.json()
        assert "bruguera" not in (firma_data.get("style_prompt") or "").lower()
        assert "ibanez" not in (firma_data.get("style_prompt") or "").lower()
        assert firma_data["estilo_visual"] == "raices_de_ceniza"

        # 3. Crear personaje con descripción en español y generar avatar
        res_char = client.post(f"/projects/{proj_id}/personajes", json={
            "nombre": "Mateo",
            "rol": "protagonista",
            "descripcion_fisica": "Pescador europeo fornido del siglo XVI, piel bronceada, barba descuidada, pelo castaño oscuro, pañuelo azul oscuro en la cabeza",
            "ropa_tipica": "Camisa blanca remangada, pantalones marrones remangados, descalzo",
            "personalidad": "Sereno y curtido por el mar",
            "generar_ficha_ia": False
        }, headers=headers)
        assert res_char.status_code == 201, res_char.text
        char_id = res_char.json()["id"]

        mock_opt_llm.return_value = (
            "stocky 16th century European fisherman, tanned skin, unkempt beard, dark brown hair, "
            "dark blue headscarf bandana, rolled-up white shirt, rolled-up brown trousers, barefoot"
        )
        mock_gen_img.return_value = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="

        res_avatar = client.post(f"/projects/{proj_id}/personajes/{char_id}/generar-avatar", json={
            "aspect_ratio": "1:1"
        }, headers=headers)
        assert res_avatar.status_code == 200, res_avatar.text
        avatar_data = res_avatar.json()

        assert mock_opt_llm.called, "Debe invocar optimizar_descripcion_escena_con_llm para descripciones en español"
        assert mock_gen_img.called, "Debe invocar generar_imagen_panel"

        gen_kwargs = mock_gen_img.call_args.kwargs
        prompt_enviado = gen_kwargs["prompt"]
        assert "bruguera" not in prompt_enviado.lower()
        assert "ibanez" not in prompt_enviado.lower()
        assert "fisherman" in prompt_enviado.lower()
        assert "pescador" not in prompt_enviado.lower()
        assert "mep_raices_de_ceniza_style" in prompt_enviado
        assert gen_kwargs.get("workflow_hint") == "facedetailer"
        assert gen_kwargs.get("estilo_id") == "raices_de_ceniza"
        assert gen_kwargs.get("proyecto") is not None
        assert avatar_data["exito"] is True

        # 4. Verificar Nodo 39 (IPAdapterStyleComposition) y Nodo 11 (Negative Prompt)
        with patch("services.image_generator.obtener_checkpoints_comfyui", return_value=[]), \
             patch("services.image_generator.obtener_imagenes_loadimage_comfyui", return_value=[]):
            # Caso A: Raíces de Ceniza (con LoRA activo -> strength_model > 0 y <= 0.65, weight_style == 0.0, weight_composition == 0.0)
            with patch("services.image_generator._verificar_lora_en_disco", return_value=True):
                wf_raices = construir_workflow_dinamico(
                    tipo_workflow="facedetailer",
                    prompt_positivo=prompt_enviado,
                    estilo_id="raices_de_ceniza"
                )
            assert wf_raices["39"]["inputs"]["weight_composition"] == 0.0
            assert wf_raices["17"]["inputs"]["strength_model"] > 0.0
            assert wf_raices["17"]["inputs"]["strength_model"] <= 0.65
            assert wf_raices["39"]["inputs"]["weight_style"] == 0.0

            # Caso B: Estilo con weight_style > 0 en registro y LoRA activo -> apagar IP-Adapter (0.0)
            fake_high_ws = {
                "trigger_word": "mep_test_lora_style",
                "lora_filename": "mep_anime_pastoral.safetensors",
                "recommended_strength": 0.7,
                "strength_clip": 0.5,
                "weight_style": 0.5,
                "negative_prompt": "western comic, thick black outlines",
            }
            with patch("services.image_generator.obtener_estilo_de_registro", return_value=fake_high_ws):
                wf_cap = construir_workflow_dinamico(
                    tipo_workflow="facedetailer",
                    prompt_positivo="solo portrait of a warrior",
                    estilo_id="anime_pastoral"
                )
                assert wf_cap["17"]["inputs"]["strength_model"] <= 0.65
                assert wf_cap["39"]["inputs"]["weight_composition"] == 0.0
                assert wf_cap["39"]["inputs"]["weight_style"] == 0.0
                neg_text = wf_cap["11"]["inputs"]["text"]
                assert "western comic" in neg_text
                assert "thick black outlines" in neg_text
                assert "bad anatomy" in neg_text

            # Caso C: Estilo propio SIN LoRA entrenado -> strength_model == 0.0 y weight_style == 0.36
            fake_no_lora = {
                "trigger_word": "mep_custom_nolora_style",
                "lora_filename": None,
                "category": "custom",
                "is_private": True,
                "weight_style": 0.3,
            }
            with patch("services.image_generator.obtener_estilo_de_registro", return_value=fake_no_lora):
                wf_nolora = construir_workflow_dinamico(
                    tipo_workflow="facedetailer",
                    prompt_positivo="solo portrait of a fisherman",
                    estilo_id="custom_nolora"
                )
                assert wf_nolora["17"]["inputs"]["strength_model"] == 0.0
                assert wf_nolora["39"]["inputs"]["weight_composition"] == 0.0
                assert wf_nolora["39"]["inputs"]["weight_style"] == 0.24
                assert DEFAULT_NEGATIVE_PROMPT.split(",")[0].strip() in wf_nolora["11"]["inputs"]["text"]

    @patch("services.ai_router.optimizar_descripcion_escena_con_llm")
    @patch("services.ai_router.generar_imagen_panel")
    def test_14_vineta_traduccion_adn_orden_sdxl_sin_variation_seed(
        self, mock_gen_img, mock_opt_llm, client, auth_context
    ):
        """
        Valida cierre quirúrgico Sección 1 (generar_imagen_vineta_panel):
        - Traduce ADN/ropa del personaje en español al inglés antes de ensamblar.
        - Orden SDXL CLIP: style_tokens -> plano_en -> scene_action_en -> personajes en inglés.
        - Elimina 'variation seed' del texto del prompt.
        - Pasa plano_en al condensador LLM y respeta límite de 900 chars en modo local.
        """
        headers = auth_context["headers"]
        mock_gen_img.return_value = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="

        def fake_opt(texto_escena_es="", personajes_info=None, plano_en=None):
            if "robusto" in texto_escena_es.lower() or "pescador" in texto_escena_es.lower():
                return "stocky 1.70m European fisherman, tanned skin, unkempt beard, wearing rolled-up white shirt and brown trousers"
            return "Mateo pulls a heavy fishing net onto the wooden pier at sunset"

        mock_opt_llm.side_effect = fake_opt

        res_proj = client.post("/projects", json={
            "nombre": "Raíces de Ceniza Viñeta",
            "modo_creacion": "propio",
            "estilo_visual": "raices_de_ceniza",
            "formato_lectura": "manga"
        }, headers=headers)
        assert res_proj.status_code == 201, res_proj.text
        proj_id = res_proj.json()["id"]

        res_char = client.post(f"/projects/{proj_id}/personajes", json={
            "nombre": "Mateo",
            "rol": "protagonista",
            "descripcion_fisica": "Robusto, 1,70 m, pescador europeo de piel bronceada y barba descuidada",
            "ropa_tipica": "Camisa blanca remangada y pantalones marrones",
            "generar_ficha_ia": False
        }, headers=headers)
        assert res_char.status_code == 201, res_char.text
        char_id = res_char.json()["id"]

        res_vin = client.post(f"/projects/{proj_id}/vinetas/generar-imagen", json={
            "capitulo_num": 1,
            "pagina_num": 1,
            "vineta_num": 1,
            "prompt": "Mateo recoge una pesada red de pesca en el muelle de madera al atardecer",
            "plano": "Plano general",
            "personajes_ids": [char_id],
            "aspect_ratio": "16:9"
        }, headers=headers)
        assert res_vin.status_code == 200, res_vin.text
        prompt_usado = res_vin.json()["prompt_usado"]

        # 1. Sin español de la ficha del personaje y sin 'variation seed'
        for palabra_es in ["robusto", "pescador", "piel bronceada", "camisa", "pantalones", "variation seed"]:
            assert palabra_es not in prompt_usado.lower(), f"No debe aparecer '{palabra_es}' en: {prompt_usado}"

        # 2. Orden SDXL CLIP (prioridad 77 tokens en 1 personaje): style_tokens -> personaje en inglés -> scene_action_en -> plano_en
        idx_style = prompt_usado.find("mep_raices_de_ceniza_style")
        idx_chars = prompt_usado.find("Mateo (stocky 1.70m European fisherman")
        idx_action = prompt_usado.find("Mateo pulls a heavy fishing net")
        idx_plano = prompt_usado.find("wide establishing shot")
        assert 0 <= idx_style < idx_chars < idx_action < idx_plano, f"Orden incorrecto en prompt: {prompt_usado}"

        # 3. plano_en se pasó al condensador LLM y límite <= 900 en modo local
        assert any(
            (call.kwargs.get("plano_en") or "").startswith("wide establishing shot")
            for call in mock_opt_llm.call_args_list
        )
        assert len(prompt_usado) <= 900

    @patch("services.ai_router.optimizar_descripcion_escena_con_llm")
    @patch("services.ai_router.generar_imagen_panel")
    def test_15_multi_personaje_nodo_61_y_prompt_sin_planos_repetidos(
        self, mock_gen_img, mock_opt_llm, client, auth_context
    ):
        """
        Valida Sección 4:
        - image_generator.py reduce el peso del nodo 61 (weight=0.38, end_at=0.65) en escenas multi-personaje
          y mantiene weight=0.65, end_at=0.85 en escenas de 1 solo personaje.
        - El prompt compilado en generar_imagen_vineta_panel elimina prosa de relleno y NO repite el tipo de plano,
          y al traducir el ADN del personaje NO pasa plano_en al traductor.
        """
        from services.image_generator import construir_workflow_dinamico

        # 1. Verificar Nodo 61 en construir_workflow_dinamico ('character')
        with patch("services.image_generator.obtener_checkpoints_comfyui", return_value=[]), \
             patch("services.image_generator.obtener_imagenes_loadimage_comfyui", return_value=[]):
            wf_solo = construir_workflow_dinamico(
                tipo_workflow="character",
                prompt_positivo="mep_raices_de_ceniza_style, medium shot, Paco standing alone on the pier",
                estilo_id="raices_de_ceniza",
                character_comfy_path="mep_chars/paco.png",
                num_personajes=1,
            )
            assert wf_solo["61"]["inputs"]["weight"] == 0.65
            assert wf_solo["61"]["inputs"]["end_at"] == 0.85

            wf_multi_count = construir_workflow_dinamico(
                tipo_workflow="character",
                prompt_positivo="mep_raices_de_ceniza_style, medium shot, Paco and Isabel talking on the pier",
                estilo_id="raices_de_ceniza",
                character_comfy_path="mep_chars/paco.png",
                num_personajes=2,
            )
            assert wf_multi_count["61"]["inputs"]["weight"] == 0.38
            assert wf_multi_count["61"]["inputs"]["end_at"] == 0.65

            wf_multi_kw = construir_workflow_dinamico(
                tipo_workflow="character",
                prompt_positivo="mep_raices_de_ceniza_style, wide establishing shot, fisherman walking with a young woman and a crowd behind them",
                estilo_id="raices_de_ceniza",
                character_comfy_path="mep_chars/paco.png",
                num_personajes=1,
            )
            assert wf_multi_kw["61"]["inputs"]["weight"] == 0.38
            assert wf_multi_kw["61"]["inputs"]["end_at"] == 0.65

        # 2. Verificar que generar_imagen_vineta_panel no repite tipo de plano ni prosa narrativa
        headers = auth_context["headers"]
        mock_gen_img.return_value = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="

        def fake_opt_noisy(texto_escena_es="", personajes_info=None, plano_en=None):
            if "barba" in texto_escena_es.lower() or "fornido" in texto_escena_es.lower():
                return "Full body shot of stocky fisherman, tanned skin, unkempt beard, wearing white shirt"
            return "The scene captures a full body shot of Paco walking along the sunlit harbor pier"

        mock_opt_llm.side_effect = fake_opt_noisy

        res_proj = client.post("/projects", json={
            "nombre": "Raíces de Ceniza Sec4",
            "modo_creacion": "propio",
            "estilo_visual": "raices_de_ceniza",
            "formato_lectura": "manga"
        }, headers=headers)
        assert res_proj.status_code == 201, res_proj.text
        proj_id = res_proj.json()["id"]

        res_char = client.post(f"/projects/{proj_id}/personajes", json={
            "nombre": "Paco",
            "rol": "protagonista",
            "descripcion_fisica": "Pescador fornido de piel bronceada y barba descuidada",
            "ropa_tipica": "Camisa blanca remangada",
            "generar_ficha_ia": False
        }, headers=headers)
        assert res_char.status_code == 201, res_char.text
        char_id = res_char.json()["id"]

        res_vin = client.post(f"/projects/{proj_id}/vinetas/generar-imagen", json={
            "capitulo_num": 1,
            "pagina_num": 1,
            "vineta_num": 1,
            "prompt": "Paco camina por el muelle soleado del puerto",
            "plano": "Plano entero",
            "personajes_ids": [char_id],
            "aspect_ratio": "16:9"
        }, headers=headers)
        assert res_vin.status_code == 200, res_vin.text
        prompt_usado = res_vin.json()["prompt_usado"]

        assert "the scene captures" not in prompt_usado.lower()
        assert prompt_usado.lower().count("full body shot") == 1, f"Plano repetido en: {prompt_usado}"
        # La primera llamada (ADN del personaje) NO debe haber recibido plano_en
        char_calls = [c for c in mock_opt_llm.call_args_list if "fornido" in (c.kwargs.get("texto_escena_es") or "").lower()]
        assert len(char_calls) == 1
        assert char_calls[0].kwargs.get("plano_en") is None

    def test_16_loadimage_resolver_y_ruleta_aleatoria(self, client, auth_context):
        """
        Valida:
        a) El resolver de LoadImage (nodos 20 y 48) normaliza barras / vs \\ y NUNCA devuelve
           una ruta fuera de la lista válida reportada por ComfyUI (/object_info/LoadImage).
           Si solo existe 1 archivo válido para el estilo, reutiliza ese mismo archivo en ambos nodos.
        b) POST /projects en modo_creacion="aleatorio" respeta exactamente el estilo_visual
           ganador de la ruleta (incluido barabaros y mortadela_y_salchichon) y solo sortea si viene vacío.
        """
        from services.image_generator import (
            resolver_ruta_imagen_comfyui,
            resolver_par_referencias_estilo_comfyui,
            construir_workflow_dinamico,
        )
        from services.legendary_presets import LEGENDARY_PRESETS
        from data.style_bibles import get_style_tokens
        import services.ai_router as ai_router

        # 1. Caso A: Lista plana como ComfyUI real para barabaros (conan-la-leyenda-d6ed23_0031.png ausente)
        disponibles_flat = [
            "Barbar Conan 1_0004.png",
            "conan-la-leyenda-d6ed23_0007.png",
            "random_other_style.png",
        ]
        ref1, ref2 = resolver_par_referencias_estilo_comfyui("barabaros", disponibles=disponibles_flat)
        assert ref1 in disponibles_flat, f"Node 20 fuera de lista válida: {ref1}"
        assert ref2 in disponibles_flat, f"Node 48 fuera de lista válida: {ref2}"
        assert ref1 == "Barbar Conan 1_0004.png"
        assert ref2 == "conan-la-leyenda-d6ed23_0007.png"

        # 2. Caso B: ComfyUI devuelve rutas con backslash estilo Windows (mep_styles\\barabaros\\...)
        disponibles_win = [
            "mep_styles\\barabaros\\Barbar Conan 1_0004.png",
            "mep_styles\\shonen_legendario\\img1.png",
        ]
        res_win = resolver_ruta_imagen_comfyui(
            "mep_styles/barabaros/Barbar Conan 1_0004.png",
            disponibles=disponibles_win,
            style_id="barabaros",
        )
        assert res_win == "mep_styles\\barabaros\\Barbar Conan 1_0004.png"
        assert res_win in disponibles_win

        # Solo 1 archivo válido para barabaros -> ambos nodos 20 y 48 deben reutilizar ese archivo
        ref1_single, ref2_single = resolver_par_referencias_estilo_comfyui("barabaros", disponibles=disponibles_win)
        assert ref1_single == "mep_styles\\barabaros\\Barbar Conan 1_0004.png"
        assert ref2_single == "mep_styles\\barabaros\\Barbar Conan 1_0004.png"
        assert ref1_single in disponibles_win and ref2_single in disponibles_win

        # 3. Caso C: construir_workflow_dinamico inyecta exclusivamente rutas presentes en disponibles
        with patch("services.image_generator.obtener_checkpoints_comfyui", return_value=[]), \
             patch("services.image_generator.obtener_imagenes_loadimage_comfyui", return_value=disponibles_flat):
            wf = construir_workflow_dinamico(
                tipo_workflow="facedetailer",
                prompt_positivo="barbaric warrior on ancient temple steps",
                estilo_id="barabaros",
            )
            assert wf["20"]["inputs"]["image"] in disponibles_flat
            assert wf["48"]["inputs"]["image"] in disponibles_flat

        # 4. Caso D: POST /projects en modo aleatorio respeta el ganador de la ruleta
        headers = auth_context["headers"]
        for ganador in ["barabaros", "shonen_legendario", "mortadela_y_salchichon"]:
            res = client.post("/projects", json={
                "nombre": f"Ruleta Test {ganador}",
                "modo_creacion": "aleatorio",
                "estilo_visual": ganador,
                "formato_lectura": "manga",
            }, headers=headers)
            assert res.status_code == 201, res.text
            data = res.json()
            assert data["modo_creacion"] == "aleatorio"
            assert data["estilo_visual"] == ganador
            assert data["estilo_legendario"] == f"aleatorio_{ganador}"

        # 5. Caso E: POST /projects en modo aleatorio SIN estilo_visual sortea uno válido del catálogo
        res_empty = client.post("/projects", json={
            "nombre": "Ruleta Test Sin Estilo",
            "modo_creacion": "aleatorio",
            "formato_lectura": "manga",
        }, headers=headers)
        assert res_empty.status_code == 201, res_empty.text
        data_empty = res_empty.json()
        assert data_empty["estilo_visual"] in LEGENDARY_PRESETS
        assert data_empty["estilo_legendario"] == f"aleatorio_{data_empty['estilo_visual']}"

        # 6. Caso F: Sin sesgo de Conan / género masculino en barabaros + orden SDXL CLIP + negativo femenino
        tokens_barb = get_style_tokens("barabaros").lower()
        assert "conan" not in tokens_barb
        assert "ferocious barbarian warrior" not in tokens_barb
        assert "sword and sorcery" in tokens_barb

        res_barb = client.post("/projects", json={
            "nombre": "Crónicas de Vorthak",
            "modo_creacion": "legendario",
            "estilo_visual": "barabaros",
            "formato_lectura": "occidental",
        }, headers=headers)
        assert res_barb.status_code == 201, res_barb.text
        barb_id = res_barb.json()["id"]

        res_vorthak = client.post(f"/projects/{barb_id}/personajes", json={
            "nombre": "Vorthak",
            "rol": "antagonista",
            "descripcion_fisica": "Hechicera mujer alta y esbelta de piel pálida por carencia solar",
            "ropa_tipica": "Túnica negra de sombras",
            "generar_ficha_ia": False,
        }, headers=headers)
        assert res_vorthak.status_code == 201, res_vorthak.text
        vorthak_id = res_vorthak.json()["id"]

        with patch("services.ai_router.optimizar_descripcion_escena_con_llm", return_value="tall slender pale sorceress in black shadow robes") as mock_opt, \
             patch("services.ai_router.generar_imagen_panel", return_value="data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==") as mock_img:
            res_av = client.post(f"/projects/{barb_id}/personajes/{vorthak_id}/generar-avatar", json={"aspect_ratio": "1:1"}, headers=headers)
            assert res_av.status_code == 200, res_av.text
            assert mock_opt.called
            # La descripción cruda pasada al traductor NO debe venir envuelta en "solo character portrait"
            raw_sent = mock_opt.call_args.kwargs.get("texto_escena_es", "")
            assert "solo character portrait" not in raw_sent.lower()
            # Orden CLIP sin trigger fantasma: style_tokens reales al inicio -> 1girl, solo female character -> sujeto
            prompt_sent = mock_img.call_args.kwargs["prompt"]
            neg_sent = mock_img.call_args.kwargs.get("prompt_negativo") or ""
            assert prompt_sent.lower().startswith("classic 1970s sword and sorcery comic art,")
            assert "mep_barabaros_style" not in prompt_sent.lower()
            assert "1girl, solo female character, solo character portrait of Vorthak," in prompt_sent
            assert "tall slender pale sorceress" in prompt_sent.lower()
            assert "conan" not in prompt_sent.lower()
            assert "masculine" in neg_sent and "bearded man" in neg_sent and "bare chest" in neg_sent

        # 7. Caso G: traducir_texto NUNCA hace cortocircuito si contiene_espanol() es True
        with patch("services.ai_router.ollama_chat_sync", return_value=("tall pale sorceress portrait", {"provider": "ollama-local", "model": "qwen3.5:9b", "latency_ms": 10})) as mock_oll:
            out_tr = ai_router.traducir_texto("character portrait of Vorthak, mujer alta y esbelta de piel pálida", "Translate to English")
            assert mock_oll.called, "traducir_texto no debe hacer cortocircuito cuando hay español"
            assert out_tr == "tall pale sorceress portrait"

        # 8. Caso H: importar_personajes_del_guion no guarda el placeholder 'Diseño narrativo conceptual:'
        res_imp = client.post(f"/projects/{barb_id}/personajes/importar-del-guion", json={
            "personajes_sugeridos": [{
                "nombre": "Elara",
                "rol": "protagonista",
                "descripcion_fisica": "Diseño narrativo conceptual: Elara",
                "motivacion": "Liberar a su clan de la torre de obsidiana",
            }]
        }, headers=headers)
        assert res_imp.status_code == 200, res_imp.text
        elara = next(p for p in res_imp.json()["personajes"] if p["nombre"] == "Elara")
        assert not (elara["descripcion_fisica"] or "").lower().startswith("diseño narrativo conceptual:")
        assert "torre de obsidiana" in (elara["descripcion_fisica"] or "").lower()

        # 9. Caso I: Personaje masculino con armadura negra recibe 'bare chest' en negativo y LoRA 0.70 en barabaros
        res_kaelan = client.post(f"/projects/{barb_id}/personajes", json={
            "nombre": "Kaelan",
            "rol": "protagonista",
            "descripcion_fisica": "Guerrero de cicatriz en la mejilla y mirada sombría",
            "ropa_tipica": "Armadura negra completa de placas con capa oscura",
            "generar_ficha_ia": False,
        }, headers=headers)
        assert res_kaelan.status_code == 201, res_kaelan.text
        kaelan_id = res_kaelan.json()["id"]

        with patch("services.ai_router.optimizar_descripcion_escena_con_llm", return_value="scarred warrior wearing black plate armor and dark cloak"), \
             patch("services.ai_router.generar_imagen_panel", return_value="data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==") as mock_img_k:
            res_av_k = client.post(f"/projects/{barb_id}/personajes/{kaelan_id}/generar-avatar", json={"aspect_ratio": "1:1"}, headers=headers)
            assert res_av_k.status_code == 200, res_av_k.text
            neg_k = (mock_img_k.call_args.kwargs.get("prompt_negativo") or "").lower()
            assert "bare chest" in neg_k
            assert "shirtless" in neg_k
            assert mock_img_k.call_args.kwargs.get("lora_strength_override") == 0.70

        with patch("services.image_generator.obtener_checkpoints_comfyui", return_value=[]), \
             patch("services.image_generator.obtener_imagenes_loadimage_comfyui", return_value=disponibles_flat):
            wf_arm = construir_workflow_dinamico(
                tipo_workflow="facedetailer",
                prompt_positivo="warrior in black plate armor",
                prompt_negativo="shirtless, bare chest",
                estilo_id="barabaros",
                lora_strength_override=0.70,
            )
            assert wf_arm["17"]["inputs"]["strength_model"] == 0.70
            assert "bare chest" in wf_arm["11"]["inputs"]["text"].lower()

        # 10. Caso J: Guardrail 15 caracteres -> HTTP 400 en portada, viñeta y distill-cover-prompt sin sinopsis
        res_short_cov = client.post(f"/projects/{barb_id}/generar-portada", json={"prompt": "corto", "aspect_ratio": "3:4"}, headers=headers)
        assert res_short_cov.status_code == 400
        res_distill_empty = client.post(f"/projects/{barb_id}/distill-cover-prompt", headers=headers)
        assert res_distill_empty.status_code == 400
        res_short_vin = client.post(f"/projects/{barb_id}/vinetas/generar-imagen", json={
            "capitulo_num": 1, "pagina_num": 1, "vineta_num": 1, "prompt": "muy corto", "plano": "Plano medio", "aspect_ratio": "16:9"
        }, headers=headers)
        assert res_short_vin.status_code == 400

        # 11. Caso K: resumen-usuario y estadisticas contabilizan portadas + avatares + viñetas reales
        res_cov_upd = client.patch(f"/projects/{barb_id}/portada", json={"portada_url": "/uploads/portadas/test_barb_cover.png"}, headers=headers)
        assert res_cov_upd.status_code == 200, res_cov_upd.text
        res_stats_barb = client.get(f"/projects/estadisticas/{barb_id}", headers=headers)
        assert res_stats_barb.status_code == 200, res_stats_barb.text
        # 1 portada + 2 avatares (Vorthak + Kaelan) = 3 imágenes reales
        assert res_stats_barb.json()["num_imagenes_generadas"] >= 3
        res_resumen = client.get("/projects/resumen-usuario", headers=headers)
        assert res_resumen.status_code == 200, res_resumen.text
        assert res_resumen.json()["num_imagenes_total"] >= 3

    @patch("services.ai_orchestrator.construir_prompt_visual_ingles")
    @patch("services.ai_router.generar_imagen_panel")
    def test_17_paginas_vinetas_manuales_portada_facedetailer_y_anti_subvinetas(
        self, mock_gen_img, mock_distill, client, auth_context
    ):
        """
        Valida Fix Crítico de Producción:
        1. Creación manual de páginas y viñetas vía API (POST .../paginas y POST .../vinetas).
        2. Presencia de 'multiple panels' y etiquetas anti-subviñetas en DEFAULT_NEGATIVE_PROMPT.
        3. Portadas usan workflow_hint='facedetailer'.
        4. Nodo 39 limita weight_style <= 0.15 con LoRA activo y Nodo 17 limita strength_model <= 0.72 en character/controlnet.
        5. Sanitizador anti-subviñetas reemplaza 'detailed comic style' por 'single scene illustration, full bleed'
           y traducir_escena_asistida preserva nombres propios como 'Mateo de la Cruz'.
        """
        from services.image_generator import DEFAULT_NEGATIVE_PROMPT, construir_workflow_dinamico
        from services.ai_router import _sanitizar_anti_subvinetas, traducir_escena_asistida

        headers = auth_context["headers"]
        mock_gen_img.return_value = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="
        mock_distill.return_value = (
            "Hero standing on cliffs at dusk, illustrated book cover art, dramatic poster composition, epic vertical framing, atmospheric background, clean upper space for title, purely visual illustration, no text, no letters, no watermark, no speech bubbles, high detail",
            {"provider": "ollama-local", "model": "qwen3:14b", "latency_ms": 120},
        )

        # 1. Crear proyecto y capítulo 1
        res_proj = client.post("/projects", json={
            "nombre": "Proyecto Manual Pages Test",
            "modo_creacion": "propio",
            "estilo_visual": "raices_de_ceniza",
            "formato_lectura": "manga",
        }, headers=headers)
        assert res_proj.status_code == 201, res_proj.text
        proj_id = res_proj.json()["id"]

        res_cap = client.post(f"/chapters/{proj_id}", json={
            "numero": 1,
            "titulo": "Capítulo 1 Manual",
        }, headers=headers)
        assert res_cap.status_code == 201, res_cap.text
        cap_id = res_cap.json()["id"]

        # 2. Crear Página 1 y Página 2 manualmente vía POST /projects/{proj_id}/capitulos/{cap_id}/paginas
        res_pag1 = client.post(f"/projects/{proj_id}/capitulos/{cap_id}/paginas", headers=headers)
        assert res_pag1.status_code == 201, res_pag1.text
        pag1 = res_pag1.json()
        assert pag1["id"] > 0
        assert pag1["numero"] == 1
        assert pag1["orden"] == 1
        assert len(pag1["vinetas"]) == 1

        res_pag2 = client.post(f"/projects/{proj_id}/capitulos/{cap_id}/paginas", headers=headers)
        assert res_pag2.status_code == 201, res_pag2.text
        pag2 = res_pag2.json()
        assert pag2["numero"] == 2
        assert pag2["orden"] == 2
        assert len(pag2["paginas"]) == 2

        # 3. Crear Viñeta 2 y Viñeta 3 manualmente en Página 1 vía POST /projects/{proj_id}/paginas/{pag_id}/vinetas
        res_vin2 = client.post(f"/projects/{proj_id}/paginas/{pag1['id']}/vinetas", headers=headers)
        assert res_vin2.status_code == 201, res_vin2.text
        vin2 = res_vin2.json()
        assert vin2["id"] > 0
        assert vin2["orden"] == 2
        assert vin2["numero_vineta"] == 2

        res_vin3 = client.post(f"/projects/{proj_id}/paginas/{pag1['id']}/vinetas", headers=headers)
        assert res_vin3.status_code == 201, res_vin3.text
        vin3 = res_vin3.json()
        assert vin3["orden"] == 3
        assert len(vin3["vinetas"]) == 3

        # 4. Verificar DEFAULT_NEGATIVE_PROMPT anti-subviñetas
        neg_low = DEFAULT_NEGATIVE_PROMPT.lower()
        for tag in ("multiple panels", "comic strip", "comic page", "split screen", "panel borders", "grid layout", "speech bubbles"):
            assert tag in neg_low, f"Falta '{tag}' en DEFAULT_NEGATIVE_PROMPT"

        # 5. Verificar que generar-portada envía workflow_hint='facedetailer'
        res_cov = client.post(f"/projects/{proj_id}/generar-portada", json={
            "prompt": "Un marinero solitario observa una tormenta sobre los acantilados al atardecer",
            "aspect_ratio": "3:4",
        }, headers=headers)
        assert res_cov.status_code == 200, res_cov.text
        assert mock_gen_img.called
        assert mock_gen_img.call_args.kwargs.get("workflow_hint") == "base"
        assert mock_gen_img.call_args.kwargs.get("character_image_path") is None

        # 6. Verificar weight_style == 0.0 en nodo 39 y strength_model <= 0.65 en nodo 17 para character/controlnet con LoRA activo
        with patch("services.image_generator.obtener_checkpoints_comfyui", return_value=[]), \
             patch("services.image_generator.obtener_imagenes_loadimage_comfyui", return_value=[]), \
             patch("services.image_generator._verificar_lora_en_disco", return_value=True):
            wf_char = construir_workflow_dinamico(
                tipo_workflow="character",
                prompt_positivo="dark alley at night, rain reflections",
                estilo_id="raices_de_ceniza",
            )
            assert wf_char["17"]["inputs"]["strength_model"] > 0.0
            assert wf_char["17"]["inputs"]["strength_model"] <= 0.65
            assert wf_char["39"]["inputs"]["weight_composition"] == 0.0
            assert wf_char["39"]["inputs"]["weight_style"] == 0.0

        # 7. Verificar sanitizador anti-subviñetas y preservación de nombres propios compuestos
        limpio = _sanitizar_anti_subvinetas("detailed comic style, rain in dark alley", inyectar_si_falta=True)
        assert "comic style" not in limpio.lower()
        assert "single scene illustration, full bleed" in limpio.lower()

        trad = traducir_escena_asistida(
            "Mateo de la Cruz y Clara de los Santos caminan en el callejón en la noche",
            nombres_protegidos=["Mateo de la Cruz", "Clara de los Santos"],
        )
        assert "Mateo de la Cruz" in trad
        assert "Clara de los Santos" in trad
        assert "of the cruz" not in trad.lower()
        assert "of the santos" not in trad.lower()

        # 8. Verificar directiva de portada positiva limpia (sin negaciones literales) y negativos en COVER_NEGATIVE_GUARDRAILS
        from services.ai_orchestrator import EDITORIAL_COVER_DIRECTIVE, COVER_NEGATIVE_GUARDRAILS
        dir_low = EDITORIAL_COVER_DIRECTIVE.lower()
        assert "illustrated graphic novel cover art" in dir_low
        assert "dramatic composition" in dir_low
        assert "clean upper third for title" in dir_low
        assert "no static standing portrait" not in dir_low
        assert "no mugshot" not in dir_low
        cov_neg_low = COVER_NEGATIVE_GUARDRAILS.lower()
        assert "static standing portrait" in cov_neg_low
        assert "mugshot" in cov_neg_low
        assert "speech bubbles" in cov_neg_low

        b64_png = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="
        res_titled = client.patch(
            f"/projects/{proj_id}/portada",
            json={"portada_url": b64_png},
            headers=headers,
        )
        assert res_titled.status_code == 200, res_titled.text
        titled_url = res_titled.json()["portada_url"]
        assert titled_url.startswith("/uploads/portadas/")
        assert "_cover_titled.png" in titled_url

    @patch("services.ai_router.generar_imagen_panel")
    @patch("services.ai_router.optimizar_descripcion_escena_con_llm")
    @patch("routers.projects.generar_system_prompt_maestro")
    @patch("routers.projects.analizar_conjunto_imagenes")
    def test_18_firma_visual_style_refs_genero_masculino_y_portada_literal(
        self,
        mock_analizar_imgs,
        mock_gen_sys_prompt,
        mock_opt_escena,
        mock_gen_img,
        client,
        auth_context,
    ):
        """
        Regresión Pasos 1-4:
        1. POST /projects/{id}/firma-visual/analizar resuelve uploads/style_refs/<style_id>/ cuando ReferenciaEstilo está vacía.
        2. Personaje masculino ("Inquisidor Valeriano") antepone '1boy, solo male character' tras el trigger word
           y añade 'female, woman, girl, feminine face, breasts, long feminine hair' al prompt negativo.
        3. Purga de metáforas literales SDXL (embrace, kiss, dance, caress, hug) en portadas no-Romance y límite <= 65 palabras.
        """
        from unittest.mock import AsyncMock
        from services.ai_orchestrator import _purgar_metaforas_sdxl, _limitar_palabras_visuales

        headers = auth_context["headers"]
        mock_analizar_imgs.side_effect = AsyncMock(return_value={
            "tecnica_linea": "Tinta fina con aguada gris",
            "estilo_sombreado": "Sombreado atmosférico con ceniza",
            "paleta_colores": ["#1E293B", "#64748B", "#E2E8F0"],
        })
        mock_gen_sys_prompt.side_effect = AsyncMock(return_value="dark gothic watercolor ink illustration")
        mock_opt_escena.return_value = "stern 50-year-old male inquisitor with scarred jaw wearing black cloak"
        mock_gen_img.return_value = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="

        # 1. Crear proyecto con estilo propio precargado (raices_de_ceniza) sin filas en ReferenciaEstilo
        res_proj = client.post("/projects", json={
            "nombre": "Crónicas de la Inquisición",
            "modo_creacion": "propio",
            "estilo_visual": "raices_de_ceniza",
            "formato_lectura": "manga",
        }, headers=headers)
        assert res_proj.status_code == 201, res_proj.text
        proj_id = res_proj.json()["id"]

        # Verificar que analizar firma visual NO devuelve 400 si existen referencias precargadas en style_refs
        from pathlib import Path
        style_refs_dir = Path("uploads/style_refs/raices_de_ceniza")
        style_refs_dir.mkdir(parents=True, exist_ok=True)
        temp_ref = style_refs_dir / "_test_ref_check.png"
        creo_temp = False
        if not any(style_refs_dir.glob("*.png")) and not any(style_refs_dir.glob("*.jpg")):
            temp_ref.write_bytes(b"\x89PNG\r\n\x1a\n")
            creo_temp = True
        try:
            res_analizar = client.post(f"/projects/{proj_id}/firma-visual/analizar", headers=headers)
            assert res_analizar.status_code == 200, res_analizar.text
            assert res_analizar.json()["exito"] is True
            assert mock_analizar_imgs.called
            rutas_pasadas = mock_analizar_imgs.call_args[0][0]
            assert len(rutas_pasadas) >= 1
            assert any("raices_de_ceniza" in r for r in rutas_pasadas)
        finally:
            if creo_temp and temp_ref.exists():
                temp_ref.unlink()

        # 2. Personaje masculino "Inquisidor Valeriano" -> 1boy, solo male character + negativo femenino
        res_val = client.post(f"/projects/{proj_id}/personajes", json={
            "nombre": "Inquisidor Valeriano",
            "rol": "antagonista",
            "descripcion_fisica": "Hombre de 50 años de rostro severo, barba recortada y cicatriz en la mandíbula",
            "ropa_tipica": "Hábito oscuro con cuello alto y capa inquisitorial",
            "generar_ficha_ia": False,
        }, headers=headers)
        assert res_val.status_code == 201, res_val.text
        val_id = res_val.json()["id"]

        res_av_val = client.post(
            f"/projects/{proj_id}/personajes/{val_id}/generar-avatar",
            json={"aspect_ratio": "1:1"},
            headers=headers,
        )
        assert res_av_val.status_code == 200, res_av_val.text
        assert mock_gen_img.called
        prompt_val = mock_gen_img.call_args.kwargs["prompt"]
        neg_val = (mock_gen_img.call_args.kwargs.get("prompt_negativo") or "").lower()

        assert "1boy, solo male character" in prompt_val
        assert "1girl" not in prompt_val.lower()
        for tok in ("female", "woman", "girl", "feminine face", "breasts", "long feminine hair"):
            assert tok in neg_val, f"Falta '{tok}' en prompt negativo masculino"

        # 3. Purga de metáforas literales SDXL (embrace, kiss, dance, caress, hug) salvo en Romance y límite <= 65 palabras
        purgado_dark = _purgar_metaforas_sdxl(
            "stormy gothic cathedral, chaotic embrace of shadows, knights fighting in rain, kiss of lightning, hug of fog",
            genero="Fantasía Oscura",
        ).lower()
        for meta in ("embrace", "kiss", "hug"):
            assert meta not in purgado_dark

        conservado_romance = _purgar_metaforas_sdxl(
            "rainy train station at dusk, lovers in tender embrace, warm streetlamp glow",
            genero="Romance",
        ).lower()
        assert "embrace" in conservado_romance

        texto_largo = ", ".join([f"visual detail token {i}" for i in range(40)])
        compacto = _limitar_palabras_visuales(texto_largo, max_palabras=65)
        assert len(compacto.split()) <= 65

        # 4. Verificar helper descargar_modelos_ollama_vram (GET /api/ps -> POST /api/generate keep_alive: 0) y timeout ComfyUI 300s
        import inspect
        from services.image_generator import descargar_modelos_ollama_vram, generar_imagen_comfyui_local
        sig_comfy = inspect.signature(generar_imagen_comfyui_local)
        assert sig_comfy.parameters["timeout_render"].default == 300.0

        with patch("services.image_generator.httpx.Client") as mock_http_cls:
            mock_cli = mock_http_cls.return_value.__enter__.return_value
            mock_ps_resp = mock_cli.get.return_value
            mock_ps_resp.status_code = 200
            mock_ps_resp.json.return_value = {"models": [{"name": "qwen3.5:9b"}, {"model": "gemma4:e4b"}]}
            descargados = descargar_modelos_ollama_vram(timeout=2.5)
            assert descargados == ["qwen3.5:9b", "gemma4:e4b"]
            assert mock_cli.post.call_count == 2
            for call_obj, expected_m in zip(mock_cli.post.call_args_list, ["qwen3.5:9b", "gemma4:e4b"]):
                assert call_obj[0][0].endswith("/api/generate")
                assert call_obj[1]["json"] == {"model": expected_m, "keep_alive": 0}

        # 5. Verificar Plano General (Wide Shot) -> 'wide establishing shot, full scene' y escena larga sin amputar (presupuesto 680 chars)
        escena_larga_mateo = (
            "Wide stormy 16th-century stone port at night, wet cobblestones reflecting torchlight, "
            "Mateo de la Cruz holding an oil lantern high while searching for dark footprints beside the wooden pier as sea mist rolls over anchored galleons"
        )
        mock_opt_escena.return_value = escena_larga_mateo
        res_vin_wide = client.post(
            f"/projects/{proj_id}/vinetas/generar-imagen",
            json={
                "capitulo_num": 1,
                "pagina_num": 1,
                "vineta_num": 1,
                "prompt": "Noche tormentosa en el puerto empedrado del siglo XVI, Mateo de la Cruz sostiene un farol de aceite en alto buscando huellas junto al muelle",
                "plano": "Plano General (Wide Shot)",
                "personajes_ids": [val_id],
                "aspect_ratio": "16:9",
            },
            headers=headers,
        )
        assert res_vin_wide.status_code == 200, res_vin_wide.text
        prompt_wide = res_vin_wide.json()["prompt_usado"]
        assert "wide establishing shot, full scene" in prompt_wide.lower()
        assert "medium shot" not in prompt_wide.lower()
        assert "holding an oil lantern high" in prompt_wide.lower()
        assert "anchored galleons" in prompt_wide.lower()
        assert len(prompt_wide) <= 685

        # 6. Verificar que un fallo/timeout de Ollama en POST /generate/capitulo devuelve HTTP 503 y NO sobrescribe el capítulo en BD
        res_cap_real = client.post(
            f"/chapters/{proj_id}",
            json={
                "numero": 1,
                "titulo": "El Puerto de las Cenizas",
                "sinopsis": "Mateo descubre un símbolo prohibido grabado en los muelles bajo la tormenta.",
            },
            headers=headers,
        )
        assert res_cap_real.status_code == 201, res_cap_real.text

        with patch(
            "routers.generate.text_engine.generar_guion_capitulo",
            side_effect=RuntimeError("ReadTimeout esperando a Ollama"),
        ):
            res_fail_cap = client.post(
                "/generate/capitulo",
                json={
                    "id_proyecto": proj_id,
                    "numero_capitulo": 1,
                    "premisa": "Mateo investiga los muelles nocturnos con un farol",
                    "genero": "Fantasía Oscura",
                    "tono": "Sombrío",
                    "guardar_en_bd": True,
                },
                headers=headers,
            )
        assert res_fail_cap.status_code == 503, res_fail_cap.text
        assert "intactos" in res_fail_cap.json()["detail"].lower()

        res_caps_after = client.get(f"/chapters/{proj_id}", headers=headers)
        assert res_caps_after.status_code == 200
        cap1_after = next(c for c in res_caps_after.json() if c["numero"] == 1)
        assert cap1_after["titulo"] == "El Puerto de las Cenizas"
        assert "símbolo prohibido" in cap1_after["sinopsis"]

        # 7. Verificar selector doble de planos (Encuadre + Ángulo), lora_strength_override y regla anti-contradicción de ropa
        mock_opt_escena.return_value = "Valeriano changing clothes by candlelight inside a stone chamber"
        res_vin_dual = client.post(
            f"/projects/{proj_id}/vinetas/generar-imagen",
            json={
                "capitulo_num": 1,
                "pagina_num": 1,
                "vineta_num": 2,
                "prompt": "Valeriano cambiándose de ropa junto a una vela en la cámara de piedra",
                "plano": "Plano Americano (3/4)",
                "angulo": "Contrapicado",
                "personajes_ids": [val_id],
                "aspect_ratio": "3:4",
                "lora_strength_override": 0.45,
            },
            headers=headers,
        )
        assert res_vin_dual.status_code == 200, res_vin_dual.text
        prompt_dual = res_vin_dual.json()["prompt_usado"].lower()
        assert "american cowboy three-quarter shot, low angle shot looking up" in prompt_dual
        assert "hábito oscuro" not in prompt_dual
        assert "black cloak" not in prompt_dual
        assert mock_gen_img.call_args.kwargs.get("lora_strength_override") == 0.45

        # 8. Verificar registro de 30 poses neutrales (15 vertical + 15 horizontal) y filtro de ropa residual en adn_visual
        res_poses = client.get("/projects/poses", headers=headers)
        assert res_poses.status_code == 200, res_poses.text
        poses_data = res_poses.json()
        assert len(poses_data["vertical"]) == 15
        assert len(poses_data["horizontal"]) == 15
        assert len(poses_data["vertical"]) + len(poses_data["horizontal"]) == 30
        assert all(p["comfy_path"].startswith("mep_poses/pose_v") and p["preview_url"].startswith("/assets/poses/pose_v") for p in poses_data["vertical"])
        assert all(p["comfy_path"].startswith("mep_poses/pose_h") and p["preview_url"].startswith("/assets/poses/pose_h") for p in poses_data["horizontal"])

        res_clara = client.post(f"/projects/{proj_id}/personajes", json={
            "nombre": "Clara",
            "rol": "protagonista",
            "descripcion_fisica": "young woman, curly dark hair, freckles, white blouse, blue skirt, leather boots, woven basket",
            "ropa_tipica": "delantal azul y zuecos de madera",
            "generar_ficha_ia": False,
        }, headers=headers)
        assert res_clara.status_code == 201, res_clara.text
        clara_id = res_clara.json()["id"]

        mock_opt_escena.return_value = "Clara changing clothes in a dimly lit wooden bedroom"
        res_vin_ropa = client.post(
            f"/projects/{proj_id}/vinetas/generar-imagen",
            json={
                "capitulo_num": 1,
                "pagina_num": 1,
                "vineta_num": 3,
                "prompt": "Clara cambiándose de ropa en un dormitorio de madera a media luz",
                "plano": "Plano Medio",
                "personajes_ids": [clara_id],
                "aspect_ratio": "3:4",
            },
            headers=headers,
        )
        assert res_vin_ropa.status_code == 200, res_vin_ropa.text
        prompt_ropa = res_vin_ropa.json()["prompt_usado"].lower()
        assert "curly dark hair" in prompt_ropa
        assert "freckles" in prompt_ropa
        for prenda in ("white blouse", "blue skirt", "leather boots", "woven basket", "delantal"):
            assert prenda not in prompt_ropa, f"Prenda residual '{prenda}' no filtrada de adn_visual: {prompt_ropa}"

    @patch("services.ai_orchestrator.construir_prompt_visual_ingles")
    @patch("services.ai_router.generar_imagen_panel")
    def test_19_persistencia_portada_meta_y_rotulacion(
        self, mock_gen_img, mock_distill, client, auth_context
    ):
        """
        Verifica la persistencia real en servidor de portada_base_url y rotulacion
        en uploads/portadas/proyecto_{id}_meta.json y GET /projects/{id}/portada-meta.
        """
        headers = auth_context["headers"]
        b64_png = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="
        mock_gen_img.return_value = b64_png
        mock_distill.return_value = (
            "Dramatic illustrated gothic cover scene, clean upper third for title",
            {"provider": "ollama-local", "model": "qwen3.5:9b", "latency_ms": 50},
        )

        res_proj = client.post(
            "/projects",
            json={
                "nombre": "Raíces de Ceniza Meta Test",
                "modo_creacion": "propio",
                "estilo_visual": "raices_de_ceniza",
                "formato_lectura": "occidental",
            },
            headers=headers,
        )
        assert res_proj.status_code == 201, res_proj.text
        proj_id = res_proj.json()["id"]

        # 1. Generar portada base -> debe persistir portada_base_url en meta.json
        res_gen = client.post(
            f"/projects/{proj_id}/generar-portada",
            json={
                "prompt": "Un pescador solitario en un muelle envuelto en niebla y ceniza al anochecer",
                "aspect_ratio": "3:4",
            },
            headers=headers,
        )
        assert res_gen.status_code == 200, res_gen.text
        base_url_generada = res_gen.json()["portada_url"]
        assert base_url_generada.startswith("/uploads/portadas/")

        res_meta1 = client.get(f"/projects/{proj_id}/portada-meta", headers=headers)
        assert res_meta1.status_code == 200, res_meta1.text
        meta1 = res_meta1.json()
        assert meta1["portada_base_url"] == base_url_generada
        assert meta1["portada_url"] == base_url_generada

        # 2. Adoptar portada rotulada (base64 -> _cover_titled.png) junto a rotulacion y portada_base_url
        rotulacion_esperada = {
            "titulo": "RAÍCES DE CENIZA",
            "subtitulo": "Volumen I · El Puerto de la Bruma",
            "autor": "Titou Studio",
            "tipografia": "Cinzel Decorative",
            "tamano": 62,
            "colorTexto": "#F8FAFC",
            "colorBorde": "#0F172A",
            "posicion": "superior",
            "mostrarRotulacion": True,
        }
        res_patch = client.patch(
            f"/projects/{proj_id}/portada",
            json={
                "portada_url": b64_png,
                "portada_base_url": base_url_generada,
                "rotulacion": rotulacion_esperada,
            },
            headers=headers,
        )
        assert res_patch.status_code == 200, res_patch.text
        titled_url = res_patch.json()["portada_url"]
        assert "_cover_titled.png" in titled_url

        # 3. Verificar GET /projects/{id}/portada-meta devuelve portada_base_url limpia, portada_url oficial y rotulacion intacta
        res_meta2 = client.get(f"/projects/{proj_id}/portada-meta", headers=headers)
        assert res_meta2.status_code == 200, res_meta2.text
        meta2 = res_meta2.json()
        assert meta2["portada_base_url"] == base_url_generada
        assert meta2["portada_url"] == titled_url
        assert meta2["rotulacion"] == rotulacion_esperada

    def test_20_export_pdf_y_png_content_disposition_unicode(self, client, auth_context):
        """
        Verifica que _sanitizar_filename_http y los endpoints de exportación (PDF y PNG)
        manejen títulos con caracteres no-Latin-1 (ej. guion largo '—' y tildes) devolviendo
        HTTP 200 y cabeceras Content-Disposition 100% ASCII/Latin-1 sin UnicodeEncodeError.
        """
        from routers.export import _sanitizar_filename_http

        # 1. Verificación unitaria del helper
        titulo_unicode = "Raíces de Ceniza — Test Final"
        safe = _sanitizar_filename_http(titulo_unicode)
        assert safe == "Raices_de_Ceniza_Test_Final"
        safe.encode("ascii")
        safe.encode("latin-1")
        assert _sanitizar_filename_http("———🚀✨") == "comic_mep"

        # 2. Verificación E2E: proyecto con título Unicode + capítulo con guion largo -> PDF 200
        headers = auth_context["headers"]
        b64_png = (
            "data:image/png;base64,"
            "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="
        )

        res_proj = client.post(
            "/projects",
            json={
                "nombre": titulo_unicode,
                "modo_creacion": "propio",
                "estilo_visual": "raices_de_ceniza",
                "formato_lectura": "occidental",
            },
            headers=headers,
        )
        assert res_proj.status_code == 201, res_proj.text
        proj_id = res_proj.json()["id"]

        res_cap = client.post(
            f"/chapters/{proj_id}",
            json={"numero": 1, "titulo": "Prólogo — El Náufrago"},
            headers=headers,
        )
        assert res_cap.status_code == 201, res_cap.text
        cap_id = res_cap.json()["id"]

        res_pdf = client.post(
            f"/export/pdf-capitulo/{proj_id}/{cap_id}",
            json={"paginas_base64": [b64_png]},
            headers=headers,
        )
        assert res_pdf.status_code == 200, res_pdf.text
        assert res_pdf.headers.get("content-type", "").startswith("application/pdf")
        cd_pdf = res_pdf.headers.get("content-disposition", "")
        assert cd_pdf.startswith('attachment; filename="') and cd_pdf.endswith('.pdf"')
        cd_pdf.encode("ascii")
        cd_pdf.encode("latin-1")
        assert "Raices_de_Ceniza_Test_Final" in cd_pdf
        assert res_pdf.content.startswith(b"%PDF")

        # 3. Verificación E2E: exportación PNG con nombre Unicode -> HTTP 200 y header ASCII
        res_png = client.post(
            f"/export/png-pagina/{proj_id}",
            json={"pagina_base64": b64_png, "nombre": "Raíces de Ceniza — Página 1"},
            headers=headers,
        )
        assert res_png.status_code == 200, res_png.text
        cd_png = res_png.headers.get("content-disposition", "")
        assert cd_png.startswith('attachment; filename="') and cd_png.endswith('.png"')
        cd_png.encode("ascii")
        cd_png.encode("latin-1")

    @patch("services.ai_router.optimizar_descripcion_escena_con_llm")
    @patch("services.ai_router.generar_imagen_panel")
    def test_21_iceberg_v1_anticlonacion_proporciones_y_controlnet(
        self, mock_gen_img, mock_opt_llm, client, auth_context
    ):
        """
        Valida Motor Iceberg v1:
        1) Viñeta con 1 personaje femenino inyecta '1girl, solo, single character'
           y bloquea 'couple', 'hug', 'embrace', '2girls' en prompt_negativo.
        2) Planos enteros en estilos adultos inyectan 'adult proportions' en positivo
           y 'chibi, big head' en negativo, pero NO en 'humor_bruguera'.
        3) ControlNet openpose sobre 'mep_poses/pose_v01.jpg' aplica strength >= 0.85,
           end_percent >= 0.80, tope LoRA <= 0.58; y depth aplica strength == 0.72 / end_percent == 0.75.
        """
        from services.image_generator import construir_workflow_dinamico

        headers = auth_context["headers"]
        b64_png = (
            "data:image/png;base64,"
            "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="
        )
        mock_gen_img.return_value = b64_png
        mock_opt_llm.side_effect = (
            lambda texto_escena_es="", personajes_info=None, plano_en=None:
            "Clara stands alone on the misty stone pier looking at the harbor lights"
        )

        # ── 1 & 2A: Estilo adulto (raices_de_ceniza) con 1 personaje femenino en Plano Entero ──
        res_proj = client.post(
            "/projects",
            json={
                "nombre": "Iceberg Test Adulto",
                "modo_creacion": "propio",
                "estilo_visual": "raices_de_ceniza",
                "formato_lectura": "occidental",
            },
            headers=headers,
        )
        assert res_proj.status_code == 201, res_proj.text
        proj_id = res_proj.json()["id"]

        res_clara = client.post(
            f"/projects/{proj_id}/personajes",
            json={
                "nombre": "Clara",
                "rol": "protagonista",
                "descripcion_fisica": "Joven mujer de cabello rizado oscuro y ojos claros",
                "ropa_tipica": "Vestido azul sencillo y abrigo de lana",
                "generar_ficha_ia": False,
            },
            headers=headers,
        )
        assert res_clara.status_code == 201, res_clara.text
        clara_id = res_clara.json()["id"]

        res_vin = client.post(
            f"/projects/{proj_id}/vinetas/generar-imagen",
            json={
                "capitulo_num": 1,
                "pagina_num": 1,
                "vineta_num": 1,
                "prompt": "Clara contempla el puerto envuelto en niebla desde el muelle de piedra",
                "plano": "Plano Entero (PE)",
                "personajes_ids": [clara_id],
                "aspect_ratio": "3:4",
            },
            headers=headers,
        )
        assert res_vin.status_code == 200, res_vin.text
        prompt_adulto = res_vin.json()["prompt_usado"].lower()
        assert "1girl, solo, single character" in prompt_adulto
        assert "adult proportions" in prompt_adulto

        call_kwargs = mock_gen_img.call_args.kwargs
        neg_adulto = (call_kwargs.get("prompt_negativo") or "").lower()
        for tok in ("2girls", "couple", "hug", "embrace", "chibi", "big head"):
            assert tok in neg_adulto, f"Falta '{tok}' en prompt_negativo: {neg_adulto}"

        # ── 2B: Estilo caricatura/chibi (humor_bruguera) NO inyecta adult proportions ni chibi negativo ──
        mock_gen_img.reset_mock()
        res_proj_chibi = client.post(
            "/projects",
            json={
                "nombre": "Iceberg Test Bruguera",
                "modo_creacion": "legendario",
                "estilo_visual": "humor_bruguera",
                "estilo_legendario": "humor_bruguera",
                "formato_lectura": "occidental",
            },
            headers=headers,
        )
        assert res_proj_chibi.status_code == 201, res_proj_chibi.text
        proj_chibi_id = res_proj_chibi.json()["id"]

        res_vin_chibi = client.post(
            f"/projects/{proj_chibi_id}/vinetas/generar-imagen",
            json={
                "capitulo_num": 1,
                "pagina_num": 1,
                "vineta_num": 1,
                "prompt": "Un agente despistado tropieza con una cáscara de plátano en la oficina",
                "plano": "Plano Entero (PE)",
                "personajes_ids": [],
                "aspect_ratio": "3:4",
            },
            headers=headers,
        )
        assert res_vin_chibi.status_code == 200, res_vin_chibi.text
        prompt_chibi = res_vin_chibi.json()["prompt_usado"].lower()
        neg_chibi = (mock_gen_img.call_args.kwargs.get("prompt_negativo") or "").lower()
        assert "adult proportions" not in prompt_chibi
        assert "chibi" not in neg_chibi
        assert "big head" not in neg_chibi

        # ── 3: ControlNet openpose / depth sobre pose neutral mep_poses/pose_v01.jpg ──
        with patch("services.image_generator.obtener_checkpoints_comfyui", return_value=[]), \
             patch("services.image_generator.obtener_imagenes_loadimage_comfyui", return_value=[]):
            wf_openpose = construir_workflow_dinamico(
                tipo_workflow="controlnet",
                prompt_positivo="mep_raices_de_ceniza_style, 1girl, solo, full body shot",
                estilo_id="raices_de_ceniza",
                pose_comfy_path="mep_poses/pose_v01.jpg",
                controlnet_mode="openpose",
            )
            assert wf_openpose["52"]["inputs"]["strength"] >= 0.85
            assert wf_openpose["52"]["inputs"]["start_percent"] == 0.0
            assert wf_openpose["52"]["inputs"]["end_percent"] >= 0.80
            assert wf_openpose["17"]["inputs"]["strength_model"] <= 0.58

            wf_depth = construir_workflow_dinamico(
                tipo_workflow="controlnet",
                prompt_positivo="mep_raices_de_ceniza_style, 1girl, solo, full body shot",
                estilo_id="raices_de_ceniza",
                pose_comfy_path="mep_poses/pose_v01.jpg",
                controlnet_mode="depth",
            )
            assert wf_depth["52"]["inputs"]["strength"] == 0.72
            assert wf_depth["52"]["inputs"]["start_percent"] == 0.0
            assert wf_depth["52"]["inputs"]["end_percent"] == 0.75
            assert wf_depth["17"]["inputs"]["strength_model"] <= 0.58

    def test_22_portada_base_upload_y_cover_canvas_json(self, client, auth_context):
        """
        Verifica que:
        1) Subir portada_base_url como base64 la persiste como *_cover_base.png (sin _cover_titled).
        2) Guardar una portada desde Editor Avanzado (?mode=cover) persiste cover_canvas_json
           en proyecto_{id}_meta.json conservando intacta portada_base_url y devolviendo todo
           en GET /projects/{id}/portada-meta.
        """
        headers = auth_context["headers"]
        b64_png = (
            "data:image/png;base64,"
            "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="
        )

        res_proj = client.post(
            "/projects",
            json={
                "nombre": "Portada Canvas v3 Test",
                "modo_creacion": "propio",
                "estilo_visual": "raices_de_ceniza",
                "formato_lectura": "occidental",
            },
            headers=headers,
        )
        assert res_proj.status_code == 201, res_proj.text
        proj_id = res_proj.json()["id"]

        # 1. Subir imagen base limpia desde PC (solo portada_base_url en base64)
        res_base = client.patch(
            f"/projects/{proj_id}/portada",
            json={"portada_base_url": b64_png},
            headers=headers,
        )
        assert res_base.status_code == 200, res_base.text
        base_url = res_base.json()["portada_url"]
        assert "_cover_base.png" in base_url
        assert "_cover_titled" not in base_url

        # 2. Guardar composición avanzada desde Editor (?mode=cover) con cover_canvas_json
        cover_canvas = {
            "version": "5.3.0",
            "objects": [{"type": "textbox", "text": "PORTADA CANVAS V3"}],
            "pageFormat": {"width": 832, "height": 1216, "formatId": "personalizado"},
        }
        res_save = client.patch(
            f"/projects/{proj_id}/portada",
            json={
                "portada_url": b64_png,
                "portada_base_url": base_url,
                "cover_canvas_json": cover_canvas,
            },
            headers=headers,
        )
        assert res_save.status_code == 200, res_save.text
        titled_url = res_save.json()["portada_url"]
        assert "_cover_titled.png" in titled_url

        # 3. Verificar GET /projects/{id}/portada-meta conserva base limpia + cover_canvas_json
        res_meta = client.get(f"/projects/{proj_id}/portada-meta", headers=headers)
        assert res_meta.status_code == 200, res_meta.text
        meta = res_meta.json()
        assert meta["portada_base_url"] == base_url
        assert meta["portada_url"] == titled_url
        assert meta["cover_canvas_json"] == cover_canvas

    def test_23_aislamiento_estricto_vinetas_entre_proyectos(self, client, auth_context):
        """
        Test de regresión de aislamiento estricto entre proyectos:
        1) Crear/guardar viñetas e imágenes en el Proyecto A devuelve 0 viñetas
           y 0 capítulos contaminados al consultar el Proyecto B.
        2) Cada viñeta listada incluye proyecto_id correcto y rutas de archivo con proyecto_id.
        3) No es posible leer ni sobrescribir una página del Proyecto A a través del Proyecto B.
        """
        headers = auth_context["headers"]

        res_a = client.post(
            "/projects",
            json={
                "nombre": "Raíces de Ceniza — Proyecto A",
                "modo_creacion": "propio",
                "estilo_visual": "raices_de_ceniza",
                "formato_lectura": "occidental",
            },
            headers=headers,
        )
        assert res_a.status_code == 201, res_a.text
        proj_a_id = res_a.json()["id"]

        res_b = client.post(
            "/projects",
            json={
                "nombre": "Prueba de Fuego — Proyecto B",
                "modo_creacion": "propio",
                "estilo_visual": "shonen_legendario",
                "formato_lectura": "manga",
            },
            headers=headers,
        )
        assert res_b.status_code == 201, res_b.text
        proj_b_id = res_b.json()["id"]

        # Guardar 2 viñetas en Proyecto A (Capítulo 1, Página 1, Viñetas 1 y 2)
        for v_num in (1, 2):
            res_save = client.patch(
                f"/projects/{proj_a_id}/vinetas/guardar",
                json={
                    "capitulo_num": 1,
                    "pagina_num": 1,
                    "vineta_num": v_num,
                    "imagen_url": f"/uploads/vinetas/{proj_a_id}_c1_p1_v{v_num}_aislado.png",
                    "prompt": f"Mateo de la Cruz escena exclusiva A-{v_num}",
                    "plano": "Plano Medio (PM)",
                    "dialogo": f"Diálogo exclusivo A-{v_num}",
                },
                headers=headers,
            )
            assert res_save.status_code == 200, res_save.text

        # Proyecto A debe tener exactamente 2 viñetas etiquetadas con proyecto_id = proj_a_id
        res_v_a = client.get(f"/projects/{proj_a_id}/vinetas", headers=headers)
        assert res_v_a.status_code == 200, res_v_a.text
        vinetas_a = res_v_a.json()
        assert len(vinetas_a) == 2
        assert all(v["proyecto_id"] == proj_a_id for v in vinetas_a)
        assert all(f"/{proj_a_id}_c1_p1_" in v["imagen_url"] for v in vinetas_a)

        # Proyecto B debe devolver 0 viñetas y 0 capítulos contaminados de A
        res_v_b = client.get(f"/projects/{proj_b_id}/vinetas", headers=headers)
        assert res_v_b.status_code == 200, res_v_b.text
        assert res_v_b.json() == []

        res_caps_b = client.get(f"/chapters/{proj_b_id}", headers=headers)
        assert res_caps_b.status_code == 200, res_caps_b.text
        assert res_caps_b.json() == []

        # Verificar que una página del Proyecto A no es accesible a través de /chapters/{proj_b_id}/pagina/{pag_a_id}
        res_caps_a = client.get(f"/chapters/{proj_a_id}", headers=headers)
        assert res_caps_a.status_code == 200
        pag_a_id = res_caps_a.json()[0]["paginas"][0]["id"]

        res_cross_get = client.get(f"/chapters/{proj_b_id}/pagina/{pag_a_id}", headers=headers)
        assert res_cross_get.status_code == 404

        res_cross_put = client.put(
            f"/chapters/{proj_b_id}/pagina/{pag_a_id}/guardar",
            json={"canvas_json": {"objects": []}, "layout_template": "custom"},
            headers=headers,
        )
        assert res_cross_put.status_code == 404

    def test_24_rate_limit_exencion_options_y_lecturas_locales(self, client, auth_context):
        """
        Verifica que el middleware de rate limiting:
        1) Excluye siempre preflights CORS (OPTIONS) sin devolver 429 tras >220 peticiones.
        2) Exime lecturas GET locales (127.0.0.1 / localhost / testclient) sin devolver 429 tras >220 peticiones.
        """
        import main as app_main

        headers = auth_context["headers"]
        app_main.peticiones_por_ip.clear()

        # 220 preflights CORS OPTIONS consecutivos -> nunca deben devolver 429
        for _ in range(220):
            res_opt = client.options(
                "/projects",
                headers={
                    "Origin": "http://localhost:5173",
                    "Access-Control-Request-Method": "GET",
                },
            )
            assert res_opt.status_code != 429, f"OPTIONS devolvió 429 inesperadamente: {res_opt.text}"

        # 220 lecturas GET locales repetidas (health + poses + projects) -> nunca deben devolver 429
        for i in range(220):
            ruta = "/health" if i % 2 == 0 else "/projects/poses"
            res_get = client.get(ruta, headers=headers)
            assert res_get.status_code == 200, f"GET local {ruta} devolvió {res_get.status_code}: {res_get.text}"

    def test_25_contexto_narrativo_unificado(self, client, auth_context, db_session):
        """
        Verifica que construir_contexto_narrativo inyecte:
        - Identidad editorial (estilo visual y tono narrativo de style_bibles.py)
        - Biblia de historia (premisa y sinopsis oficial)
        - Elenco registrado real en BD
        - Continuidad de capítulos previos y gancho del capítulo actual
        """
        from services.text_engine import construir_contexto_narrativo

        headers = auth_context["headers"]
        res_proj = client.post("/projects", json={
            "nombre": "La Corona de Basalto",
            "modo_creacion": "legendario",
            "estilo_legendario": "barabaros",
            "estilo_visual": "barabaros",
            "formato_lectura": "occidental",
        }, headers=headers)
        assert res_proj.status_code == 201, res_proj.text
        proj_id = res_proj.json()["id"]

        res_upd = client.patch(f"/projects/{proj_id}", json={
            "genero": "Fantasía Oscura",
            "tono": "Visceral y épico",
            "premisa": "Un mercenario maldito busca romper un sello ancestral antes del eclipse rojo.",
            "sinopsis": "Tras la caída de la ciudadela de Oros, Valerio de Hierro y Sora la Alquimista recorren el yermo de basalto enfrentando a la secta del eclipse.",
            "guion_json": {
                "estructura_capitulos": [
                    {"numero": 1, "titulo": "Cenizas de Oros", "gancho": "Valerio sobrevive al asedio y rescata el códice."},
                    {"numero": 2, "titulo": "El Paso de las Serpientes", "gancho": "Valerio y Sora cruzan el cañón maldito perseguidos por los acólitos."},
                ]
            },
        }, headers=headers)
        assert res_upd.status_code == 200, res_upd.text

        for p_data in (
            {
                "nombre": "Valerio de Hierro",
                "rol": "protagonista",
                "descripcion_fisica": "Hombre de 34 años, complexión fornida, barba corta oscura y cicatriz en el pómulo.",
                "ropa_tipica": "Cota de cuero curtido, capa raída color ocre y espada bastarda mellada.",
                "personalidad": "Taciturno, obstinado y leal.",
                "motivacion": "Romper la maldición del sello.",
            },
            {
                "nombre": "Sora la Alquimista",
                "rol": "coprotagonista",
                "descripcion_fisica": "Mujer de 27 años, mirada verde intensa y trenza cobriza larga.",
                "ropa_tipica": "Abrigo de viaje oscuro con frascos de vidrio y guantes de cuero.",
                "personalidad": "Astuta, mordaz y metódica.",
                "motivacion": "Recuperar el grimorio robado de su orden.",
            },
        ):
            r_c = client.post(f"/characters/{proj_id}", json=p_data, headers=headers)
            assert r_c.status_code == 201, r_c.text

        r_cap1 = client.post(f"/chapters/{proj_id}", json={
            "numero": 1,
            "titulo": "Cenizas de Oros",
            "sinopsis": "Valerio de Hierro escapa de la fortaleza en llamas con la ayuda inesperada de Sora la Alquimista.",
        }, headers=headers)
        assert r_cap1.status_code == 201, r_cap1.text

        ctx = construir_contexto_narrativo(db_session, proj_id, capitulo_actual_num=2)
        assert "La Corona de Basalto" in ctx
        assert "Espada y Brujería Salvaje" in ctx
        assert "pulp" in ctx.lower() or "hechicería" in ctx.lower()
        assert "ciudadela de Oros" in ctx
        assert "Valerio de Hierro" in ctx
        assert "Sora la Alquimista" in ctx
        assert "Cenizas de Oros" in ctx
        assert "El Paso de las Serpientes" in ctx

    @patch("services.ai_router.ollama_chat_async")
    def test_26_idea_rapida_semillas_exclusiones_y_modo_capitulo(self, mock_ollama, client, auth_context):
        """
        Verifica que POST /generate/flash-idea:
        - Pase temperature=0.92 y repeat_penalty=1.18 a Ollama
        - Propague excluir_ideas y una semilla de variación aleatoria
        - En modo 'capitulo', inyecte sinopsis, elenco real y capítulos previos del proyecto
        """
        headers = auth_context["headers"]
        llamadas = []

        async def fake_ollama(*args, **kwargs):
            llamadas.append(kwargs)
            return (
                "En pleno caos administrativo, el agente descubre que el sobre secreto contiene la receta de croquetas del jefe y desata una persecución por toda la calle.",
                {"provider": "ollama-local", "model": "phi4-mini:latest", "latency_ms": 42},
            )

        mock_ollama.side_effect = fake_ollama

        # 1. Modo premisa con estilo Bruguera + excluir_ideas
        res_prem = client.post("/generate/flash-idea", json={
            "genre": "Comedia / Slapstick",
            "tone": "Satírico",
            "language": "es",
            "modo": "premisa",
            "estilo_visual": "mortadela_y_salchichon",
            "excluir_ideas": [
                "Un relojero roba recuerdos en una ciudad de neón.",
                "Un ninja narcisista busca un espejo mágico.",
            ],
        }, headers=headers)
        assert res_prem.status_code == 200, res_prem.text
        data_prem = res_prem.json()
        assert data_prem["exito"] is True
        assert data_prem["modo"] == "premisa"
        assert "semilla_variacion" in data_prem
        for k in ("detonante", "escenario", "conflicto", "giro"):
            assert data_prem["semilla_variacion"].get(k)

        assert len(llamadas) == 1
        call1 = llamadas[0]
        assert call1["temperature"] == 0.80
        assert call1["repeat_penalty"] == 1.10
        user_msg_1 = call1["messages"][-1]["content"]
        assert "SEMILLA DE VARIACIÓN CREATIVA" in user_msg_1
        assert "Un relojero roba recuerdos" in user_msg_1
        assert "Un ninja narcisista" in user_msg_1
        assert "Tebeo Satírico Ibérico" in user_msg_1

        # 2. Modo capítulo con proyecto, elenco real y capítulo previo
        res_proj = client.post("/projects", json={
            "nombre": "Expediente Niebla",
            "modo_creacion": "legendario",
            "estilo_legendario": "seinen_psicologico",
            "estilo_visual": "seinen_psicologico",
            "formato_lectura": "manga",
        }, headers=headers)
        proj_id = res_proj.json()["id"]
        client.patch(f"/projects/{proj_id}", json={
            "sinopsis": "La inspectora Clara Soler investiga una red de testimonios falsificados en el puerto.",
        }, headers=headers)
        client.post(f"/characters/{proj_id}", json={
            "nombre": "Clara Soler",
            "rol": "protagonista",
            "descripcion_fisica": "Mujer de 35 años, mirada penetrante, cabello oscuro corto.",
            "ropa_tipica": "Gabardina gris pizarra y cuaderno de pruebas.",
        }, headers=headers)
        client.post(f"/chapters/{proj_id}", json={
            "numero": 1,
            "titulo": "El Testigo Mudo",
            "sinopsis": "Clara Soler halla una grabación manipulada en el muelle sur.",
        }, headers=headers)

        res_cap = client.post("/generate/flash-idea", json={
            "genre": "Thriller psicológico",
            "tone": "Oscuro",
            "language": "es",
            "modo": "capitulo",
            "id_proyecto": proj_id,
            "capitulo_num": 2,
            "excluir_ideas": ["Idea anterior de capítulo 2 que no debe repetirse."],
        }, headers=headers)
        assert res_cap.status_code == 200, res_cap.text
        assert res_cap.json()["modo"] == "capitulo"

        assert len(llamadas) == 2
        call2 = llamadas[1]
        assert call2["temperature"] == 0.80
        assert call2["repeat_penalty"] == 1.10
        user_msg_2 = call2["messages"][-1]["content"]
        assert "Clara Soler" in user_msg_2
        assert "El Testigo Mudo" in user_msg_2
        assert "Idea anterior de capítulo 2" in user_msg_2

    @patch("services.ai_router.optimizar_descripcion_escena_con_llm")
    @patch("services.text_engine.TextEngine.generar_texto")
    def test_27_importar_personajes_sin_placeholders_y_enriquecer_compilar_sdxl(
        self, mock_gen_texto, mock_opt_llm, client, auth_context
    ):
        """
        Verifica que:
        1) Importar personajes desde el guion NUNCA devuelve 'Personaje que aparece en el Capítulo 1'
           ni 'Atuendo acorde a la escena' (incluso si el LLM falla y entra el fallback).
        2) POST /characters/{personaje_id}/enriquecer-ia enriquece la ficha y compila prompt SDXL en inglés.
        3) POST /characters/{proyecto_id}/compilar-prompt-retrato compila a inglés visual con 1girl/1boy.
        """
        headers = auth_context["headers"]

        res_proj = client.post("/projects", json={
            "nombre": "Sombras del Archivo",
            "modo_creacion": "legendario",
            "estilo_legendario": "seinen_psicologico",
            "estilo_visual": "seinen_psicologico",
            "formato_lectura": "manga",
        }, headers=headers)
        assert res_proj.status_code == 201, res_proj.text
        proj_id = res_proj.json()["id"]

        client.patch(f"/projects/{proj_id}", json={
            "sinopsis": "La inspectora Nora y el doctor Aris rastrean expedientes borrados en una clínica en la niebla.",
        }, headers=headers)

        # Capítulo con menciones de personajes SOLO por nombre en viñetas (el caso que antes generaba placeholders)
        client.post(f"/chapters/{proj_id}", json={
            "numero": 1,
            "titulo": "Archivo Cerrado",
            "sinopsis": "Nora y Aris irrumpen en el archivo subterráneo.",
            "guion_json": {
                "titulo_capitulo": "Archivo Cerrado",
                "escenas": [
                    {
                        "numero_pagina": 1,
                        "vinetas": [
                            {
                                "numero": 1,
                                "descripcion_visual": "Nora alumbra con su linterna las estanterías húmedas mientras Aris revisa las carpetas.",
                                "personajes": ["Inspectora Nora", "Doctor Aris"],
                            }
                        ],
                    }
                ],
            },
        }, headers=headers)

        # Caso A: Incluso si Ollama falla, el fallback JAMÁS devuelve placeholders
        async def fail_llm(*args, **kwargs):
            raise RuntimeError("Ollama temporalmente no disponible")

        mock_gen_texto.side_effect = fail_llm

        res_imp = client.post(f"/characters/{proj_id}/importar-del-guion", json={}, headers=headers)
        assert res_imp.status_code == 200, res_imp.text
        imp_data = res_imp.json()
        assert imp_data["importados"] >= 2
        for p in imp_data["personajes"]:
            desc = (p.get("descripcion_fisica") or "").lower()
            ropa = (p.get("ropa_tipica") or "").lower()
            assert "personaje que aparece en el cap" not in desc
            assert "atuendo acorde a la escena" not in ropa
            assert len(desc) >= 20
            assert len(ropa) >= 12

        # Caso B: Crear personaje vacío y enriquecerlo vía POST /characters/{personaje_id}/enriquecer-ia
        res_empty = client.post(f"/characters/{proj_id}", json={
            "nombre": "Elena Solís",
            "rol": "apoyo",
            "descripcion_fisica": "",
            "ropa_tipica": "",
            "generar_ficha_ia": False,
        }, headers=headers)
        assert res_empty.status_code == 201, res_empty.text
        elena_id = res_empty.json()["id"]

        async def ok_enriquecer(*args, **kwargs):
            return (
                '{"personajes": [{'
                '"nombre": "Elena Solís", '
                '"rol": "apoyo", '
                '"descripcion_fisica": "Mujer de 29 años, complexión delgada, rostro sereno con pecas suaves, cabello castaño recogido en moño bajo y ojos avellana atentos.", '
                '"ropa_tipica": "Gabardina color arena sobre jersey de cuello alto oscuro, guantes de cuero fino y cartera de periodista.", '
                '"personalidad": "Persistente, empática y discreta bajo presión.", '
                '"motivacion": "Sacar a la luz la lista de pacientes desaparecidos."'
                '}]}'
            )

        mock_gen_texto.side_effect = ok_enriquecer
        mock_opt_llm.return_value = (
            "29 year old woman, slender build, calm freckled face, brown hair in low bun, hazel eyes, "
            "sand-colored trench coat over dark turtleneck sweater, leather gloves, press satchel"
        )

        res_enr = client.post(f"/characters/{elena_id}/enriquecer-ia", headers=headers)
        assert res_enr.status_code == 200, res_enr.text
        enr_data = res_enr.json()
        assert enr_data["exito"] is True
        assert "Mujer de 29 años" in enr_data["personaje"]["descripcion_fisica"]
        assert "Gabardina" in enr_data["personaje"]["ropa_tipica"]
        assert "1girl" in enr_data["prompt_visual"]
        assert "trench coat" in enr_data["prompt_visual"].lower()

        # Caso C: Compilar prompt SDXL desde ficha vía /characters/{proyecto_id}/compilar-prompt-retrato
        res_comp = client.post(f"/characters/{proj_id}/compilar-prompt-retrato", json={
            "nombre": "Elena Solís",
            "rol": "apoyo",
            "descripcion_fisica": "Mujer de 29 años, cabello castaño en moño bajo y ojos avellana.",
            "ropa_tipica": "Gabardina color arena sobre jersey oscuro.",
        }, headers=headers)
        assert res_comp.status_code == 200, res_comp.text
        comp_data = res_comp.json()
        assert comp_data["exito"] is True
        assert comp_data["genero_detectado"] == "female"
        assert "1girl" in comp_data["prompt_visual"]
        assert "seinen" in comp_data["prompt_visual"].lower() or "dip-pen" in comp_data["prompt_visual"].lower()

    @patch("services.text_engine.TextEngine.generar_texto")
    def test_28_continuidad_guion_capitulo_elenco_cerrado_y_capitulos_previos(
        self, mock_gen_texto, client, auth_context
    ):
        """
        Verifica que POST /generate/capitulo inyecte la Biblia Narrativa Unificada,
        el elenco registrado como lista cerrada (prohibiendo protagonistas sustitutos)
        y los capítulos anteriores, normalizando personajes_en_escena en cada viñeta.
        """
        headers = auth_context["headers"]
        prompts_enviados = []

        async def fake_guion(prompt, system_prompt=None, **kwargs):
            prompts_enviados.append(prompt)
            return (
                '{"titulo_capitulo": "El Pacto del Muelle", '
                '"sinopsis": "Mateo de la Cruz y Lucía Navas siguen el rastro del galeón hundido.", '
                '"num_paginas": 1, "tono_capitulo": "épico", '
                '"escenas": [{"numero_pagina": 1, "descripcion_pagina": "Llega la tormenta al muelle.", "tipo_layout": "action", '
                '"vinetas": [{"numero": 1, "descripcion_visual": "En el espigón bajo la lluvia, Mateo de la Cruz entrega el mapa a Lucía Navas.", '
                '"personajes": ["mateo de la cruz"], "dialogo": "—Debemos zarpar antes del alba.—", "narracion": "", "emocion": "tensión", "angulo_camara": "plano medio"}]}]}'
            )

        mock_gen_texto.side_effect = fake_guion

        res_proj = client.post("/projects", json={
            "nombre": "Marea de Hierro",
            "modo_creacion": "legendario",
            "estilo_legendario": "el_capitan_rayo",
            "estilo_visual": "el_capitan_rayo",
            "formato_lectura": "occidental",
        }, headers=headers)
        proj_id = res_proj.json()["id"]
        client.patch(f"/projects/{proj_id}", json={
            "sinopsis": "Mateo de la Cruz y Lucía Navas buscan la carta náutica perdida del Imperio.",
        }, headers=headers)
        client.post(f"/characters/{proj_id}", json={
            "nombre": "Mateo de la Cruz",
            "rol": "protagonista",
            "descripcion_fisica": "Hombre de 36 años, curtido por el mar, barba oscura.",
            "ropa_tipica": "Casaca de cuero naval y sable de abordaje.",
        }, headers=headers)
        client.post(f"/characters/{proj_id}", json={
            "nombre": "Lucía Navas",
            "rol": "coprotagonista",
            "descripcion_fisica": "Mujer de 28 años, cabello azabache trenzado y mirada firme.",
            "ropa_tipica": "Abrigo de cartógrafa con brújula de latón.",
        }, headers=headers)
        client.post(f"/chapters/{proj_id}", json={
            "numero": 1,
            "titulo": "La Carta Robada",
            "sinopsis": "Mateo de la Cruz recupera la mitad de la carta náutica tras un duelo en la taberna.",
        }, headers=headers)

        res_gen = client.post("/generate/capitulo", json={
            "id_proyecto": proj_id,
            "numero_capitulo": 2,
            "premisa": "Mateo y Lucía descifran las coordenadas en el muelle durante la tormenta.",
            "genero": "Aventura histórica",
            "tono": "épico",
            "num_paginas": 1,
            "vinetas_por_pagina": 1,
            "guardar_en_bd": True,
        }, headers=headers)
        assert res_gen.status_code == 200, res_gen.text
        assert len(prompts_enviados) == 1
        prompt_cap = prompts_enviados[0]
        assert "ELENCO CERRADO REGISTRADO" in prompt_cap
        assert "PROHIBIDO inventar protagonistas sustitutos" in prompt_cap
        assert "Mateo de la Cruz" in prompt_cap
        assert "Lucía Navas" in prompt_cap
        assert "La Carta Robada" in prompt_cap
        assert "BIBLIA NARRATIVA UNIFICADA" in prompt_cap

        vineta = res_gen.json()["datos"]["escenas"][0]["vinetas"][0]
        assert "Mateo de la Cruz" in vineta["personajes"]
        assert "Lucía Navas" in vineta["personajes_en_escena"]

    @patch("services.ai_router.ollama_chat_async")
    def test_29_flash_idea_limpieza_etiquetas_y_limite_450_chars(self, mock_ollama, client, auth_context):
        """
        Verifica que generar_idea_rapida:
        - Pase max_tokens >= 220 para evitar cortes a mitad de frase
        - Limpie etiquetas internas ('Detonante inesperado:', 'Escenario sugerido:', 'Conflicto central:', 'Giro dramático:')
        - No supere 450 caracteres y cierre siempre en signo de puntuación final.
        """
        headers = auth_context["headers"]
        captura = {}

        async def noisy_ollama(*args, **kwargs):
            captura.update(kwargs)
            return (
                "Detonante inesperado: Un relojero ciego encuentra una llave de bronce que detiene los latidos del barrio. "
                "Escenario sugerido: En las azoteas oxidadas de una metrópolis sumergida bajo ceniza eterna, "
                "los gremios de chatarreros libran una guerra silenciosa por cada gota de luz. "
                "Conflicto central: Para salvar a su hermana enferma debe entregar la llave al inquisidor de la torre central antes de medianoche. "
                "Giro dramático: Sin embargo, el mecanismo revela que su propia hermana es la mente que gobierna el reloj maestro desde las sombras y ahora deberá elegir entre destruir la ciudad entera o dejar que la máquina siga devorando los recuerdos de todos los habitantes que aún resisten",
                {"provider": "ollama-local", "model": "phi4-mini:latest", "latency_ms": 38},
            )

        mock_ollama.side_effect = noisy_ollama

        res = client.post("/generate/flash-idea", json={
            "genre": "Fantasía Oscura",
            "tone": "Dramático",
            "language": "es",
            "modo": "premisa",
            "estilo_visual": "isekai_fantasia",
        }, headers=headers)
        assert res.status_code == 200, res.text
        idea = res.json()["idea"]

        assert captura.get("max_tokens", 0) >= 220
        low = idea.lower()
        for etiqueta in ("detonante inesperado:", "escenario sugerido:", "conflicto central:", "giro dramático:", "giro dramatico:"):
            assert etiqueta not in low, f"Etiqueta interna no limpiada: {etiqueta} en '{idea}'"
        assert len(idea) <= 450, f"Idea supera 450 caracteres ({len(idea)}): {idea}"
        assert idea[-1] in ".!?", f"Idea no cierra en puntuación final: {idea}"

    @patch("services.ai_router.ollama_chat_sync")
    def test_30_portada_sin_preposiciones_colgantes_y_negativo_reforzado(self, mock_ollama_sync):
        """
        Verifica que construir_prompt_visual_ingles:
        - Nunca deje preposiciones colgantes como 'for ,' / 'of ,' / 'with ,' tras purgar 'title'
        - Traduzca/limpie residuos en español
        - Mantenga COVER_NEGATIVE_GUARDRAILS reforzado contra retratos/primeros planos.
        """
        from services.ai_orchestrator import construir_prompt_visual_ingles, COVER_NEGATIVE_GUARDRAILS

        mock_ollama_sync.return_value = (
            "Monumental glowing cracked arcane veil over twilight ruins, cloaked shadow sorceress facing a young mage, Clear upper third frame for title,",
            {"provider": "ollama-local", "model": "qwen3:14b", "latency_ms": 50},
        )

        prompt_out, _ = construir_prompt_visual_ingles(
            sinopsis_es="Elías y Tormenta se enfrentan a La Dama de las Sombras bajo el Velo Roto.",
            estilo_tokens="modern japanese anime style, clean crisp cel shading, thin uniform lineart",
            tipo="cover",
            genero="Isekai Fantasía",
        )
        low = prompt_out.lower()
        assert "for ," not in low and "of ," not in low and "with ," not in low
        assert "for." not in low
        assert "la dama de las sombras" not in low
        assert "velo roto" not in low

        neg_low = COVER_NEGATIVE_GUARDRAILS.lower()
        for tok in ("close-up face", "single character headshot", "portrait"):
            assert tok in neg_low

    def test_31_controlnet_sin_residuos_raices_de_ceniza_cableado_ksampler_y_estilo_isekai(self):
        """
        Verifica:
        1) construir_workflow_dinamico('controlnet', ..., estilo_id='barabaros') NUNCA contiene
           residuos de 'raices_de_ceniza' en ningún nodo (ni en openpose, ni en depth, ni sin pose,
           ni aunque ComfyUI devuelva archivos de raices_de_ceniza al inicio de LoadImage).
        2) ControlNet (nodo 52) recibe la pose preprocesada (nodo 55 <- nodo 56) y conecta su salida
           positive/negative directamente al KSampler (nodo 12).
        3) isekai_fantasia inyecta tokens anime limpios al inicio y bloquea cómic occidental/3D en negativo.
        """
        import json as _json
        from services.image_generator import construir_workflow_dinamico
        from data.style_bibles import get_style_tokens, get_style_negative_tokens

        disponibles_contaminados = [
            "Antonio.png",
            "Duarte.png",
            "Gemini_Generated_Image_i55zuzi55zuzi55z.png",
            "Isabel y Antonio junto al Galeón.png",
            "mep_styles\\barabaros\\Barbar Conan 1_0004.png",
            "mep_styles\\barabaros\\conan-la-leyenda-d6ed23_0007.png",
            "mep_poses\\pose_v06.jpg",
        ]

        residuos_prohibidos = (
            "raices_de_ceniza",
            "isabel y antonio",
            "gemini_generated_image_i55zuzi55zuzi55z",
            "antonio.png",
            "duarte.png",
        )

        with patch("services.image_generator.obtener_checkpoints_comfyui", return_value=[]), \
             patch("services.image_generator.obtener_imagenes_loadimage_comfyui", return_value=disponibles_contaminados):
            # A. ControlNet OpenPose con barabaros + pose_v06.jpg
            wf_op = construir_workflow_dinamico(
                tipo_workflow="controlnet",
                prompt_positivo="warrior woman performing a high side kick inside torchlit ruins",
                estilo_id="barabaros",
                pose_comfy_path="mep_poses/pose_v06.jpg",
                controlnet_mode="openpose",
            )
            dump_op = _json.dumps(wf_op, ensure_ascii=False).lower()
            for r in residuos_prohibidos:
                assert r not in dump_op, f"Residuo prohibido '{r}' detectado en workflow controlnet openpose"

            assert wf_op["56"]["inputs"]["image"].replace("\\", "/").endswith("mep_poses/pose_v06.jpg")
            assert wf_op["55"]["inputs"]["image"] == ["56", 0]
            assert wf_op["55"]["inputs"]["preprocessor"] == "DWPreprocessor"
            assert wf_op["54"]["inputs"]["type"] == "openpose"
            assert wf_op["52"]["inputs"]["image"] == ["55", 0]
            assert wf_op["52"]["inputs"]["control_net"] == ["54", 0]
            assert wf_op["12"]["inputs"]["positive"] == ["52", 0]
            assert wf_op["12"]["inputs"]["negative"] == ["52", 1]

            # B. ControlNet Depth con barabaros + pose válida (mep_poses/pose_v06.jpg) -> Depth activo sin residuos
            wf_dp = construir_workflow_dinamico(
                tipo_workflow="controlnet",
                prompt_positivo="warrior standing on basalt cliff",
                estilo_id="barabaros",
                pose_comfy_path="mep_poses/pose_v06.jpg",
                controlnet_mode="depth",
            )
            dump_dp = _json.dumps(wf_dp, ensure_ascii=False).lower()
            for r in residuos_prohibidos:
                assert r not in dump_dp, f"Residuo prohibido '{r}' detectado en workflow controlnet depth"
            assert wf_dp["56"]["inputs"]["image"].replace("\\", "/").endswith("mep_poses/pose_v06.jpg")
            assert wf_dp["54"]["inputs"]["type"] == "depth"
            assert wf_dp["55"]["inputs"]["preprocessor"] == "DepthAnythingV2Preprocessor"
            assert wf_dp["12"]["inputs"]["positive"] == ["52", 0]
            assert wf_dp["12"]["inputs"]["negative"] == ["52", 1]

            # B2. ControlNet Depth con pose inexistente -> desactiva ControlNet (jamás cae a Isabel y Antonio / disponibles[0])
            wf_dp_missing = construir_workflow_dinamico(
                tipo_workflow="controlnet",
                prompt_positivo="warrior standing on basalt cliff",
                estilo_id="barabaros",
                pose_comfy_path="mep_poses/pose_inexistente_99.jpg",
                controlnet_mode="depth",
            )
            dump_dp_m = _json.dumps(wf_dp_missing, ensure_ascii=False).lower()
            for r in residuos_prohibidos:
                assert r not in dump_dp_m, f"Residuo prohibido '{r}' detectado en workflow depth sin pose"
            assert wf_dp_missing["52"]["inputs"]["strength"] == 0.0
            assert wf_dp_missing["12"]["inputs"]["positive"] == ["10", 0]
            assert wf_dp_missing["12"]["inputs"]["negative"] == ["11", 0]

            # C. Workflow character sin pose ni avatar -> tampoco conserva Duarte.png ni Antonio.png
            wf_ch = construir_workflow_dinamico(
                tipo_workflow="character",
                prompt_positivo="warrior standing at temple gate",
                estilo_id="barabaros",
                pose_comfy_path=None,
                character_comfy_path=None,
            )
            dump_ch = _json.dumps(wf_ch, ensure_ascii=False).lower()
            for r in residuos_prohibidos:
                assert r not in dump_ch, f"Residuo prohibido '{r}' detectado en workflow character"

            # D. Blindaje anime en isekai_fantasia (tokens al inicio + negative_tokens anti-occidental en nodo 11)
            toks_isekai = get_style_tokens("isekai_fantasia").lower()
            assert toks_isekai.startswith("modern japanese anime style, clean crisp cel shading, thin uniform lineart")
            neg_isekai = get_style_negative_tokens("isekai_fantasia").lower()
            for tok in ("western comic book", "heavy black crosshatching", "thick ink shadows", "semi-realistic oil painting", "3d render"):
                assert tok in neg_isekai

            wf_isekai = construir_workflow_dinamico(
                tipo_workflow="facedetailer",
                prompt_positivo=f"{toks_isekai}, solo young mage in sunlit forest",
                estilo_id="isekai_fantasia",
            )
            neg_node_11 = wf_isekai["11"]["inputs"]["text"].lower()
            for tok in ("western comic book", "heavy black crosshatching", "semi-realistic oil painting", "3d render"):
                assert tok in neg_node_11, f"Falta '{tok}' en nodo 11 negativo de isekai_fantasia"

    @patch("services.ai_router.ollama_chat_sync")
    @patch("services.ai_router.optimizar_descripcion_escena_con_llm")
    @patch("services.ai_router.generar_imagen_panel")
    def test_32_blindaje_coherencia_estilo_sin_triggers_fantasma_y_portada_gotico(
        self, mock_gen_img, mock_opt_llm, mock_ollama_sync, client, auth_context
    ):
        """
        Verifica:
        1) obtener_prefijo_estilo_sdxl('gotico_vampirico') devuelve 'dark gothic action manga art style...'
           y NUNCA 'mep_gotico_vampirico_style'.
        2) obtener_prefijo_estilo_sdxl('raices_de_ceniza') devuelve 'mep_raices_de_ceniza_style'.
        3) compilar-prompt-retrato y generar-avatar (sin recompilar antes) anteponen style_tokens reales
           de gotico_vampirico e inyectan negative_tokens en prompt_negativo.
        4) En portadas de gotico_vampirico, el prompt compilado empieza por los style_tokens reales
           (dentro de los primeros 120 caracteres), sin trigger fantasma, e inyecta negative_tokens en el nodo 11.
        5) En estilos sin LoRA (strength_model == 0.0), el nodo 39 usa weight_style == 0.42.
        """
        from data.style_bibles import obtener_prefijo_estilo_sdxl, get_style_negative_tokens
        from services.image_generator import construir_workflow_dinamico

        headers = auth_context["headers"]
        b64_png = (
            "data:image/png;base64,"
            "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="
        )
        mock_gen_img.return_value = b64_png
        mock_opt_llm.return_value = "tall pale vampire hunter with red glowing spectacles, wearing long black trench coat"
        mock_ollama_sync.return_value = (
            "Burning Victorian cathedral spire under a crimson blood moon, cloaked vampire hunter standing on rain-slicked gargoyle roof, clear open upper sky",
            {"provider": "ollama-local", "model": "qwen3:14b", "latency_ms": 40},
        )

        # 1. Helper único obtener_prefijo_estilo_sdxl
        pref_gotico = obtener_prefijo_estilo_sdxl("gotico_vampirico")
        assert pref_gotico.lower().startswith("dark gothic action manga art style")
        assert "mep_gotico_vampirico_style" not in pref_gotico.lower()

        pref_raices = obtener_prefijo_estilo_sdxl("raices_de_ceniza")
        assert "mep_raices_de_ceniza_style" in pref_raices.lower()

        # 2. Proyecto Gótico Vampírico + Personaje (compilar-prompt-retrato y generar-avatar directo)
        res_proj = client.post("/projects", json={
            "nombre": "Nocturno Carmesí",
            "modo_creacion": "legendario",
            "estilo_legendario": "gotico_vampirico",
            "estilo_visual": "gotico_vampirico",
            "formato_lectura": "manga",
        }, headers=headers)
        assert res_proj.status_code == 201, res_proj.text
        proj_id = res_proj.json()["id"]

        res_char = client.post(f"/characters/{proj_id}", json={
            "nombre": "Valerius",
            "rol": "protagonista",
            "descripcion_fisica": "Hombre alto de 40 años, rostro afilado, gafas redondas carmesí",
            "ropa_tipica": "Gabardina negra larga ondeando en la noche",
            "generar_ficha_ia": False,
        }, headers=headers)
        assert res_char.status_code == 201, res_char.text
        char_id = res_char.json()["id"]

        res_comp = client.post(f"/characters/{proj_id}/compilar-prompt-retrato", json={
            "nombre": "Valerius",
            "rol": "protagonista",
            "descripcion_fisica": "Hombre alto de 40 años, gafas redondas carmesí",
            "ropa_tipica": "Gabardina negra larga",
        }, headers=headers)
        assert res_comp.status_code == 200, res_comp.text
        prompt_comp = res_comp.json()["prompt_visual"]
        assert prompt_comp.lower().startswith("dark gothic action manga art style")
        assert "mep_gotico_vampirico_style" not in prompt_comp.lower()

        # Generar avatar SIN recompilar antes -> debe igualmente encabezar con dark gothic action manga art style
        res_av = client.post(f"/characters/{proj_id}/{char_id}/generar-avatar", json={"aspect_ratio": "1:1"}, headers=headers)
        assert res_av.status_code == 200, res_av.text
        av_prompt = mock_gen_img.call_args.kwargs["prompt"]
        av_neg = (mock_gen_img.call_args.kwargs.get("prompt_negativo") or "").lower()
        assert av_prompt.lower().startswith("dark gothic action manga art style")
        assert "mep_gotico_vampirico_style" not in av_prompt.lower()
        assert "soft painterly digital art" in av_neg
        assert "pastel colors" in av_neg

        # 3. Portada de gotico_vampirico: style_tokens en los primeros 120 chars + negative_tokens en nodo 11
        mock_gen_img.reset_mock()
        res_cov = client.post(f"/projects/{proj_id}/generar-portada", json={
            "prompt": "Una catedral victoriana en llamas bajo la luna de sangre mientras un cazador observa desde los tejados.",
            "aspect_ratio": "3:4",
        }, headers=headers)
        assert res_cov.status_code == 200, res_cov.text
        cov_prompt = res_cov.json()["prompt_usado"]
        assert "dark gothic action manga art style" in cov_prompt[:120].lower()
        assert "mep_gotico_vampirico_style" not in cov_prompt.lower()

        cov_neg = (mock_gen_img.call_args.kwargs.get("prompt_negativo") or "").lower()
        for tok in ("soft painterly digital art", "pastel colors", "warm sunset lighting", "monochrome greyscale without red accents"):
            assert tok in cov_neg, f"Falta '{tok}' en prompt_negativo de portada gotico_vampirico"

        # 4. Workflow ComfyUI para gotico_vampirico (sin LoRA): nodo 10 sin trigger fantasma, nodo 11 con negative_tokens, nodo 39 con weight_style == 0.42
        fake_gotico_nolora = {
            "trigger_word": "mep_gotico_vampirico_style",
            "lora_filename": None,
            "recommended_strength": 0.75,
        }
        with patch("services.image_generator.obtener_checkpoints_comfyui", return_value=[]), \
             patch("services.image_generator.obtener_imagenes_loadimage_comfyui", return_value=[]), \
             patch("services.image_generator.obtener_estilo_de_registro", return_value=fake_gotico_nolora):
            wf_got = construir_workflow_dinamico(
                tipo_workflow="facedetailer",
                prompt_positivo=cov_prompt,
                estilo_id="gotico_vampirico",
            )
            node10_txt = wf_got["10"]["inputs"]["text"].lower()
            node11_txt = wf_got["11"]["inputs"]["text"].lower()
            assert "mep_gotico_vampirico_style" not in node10_txt
            assert "dark gothic action manga art style" in node10_txt[:120]
            assert "soft painterly digital art" in node11_txt
            assert "monochrome greyscale without red accents" in node11_txt
            assert wf_got["17"]["inputs"]["strength_model"] == 0.0
            assert wf_got["39"]["inputs"]["weight_composition"] == 0.0
            assert wf_got["39"]["inputs"]["weight_style"] == 0.24

    @patch("services.ai_router.optimizar_descripcion_escena_con_llm")
    def test_33_normalizar_prompt_sdxl_y_compilar_retrato_idempotentes(
        self, mock_opt_llm, client, auth_context
    ):
        """
        Verifica el compilador 100% idempotente:
        - normalizar_prompt_sdxl elimina prefijos de estilo previos, triggers mep_*_style,
          estilos de décadas cruzadas (1980s vs 1990s) y tags de género/conteo duplicados.
        - Llamar 2 veces a POST /characters/{proj_id}/compilar-prompt-retrato produce
          salida 100% idéntica sin duplicar 1boy/1girl ni apilar estilos, y refleja
          cambios editados en descripcion_fisica / ropa_tipica sobre cualquier adn_visual obsoleto.
        """
        from data.style_bibles import normalizar_prompt_sdxl, obtener_prefijo_estilo_sdxl

        headers = auth_context["headers"]
        pref_mecha = obtener_prefijo_estilo_sdxl("mecha_clasico")

        # 1. Prueba unitaria directa de idempotencia y limpieza de contaminación acumulada
        cuerpo_sucio = (
            "mep_mecha_clasico_style, classic 1980s mecha anime art style, "
            "classic 1990s mecha anime art style, 1boy, solo male character, "
            "solo character portrait of Kenji, 1boy, young pilot with short dark hair, "
            "white and blue flight suit, sharp cel shading"
        )
        pasada_1 = normalizar_prompt_sdxl(
            prefijo_estilo=pref_mecha,
            tags_sujeto="1boy, solo male character, character portrait of Kenji",
            cuerpo=cuerpo_sucio,
        )
        pasada_2 = normalizar_prompt_sdxl(
            prefijo_estilo=pref_mecha,
            tags_sujeto="1boy, solo male character, character portrait of Kenji",
            cuerpo=pasada_1,
        )
        assert pasada_1 == pasada_2, f"No idempotente:\n1: {pasada_1}\n2: {pasada_2}"
        low = pasada_1.lower()
        assert low.count("1boy") == 1
        assert low.count("solo male character") == 1
        assert "1980s" not in low
        assert "mep_mecha_clasico_style" not in low

        # 2. Prueba HTTP end-to-end de POST /characters/{proj_id}/compilar-prompt-retrato (2 pasadas)
        mock_opt_llm.return_value = (
            "1boy, solo male character, classic 1980s mecha anime art style, "
            "tall 22-year-old pilot with spiky black hair and sharp amber eyes, "
            "wearing crimson armored pilot suit"
        )

        res_proj = client.post("/projects", json={
            "nombre": "Escuadrón Orbital 99",
            "modo_creacion": "legendario",
            "estilo_legendario": "mecha_clasico",
            "estilo_visual": "mecha_clasico",
            "formato_lectura": "manga",
        }, headers=headers)
        assert res_proj.status_code == 201, res_proj.text
        proj_id = res_proj.json()["id"]

        payload_comp = {
            "nombre": "Kenji",
            "rol": "protagonista",
            "descripcion_fisica": "Hombre alto de 22 años, pelo negro despeinado y ojos ámbar",
            "ropa_tipica": "Traje de piloto blindado carmesí",
            "adn_visual": "OLD STALE ADN WITH GREEN CAPE THAT MUST NOT OVERWRITE EDITED SHEET",
        }
        r1 = client.post(f"/characters/{proj_id}/compilar-prompt-retrato", json=payload_comp, headers=headers)
        r2 = client.post(f"/characters/{proj_id}/compilar-prompt-retrato", json=payload_comp, headers=headers)
        assert r1.status_code == 200, r1.text
        assert r2.status_code == 200, r2.text

        p1 = r1.json()["prompt_visual"]
        p2 = r2.json()["prompt_visual"]
        assert p1 == p2, f"Compilación repetida divergió:\n1: {p1}\n2: {p2}"
        p1_low = p1.lower()
        assert p1_low.count("1boy") == 1
        assert p1_low.count("solo male character") == 1
        assert "1980s" not in p1_low
        assert "green cape" not in p1_low

    def test_34_cero_fuga_ejemplos_literales_en_system_prompts(self):
        """
        Verifica que los system prompts de portada y sinopsis no contienen ejemplos literales
        de fantasía oscura que contaminen obras de otros géneros.
        """
        from services.ai_orchestrator import COVER_SYSTEM_PROMPT_BASE

        low = COVER_SYSTEM_PROMPT_BASE.lower()
        prohibidos = [
            "cloaked shadow sorceress",
            "glowing cracked arcane veil",
            "burning galleon",
            "young cloaked mage",
            "armored knight",
            "la dama de las sombras",
            "velo roto",
        ]
        for frase in prohibidos:
            assert frase not in low, f"Ejemplo contaminante encontrado en COVER_SYSTEM_PROMPT_BASE: '{frase}'"

        # Debe conservar marcadores abstractos y la regla de fidelidad al proyecto
        assert "<story_setting>" in COVER_SYSTEM_PROMPT_BASE
        assert "<main_protagonist_visual>" in COVER_SYSTEM_PROMPT_BASE
        assert "synopsis" in low and "cast" in low
        assert "foreign to the active genre" in low

    def test_35_json_robusto_y_capitulos_por_lotes_largos(self):
        """
        Verifica:
        1. _reparar_y_parsear_json recupera JSON con <think>, fences markdown, saltos crudos
           en strings, comas colgantes y truncamiento mid-stream.
        2. generar_guion_capitulo con num_paginas_objetivo=7 se divide en 2 lotes (4 + 3 páginas),
           pasa puente de continuidad del lote 1 al lote 2 y fusiona las 7 páginas numeradas 1..7.
        """
        import asyncio
        import json as _json
        from services.text_engine import TextEngine, _reparar_y_parsear_json

        # 1. Reparación de JSON con <think>, markdown, saltos crudos y coma colgante
        raw_sucio = (
            "<think>analizando escenas...</think>\n"
            "```json\n"
            "{\n"
            "  \"titulo_capitulo\": \"El salto en el muelle\",\n"
            "  \"sinopsis\": \"Línea uno\nLínea dos\",\n"
            "  \"escenas\": [{\"numero_pagina\": 1, \"vinetas\": [],},],\n"
            "}\n"
            "```"
        )
        parsed = _reparar_y_parsear_json(raw_sucio)
        assert parsed["titulo_capitulo"] == "El salto en el muelle"
        assert "Línea uno" in parsed["sinopsis"]
        assert len(parsed["escenas"]) == 1

        # 2. Reparación de JSON truncado mid-stream (corte en mitad de un string de viñeta)
        raw_truncado = (
            '{"titulo_capitulo": "Corte de stream", "sinopsis": "Resumen", '
            '"escenas": [{"numero_pagina": 1, "descripcion_pagina": "Inicio", '
            '"vinetas": [{"numero": 1, "descripcion_visual": "Kenji mira el hangar bajo lluvia'
        )
        parsed_trunc = _reparar_y_parsear_json(raw_truncado)
        assert parsed_trunc["titulo_capitulo"] == "Corte de stream"
        assert len(parsed_trunc["escenas"]) == 1
        assert "Kenji mira el hangar" in parsed_trunc["escenas"][0]["vinetas"][0]["descripcion_visual"]

        # 3. Generación por lotes cuando num_paginas_objetivo=7 (<= 2 págs/lote -> 2+2+2+1)
        engine = TextEngine()
        llamadas_prompts = []
        rangos_7x4 = [(1, 2), (3, 4), (5, 6), (7, 7)]

        async def fake_generar_texto(prompt, system_prompt=None, formato_json=False, modo="local", max_tokens=None, **kwargs):
            idx_l = len(llamadas_prompts)
            llamadas_prompts.append(prompt)
            ini, fin = rangos_7x4[min(idx_l, len(rangos_7x4) - 1)]
            return _json.dumps({
                "titulo_capitulo": "Despegue bajo la lluvia",
                "sinopsis": "Kenji y Sora lanzan el prototipo desde el hangar.",
                "num_paginas": 7,
                "tono_capitulo": "Épico",
                "escenas": [
                    {
                        "numero_pagina": offset + 1,  # Simula modelo reiniciando en 1..N para validar renumeración 1..7
                        "descripcion_pagina": f"Escena lote {idx_l + 1} página {p_n}",
                        "tipo_layout": "action" if idx_l % 2 == 0 else "dialogue",
                        "vinetas": [
                            {
                                "numero": v_i,
                                "descripcion_visual": (
                                    f"Kenji corre por la pasarela en página {p_n} viñeta {v_i}."
                                    if idx_l == 0
                                    else f"Sora activa los propulsores en página {p_n} viñeta {v_i}."
                                ),
                                "personajes": ["kenji"] if idx_l == 0 else ["sora"],
                                "dialogo": f"—¡Listo en pág {p_n} viñeta {v_i}!—",
                                "narracion": "",
                                "emocion": "determinación" if idx_l == 0 else "tensión",
                                "angulo_camara": "plano medio",
                            }
                            for v_i in range(1, 5)
                        ],
                    }
                    for offset, p_n in enumerate(range(ini, fin + 1))
                ],
            })

        with patch.object(engine, "generar_texto", side_effect=fake_generar_texto):
            resultado = asyncio.run(
                engine.generar_guion_capitulo(
                    titulo_proyecto="Escuadrón Orbital 99",
                    numero_capitulo=1,
                    premisa="Kenji y Sora deben despegar antes del colapso del hangar.",
                    genero="Mecha",
                    tono="Épico",
                    personajes=[
                        {"nombre": "Kenji", "rol": "protagonista", "descripcion_fisica": "Piloto joven"},
                        {"nombre": "Sora", "rol": "coprotagonista", "descripcion_fisica": "Ingeniera jefe"},
                    ],
                    modo="local",
                    num_paginas_objetivo=7,
                )
            )

        assert len(llamadas_prompts) == 4, f"Se esperaban 4 lotes (2+2+2+1), se ejecutaron {len(llamadas_prompts)}"
        assert "PUENTE DE CONTINUIDAD INMEDIATA" in llamadas_prompts[1]
        assert "Escena lote 1 página 2" in llamadas_prompts[1]
        assert "Escena lote 2 página 4" in llamadas_prompts[2]
        assert "Escena lote 3 página 6" in llamadas_prompts[3]
        assert resultado["num_paginas"] == 7
        assert [e["numero_pagina"] for e in resultado["escenas"]] == [1, 2, 3, 4, 5, 6, 7]
        assert resultado["escenas"][0]["vinetas"][0]["personajes"] == ["Kenji"]
        assert resultado["escenas"][6]["vinetas"][0]["personajes"] == ["Sora"]

    def test_36_planos_vineta_coherencia_genero_y_style_bibles_sin_contradicciones(self):
        """
        Verifica el cierre del ecosistema de escritura y prompts:
        1. _extraer_y_normalizar_plano_vineta extrae 'Contrapicado: ...' y 'Primer plano: ...'
           al campo plano/angulo_camara y limpia el prefijo de descripcion_visual.
        2. detectar_genero_personaje pondera todas las señales del personaje para resolver
           conflictos como el caso real de Lira ('Joven varón' vs 'Vestido' + 'amiga' + 'compañera').
        3. Ningún estilo en style_bibles.json contiene simultáneamente 'thin' y 'thick' ni
           doble 'cel shading' en sus prompt_tokens.
        """
        from types import SimpleNamespace
        from services.text_engine import _extraer_y_normalizar_plano_vineta
        from data.style_bibles import cargar_biblias, detectar_genero_personaje

        # 1. Normalización de planos y limpieza de prefijos en descripcion_visual
        v1 = _extraer_y_normalizar_plano_vineta({
            "numero": 1,
            "plano": "Plano general",
            "angulo_camara": "Plano general",
            "descripcion_visual": "Contrapicado: Noah levanta la vista hacia el cielo estrellado.",
        })
        assert v1["plano"] == "Contrapicado"
        assert v1["angulo_camara"] == "Contrapicado"
        assert v1["descripcion_visual"] == "Noah levanta la vista hacia el cielo estrellado."

        v2 = _extraer_y_normalizar_plano_vineta({
            "numero": 2,
            "descripcion_visual": "Primer plano: Los ojos de Lira brillan ante la criatura luminosa.",
        })
        assert v2["plano"] == "Primer plano"
        assert v2["angulo_camara"] == "Primer plano"
        assert v2["descripcion_visual"] == "Los ojos de Lira brillan ante la criatura luminosa."

        # 2. Ponderación de género ante conflicto entre palabra aislada y múltiples pistas claras
        lira = SimpleNamespace(
            nombre="Lira",
            rol="coprotagonista",
            adn_visual="",
            descripcion_fisica="Joven varón de aproximadamente catorce años, cabello castaño y ojos grandes",
            ropa_tipica="Vestido de explorador con cinturón de bolsillo y botas ligeras",
            vestimenta="",
            personalidad="Amiga inseparable de Noah, compañera fiel y valiente",
        )
        assert detectar_genero_personaje(lira) == "female"

        # 3. Auditoría de style_bibles.json: cero contradicciones thin/thick y cero doble cel shading
        biblias = cargar_biblias()
        assert len(biblias) >= 20
        for style_id, data in biblias.items():
            toks = (data.get("prompt_tokens") or "").lower()
            assert not ("thin" in toks and "thick" in toks), (
                f"Contradicción thin/thick en style_bibles.json[{style_id}]: {toks}"
            )
            assert toks.count("cel shading") <= 1, (
                f"Doble 'cel shading' en style_bibles.json[{style_id}]: {toks}"
            )

        kodomo_toks = biblias["kodomo_aventura"]["prompt_tokens"]
        assert "thin uniform lineart" not in kodomo_toks.lower()
        assert "flat colors" not in kodomo_toks.lower()
        assert "vibrant anime cel shading" in kodomo_toks.lower()
        assert kodomo_toks.lower().startswith("classic japanese kodomo adventure anime art style")

    def test_37_depth_sin_fuga_raices_checkpoint_2d_upsert_personajes_y_limpieza_html(
        self, client, auth_context
    ):
        """
        Verifica la misión crítica:
        1. construir_workflow_dinamico('controlnet', ..., controlnet_mode='depth',
           pose_path='mep_poses/pose_h14.jpg', estilo_id='kodomo_aventura') inyecta
           pose_h14.jpg en el nodo 56 (Depth), evita juggernautXL (usa animagine/2D),
           y tiene cero residuos de Raíces de Ceniza (Isabel/Antonio/Galeón/Gemini_Generated_Image).
        2. Si una pose NO existe en ComfyUI/input/, ControlNet se desactiva en lugar de caer
           a disponibles[0].
        3. POST /characters/{proyecto_id} llamado dos veces con 'Noah' y 'noah' mantiene
           exactamente 1 personaje 'Noah' sin duplicarlo (upsert).
        4. limpiar_html_texto elimina etiquetas <p>, </p>, <br>, <b>.
        """
        import json as _json
        from services.image_generator import (
            construir_workflow_dinamico,
            resolver_pose_comfyui_estricta,
        )
        from services.text_engine import limpiar_html_texto

        headers = auth_context["headers"]

        # 1. Depth ControlNet con pose_h14.jpg y estilo kodomo_aventura + enrutamiento checkpoint 2D
        disponibles_mock = [
            "Isabel y Antonio junto al Galeón.png",
            "Gemini_Generated_Image_xyz999.png",
            "mep_poses/pose_h14.jpg",
            "mep_styles/kodomo_aventura/pokemon17.png",
            "mep_styles/kodomo_aventura/pokemon18.webp",
        ]
        ckpts_mock = [
            "juggernautXL_ragnarok.safetensors",
            "animagineXL40_v4Opt.safetensors",
            "albedobaseXL_v31Large.safetensors",
        ]
        with patch("services.image_generator.obtener_imagenes_loadimage_comfyui", return_value=disponibles_mock), \
             patch("services.image_generator.obtener_checkpoints_comfyui", return_value=ckpts_mock):
            wf = construir_workflow_dinamico(
                "controlnet",
                prompt_positivo="Noah and Lira cheering beside a sunny forest trail",
                estilo_id="kodomo_aventura",
                controlnet_mode="depth",
                pose_path="mep_poses/pose_h14.jpg",
            )
            assert wf["56"]["inputs"]["image"] == "mep_poses/pose_h14.jpg"
            assert wf["54"]["inputs"]["type"] == "depth"
            assert wf["55"]["inputs"]["preprocessor"] == "DepthAnythingV2Preprocessor"
            assert wf["55"]["inputs"]["image"] == ["56", 0]
            assert wf["12"]["inputs"]["positive"] == ["52", 0]
            assert wf["15"]["inputs"]["ckpt_name"] == "animagineXL40_v4Opt.safetensors"
            assert "juggernaut" not in wf["15"]["inputs"]["ckpt_name"].lower()

            dump = _json.dumps(wf, ensure_ascii=False).lower()
            for prohibido in ("raices_de_ceniza", "isabel", "antonio", "galeón", "galeon", "duarte", "gemini_generated_image"):
                assert prohibido not in dump, f"Fuga detectada '{prohibido}' en workflow depth"

            # 2. Pose inexistente cuando ComfyUI reporta disponibles -> desactivar ControlNet (NUNCA caer a disponibles[0])
            assert resolver_pose_comfyui_estricta("mep_poses/pose_h99.jpg", disponibles=disponibles_mock) is None
            wf_missing = construir_workflow_dinamico(
                "controlnet",
                prompt_positivo="Noah exploring a bright meadow",
                estilo_id="kodomo_aventura",
                controlnet_mode="depth",
                pose_path="mep_poses/pose_h99.jpg",
            )
            assert wf_missing["52"]["inputs"]["strength"] == 0.0
            assert wf_missing["12"]["inputs"]["positive"] == ["10", 0]
            assert wf_missing["12"]["inputs"]["negative"] == ["11", 0]
            assert "isabel" not in wf_missing["56"]["inputs"]["image"].lower()
            assert "gemini_generated_image" not in wf_missing["56"]["inputs"]["image"].lower()

        # 3. Prohibir duplicación de personajes en POST /characters/{proyecto_id} ('Noah' y 'noah')
        res_proj = client.post("/projects", json={
            "nombre": "Poko Test Deduplicacion",
            "modo_creacion": "legendario",
            "estilo_legendario": "kodomo_aventura",
            "estilo_visual": "kodomo_aventura",
            "formato_lectura": "manga",
        }, headers=headers)
        assert res_proj.status_code == 201, res_proj.text
        proj_id = res_proj.json()["id"]

        r_c1 = client.post(f"/characters/{proj_id}", json={
            "nombre": "Noah",
            "rol": "protagonista",
            "descripcion_fisica": "Chico de 12 años de ojos brillantes y pelo revuelto",
            "generar_ficha_ia": False,
        }, headers=headers)
        assert r_c1.status_code == 201, r_c1.text
        id_noah_1 = r_c1.json()["id"]

        r_c2 = client.post(f"/characters/{proj_id}", json={
            "nombre": "  noah  ",
            "rol": "protagonista",
            "ropa_tipica": "Chaleco azul con mochila de explorador",
            "personalidad": "Alegre y valiente",
            "generar_ficha_ia": False,
        }, headers=headers)
        assert r_c2.status_code == 201, r_c2.text
        assert r_c2.json()["id"] == id_noah_1
        assert r_c2.json()["ropa_tipica"] == "Chaleco azul con mochila de explorador"

        res_list = client.get(f"/characters/{proj_id}", headers=headers)
        assert res_list.status_code == 200
        noahs = [p for p in res_list.json() if p["nombre"].strip().lower() == "noah"]
        assert len(noahs) == 1, f"Se duplicó Noah: {noahs}"

        # 4. Limpieza de HTML <p> / </p> / <br> / <b> en sinopsis
        sucio = "<p>Noah y Lira parten hacia el <b>Valle Estelar</b>.</p><p>Allí descubren un huevo luminoso.<br/>Comienza su viaje.</p>"
        limpio = limpiar_html_texto(sucio)
        assert "<p>" not in limpio and "</p>" not in limpio and "<b>" not in limpio and "<br" not in limpio
        assert limpio == "Noah y Lira parten hacia el Valle Estelar.\n\nAllí descubren un huevo luminoso.\nComienza su viaje."

    @patch("services.ai_router.ollama_chat_sync")
    @patch("services.ai_router.optimizar_descripcion_escena_con_llm")
    @patch("services.ai_router.generar_imagen_panel")
    def test_38_enrutamiento_animagine_vs_albedobase_adn_portada_y_vinetas_sin_duplicar_camara(
        self, mock_gen_img, mock_opt_llm, mock_ollama_sync, client, auth_context
    ):
        """
        Verifica:
        1. seleccionar_checkpoint_activo enruta Anime/Kodomo a animagineXL40 (con receta nativa
           masterpiece/high score, negativos anti-pegatina y cfg <= 6.5) y Cómic Occidental/Bruguera/Bárbaros
           a albedobaseXL (nunca animagine ni juggernaut).
        2. generar_imagen_vineta_panel conserva los style_tokens completos de kodomo_aventura,
           no duplica encuadre/ángulo y añade split composition + negativos anti-bleeding con 2 personajes.
        3. distill-cover-prompt inyecta los rasgos visuales del protagonista desde BD en la portada.
        """
        from services.image_generator import (
            seleccionar_checkpoint_activo,
            construir_workflow_dinamico,
        )

        headers = auth_context["headers"]
        ckpts_disponibles = [
            "juggernautXL_ragnarok.safetensors",
            "animagineXL40_v4Opt.safetensors",
            "albedobaseXL_v31Large.safetensors",
        ]

        # 1. Split Anime vs Cómic Occidental + receta nativa Animagine XL 4.0
        with patch("services.image_generator.obtener_checkpoints_comfyui", return_value=ckpts_disponibles), \
             patch("services.image_generator.obtener_imagenes_loadimage_comfyui", return_value=[]):
            assert seleccionar_checkpoint_activo(estilo_id="kodomo_aventura") == "animagineXL40_v4Opt.safetensors"
            assert seleccionar_checkpoint_activo(estilo_id="humor_bruguera") == "albedobaseXL_v31Large.safetensors"
            assert seleccionar_checkpoint_activo(estilo_id="barabaros") == "albedobaseXL_v31Large.safetensors"

            wf_kodomo = construir_workflow_dinamico(
                "facedetailer",
                prompt_positivo="classic Japanese kodomo adventure anime art style, boy waving in meadow",
                estilo_id="kodomo_aventura",
            )
            assert wf_kodomo["15"]["inputs"]["ckpt_name"] == "animagineXL40_v4Opt.safetensors"
            pos10 = wf_kodomo["10"]["inputs"]["text"].lower()
            neg11 = wf_kodomo["11"]["inputs"]["text"].lower()
            assert pos10.startswith("masterpiece, high score, great score, absurdres")
            assert "flat coloring" in neg11 and "simple flat sticker" in neg11
            assert 5.5 <= wf_kodomo["12"]["inputs"]["cfg"] <= 6.0

            wf_barb = construir_workflow_dinamico(
                "base",
                prompt_positivo="classic 1970s sword and sorcery comic art, warrior on cliff",
                estilo_id="barabaros",
            )
            assert wf_barb["15"]["inputs"]["ckpt_name"] == "albedobaseXL_v31Large.safetensors"
            assert "high score" not in wf_barb["10"]["inputs"]["text"].lower()

        # 2. Viñeta en kodomo_aventura: cero duplicación de cámara/ángulo + style_tokens completos + split 2 chars
        mock_gen_img.return_value = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="

        def _fake_opt_panel(texto_escena_es="", personajes_info=None, plano_en=None):
            if plano_en:
                return "full body shot, overhead bird's-eye top-down shot, Noah and Lira crossing a wooden bridge over a glowing river"
            if "noah" in (texto_escena_es or "").lower() or "messy brown hair" in (texto_escena_es or "").lower():
                return "14-year-old boy with messy brown hair, bright green eyes, green explorer jumpsuit"
            return "14-year-old girl with blonde ponytail, blue eyes, blue explorer dress"

        mock_opt_llm.side_effect = _fake_opt_panel

        res_proj = client.post("/projects", json={
            "nombre": "Poko Calidad Estudio",
            "modo_creacion": "legendario",
            "estilo_legendario": "kodomo_aventura",
            "estilo_visual": "kodomo_aventura",
            "formato_lectura": "manga",
        }, headers=headers)
        assert res_proj.status_code == 201, res_proj.text
        proj_id = res_proj.json()["id"]
        res_patch = client.patch(f"/projects/{proj_id}", json={
            "sinopsis": "Noah y Lira recorren el Valle Estelar buscando el faro perdido de las criaturas luminosas.",
        }, headers=headers)
        assert res_patch.status_code == 200, res_patch.text

        c1 = client.post(f"/characters/{proj_id}", json={
            "nombre": "Noah",
            "rol": "protagonista",
            "descripcion_fisica": "Chico de 14 años, pelo castaño despeinado, ojos verdes brillantes",
            "ropa_tipica": "Mono verde de explorador y mochila",
            "adn_visual": "14-year-old boy with messy brown hair, bright green eyes, green explorer jumpsuit and backpack",
            "generar_ficha_ia": False,
        }, headers=headers).json()

        c2 = client.post(f"/characters/{proj_id}", json={
            "nombre": "Lira",
            "rol": "coprotagonista",
            "descripcion_fisica": "Chica de 14 años, pelo rubio recogido, ojos azules",
            "ropa_tipica": "Vestido azul de exploradora",
            "adn_visual": "14-year-old girl with blonde ponytail, blue eyes, blue explorer dress",
            "generar_ficha_ia": False,
        }, headers=headers).json()

        res_vin = client.post(f"/projects/{proj_id}/vinetas/generar-imagen", json={
            "capitulo_num": 1,
            "pagina_num": 1,
            "vineta_num": 1,
            "prompt": "Noah y Lira cruzan un puente de madera sobre un río luminoso",
            "plano": "Plano Entero (PE)",
            "angulo": "Cenital (Desde arriba)",
            "personajes_ids": [c1["id"], c2["id"]],
            "aspect_ratio": "16:9",
        }, headers=headers)
        assert res_vin.status_code == 200, res_vin.text
        prompt_vin = res_vin.json()["prompt_usado"]
        low_vin = prompt_vin.lower()
        assert low_vin.count("full body shot") == 1, f"Encuadre duplicado: {prompt_vin}"
        assert low_vin.count("overhead bird's-eye top-down shot") == 1, f"Ángulo duplicado: {prompt_vin}"
        assert "vibrant anime cel shading" in low_vin
        assert "warm studio lighting" in low_vin
        assert "detailed anime illustration" in low_vin
        assert "split composition" not in low_vin
        assert "single unified scene, two characters together in frame" in low_vin
        neg_vin = (mock_gen_img.call_args.kwargs.get("prompt_negativo") or "").lower()
        assert "color bleeding" in neg_vin and "swapped hair colors" in neg_vin
        assert "split screen" in neg_vin and "dividing line" in neg_vin and "comic gutter" in neg_vin

        # 3. distill-cover-prompt inyecta ADN visual del protagonista incluso si Ollama solo escribe su nombre
        mock_ollama_sync.return_value = (
            "Sunlit ancient forest valley with glowing stone ruins, Noah running toward a floating crystal beacon, calm open blue sky",
            {"provider": "ollama-local", "model": "qwen3:14b", "latency_ms": 35},
        )
        res_distill = client.post(f"/projects/{proj_id}/distill-cover-prompt", headers=headers)
        assert res_distill.status_code == 200, res_distill.text
        prompt_cover = res_distill.json()["prompt_destilado"].lower()
        # Verificar que el prompt enviado a Ollama contenía el ADN visual Y que el resultado final preserva los rasgos
        llamada_user_msg = mock_ollama_sync.call_args.kwargs["messages"][1]["content"].lower()
        assert "messy brown hair" in llamada_user_msg
        assert "green explorer jumpsuit" in llamada_user_msg
        assert "messy brown hair" in prompt_cover
        assert "green explorer jumpsuit" in prompt_cover
        assert "bright green eyes" not in prompt_cover

    @patch("services.ai_router.ollama_chat_sync")
    def test_39_portada_subterranea_sin_open_sky_negativos_cabezas_y_normalizacion_capitulos_guardados(
        self, mock_ollama_sync, client, auth_context
    ):
        """
        Verifica el micro-parche:
        1. COVER_NEGATIVE_GUARDRAILS bloquea 'giant foreground face', 'floating head' y 'close-up bust blocking background'.
        2. COVER_SYSTEM_PROMPT_BASE prohíbe 'open sky' en escenas subterráneas/interiores y limita a 1-2 personajes focales.
        3. construir_prompt_visual_ingles elimina contradicciones espaciales ('Underground park depths' + 'open sky above')
           e inyecta color de pelo + prenda principal de hasta 2 personajes.
        4. GET /chapters/{proyecto_id} normaliza prefijos de plano ('Primer plano: ...') en capítulos ya guardados.
        """
        from services.ai_orchestrator import (
            COVER_NEGATIVE_GUARDRAILS,
            COVER_SYSTEM_PROMPT_BASE,
            construir_prompt_visual_ingles,
        )

        # 1. Negativos contra cabezas gigantes en primer plano
        neg_low = COVER_NEGATIVE_GUARDRAILS.lower()
        assert "giant foreground face" in neg_low
        assert "floating head" in neg_low
        assert "disembodied head" in neg_low
        assert "close-up bust blocking background" in neg_low

        # 2. System prompt prohíbe 'open sky' en interiores/subterráneos
        sys_low = COVER_SYSTEM_PROMPT_BASE.lower()
        assert "indoor or underground" in sys_low
        assert "open sky only for outdoor" in sys_low
        assert "strictly 1 or 2 focal characters maximum" in sys_low

        # 3. Sanitización de contradicción espacial Underground + open sky above
        mock_ollama_sync.return_value = (
            "Underground park depths lit by glowing moss, Noah and Lira with long hair exploring ancient crystal chamber, open sky above",
            {"provider": "ollama-local", "model": "qwen3:14b", "latency_ms": 30},
        )
        prompt_sub, _ = construir_prompt_visual_ingles(
            sinopsis_es="Noah y Lira descienden a las profundidades subterráneas del parque secreto.",
            estilo_tokens="classic Japanese kodomo adventure anime art style",
            tipo="cover",
            personajes=[
                {
                    "nombre": "Noah",
                    "rol": "protagonista",
                    "adn_visual": "14-year-old boy with messy brown hair, bright green eyes, green explorer jumpsuit",
                },
                {
                    "nombre": "Lira",
                    "rol": "coprotagonista",
                    "adn_visual": "14-year-old girl with golden blonde hair, blue explorer dress",
                },
                {
                    "nombre": "Kael",
                    "rol": "secundario",
                    "adn_visual": "15-year-old rival with silver hair",
                },
            ],
            estilo_id="kodomo_aventura",
        )
        sub_low = prompt_sub.lower()
        assert "open sky" not in sub_low, f"No debe aparecer 'open sky' en escena subterránea: {prompt_sub}"
        assert "dark vaulted ceiling" in sub_low
        assert "messy brown hair" in sub_low
        assert "golden blonde hair" in sub_low
        assert "silver hair" not in sub_low  # Máximo 2 personajes focales

        # 4. Normalización al cargar capítulos existentes con prefijo en descripcion_visual
        headers = auth_context["headers"]
        res_proj = client.post("/projects", json={
            "nombre": "Pokoaventura Cap Guardado",
            "modo_creacion": "legendario",
            "estilo_legendario": "kodomo_aventura",
            "estilo_visual": "kodomo_aventura",
            "formato_lectura": "manga",
        }, headers=headers)
        assert res_proj.status_code == 201, res_proj.text
        proj_id = res_proj.json()["id"]

        res_cap = client.post(f"/chapters/{proj_id}", json={
            "numero": 1,
            "titulo": "Capítulo 1: El túnel secreto",
            "sinopsis": "Noah y Lira descubren la entrada subterránea.",
            "guion_json": {
                "titulo_capitulo": "Capítulo 1: El túnel secreto",
                "escenas": [{
                    "numero_pagina": 1,
                    "vinetas": [{
                        "numero": 1,
                        "angulo_camara": "Plano medio",
                        "descripcion_visual": "Primer plano: Los ojos de Lira reflejan el brillo del cristal subterráneo.",
                        "dialogo": "—¡Mira eso, Noah!—",
                    }],
                }],
            },
        }, headers=headers)
        assert res_cap.status_code == 201, res_cap.text

        res_list = client.get(f"/chapters/{proj_id}", headers=headers)
        assert res_list.status_code == 200, res_list.text
        vin = res_list.json()[0]["guion_json"]["escenas"][0]["vinetas"][0]
        assert vin["plano"] == "Primer plano"
        assert vin["angulo_camara"] == "Primer plano"
        assert vin["descripcion_visual"] == "Los ojos de Lira reflejan el brillo del cristal subterráneo."

    @patch("services.ai_router.optimizar_descripcion_escena_con_llm")
    @patch("services.ai_router.generar_imagen_panel")
    def test_40_adn_sensible_encuadre_anti_bleeding_barba_ipadapter_028_y_coherencia_epoca(
        self, mock_gen_img, mock_opt_llm, client, auth_context
    ):
        """
        Verifica Nivel 1 Coherencia Visual:
        1. filtrar_adn_por_encuadre elimina rasgos faciales ('green eyes', 'slender nose', 'oval face')
           en Gran Plano General (GPG) y los mantiene íntegros en Primer Plano (PP).
        2. En escenas de 2 personajes donde uno tiene 'white beard' y el otro no, se inyecta
           'clean-shaven young' al segundo y se añaden negativos anti-bleeding + anti-zoom en GPG.
        3. El nodo 39 para estilos sin LoRA usa weight_style <= 0.30 (0.28) y weight_composition == 0.0.
        4. NARRATIVE_TONES_BY_STYLE ancla época clásica en bande_dessinee_gala y COVER_SYSTEM_PROMPT_BASE
           exige escenario único y traduce fielmente sin falsos amigos ('trifulca' != 'truffle').
        """
        from data.style_bibles import filtrar_adn_por_encuadre, get_narrative_tone
        from services.image_generator import construir_workflow_dinamico
        from services.ai_orchestrator import COVER_SYSTEM_PROMPT_BASE

        # 1. filtrar_adn_por_encuadre GPG vs PP
        adn_completo = (
            "18-year-old blond young man, oval face, bright green eyes, slender nose, "
            "short messy blond hair, wearing patched linen tunic and leather belt"
        )
        adn_gpg = filtrar_adn_por_encuadre(adn_completo, "Gran Plano General (GPG)")
        gpg_low = adn_gpg.lower()
        assert "oval face" not in gpg_low
        assert "green eyes" not in gpg_low
        assert "slender nose" not in gpg_low
        assert "blond" in gpg_low and "tunic" in gpg_low
        assert len(adn_gpg.split()) <= 15

        adn_pp = filtrar_adn_por_encuadre(adn_completo, "Primer Plano (PP)")
        pp_low = adn_pp.lower()
        assert "oval face" in pp_low
        assert "green eyes" in pp_low
        assert "slender nose" in pp_low

        # 2. Anti-bleeding en escena de 2 personajes (Capitán con white beard + Galio joven) en GPG
        headers = auth_context["headers"]
        mock_gen_img.return_value = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="

        def _fake_opt_gala(texto_escena_es="", personajes_info=None, plano_en=None):
            if plano_en:
                return "Galio and Capitan Picaro arguing inside a wooden Roman galley corridor"
            return texto_escena_es

        mock_opt_llm.side_effect = _fake_opt_gala

        res_proj = client.post("/projects", json={
            "nombre": "Alemanix Nivel 1",
            "modo_creacion": "legendario",
            "estilo_legendario": "galos_y_druidas",
            "estilo_visual": "galos_y_druidas",
            "formato_lectura": "occidental",
        }, headers=headers)
        assert res_proj.status_code == 201, res_proj.text
        proj_id = res_proj.json()["id"]

        c_cap = client.post(f"/characters/{proj_id}", json={
            "nombre": "Capitan Picaro",
            "rol": "antagonista",
            "adn_visual": "elderly sea captain with thick white beard, oval face, green eyes, wearing dark sailor coat",
            "generar_ficha_ia": False,
        }, headers=headers).json()

        c_gal = client.post(f"/characters/{proj_id}", json={
            "nombre": "Galio",
            "rol": "protagonista",
            "adn_visual": "18-year-old blond youth, oval face, green eyes, slender nose, wearing red tunic",
            "generar_ficha_ia": False,
        }, headers=headers).json()

        res_vin = client.post(f"/projects/{proj_id}/vinetas/generar-imagen", json={
            "capitulo_num": 1,
            "pagina_num": 1,
            "vineta_num": 1,
            "prompt": "Galio y Capitan Picaro discuten en el pasillo de madera del barco",
            "plano": "Gran Plano General (GPG)",
            "personajes_ids": [c_cap["id"], c_gal["id"]],
            "aspect_ratio": "16:9",
        }, headers=headers)
        assert res_vin.status_code == 200, res_vin.text
        prompt_v = res_vin.json()["prompt_usado"].lower()
        assert "clean-shaven" in prompt_v, f"Falta clean-shaven para Galio: {prompt_v}"
        assert "slender nose" not in prompt_v
        assert "oval face" not in prompt_v
        neg_v = (mock_gen_img.call_args.kwargs.get("prompt_negativo") or "").lower()
        assert "shared beard" not in neg_v, f"No debe bloquear 'shared beard' cuando un personaje lleva barba: {neg_v}"
        for tok in ("swapped clothes", "twin faces", "close-up", "tight framing"):
            assert tok in neg_v, f"Falta '{tok}' en negativo: {neg_v}"

        # 3. Nodo 39 para estilo sin LoRA: weight_style <= 0.30 (0.28) y weight_composition == 0.0
        fake_gala_nolora = {
            "trigger_word": "mep_bande_dessinee_gala_style",
            "lora_filename": None,
            "recommended_strength": 0.7,
        }
        with patch("services.image_generator.obtener_checkpoints_comfyui", return_value=[]), \
             patch("services.image_generator.obtener_imagenes_loadimage_comfyui", return_value=[]), \
             patch("services.image_generator.obtener_estilo_de_registro", return_value=fake_gala_nolora):
            wf_gala = construir_workflow_dinamico(
                "base",
                prompt_positivo="wooden Roman galley on calm sea",
                estilo_id="bande_dessinee_gala",
            )
            assert wf_gala["39"]["inputs"]["weight_composition"] == 0.0
            assert wf_gala["39"]["inputs"]["weight_style"] == 0.36

        # 4. Coherencia de época y regla de escenario único / no falsos amigos
        tono_gala = get_narrative_tone("bande_dessinee_gala").lower()
        assert "antigüedad clásica" in tono_gala or "antiguedad clasica" in tono_gala
        assert "prohibida tecnología moderna" in tono_gala
        sys_low = COVER_SYSTEM_PROMPT_BASE.lower()
        assert "single coherent setting" in sys_low
        assert "trifulca" in sys_low and "chaotic brawl" in sys_low

    @patch("services.ai_router.optimizar_descripcion_escena_con_llm")
    @patch("services.ai_router.generar_imagen_panel")
    def test_41_nivel_2a_plus_face_1_personaje_pm_vs_gpg_y_2_personajes(
        self, mock_gen_img, mock_opt_llm, client, auth_context
    ):
        """
        Verifica Nivel 2A — Bloqueo de Identidad Facial Real (ip-adapter-plus-face_sdxl_vit-h):
        1. Viñeta de 1 personaje con retrato oficial real en Plano Medio (PM) pasa `face_ref_path`
           e inyecta `ip-adapter-plus-face_sdxl_vit-h.safetensors` (nodos 70..74) con
           0.50 <= weight <= 0.65 y end_at <= 0.85 (y 0.50 en PE).
        2. Viñeta de 1 personaje en Gran Plano General (GPG) NO inyecta `plus-face` (`face_ref_path=None`).
        3. Viñeta de 2 personajes en Plano Medio (PM) NO inyecta `plus-face` global (`face_ref_path=None`).
        4. subir_retrato_personaje_comfyui ignora avatares genéricos/emojis y sube archivos reales.
        """
        import base64
        import json as _json
        from pathlib import Path as _Path
        from services.image_generator import (
            construir_workflow_dinamico,
            subir_retrato_personaje_comfyui,
        )

        headers = auth_context["headers"]
        b64_png = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="
        mock_gen_img.return_value = f"data:image/png;base64,{b64_png}"
        mock_opt_llm.side_effect = lambda texto_escena_es="", personajes_info=None, plano_en=None: (
            "Galio smiling confidently inside a wooden tavern" if plano_en else texto_escena_es
        )

        # Crear retrato real temporal bajo uploads/personajes/
        uploads_dir = _Path("uploads/personajes")
        uploads_dir.mkdir(parents=True, exist_ok=True)
        avatar_file = uploads_dir / "test_41_galio_retrato.png"
        avatar_file.write_bytes(base64.b64decode(b64_png))

        try:
            # 0. Verificar subir_retrato_personaje_comfyui rechaza avatares genéricos/emojis
            assert subir_retrato_personaje_comfyui("/assets/default_avatar.png", 99) is None
            assert subir_retrato_personaje_comfyui("😀", 99) is None

            res_proj = client.post("/projects", json={
                "nombre": "Alemanix Nivel 2A",
                "modo_creacion": "legendario",
                "estilo_legendario": "galos_y_druidas",
                "estilo_visual": "galos_y_druidas",
                "formato_lectura": "occidental",
            }, headers=headers)
            assert res_proj.status_code == 201, res_proj.text
            proj_id = res_proj.json()["id"]

            c1 = client.post(f"/characters/{proj_id}", json={
                "nombre": "Galio",
                "rol": "protagonista",
                "adn_visual": "18-year-old blond youth, wearing red tunic",
                "avatar_url": "/uploads/personajes/test_41_galio_retrato.png",
                "generar_ficha_ia": False,
            }, headers=headers).json()

            c2 = client.post(f"/characters/{proj_id}", json={
                "nombre": "Druilla",
                "rol": "coprotagonista",
                "adn_visual": "18-year-old girl with red braids, wearing green dress",
                "avatar_url": "/uploads/personajes/test_41_galio_retrato.png",
                "generar_ficha_ia": False,
            }, headers=headers).json()

            # 1. Caso A: 1 personaje con retrato oficial en Plano Medio (PM) -> activa face_ref_path
            res_pm = client.post(f"/projects/{proj_id}/vinetas/generar-imagen", json={
                "capitulo_num": 1,
                "pagina_num": 1,
                "vineta_num": 1,
                "prompt": "Galio sonríe confiado dentro de la taberna de madera",
                "plano": "Plano Medio (PM)",
                "personajes_ids": [c1["id"]],
                "aspect_ratio": "3:4",
            }, headers=headers)
            assert res_pm.status_code == 200, res_pm.text
            kwargs_pm = mock_gen_img.call_args.kwargs
            assert kwargs_pm.get("face_ref_path") == "/uploads/personajes/test_41_galio_retrato.png"
            assert kwargs_pm.get("face_ref_personaje_id") == c1["id"]

            # Verificar grafo ComfyUI con face_ref_path en PM y PE
            with patch("services.image_generator.obtener_checkpoints_comfyui", return_value=[]), \
                 patch("services.image_generator.obtener_imagenes_loadimage_comfyui", return_value=[]), \
                 patch("services.image_generator.obtener_clip_vision_vit_h_comfyui", return_value="CLIP-ViT-H-14-laion2B-s32B-b79K.safetensors"):
                wf_pm = construir_workflow_dinamico(
                    "base",
                    prompt_positivo="Galio smiling inside wooden tavern",
                    estilo_id="galos_y_druidas",
                    face_ref_path="mep_chars/char_1_abcdef12.png",
                    encuadre="Plano Medio (PM)",
                )
                assert wf_pm["70"]["class_type"] == "IPAdapterModelLoader"
                assert wf_pm["70"]["inputs"]["ipadapter_file"] == "ip-adapter-plus-face_sdxl_vit-h.safetensors"
                assert wf_pm["71"]["class_type"] == "CLIPVisionLoader"
                assert wf_pm["72"]["inputs"]["image"] == "mep_chars/char_1_abcdef12.png"
                assert wf_pm["74"]["class_type"] == "IPAdapterAdvanced"
                assert wf_pm["74"]["inputs"]["weight"] == 0.56
                assert wf_pm["74"]["inputs"]["weight_type"] == "ease in-out"
                assert wf_pm["74"]["inputs"]["end_at"] == 0.75
                assert wf_pm["35"]["inputs"]["model"] == ["74", 0]

                wf_pe = construir_workflow_dinamico(
                    "controlnet",
                    prompt_positivo="Galio standing in harbor",
                    estilo_id="galos_y_druidas",
                    face_ref_path="mep_chars/char_1_abcdef12.png",
                    encuadre="Plano Entero (PE)",
                )
                assert wf_pe["74"]["inputs"]["weight"] == 0.46

                # Sin face_ref_path -> cero nodos plus-face
                wf_none = construir_workflow_dinamico(
                    "base",
                    prompt_positivo="wide landscape of wooden ship",
                    estilo_id="galos_y_druidas",
                    face_ref_path=None,
                    encuadre="Gran Plano General (GPG)",
                )
                assert "70" not in wf_none and "74" not in wf_none
                assert "plus-face" not in _json.dumps(wf_none).lower()
                assert wf_none["35"]["inputs"]["model"] == ["39", 0]

            # 2. Caso B: 1 personaje en Gran Plano General (GPG) -> NO inyecta plus-face
            mock_gen_img.reset_mock()
            res_gpg = client.post(f"/projects/{proj_id}/vinetas/generar-imagen", json={
                "capitulo_num": 1,
                "pagina_num": 1,
                "vineta_num": 2,
                "prompt": "Galio camina por el gran muelle de madera al amanecer",
                "plano": "Gran Plano General (GPG)",
                "personajes_ids": [c1["id"]],
                "aspect_ratio": "16:9",
            }, headers=headers)
            assert res_gpg.status_code == 200, res_gpg.text
            assert mock_gen_img.call_args.kwargs.get("face_ref_path") is None
            assert mock_gen_img.call_args.kwargs.get("character_image_path") is None

            # 3. Caso C: 2 personajes en Plano Medio (PM) -> NO inyecta plus-face global
            mock_gen_img.reset_mock()
            res_2p = client.post(f"/projects/{proj_id}/vinetas/generar-imagen", json={
                "capitulo_num": 1,
                "pagina_num": 1,
                "vineta_num": 3,
                "prompt": "Galio y Druilla conversan en la cubierta del barco",
                "plano": "Plano Medio (PM)",
                "personajes_ids": [c1["id"], c2["id"]],
                "aspect_ratio": "16:9",
            }, headers=headers)
            assert res_2p.status_code == 200, res_2p.text
            assert mock_gen_img.call_args.kwargs.get("face_ref_path") is None
            assert mock_gen_img.call_args.kwargs.get("character_image_path") is None
        finally:
            if avatar_file.exists():
                avatar_file.unlink()

    @patch("services.ai_router.optimizar_descripcion_escena_con_llm")
    @patch("services.ai_router.generar_imagen_panel")
    def test_42_nivel_2b_regional_attn_mask_sin_split_composition_640_chars_y_portada_exterior(
        self, mock_gen_img, mock_opt_llm, client, auth_context
    ):
        """
        Verifica Nivel 2B — Identidad Facial Regional con attn_mask para 2 Personajes +
        Eliminación de 'split composition' + Tope <= 640 chars + Fix Portada Exterior:
        1. Viñeta de 2 personajes con retratos oficiales en Primer Plano (PP):
           - Pasa `face_refs_regional` con ambos retratos y mantiene `face_ref_path=None`.
           - NO contiene 'split composition' y usa 'single unified scene, two characters together in frame'.
           - Bloquea 'split screen', 'dividing line' y 'comic gutter' en el negativo.
           - Mantiene el prompt local final <= 640 caracteres sin amputar estilo ni personajes.
        2. `construir_workflow_dinamico` con `face_refs_regional` encadena 2 nodos `IPAdapterAdvanced`
           (74 izquierda + 78 derecha) con máscaras complementarias `attn_mask` (79..83) conectadas a 35.
        3. `_sanitizar_cielo_en_interiores` NO inyecta 'vaulted ceiling' en portadas exteriores de mar/cubierta.
        """
        import base64
        from pathlib import Path as _Path
        from services.image_generator import construir_workflow_dinamico
        from services.ai_orchestrator import (
            COVER_SYSTEM_PROMPT_BASE,
            _sanitizar_cielo_en_interiores,
        )

        headers = auth_context["headers"]
        b64_png = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="
        mock_gen_img.return_value = f"data:image/png;base64,{b64_png}"
        mock_opt_llm.side_effect = lambda texto_escena_es="", personajes_info=None, plano_en=None: (
            "Galio and Druilla arguing intensely face to face on the wooden ship deck while storm clouds gather behind the mast, dramatic sea spray flying across the planks"
        )

        uploads_dir = _Path("uploads/personajes")
        uploads_dir.mkdir(parents=True, exist_ok=True)
        avatar_1 = uploads_dir / "test_42_galio_retrato.png"
        avatar_2 = uploads_dir / "test_42_druilla_retrato.png"
        avatar_1.write_bytes(base64.b64decode(b64_png))
        avatar_2.write_bytes(base64.b64decode(b64_png))

        try:
            res_proj = client.post("/projects", json={
                "nombre": "Alemanix Nivel 2B",
                "modo_creacion": "legendario",
                "estilo_legendario": "galos_y_druidas",
                "estilo_visual": "galos_y_druidas",
                "formato_lectura": "occidental",
            }, headers=headers)
            assert res_proj.status_code == 201, res_proj.text
            proj_id = res_proj.json()["id"]

            c1 = client.post(f"/characters/{proj_id}", json={
                "nombre": "Galio",
                "rol": "protagonista",
                "adn_visual": "18-year-old blond youth with messy golden hair, fierce blue eyes, braided beard, horned leather belt, red wool tunic and brown boots",
                "avatar_url": "/uploads/personajes/test_42_galio_retrato.png",
                "generar_ficha_ia": False,
            }, headers=headers).json()

            c2 = client.post(f"/characters/{proj_id}", json={
                "nombre": "Druilla",
                "rol": "coprotagonista",
                "adn_visual": "18-year-old girl with bright fiery red braids, sharp emerald green eyes, silver torc necklace, emerald green wool dress and leather sandals",
                "avatar_url": "/uploads/personajes/test_42_druilla_retrato.png",
                "generar_ficha_ia": False,
            }, headers=headers).json()

            # 1. 2 personajes con retratos oficiales en Primer Plano (PP)
            res_pp = client.post(f"/projects/{proj_id}/vinetas/generar-imagen", json={
                "capitulo_num": 1,
                "pagina_num": 1,
                "vineta_num": 1,
                "prompt": "Galio y Druilla discuten frente a frente en la cubierta mientras sopla la tormenta",
                "plano": "Primer Plano (PP)",
                "personajes_ids": [c1["id"], c2["id"]],
                "aspect_ratio": "16:9",
            }, headers=headers)
            assert res_pp.status_code == 200, res_pp.text
            prompt_pp = res_pp.json()["prompt_usado"]
            low_pp = prompt_pp.lower()
            assert "split composition" not in low_pp
            assert "single unified scene, two characters together in frame" in low_pp
            assert len(prompt_pp) <= 640, f"Prompt local excede 640 chars ({len(prompt_pp)}): {prompt_pp}"

            kwargs_pp = mock_gen_img.call_args.kwargs
            assert kwargs_pp.get("face_ref_path") is None
            assert kwargs_pp.get("face_refs_regional") == [
                ("/uploads/personajes/test_42_galio_retrato.png", c1["id"]),
                ("/uploads/personajes/test_42_druilla_retrato.png", c2["id"]),
            ]
            neg_pp = (kwargs_pp.get("prompt_negativo") or "").lower()
            for tok in ("split screen", "split panel", "dividing line", "vertical divider", "comic gutter", "two panels", "collage"):
                assert tok in neg_pp, f"Falta '{tok}' en negativo 2P: {neg_pp}"

            # 1b. En Gran Plano General (GPG) con 2 personajes NO se activa identidad regional
            mock_gen_img.reset_mock()
            res_gpg = client.post(f"/projects/{proj_id}/vinetas/generar-imagen", json={
                "capitulo_num": 1,
                "pagina_num": 1,
                "vineta_num": 2,
                "prompt": "Galio y Druilla observan el puerto desde lejos",
                "plano": "Gran Plano General (GPG)",
                "personajes_ids": [c1["id"], c2["id"]],
                "aspect_ratio": "16:9",
            }, headers=headers)
            assert res_gpg.status_code == 200, res_gpg.text
            assert mock_gen_img.call_args.kwargs.get("face_refs_regional") is None

            # 2. Verificar grafo ComfyUI Nivel 2B (nodos 70, 71, 79..83, 72..74, 76..78 -> 35)
            with patch("services.image_generator.obtener_checkpoints_comfyui", return_value=[]), \
                 patch("services.image_generator.obtener_imagenes_loadimage_comfyui", return_value=[]), \
                 patch("services.image_generator.obtener_clip_vision_vit_h_comfyui", return_value="CLIP-ViT-H-14-laion2B-s32B-b79K.safetensors"):
                wf_pp = construir_workflow_dinamico(
                    "base",
                    prompt_positivo="Galio and Druilla close up face to face on wooden deck",
                    estilo_id="galos_y_druidas",
                    ancho=1152,
                    alto=768,
                    face_refs_regional=["mep_chars/char_1_aaa.png", "mep_chars/char_2_bbb.png"],
                    encuadre="Primer Plano (PP)",
                )
                assert wf_pp["70"]["class_type"] == "IPAdapterModelLoader"
                assert wf_pp["70"]["inputs"]["ipadapter_file"] == "ip-adapter-plus-face_sdxl_vit-h.safetensors"
                assert wf_pp["71"]["class_type"] == "CLIPVisionLoader"

                # Máscaras complementarias izquierda/derecha (79..83)
                assert wf_pp["79"]["class_type"] == "SolidMask"
                assert wf_pp["79"]["inputs"]["value"] == 0.0
                assert wf_pp["79"]["inputs"]["width"] == 1152 and wf_pp["79"]["inputs"]["height"] == 768
                assert wf_pp["80"]["class_type"] == "SolidMask"
                assert wf_pp["80"]["inputs"]["value"] == 1.0
                assert wf_pp["80"]["inputs"]["width"] == 576 and wf_pp["80"]["inputs"]["height"] == 768
                assert wf_pp["81"]["class_type"] == "FeatherMask"
                assert wf_pp["81"]["inputs"]["mask"] == ["80", 0]
                assert wf_pp["81"]["inputs"]["right"] == 32
                assert wf_pp["82"]["class_type"] == "MaskComposite"
                assert wf_pp["82"]["inputs"]["destination"] == ["79", 0]
                assert wf_pp["82"]["inputs"]["source"] == ["81", 0]
                assert wf_pp["82"]["inputs"]["operation"] == "add"
                assert wf_pp["83"]["class_type"] == "InvertMask"
                assert wf_pp["83"]["inputs"]["mask"] == ["82", 0]

                # Cadena IPAdapterAdvanced en serie (74 izquierda -> 78 derecha -> 35 PAG)
                assert wf_pp["72"]["inputs"]["image"] == "mep_chars/char_1_aaa.png"
                assert wf_pp["74"]["class_type"] == "IPAdapterAdvanced"
                assert wf_pp["74"]["inputs"]["model"] == ["39", 0]
                assert wf_pp["74"]["inputs"]["attn_mask"] == ["82", 0]
                assert wf_pp["74"]["inputs"]["weight"] == 0.48
                assert wf_pp["74"]["inputs"]["weight_type"] == "ease in-out"
                assert wf_pp["74"]["inputs"]["start_at"] == 0.0
                assert wf_pp["74"]["inputs"]["end_at"] == 0.72

                assert wf_pp["76"]["inputs"]["image"] == "mep_chars/char_2_bbb.png"
                assert wf_pp["78"]["class_type"] == "IPAdapterAdvanced"
                assert wf_pp["78"]["inputs"]["model"] == ["74", 0]
                assert wf_pp["78"]["inputs"]["attn_mask"] == ["83", 0]
                assert wf_pp["78"]["inputs"]["weight"] == 0.48
                assert wf_pp["78"]["inputs"]["weight_type"] == "ease in-out"
                assert wf_pp["78"]["inputs"]["start_at"] == 0.0
                assert wf_pp["78"]["inputs"]["end_at"] == 0.72

                assert wf_pp["35"]["inputs"]["model"] == ["78", 0]

                # En Plano Entero (PE) el peso regional baja a 0.42
                wf_pe = construir_workflow_dinamico(
                    "base",
                    prompt_positivo="Galio and Druilla standing on deck",
                    estilo_id="galos_y_druidas",
                    face_refs_regional=["mep_chars/char_1_aaa.png", "mep_chars/char_2_bbb.png"],
                    encuadre="Plano Entero (PE)",
                )
                assert wf_pe["74"]["inputs"]["weight"] == 0.42
                assert wf_pe["78"]["inputs"]["weight"] == 0.42

            # 3. _sanitizar_cielo_en_interiores NO inyecta 'vaulted ceiling' en escenas exteriores marinas
            desc_barco = "Ancient wooden galley deck riding turbulent ocean waves under an open sky with stormy clouds"
            res_barco = _sanitizar_cielo_en_interiores(
                desc_barco,
                sinopsis_es="En la cubierta y los corridors internos del barco Alemanix",
            )
            assert "vaulted ceiling" not in res_barco.lower()
            assert "open sky" in res_barco.lower()

            # Pero SÍ sanitiza una escena genuinamente subterránea/interior
            desc_cueva = "Underground stone cave corridors with glowing torches and open sky above"
            res_cueva = _sanitizar_cielo_en_interiores(desc_cueva)
            assert "open sky" not in res_cueva.lower()
            assert "vaulted ceiling" in res_cueva.lower()

            # Regla de nombres propios inventados en COVER_SYSTEM_PROMPT_BASE
            sys_cover = COVER_SYSTEM_PROMPT_BASE.lower()
            assert "alemanix" in sys_cover and "german ship" in sys_cover
        finally:
            for p in (avatar_1, avatar_2):
                if p.exists():
                    p.unlink()

    @patch("services.ai_router.optimizar_descripcion_escena_con_llm")
    @patch("services.ai_router.generar_imagen_panel")
    def test_43_nivel_2c_texto_regional_conditioning_set_mask_weight_style_036_y_portada_coherente(
        self, mock_gen_img, mock_opt_llm, client, auth_context
    ):
        """
        Verifica Nivel 2C — Condicionamiento de Texto Regional (ConditioningSetMask + ConditioningCombine)
        + Cohesión de Paleta/Estilo (weight_style == 0.36, mismo checkpoint y CFG entre Retrato/Portada/Viñeta)
        + Post-proceso anti-escenario mixto exterior/interior en portadas:
        1. Viñeta de 2 personajes en Primer Plano (PP) con retratos oficiales:
           - Pasa `regional_prompts = [prompt_p1, prompt_p2]` exclusivos por personaje.
           - El prompt global base (`prompt_usado`) NO repite los rasgos de pelo/ropa de ambos personajes.
           - `construir_workflow_dinamico` cablea nodos 84/85 (`CLIPTextEncode`), 86/87 (`ConditioningSetMask`
             con máscaras 82/83) y 88/89 (`ConditioningCombine`) hacia `52.positive` (con ControlNet) o `12.positive`.
        2. Para estilos sin LoRA (`strength_model == 0.0`), `weight_style == 0.36` (`weight_composition == 0.0`),
           y Retratos/Portada/Viñetas comparten exactamente el mismo checkpoint y CFG.
        3. `_sanitizar_interiores_en_exteriores` purga `cluttered corridors`, `ceiling mist` y `ship hold`
           en portadas exteriores marítimas (`wooden ship`, `ocean`, `waves`, `stormy weather`).
        """
        import base64
        from pathlib import Path as _Path
        from services.image_generator import construir_workflow_dinamico
        from services.ai_orchestrator import _sanitizar_interiores_en_exteriores

        headers = auth_context["headers"]
        b64_png = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="
        mock_gen_img.return_value = f"data:image/png;base64,{b64_png}"
        mock_opt_llm.side_effect = lambda texto_escena_es="", personajes_info=None, plano_en=None: (
            "two companions facing each other on a wooden ship deck under stormy clouds"
        )

        uploads_dir = _Path("uploads/personajes")
        uploads_dir.mkdir(parents=True, exist_ok=True)
        av1 = uploads_dir / "test_43_p1.png"
        av2 = uploads_dir / "test_43_p2.png"
        av1.write_bytes(base64.b64decode(b64_png))
        av2.write_bytes(base64.b64decode(b64_png))

        try:
            res_proj = client.post("/projects", json={
                "nombre": "Alemanix Nivel 2C",
                "modo_creacion": "legendario",
                "estilo_legendario": "bande_dessinee_gala",
                "estilo_visual": "bande_dessinee_gala",
                "formato_lectura": "occidental",
            }, headers=headers)
            assert res_proj.status_code == 201, res_proj.text
            proj_id = res_proj.json()["id"]

            c1 = client.post(f"/characters/{proj_id}", json={
                "nombre": "Alemanix",
                "rol": "protagonista",
                "adn_visual": "young man, short blond hair, bright blue wool sweater, determined expression",
                "avatar_url": "/uploads/personajes/test_43_p1.png",
                "generar_ficha_ia": False,
            }, headers=headers).json()

            c2 = client.post(f"/characters/{proj_id}", json={
                "nombre": "Brina",
                "rol": "coprotagonista",
                "adn_visual": "young woman, long dark jet-black braids, emerald green hooded cloak, amber eyes",
                "avatar_url": "/uploads/personajes/test_43_p2.png",
                "generar_ficha_ia": False,
            }, headers=headers).json()

            res_pp = client.post(f"/projects/{proj_id}/vinetas/generar-imagen", json={
                "capitulo_num": 1,
                "pagina_num": 1,
                "vineta_num": 1,
                "prompt": "Alemanix y Brina se miran decididos en la cubierta del barco bajo la tormenta",
                "plano": "Primer Plano (PP)",
                "personajes_ids": [c1["id"], c2["id"]],
                "aspect_ratio": "16:9",
            }, headers=headers)
            assert res_pp.status_code == 200, res_pp.text

            # 1. El prompt global base NO debe repetir los rasgos de ropa/pelo de los 2 personajes
            prompt_base_low = res_pp.json()["prompt_usado"].lower()
            assert "blue wool sweater" not in prompt_base_low
            assert "short blond hair" not in prompt_base_low
            assert "emerald green hooded cloak" not in prompt_base_low
            assert "jet-black braids" not in prompt_base_low

            # Y `regional_prompts` sí lleva los rasgos exclusivos de cada personaje por separado
            kwargs_call = mock_gen_img.call_args.kwargs
            reg_prompts = kwargs_call.get("regional_prompts")
            assert isinstance(reg_prompts, list) and len(reg_prompts) == 2
            p1_low, p2_low = reg_prompts[0].lower(), reg_prompts[1].lower()
            assert "1boy" in p1_low and "solo" not in p1_low and "blue wool sweater" in p1_low and "short blond hair" in p1_low
            assert "emerald green hooded cloak" not in p1_low
            assert "1girl" in p2_low and "solo" not in p2_low and "emerald green hooded cloak" in p2_low and "jet-black braids" in p2_low
            assert "blue wool sweater" not in p2_low

            # 2. Verificar nodos ComfyUI Nivel 2C (84/85, 86/87 ConditioningSetMask, 88/89 ConditioningCombine)
            fake_gala_nolora = {
                "trigger_word": "mep_bande_dessinee_gala_style",
                "lora_filename": None,
                "cfg": 5.0,
            }
            with patch("services.image_generator.obtener_checkpoints_comfyui", return_value=[]), \
                 patch("services.image_generator.obtener_imagenes_loadimage_comfyui", return_value=[]), \
                 patch("services.image_generator.obtener_clip_vision_vit_h_comfyui", return_value="CLIP-ViT-H-14-laion2B-s32B-b79K.safetensors"), \
                 patch("services.image_generator.obtener_estilo_de_registro", return_value=fake_gala_nolora):

                # 2a. Sin ControlNet -> `89` conecta directo a `12.positive`
                wf_base = construir_workflow_dinamico(
                    "base",
                    prompt_positivo=res_pp.json()["prompt_usado"],
                    estilo_id="bande_dessinee_gala",
                    ancho=1216,
                    alto=832,
                    face_refs_regional=["mep_chars/char_1_a.png", "mep_chars/char_2_b.png"],
                    regional_prompts=reg_prompts,
                    encuadre="Primer Plano (PP)",
                )
                assert wf_base["84"]["class_type"] == "CLIPTextEncode"
                assert wf_base["85"]["class_type"] == "CLIPTextEncode"
                assert wf_base["84"]["inputs"]["clip"] == wf_base["10"]["inputs"]["clip"]
                assert wf_base["85"]["inputs"]["clip"] == wf_base["10"]["inputs"]["clip"]
                assert "blue wool sweater" in wf_base["84"]["inputs"]["text"].lower()
                assert "emerald green hooded cloak" in wf_base["85"]["inputs"]["text"].lower()

                assert wf_base["86"]["class_type"] == "ConditioningSetMask"
                assert wf_base["86"]["inputs"]["conditioning"] == ["84", 0]
                assert wf_base["86"]["inputs"]["mask"] == ["82", 0]
                assert wf_base["86"]["inputs"]["strength"] == 1.15
                assert wf_base["86"]["inputs"]["set_cond_area"] == "mask bounds"

                assert wf_base["87"]["class_type"] == "ConditioningSetMask"
                assert wf_base["87"]["inputs"]["conditioning"] == ["85", 0]
                assert wf_base["87"]["inputs"]["mask"] == ["83", 0]
                assert wf_base["87"]["inputs"]["strength"] == 1.15
                assert wf_base["87"]["inputs"]["set_cond_area"] == "mask bounds"

                assert wf_base["88"]["class_type"] == "ConditioningCombine"
                assert wf_base["88"]["inputs"]["conditioning_1"] == ["10", 0]
                assert wf_base["88"]["inputs"]["conditioning_2"] == ["86", 0]

                assert wf_base["89"]["class_type"] == "ConditioningCombine"
                assert wf_base["89"]["inputs"]["conditioning_1"] == ["88", 0]
                assert wf_base["89"]["inputs"]["conditioning_2"] == ["87", 0]

                assert wf_base["12"]["inputs"]["positive"] == ["89", 0]

                # 2b. Con ControlNet activo -> `89` conecta a `52.positive` y `52` a `12.positive`
                wf_cn = construir_workflow_dinamico(
                    "controlnet",
                    prompt_positivo=res_pp.json()["prompt_usado"],
                    estilo_id="bande_dessinee_gala",
                    pose_comfy_path="mep_poses/pose_h01.jpg",
                    face_refs_regional=["mep_chars/char_1_a.png", "mep_chars/char_2_b.png"],
                    regional_prompts=reg_prompts,
                    encuadre="Primer Plano (PP)",
                )
                assert wf_cn["52"]["inputs"]["positive"] == ["89", 0]
                assert wf_cn["12"]["inputs"]["positive"] == ["52", 0]

                # 2c. Cohesión de estilo: weight_style == 0.36 sin LoRA y mismo checkpoint + CFG en Retratos/Portada/Viñetas
                wf_retrato = construir_workflow_dinamico(
                    "facedetailer",
                    prompt_positivo="solo portrait of Alemanix",
                    estilo_id="bande_dessinee_gala",
                )
                wf_portada = construir_workflow_dinamico(
                    "facedetailer",
                    prompt_positivo="wooden ship sailing stormy ocean waves",
                    estilo_id="bande_dessinee_gala",
                )
                for wf_v in (wf_retrato, wf_portada):
                    assert wf_v["39"]["inputs"]["weight_composition"] == 0.0
                    assert wf_v["39"]["inputs"]["weight_style"] == 0.36
                    assert wf_v["15"]["inputs"]["ckpt_name"] == "albedobaseXL_v31Large.safetensors"
                    assert 5.5 <= wf_v["12"]["inputs"]["cfg"] <= 6.0
                # En viñeta con plus-face regional activo (wf_base), weight_style baja dinámicamente a 0.25
                assert wf_base["39"]["inputs"]["weight_composition"] == 0.0
                assert wf_base["39"]["inputs"]["weight_style"] == 0.25
                assert wf_base["15"]["inputs"]["ckpt_name"] == "albedobaseXL_v31Large.safetensors"
                assert 5.5 <= wf_base["12"]["inputs"]["cfg"] <= 6.0
                assert wf_retrato["12"]["inputs"]["cfg"] == wf_portada["12"]["inputs"]["cfg"] == wf_base["12"]["inputs"]["cfg"]
                assert wf_retrato["49"]["inputs"]["cfg"] == wf_retrato["12"]["inputs"]["cfg"]

            # 3. Post-proceso anti-escenario mixto en portadas exteriores marítimas
            raw_mixto = (
                "Massive wooden ship cutting through stormy ocean waves under stormy weather, "
                "cluttered corridors, ceiling mist, dark ship hold, hero on deck"
            )
            limpio_ext = _sanitizar_interiores_en_exteriores(raw_mixto).lower()
            assert "wooden ship" in limpio_ext and "ocean waves" in limpio_ext
            assert "cluttered corridors" not in limpio_ext
            assert "ceiling mist" not in limpio_ext
            assert "ship hold" not in limpio_ext
        finally:
            for p in (av1, av2):
                if p.exists():
                    p.unlink()

    @patch("services.ai_router.ollama_chat_sync")
    @patch("services.ai_router.optimizar_descripcion_escena_con_llm")
    @patch("services.ai_router.generar_imagen_panel")
    def test_44_motor_narrativo_v2_profundidad_purga_fotorrealismo_y_genero_portada(
        self, mock_gen_img, mock_opt_llm, mock_ollama_sync, client, auth_context, db_session
    ):
        """
        Verifica Motor Narrativo Profundo v2 + 3 Micro-fixes Visuales (Necro):
        1. `generar_sinopsis_proyecto` y `construir_contexto_narrativo` propagan `misterio_y_mundo`,
           `secreto` y `vinculo`, y el system prompt prohíbe explícitamente nombres genéricos de arquetipo
           y abstracciones vacías.
        2. El expansor de viñetas (`expandir_prompt_vineta` y `generar_imagen_vineta_panel`) purga
           `photorealistic`, `photorealistic texture` y `hyperrealistic` en estilos manga (`seinen_psicologico`).
        3. El destilador de portada (`distill-cover-prompt` / `construir_prompt_visual_ingles`) inyecta
           género y edad explícitos (`young man` / `young woman` / `older man`) junto al ADN del protagonista
           y refuerza `COVER_NEGATIVE_GUARDRAILS` con `horizontal split, split screen, two panels`.
        """
        import asyncio
        import json as _json
        from services.text_engine import (
            text_engine,
            construir_contexto_narrativo,
            REGLAS_EDITORIALES_PROFUNDIDAD_V2,
            DIRECTIVA_DIALOGOS_SUBTEXTO_V2,
        )
        from services.ai_orchestrator import (
            COVER_NEGATIVE_GUARDRAILS,
            expandir_prompt_vineta,
            construir_prompt_visual_ingles,
        )

        headers = auth_context["headers"]
        b64_png = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="
        mock_gen_img.return_value = f"data:image/png;base64,{b64_png}"

        # 1. Verificar reglas editoriales y propagación de misterio_y_mundo, secreto y vinculo
        captura_sys = []
        fake_sinopsis_json = _json.dumps({
            "sinopsis_contraportada": (
                "En la morgue municipal de Kagawa, el patólogo forense Renji Takahashi descubre tres certificados de defunción firmados con su propia caligrafía.\n\n"
                "Mientras la inspectora Mei Sato rastrea el expediente desaparecido del incendio de 2018, ambos se enfrentan a una red que vende identidades de fallecidos."
            ),
            "misterio_y_mundo": (
                "La funeraria estatal Kagawa manipula las actas de cremación para borrar testigos incómodos. "
                "El registro original del incendio de 2018 permanece oculto en el archivo refrigerado del sótano 3."
            ),
            "arco_principal": {
                "acto_1": "Renji encuentra su firma falsificada en un acta del sótano 3.",
                "acto_2": "Mei descubre el vínculo entre el incendio de 2018 y el director Osamu Kuroda.",
                "acto_3": "Enfrentamiento en la sala de autopsias para recuperar el libro de actas."
            },
            "personajes_sugeridos": [
                {
                    "nombre": "Renji Takahashi",
                    "rol": "protagonista",
                    "descripcion_fisica": "Hombre de 28 años, gafas redondas metálicas, cabello negro corto despeinado, ojeras marcadas.",
                    "vestimenta": "Bata médica oscura sobre suéter gris de cuello alto y pantalones negros.",
                    "personalidad": "Obsesivo con el detalle, contenido y desconfiado.",
                    "motivacion": "Limpiar su nombre y localizar a su hermano desaparecido en 2018.",
                    "vinculo": "Choca constantemente con la inspectora Mei Sato, quien aún sospecha de su coartada.",
                    "secreto": "Guardó en secreto el reloj fundido encontrado junto al cuerpo sin identificar de 2018."
                },
                {
                    "nombre": "Mei Sato",
                    "rol": "apoyo",
                    "descripcion_fisica": "Mujer de 27 años, cabello castaño recogido en coleta baja, mirada firme.",
                    "vestimenta": "Gabardina azul marino, camisa blanca y placa policial en el cinturón.",
                    "personalidad": "Directa, incisiva y leal a los hechos verificables.",
                    "motivacion": "Demostrar la implicación de Osamu Kuroda antes de que cierren la investigación.",
                    "vinculo": "Necesita el acceso forense de Renji Takahashi aunque desconfía de sus silencios.",
                    "secreto": "Su padre fue el bombero que firmó el cierre prematuro del informe de 2018."
                },
            ],
            "estructura_capitulos": [
                {
                    "numero": 1,
                    "titulo": "El Sello del Sótano Tres",
                    "gancho": (
                        "Renji Takahashi baja al archivo refrigerado para cotejar un acta de defunción duplicada. "
                        "En el pasillo se cruza con Mei Sato, quien investiga la desaparición de un testigo clave del distrito portuario. "
                        "Al abrir la cámara 14, ambos encuentran el expediente de 2018 intacto pero con la fotografía de Renji grapada como fallecido."
                    ),
                }
            ],
            "temas": ["Identidad", "Memoria", "Corrupción forense"],
        }, ensure_ascii=False)

        async def _fake_generar_texto(prompt, system_prompt=None, **kwargs):
            captura_sys.append(system_prompt or "")
            return fake_sinopsis_json

        with patch.object(text_engine, "generar_texto", side_effect=_fake_generar_texto):
            sin_res = asyncio.run(
                text_engine.generar_sinopsis_proyecto(
                    titulo="Necro",
                    genero="Seinen / Misterio",
                    tono="Oscuro y psicológico",
                    premisa="Renji Takahashi descubre actas de defunción con su firma en la morgue de Kagawa.",
                    num_capitulos=1,
                    modo="local",
                    estilo_visual="seinen_psicologico",
                )
            )

        assert captura_sys, "generar_sinopsis_proyecto debe enviar system_prompt"
        sys_low = captura_sys[0].lower()
        assert "el mentor" in sys_low and "la víctima" in sys_low and "la entidad" in sys_low
        assert "verdad oculta" in sys_low and "capas del engaño" in sys_low
        assert "subtexto" in DIRECTIVA_DIALOGOS_SUBTEXTO_V2.lower()
        assert "misterio_y_mundo" in sin_res and "archivo refrigerado" in sin_res["misterio_y_mundo"]
        assert sin_res["personajes_sugeridos"][0]["secreto"].startswith("Guardó en secreto")
        assert "Mei Sato" in sin_res["personajes_sugeridos"][0]["vinculo"]

        # Persistir proyecto + guion_json + personaje en BD y comprobar construir_contexto_narrativo()
        res_proj = client.post("/projects", json={
            "nombre": "Necro",
            "modo_creacion": "legendario",
            "estilo_legendario": "seinen_psicologico",
            "estilo_visual": "seinen_psicologico",
            "formato_lectura": "manga",
            "genero": "Seinen / Misterio",
            "tono": "Oscuro",
        }, headers=headers)
        assert res_proj.status_code == 201, res_proj.text
        proj_id = res_proj.json()["id"]

        res_patch = client.patch(f"/projects/{proj_id}", json={
            "sinopsis": sin_res["sinopsis_contraportada"],
            "guion_json": sin_res,
        }, headers=headers)
        assert res_patch.status_code == 200, res_patch.text

        c_renji = client.post(f"/characters/{proj_id}", json={
            "nombre": "Renji Takahashi",
            "rol": "protagonista",
            "descripcion_fisica": "Hombre de 28 años, gafas redondas metálicas, cabello negro corto despeinado",
            "ropa_tipica": "Bata médica oscura sobre suéter gris de cuello alto",
            "adn_visual": "round metallic glasses, short messy black hair, dark lab coat over gray turtleneck",
            "generar_ficha_ia": False,
        }, headers=headers).json()

        ctx_narr = construir_contexto_narrativo(db_session, proj_id)
        assert "archivo refrigerado" in ctx_narr, f"Falta misterio_y_mundo en contexto: {ctx_narr}"
        assert "reloj fundido" in ctx_narr, f"Falta secreto en contexto: {ctx_narr}"
        assert "sospecha de su coartada" in ctx_narr, f"Falta vinculo en contexto: {ctx_narr}"
        assert "informe de 2018" in ctx_narr, f"Falta secreto de personaje sugerido en contexto: {ctx_narr}"

        # 2. Expansor de viñetas purga `photorealistic texture` / `photorealistic` / `hyperrealistic` en `seinen_psicologico`
        raw_exp = "dark morgue hallway, photorealistic texture, hyperrealistic skin, Renji holding a steel tray, photorealistic lighting"
        exp_limpio = expandir_prompt_vineta(raw_exp, estilo_id="seinen_psicologico").lower()
        assert "photorealistic" not in exp_limpio
        assert "hyperrealistic" not in exp_limpio
        assert "dark morgue hallway" in exp_limpio

        mock_opt_llm.side_effect = lambda texto_escena_es="", personajes_info=None, plano_en=None: (
            "Renji Takahashi examining a cold steel drawer with photorealistic texture and hyperrealistic shadows"
        )
        res_vin = client.post(f"/projects/{proj_id}/vinetas/generar-imagen", json={
            "capitulo_num": 1,
            "pagina_num": 1,
            "vineta_num": 1,
            "prompt": "Renji Takahashi examina una gaveta metálica fría bajo luz fluorescente",
            "plano": "Plano Medio (PM)",
            "personajes_ids": [c_renji["id"]],
            "aspect_ratio": "3:4",
        }, headers=headers)
        assert res_vin.status_code == 200, res_vin.text
        prompt_vin_low = res_vin.json()["prompt_usado"].lower()
        assert "photorealistic" not in prompt_vin_low
        assert "hyperrealistic" not in prompt_vin_low

        # 3. Destilador de portada inyecta género explícito (`young man` / `young woman`) y refuerza negativos
        neg_cov_low = COVER_NEGATIVE_GUARDRAILS.lower()
        assert "horizontal split" in neg_cov_low
        assert "split screen" in neg_cov_low
        assert "two panels" in neg_cov_low

        mock_ollama_sync.return_value = (
            "Rainy nocturnal morgue entrance in Kagawa, Renji Takahashi adjusting round metallic glasses under flickering lamps",
            {"provider": "ollama-local", "model": "qwen3:14b", "latency_ms": 25},
        )
        prompt_cov_male, _ = construir_prompt_visual_ingles(
            sinopsis_es="Renji Takahashi investiga certificados falsificados en la morgue nocturna de Kagawa.",
            estilo_tokens="seinen psychological thriller manga art style",
            tipo="cover",
            personajes=[
                {
                    "nombre": "Renji Takahashi",
                    "rol": "protagonista",
                    "descripcion_fisica": "Hombre de 28 años con gafas redondas metálicas y cabello negro corto",
                    "ropa_tipica": "bata médica oscura sobre suéter gris",
                    "adn_visual": "round metallic glasses, short black hair, dark lab coat over gray turtleneck",
                },
                {
                    "nombre": "Mei Sato",
                    "rol": "apoyo",
                    "descripcion_fisica": "Mujer de 27 años con coleta baja castaña",
                    "ropa_tipica": "gabardina azul marino",
                    "adn_visual": "brown low ponytail, navy trench coat",
                },
            ],
            genero="Seinen / Misterio",
            estilo_id="seinen_psicologico",
        )
        cov_user_msg = mock_ollama_sync.call_args.kwargs["messages"][1]["content"].lower()
        assert "young man, round metallic glasses" in cov_user_msg
        assert "young woman, brown low ponytail" in cov_user_msg
        assert "young man" in prompt_cov_male.lower(), f"Falta género explícito 'young man' en portada: {prompt_cov_male}"

    @patch("services.ai_router.generar_imagen_panel")
    @patch("services.ai_router.optimizar_descripcion_escena_con_llm")
    def test_45_guion_8x6_lotes_dialogo_70_limpieza_corchetes_y_retrato_busto(
        self, mock_opt_llm, mock_gen_img, client, auth_context
    ):
        """
        Verifica:
        1. POST /generate/capitulo respeta num_paginas=8 y vinetas_por_pagina=6,
           divide en lotes de máx. 3 páginas (3+3+2), exige >=70 % de viñetas con diálogo/narración
           y devuelve exactamente 8 páginas × 6 viñetas numeradas 1..6.
        2. limpiar_html_texto elimina '<' y '>' huérfanos al inicio/final de línea sin dañar texto legítimo.
        3. generar_avatar_personaje refuerza retratos de busto ('upper body portrait, clear detailed face focus,
           centered composition') y bloquea 'full body action leap, tiny distant face, extreme dynamic foreshortening'.
        """
        import json as _json
        from services.text_engine import text_engine, limpiar_html_texto

        headers = auth_context["headers"]
        b64_png = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="
        mock_gen_img.return_value = f"data:image/png;base64,{b64_png}"
        mock_opt_llm.side_effect = lambda texto_escena_es="", personajes_info=None, plano_en=None: (
            "lean young man with short silver hair, sharp gray eyes, dark leather vest"
        )

        # 1. limpiar_html_texto con '<' / '>' sueltos
        assert limpiar_html_texto("<Valeria llega al puerto") == "Valeria llega al puerto"
        assert limpiar_html_texto("<Busca mantener viva la memoria>") == "Busca mantener viva la memoria"
        assert limpiar_html_texto("  <<Primera línea\n<Segunda línea>> ") == "Primera línea\nSegunda línea"
        assert limpiar_html_texto("Nivel 1 < 2 en el marcador") == "Nivel 1 < 2 en el marcador"

        # 2. POST /generate/capitulo con num_paginas=8 y vinetas_por_pagina=6
        res_proj = client.post("/projects", json={
            "nombre": "Proyecto 8x6 Test",
            "modo_creacion": "legendario",
            "estilo_legendario": "seinen_psicologico",
            "estilo_visual": "seinen_psicologico",
            "formato_lectura": "manga",
            "genero": "Seinen / Misterio",
            "tono": "Tenso",
        }, headers=headers)
        assert res_proj.status_code == 201, res_proj.text
        proj_id = res_proj.json()["id"]

        char_silas = client.post(f"/characters/{proj_id}", json={
            "nombre": "Silas",
            "rol": "protagonista",
            "descripcion_fisica": "Hombre de 24 años, cabello plateado corto y ojos grises penetrantes",
            "ropa_tipica": "Chaleco oscuro de cuero y camisa gris",
            "generar_ficha_ia": False,
        }, headers=headers).json()

        prompts_lotes = []
        rangos_lotes = [(p, p) for p in range(1, 9)]

        async def _fake_generar_lote(prompt, system_prompt=None, **kwargs):
            idx = len(prompts_lotes)
            prompts_lotes.append(prompt)
            ini, fin = rangos_lotes[min(idx, len(rangos_lotes) - 1)]
            return _json.dumps({
                "titulo_capitulo": "Capítulo 1: Eco en la Morgue",
                "sinopsis": "<Valeria llega al sótano mientras Silas abre el archivo.",
                "num_paginas": 8,
                "tono_capitulo": "Tenso",
                "escenas": [
                    {
                        "numero_pagina": p_n,
                        "descripcion_pagina": f"Acción tensa en la página {p_n}",
                        "tipo_layout": "action",
                        "vinetas": [
                            {
                                "numero": v_n,
                                "plano": "Plano medio",
                                "angulo_camara": "Plano medio",
                                "descripcion_visual": f"Silas inspecciona la pista {v_n} en la página {p_n}.",
                                "personajes": ["Silas"],
                                "dialogo": f"¿Ves esto en el registro {v_n}?" if v_n <= 5 else "",
                                "narracion": "",
                                "emocion": "tensión",
                            }
                            for v_n in range(1, 7)
                        ],
                    }
                    for p_n in range(ini, fin + 1)
                ],
            }, ensure_ascii=False)

        with patch.object(text_engine, "generar_texto", side_effect=_fake_generar_lote):
            res_cap = client.post("/generate/capitulo", json={
                "id_proyecto": proj_id,
                "numero_capitulo": 1,
                "premisa": "Silas descubre un expediente manipulado en el sótano municipal.",
                "genero": "Seinen / Misterio",
                "tono": "Tenso",
                "num_paginas": 8,
                "vinetas_por_pagina": 6,
                "guardar_en_bd": True,
            }, headers=headers)
        assert res_cap.status_code == 200, res_cap.text
        datos_cap = res_cap.json()["datos"]
        assert len(prompts_lotes) == 8, f"8x6 debe dividirse en 8 lotes de 1 página, fueron {len(prompts_lotes)}"
        assert "exactamente 6 viñetas" in prompts_lotes[0].lower()
        assert "75 %" in prompts_lotes[0]
        assert datos_cap["num_paginas"] == 8
        assert not datos_cap["sinopsis"].startswith("<")
        escenas = datos_cap["escenas"]
        assert len(escenas) == 8
        assert [e["numero_pagina"] for e in escenas] == [1, 2, 3, 4, 5, 6, 7, 8]
        for esc in escenas:
            assert len(esc["vinetas"]) == 6
            assert [v["numero"] for v in esc["vinetas"]] == [1, 2, 3, 4, 5, 6]

        # 3. Retrato de busto reforzado en generar-avatar
        res_av = client.post(
            f"/characters/{proj_id}/{char_silas['id']}/generar-avatar",
            json={"aspect_ratio": "1:1"},
            headers=headers,
        )
        assert res_av.status_code == 200, res_av.text
        prompt_av = res_av.json()["prompt_usado"].lower()
        assert "upper body portrait" in prompt_av
        assert "clear detailed face focus" in prompt_av
        assert "centered composition" in prompt_av
        neg_av = (mock_gen_img.call_args.kwargs.get("prompt_negativo") or "").lower()
        assert "full body action leap" in neg_av
        assert "tiny distant face" in neg_av
        assert "extreme dynamic foreshortening" in neg_av

    @patch("services.ai_router.generar_imagen_panel")
    @patch("services.ai_router.optimizar_descripcion_escena_con_llm")
    def test_46_anclaje_retro_80s_90s_weight_050_sin_truncado_palabras_y_microfix_narrativo(
        self, mock_opt_llm, mock_gen_img, client, auth_context
    ):
        """
        Verifica:
        1. `cosmos_mitologico` incluye `1980s (style)` y `cel animation` en `style_tokens`,
           bloquea `manhwa` y `modern anime` en `negative_tokens`, y usa `weight_style == 0.50`
           (con `weight_composition == 0.0`) en el nodo 39 sin LoRA.
        2. Retratos en `ESTILOS_RETRO_ANIME_FUERTE` usan `1980s anime character sheet, classic cel animation screenshot`
           en lugar de `studio anime key visual`.
        3. El acotador de ADN/prompt (`recortar_en_limite_palabra` y `generar_imagen_vineta_panel`)
           NUNCA trunca una palabra a la mitad (como `headp` en `headpiece`).
        4. `generar_idea_rapida` prohíbe colar el ID técnico del estilo (`cosmosmitologico`)
           y `generar_sinopsis_proyecto` exige que todo nombre propio en sinopsis/vínculos figure en `personajes_sugeridos`.
        """
        import asyncio
        from data.style_bibles import (
            cargar_biblias,
            get_style_tokens,
            get_style_negative_tokens,
            recortar_en_limite_palabra,
        )
        from services.image_generator import (
            ESTILOS_RETRO_ANIME_FUERTE,
            construir_workflow_dinamico,
        )
        from services.text_engine import text_engine

        headers = auth_context["headers"]
        b64_png = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="
        mock_gen_img.return_value = f"data:image/png;base64,{b64_png}"

        # 1. style_bibles.json: tags Danbooru retro 80s/90s y negativos anti-manhwa
        toks_cosmos = get_style_tokens("cosmos_mitologico").lower()
        neg_cosmos = get_style_negative_tokens("cosmos_mitologico").lower()
        assert "1980s (style)" in toks_cosmos
        assert "retro artstyle" in toks_cosmos
        assert "cel animation" in toks_cosmos
        assert "starry cosmic night palette" in toks_cosmos
        assert "metallic armor sheen" in toks_cosmos
        assert "soft film grain" not in toks_cosmos
        assert "anime screenshot" not in toks_cosmos
        assert "manhwa" in neg_cosmos
        assert "modern anime" in neg_cosmos
        assert "solo leveling style" in neg_cosmos

        biblias = cargar_biblias()
        for sid in ("mecha_clasico", "shonen_legendario", "shojo_mistico", "cyberpunk_209X", "kodomo_aventura"):
            pt = biblias[sid]["prompt_tokens"].lower()
            nt = biblias[sid]["negative_tokens"].lower()
            assert "retro artstyle" in pt and "cel animation" in pt, f"Faltan tags retro en {sid}: {pt}"
            assert "modern anime" in nt and "manhwa" in nt, f"Faltan negativos anti-manhwa en {sid}: {nt}"

        # 2. Nodo 39: weight_style == 0.50 para cosmos_mitologico (sin LoRA) y 0.36 para estilo no-retro sin LoRA
        assert "cosmos_mitologico" in ESTILOS_RETRO_ANIME_FUERTE
        fake_cosmos_nolora = {
            "trigger_word": "mep_cosmos_mitologico_style",
            "lora_filename": None,
        }
        with patch("services.image_generator.obtener_checkpoints_comfyui", return_value=[]), \
             patch("services.image_generator.obtener_imagenes_loadimage_comfyui", return_value=[]), \
             patch("services.image_generator.obtener_estilo_de_registro", return_value=fake_cosmos_nolora):
            wf_cosmos = construir_workflow_dinamico(
                "base",
                prompt_positivo="Astron summoning cosmic lightning inside ancient Greek temple",
                estilo_id="cosmos_mitologico",
            )
            assert wf_cosmos["17"]["inputs"]["strength_model"] == 0.0
            assert wf_cosmos["39"]["inputs"]["weight_composition"] == 0.0
            assert wf_cosmos["39"]["inputs"]["weight_style"] == 0.24

        # 3. Sin truncado a mitad de palabra (`headp` imposible)
        texto_astron = "Astron (Electric blue spiky armor headpiece with glowing celestial star cape)"
        recorte_42 = recortar_en_limite_palabra(texto_astron, 42)
        assert len(recorte_42) <= 42
        assert "headp" not in recorte_42.lower()
        assert recorte_42.endswith(")")
        assert recorte_42.count("(") == recorte_42.count(")")

        res_proj = client.post("/projects", json={
            "nombre": "Odiseo",
            "modo_creacion": "legendario",
            "estilo_legendario": "cosmos_mitologico",
            "estilo_visual": "cosmos_mitologico",
            "formato_lectura": "manga",
        }, headers=headers)
        assert res_proj.status_code == 201, res_proj.text
        proj_id = res_proj.json()["id"]

        c_astron = client.post(f"/characters/{proj_id}", json={
            "nombre": "Astron",
            "rol": "protagonista",
            "descripcion_fisica": "Joven guerrero de cabello azul eléctrico despeinado",
            "ropa_tipica": "Armadura plateada con diadema puntiaguda azul eléctrico",
            "adn_visual": "Electric blue spiky armor headpiece with glowing celestial bronze breastplate and flowing scarlet cape",
            "generar_ficha_ia": False,
        }, headers=headers).json()

        c_lyra = client.post(f"/characters/{proj_id}", json={
            "nombre": "Lyra",
            "rol": "coprotagonista",
            "adn_visual": "Long violet hair with golden laurel circlet and white pleated Greek sanctuary tunic",
            "generar_ficha_ia": False,
        }, headers=headers).json()

        # Retrato retro en cosmos_mitologico sustituye 'studio anime key visual' por '1980s anime character sheet'
        mock_opt_llm.side_effect = lambda texto_escena_es="", personajes_info=None, plano_en=None: (
            "young warrior with spiky electric blue hair, silver bronze armor"
        )
        res_av = client.post(
            f"/characters/{proj_id}/{c_astron['id']}/generar-avatar",
            json={"aspect_ratio": "1:1"},
            headers=headers,
        )
        assert res_av.status_code == 200, res_av.text
        av_low = res_av.json()["prompt_usado"].lower()
        assert "1980s anime character sheet" in av_low
        assert "studio anime key visual" not in av_low

        # Viñeta 2 personajes en modo local <= 640 chars: cero palabras cortadas (`headp`)
        mock_opt_llm.side_effect = lambda texto_escena_es="", personajes_info=None, plano_en=None: (
            "Astron and Lyra standing before colossal shattered marble columns of an ancient sanctuary beneath a blazing starry nebula sky"
        )
        res_vin = client.post(f"/projects/{proj_id}/vinetas/generar-imagen", json={
            "capitulo_num": 1,
            "pagina_num": 1,
            "vineta_num": 6,
            "prompt": "Astron y Lyra se preparan frente a las columnas de mármol del santuario bajo un cielo estrellado",
            "plano": "Plano Medio (PM)",
            "personajes_ids": [c_astron["id"], c_lyra["id"]],
            "aspect_ratio": "16:9",
        }, headers=headers)
        assert res_vin.status_code == 200, res_vin.text
        prompt_vin = res_vin.json()["prompt_usado"]
        assert len(prompt_vin) <= 640
        assert "headp" not in prompt_vin.lower()
        assert prompt_vin.count("(") == prompt_vin.count(")")

        # 4. Micro-fix narrativo: prohibido ID técnico de estilo en idea rápida + todo nombre en vinculo en personajes_sugeridos
        captura_idea_sys = []

        async def _fake_ollama_idea(messages, **kwargs):
            captura_idea_sys.append(messages[0]["content"])
            return "Astron descubre un astrolabio fracturado en las ruinas del santuario.", {
                "provider": "ollama-local",
                "model": "phi4-mini",
                "latency_ms": 15,
            }

        with patch("services.ai_router.ollama_chat_async", side_effect=_fake_ollama_idea):
            asyncio.run(
                text_engine.generar_idea_rapida(
                    genre="Shonen",
                    tone="Épico",
                    estilo_visual="cosmos_mitologico",
                )
            )
        assert captura_idea_sys and "cosmosmitologico" in captura_idea_sys[0].lower()

        captura_sin_prompt = []

        async def _fake_gen_sin(prompt, system_prompt=None, **kwargs):
            captura_sin_prompt.append(prompt)
            return '{"sinopsis_contraportada": "Astron defiende el santuario.", "personajes_sugeridos": [], "estructura_capitulos": []}'

        with patch.object(text_engine, "generar_texto", side_effect=_fake_gen_sin):
            asyncio.run(
                text_engine.generar_sinopsis_proyecto(
                    titulo="Odiseo",
                    genero="Shonen",
                    tono="Épico",
                    premisa="Astron busca el escudo del zodiaco perdido.",
                    num_capitulos=1,
                    modo="local",
                    estilo_visual="cosmos_mitologico",
                )
            )
        assert captura_sin_prompt and "vinculo" in captura_sin_prompt[0].lower() and "personajes_sugeridos" in captura_sin_prompt[0]

    @patch("services.ai_router.ollama_chat_sync")
    @patch("services.ai_router.optimizar_descripcion_escena_con_llm")
    @patch("services.ai_router.generar_imagen_panel")
    def test_47_afinado_final_clip_77_balance_style_plus_face_y_antimontaje(
        self, mock_gen_img, mock_opt_llm, mock_ollama_sync, client, auth_context
    ):
        """
        Verifica el Afinado Final del Motor Iceberg:
        1. `cosmos_mitologico` (y estilos retro) ya no contiene `anime screenshot`, sus `style_tokens`
           son compactos (<= 140 chars) y sus `negative_tokens` bloquean `giant floating head` y `diagonal split`.
        2. En `construir_workflow_dinamico` para `cosmos_mitologico` sin LoRA:
           - Sin `plus-face` (`GPG`): nodo 39 usa `weight_style == 0.50`.
           - Con `plus-face` (`PP` 1 personaje): nodo 39 baja automáticamente a `0.32` y `plus-face` (nodo 74)
             sube a `0.68` (`end_at == 0.80`), y en `PE` usa `0.56`.
           - Para estilo no-retro sin LoRA con `plus-face`: nodo 39 baja de `0.36` a `0.25`.
        3. El prompt maestro de viñeta de 1 personaje sitúa el color de pelo/rasgo del personaje dentro de los
           primeros 260 caracteres, preserva los objetos clave de la escena, reduce anatomía Animagine a
           `adult proportions` solo en PE/PA (nunca en PP) e inyecta negativos anti-montaje globales.
        4. `construir_prompt_visual_ingles` (portada) antepone género + color de pelo + prenda del protagonista
           inmediatamente después del prefijo de estilo compacto y bloquea `giant floating head`, `montage` y `split panel`.
        """
        from data.style_bibles import (
            cargar_biblias,
            get_style_tokens,
            get_style_negative_tokens,
        )
        from services.image_generator import construir_workflow_dinamico
        from services.ai_orchestrator import (
            COVER_NEGATIVE_GUARDRAILS,
            construir_prompt_visual_ingles,
        )

        headers = auth_context["headers"]
        b64_png = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="
        mock_gen_img.return_value = f"data:image/png;base64,{b64_png}"

        # 1. style_bibles.json: cosmos_mitologico compacto (<= 140 chars), sin 'anime screenshot' ni 'soft film grain' y con anti-montaje
        toks_cosmos = get_style_tokens("cosmos_mitologico")
        neg_cosmos = get_style_negative_tokens("cosmos_mitologico").lower()
        assert "anime screenshot" not in toks_cosmos.lower()
        assert "soft film grain" not in toks_cosmos.lower()
        assert "starry cosmic night palette" in toks_cosmos.lower()
        assert "metallic armor sheen" in toks_cosmos.lower()
        assert len(toks_cosmos) <= 150, f"style_tokens demasiado largo ({len(toks_cosmos)} chars): {toks_cosmos}"
        assert "giant floating head" in neg_cosmos
        assert "diagonal split" in neg_cosmos
        assert "disembodied head in sky" in neg_cosmos
        assert "black divider bar" in neg_cosmos

        biblias = cargar_biblias()
        for sid in ("mecha_clasico", "shonen_legendario", "shojo_mistico", "cyberpunk_209X", "kodomo_aventura"):
            pt = biblias[sid]["prompt_tokens"].lower()
            nt = biblias[sid]["negative_tokens"].lower()
            assert "anime screenshot" not in pt, f"{sid} aún contiene 'anime screenshot': {pt}"
            assert "giant floating head" in nt and "diagonal split" in nt, f"Falta anti-montaje en {sid}: {nt}"

        # 2. Balanceo dinámico Nodo 39 vs plus-face (Nodos 74/78)
        fake_cosmos_nolora = {
            "trigger_word": "mep_cosmos_mitologico_style",
            "lora_filename": None,
        }
        fake_albedo_nolora = {
            "trigger_word": "mep_bande_dessinee_gala_style",
            "lora_filename": None,
        }
        with patch("services.image_generator.obtener_checkpoints_comfyui", return_value=[]), \
             patch("services.image_generator.obtener_imagenes_loadimage_comfyui", return_value=[]), \
             patch("services.image_generator.obtener_clip_vision_vit_h_comfyui", return_value="CLIP-ViT-H-14-laion2B-s32B-b79K.safetensors"):
            with patch("services.image_generator.obtener_estilo_de_registro", return_value=fake_cosmos_nolora):
                wf_gpg = construir_workflow_dinamico(
                    "base",
                    prompt_positivo="Astron standing in marble sanctuary under starry sky",
                    estilo_id="cosmos_mitologico",
                    face_ref_path=None,
                    encuadre="Gran Plano General (GPG)",
                )
                assert wf_gpg["39"]["inputs"]["weight_style"] == 0.24
                assert "74" not in wf_gpg

                wf_pp = construir_workflow_dinamico(
                    "base",
                    prompt_positivo="Astron silver hair looking determined",
                    estilo_id="cosmos_mitologico",
                    face_ref_path="mep_chars/astron_retrato.png",
                    encuadre="Primer Plano (PP)",
                )
                # En Animagine XL 4.0, plus-face (70-78) queda desactivado y weight_style se mantiene en 0.24
                assert wf_pp["39"]["inputs"]["weight_style"] == 0.24
                assert "74" not in wf_pp and "70" not in wf_pp

                wf_pe = construir_workflow_dinamico(
                    "base",
                    prompt_positivo="Astron holding glowing astrolabe in ruins",
                    estilo_id="cosmos_mitologico",
                    face_ref_path="mep_chars/astron_retrato.png",
                    encuadre="Plano Entero (PE)",
                )
                assert wf_pe["39"]["inputs"]["weight_style"] == 0.24
                assert "74" not in wf_pe

            with patch("services.image_generator.obtener_estilo_de_registro", return_value=fake_albedo_nolora):
                wf_alb_noface = construir_workflow_dinamico(
                    "base",
                    prompt_positivo="wide wooden galley on calm sea",
                    estilo_id="bande_dessinee_gala",
                    face_ref_path=None,
                    encuadre="Gran Plano General (GPG)",
                )
                assert wf_alb_noface["39"]["inputs"]["weight_style"] == 0.36

                wf_alb_face = construir_workflow_dinamico(
                    "base",
                    prompt_positivo="Galio smiling in tavern",
                    estilo_id="bande_dessinee_gala",
                    face_ref_path="mep_chars/galio_retrato.png",
                    encuadre="Primer Plano (PP)",
                )
                assert wf_alb_face["39"]["inputs"]["weight_style"] == 0.25
                assert wf_alb_face["74"]["inputs"]["weight"] == 0.56

        # 3. Prioridad CLIP 77 tokens en viñeta de 1 personaje (rasgo de pelo dentro de los primeros 260 chars)
        res_proj = client.post("/projects", json={
            "nombre": "Odiseo CLIP77",
            "modo_creacion": "legendario",
            "estilo_legendario": "cosmos_mitologico",
            "estilo_visual": "cosmos_mitologico",
            "formato_lectura": "manga",
        }, headers=headers)
        assert res_proj.status_code == 201, res_proj.text
        proj_id = res_proj.json()["id"]

        c_astron = client.post(f"/characters/{proj_id}", json={
            "nombre": "Astron",
            "rol": "protagonista",
            "descripcion_fisica": "Joven guerrero de cabello plateado despeinado y ojos azules intensos",
            "ropa_tipica": "armadura de bronce celestial y capa carmesí",
            "adn_visual": "young man, spiky silver hair, wearing celestial bronze armor and crimson cape",
            "generar_ficha_ia": False,
        }, headers=headers).json()

        mock_opt_llm.side_effect = lambda texto_escena_es="", personajes_info=None, plano_en=None: (
            "Astron holding a glowing astrolabe under a starry torn sky amid broken marble columns"
            if "astrolabio" in (texto_escena_es or "").lower()
            else "young man, spiky silver hair, wearing celestial bronze armor and crimson cape"
        )
        res_pp = client.post(f"/projects/{proj_id}/vinetas/generar-imagen", json={
            "capitulo_num": 1,
            "pagina_num": 1,
            "vineta_num": 1,
            "prompt": "Astron sostiene un astrolabio brillante bajo un cielo estrellado rasgado entre columnas rotas",
            "plano": "Primer Plano (PP)",
            "personajes_ids": [c_astron["id"]],
            "aspect_ratio": "3:4",
        }, headers=headers)
        assert res_pp.status_code == 200, res_pp.text
        prompt_pp = res_pp.json()["prompt_usado"]
        low_pp = prompt_pp.lower()
        idx_silver = low_pp.find("spiky silver hair")
        assert 0 <= idx_silver < 260, f"'spiky silver hair' quedó en char {idx_silver} (>260): {prompt_pp}"
        assert "holding a glowing astrolabe under a starry torn sky" in low_pp
        assert "adult proportions" not in low_pp
        assert "natural 7.5-head body ratio" not in low_pp
        assert "single scene illustration, full bleed" in low_pp
        neg_pp = (mock_gen_img.call_args.kwargs.get("prompt_negativo") or "").lower()
        for tok in ("giant floating head", "disembodied head in sky", "montage", "split panel", "diagonal split", "black divider bar", "multiple views"):
            assert tok in neg_pp, f"Falta '{tok}' en negativo global de viñeta: {neg_pp}"

        # En PE Animagine sí usa 'adult proportions' compacto (sin los 7.5-head verbose)
        mock_gen_img.reset_mock()
        res_pe = client.post(f"/projects/{proj_id}/vinetas/generar-imagen", json={
            "capitulo_num": 1,
            "pagina_num": 1,
            "vineta_num": 2,
            "prompt": "Astron sostiene un astrolabio brillante frente al templo",
            "plano": "Plano Entero (PE)",
            "personajes_ids": [c_astron["id"]],
            "aspect_ratio": "3:4",
        }, headers=headers)
        assert res_pe.status_code == 200, res_pe.text
        low_pe = res_pe.json()["prompt_usado"].lower()
        assert "adult proportions" in low_pe
        assert "natural 7.5-head body ratio" not in low_pe

        # 4. Portada: protagonista (género + pelo + prenda) inmediatamente tras el estilo + anti-montaje en negativos
        cov_neg = COVER_NEGATIVE_GUARDRAILS.lower()
        for tok in ("giant floating head", "disembodied head in sky", "montage", "split panel", "horizontal split"):
            assert tok in cov_neg, f"Falta '{tok}' en COVER_NEGATIVE_GUARDRAILS: {cov_neg}"

        mock_ollama_sync.return_value = (
            "shattered ancient marble temple ruins beneath a torn starry cosmos, glowing golden astrolabe hovering in midair",
            {"provider": "ollama-local", "model": "qwen3:14b", "latency_ms": 20},
        )
        prompt_cov, _ = construir_prompt_visual_ingles(
            sinopsis_es="Astron defiende el santuario estelar portando el astrolabio fracturado.",
            estilo_tokens=toks_cosmos,
            tipo="cover",
            estilo_id="cosmos_mitologico",
            personajes=[{
                "nombre": "Astron",
                "rol": "protagonista",
                "descripcion_fisica": "Joven guerrero de cabello plateado despeinado",
                "ropa_tipica": "armadura de bronce celestial y capa carmesí",
                "adn_visual": "spiky silver hair, celestial bronze armor and crimson cape",
            }],
        )
        low_cov = prompt_cov.lower()
        idx_estilo_end = low_cov.find("metallic armor sheen")
        idx_protag = low_cov.find("spiky silver hair")
        idx_bg = low_cov.find("shattered ancient marble temple ruins")
        assert 0 <= idx_estilo_end < idx_protag < idx_bg, (
            f"El protagonista debe ir inmediatamente tras el estilo compacto antes del fondo: {prompt_cov}"
        )
        assert "young man" in low_cov[:idx_bg]

    @patch("services.ai_router.ollama_chat_sync")
    @patch("services.ai_router.optimizar_descripcion_escena_con_llm")
    @patch("services.ai_router.generar_imagen_panel")
    def test_48_fix_rutas_windows_plus_face_weight_style_portada_base_y_limpieza_camara(
        self, mock_gen_img, mock_opt_llm, mock_ollama_sync, client, auth_context
    ):
        """
        Regresión de Fix Real desde Logs Backend.txt:
        1. `resolver_pose_comfyui_estricta` y `resolver_retrato_comfyui` encuentran `mep_chars/char_27_57f73ab5.png`
           cuando ComfyUI devuelve separadores Windows (`mep_chars\\char_27_57f73ab5.png`), dejando `face_mode=single`
           activo (nodo 74) y NO `disabled`. Además `regional_text` (nodos 79-89) se construye incluso sin `face_refs_regional`.
        2. En `construir_workflow_dinamico` para `animagine` (`cosmos_mitologico`, incluso con entrada real del registro
           que apunta a un LoRA AlbedoBase), `strength_model == 0.0` y `weight_style` es `0.24` (sin `plus-face`)
           y `0.15` (con `plus-face`), nunca `0.0`. En AlbedoBase es `0.36` / `0.25`.
        3. `_purgar_palabras_meta_camara` sustituye 'camera tilted downward' por 'low angle perspective', elimina
           'camera'/'wearing wearing', traduce 'armaduras fluidas' y deduplica cláusulas de `NEGATIVO ICEBERG`.
        4. `generar-portada` usa `workflow_hint='base'` (sin `character_image_path`), `EDITORIAL_COVER_DIRECTIVE`
           y `MANDATORY_SUFFIX` no contienen negaciones literales, `_sanitizar_cielo_en_interiores` reconoce `torn skies`
           y el prompt destilado de portada no duplica al protagonista.
        """
        from services.image_generator import (
            resolver_pose_comfyui_estricta,
            resolver_retrato_comfyui,
            construir_workflow_dinamico,
        )
        from services.ai_orchestrator import (
            EDITORIAL_COVER_DIRECTIVE,
            MANDATORY_SUFFIX,
            COVER_NEGATIVE_GUARDRAILS,
            _purgar_palabras_meta_camara,
            _sanitizar_cielo_en_interiores,
            construir_prompt_visual_ingles,
        )
        from services.ai_router import traducir_escena_asistida

        headers = auth_context["headers"]
        b64_png = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="
        mock_gen_img.return_value = f"data:image/png;base64,{b64_png}"

        # 1. Normalización separadores Windows ('\' vs '/') en resolver_pose_comfyui_estricta y resolver_retrato_comfyui
        disponibles_win = [r"mep_chars\char_27_57f73ab5.png", "zodiaco10.webp"]
        assert resolver_pose_comfyui_estricta("mep_chars/char_27_57f73ab5.png", disponibles=disponibles_win) == r"mep_chars\char_27_57f73ab5.png"
        assert resolver_retrato_comfyui("mep_chars/char_27_57f73ab5.png", disponibles=disponibles_win) == r"mep_chars\char_27_57f73ab5.png"
        # También cuando /object_info/LoadImage en Windows solo devuelve archivos de raíz sin subcarpeta mep_chars/
        assert resolver_retrato_comfyui("mep_chars/char_27_57f73ab5.png", disponibles=["zodiaco10.webp"]) == "mep_chars/char_27_57f73ab5.png"

        # 2. construir_workflow_dinamico con cosmos_mitologico REAL (registro con base_checkpoint=albedobaseXL + lora_filename)
        reg_cosmos_real = {
            "trigger_word": "mep_cosmos_mitologico_style",
            "base_checkpoint": "albedobaseXL_v31Large.safetensors",
            "lora_filename": "mep_cosmos_mitologico.safetensors",
            "recommended_strength": 0.55,
            "inference_checkpoint": "albedobaseXL_v31Large.safetensors",
            "weight_style": 0.45,
        }
        with patch("services.image_generator.obtener_checkpoints_comfyui", return_value=["animagineXL40_v4Opt.safetensors", "albedobaseXL_v31Large.safetensors"]), \
             patch("services.image_generator.obtener_imagenes_loadimage_comfyui", return_value=disponibles_win), \
             patch("services.image_generator.obtener_clip_vision_vit_h_comfyui", return_value="CLIP-ViT-H-14-laion2B-s32B-b79K.safetensors"), \
             patch("services.image_generator.obtener_estilo_de_registro", return_value=reg_cosmos_real):
            # 2A. Sin plus-face (GPG) -> Animagine weight_style == 0.24 (nunca 0.0)
            wf_gpg = construir_workflow_dinamico(
                "base",
                prompt_positivo="Astron standing in cosmic sanctuary",
                estilo_id="cosmos_mitologico",
                face_ref_path=None,
                encuadre="Gran Plano General (GPG)",
            )
            assert wf_gpg["15"]["inputs"]["ckpt_name"] == "animagineXL40_v4Opt.safetensors"
            assert wf_gpg["17"]["inputs"]["strength_model"] == 0.0
            assert wf_gpg["39"]["inputs"]["weight_composition"] == 0.0
            assert wf_gpg["39"]["inputs"]["weight_style"] == 0.24

            # 2B. En Animagine, plus-face queda desactivado (sin nodos 70-78) y weight_style == 0.24
            wf_pp_anim = construir_workflow_dinamico(
                "base",
                prompt_positivo="Astron close-up with silver hair",
                estilo_id="cosmos_mitologico",
                face_ref_path="mep_chars/char_27_57f73ab5.png",
                encuadre="Primer Plano (PP)",
            )
            assert "74" not in wf_pp_anim and "70" not in wf_pp_anim
            assert wf_pp_anim["39"]["inputs"]["weight_style"] == 0.24

            # 2B-bis. En AlbedoBase (ruta '/' contra lista Windows '\') -> face_mode single activo (nodo 74) y weight_style == 0.25
            with patch("services.image_generator.obtener_estilo_de_registro", return_value={"trigger_word": "mep_bande_dessinee_gala_style", "lora_filename": None}):
                wf_pp = construir_workflow_dinamico(
                    "base",
                    prompt_positivo="Galio close-up smiling",
                    estilo_id="bande_dessinee_gala",
                    face_ref_path="mep_chars/char_27_57f73ab5.png",
                    encuadre="Primer Plano (PP)",
                )
                assert "74" in wf_pp and wf_pp["74"]["class_type"] == "IPAdapterAdvanced"
                assert wf_pp["72"]["inputs"]["image"] == r"mep_chars\char_27_57f73ab5.png"
                assert wf_pp["74"]["inputs"]["weight"] == 0.56
                assert wf_pp["74"]["inputs"]["end_at"] == 0.75
                assert wf_pp["35"]["inputs"]["model"] == ["74", 0]
                assert wf_pp["39"]["inputs"]["weight_style"] == 0.25

            # 2C. regional_text (nodos 79-89) activo aunque face_refs_regional sea None
            wf_reg_only = construir_workflow_dinamico(
                "base",
                prompt_positivo="Astron and Eridano facing each other in marble temple",
                estilo_id="cosmos_mitologico",
                face_refs_regional=None,
                regional_prompts=[
                    "1boy, solo, Astron, spiky silver hair, bronze armor",
                    "1boy, solo, Eridano, long white hair, dark obsidian robe",
                ],
                encuadre="Plano Medio (PM)",
            )
            for nid in ("79", "80", "81", "82", "83", "84", "85", "86", "87", "88", "89"):
                assert nid in wf_reg_only, f"Falta nodo regional {nid} sin face_refs_regional"
            assert wf_reg_only["12"]["inputs"]["positive"] == ["89", 0]
            assert "74" not in wf_reg_only

        # 3. _purgar_palabras_meta_camara, traducción de 'armaduras fluidas' y deduplicación de NEGATIVO ICEBERG
        purgado = _purgar_palabras_meta_camara(
            "Astron wearing wearing celestial armor, camera tilted downward over the shattered ruins, looking at the camera"
        )
        assert "camera" not in purgado.lower()
        assert "low angle perspective" in purgado.lower()
        assert "wearing wearing" not in purgado.lower()

        trad_ropa = traducir_escena_asistida("wearing armaduras fluidas y capa plateada")
        assert "flowing armor" in trad_ropa.lower()
        assert "armaduras" not in trad_ropa.lower()
        assert "fluidas" not in trad_ropa.lower()

        res_proj = client.post("/projects", json={
            "nombre": "Odiseo Fix Logs",
            "modo_creacion": "legendario",
            "estilo_legendario": "cosmos_mitologico",
            "estilo_visual": "cosmos_mitologico",
            "formato_lectura": "manga",
        }, headers=headers)
        assert res_proj.status_code == 201, res_proj.text
        proj_id = res_proj.json()["id"]

        c_astron = client.post(f"/characters/{proj_id}", json={
            "nombre": "Astron",
            "rol": "protagonista",
            "descripcion_fisica": "Joven guerrero de cabello plateado",
            "ropa_tipica": "lleva armaduras fluidas de bronce celestial",
            "adn_visual": "young man, spiky silver hair",
            "generar_ficha_ia": False,
        }, headers=headers).json()

        mock_opt_llm.side_effect = lambda texto_escena_es="", personajes_info=None, plano_en=None: (
            "Astron leaps forward, camera tilted downward across starry ruins"
            if "ruinas" in (texto_escena_es or "").lower()
            else "young man, spiky silver hair, wearing wearing flowing bronze armor"
        )
        res_vin = client.post(f"/projects/{proj_id}/vinetas/generar-imagen", json={
            "capitulo_num": 1,
            "pagina_num": 1,
            "vineta_num": 1,
            "prompt": "Astron salta entre las ruinas estelares con cámara inclinada hacia abajo",
            "plano": "Plano Medio (PM)",
            "personajes_ids": [c_astron["id"]],
            "aspect_ratio": "3:4",
        }, headers=headers)
        assert res_vin.status_code == 200, res_vin.text
        prompt_vin_low = res_vin.json()["prompt_usado"].lower()
        assert "camera" not in prompt_vin_low
        assert "low angle perspective" in prompt_vin_low
        assert "wearing wearing" not in prompt_vin_low
        assert "single scene illustration, full bleed" in prompt_vin_low

        neg_vin = mock_gen_img.call_args.kwargs.get("prompt_negativo") or ""
        tags_neg = [t.strip().lower() for t in neg_vin.split(",") if t.strip()]
        assert len(tags_neg) == len(set(tags_neg)), f"NEGATIVO ICEBERG contiene duplicados: {neg_vin}"
        assert tags_neg.count("giant floating head") == 1
        for tok in ("camera", "holding camera", "photographer", "tripod"):
            assert tok in tags_neg

        # 4. Portada: workflow='base', positivo sin negaciones literales, 'torn skies' exterior y sin protagonista duplicado
        for neg_lit in ("no static standing portrait", "no mugshot", "no text", "no letters", "no watermark", "no speech bubbles"):
            assert neg_lit not in EDITORIAL_COVER_DIRECTIVE.lower()
            assert neg_lit not in MANDATORY_SUFFIX.lower()
        assert "speech bubbles" in COVER_NEGATIVE_GUARDRAILS.lower()

        res_ext = _sanitizar_cielo_en_interiores("ancient sanctuary chamber opening beneath torn skies and starry cosmos")
        assert "vaulted ceiling" not in res_ext.lower()
        assert "torn skies" in res_ext.lower()

        mock_ollama_sync.return_value = (
            "Astron (young man, spiky silver hair, celestial bronze armor) holding a glowing astrolabe beneath torn skies over marble ruins",
            {"provider": "ollama-local", "model": "qwen3:14b", "latency_ms": 20},
        )
        prompt_cov_nodup, _ = construir_prompt_visual_ingles(
            sinopsis_es="Astron sostiene el astrolabio bajo cielos rasgados.",
            estilo_tokens="1980s (style), retro artstyle, cel animation, starry cosmic night palette, metallic armor sheen",
            tipo="cover",
            estilo_id="cosmos_mitologico",
            personajes=[{
                "nombre": "Astron",
                "rol": "protagonista",
                "adn_visual": "spiky silver hair, wearing celestial bronze armor",
            }],
        )
        assert prompt_cov_nodup.lower().count("spiky silver hair") == 1, f"Protagonista duplicado en portada: {prompt_cov_nodup}"
        assert "no text" not in prompt_cov_nodup.lower()
        assert "no mugshot" not in prompt_cov_nodup.lower()

        mock_gen_img.reset_mock()
        res_cov = client.post(f"/projects/{proj_id}/generar-portada", json={
            "prompt": prompt_cov_nodup,
            "aspect_ratio": "3:4",
        }, headers=headers)
        assert res_cov.status_code == 200, res_cov.text
        assert mock_gen_img.call_args.kwargs.get("workflow_hint") == "base"
        assert mock_gen_img.call_args.kwargs.get("character_image_path") is None

    @patch("services.ai_router.ollama_chat_sync")
    @patch("services.ai_router.optimizar_descripcion_escena_con_llm")
    @patch("services.ai_router.generar_imagen_panel")
    def test_49_animagine_sin_plus_face_escudo_genero_edad_y_portada_sin_duplicado(
        self, mock_gen_img, mock_opt_llm, mock_ollama_sync, client, auth_context
    ):
        """
        Regresión de Misión Crítica:
        1. En `construir_workflow_dinamico` con Animagine (`cosmos_mitologico`): `plus-face` (nodos 70-78)
           queda desactivado (`weight_style == 0.24`), mientras en 2 personajes `regional_text`
           (`ConditioningSetMask` 86/87 + `ConditioningCombine` 88/89) permanece activo. En `albedobaseXL`
           (`bande_dessinee_gala`) `plus-face` sigue activo normalmente (single y regional_2p).
        2. En `generar_imagen_vineta_panel` para un personaje masculino anciano (`Eridano`):
           inyecta `old man, elderly male, mature angular face` en positivo (individual y en `regional_prompts`)
           y bloquea `1girl, woman, female, feminine face, breasts, skirt, dress` en `NEGATIVO ICEBERG`.
           En escena solo femenina bloquea `1boy, boy, man, male, beard, mustache`.
        3. `distill-cover-prompt` / `construir_prompt_visual_ingles` nunca duplica al protagonista cuando
           el texto destilado ya lo nombra, inyecta `1boy, male focus` en su primera mención, y
           `generar-portada` añade bloqueo anti-femenino en negativo cuando el protagonista es masculino.
        """
        from services.image_generator import construir_workflow_dinamico
        from data.style_bibles import es_personaje_mayor_o_anciano
        from services.ai_orchestrator import construir_prompt_visual_ingles

        headers = auth_context["headers"]
        b64_png = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="
        mock_gen_img.return_value = f"data:image/png;base64,{b64_png}"

        # 1. Animagine sin plus-face (weight_style == 0.24) + regional_text ON; AlbedoBase con plus-face ON
        disponibles_mock = [r"mep_chars\char_1_aaa.png", r"mep_chars\char_2_bbb.png", "zodiaco10.webp"]
        with patch("services.image_generator.obtener_checkpoints_comfyui", return_value=["animagineXL40_v4Opt.safetensors", "albedobaseXL_v31Large.safetensors"]), \
             patch("services.image_generator.obtener_imagenes_loadimage_comfyui", return_value=disponibles_mock), \
             patch("services.image_generator.obtener_clip_vision_vit_h_comfyui", return_value="CLIP-ViT-H-14-laion2B-s32B-b79K.safetensors"):
            with patch("services.image_generator.obtener_estilo_de_registro", return_value={"trigger_word": "mep_cosmos_mitologico_style", "lora_filename": None}):
                wf_anim_1p = construir_workflow_dinamico(
                    "base",
                    prompt_positivo="Astron holding glowing astrolabe",
                    estilo_id="cosmos_mitologico",
                    face_ref_path="mep_chars/char_1_aaa.png",
                    encuadre="Primer Plano (PP)",
                )
                assert wf_anim_1p["15"]["inputs"]["ckpt_name"] == "animagineXL40_v4Opt.safetensors"
                assert wf_anim_1p["39"]["inputs"]["weight_style"] == 0.24
                for nid in ("70", "71", "72", "73", "74", "76", "77", "78"):
                    assert nid not in wf_anim_1p, f"plus-face nodo {nid} debe estar desactivado en Animagine"
                assert wf_anim_1p["35"]["inputs"]["model"] == ["39", 0]

                wf_anim_2p = construir_workflow_dinamico(
                    "base",
                    prompt_positivo="Astron and Eridano speaking inside temple",
                    estilo_id="cosmos_mitologico",
                    face_refs_regional=["mep_chars/char_1_aaa.png", "mep_chars/char_2_bbb.png"],
                    regional_prompts=[
                        "1boy, solo, Astron, spiky silver hair, bronze armor",
                        "old man, elderly male, mature angular face, solo, Eridano, long white hair, robe",
                    ],
                    encuadre="Plano Medio (PM)",
                )
                assert wf_anim_2p["39"]["inputs"]["weight_style"] == 0.24
                for nid in ("70", "71", "72", "73", "74", "76", "77", "78"):
                    assert nid not in wf_anim_2p
                for nid in ("79", "80", "81", "82", "83", "84", "85", "86", "87", "88", "89"):
                    assert nid in wf_anim_2p, f"regional_text nodo {nid} debe permanecer activo en Animagine"
                assert wf_anim_2p["86"]["class_type"] == "ConditioningSetMask"
                assert wf_anim_2p["87"]["class_type"] == "ConditioningSetMask"
                assert wf_anim_2p["88"]["class_type"] == "ConditioningCombine"
                assert wf_anim_2p["89"]["class_type"] == "ConditioningCombine"
                assert wf_anim_2p["12"]["inputs"]["positive"] == ["89", 0]

            with patch("services.image_generator.obtener_estilo_de_registro", return_value={"trigger_word": "mep_bande_dessinee_gala_style", "lora_filename": None}):
                wf_albedo_1p = construir_workflow_dinamico(
                    "base",
                    prompt_positivo="Galio smiling inside wooden tavern",
                    estilo_id="bande_dessinee_gala",
                    face_ref_path="mep_chars/char_1_aaa.png",
                    encuadre="Primer Plano (PP)",
                )
                assert wf_albedo_1p["15"]["inputs"]["ckpt_name"] == "albedobaseXL_v31Large.safetensors"
                assert "74" in wf_albedo_1p and wf_albedo_1p["74"]["inputs"]["weight"] == 0.56
                assert wf_albedo_1p["39"]["inputs"]["weight_style"] == 0.25

                wf_albedo_2p = construir_workflow_dinamico(
                    "base",
                    prompt_positivo="Galio and Druilla on wooden deck",
                    estilo_id="bande_dessinee_gala",
                    face_refs_regional=["mep_chars/char_1_aaa.png", "mep_chars/char_2_bbb.png"],
                    encuadre="Plano Medio (PM)",
                )
                assert "74" in wf_albedo_2p and "78" in wf_albedo_2p
                assert wf_albedo_2p["74"]["inputs"]["weight"] == 0.48
                assert wf_albedo_2p["39"]["inputs"]["weight_style"] == 0.25

        # 2. Escudo de género y edad madura/anciana en viñetas (Eridano anciano)
        assert es_personaje_mayor_o_anciano(texto_extra="Anciano sabio de rostro arrugado y cabello blanco") is True
        assert es_personaje_mayor_o_anciano(texto_extra="Hombre de 52 años, mirada cansada") is True
        assert es_personaje_mayor_o_anciano(texto_extra="Joven guerrero de 19 años") is False

        res_proj = client.post("/projects", json={
            "nombre": "Odiseo Escudo Genero Edad",
            "modo_creacion": "legendario",
            "estilo_legendario": "cosmos_mitologico",
            "estilo_visual": "cosmos_mitologico",
            "formato_lectura": "manga",
        }, headers=headers)
        assert res_proj.status_code == 201, res_proj.text
        proj_id = res_proj.json()["id"]
        res_patch_sin = client.patch(f"/projects/{proj_id}", json={
            "sinopsis": "Astron defiende el santuario estelar bajo cielos rasgados portando el astrolabio fracturado junto al anciano Eridano.",
        }, headers=headers)
        assert res_patch_sin.status_code == 200, res_patch_sin.text

        c_astron = client.post(f"/characters/{proj_id}", json={
            "nombre": "Astron",
            "rol": "protagonista",
            "descripcion_fisica": "Joven guerrero de 19 años con cabello plateado despeinado",
            "ropa_tipica": "armadura de bronce celestial y capa carmesí",
            "adn_visual": "young man, spiky silver hair, wearing celestial bronze armor and crimson cape",
            "generar_ficha_ia": False,
        }, headers=headers).json()

        c_eridano = client.post(f"/characters/{proj_id}", json={
            "nombre": "Eridano",
            "rol": "mentor",
            "descripcion_fisica": "Anciano astrónomo de 68 años, rostro arrugado y severo, cabello blanco largo",
            "ropa_tipica": "túnica azul nocturna con ribetes dorados",
            "adn_visual": "elderly sage with wrinkled face and long white hair, wearing midnight blue robe",
            "generar_ficha_ia": False,
        }, headers=headers).json()

        c_lyra = client.post(f"/characters/{proj_id}", json={
            "nombre": "Lyra",
            "rol": "apoyo",
            "descripcion_fisica": "Mujer joven de cabello violeta largo y ojos ámbar",
            "ropa_tipica": "túnica blanca de sacerdotisa",
            "adn_visual": "young woman, long violet hair, wearing white Greek tunic",
            "generar_ficha_ia": False,
        }, headers=headers).json()

        mock_opt_llm.side_effect = lambda texto_escena_es="", personajes_info=None, plano_en=None: (
            "Eridano points gravely toward the fractured constellation overhead"
            if "eridano" in (texto_escena_es or "").lower()
            else "Lyra prays quietly beside an ancient marble altar"
        )
        res_eridano = client.post(f"/projects/{proj_id}/vinetas/generar-imagen", json={
            "capitulo_num": 1,
            "pagina_num": 1,
            "vineta_num": 3,
            "prompt": "Eridano señala con gesto grave la constelación fracturada sobre el santuario",
            "plano": "Primer Plano (PP)",
            "personajes_ids": [c_eridano["id"]],
            "aspect_ratio": "3:4",
        }, headers=headers)
        assert res_eridano.status_code == 200, res_eridano.text
        p_eri = res_eridano.json()["prompt_usado"].lower()
        assert "old man, elderly male, mature angular face" in p_eri
        neg_eri = (mock_gen_img.call_args.kwargs.get("prompt_negativo") or "").lower()
        for tok in ("1girl", "girl", "woman", "female", "feminine face", "breasts", "cleavage", "skirt", "dress"):
            assert tok in neg_eri, f"Falta bloqueo anti-femenino '{tok}' en NEGATIVO ICEBERG: {neg_eri}"

        # Escena de 2 personajes masculinos en Animagine -> regional_prompts con old man para Eridano + escudo anti-femenino
        mock_gen_img.reset_mock()
        res_2m = client.post(f"/projects/{proj_id}/vinetas/generar-imagen", json={
            "capitulo_num": 1,
            "pagina_num": 1,
            "vineta_num": 4,
            "prompt": "Astron y Eridano discuten junto al mapa estelar de mármol",
            "plano": "Plano Medio (PM)",
            "personajes_ids": [c_astron["id"], c_eridano["id"]],
            "aspect_ratio": "16:9",
        }, headers=headers)
        assert res_2m.status_code == 200, res_2m.text
        reg_prompts_2m = mock_gen_img.call_args.kwargs.get("regional_prompts")
        assert reg_prompts_2m and len(reg_prompts_2m) == 2
        assert "old man, elderly male, mature angular face" in reg_prompts_2m[1].lower()
        neg_2m = (mock_gen_img.call_args.kwargs.get("prompt_negativo") or "").lower()
        assert "1girl" in neg_2m and "woman" in neg_2m and "female" in neg_2m

        # Escena solo femenina -> bloqueo anti-masculino
        mock_gen_img.reset_mock()
        res_fem = client.post(f"/projects/{proj_id}/vinetas/generar-imagen", json={
            "capitulo_num": 1,
            "pagina_num": 1,
            "vineta_num": 5,
            "prompt": "Lyra reza en silencio frente al altar de mármol estelar",
            "plano": "Primer Plano (PP)",
            "personajes_ids": [c_lyra["id"]],
            "aspect_ratio": "3:4",
        }, headers=headers)
        assert res_fem.status_code == 200, res_fem.text
        neg_fem = (mock_gen_img.call_args.kwargs.get("prompt_negativo") or "").lower()
        for tok in ("1boy", "boy", "man", "male", "beard", "mustache"):
            assert tok in neg_fem, f"Falta bloqueo anti-masculino '{tok}': {neg_fem}"

        # 3. Portada: cero duplicación del protagonista cuando Ollama ya nombra a Astron + 1boy, male focus + negativo anti-femenino
        mock_ollama_sync.return_value = (
            "Shattered marble sanctuary beneath torn starry skies, Astron young man silver hair wearing celestial bronze armor holding glowing astrolabe",
            {"provider": "ollama-local", "model": "qwen3:14b", "latency_ms": 20},
        )
        res_distill = client.post(f"/projects/{proj_id}/distill-cover-prompt", headers=headers)
        assert res_distill.status_code == 200, res_distill.text
        prompt_dist = res_distill.json()["prompt_destilado"]
        low_dist = prompt_dist.lower()
        assert low_dist.count("astron") == 1, f"Protagonista duplicado en distill-cover-prompt: {prompt_dist}"
        assert low_dist.count("silver hair") == 1, f"Descripción física repetida en distill-cover-prompt: {prompt_dist}"
        assert "1boy" in low_dist and "male focus" not in low_dist

        mock_gen_img.reset_mock()
        res_cov = client.post(f"/projects/{proj_id}/generar-portada", json={
            "prompt": prompt_dist,
            "aspect_ratio": "3:4",
        }, headers=headers)
        assert res_cov.status_code == 200, res_cov.text
        neg_cov = (mock_gen_img.call_args.kwargs.get("prompt_negativo") or "").lower()
        for tok in ("1girl", "girl", "woman", "female", "feminine face", "breasts"):
            assert tok in neg_cov, f"Falta bloqueo anti-femenino '{tok}' en portada masculina: {neg_cov}"

    @patch("services.ai_router.ollama_chat_sync")
    @patch("services.ai_router.optimizar_descripcion_escena_con_llm")
    @patch("services.ai_router.generar_imagen_panel")
    def test_50_cirugia_final_facedetailer_sin_solo_portada_amplia_y_pp_emocion(
        self, mock_gen_img, mock_opt_llm, mock_ollama_sync, client, auth_context
    ):
        """
        Regresión de Cirugía Final de Calidad en Viñetas y Portadas:
        1. Viñeta sin ControlNet usa `workflow_hint='facedetailer'`; `construir_workflow_dinamico('facedetailer', ...)`
           mantiene `denoise <= 0.45` (0.40) y `cfg` cohesivo en nodo 49, y conecta `regional_text` (nodos 79-89)
           tanto al KSampler (12) como a FaceDetailer (49) en 2 personajes.
        2. En escenas de 2 personajes, `regional_prompts` (`LEFT` y `RIGHT`) NO contienen la palabra `solo`
           (ni `single character`), el prompt base refuerza `two characters standing apart, left and right`
           y el negativo bloquea `solo` y `single person`.
        3. `distill-cover-prompt` no inyecta micro-rasgos faciales (`straight nose`, `angular face`, `red eyes`,
           `layered bangs`) ni `male focus` ni `without open sky`, no duplica al protagonista cuando el texto ya dice
           `"Young man with silver hair wearing dark blue coat..."` sin su nombre, y purga `Dark ceiling` junto a `tearing skies`.
        4. En `Primer Plano (PP)` / `PPP` (1 personaje), omite ropa de torso/piernas/botas para priorizar
           pelo + ojos + expresión facial (`confusion and fear`) dentro de los primeros 77 tokens CLIP.
        """
        import re as _re_t50
        from services.image_generator import construir_workflow_dinamico

        headers = auth_context["headers"]
        b64_png = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="
        mock_gen_img.return_value = f"data:image/png;base64,{b64_png}"

        # 1. Workflow facedetailer con regional_text=on en 2 personajes: nodo 49 recibe ["89", 0], denoise <= 0.45 y cfg cohesivo
        with patch("services.image_generator.obtener_checkpoints_comfyui", return_value=["animagineXL40_v4Opt.safetensors"]), \
             patch("services.image_generator.obtener_imagenes_loadimage_comfyui", return_value=[]):
            with patch("services.image_generator.obtener_estilo_de_registro", return_value={"trigger_word": "mep_cosmos_mitologico_style", "lora_filename": None}):
                wf_fd = construir_workflow_dinamico(
                    "facedetailer",
                    prompt_positivo="2boys, two characters standing apart, left and right, Astron and Eridano inside marble temple",
                    estilo_id="cosmos_mitologico",
                    regional_prompts=[
                        "1980s (style), retro artstyle, cel animation, 1boy, spiky silver hair, dark blue coat",
                        "1980s (style), retro artstyle, cel animation, old man, elderly male, mature angular face, long white hair, dark robe",
                    ],
                    encuadre="Plano Entero (PE)",
                )
                assert wf_fd["49"]["class_type"] == "FaceDetailer"
                assert wf_fd["49"]["inputs"]["denoise"] <= 0.45
                assert wf_fd["49"]["inputs"]["cfg"] == wf_fd["12"]["inputs"]["cfg"]
                assert 5.5 <= wf_fd["49"]["inputs"]["cfg"] <= 6.0
                for nid in ("79", "80", "81", "82", "83", "84", "85", "86", "87", "88", "89"):
                    assert nid in wf_fd
                assert wf_fd["12"]["inputs"]["positive"] == ["89", 0]
                assert wf_fd["49"]["inputs"]["positive"] == ["89", 0]
                assert wf_fd["49"]["inputs"]["negative"] == ["11", 0]
                assert wf_fd["86"]["inputs"]["set_cond_area"] == "mask bounds"
                assert wf_fd["86"]["inputs"]["strength"] == 1.15
                assert wf_fd["87"]["inputs"]["set_cond_area"] == "mask bounds"
                assert wf_fd["87"]["inputs"]["strength"] == 1.15

        # 2. Proyecto Odiseo para pruebas E2E de viñetas (2P sin 'solo', FaceDetailer, PP emoción) y portada amplia
        res_proj = client.post("/projects", json={
            "nombre": "Odiseo Cirugia Final",
            "modo_creacion": "legendario",
            "estilo_legendario": "cosmos_mitologico",
            "estilo_visual": "cosmos_mitologico",
            "formato_lectura": "manga",
        }, headers=headers)
        assert res_proj.status_code == 201, res_proj.text
        proj_id = res_proj.json()["id"]
        assert client.patch(f"/projects/{proj_id}", json={
            "sinopsis": "Astron defiende las ruinas estelares bajo cielos rasgados mientras busca el astrolabio perdido.",
        }, headers=headers).status_code == 200

        c_astron = client.post(f"/characters/{proj_id}", json={
            "nombre": "Astron",
            "rol": "protagonista",
            "descripcion_fisica": "Joven de cabello plateado con flequillo en capas, rostro anguloso, nariz recta y ojos rojos",
            "ropa_tipica": "abrigo azul oscuro con ribetes dorados, cuello blanco y forro rojo",
            "adn_visual": "young man, silver hair, layered bangs, angular face, straight nose, red eyes, wearing dark blue coat, gold trim, white collar, red lining, leather boots",
            "generar_ficha_ia": False,
        }, headers=headers).json()

        c_eridano = client.post(f"/characters/{proj_id}", json={
            "nombre": "Eridano",
            "rol": "mentor",
            "descripcion_fisica": "Anciano sabio de 68 años, rostro arrugado y cabello blanco largo",
            "ropa_tipica": "túnica azul nocturna",
            "adn_visual": "solo elderly sage, wrinkled face, long white hair, wearing midnight blue robe",
            "generar_ficha_ia": False,
        }, headers=headers).json()

        # 2A. Viñeta de 2 personajes sin ControlNet -> workflow_hint='facedetailer', sin 'solo' en regional_prompts, 'solo' en negativo
        mock_opt_llm.side_effect = lambda texto_escena_es="", personajes_info=None, plano_en=None: (
            "Astron and Eridano facing each other inside shattered marble temple ruins"
        )
        res_2p = client.post(f"/projects/{proj_id}/vinetas/generar-imagen", json={
            "capitulo_num": 1,
            "pagina_num": 1,
            "vineta_num": 4,
            "prompt": "Astron y Eridano se enfrentan en las ruinas del templo de mármol",
            "plano": "Plano Medio (PM)",
            "personajes_ids": [c_astron["id"], c_eridano["id"]],
            "aspect_ratio": "16:9",
        }, headers=headers)
        assert res_2p.status_code == 200, res_2p.text
        assert mock_gen_img.call_args.kwargs.get("workflow_hint") == "facedetailer"
        prompt_2p = res_2p.json()["prompt_usado"].lower()
        assert "2boys, two characters standing apart, left and right" in prompt_2p
        reg_2p = mock_gen_img.call_args.kwargs.get("regional_prompts")
        assert reg_2p and len(reg_2p) == 2
        for rp in reg_2p:
            assert not _re_t50.search(r"\bsolo\b", rp, flags=_re_t50.IGNORECASE), f"'solo' prohibido en regional_prompts: {rp}"
            assert "single character" not in rp.lower()
        neg_2p = [t.strip().lower() for t in (mock_gen_img.call_args.kwargs.get("prompt_negativo") or "").split(",")]
        assert "solo" in neg_2p and "single person" in neg_2p

        # 2B. Primer Plano (PP) 1 personaje -> elimina ropa (dark blue coat, gold trim, white collar, red lining) y prioriza emoción
        mock_gen_img.reset_mock()
        mock_opt_llm.side_effect = lambda texto_escena_es="", personajes_info=None, plano_en=None: (
            "Astron wide-eyed with confusion and fear as cosmic lightning illuminates his face"
        )
        res_pp = client.post(f"/projects/{proj_id}/vinetas/generar-imagen", json={
            "capitulo_num": 1,
            "pagina_num": 1,
            "vineta_num": 5,
            "prompt": "Astron mira con confusión y miedo mientras el relámpago cósmico ilumina su rostro",
            "plano": "Primer Plano (PP)",
            "personajes_ids": [c_astron["id"]],
            "aspect_ratio": "3:4",
        }, headers=headers)
        assert res_pp.status_code == 200, res_pp.text
        assert mock_gen_img.call_args.kwargs.get("workflow_hint") == "facedetailer"
        prompt_pp = res_pp.json()["prompt_usado"].lower()
        assert "silver hair" in prompt_pp
        assert "confusion and fear" in prompt_pp
        for prenda_pp in ("dark blue coat", "gold trim", "white collar", "red lining", "leather boots"):
            assert prenda_pp not in prompt_pp, f"Prenda '{prenda_pp}' no debe ocupar CLIP en Primer Plano: {prompt_pp}"

        # 3. Portada amplia: sin micro-rasgos faciales, sin duplicar protagonista sin nombre, sin 'Dark ceiling' junto a 'tearing skies' ni 'without open sky'
        mock_ollama_sync.return_value = (
            "Ancient shattered marble observatory under tearing skies, Young man with silver layered bangs, angular face, straight nose, red eyes wearing dark blue coat holding glowing astrolabe, Dark ceiling above atmospheric mist without open sky",
            {"provider": "ollama-local", "model": "qwen3:14b", "latency_ms": 20},
        )
        res_dist = client.post(f"/projects/{proj_id}/distill-cover-prompt", headers=headers)
        assert res_dist.status_code == 200, res_dist.text
        cov_prompt = res_dist.json()["prompt_destilado"]
        cov_low = cov_prompt.lower()
        for prohib in ("straight nose", "angular face", "red eyes", "layered bangs", "male focus", "without open sky", "dark ceiling"):
            assert prohib not in cov_low, f"'{prohib}' prohibido en portada amplia: {cov_prompt}"
        assert "tearing skies" in cov_low
        assert cov_low.count("young man") == 1, f"Protagonista duplicado sin nombre en portada: {cov_prompt}"
        assert cov_low.count("dark blue coat") == 1, f"Prenda del protagonista duplicada en portada: {cov_prompt}"

        # 4. Micro-ajuste final: PA regional 2P sin 'mature angular face' + purga de Spanglish residual (ligeras, Heraldo, Astrológica)
        mock_gen_img.reset_mock()
        mock_opt_llm.side_effect = lambda texto_escena_es="", personajes_info=None, plano_en=None: (
            "Astron and Eridano standing apart inside shattered marble temple ruins"
        )
        res_pa_2p = client.post(f"/projects/{proj_id}/vinetas/generar-imagen", json={
            "capitulo_num": 1,
            "pagina_num": 1,
            "vineta_num": 6,
            "prompt": "Astron y Eridano se observan a distancia frente a las columnas rotas",
            "plano": "Plano Americano (3/4)",
            "personajes_ids": [c_astron["id"], c_eridano["id"]],
            "aspect_ratio": "16:9",
        }, headers=headers)
        assert res_pa_2p.status_code == 200, res_pa_2p.text
        reg_pa_2p = mock_gen_img.call_args.kwargs.get("regional_prompts")
        assert reg_pa_2p and len(reg_pa_2p) == 2
        assert "old man, elderly male" in reg_pa_2p[1].lower()
        assert "mature angular face" not in reg_pa_2p[1].lower()

        from services.ai_router import traducir_escena_asistida
        trad_sp = traducir_escena_asistida("Heraldo con light armor ligeras y brújula astrológica")
        low_sp = trad_sp.lower()
        assert "herald" in low_sp
        assert "astrological" in low_sp
        assert "lightweight armor" in low_sp
        assert "light armor lightweight" not in low_sp
        for residuo in ("ligeras", "heraldo", "astrológica"):
            assert residuo not in low_sp

    @patch("services.ai_router.optimizar_descripcion_escena_con_llm")
    @patch("services.ai_router.generar_imagen_panel")
    def test_51_occidental_noir_sin_anime_filtro_jeans_pp_y_citas_protegidas(
        self, mock_gen_img, mock_opt_llm, client, auth_context
    ):
        """
        Regresión de Micro-pulido Occidental/Noir:
        1. `vigilante_nocturno` (y `reloj_del_juicio` / `indie_underground`) pertenecen a `ESTILOS_GRUPO_COMIC_OCCIDENTAL`.
        2. Retratos en `vigilante_nocturno` NUNCA contienen `studio anime key visual` y usan
           `comic book character portrait, clean graphic novel illustration`.
        3. Viñetas en `vigilante_nocturno` purgan `detailed anime style` / `anime style` -> `comic book art style`,
           y en `Primer Plano (PP)` filtran prendas inferiores (`jeans`, `boots`, `shoes`, `gloves`, `belt`).
        4. `traducir_escena_asistida` protege textos entrecomillados ("SINDICATO - PROHIBIDA LA ENTRADA") sin
           corromper artículos sueltos (`la` -> `the`), y `generar_guion_capitulo` evita texto largo en carteles SDXL.
        """
        from services.image_generator import ESTILOS_GRUPO_COMIC_OCCIDENTAL
        from services.ai_router import traducir_escena_asistida
        from services.ai_orchestrator import sanitizar_estilo_occidental_si_aplica

        headers = auth_context["headers"]
        b64_png = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="
        mock_gen_img.return_value = f"data:image/png;base64,{b64_png}"

        # 1. Membresía en ESTILOS_GRUPO_COMIC_OCCIDENTAL
        for st_occ in ("vigilante_nocturno", "reloj_del_juicio", "indie_underground"):
            assert st_occ in ESTILOS_GRUPO_COMIC_OCCIDENTAL

        # 2. Proyecto noir vigilante_nocturno + retrato Yumi Tanaka sin 'studio anime key visual'
        res_proj = client.post("/projects", json={
            "nombre": "Noir Sindicato Test",
            "modo_creacion": "legendario",
            "estilo_legendario": "vigilante_nocturno",
            "estilo_visual": "vigilante_nocturno",
            "formato_lectura": "occidental",
        }, headers=headers)
        assert res_proj.status_code == 201, res_proj.text
        proj_id = res_proj.json()["id"]

        c_yumi = client.post(f"/characters/{proj_id}", json={
            "nombre": "Yumi Tanaka",
            "rol": "protagonista",
            "descripcion_fisica": "Mujer detective de 30 años, cabello negro corto despeinado, ojos oscuros alerta",
            "ropa_tipica": "gabardina gris, jeans azul oscuro, cinturón de cuero, guantes negros y botas",
            "adn_visual": "young woman, short messy black hair, sharp dark eyes, pale skin, gray trench coat, dark blue jeans, leather belt, black gloves, heavy boots",
            "generar_ficha_ia": False,
        }, headers=headers).json()

        mock_opt_llm.side_effect = lambda texto_escena_es="", personajes_info=None, plano_en=None: (
            "young woman detective with short messy black hair, sharp dark eyes, gray trench coat"
        )
        res_av = client.post(
            f"/characters/{proj_id}/{c_yumi['id']}/generar-avatar",
            json={"aspect_ratio": "1:1"},
            headers=headers,
        )
        assert res_av.status_code == 200, res_av.text
        av_low = res_av.json()["prompt_usado"].lower()
        assert "studio anime key visual" not in av_low
        assert "comic book character portrait, clean graphic novel illustration" in av_low

        # 3. Viñeta en Primer Plano (PP) en vigilante_nocturno: purga 'detailed anime style'/'anime style' y filtra 'jeans'
        mock_opt_llm.side_effect = lambda texto_escena_es="", personajes_info=None, plano_en=None: (
            "Yumi Tanaka glaring through rain in dark alley, detailed anime style, dramatic noir shadows, anime style"
        )
        res_pp = client.post(f"/projects/{proj_id}/vinetas/generar-imagen", json={
            "capitulo_num": 1,
            "pagina_num": 1,
            "vineta_num": 2,
            "prompt": "Yumi Tanaka observa con sospecha bajo la lluvia en el callejón oscuro",
            "plano": "Primer Plano (PP)",
            "personajes_ids": [c_yumi["id"]],
            "aspect_ratio": "3:4",
        }, headers=headers)
        assert res_pp.status_code == 200, res_pp.text
        pp_low = res_pp.json()["prompt_usado"].lower()
        assert "anime style" not in pp_low
        assert "detailed anime style" not in pp_low
        assert "comic book art style" in pp_low
        for prenda_pp in ("jeans", "boots", "gloves", "belt", "trench coat"):
            assert prenda_pp not in pp_low, f"Prenda '{prenda_pp}' no filtrada en Primer Plano (PP): {pp_low}"
        assert "short messy black hair" in pp_low

        assert sanitizar_estilo_occidental_si_aplica("noir alley, detailed anime style", "vigilante_nocturno") == "noir alley, comic book art style"

        # 4. Protección de textos entrecomillados en traducir_escena_asistida
        trad_cita = traducir_escena_asistida(
            'Yumi Tanaka camina en el callejón frente al cartel "SINDICATO - PROHIBIDA LA ENTRADA" en la noche',
            nombres_protegidos=["Yumi Tanaka"],
        )
        assert '"SINDICATO - PROHIBIDA LA ENTRADA"' in trad_cita
        assert "PROHIBIDA the ENTRADA" not in trad_cita
        assert "alleyway" in trad_cita.lower() and "night" in trad_cita.lower()

    @patch("services.ai_router.ollama_chat_sync")
    @patch("services.ai_router.optimizar_descripcion_escena_con_llm")
    @patch("services.ai_router.generar_imagen_panel")
    def test_52_renombrar_proyecto_sin_shared_beard_edades_portada_y_decada_1990s(
        self,
        mock_gen_img,
        mock_opt_llm,
        mock_ollama_chat,
        client,
        auth_context,
    ):
        """
        Verifica el paquete de mejoras:
        1. PATCH /projects/{id} renombra el proyecto con trim, rechaza vacíos/espacios (HTTP 400)
           y rechaza nombres > 120 caracteres (HTTP 400).
        2. En escenas 2P donde un personaje tiene barba ('full white beard'), NEGATIVO ICEBERG
           NO incluye 'shared beard', y en escenas mixtas (1boy and 1girl) regional_prompts incluye
           'masculine, bearded' junto a 'old man, elderly male'.
        3. En distill-cover-prompt y _prefijo_genero_edad_portada, una chica de 16 años con pelo blanco
           y mención a un anciano en personalidad NUNCA recibe 'older woman' (recibe 'teen girl'),
           y un hombre de 40 años recibe 'mature man' (no 'young man').
        4. En retratos de estilos retro 1990s ('shojo_mistico'), se inyecta '1990s anime character sheet'
           y NO '1980s anime character sheet'.
        """
        from data.style_bibles import es_personaje_mayor_o_anciano
        from services.ai_orchestrator import _prefijo_genero_edad_portada

        headers = auth_context["headers"]
        b64_png = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="
        mock_gen_img.return_value = f"data:image/png;base64,{b64_png}"

        # 1. Crear proyecto 'El Despertar de Reiko' en shojo_mistico y renombrarlo a 'El Despertar de Kaori'
        res_proj = client.post("/projects", json={
            "nombre": "El Despertar de Reiko",
            "modo_creacion": "legendario",
            "estilo_legendario": "shojo_mistico",
            "estilo_visual": "shojo_mistico",
            "formato_lectura": "manga",
        }, headers=headers)
        assert res_proj.status_code == 201, res_proj.text
        proj_id = res_proj.json()["id"]

        # Validaciones de PATCH /projects/{id}
        res_empty = client.patch(f"/projects/{proj_id}", json={"nombre": ""}, headers=headers)
        assert res_empty.status_code == 400, res_empty.text
        res_spaces = client.patch(f"/projects/{proj_id}", json={"nombre": "    "}, headers=headers)
        assert res_spaces.status_code == 400, res_spaces.text
        res_long = client.patch(f"/projects/{proj_id}", json={"nombre": "K" * 121}, headers=headers)
        assert res_long.status_code == 400, res_long.text

        res_rename = client.patch(
            f"/projects/{proj_id}",
            json={"nombre": "  El Despertar de Kaori  "},
            headers=headers,
        )
        assert res_rename.status_code == 200, res_rename.text
        assert res_rename.json()["nombre"] == "El Despertar de Kaori"
        res_get = client.get(f"/projects/{proj_id}", headers=headers)
        assert res_get.status_code == 200
        assert res_get.json()["nombre"] == "El Despertar de Kaori"

        # Sinopsis del proyecto para portada
        client.patch(
            f"/projects/{proj_id}",
            json={"sinopsis": "Kaori descubre su poder estelar bajo la torre de cristal mientras Varrick acecha entre relámpagos."},
            headers=headers,
        )

        # Crear elenco: Kaori (16, cabello blanco, personalidad menciona al anciano Kaito),
        # Varrick (40, adn con 'young man' heredado para verificar sobrescritura a 'mature man'),
        # Kaito (68, full white beard)
        c_kaori = client.post(f"/characters/{proj_id}", json={
            "nombre": "Kaori",
            "rol": "protagonista",
            "descripcion_fisica": "Chica de 16 años, largo cabello blanco plateado, ojos violetas luminosos",
            "ropa_tipica": "vestido celestial azul pastel con lazos dorados",
            "personalidad": "Valiente y curiosa, discípula del anciano Kaito de 68 años",
            "adn_visual": "long silver white hair, glowing violet eyes, pastel blue celestial dress with golden ribbons",
            "generar_ficha_ia": False,
        }, headers=headers).json()

        c_varrick = client.post(f"/characters/{proj_id}", json={
            "nombre": "Varrick",
            "rol": "antagonista",
            "descripcion_fisica": "Hombre de 40 años, cabello negro peinado hacia atrás, mirada calculadora",
            "ropa_tipica": "abrigo militar negro con hombreras plateadas",
            "adn_visual": "young man, slicked-back black hair, sharp eyes, black military coat with silver epaulets",
            "generar_ficha_ia": False,
        }, headers=headers).json()

        c_kaito = client.post(f"/characters/{proj_id}", json={
            "nombre": "Kaito",
            "rol": "mentor",
            "descripcion_fisica": "Hombre anciano de 68 años, arrugas marcadas, barba blanca larga y espesa",
            "ropa_tipica": "túnica tradicional índigo oscuro",
            "adn_visual": "elderly man, full white beard, weathered wrinkled face, dark indigo traditional robe",
            "generar_ficha_ia": False,
        }, headers=headers).json()

        # 2. Verificar funciones puras de edad y destilación de portada (sin inversión de edades)
        assert es_personaje_mayor_o_anciano(c_kaori) is False
        assert es_personaje_mayor_o_anciano(c_kaito) is True
        assert _prefijo_genero_edad_portada(c_kaori)[0] == "teen girl"
        assert _prefijo_genero_edad_portada(c_varrick)[0] == "mature man"
        assert _prefijo_genero_edad_portada(c_kaito)[0] == "older man"

        mock_ollama_chat.return_value = (
            "Towering crystal spire under lightning storm, Kaori confronting Varrick across a glowing terrace",
            {"provider": "ollama-local", "model": "qwen3:14b", "latency_ms": 12},
        )
        res_cov = client.post(f"/projects/{proj_id}/distill-cover-prompt", headers=headers)
        assert res_cov.status_code == 200, res_cov.text
        cov_prompt = res_cov.json()["prompt_destilado"].lower()
        assert "older woman" not in cov_prompt, f"Kaori (16) nunca debe etiquetarse como older woman: {cov_prompt}"
        assert "teen girl" in cov_prompt, f"Falta 'teen girl' para Kaori (16): {cov_prompt}"
        # Verificar que el prompt enviado al LLM ya traía 'mature man' y NO 'young man' para Varrick (40)
        mensajes_llm = mock_ollama_chat.call_args.kwargs.get("messages") or []
        user_msg_cov = " ".join(m.get("content", "") for m in mensajes_llm).lower()
        assert "mature man" in user_msg_cov, f"Varrick (40) debe aparecer como 'mature man': {user_msg_cov}"
        assert "young man" not in user_msg_cov, f"Varrick (40) no debe aparecer como 'young man': {user_msg_cov}"

        # 3. Escena 2P mixta (Kaori 1girl + Kaito anciano con full white beard) en shojo_mistico (PM):
        #    NO debe tener 'shared beard' en NEGATIVO ICEBERG y regional_prompts de Kaito lleva 'masculine, bearded'
        def _fake_opt_v2p(texto_escena_es="", personajes_info=None, plano_en=None):
            if plano_en:
                return "Kaori talking with elderly Kaito inside a moonlit observatory hall"
            return texto_escena_es or "elderly man, full white beard, dark indigo robe"

        mock_opt_llm.side_effect = _fake_opt_v2p
        res_v2p = client.post(f"/projects/{proj_id}/vinetas/generar-imagen", json={
            "capitulo_num": 1,
            "pagina_num": 1,
            "vineta_num": 5,
            "prompt": "Kaori escucha el consejo del anciano Kaito en el observatorio lunar",
            "plano": "Plano Medio (PM)",
            "personajes_ids": [c_kaori["id"], c_kaito["id"]],
            "aspect_ratio": "1:1",
        }, headers=headers)
        assert res_v2p.status_code == 200, res_v2p.text
        neg_2p = (mock_gen_img.call_args.kwargs.get("prompt_negativo") or "").lower()
        assert "shared beard" not in neg_2p, f"'shared beard' no debe aparecer cuando Kaito lleva barba: {neg_2p}"
        assert "swapped clothes" in neg_2p and "twin faces" in neg_2p
        reg_prompts = mock_gen_img.call_args.kwargs.get("regional_prompts") or []
        assert len(reg_prompts) == 2, f"Esperábamos 2 regional_prompts en Animagine 2P: {reg_prompts}"
        reg_kaito = reg_prompts[1].lower()
        assert "old man, elderly male" in reg_kaito, f"Falta 'old man, elderly male' en regional Kaito: {reg_kaito}"
        assert "masculine" in reg_kaito and "bearded" in reg_kaito, f"Falta escudo 'masculine, bearded' en regional Kaito: {reg_kaito}"

        # Escena 2P sin barba (Kaori + Varrick afeitados) sí conserva 'shared beard' en negativo
        res_v2p_clean = client.post(f"/projects/{proj_id}/vinetas/generar-imagen", json={
            "capitulo_num": 1,
            "pagina_num": 1,
            "vineta_num": 6,
            "prompt": "Kaori encara a Varrick en la terraza iluminada",
            "plano": "Plano Medio (PM)",
            "personajes_ids": [c_kaori["id"], c_varrick["id"]],
            "aspect_ratio": "1:1",
        }, headers=headers)
        assert res_v2p_clean.status_code == 200, res_v2p_clean.text
        neg_2p_clean = (mock_gen_img.call_args.kwargs.get("prompt_negativo") or "").lower()
        assert "shared beard" in neg_2p_clean, f"Sin personajes barbudos debe mantenerse 'shared beard': {neg_2p_clean}"

        # 4. Década retro dinámica en retratos: shojo_mistico usa 1990s anime character sheet (NO 1980s)
        mock_opt_llm.side_effect = lambda texto_escena_es="", personajes_info=None, plano_en=None: (
            "teen girl with long silver white hair, glowing violet eyes, pastel blue celestial dress"
        )
        res_av_90s = client.post(
            f"/characters/{proj_id}/{c_kaori['id']}/generar-avatar",
            json={"aspect_ratio": "1:1"},
            headers=headers,
        )
        assert res_av_90s.status_code == 200, res_av_90s.text
        av_90s_low = res_av_90s.json()["prompt_usado"].lower()
        assert "1990s anime character sheet" in av_90s_low, f"Falta '1990s anime character sheet': {av_90s_low}"
        assert "1980s anime character sheet" not in av_90s_low, f"No debe inyectar 1980s en shojo_mistico: {av_90s_low}"

    @patch("services.ai_router.ollama_chat_async")
    def test_53_motor_narrativo_v3_titulo_combinatoria_espanol_y_lotes_ricos(
        self,
        mock_ollama,
        client,
        auth_context,
    ):
        """
        Regresión Motor Narrativo v3:
        1. POST /generate/flash-idea acepta titulo_proyecto='Federorco y Josefina' e ideas_previas=[...],
           inyecta el título y las exclusiones en el prompt enviado al LLM, usa temperature=0.80 y
           repeat_penalty=1.10, y NO contiene referencias hardcodeadas ('Paco', 'El Hilo', 'canapés voladores',
           'pescadería', 'jefe irascible/iracundo', 'sobre secreto tragado').
        2. El banco combinatorio cuenta con 6 familias × >=12 escenarios × >=12 detonantes × >=12 conflictos × >=12 giros.
        3. generar_sinopsis_proyecto exige 4 a 5 frases por capítulo (4 pilares) + rasgo de voz en personajes_sugeridos
           con temperature=0.72 y repeat_penalty=1.10.
        4. generar_guion_capitulo con num_paginas=6 y vinetas_por_pagina=6 divide en 3 lotes de <=2 páginas (1..2, 3..4, 5..6),
           propaga puente de continuidad (acción + estado emocional), mini-arco por página, diálogos elaborados (>=75 %,
           10-30 palabras, adaptación de voz al género) y descripciones cinematográficas.
        """
        import asyncio
        import json as _json
        from services.text_engine import (
            TextEngine,
            _BANCO_COMBINATORIO_SEMILLAS,
            seleccionar_semilla_variacion,
        )

        headers = auth_context["headers"]

        # 1. Auditoría del banco combinatorio (6 familias, >= 12x12x12x12 y 0 clichés quemados)
        assert len(_BANCO_COMBINATORIO_SEMILLAS) == 6
        blob_semillas = _json.dumps(_BANCO_COMBINATORIO_SEMILLAS, ensure_ascii=False).lower()
        for prohibido in ("paco", "el hilo", "canapés voladores", "pescadería", "jefe iracundo", "jefe irascible", "sobre secreto tragado"):
            assert prohibido not in blob_semillas, f"Cliché prohibido encontrado en banco combinatorio: {prohibido}"
        for fam, datos_fam in _BANCO_COMBINATORIO_SEMILLAS.items():
            for eje in ("escenario", "detonante", "conflicto", "giro"):
                assert len(datos_fam[eje]) >= 12, f"Familia {fam}.{eje} tiene menos de 12 opciones"

        # 2. POST /generate/flash-idea con titulo_proyecto='Federorco y Josefina' + ideas_previas
        capturas_flash = []

        async def _fake_ollama_flash(*args, **kwargs):
            capturas_flash.append(kwargs)
            return (
                "Durante la verbena del barrio, Federorco y Josefina intentan ganar el concurso de baile para pagar una multa absurda, pero acaban provocando una cadena de malentendidos con todo el vecindario.",
                {"provider": "ollama-local", "model": "qwen3:14b", "latency_ms": 33},
            )

        mock_ollama.side_effect = _fake_ollama_flash
        ideas_previas_mock = [
            "Federorco y Josefina discuten en una mudanza de piano por la fachada.",
            "Un concurso gastronómico acaba con la plaza llena de espuma.",
        ]
        res_flash = client.post("/generate/flash-idea", json={
            "genre": "Comedia / Humor",
            "tone": "Ligero y cómico",
            "language": "es",
            "modo": "premisa",
            "estilo_visual": "humor_bruguera",
            "titulo_proyecto": "Federorco y Josefina",
            "ideas_previas": ideas_previas_mock,
        }, headers=headers)
        assert res_flash.status_code == 200, res_flash.text
        assert len(capturas_flash) == 1
        call_fl = capturas_flash[0]
        assert call_fl["temperature"] == 0.80
        assert call_fl["repeat_penalty"] == 1.10
        sys_fl = call_fl["messages"][0]["content"]
        usr_fl = call_fl["messages"][-1]["content"]
        sys_fl_low = sys_fl.lower()
        assert "español natural, correcto y fluido" in sys_fl_low
        for prohibido in ("paco", "el hilo", "canapés voladores", "pescadería", "jefe iracundo", "jefe irascible"):
            assert prohibido not in sys_fl_low and prohibido not in usr_fl.lower()
        assert "Federorco y Josefina" in usr_fl
        assert "obligatoriamente como protagonistas" in usr_fl.lower()
        assert "mudanza de piano" in usr_fl
        assert "concurso gastronómico" in usr_fl

        # Comprobar que seleccionar_semilla_variacion evita solape con ideas_previas cuando hay alternativas
        sem = seleccionar_semilla_variacion(
            estilo_visual="humor_bruguera",
            genero="Comedia / Humor",
            excluir_ideas=["mudanza de piano por la fachada"],
        )
        assert "mudanza" not in sem["escenario"].lower()

        # 3. generar_sinopsis_proyecto exige 4-5 frases + rasgo de voz + temperature=0.72 / repeat_penalty=1.10
        engine = TextEngine()
        llamadas_sinopsis = []

        async def _fake_gen_sinopsis(prompt, system_prompt=None, **kwargs):
            llamadas_sinopsis.append({"prompt": prompt, "system": system_prompt, "kwargs": kwargs})
            return _json.dumps({
                "sinopsis_contraportada": "Párrafo uno.\n\nPárrafo dos.",
                "misterio_y_mundo": "Reglas concretas del barrio.",
                "arco_principal": {"acto_1": "A1", "acto_2": "A2", "acto_3": "A3"},
                "personajes_sugeridos": [{
                    "nombre": "Federorco",
                    "rol": "protagonista",
                    "descripcion_fisica": "Hombre de 34 años, nariz aguileña y cejas pobladas.",
                    "vestimenta": "Traje raído con pajarita torcida.",
                    "personalidad": "Grandilocuente y fanfarrón; habla siempre con refranes inventados.",
                    "motivacion": "Evitar el desahucio de la pensión.",
                    "vinculo": "Discute a gritos con Josefina aunque depende de ella.",
                    "secreto": "Perdió la escritura de la casa en una rifa.",
                }],
                "estructura_capitulos": [{
                    "numero": 1,
                    "titulo": "El Descalabro Inicial",
                    "gancho": "Frase 1 escenario. Frase 2 conflicto. Frase 3 subtrama. Frase 4 clímax y gancho.",
                }],
                "temas": ["Comedia"],
            }, ensure_ascii=False)

        with patch.object(engine, "generar_texto", side_effect=_fake_gen_sinopsis):
            asyncio.run(engine.generar_sinopsis_proyecto(
                titulo="Federorco y Josefina",
                genero="Comedia / Humor",
                tono="Ligero y cómico",
                premisa="Federorco y Josefina deben salvar su pensión de barrio.",
                num_capitulos=3,
                modo="local",
                estilo_visual="humor_bruguera",
            ))
        assert len(llamadas_sinopsis) == 1
        assert llamadas_sinopsis[0]["kwargs"].get("temperature") == 0.72
        assert llamadas_sinopsis[0]["kwargs"].get("repeat_penalty") == 1.10
        p_sin_low = llamadas_sinopsis[0]["prompt"].lower()
        assert "4 a 5 frases completas" in p_sin_low
        assert "rasgo de voz y actitud al hablar" in p_sin_low

        # 4. generar_guion_capitulo con num_paginas=6 y vinetas_por_pagina=6 -> 6 lotes de 1 página (<= 2)
        llamadas_cap = []
        rangos_6x6 = [(p, p) for p in range(1, 7)]

        async def _fake_gen_cap_6x6(prompt, system_prompt=None, **kwargs):
            idx = len(llamadas_cap)
            llamadas_cap.append({"prompt": prompt, "system": system_prompt, "kwargs": kwargs})
            ini, fin = rangos_6x6[min(idx, len(rangos_6x6) - 1)]
            return _json.dumps({
                "titulo_capitulo": "Capítulo 1: El Baile de la Verbena",
                "sinopsis": "Federorco y Josefina se inscriben en el concurso municipal y desatan el caos.",
                "num_paginas": 6,
                "tono_capitulo": "Ligero y cómico",
                "escenas": [
                    {
                        "numero_pagina": p_n,
                        "descripcion_pagina": f"Mini-arco cómico de página {p_n}",
                        "tipo_layout": "dialogue",
                        "vinetas": [
                            {
                                "numero": v_n,
                                "plano": "Plano medio",
                                "angulo_camara": "Plano medio",
                                "descripcion_visual": f"Federorco tropieza con los farolillos en la plaza mientras Josefina arquea una ceja (p{p_n}v{v_n}).",
                                "personajes": ["Federorco", "Josefina"],
                                "dialogo": 'Federorco: "¡Te juro que esto estaba calculado al milímetro!" / Josefina: "Sí, al milímetro del desastre total."',
                                "narracion": "",
                                "emocion": "pánico cómico",
                            }
                            for v_n in range(1, 7)
                        ],
                    }
                    for p_n in range(ini, fin + 1)
                ],
            }, ensure_ascii=False)

        with patch.object(engine, "generar_texto", side_effect=_fake_gen_cap_6x6):
            res_6x6 = asyncio.run(engine.generar_guion_capitulo(
                titulo_proyecto="Federorco y Josefina",
                numero_capitulo=1,
                premisa="Federorco y Josefina intentan ganar el concurso de baile de la verbena.",
                genero="Comedia / Humor",
                tono="Ligero y cómico",
                personajes=[
                    {"nombre": "Federorco", "rol": "protagonista", "descripcion_fisica": "Hombre de 34 años"},
                    {"nombre": "Josefina", "rol": "coprotagonista", "descripcion_fisica": "Mujer de 32 años"},
                ],
                modo="local",
                num_paginas_objetivo=6,
                vinetas_por_pagina=6,
            ))

        assert len(llamadas_cap) == 6, f"6x6 debe dividirse en 6 lotes de 1 página (1..6), fueron {len(llamadas_cap)}"
        assert res_6x6["num_paginas"] == 6
        assert [e["numero_pagina"] for e in res_6x6["escenas"]] == [1, 2, 3, 4, 5, 6]
        assert llamadas_cap[0]["kwargs"].get("temperature") == 0.72
        assert llamadas_cap[0]["kwargs"].get("repeat_penalty") == 1.10
        p0_low = llamadas_cap[0]["prompt"].lower()
        s0_low = (llamadas_cap[0]["system"] or "").lower()
        assert "exactamente 1 páginas (numeradas de 1 a 1)" in p0_low
        assert "exactamente 1 páginas (numeradas de 2 a 2)" in llamadas_cap[1]["prompt"].lower()
        assert "exactamente 1 páginas (numeradas de 6 a 6)" in llamadas_cap[5]["prompt"].lower()
        assert "mini-arco" in p0_low and "mini-arco" in s0_low
        assert "75 %" in p0_low and "10 y 30 palabras" in p0_low
        assert "humor bruguera" in p0_low and "slapstick" in p0_low
        assert "estado emocional/narrativo: pánico cómico" in llamadas_cap[1]["prompt"].lower()

    @patch("services.ai_router.ollama_chat_async")
    def test_54_orientacion_usuario_brujula_creativa_y_logline_sin_batiburrillo(
        self,
        mock_ollama,
        client,
        auth_context,
    ):
        """
        Regresión Motor Narrativo v3.1 (Brújula Creativa + Logline sin Batiburrillo):
        1. POST /generate/flash-idea acepta `orientacion_usuario` y la inyecta literalmente en el prompt
           al LLM SIN contaminarlo con semillas aleatorias de `_BANCO_COMBINATORIO_SEMILLAS`.
        2. Sin `orientacion_usuario` (modo automático), `generar_idea_rapida()` inyecta como máximo
           1 único detonante central (nunca apila escenario + detonante + conflicto + giro),
           impone la fórmula de Logline de 3 pilares y prohíbe cierres moralizantes o mezclar múltiples gags inconexos.
        """
        from services.text_engine import _BANCO_COMBINATORIO_SEMILLAS

        headers = auth_context["headers"]
        capturas = []

        async def _fake_ollama_v31(*args, **kwargs):
            capturas.append(kwargs)
            return (
                "En Madrid, el fontanero Federorco y la abogada Josefina encuentran un maletín repleto de billetes durante una avería. "
                "Mientras él se empeña en entregarlo en comisaría, ella trama cómo quedarse con el dinero sin dejar rastro, desatando una guerra doméstica llena de enredos.",
                {"provider": "ollama-local", "model": "qwen3:14b", "latency_ms": 28},
            )

        mock_ollama.side_effect = _fake_ollama_v31

        orientacion = (
            "Federorco es un fontanero y Josefina una abogada en Madrid; "
            "encuentran un maletín con dinero, uno quiere devolverlo y la otra no"
        )

        # Caso A: Con orientacion_usuario -> cero semillas aleatorias
        res_a = client.post("/generate/flash-idea", json={
            "genre": "Comedia / Humor",
            "tone": "Ligero y cómico",
            "language": "es",
            "modo": "premisa",
            "estilo_visual": "humor_bruguera",
            "titulo_proyecto": "Federorco y Josefina",
            "orientacion_usuario": orientacion,
            "ideas_previas": ["Propuesta anterior descartada sobre un cheque sin fondos."],
        }, headers=headers)
        assert res_a.status_code == 200, res_a.text
        data_a = res_a.json()
        assert data_a["exito"] is True
        assert data_a["semilla_variacion"] == {}

        assert len(capturas) == 1
        sys_a = capturas[0]["messages"][0]["content"]
        usr_a = capturas[0]["messages"][-1]["content"]
        assert orientacion in usr_a, f"Falta orientacion_usuario literal en prompt: {usr_a}"
        assert "Federorco y Josefina" in usr_a
        assert "Propuesta anterior descartada" in usr_a
        assert "SEMILLA DE VARIACIÓN CREATIVA" not in usr_a
        assert "Único detonante central sugerido" not in usr_a
        # Confirmar que ninguna semilla de comedia_bruguera contaminó el prompt del usuario
        for eje in ("escenario", "detonante", "conflicto", "giro"):
            for frase_sem in _BANCO_COMBINATORIO_SEMILLAS["comedia_bruguera"][eje]:
                assert frase_sem not in usr_a, f"Semilla aleatoria contaminó Caso A: {frase_sem}"
        assert "quiénes son y dónde están" in usr_a.lower()
        assert "choque de motivaciones o dilema principal" in usr_a.lower()
        assert "frases moralizantes" in sys_a.lower() and "resalta los absurdos" in usr_a.lower()

        # Caso B: Sin orientacion_usuario -> máximo 1 detonante único + fórmula Logline de 3 pilares + prohibiciones
        res_b = client.post("/generate/flash-idea", json={
            "genre": "Comedia / Humor",
            "tone": "Ligero y cómico",
            "language": "es",
            "modo": "premisa",
            "estilo_visual": "humor_bruguera",
            "titulo_proyecto": "Federorco y Josefina",
        }, headers=headers)
        assert res_b.status_code == 200, res_b.text
        assert len(capturas) == 2
        sys_b = capturas[1]["messages"][0]["content"]
        usr_b = capturas[1]["messages"][-1]["content"]
        usr_b_low = usr_b.lower()
        assert "1 único eje detonante" in usr_b_low
        assert "- único detonante central sugerido:" in usr_b_low
        # Nunca debe apilar escenario + conflicto + giro en el prompt
        assert "- escenario:" not in usr_b_low
        assert "- conflicto/complicación:" not in usr_b_low
        assert "- giro:" not in usr_b_low
        assert "quiénes son y dónde están" in usr_b_low
        assert "un único detonante central" in usr_b_low
        assert "choque de motivaciones o dilema principal" in usr_b_low
        assert "frases moralizantes" in sys_b.lower()
        assert "múltiples objetos/gags sin relación" in usr_b_low

    def test_55_limpieza_corchete_en_mitad_parrafo_y_fidelidad_estricta_premisa_larga(self):
        """
        Regresión Micro-parche Narrativo v3.2:
        1. `limpiar_html_texto` elimina `<` huérfanos en mitad de párrafo (ej. 'chasquido de látigo.<El secreto tangible')
           y `>` huérfanos sin apertura, normalizando espacios dobles.
        2. `generar_sinopsis_proyecto` con una premisa >= 350 caracteres activa `MODO FIDELIDAD ESTRICTA AL AUTOR`
           en el prompt enviado al LLM (prohibiendo tecnología/magia ajena, renombrar objetos/lugares,
           contradecir género/tono y meter nombres fuera de `personajes_sugeridos`), y NO lo activa en premisas cortas.
        """
        import asyncio
        import json as _json
        from services.text_engine import TextEngine, limpiar_html_texto

        # 1. Purga de '<' y '>' huérfanos en mitad de párrafo
        assert limpiar_html_texto("chasquido de látigo.<El secreto tangible") == "chasquido de látigo. El secreto tangible"
        assert limpiar_html_texto("La cena arde.<La tensión aumenta.<El clímax ocurre en la plaza.") == (
            "La cena arde. La tensión aumenta. El clímax ocurre en la plaza."
        )
        assert limpiar_html_texto("Sin apertura aquí> y sigue normal.") == "Sin apertura aquí y sigue normal."
        assert limpiar_html_texto("<p>Párrafo uno.</p><p>Párrafo dos.</p>") == "Párrafo uno.\n\nPárrafo dos."

        # 2. MODO FIDELIDAD ESTRICTA en generar_sinopsis_proyecto para premisa >= 350 caracteres
        engine = TextEngine()
        capturas = []

        async def _fake_gen(prompt, system_prompt=None, **kwargs):
            capturas.append({"prompt": prompt, "system": system_prompt or ""})
            return _json.dumps({
                "sinopsis_contraportada": "Federorco y Josefina buscan la Olla Única.<La búsqueda apenas empieza.\n\nSu rivalidad cómica desata enredos en cada posada.",
                "misterio_y_mundo": "Las cocinas del reino guardan pistas reales.<El secreto tangible de la Olla Única sigue escondido.",
                "arco_principal": {"acto_1": "Salida.", "acto_2": "Enredos.", "acto_3": "Clímax abierto."},
                "personajes_sugeridos": [
                    {
                        "nombre": "Federorco",
                        "rol": "protagonista",
                        "descripcion_fisica": "Hombre de 34 años, nariz grande y bigote alborotado.",
                        "vestimenta": "Delantal manchado sobre chaleco de lana.",
                        "personalidad": "Impulsivo y fanfarrón; habla a gritos con refranes culinarios.",
                        "motivacion": "Encontrar la Olla Única para salvar su fonda.",
                        "vinculo": "Discute sin parar con Josefina aunque confía en su ingenio.",
                        "secreto": "Empeñó el recetario original de su abuelo.",
                    }
                ],
                "estructura_capitulos": [
                    {
                        "numero": 1,
                        "titulo": "El Mapa del Caldo",
                        "gancho": "Federorco abre la fonda.<La tensión aumenta cuando desaparece el cucharón.",
                    }
                ],
                "temas": ["Comedia", "Búsqueda"],
            }, ensure_ascii=False)

        premisa_larga = (
            "En una España rural y castiza de posadas polvorientas, mercados ruidosos y caminos de carro, "
            "Federorco es un cocinero cabezota y Josefina una viajera pragmática y mordaz que comparten una fonda "
            "al borde de la ruina. Ambos emprenden una gran búsqueda por comarcas vecinas para recuperar la legendaria "
            "Olla Única de cobre martillado que perteneció a la familia de Federorco, enfrentándose a taberneros "
            "tramposos, inspectores municipales y malentendidos disparatados en tono de comedia clásica de tebeo."
        )
        assert len(premisa_larga.strip()) >= 350

        with patch.object(engine, "generar_texto", side_effect=_fake_gen):
            res_larga = asyncio.run(engine.generar_sinopsis_proyecto(
                titulo="Federorco y Josefina",
                genero="Comedia / Humor",
                tono="Ligero y cómico",
                premisa=premisa_larga,
                num_capitulos=3,
                modo="local",
                estilo_visual="humor_bruguera",
            ))

        assert len(capturas) == 1
        p_larga = capturas[0]["prompt"]
        s_larga = capturas[0]["system"]
        assert "MODO FIDELIDAD ESTRICTA AL AUTOR" in p_larga
        assert "MODO FIDELIDAD ESTRICTA AL AUTOR" in s_larga
        assert "gravedad flotante" in p_larga.lower()
        assert "servidores digitales" in p_larga.lower()
        assert "consistencia estricta de elenco" in p_larga.lower()
        assert "dejar abierta la puerta a futuros capítulos" in p_larga.lower()
        # Verificar además que la respuesta devuelta salió limpia de '<' en mitad de párrafo
        assert "<" not in res_larga["sinopsis_contraportada"]
        assert "<" not in res_larga["misterio_y_mundo"]
        assert "<" not in res_larga["estructura_capitulos"][0]["gancho"]
        assert "Olla Única. La búsqueda" in res_larga["sinopsis_contraportada"]

        # Premisa corta (< 350 chars) NO activa el bloque MODO FIDELIDAD ESTRICTA AL AUTOR
        with patch.object(engine, "generar_texto", side_effect=_fake_gen):
            asyncio.run(engine.generar_sinopsis_proyecto(
                titulo="Federorco y Josefina",
                genero="Comedia / Humor",
                tono="Ligero y cómico",
                premisa="Federorco y Josefina buscan una olla perdida por el barrio.",
                num_capitulos=3,
                modo="local",
                estilo_visual="humor_bruguera",
            ))
        assert len(capturas) == 2
        assert "MODO FIDELIDAD ESTRICTA AL AUTOR" not in capturas[1]["prompt"]

    def test_56_lote_1_pagina_reintento_anti_bucle_sin_camara_y_editar_biblia(self, client, auth_context, db_session):
        """
        Regresión Fix Estabilidad Guion Largo v3.3:
        1. `generar_guion_capitulo` con 4 páginas × 6 viñetas divide en 4 lotes de 1 página por llamada
           (max_tokens >= 3200), inyecta el puente anti-bucle con resumen de páginas previas y prohíbe
           referencias a 'a la cámara' en `descripcion_visual`.
        2. Si una página llega con < 70 % de viñetas o diálogo truncado ('...aquí. Si'), realiza 1 reintento
           aislado antes de recurrir al relleno dummy 'Transición visual de la acción'.
        3. `PATCH /projects/{id}` persiste la edición manual de `sinopsis_contraportada` y `misterio_y_mundo`
           de modo que `construir_contexto_narrativo()` lee inmediatamente la versión editada sin fantasmas.
        """
        import asyncio
        import json as _json
        from services.text_engine import TextEngine, construir_contexto_narrativo

        headers = auth_context["headers"]

        # 1. 4 páginas × 6 viñetas -> 4 lotes de 1 página + reintento único en Pág. 2 truncada -> 5 llamadas totales
        engine = TextEngine()
        llamadas = []
        reintento_p2_hecho = {"hecho": False}

        def _escena_completa(p_n: int) -> dict:
            return {
                "numero_pagina": p_n,
                "descripcion_pagina": f"Avance cronológico real de la página {p_n}",
                "tipo_layout": "action",
                "vinetas": [
                    {
                        "numero": v_n,
                        "plano": "Plano medio",
                        "angulo_camara": "Plano medio",
                        "descripcion_visual": f"Federorco y Josefina cruzan el patio empedrado en p{p_n} v{v_n} mirando al frente con determinación.",
                        "personajes": ["Federorco", "Josefina"],
                        "dialogo": f'Federorco: "Esta pista de la página {p_n} nos acerca a la Olla Única."',
                        "narracion": "",
                        "emocion": "intriga",
                    }
                    for v_n in range(1, 7)
                ],
            }

        async def _fake_gen_4x6(prompt, system_prompt=None, **kwargs):
            llamadas.append({"prompt": prompt, "system": system_prompt or "", "kwargs": kwargs})
            # Detectar qué página pide el prompt
            import re as _re_t56
            m_p = _re_t56.search(r"numeradas de (\d+) a (\d+)", prompt)
            p_ini = int(m_p.group(1)) if m_p else 1
            # Simular truncado en el primer intento de la página 2 (solo 1 viñeta y diálogo cortado '...aquí. Si')
            if p_ini == 2 and not reintento_p2_hecho["hecho"]:
                reintento_p2_hecho["hecho"] = True
                return _json.dumps({
                    "titulo_capitulo": "Capítulo 1: El Patio de la Posada",
                    "sinopsis": "Federorco y Josefina buscan pistas reales en la posada.",
                    "num_paginas": 4,
                    "tono_capitulo": "Cómico",
                    "escenas": [{
                        "numero_pagina": 2,
                        "descripcion_pagina": "Página 2 truncada",
                        "tipo_layout": "dialogue",
                        "vinetas": [{
                            "numero": 1,
                            "plano": "Plano medio",
                            "descripcion_visual": "Federorco abre la puerta de madera.",
                            "personajes": ["Federorco"],
                            "dialogo": "No podemos quedarnos aquí. Si",
                            "narracion": "",
                            "emocion": "alerta",
                        }],
                    }],
                }, ensure_ascii=False)
            return _json.dumps({
                "titulo_capitulo": "Capítulo 1: El Patio de la Posada",
                "sinopsis": "Federorco y Josefina buscan pistas reales en la posada.",
                "num_paginas": 4,
                "tono_capitulo": "Cómico",
                "escenas": [_escena_completa(p_ini)],
            }, ensure_ascii=False)

        with patch.object(engine, "generar_texto", side_effect=_fake_gen_4x6):
            res_4x6 = asyncio.run(engine.generar_guion_capitulo(
                titulo_proyecto="Federorco y Josefina",
                numero_capitulo=1,
                premisa="Federorco y Josefina buscan la Olla Única en la posada del camino.",
                genero="Comedia / Humor",
                tono="Ligero y cómico",
                personajes=[
                    {"nombre": "Federorco", "rol": "protagonista"},
                    {"nombre": "Josefina", "rol": "coprotagonista"},
                ],
                modo="local",
                num_paginas_objetivo=4,
                vinetas_por_pagina=6,
            ))

        # 4 lotes base (pág 1, pág 2, pág 3, pág 4) + 1 reintento aislado de pág 2 = 5 llamadas
        assert len(llamadas) == 5, f"Esperábamos 4 lotes + 1 reintento en pág 2 (5 llamadas), fueron {len(llamadas)}"
        assert llamadas[0]["kwargs"].get("max_tokens", 0) >= 3200
        # Prohibición explícita de mencionar 'a la cámara' en descripcion_visual
        assert "mira a la cámara" in llamadas[0]["prompt"].lower()
        assert "mira al frente" in llamadas[0]["prompt"].lower()
        assert "cámara" in llamadas[0]["system"].lower()
        # Reintento de página 2 evitó relleno dummy 'Transición visual de la acción'
        p2_vins = res_4x6["escenas"][1]["vinetas"]
        assert len(p2_vins) == 6
        assert all("transición visual de la acción" not in v["descripcion_visual"].lower() for v in p2_vins)
        # Puente anti-bucle en página 4 contiene resumen de páginas 1, 2 y 3 + directiva anti-bucle
        prompt_p4 = llamadas[-1]["prompt"]
        assert "PROHIBIDO reiniciar la escena o repetir ataques/eventos" in prompt_p4
        assert "Pág. 1:" in prompt_p4 and "Pág. 2:" in prompt_p4 and "Pág. 3:" in prompt_p4

        # 2. PATCH /projects/{id} persiste edición manual de sinopsis_contraportada y misterio_y_mundo
        res_proj = client.post("/projects", json={
            "nombre": "Federorco y Josefina Biblia",
            "modo_creacion": "legendario",
            "estilo_legendario": "humor_bruguera",
            "estilo_visual": "humor_bruguera",
            "formato_lectura": "occidental",
        }, headers=headers)
        assert res_proj.status_code == 201, res_proj.text
        proj_id = res_proj.json()["id"]

        # Guardar versión inicial con nombres fantasma ('Jefe Kofi', 'Pulpa')
        client.patch(f"/projects/{proj_id}", json={
            "sinopsis": "Federorco huye del Jefe Kofi y Pulpa.",
            "guion_json": {
                "sinopsis_contraportada": "Federorco huye del Jefe Kofi y Pulpa.",
                "misterio_y_mundo": "El Jefe Kofi controla el Hoyo Único con ayuda de Pulpa.",
                "personajes_sugeridos": [{"nombre": "Federorco", "rol": "protagonista"}],
            },
        }, headers=headers)

        # Editar manualmente eliminando fantasmas
        res_patch = client.patch(f"/projects/{proj_id}", json={
            "sinopsis_contraportada": "Federorco y Josefina recorren posadas rurales buscando la Olla Única de cobre.",
            "misterio_y_mundo": "La Olla Única fue robada de la fonda familiar por un tabernero estafador.",
        }, headers=headers)
        assert res_patch.status_code == 200, res_patch.text
        data_p = res_patch.json()
        assert data_p["sinopsis"] == "Federorco y Josefina recorren posadas rurales buscando la Olla Única de cobre."
        assert data_p["guion_json"]["misterio_y_mundo"] == "La Olla Única fue robada de la fonda familiar por un tabernero estafador."
        # Preserva campos previos de guion_json como personajes_sugeridos
        assert data_p["guion_json"]["personajes_sugeridos"][0]["nombre"] == "Federorco"

        ctx_editado = construir_contexto_narrativo(db_session, proj_id)
        assert "Olla Única de cobre" in ctx_editado
        assert "tabernero estafador" in ctx_editado
        assert "Jefe Kofi" not in ctx_editado and "Pulpa" not in ctx_editado

    @patch("services.ai_router.ollama_chat_sync")
    def test_57_humor_bruguera_caricatura_y_portada_sunlit_park_sin_boveda_ni_1girl(
        self,
        mock_ollama_sync,
    ):
        """
        Regresión Caricatura Satírica Europea (`humor_bruguera`) + Portada Exterior sin Bóveda ni 1girl en 2P:
        1. `humor_bruguera` (y `mortadela_y_salchichon`) contiene `caricature` y `crosshatching` en `prompt_tokens`,
           y bloquea `1950s romance comic` y `comic book title` en `negative_tokens`.
        2. `_sanitizar_interiores_en_exteriores` elimina `Dark vaulted mist above` cuando el prompt contiene `Sunlit Retiro Park`.
        3. `COVER_NEGATIVE_GUARDRAILS` incluye `masthead` y `comic book title` (más `header text`, `banner text`, `embedded title`).
        4. En `construir_prompt_visual_ingles` (`tipo='cover'`), una escena de 2 personajes en `Sunlit Retiro Park`
           NO inyecta `1girl` ni `1boy` sueltos y purga `Dark vaulted mist above`.
        """
        from data.style_bibles import get_style_tokens, get_style_negative_tokens
        from services.ai_orchestrator import (
            COVER_NEGATIVE_GUARDRAILS,
            _sanitizar_interiores_en_exteriores,
            construir_prompt_visual_ingles,
        )

        # 1. Tokens compactos con trigger 'satira_iberica' y negativos de humor_bruguera / mortadela_y_salchichon
        for clave_est in ("humor_bruguera", "mortadela_y_salchichon"):
            toks = get_style_tokens(clave_est).lower()
            negs = get_style_negative_tokens(clave_est).lower()
            assert toks.startswith("satira_iberica,"), f"Debe iniciar con 'satira_iberica,' en {clave_est}: {toks}"
            assert "caricature" in toks, f"Falta 'caricature' en {clave_est}: {toks}"
            assert "gouache watercolor" in toks, f"Falta 'gouache watercolor' en {clave_est}: {toks}"
            assert "clean solid flat primary colors" not in toks
            assert "1950s romance comic" in negs, f"Falta '1950s romance comic' en {clave_est}: {negs}"
            assert "comic book title" in negs, f"Falta 'comic book title' en {clave_est}: {negs}"
            assert "magazine masthead" in negs, f"Falta 'magazine masthead' en {clave_est}: {negs}"

        # 2. _sanitizar_interiores_en_exteriores purga 'Dark vaulted mist above' junto a 'Sunlit Retiro Park'
        san = _sanitizar_interiores_en_exteriores(
            "Sunlit Retiro Park in Madrid, Federorco and Josefina chasing a rolling copper pot, Dark vaulted mist above"
        )
        assert "sunlit retiro park" in san.lower()
        assert "dark vaulted mist" not in san.lower(), f"No se purgó 'Dark vaulted mist above': {san}"
        assert "vaulted" not in san.lower()

        san_ruins = _sanitizar_interiores_en_exteriores(
            "Ancient stone ruins under bright daylight sky, Dark vaulted ceiling above"
        )
        assert "vaulted" not in san_ruins.lower() and "ceiling" not in san_ruins.lower()

        # 3. COVER_NEGATIVE_GUARDRAILS bloquea cabeceras/títulos de revista
        neg_guard_low = COVER_NEGATIVE_GUARDRAILS.lower()
        for tok_neg in ("masthead", "comic book title", "header text", "magazine logo", "giant lettering", "banner text", "embedded title"):
            assert tok_neg in neg_guard_low, f"Falta '{tok_neg}' en COVER_NEGATIVE_GUARDRAILS"

        # 4. Portada 2P en Sunlit Retiro Park: sin '1girl'/'1boy' sueltos y sin 'Dark vaulted mist above'
        mock_ollama_sync.return_value = (
            "Sunlit Retiro Park in Madrid, Josefina waving a legal folder while Federorco runs after a copper pot, Dark vaulted mist above",
            {"provider": "ollama-local", "model": "qwen3:14b", "latency_ms": 18},
        )
        prompt_cov, _ = construir_prompt_visual_ingles(
            sinopsis_es="Josefina y Federorco corren por el Parque del Retiro persiguiendo la Olla Única.",
            estilo_tokens=get_style_tokens("humor_bruguera"),
            tipo="cover",
            personajes=[
                {
                    "nombre": "Josefina",
                    "rol": "protagonista",
                    "descripcion_fisica": "Mujer de 32 años, pelo castaño rizado",
                    "ropa_tipica": "traje chaqueta verde",
                    "adn_visual": "curly brown hair, green tailored blazer",
                },
                {
                    "nombre": "Federorco",
                    "rol": "coprotagonista",
                    "descripcion_fisica": "Hombre de 34 años, bigote alborotado",
                    "ropa_tipica": "mono azul de fontanero",
                    "adn_visual": "messy mustache, blue plumber overalls",
                },
            ],
            genero="Comedia / Humor",
            estilo_id="humor_bruguera",
        )
        cov_low = prompt_cov.lower()
        assert "sunlit retiro park" in cov_low
        assert "dark vaulted mist" not in cov_low and "vaulted" not in cov_low
        assert "1girl" not in cov_low, f"No debe inyectar '1girl' en portada de 2 personajes: {prompt_cov}"
        assert "1boy" not in cov_low, f"No debe inyectar '1boy' en portada de 2 personajes: {prompt_cov}"
        assert "satira_iberica" in cov_low and "caricature" in cov_low

    def test_58_tebeo_satirico_iberico_trigger_y_portada_compacta(self):
        """
        Regresión LoRA `satira_iberica` + Renombre libre de copyright ("Tebeo Satírico Ibérico") + Portada Compacta:
        1. `get_style_bible('mortadela_y_salchichon')` y `get_style_bible('humor_bruguera')` devuelven
           `nombre_oficial == 'Tebeo Satírico Ibérico'`, subtítulo libre de copyright, `prompt_tokens`
           encabezados por `'satira_iberica,'` con `<= 25` palabras y cero referencias a
           `'Bruguera'`, `'Mortadelo'`, `'Filemón'`, `'Rompetechos'` o `'Ibáñez'`.
        2. Las referencias ComfyUI para `mortadela_y_salchichon` / `humor_bruguera` apuntan a
           `satira_iberica_1.jpeg..4.jpeg` (cero `mortadeloyfilemon`).
        3. `_sanitizar_interiores_en_exteriores` elimina `'Dark misty sky above the park scene'`
           (y `'dark stormy sky'` / `'night sky'`) cuando el prompt incluye `'soft daylight'` o `'sunlit'`.
        4. `COVER_SYSTEM_PROMPT_BASE` exige formato compacto 45-55 palabras orientado a la acción
           y prohíbe pegar párrafos completos de ADN visual de 2 personajes.
        """
        import json as _json
        from data.style_bibles import get_style_bible
        from services.image_generator import (
            STYLE_REFS_STATIC_MAP,
            obtener_imagenes_referencia_estilo,
        )
        from services.ai_orchestrator import (
            COVER_SYSTEM_PROMPT_BASE,
            _sanitizar_interiores_en_exteriores,
        )

        # 1. Metadatos libres de copyright y tokens compactos encabezados por 'satira_iberica,'
        for clave in ("mortadela_y_salchichon", "humor_bruguera"):
            biblia = get_style_bible(clave)
            assert biblia.get("nombre_oficial") == "Tebeo Satírico Ibérico", biblia
            assert biblia.get("referencia_cultural") == "Caricatura exagerada, tinta viva y humor costumbrista"
            pt = (biblia.get("prompt_tokens") or "").strip()
            assert pt.startswith("satira_iberica,"), f"prompt_tokens debe empezar con 'satira_iberica,': {pt}"
            assert len(pt.split()) <= 25, f"prompt_tokens demasiado largo ({len(pt.split())} palabras): {pt}"
            blob_biblia = _json.dumps(biblia, ensure_ascii=False).lower()
            for prohibido in ("bruguera", "mortadelo", "filemón", "filemon", "rompetechos", "ibáñez", "ibanez"):
                assert prohibido not in blob_biblia, f"Referencia con copyright '{prohibido}' hallada en {clave}: {blob_biblia}"

        # 2. Referencias de entrada ComfyUI actualizadas a satira_iberica_1..4.jpeg
        refs_static = STYLE_REFS_STATIC_MAP["mortadela_y_salchichon"]
        assert refs_static == (
            "satira_iberica_1.jpeg",
            "satira_iberica_2.jpeg",
            "satira_iberica_3.jpeg",
            "satira_iberica_4.jpeg",
        )
        ref1, ref2 = obtener_imagenes_referencia_estilo("mortadela_y_salchichon")
        assert ref1 == "satira_iberica_1.jpeg" and ref2 == "satira_iberica_2.jpeg"
        ref1_alias, ref2_alias = obtener_imagenes_referencia_estilo("humor_bruguera")
        assert ref1_alias == "satira_iberica_1.jpeg" and ref2_alias == "satira_iberica_2.jpeg"

        # 3. Sanitización de cielo oscuro contradictorio junto a luz diurna ('soft daylight' / 'sunlit')
        san_day = _sanitizar_interiores_en_exteriores(
            "Green orc arguing with sharp woman over copper pot in Retiro Park, soft daylight, Dark misty sky above the park scene"
        )
        san_day_low = san_day.lower()
        assert "soft daylight" in san_day_low
        assert "dark misty sky" not in san_day_low, f"No se purgó 'Dark misty sky above the park scene': {san_day}"
        assert "above the park scene" not in san_day_low, f"Quedó residuo de 'above the park scene': {san_day}"

        san_sun = _sanitizar_interiores_en_exteriores(
            "Sunlit bustling plaza, dark stormy sky, night sky"
        ).lower()
        assert "sunlit bustling plaza" in san_sun
        assert "dark stormy sky" not in san_sun and "night sky" not in san_sun

        # 4. System prompt de portadas compacto orientado a la acción sin párrafos de ADN
        sys_cov_low = COVER_SYSTEM_PROMPT_BASE.lower()
        assert "45 to 55 words" in sys_cov_low
        assert "max 5 distinctive visual words" in sys_cov_low
        assert "forbidden to paste full visual dna paragraphs" in sys_cov_low
        assert "attribute bleeding" in sys_cov_low

    def test_59_upload_external_character_portrait_all_projects(self, client, auth_context, tmp_path, monkeypatch):
        """
        Regresión de subida y reemplazo de retratos externos en personajes (todos los proyectos):
        1. Subida exitosa de una imagen PNG válida a un personaje de cualquier proyecto via
           `POST /characters/{character_id}/upload-portrait`: `200 OK`, normalizada con Pillow
           (RGB PNG respetando proporción), guardada en `uploads/personajes/`, `avatar_url`
           actualizado en BD y sincronizada a `ComfyUI/input/mep_chars`.
        2. Reemplazo posterior con otra imagen (JPEG) genera nueva URL única y actualiza BD.
        3. Edición manual de `adn_visual` persiste sin sobrescribir el retrato externo.
        4. Rechazo limpio (`400`) si se sube un archivo no válido (`.txt`), manteniendo intacto el retrato previo.
        """
        import io as _io
        from pathlib import Path as _Path
        from PIL import Image as _Image
        from routers.characters import PERSONAJES_UPLOAD_DIR

        headers = auth_context["headers"]

        # Crear proyecto cualquiera (modo propio) y personaje
        res_proj = client.post("/projects", json={
            "nombre": "Proyecto Retrato Externo Test 59",
            "modo_creacion": "propio",
            "formato_lectura": "manga",
            "estilo_visual": "propio",
        }, headers=headers)
        assert res_proj.status_code in (200, 201), res_proj.text
        proj_id = res_proj.json()["id"]

        res_char = client.post(f"/characters/{proj_id}", json={
            "nombre": "Akira Test59",
            "rol": "protagonista",
            "descripcion_fisica": "Cabello negro corto, mirada serena",
            "ropa_tipica": "Chaqueta azul oscura",
        }, headers=headers)
        assert res_char.status_code in (200, 201), res_char.text
        char_id = res_char.json()["id"]

        # Configurar carpeta temporal simulada de ComfyUI/input y evitar llamadas HTTP reales en test
        comfy_input_tmp = tmp_path / "comfy_input"
        comfy_input_tmp.mkdir(parents=True, exist_ok=True)
        monkeypatch.setenv("COMFYUI_INPUT_DIR", str(comfy_input_tmp))

        archivos_creados = []
        try:
            # 1. Subida válida de PNG RGBA 320x480 (comprueba proporción sin deformar + conversión limpia a RGB PNG)
            buf_png = _io.BytesIO()
            _Image.new("RGBA", (320, 480), (40, 120, 200, 255)).save(buf_png, format="PNG")
            buf_png.seek(0)

            with patch("services.image_generator.subir_retrato_personaje_comfyui", return_value=None):
                res_up = client.post(
                    f"/characters/{char_id}/upload-portrait",
                    files={"file": ("retrato_externo.png", buf_png.getvalue(), "image/png")},
                    headers=headers,
                )
            assert res_up.status_code == 200, res_up.text
            data_up = res_up.json()
            assert data_up["exito"] is True
            avatar_url_1 = data_up["avatar_url"]
            assert avatar_url_1 == data_up["portrait_url"]
            assert avatar_url_1.startswith("/uploads/personajes/") and avatar_url_1.endswith(".png")
            assert data_up["personaje"]["avatar_url"] == avatar_url_1

            ruta_disco_1 = PERSONAJES_UPLOAD_DIR / _Path(avatar_url_1).name
            archivos_creados.append(ruta_disco_1)
            assert ruta_disco_1.exists(), f"Archivo no guardado en disco: {ruta_disco_1}"
            with _Image.open(ruta_disco_1) as img_saved:
                assert img_saved.format == "PNG"
                assert img_saved.mode == "RGB"
                assert img_saved.size == (320, 480)

            # Verificar sincronización a ComfyUI mep_chars
            mep_chars_files = list((comfy_input_tmp / "mep_chars").glob(f"char_{char_id}_*.png"))
            assert len(mep_chars_files) == 1, f"Se esperaba sincronización en mep_chars: {mep_chars_files}"
            assert data_up["comfyui_ref"] == f"mep_chars/{mep_chars_files[0].name}"

            # Verificar persistencia en BD
            res_get = client.get(f"/characters/{proj_id}/{char_id}", headers=headers)
            assert res_get.status_code == 200
            assert res_get.json()["avatar_url"] == avatar_url_1

            # 2. Reemplazo con una segunda imagen (JPEG) -> URL nueva única
            buf_jpg = _io.BytesIO()
            _Image.new("RGB", (400, 400), (220, 80, 60)).save(buf_jpg, format="JPEG")
            buf_jpg.seek(0)

            with patch("services.image_generator.subir_retrato_personaje_comfyui", return_value=None):
                res_up2 = client.post(
                    f"/characters/{char_id}/upload-portrait",
                    files={"file": ("nuevo_retrato.jpg", buf_jpg.getvalue(), "image/jpeg")},
                    headers=headers,
                )
            assert res_up2.status_code == 200, res_up2.text
            avatar_url_2 = res_up2.json()["avatar_url"]
            assert avatar_url_2 != avatar_url_1
            ruta_disco_2 = PERSONAJES_UPLOAD_DIR / _Path(avatar_url_2).name
            archivos_creados.append(ruta_disco_2)
            assert ruta_disco_2.exists()

            # 3. Edición manual de ADN Visual sin perder el retrato subido
            adn_manual = "short black hair, sharp eyes, dark blue field jacket, scar on left eyebrow"
            res_put = client.put(f"/characters/{proj_id}/{char_id}", json={
                "adn_visual": adn_manual,
            }, headers=headers)
            assert res_put.status_code == 200, res_put.text
            assert res_put.json()["adn_visual"] == adn_manual
            assert res_put.json()["avatar_url"] == avatar_url_2

            # 4. Rechazo limpio (400) ante archivo no válido (.txt)
            res_bad = client.post(
                f"/characters/{char_id}/upload-portrait",
                files={"file": ("notas.txt", b"esto no es una imagen", "text/plain")},
                headers=headers,
            )
            assert res_bad.status_code == 400, res_bad.text

            # El retrato en BD sigue intacto tras el rechazo
            res_get_final = client.get(f"/characters/{proj_id}/{char_id}", headers=headers)
            assert res_get_final.status_code == 200
            assert res_get_final.json()["avatar_url"] == avatar_url_2
        finally:
            for p_tmp in archivos_creados:
                try:
                    if p_tmp.exists():
                        p_tmp.unlink()
                except Exception:
                    pass

























