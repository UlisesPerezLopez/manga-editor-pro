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

            # Caso C: Estilo propio SIN LoRA entrenado -> strength_model == 0.0 y weight_style == 0.55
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
                assert wf_nolora["39"]["inputs"]["weight_style"] == 0.55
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

        # 2. Orden SDXL CLIP: style_tokens -> plano_en -> scene_action_en -> personajes en inglés
        idx_style = prompt_usado.find("mep_raices_de_ceniza_style")
        idx_plano = prompt_usado.find("wide establishing shot")
        idx_action = prompt_usado.find("Mateo pulls a heavy fishing net")
        idx_chars = prompt_usado.find("Characters in panel: Mateo (stocky 1.70m European fisherman")
        assert 0 <= idx_style < idx_plano < idx_action < idx_chars, f"Orden incorrecto en prompt: {prompt_usado}"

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
            # Orden CLIP: trigger -> 1girl, solo female character -> sujeto -> style_tokens al final
            prompt_sent = mock_img.call_args.kwargs["prompt"]
            neg_sent = mock_img.call_args.kwargs.get("prompt_negativo") or ""
            assert prompt_sent.startswith("mep_barabaros_style, 1girl, solo female character, solo character portrait of Vorthak,")
            assert prompt_sent.index("tall slender pale sorceress") < prompt_sent.index("classic 1970s sword and sorcery")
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
        assert mock_gen_img.call_args.kwargs.get("workflow_hint") == "facedetailer"

        # 6. Verificar weight_style == 0.0 en nodo 39 y strength_model <= 0.65 en nodo 17 para character/controlnet con LoRA activo
        with patch("services.image_generator.obtener_checkpoints_comfyui", return_value=[]), \
             patch("services.image_generator.obtener_imagenes_loadimage_comfyui", return_value=[]):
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

        # 8. Verificar directiva de portada narrativa sin retratos estáticos y guardado base64 desde Canvas
        from services.ai_orchestrator import EDITORIAL_COVER_DIRECTIVE
        dir_low = EDITORIAL_COVER_DIRECTIVE.lower()
        assert "illustrated graphic novel cover art" in dir_low
        assert "dramatic composition" in dir_low
        assert "clean upper third for title" in dir_low
        assert "no static standing portrait" in dir_low
        assert "no mugshot" in dir_low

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















