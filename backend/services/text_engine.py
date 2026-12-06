# text_engine.py
# Motor textual unificado y modular para MEP — Manga Editor Pro.
# Soporta:
# 1. Modo 'local': Inferencia local con Ollama (Qwen 2.5 7B/14B) en http://127.0.0.1:11434
# 2. Modo 'cloud_free': Endpoints públicos/gratuitos sin coste con respuesta JSON estructurada
# 3. Resiliencia total y fallback sintético ante errores 503/429 y desconexión externa.

import os
import json
import re
import asyncio
from typing import Optional, List, Dict, Any
from pathlib import Path
import httpx
from dotenv import load_dotenv

env_path = Path(__file__).resolve().parent.parent / ".env"
load_dotenv(dotenv_path=env_path)
load_dotenv()

# Configuración de endpoints y modelos (Local-First con Ollama)
OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434").rstrip("/")
OLLAMA_MODEL_PRIMARY = os.getenv("OLLAMA_MODEL_PRIMARY", "qwen3:14b")
OLLAMA_MODEL_SECONDARY = os.getenv("OLLAMA_MODEL_SECONDARY", "gemma3:12b")
OLLAMA_MODEL_FAST = os.getenv("OLLAMA_MODEL_FAST", "phi4-mini:latest")
OLLAMA_MODEL_TEXT = OLLAMA_MODEL_PRIMARY
POLLINATIONS_TEXT_URL = os.getenv("POLLINATIONS_TEXT_URL", "https://text.pollinations.ai").rstrip("/")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()


def _limpiar_json(texto: str) -> str:
    """Elimina etiquetas <think>...</think> y extrae/normaliza bloques JSON dentro de respuestas de modelos."""
    if not texto:
        return "{}"

    # Limpieza obligatoria de bloques de razonamiento (<think>...</think>)
    texto = re.sub(r'<think>.*?</think>', '', texto, flags=re.DOTALL).strip()

    # Buscar bloque delimitado por ```json ... ```
    match = re.search(r'```(?:json)?\s*([\s\S]*?)\s*```', texto, re.IGNORECASE)
    if match:
        texto = match.group(1)

    texto = texto.strip()

    # Si contiene llaves JSON, extraer el contenido entre la primera { y la última }
    inicio = texto.find('{')
    fin = texto.rfind('}')
    if inicio != -1 and fin != -1 and fin > inicio:
        texto = texto[inicio:fin + 1]

    # Eliminar posibles comas colgantes antes de llaves o corchetes de cierre
    texto = re.sub(r',\s*([\}\]])', r'\1', texto)
    return texto


def _generar_sinopsis_fallback(
    titulo: str,
    genero: str,
    tono: str,
    premisa: str,
    num_capitulos: int = 5
) -> dict:
    """
    Generador sintético determinista de alta calidad para sinopsis y arcos narrativos.
    Se activa si las APIs externas están sobrecargadas (503/429) o fuera de línea.
    """
    nombre_limpio = (titulo or "").strip() or "Crónicas del Destino"
    premisa_limpia = (premisa or "").strip() or f"Una historia legendaria en un mundo de {genero} con tono {tono}."
    
    genero_lower = (genero or "").lower()
    if any(k in genero_lower for k in ["aventura", "fantasía", "fantasia"]):
        prota_nombre = "Kael"
        prota_desc = "Joven de complexión atlética, mirada decidida, cabello castaño despeinado y una cicatriz fina en la ceja."
        prota_vest = "Capa de viaje desgastada color tierra, peto de cuero reforzado, botas altas y espada corta al cinto."
        antag_nombre = "Lord Vesper"
        antag_desc = "Hombre alto de rostro severo, piel cenicienta, ojos grises penetrantes y barba recortada."
        antag_vest = "Túnica negra ceremonial con hombreras de acero oscuro y un emblema solar resquebrajado en el pecho."
        apoyo_nombre = "Lina"
        apoyo_desc = "Mujer ágil de ojos ámbar, rostro expresivo y larga trenza oscura recogida sobre el hombro."
        apoyo_vest = "Abrigo ligero de viajera con correas de cuero, grimorio encuadernado y dos dagas rúnicas en la cintura."
    elif any(k in genero_lower for k in ["ciencia", "sci-fi", "cyber", "meca"]):
        prota_nombre = "Ren 07"
        prota_desc = "Joven piloto de rasgos afilados, cabello negro corto e interfaz neural metálica visible en la sien."
        prota_vest = "Chaqueta táctica ignífuga con ribetes luminosos, guantes de pilotaje y arnés de comunicaciones."
        antag_nombre = "Dr. Valok"
        antag_desc = "Directivo veterano de expresión fría, mirada calculadora y prótesis biomecánica en el brazo izquierdo."
        antag_vest = "Abrigo corporativo impecable de cuello alto, lentes técnicos y bastón con núcleo de energía."
        apoyo_nombre = "Aria"
        apoyo_desc = "Chica delgada de mirada viva, cabello corto teñido en tonos cian y pecas suaves."
        apoyo_vest = "Visor holográfico plegable, chaleco técnico multibolsillo y consola portátil conectada a un dron."
    elif any(k in genero_lower for k in ["terror", "misterio", "thriller", "suspense"]):
        prota_nombre = "Lucas Gray"
        prota_desc = "Investigador de expresión cansada, ojeras marcadas, cabello revuelto y mirada perspicaz."
        prota_vest = "Gabardina oscura desgastada, camisa arrugada, zapatos de cuero y libreta de cuero en el bolsillo."
        antag_nombre = "La Sombra del Vacío"
        antag_desc = "Figura alargada de facciones difuminadas y ojos incandescentes que perturban la luz a su alrededor."
        antag_vest = "Manto desgarrado de bruma oscura que envuelve toda su silueta con cadenas oxidadas."
        apoyo_nombre = "Dra. Elena Vance"
        apoyo_desc = "Mujer serena de mediana edad, cabello recogido en un moño pulcro y mirada atenta."
        apoyo_vest = "Gafas redondas de montura fina, abrigo de lana sobrio y un amuleto antiguo colgado al cuello."
    elif any(k in genero_lower for k in ["romance", "drama", "recuentos"]):
        prota_nombre = "Haru"
        prota_desc = "Estudiante creativo y reservado de expresión amable, cabello castaño suave y ojos cálidos."
        prota_vest = "Suéter holgado de punto, camisa blanca debajo, mochila de lona y cuaderno de dibujo bajo el brazo."
        antag_nombre = "Kenji"
        antag_desc = "Joven alto y carismático de sonrisa confiada, postura erguida y mirada competitiva."
        antag_vest = "Chaqueta impecable de corte moderno, reloj clásico y bufanda cuidadosamente anudada."
        apoyo_nombre = "Aoi"
        apoyo_desc = "Amiga leal de sonrisa radiante, ojos expresivos y cabello ondulado a la altura de los hombros."
        apoyo_vest = "Cárdigan colorido sobre blusa sencilla, falda cómoda y bolso cruzado lleno de pines."
    else:
        prota_nombre = "Shin"
        prota_desc = "Guerrero disciplinado de complexión firme, cabello negro azabache y mirada serena."
        prota_vest = "Armadura ligera de placas oscuras, brazales de cuero y capa corta rasgada por el viento."
        antag_nombre = "Kurogane"
        antag_desc = "Némesis imponente de mandíbula dura, cicatriz cruzada en la mejilla y expresión implacable."
        antag_vest = "Armadura completa de acero ennegrecido, capa carmesí raída y espada de doble filo."
        apoyo_nombre = "Maya"
        apoyo_desc = "Estratega ágil de rasgos definidos, ojos claros y postura siempre alerta."
        apoyo_vest = "Túnica táctica reforzada, cinturón con pergaminos cartográficos y botas de marcha."

    # Generación de capítulos coherentes (2-3 frases cada uno)
    capitulos = []
    titulos_plantilla = [
        (
            "El Despertar del Llamado",
            f"En el corazón de una región marcada por la incertidumbre, un acontecimiento inesperado altera para siempre la vida de {prota_nombre}. Mientras intenta comprender las señales que lo rodean, descubre la amenaza real que se cierne sobre los suyos. El capítulo concluye cuando decide cruzar el umbral sin garantía de regreso."
        ),
        (
            "Primeros Pasos en las Sombras",
            f"{prota_nombre} y {apoyo_nombre} recorren un territorio hostil buscando pistas sobre el origen de la crisis. Una emboscada sorpresiva pone a prueba su ingenio y revela que el enemigo controla mucho más de lo que imaginaban. Al final, un hallazgo comprometedor obliga a cambiar de rumbo de inmediato."
        ),
        (
            "El Encuentro Decisivo",
            f"En un escenario cargado de tensión, los caminos de {prota_nombre} y {antag_nombre} finalmente se cruzan cara a cara. El enfrentamiento deja al descubierto el verdadero coste personal de oponerse al plan del adversario. La retirada forzosa deja una promesa de revancha en el aire."
        ),
        (
            "La Hora Más Oscura",
            f"Tras una pérdida dolorosa y una traición inesperada, la alianza se tambalea bajo el peso de la duda. {prota_nombre} debe confrontar sus propios miedos mientras {apoyo_nombre} arriesga todo para ganar tiempo. Una verdad oculta emerge justo cuando todo parece perdido."
        ),
        (
            "El Choque de Voluntades",
            f"Todas las piezas convergen en el bastión final donde se decide el destino del mundo de '{nombre_limpio}'. {prota_nombre} enfrenta a {antag_nombre} poniendo en juego sus convicciones más profundas y todo lo que ha sacrificado. El desenlace redefine el equilibrio y abre el horizonte hacia un nuevo destino."
        ),
    ]

    total_caps = max(1, min(20, num_capitulos or 5))
    for i in range(1, total_caps + 1):
        if i <= len(titulos_plantilla):
            t_nom, t_gancho = titulos_plantilla[i - 1]
        else:
            t_nom = f"Fase {i}: El Sendero Hacia la Verdad"
            t_gancho = (
                f"En un nuevo escenario lleno de secretos, {prota_nombre} y {apoyo_nombre} siguen el rastro de {antag_nombre}. "
                f"Una revelación inesperada fractura sus planes y los obliga a tomar una decisión arriesgada. "
                f"El capítulo cierra con una amenaza inminente que eleva el precio de la victoria."
            )
        capitulos.append({
            "numero": i,
            "titulo": f"Capítulo {i}: {t_nom}",
            "gancho": t_gancho
        })

    sinopsis_dos_parrafos = (
        f"En el universo de '{nombre_limpio}', {premisa_limpia} Bajo una atmósfera marcada por el género {genero} y un tono {tono}, "
        f"{prota_nombre} se ve arrastrado a un conflicto que amenaza con destruir todo aquello que daba sentido a su existencia. "
        f"Cada paso hacia la verdad revela una red de intereses oscuros donde nadie es completamente inocente.\n\n"
        f"Mientras {antag_nombre} despliega una ambición capaz de quebrar el equilibrio del mundo, {prota_nombre} solo podrá contar con la astucia de {apoyo_nombre} "
        f"y su propia determinación para resistir. Pero vencer exigirá un coste personal irreversible: renunciar a su pasado y aceptar en quién debe convertirse "
        f"antes de que la última oportunidad se apague para siempre."
    )

    return {
        "sinopsis_contraportada": sinopsis_dos_parrafos,
        "arco_principal": {
            "acto_1": f"Introducción: {prota_nombre} descubre su conexión con los acontecimientos clave y se ve forzado a tomar una decisión crucial.",
            "acto_2": f"Desarrollo: El conflicto escala cuando {antag_nombre} ejecuta su plan, obligando a {prota_nombre} y {apoyo_nombre} a forjar una alianza decisiva.",
            "acto_3": f"Clímax y Resolución: El enfrentamiento cumbre decide el porvenir de los protagonistas, cerrando el arco con una transformación irreversible."
        },
        "personajes_sugeridos": [
            {
                "nombre": prota_nombre,
                "rol": "protagonista",
                "descripcion_fisica": prota_desc,
                "vestimenta": prota_vest,
                "personalidad": f"Valiente, perseverante y leal ante las adversidades del género {genero}.",
                "motivacion": f"Superar la prueba inicial planteada en la premisa y proteger lo que más valora."
            },
            {
                "nombre": antag_nombre,
                "rol": "antagonista",
                "descripcion_fisica": antag_desc,
                "vestimenta": antag_vest,
                "personalidad": "Ambicioso, implacable y con una convicción inquebrantable.",
                "motivacion": "Imponer su visión sobre el mundo sin importar las consecuencias colaterales."
            },
            {
                "nombre": apoyo_nombre,
                "rol": "apoyo",
                "descripcion_fisica": apoyo_desc,
                "vestimenta": apoyo_vest,
                "personalidad": "Ingeniosa, protectora y con un agudo sentido de la justicia.",
                "motivacion": f"Ayudar a {prota_nombre} a encontrar la verdad y mantener la esperanza viva."
            }
        ],
        "estructura_capitulos": capitulos,
        "temas": [genero, tono, "Destino y Superación", "Vínculos Inquebrantables"]
    }


def _generar_guion_fallback(
    titulo_proyecto: str,
    numero_capitulo: int,
    premisa: str,
    genero: str,
    tono: str,
    personajes: Optional[List[dict]] = None,
    capitulos_anteriores: Optional[List[dict]] = None
) -> dict:
    """
    Generador sintético de guion de capítulo cinematográfico estructurado por páginas y viñetas.
    """
    p_nombres = [p.get("nombre", "Protagonista") for p in (personajes or []) if isinstance(p, dict)]
    nombre_p1 = p_nombres[0] if len(p_nombres) > 0 else "Protagonista"
    nombre_p2 = p_nombres[1] if len(p_nombres) > 1 else "Aliado"

    escenas = [
        {
            "numero_pagina": 1,
            "descripcion_pagina": f"Apertura del Capítulo {numero_capitulo}: Establecimiento atmosférico del entorno en tono {tono}.",
            "tipo_layout": "splash",
            "vinetas": [
                {
                    "numero": 1,
                    "descripcion_visual": f"Gran plano general panorámico que muestra el escenario principal bajo una luz dramática.",
                    "personajes": [nombre_p1],
                    "dialogo": "",
                    "narracion": f"El viento susurraba presagios en las tierras de {titulo_proyecto}...",
                    "emocion": "contemplativa",
                    "angulo_camara": "gran plano general"
                },
                {
                    "numero": 2,
                    "descripcion_visual": f"Plano medio de {nombre_p1} ajustando su equipo y mirando fijamente hacia el horizonte.",
                    "personajes": [nombre_p1],
                    "dialogo": "No podemos dar marcha atrás ahora.",
                    "narracion": "",
                    "emocion": "determinación",
                    "angulo_camara": "plano medio"
                },
                {
                    "numero": 3,
                    "descripcion_visual": f"Primer plano intenso de la mirada de {nombre_p1}, reflejando la determinación inquebrantable.",
                    "personajes": [nombre_p1],
                    "dialogo": "Es hora de enfrentar la verdad.",
                    "narracion": "",
                    "emocion": "intensidad",
                    "angulo_camara": "primer plano"
                }
            ]
        },
        {
            "numero_pagina": 2,
            "descripcion_pagina": f"Encuentro y tensión: {nombre_p1} y {nombre_p2} coordinan su siguiente movimiento.",
            "tipo_layout": "dialogue",
            "vinetas": [
                {
                    "numero": 1,
                    "descripcion_visual": f"Plano medio con escorzo donde {nombre_p2} se acerca alertando sobre una presencia cercana.",
                    "personajes": [nombre_p1, nombre_p2],
                    "dialogo": "¿Sientes eso? Algo está cambiando en el aire.",
                    "narracion": "",
                    "emocion": "alerta",
                    "angulo_camara": "plano medio con escorzo"
                },
                {
                    "numero": 2,
                    "descripcion_visual": f"Primer plano de {nombre_p1} preparando su técnica y agudizando los sentidos.",
                    "personajes": [nombre_p1],
                    "dialogo": "Mantente cerca. No bajaremos la guardia.",
                    "narracion": "",
                    "emocion": "tensión",
                    "angulo_camara": "primer plano"
                },
                {
                    "numero": 3,
                    "descripcion_visual": f"Plano americano dinámico de ambos listos para la acción inminente.",
                    "personajes": [nombre_p1, nombre_p2],
                    "dialogo": "¡Listos!",
                    "narracion": "El destino comenzaba a acelerar su marcha...",
                    "emocion": "adrenalina",
                    "angulo_camara": "plano americano"
                }
            ]
        },
        {
            "numero_pagina": 3,
            "descripcion_pagina": f"Clímax del episodio: Revelación o impacto visual que deja al lector en vilo.",
            "tipo_layout": "action",
            "vinetas": [
                {
                    "numero": 1,
                    "descripcion_visual": f"Plano picado rápido que muestra una sombra o poder desatándose a gran velocidad.",
                    "personajes": [nombre_p1],
                    "dialogo": "¡Cuidado!",
                    "narracion": "",
                    "emocion": "sorpresa",
                    "angulo_camara": "plano picado"
                },
                {
                    "numero": 2,
                    "descripcion_visual": f"Gran viñeta de impacto con líneas cinéticas intensas y choque de fuerzas.",
                    "personajes": [nombre_p1, nombre_p2],
                    "dialogo": "—¡¡HAAAH!!—",
                    "narracion": "",
                    "emocion": "impacto",
                    "angulo_camara": "contrapicado dramático"
                },
                {
                    "numero": 3,
                    "descripcion_visual": f"Detalle en primer plano del misterio revelado al disiparse el polvo.",
                    "personajes": [nombre_p1],
                    "dialogo": "Esto... no puede ser verdad.",
                    "narracion": "Continuará en el próximo capítulo...",
                    "emocion": "asombro",
                    "angulo_camara": "primer plano"
                }
            ]
        }
    ]

    return {
        "titulo_capitulo": f"Capítulo {numero_capitulo}: El Eco de la Leyenda",
        "sinopsis": f"En este capítulo, {nombre_p1} y sus aliados dan un paso decisivo ante los eventos de '{titulo_proyecto}'. La tensión se eleva a medida que se desvelan secretos cruciales.",
        "num_paginas": len(escenas),
        "tono_capitulo": tono,
        "escenas": escenas
    }


class TextEngine:
    """
    Motor textual polimórfico para guiones, fichas de personajes,
    análisis de estilo y diálogos de cómic/manga.
    """

    def __init__(self):
        self.ollama_url = OLLAMA_BASE_URL
        self.ollama_model = OLLAMA_MODEL_PRIMARY
        self.ollama_model_secondary = OLLAMA_MODEL_SECONDARY
        self.ollama_model_fast = OLLAMA_MODEL_FAST
        self.pollinations_url = POLLINATIONS_TEXT_URL
        self.last_telemetry: Dict[str, Any] = {
            "provider": "ollama-local",
            "model": self.ollama_model,
            "latency_ms": 0
        }

    async def _generar_local(
        self,
        prompt: str,
        system_prompt: Optional[str] = None,
        formato_json: bool = False
    ) -> str:
        """
        Ejecuta la inferencia en la instancia local de Ollama (`/api/chat`) con
        cascada automática qwen3:14b -> gemma3:12b, timeout de 120s y limpieza de <think>...</think>.
        """
        from services.ai_router import (
            ollama_chat_async,
            get_ollama_model_primary,
            get_ollama_model_secondary,
        )

        messages = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": prompt})

        try:
            content, telemetry = await ollama_chat_async(
                messages=messages,
                models=[get_ollama_model_primary(), get_ollama_model_secondary()],
                temperature=0.7,
                json_mode=formato_json,
                timeout=180.0,
            )
            self.last_telemetry = dict(telemetry)
            return content
        except Exception as e:
            raise Exception(f"Error en motor textual local (Ollama): {str(e)}")

    async def _generar_cloud_free(
        self,
        prompt: str,
        system_prompt: Optional[str] = None,
        formato_json: bool = False
    ) -> str:
        """
        Ejecuta la inferencia en proveedores Cloud sin coste con reintentos y backoff:
        1. Google Gemini Free Tier (si GEMINI_API_KEY está configurado)
        2. Fallback público gratuito vía Pollinations (Qwen 2.5 / OpenAI format)
        """
        # Intento 1: Gemini Free Tier si existe API Key
        if GEMINI_API_KEY:
            try:
                from services.gemini_service import gemini_service
                prompt_completo = f"{system_prompt}\n\n{prompt}" if system_prompt else prompt
                return await gemini_service._llamar_con_retry(prompt_completo, usar_cache=False)
            except Exception as e:
                print(f"[WARN] Gemini Cloud Free fallo o agoto cuota ({e}). Probando fallback Pollinations Qwen...")

        # Intento 2: Pollinations Text API con 2 reintentos y 1.5s backoff
        ultimo_err = None
        for intento in range(2):
            try:
                messages = []
                if system_prompt:
                    messages.append({"role": "system", "content": system_prompt})
                messages.append({"role": "user", "content": prompt})

                payload = {
                    "messages": messages,
                    "model": "qwen",
                    "temperature": 0.7,
                    "jsonMode": formato_json
                }

                async with httpx.AsyncClient(timeout=45.0) as client:
                    resp = await client.post(
                        f"{self.pollinations_url}/",
                        json=payload,
                        headers={"Content-Type": "application/json"}
                    )
                    if resp.status_code == 200 and resp.text.strip():
                        return resp.text
                    
                    # Fallback con GET simple
                    resp_get = await client.get(
                        f"{self.pollinations_url}/{httpx.URL(prompt).raw_path.decode('utf-8', errors='ignore')}",
                        params={"model": "qwen", "system": system_prompt or ""}
                    )
                    if resp_get.status_code == 200 and resp_get.text.strip():
                        return resp_get.text

                    raise Exception(f"Pollinations devolvio codigo {resp.status_code}")

            except Exception as err:
                ultimo_err = err
                print(f"[WARN] Intento {intento + 1}/2 fallo en Pollinations ({err}).")
                if intento < 1:
                    await asyncio.sleep(1.5)

        raise Exception(f"Error en motor textual Cloud Free: {str(ultimo_err)}")

    async def generar_texto(
        self,
        prompt: str,
        system_prompt: Optional[str] = None,
        formato_json: bool = False,
        modo: str = "local"
    ) -> str:
        """Genera texto enrutando por defecto a Ollama Local (AI_PROVIDER_MODE=local)."""
        provider_mode = os.getenv("AI_PROVIDER_MODE", "local").lower()
        if provider_mode == "local" or modo == "local":
            return await self._generar_local(prompt, system_prompt, formato_json)
        return await self._generar_cloud_free(prompt, system_prompt, formato_json)

    # ─── MÉTODOS DE DOMINIO MANGA / CÓMIC CON BLINDAJE Y RETRY ───────────────

    async def generar_sinopsis_proyecto(
        self,
        titulo: str,
        genero: str,
        tono: str,
        premisa: str,
        num_capitulos: int = 5,
        modo: str = "cloud_free"
    ) -> dict:
        """Genera la sinopsis general y estructura de arcos narrativos con tolerancia a fallos."""
        system_prompt = (
            "Eres un editor jefe y guionista profesional de manga y cómic con 20 años de experiencia. "
            "Escribe el 100 % del contenido exclusivamente en español natural, rico y literario; "
            "PROHIBIDO mezclar palabras en inglés (como 'needed', 'cliffhanger', 'villain', 'hero', 'shadow') "
            "dentro de las respuestas en español. "
            "Genera respuestas exclusivamente en formato JSON válido, sin explicaciones ni markdown."
        )
        prompt = f"""Desarrolla la estructura narrativa completa y detallada para un cómic llamado "{titulo}".

DATOS DEL PROYECTO:
- Género: {genero}
- Tono: {tono}
- Premisa: {premisa}
- Número de capítulos: {num_capitulos}

REQUISITOS ESTRICTOS DE CALIDAD:
1. "sinopsis_contraportada": debe tener 2 párrafos completos separados por salto de línea (entre 120 y 180 palabras en total), cubriendo ambientación, conflicto central, coste personal para el protagonista y gancho dramático final.
2. "estructura_capitulos": genera exactamente {num_capitulos} capítulos; cada campo "gancho" debe ser un resumen concreto de 2 a 3 frases que incluya el escenario, el evento clave y el giro o tensión final del capítulo.
3. "personajes_sugeridos": incluye al menos 3 personajes principales (protagonista, antagonista y apoyo/aliado) devolviendo OBLIGATORIAMENTE POR SEPARADO:
   - "descripcion_fisica": DEBE empezar siempre indicando explícitamente género y edad aproximada (ej. "Hombre de 45 años...", "Mujer de 24 años..."), seguido de rostro, complexión, cabello, ojos y rasgos distintivos.
   - "vestimenta": ropa, armadura, capas, accesorios y armas características (NUNCA dejar vacío).
4. TODO el texto debe estar en español impecable, sin anglicismos ni palabras sueltas en inglés.

Responde ÚNICAMENTE con esta estructura JSON:
{{
  "sinopsis_contraportada": "Párrafo 1 con ambientación y conflicto central.\\n\\nPárrafo 2 con el coste personal, las fuerzas enfrentadas y el gancho dramático (120-180 palabras en total).",
  "arco_principal": {{
    "acto_1": "descripción detallada del primer acto (presentación y detonante)",
    "acto_2": "descripción detallada del segundo acto (escalada del conflicto y punto de quiebre)",
    "acto_3": "descripción detallada del tercer acto (clímax y resolución)"
  }},
  "personajes_sugeridos": [
    {{
      "nombre": "nombre del personaje",
      "rol": "protagonista|antagonista|apoyo",
      "descripcion_fisica": "Hombre/Mujer de XX años, rostro, complexión, cabello, ojos y rasgos físicos detallados",
      "vestimenta": "ropa, armadura, capa, accesorios y armas detalladas",
      "personalidad": "rasgos de personalidad y carácter",
      "motivacion": "qué busca y cuál es su coste personal"
    }}
  ],
  "estructura_capitulos": [
    {{
      "numero": 1,
      "titulo": "título evocador del capítulo",
      "gancho": "Resumen concreto de 2 a 3 frases detallando el escenario, el acontecimiento clave y la tensión final."
    }}
  ],
  "temas": ["tema1", "tema2", "tema3"]
}}"""

        for intento in range(2):
            try:
                raw = await self.generar_texto(prompt, system_prompt, formato_json=True, modo=modo)
                limpio = _limpiar_json(raw)
                datos = json.loads(limpio)
                if isinstance(datos, dict) and ("sinopsis_contraportada" in datos or "arco_principal" in datos or "personajes_sugeridos" in datos):
                    return datos
            except Exception as e:
                print(f"[WARN] Intento {intento + 1}/2 fallo en generar sinopsis ({modo}): {e}")
                if intento < 1:
                    await asyncio.sleep(1.5)

        # Fallback sintético local ante cualquier fallo externo o 503
        print(f"[INFO] Activando generador sintetico de sinopsis de alta calidad (fallback local resiliente)...")
        return _generar_sinopsis_fallback(titulo, genero, tono, premisa, num_capitulos)

    async def generar_guion_capitulo(
        self,
        titulo_proyecto: str,
        numero_capitulo: int,
        premisa: str,
        genero: str,
        tono: str,
        personajes: Optional[List[dict]] = None,
        capitulos_anteriores: Optional[List[dict]] = None,
        system_prompt_estilo: Optional[str] = None,
        modo: str = "cloud_free"
    ) -> dict:
        """Genera el guion completo de un capítulo con viñetas y diálogos con tolerancia a fallos."""
        contexto_personajes = ""
        if personajes:
            contexto_personajes = "\nPERSONAJES DEL PROYECTO:\n" + "\n".join(
                [f"- {p['nombre']}: {p.get('descripcion_fisica', 'Sin descripción')}. Personalidad: {p.get('personalidad', '')}" for p in personajes if isinstance(p, dict)]
            )

        contexto_anterior = ""
        if capitulos_anteriores:
            contexto_anterior = "\nRESUMEN DE CAPÍTULOS ANTERIORES:\n" + "\n".join(
                [f"- Cap {c['numero']}: {c.get('sinopsis', '')}" for c in capitulos_anteriores if isinstance(c, dict)]
            )

        nota_estilo = f"\nESTILO VISUAL: {system_prompt_estilo[:200]}..." if system_prompt_estilo else ""

        system_prompt = (
            "Eres un guionista profesional de manga (mangaka) galardonado. "
            "Escribe guiones cinematográficos dinámicos con ritmo visual y diálogos expresivos. "
            "Responde estrictamente en JSON válido."
        )

        prompt = f"""Crea el guion detallado del Capítulo {numero_capitulo} para el cómic "{titulo_proyecto}".

INFORMACIÓN:
- Género: {genero} | Tono: {tono}
- Premisa: {premisa}
{contexto_personajes}
{contexto_anterior}
{nota_estilo}

REGLAS:
- Entre 15 y 24 páginas.
- Cada página debe tener entre 3 y 6 viñetas con descripciones visuales detalladas.
- Diálogos y planos de cámara claros.

Responde ÚNICAMENTE en JSON válido con este formato:
{{
  "titulo_capitulo": "Título del capítulo",
  "sinopsis": "Resumen de 2-3 frases del capítulo",
  "num_paginas": 20,
  "tono_capitulo": "{tono}",
  "escenas": [
    {{
      "numero_pagina": 1,
      "descripcion_pagina": "Acción general de la página",
      "tipo_layout": "splash|dialogue|action|transition",
      "vinetas": [
        {{
          "numero": 1,
          "descripcion_visual": "Descripción visual detallada para renderizado",
          "personajes": ["nombre"],
          "dialogo": "—Texto del diálogo—",
          "narracion": "Texto de narración si aplica",
          "emocion": "emoción",
          "angulo_camara": "plano general|primer plano|plano medio|picado|contrapicado"
        }}
      ]
    }}
  ]
}}"""

        ultimo_error: Optional[Exception] = None
        for intento in range(2):
            try:
                raw = await self.generar_texto(prompt, system_prompt, formato_json=True, modo=modo)
                limpio = _limpiar_json(raw)
                datos = json.loads(limpio)
                if isinstance(datos, dict) and ("titulo_capitulo" in datos or "escenas" in datos):
                    return datos
                ultimo_error = ValueError("Respuesta JSON incompleta al generar el guion del capítulo.")
            except Exception as e:
                ultimo_error = e
                print(f"[WARN] Intento {intento + 1}/2 fallo en generar guion ({modo}): {e}")
                if intento < 1:
                    await asyncio.sleep(1.5)

        # Prohibido devolver plantillas genéricas que sobrescriban el capítulo real del usuario
        raise RuntimeError(
            f"Ollama no respondió a tiempo al generar el guion del capítulo ({ultimo_error})."
        )

    async def generar_ficha_tecnica(
        self,
        personaje_data: dict,
        nombre_proyecto: str,
        system_prompt_estilo: Optional[str] = None,
        modo: str = "cloud_free"
    ) -> str:
        """Genera la Ficha Técnica IA (prompt maestro de personaje) para consistencia visual."""
        estilo_ctx = f"\nESTILO DEL PROYECTO: {system_prompt_estilo[:150]}..." if system_prompt_estilo else ""

        system_prompt = (
            "You are an expert prompt engineer specialized in character consistency for AI manga generation. "
            "Generate only the final descriptive prompt in English."
        )

        prompt = f"""Create a master character consistency prompt for the manga character "{personaje_data.get('nombre')}" in project "{nombre_proyecto}".

CHARACTER SPECS:
- Role: {personaje_data.get('rol', 'protagonist')}
- Physical description: {personaje_data.get('descripcion_fisica', '')}
- Typical outfit: {personaje_data.get('ropa_tipica', '')}
- Personality & Mood: {personaje_data.get('personalidad', '')}
{estilo_ctx}

GUIDELINES:
- Output a single concise prompt in English (max 90 words).
- Detail exact hair style/color, eye shape/color, facial features, outfit, body proportions.
- Output ONLY the prompt string, without markdown or extra commentary."""

        try:
            resultado = await self.generar_texto(prompt, system_prompt, formato_json=False, modo=modo)
            return resultado.strip().strip('"').strip("'")
        except Exception:
            return (
                f"master character portrait of {personaje_data.get('nombre', 'character')}, "
                f"{personaje_data.get('descripcion_fisica', 'anime style character')}, "
                f"{personaje_data.get('ropa_tipica', 'detailed costume')}, "
                f"sharp lineart, clean manga aesthetic, highly detailed face and expressive eyes"
            )

    async def generar_descripcion_vineta(
        self,
        descripcion_escena: str,
        personajes: List[str],
        estilo_prompt: str,
        emocion: str = "neutral",
        angulo: str = "plano medio",
        modo: str = "cloud_free"
    ) -> str:
        """Genera un prompt de imagen optimizado para una viñeta."""
        personajes_str = ", ".join(personajes) if personajes else "characters"
        prompt = f"""Convert this scene into an ultra-detailed single-frame image generation prompt.

Scene: {descripcion_escena}
Characters present: {personajes_str}
Emotion: {emocion} | Camera angle: {angulo}
Art Style: {estilo_prompt}

Rules: Output only a single line English prompt (under 85 words), focused on visual composition, lighting, linework, and character placement. NEVER translate proper character names. NEVER output 'comic style', 'comic page', 'manga page', or multiple panels; describe a single scene illustration, full bleed."""

        try:
            return (await self.generar_texto(prompt, modo=modo)).strip()
        except Exception:
            return f"single scene illustration, full bleed depicting {descripcion_escena}, {personajes_str}, {angulo}, {emocion} emotion, {estilo_prompt}"

    def destilar_prompt_portada(
        self,
        sinopsis_es: str,
        estilo_tokens: str = "",
        personajes: Optional[List[dict]] = None,
        genero: str = "",
    ):
        """
        Destila la sinopsis y máximo 1-2 personajes clave en frases visuales literales y concretas
        separadas por comas (máx. 55-65 palabras), priorizando el escenario dramático y la acción física
        (illustrated graphic novel cover art, dramatic composition, clean upper third for title).
        """
        from services.ai_orchestrator import construir_prompt_visual_ingles
        return construir_prompt_visual_ingles(
            sinopsis_es=sinopsis_es,
            estilo_tokens=estilo_tokens,
            tipo="cover",
            personajes=personajes,
            genero=genero,
        )

    async def mejorar_dialogo(
        self,
        dialogo_original: str,
        personaje: str,
        emocion: str,
        contexto: str,
        modo: str = "cloud_free"
    ) -> str:
        """Mejora un diálogo haciéndolo más natural y expresivo para bocadillos de cómic."""
        prompt = f"""Mejora este diálogo de manga para que sea conciso, natural y exprese fuerte emoción.

Contexto: {contexto}
Personaje: {personaje} (Emoción: {emocion})
Diálogo original: "{dialogo_original}"

Reglas: Máximo 2-3 líneas para bocadillo. Devuelve SOLO el diálogo mejorado sin comillas ni explicaciones."""

        try:
            return (await self.generar_texto(prompt, modo=modo)).strip().strip('"')
        except Exception:
            return dialogo_original

    async def verificar_estado(self, modo: str = "local") -> dict:
        """Verifica la conectividad y disponibilidad del motor textual sin consultar la nube en modo local."""
        provider_mode = os.getenv("AI_PROVIDER_MODE", "local").lower()
        if modo == "local":
            try:
                async with httpx.AsyncClient(timeout=3.0) as client:
                    resp = await client.get(f"{self.ollama_url}/api/tags")
                    if resp.status_code == 200:
                        modelos = [m.get("name") for m in resp.json().get("models", [])]
                        return {
                            "estado": "OPERATIVO",
                            "modo": "local",
                            "provider": "ollama-local",
                            "motor": "Ollama Local",
                            "url": self.ollama_url,
                            "modelo_activo": self.ollama_model,
                            "modelo_secundario": self.ollama_model_secondary,
                            "modelo_rapido": self.ollama_model_fast,
                            "modelos_disponibles": modelos,
                            "mensaje": f"Ollama Local operativo ({self.ollama_model} / {self.ollama_model_fast})"
                        }
            except Exception as e:
                return {
                    "estado": "OFFLINE",
                    "modo": "local",
                    "provider": "ollama-local",
                    "motor": "Ollama Local",
                    "url": self.ollama_url,
                    "error": str(e),
                    "mensaje": f"Ollama no responde en {self.ollama_url}"
                }

        # Modo Cloud Free (suspendido por defecto en modo Local-First)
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
            "motor": "FreeLLMAPI / Gemini Cloud",
            "gemini_disponible": bool(GEMINI_API_KEY),
            "mensaje": "Inferencia Cloud disponible como opción manual secundaria"
        }


# Instancia global singleton
text_engine = TextEngine()
