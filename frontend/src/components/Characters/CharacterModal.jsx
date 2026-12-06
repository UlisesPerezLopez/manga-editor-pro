// CharacterModal.jsx
// Modal completo para diseño, edición de ficha técnica y generación de retratos de personajes con Firma Visual.

import { useState, useEffect } from 'react'
import { useTranslation } from 'react-i18next'
import {
  X,
  Sparkles,
  Save,
  RotateCcw,
  Image as ImageIcon,
  Download,
  Star,
  CheckCircle2,
  AlertTriangle,
  FileText,
  User,
  RefreshCw,
  Sliders,
  Eye,
  Dna
} from 'lucide-react'
import useCharacterStore from '../../store/characterStore'
import { getRoleBadge, getDefaultAvatar } from '../../assets/avatars'
import { charactersAPI, obtenerUrlImagen } from '../../services/api'

const ARQUETIPOS_PRESETS = [
  {
    id: 'protagonista_shonen',
    label: 'Protagonista Impulsivo',
    rol: 'protagonista',
    nombre: 'Ren Kurogane',
    descripcion_fisica: 'Joven de cabello oscuro revuelto, ojos dorados intensos y cicatriz leve en la mejilla.',
    ropa_tipica: 'Túnica de combate ligera reforzada con cuero negro, brazales grabados y botas de viaje.',
    personalidad: 'Apasionado, valiente y leal hasta el extremo, actúa antes de pensar.',
    arco_narrativo: 'Aprenderá que la fuerza sin templanza y estrategia no es suficiente para proteger a quienes ama.',
    motivacion: 'Convertirse en el guerrero supremo para restaurar la paz en su aldea.'
  },
  {
    id: 'rival_genio',
    label: 'Rival Calculador',
    rol: 'rival',
    nombre: 'Kaelen Vane',
    descripcion_fisica: 'Chico de porte aristocrático, cabello plateado lacio y mirada fría con ojos azul gélido.',
    ropa_tipica: 'Uniforme formal blanco y azul marino con detalles dorados, capa corta y guantes.',
    personalidad: 'Perfeccionista, distante y metódico; no tolera los errores propios ni ajenos.',
    arco_narrativo: 'Comprenderá el valor de la empatía y la colaboración frente a la autosuficiencia arrogante.',
    motivacion: 'Superar el legado de su linaje y forjar su propio destino inquebrantable.'
  },
  {
    id: 'mentor_veterano',
    label: 'Mentor Misterioso',
    rol: 'mentor',
    nombre: 'Maestro Jubei',
    descripcion_fisica: 'Hombre maduro con barba corta entrecana, mirada penetrante y complexión fuerte.',
    ropa_tipica: 'Kimono oscuro desgastado, sombrero de paja tradicional y vendajes en las manos.',
    personalidad: 'Irónico, sabio y tranquilo; oculta un poder devastador bajo una apariencia despreocupada.',
    arco_narrativo: 'Encontrar redención por sus pecados del pasado guiando a la nueva generación.',
    motivacion: 'Asegurar que sus discípulos no cometan los mismos errores trágicos que él.'
  },
  {
    id: 'antagonista_visionario',
    label: 'Antagonista Visionario',
    rol: 'antagonista',
    nombre: 'Lord Malakor',
    descripcion_fisica: 'Hombre imponente de cabello azabache largo, rostro afilado y aura oscura amenazante.',
    ropa_tipica: 'Armadura ceremonial negra con filigranas de obsidiana y una capa carmesí.',
    personalidad: 'Elocuente, despiadado y guiado por una convicción inamovible de purgar el mundo.',
    arco_narrativo: 'La tragedia de un salvador caído que se convirtió en el monstruo que juró destruir.',
    motivacion: 'Reescribir las leyes del reino para erradicar el caos y la debilidad.'
  },
  {
    id: 'coprotagonista_tactica',
    label: 'Coprotagonista Estratega',
    rol: 'coprotagonista',
    nombre: 'Lyra Chronos',
    descripcion_fisica: 'Chica ágil de cabello castaño recogido en coleta alta, gafas tácticas y mirada analítica.',
    ropa_tipica: 'Chaleco utilitario con múltiples bolsillos, pantalones reforzados y guantes tácticos.',
    personalidad: 'Pragmática, perspicaz y con un humor seco; el cerebro del equipo.',
    arco_narrativo: 'Confiar en sus compañeros más allá de las probabilidades numéricas.',
    motivacion: 'Descifrar los antiguos artefactos y descubrir la verdad oculta.'
  },
  {
    id: 'apoyo_espiritual',
    label: 'Apoyo / Sanador',
    rol: 'apoyo',
    nombre: 'Elysia',
    descripcion_fisica: 'Joven de cabello aguamarina ondulado, ojos grandes expresivos y aura cálida.',
    ropa_tipica: 'Túnica de viajera con bordados místicos, colgante de cristal y sandalias.',
    personalidad: 'Compasiva, optimista e intuitiva; infunde calma en los momentos más tensos.',
    arco_narrativo: 'Aceptar su propio poder y aprender a defenderse sin perder su pureza.',
    motivacion: 'Curar a los heridos y brindar esperanza en tiempos de oscuridad.'
  }
]

const ARQUETIPOS_BRUGUERA = [
  {
    id: 'bruguera_agente_torpe',
    label: 'Agente Despistado (Bruguera)',
    rol: 'protagonista',
    nombre: 'Filemón Pi',
    descripcion_fisica: 'Hombre enjuto con dos pelos en la cabeza, nariz de patata y expresión de perenne agobio.',
    ropa_tipica: 'Camisa blanca de manga larga con pajarita negra y pantalones oscuros remangados.',
    personalidad: 'Se cree un líder autoritario y brillante, pero sus planes siempre terminan en catástrofe.',
    arco_narrativo: 'Intentará atrapar al sospechoso sorteando trampas ridículas que siempre le estallan a él.',
    motivacion: 'Cobrar el jornal sin que el superintendente lo lance por la ventana.'
  },
  {
    id: 'bruguera_profesor_chiflado',
    label: 'Científico Loco (Bruguera)',
    rol: 'mentor',
    nombre: 'Profesor Chiflández',
    descripcion_fisica: 'Hombrecillo con calva reluciente, barba tupida desaliñada y gafas redondas de culo de vaso.',
    ropa_tipica: 'Bata blanca de laboratorio chamuscada con manchas de ácidos de colores y zapatillas de paño.',
    personalidad: 'Excéntrico, despistado y convencido de que sus catastróficos inventos son un éxito rotundo.',
    arco_narrativo: 'Fabricará artefactos imposibles que transformarán a sus aliados de formas ridículas.',
    motivacion: 'Probar su nuevo brebaje experimental aunque salte el edificio por los aires.'
  },
  {
    id: 'bruguera_jefe_colerico',
    label: 'Jefe Irascible (Bruguera)',
    rol: 'antagonista',
    nombre: 'El Superintendente Rabietas',
    descripcion_fisica: 'Hombre corpulento con patillas pobladas, bigote espeso y cara roja de pura furia.',
    ropa_tipica: 'Traje azul marino de raya diplomática, chaleco abotonado y puro humeante en la mano.',
    personalidad: 'Colérico, gritón, exigente y propenso a arrojar pisapapeles cuando se enfada.',
    arco_narrativo: 'Perseguirá a sus agentes con una maza gigante al final de cada misión fallida.',
    motivacion: 'Mantener la disciplina a base de broncas y persecuciones implacables.'
  },
  {
    id: 'bruguera_rival_esbirro',
    label: 'Agente Rival (Bruguera)',
    rol: 'rival',
    nombre: 'Agente Torpínez',
    descripcion_fisica: 'Agente rival con gabardina tres tallas más grande y sombrero calado hasta las cejas.',
    ropa_tipica: 'Gabardina marrón arrugada, gafas oscuras torcidas y zapatones enormes.',
    personalidad: 'Presuntuoso, envidioso de los méritos ajenos y torpe de solemnidad.',
    arco_narrativo: 'Intentará boicotear las misiones ajenas pero acabará recibiendo el mamporro final.',
    motivacion: 'Ganarse la confianza del superintendente y conseguir un ascenso inmerecido.'
  }
]

export default function CharacterModal({
  abierto,
  onCerrar,
  personajeEditar,
  proyecto,
  pestanaInicial = 'ficha', // 'ficha' | 'retrato'
  onGuardadoExitoso
}) {
  const { t } = useTranslation()
  const {
    crearPersonaje,
    actualizarPersonaje,
    generarAvatar,
    calibrarAdnVision,
    calibrandoAdnId,
    guardando,
    generandoAvatar,
    error,
    limpiarError
  } = useCharacterStore()

  const idProyecto = proyecto?.id
  const modoEdicion = Boolean(personajeEditar?.id)

  const ROLES = [
    { id: 'protagonista',   label: 'Protagonista',   desc: 'Héroe central de la historia' },
    { id: 'coprotagonista', label: 'Coprotagonista', desc: 'Compañero principal' },
    { id: 'antagonista',    label: 'Antagonista',    desc: 'Fuerza opositora clave' },
    { id: 'rival',          label: 'Rival',          desc: 'Competidor / contraparte' },
    { id: 'mentor',         label: 'Mentor',         desc: 'Guía o maestro experimentado' },
    { id: 'apoyo',          label: 'Apoyo',          desc: 'Aliado o especialista' },
    { id: 'secundario',     label: 'Secundario',     desc: 'Personaje de contexto' },
  ]

  const FORM_INICIAL = {
    nombre: '',
    rol: 'protagonista',
    descripcion_fisica: '',
    ropa_tipica: '',
    personalidad: '',
    arco_narrativo: '',
    motivacion: '',
    avatar_url: '',
    prompt_visual: '',
    adn_visual: '',
  }

  const [form, setForm] = useState(FORM_INICIAL)
  const [pestanaActiva, setPestanaActiva] = useState(pestanaInicial)
  const [aspectRatio, setAspectRatio] = useState('1:1')
  const [promptRetrato, setPromptRetrato] = useState('')
  const [avatarTemp, setAvatarTemp] = useState(null)
  const [mensajeExito, setMensajeExito] = useState(null)
  const [errorLocal, setErrorLocal] = useState(null)
  const [sugerenciaArquetipo, setSugerenciaArquetipo] = useState(null)
  const [generandoIdeaIA, setGenerandoIdeaIA] = useState(false)

  const esTextoContaminadoBruguera = (texto = '') => {
    const low = String(texto || '').toLowerCase()
    return ['escuela bruguera', 'francisco ibanez', 'francisco ibáñez', 'mortadela_y_salchichon', 'mortadelo', 'humor bruguera'].some(k => low.includes(k))
  }

  // Barajar arquetipo predefinido según el estilo del proyecto
  const handleBarajarArquetipo = () => {
    const esModoPropio = proyecto?.modo_creacion === 'propio'
    const estiloTxt = `${proyecto?.nombre || ''} ${proyecto?.estilo_visual || ''} ${proyecto?.estilo_legendario || ''} ${proyecto?.style_prompt || ''} ${proyecto?.system_prompt_maestro || ''}`.toLowerCase()
    const esBruguera = !esModoPropio && ['bruguera', 'ibañez', 'ibáñez', 'mortadelo', 'mortadela', 'salchichon', 'tebeo', 'caricatura'].some(k => estiloTxt.includes(k))
    const pool = esBruguera ? ARQUETIPOS_BRUGUERA : ARQUETIPOS_PRESETS
    const coincidentes = pool.filter(a => a.rol === form.rol)
    const opciones = coincidentes.length > 0 ? coincidentes : pool
    const random = opciones[Math.floor(Math.random() * opciones.length)]
    setSugerenciaArquetipo(random)
  }

  // Generar idea dinámica con IA
  const handleGenerarIdeaIA = async () => {
    if (!idProyecto) return
    setGenerandoIdeaIA(true)
    setErrorLocal(null)
    try {
      const res = await charactersAPI.generarIdea(idProyecto, {
        rol_sugerido: form.rol,
        genero: proyecto?.genero,
        tono: proyecto?.tono
      })
      if (res.data?.propuesta) {
        setSugerenciaArquetipo(res.data.propuesta)
      } else {
        handleBarajarArquetipo()
      }
    } catch (e) {
      handleBarajarArquetipo()
    } finally {
      setGenerandoIdeaIA(false)
    }
  }

  // Aplicar sugerencia a la ficha técnica
  const handleAplicarSugerencia = (sug = sugerenciaArquetipo) => {
    if (!sug) return
    const vest = sug.vestimenta || sug.ropa_tipica || ''
    const nuevoForm = {
      ...form,
      nombre: sug.nombre || form.nombre,
      rol: sug.rol || form.rol,
      descripcion_fisica: sug.descripcion_fisica || form.descripcion_fisica,
      ropa_tipica: vest || form.ropa_tipica,
      personalidad: sug.personalidad || form.personalidad,
      arco_narrativo: sug.arco_narrativo || form.arco_narrativo,
      motivacion: sug.motivacion || form.motivacion,
    }
    setForm(nuevoForm)
    setPromptRetrato(construirPromptSugerido(nuevoForm))
    setMensajeExito('✨ ¡Arquetipo aplicado a los campos de la ficha!')
    setTimeout(() => setMensajeExito(null), 3000)
  }

  // Construir prompt sugerido limpio con los rasgos del personaje (el backend traduce al inglés e inyecta el estilo calibrado)
  const construirPromptSugerido = (datosForm = form) => {
    const partes = []
    if (datosForm.nombre) partes.push(datosForm.nombre)
    if (datosForm.descripcion_fisica && !datosForm.descripcion_fisica.toLowerCase().startsWith('diseño narrativo conceptual:')) {
      partes.push(datosForm.descripcion_fisica)
    }
    if (datosForm.ropa_tipica) partes.push(datosForm.ropa_tipica)
    if (datosForm.personalidad) partes.push(datosForm.personalidad)
    return partes.join(', ')
  }

  // Rellenar formulario al abrir o cambiar de personaje
  useEffect(() => {
    if (abierto) {
      limpiarError()
      setErrorLocal(null)
      setMensajeExito(null)
      setPestanaActiva(pestanaInicial || 'ficha')

      if (personajeEditar) {
        const vest = personajeEditar.ropa_tipica || personajeEditar.vestimenta || ''
        const nuevoForm = {
          nombre:            personajeEditar.nombre || '',
          rol:               personajeEditar.rol || 'protagonista',
          descripcion_fisica: personajeEditar.descripcion_fisica || '',
          ropa_tipica:       vest,
          personalidad:      personajeEditar.personalidad || '',
          arco_narrativo:    personajeEditar.arco_narrativo || '',
          motivacion:        personajeEditar.motivacion || '',
          avatar_url:        personajeEditar.avatar_url || '',
          prompt_visual:     personajeEditar.prompt_visual || '',
          adn_visual:        personajeEditar.adn_visual || '',
        }
        setForm(nuevoForm)
        setAvatarTemp(personajeEditar.avatar_url || null)
        const promptGuardado = personajeEditar.prompt_visual || ''
        const contaminadoEnPropio = proyecto?.modo_creacion === 'propio' && esTextoContaminadoBruguera(promptGuardado)
        setPromptRetrato((promptGuardado && !contaminadoEnPropio) ? promptGuardado : construirPromptSugerido(nuevoForm))
      } else {
        setForm(FORM_INICIAL)
        setAvatarTemp(null)
        setPromptRetrato(construirPromptSugerido(FORM_INICIAL))
      }
    }
  }, [personajeEditar, abierto, pestanaInicial])

  const handleChange = (e) => {
    const { name, value } = e.target
    setForm(prev => {
      const nuevo = { ...prev, [name]: value }
      return nuevo
    })
  }

  // Calibrar ADN visual con Gemini Visión desde el modal
  const handleCalibrarAdnModal = async () => {
    if (!idProyecto || !personajeEditar?.id) return
    setErrorLocal(null)
    setMensajeExito(null)
    const res = await calibrarAdnVision(idProyecto, personajeEditar.id)
    if (res?.exito) {
      const dna = res.data?.adn_visual
      setForm(prev => ({ ...prev, adn_visual: dna }))
      setMensajeExito('ADN Visual calibrado con Visión IA (Ollama).')
      setTimeout(() => setMensajeExito(null), 3500)
      if (onGuardadoExitoso) onGuardadoExitoso()
    } else {
      setErrorLocal(res?.error || 'Error al calibrar ADN con Visión')
    }
  }

  // Guardar datos de la ficha técnica
  const handleGuardarFicha = async (e) => {
    if (e) e.preventDefault()
    if (!form.nombre.trim()) {
      setErrorLocal('El nombre del personaje es obligatorio.')
      return
    }

    setErrorLocal(null)
    limpiarError()

    let res
    if (modoEdicion) {
      res = await actualizarPersonaje(idProyecto, personajeEditar.id, {
        nombre: form.nombre.trim(),
        rol: form.rol,
        descripcion_fisica: form.descripcion_fisica,
        ropa_tipica: form.ropa_tipica,
        personalidad: form.personalidad,
        motivacion: form.motivacion,
        avatar_url: form.avatar_url || avatarTemp,
        prompt_visual: promptRetrato,
        adn_visual: form.adn_visual
      })
    } else {
      res = await crearPersonaje(idProyecto, {
        nombre: form.nombre.trim(),
        rol: form.rol,
        descripcion_fisica: form.descripcion_fisica,
        ropa_tipica: form.ropa_tipica,
        personalidad: form.personalidad,
        motivacion: form.motivacion,
        avatar_url: form.avatar_url || avatarTemp,
        prompt_visual: promptRetrato,
        adn_visual: form.adn_visual
      })
    }

    if (res?.exito) {
      setMensajeExito('✔ Ficha técnica guardada correctamente.')
      setTimeout(() => {
        setMensajeExito(null)
        onGuardadoExitoso?.(res.personaje)
        onCerrar()
      }, 1200)
    } else {
      setErrorLocal(res?.error || 'Error al guardar personaje.')
    }
  }

  // Generar Retrato con Firma Visual (FLUX.1 Dev)
  const handleGenerarRetrato = async () => {
    if (!idProyecto) return
    let personajeId = personajeEditar?.id

    // Si es un personaje nuevo que no se ha guardado, guardarlo primero
    if (!personajeId) {
      if (!form.nombre.trim()) {
        setErrorLocal('Indica un nombre para el personaje antes de generar su retrato.')
        return
      }
      const resCrear = await crearPersonaje(idProyecto, form)
      if (!resCrear.exito || !resCrear.personaje) {
        setErrorLocal('No se pudo guardar el borrador del personaje.')
        return
      }
      personajeId = resCrear.personaje.id
    }

    setErrorLocal(null)
    setMensajeExito(null)
    const promptFinal = promptRetrato.trim() || construirPromptSugerido()

    const resAvatar = await generarAvatar(idProyecto, personajeId, {
      prompt_personalizado: promptFinal,
      aspect_ratio: aspectRatio
    })

    if (resAvatar?.exito && resAvatar.data?.avatar_url) {
      const urlNueva = resAvatar.data.avatar_url
      const promptUsadoFinal = resAvatar.data.prompt_usado || promptFinal
      setAvatarTemp(urlNueva)
      setPromptRetrato(promptUsadoFinal)
      setForm(prev => ({ ...prev, avatar_url: urlNueva, prompt_visual: promptUsadoFinal }))
      setMensajeExito('✨ ¡Retrato oficial generado con alta resolución y Firma Visual!')
      setTimeout(() => setMensajeExito(null), 4000)
      onGuardadoExitoso?.(resAvatar.data.personaje)
    } else {
      setErrorLocal(resAvatar?.error || 'Error generando el retrato con IA.')
    }
  }

  // Asignar el avatar generado como oficial del personaje
  const handleAsignarAvatarOficial = async () => {
    if (!idProyecto || !personajeEditar?.id || !avatarTemp) return
    try {
      const res = await actualizarPersonaje(idProyecto, personajeEditar.id, {
        avatar_url: avatarTemp,
        prompt_visual: promptRetrato
      })
      if (res?.exito) {
        setMensajeExito('🌟 ¡Retrato fijado como avatar oficial!')
        setTimeout(() => setMensajeExito(null), 3000)
        onGuardadoExitoso?.(res.personaje)
      }
    } catch (e) {
      setErrorLocal('Error al fijar avatar oficial.')
    }
  }

  // Descargar el retrato actual
  const handleDescargarAvatar = () => {
    if (!avatarTemp) return
    const srcUrl = obtenerUrlImagen(avatarTemp)
    const a = document.createElement('a')
    a.href = srcUrl
    a.download = `${form.nombre?.replace(/\s+/g, '_') || 'personaje'}_avatar.png`
    a.target = '_blank'
    document.body.appendChild(a)
    a.click()
    document.body.removeChild(a)
  }

  if (!abierto) return null

  const avatarDisplay = avatarTemp ? obtenerUrlImagen(avatarTemp) : getDefaultAvatar(form.rol)

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/75 backdrop-blur-sm animate-fade-in overflow-y-auto">
      <div className="relative w-full max-w-3xl my-8 bg-[var(--mep-surface)] text-[var(--mep-text)] border border-[var(--mep-border)] rounded-2xl shadow-2xl overflow-hidden flex flex-col max-h-[90vh]">
        
        {/* Cabecera del Modal */}
        <div className="px-6 py-4 border-b border-[var(--mep-border)] bg-[var(--mep-bg)] flex items-center justify-between">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-xl border border-[var(--mep-border)] bg-[var(--mep-surface)] flex items-center justify-center flex-shrink-0">
              <User className="w-5 h-5 text-[var(--mep-accent)]" />
            </div>
            <div>
              <h3 className="font-titulo font-black text-lg text-[var(--mep-text)] leading-tight">
                {modoEdicion ? `Ficha de ${form.nombre || 'Personaje'}` : 'Crear Nuevo Personaje'}
              </h3>
              <p className="text-xs text-[var(--mep-text-muted)] font-medium">
                Diseño técnico de personajes, atuendos y retratos con Firma Visual activa.
              </p>
            </div>
          </div>

          <button
            type="button"
            onClick={onCerrar}
            className="p-1.5 rounded-lg border border-[var(--mep-border)] bg-[var(--mep-surface)] hover:border-[var(--mep-accent)] text-[var(--mep-text)] transition-colors cursor-pointer"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        {/* Pestañas de Navegación del Modal */}
        <div className="px-6 pt-3 border-b border-[var(--mep-border)] bg-[var(--mep-bg)] flex items-center gap-2">
          <button
            type="button"
            onClick={() => setPestanaActiva('ficha')}
            className={`pb-2.5 px-3 text-xs font-titulo font-bold border-b-2 flex items-center gap-1.5 transition-all cursor-pointer ${
              pestanaActiva === 'ficha'
                ? 'border-[var(--mep-accent)] text-[var(--mep-accent)]'
                : 'border-transparent text-[var(--mep-text-muted)] hover:text-[var(--mep-text)]'
            }`}
          >
            <FileText className="w-4 h-4" />
            <span>1. Ficha Técnica y Rasgos</span>
          </button>

          <button
            type="button"
            onClick={() => {
              const contaminadoEnPropio = proyecto?.modo_creacion === 'propio' && esTextoContaminadoBruguera(promptRetrato)
              setPromptRetrato((promptRetrato && !contaminadoEnPropio) ? promptRetrato : construirPromptSugerido())
              setPestanaActiva('retrato')
            }}
            className={`pb-2.5 px-3 text-xs font-titulo font-bold border-b-2 flex items-center gap-1.5 transition-all cursor-pointer ${
              pestanaActiva === 'retrato'
                ? 'border-[var(--mep-accent)] text-[var(--mep-accent)]'
                : 'border-transparent text-[var(--mep-text-muted)] hover:text-[var(--mep-text)]'
            }`}
          >
            <Sparkles className="w-4 h-4 text-[var(--mep-accent)]" />
            <span>2. Generador de Retrato (Firma Visual)</span>
          </button>
        </div>

        {/* Notificaciones y Alertas */}
        <div className="px-6 pt-3">
          {(errorLocal || error) && (
            <div className="p-3 rounded-xl border border-red-500/60 bg-red-500/10 text-red-600 dark:text-red-300 text-xs font-semibold flex items-center gap-2 mb-2">
              <AlertTriangle className="w-4 h-4 flex-shrink-0" />
              <span>{errorLocal || error}</span>
            </div>
          )}

          {mensajeExito && (
            <div className="p-3 rounded-xl border border-[var(--mep-accent)] bg-[var(--mep-bg)] text-[var(--mep-text)] text-xs font-bold flex items-center gap-2 mb-2 animate-fade-in">
              <CheckCircle2 className="w-4 h-4 flex-shrink-0 text-[var(--mep-accent)]" />
              <span>{mensajeExito}</span>
            </div>
          )}
        </div>

        {/* Cuerpo del Modal */}
        <div className="p-6 overflow-y-auto flex-1 space-y-5">

          {/* ── PESTAÑA 1: FICHA TÉCNICA ── */}
          {pestanaActiva === 'ficha' && (
            <form onSubmit={handleGuardarFicha} className="space-y-4">
              
              {/* ── BARRA DE GENERACIÓN RÁPIDA DE ARQUETIPOS / PROMPTS ── */}
              <div className="p-3.5 rounded-xl border border-dashed border-[var(--mep-border)] bg-[var(--mep-bg)] space-y-2.5">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <Sparkles className="w-4 h-4 text-[var(--mep-accent)]" />
                    <span className="font-titulo text-xs font-black text-[var(--mep-text)]">
                      Asistente de Arquetipos y Creatividad Rápida
                    </span>
                  </div>

                  <div className="flex flex-wrap items-center gap-2">
                    <button
                      type="button"
                      onClick={handleBarajarArquetipo}
                      className="px-2.5 py-1 text-xs font-titulo font-bold rounded-lg border border-[var(--mep-border)] bg-[var(--mep-surface)] hover:border-[var(--mep-accent)] text-[var(--mep-text)] flex items-center gap-1 cursor-pointer"
                      title="Elegir otro arquetipo predefinido"
                    >
                      <RotateCcw className="w-3 h-3 text-[var(--mep-accent)]" />
                      <span>Barajar Arquetipo</span>
                    </button>

                    <button
                      type="button"
                      onClick={handleGenerarIdeaIA}
                      disabled={generandoIdeaIA}
                      className="px-2.5 py-1 text-xs font-titulo font-bold rounded-lg border border-[var(--mep-accent)] bg-[var(--mep-accent)] hover:opacity-90 text-[var(--mep-accent-text)] flex items-center gap-1 cursor-pointer disabled:opacity-50"
                      title="Generar propuesta de personaje con IA según la premisa del proyecto"
                    >
                      {generandoIdeaIA ? (
                        <RefreshCw className="w-3 h-3 animate-spin" />
                      ) : (
                        <Sparkles className="w-3 h-3" />
                      )}
                      <span>Generar Idea con IA</span>
                    </button>
                  </div>
                </div>

                {sugerenciaArquetipo && (
                  <div className="p-3 rounded-lg border border-[var(--mep-border)] bg-[var(--mep-surface)] text-xs space-y-1.5 animate-fade-in shadow-xs">
                    <div className="flex items-center justify-between">
                      <div className="flex items-center gap-2">
                        <span className="font-titulo font-black text-[var(--mep-text)]">
                          {sugerenciaArquetipo.nombre}
                        </span>
                        <span className="text-[10px] px-2 py-0.5 rounded-md border border-[var(--mep-border)] bg-[var(--mep-bg)] text-[var(--mep-accent)] font-bold uppercase font-titulo">
                          {sugerenciaArquetipo.rol}
                        </span>
                      </div>
                      <button
                        type="button"
                        onClick={() => handleAplicarSugerencia(sugerenciaArquetipo)}
                        className="px-3 py-1 rounded-md bg-[var(--mep-accent)] hover:opacity-90 text-[var(--mep-accent-text)] font-titulo font-black text-[11px] flex items-center gap-1 cursor-pointer"
                      >
                        <Sparkles className="w-3 h-3" />
                        <span>Aplicar a la Ficha</span>
                      </button>
                    </div>
                    <p className="text-[var(--mep-text-muted)] text-[11px] leading-tight line-clamp-2">
                      <strong className="text-[var(--mep-text)]">Físico:</strong> {sugerenciaArquetipo.descripcion_fisica} · <strong className="text-[var(--mep-text)]">Vestimenta:</strong> {sugerenciaArquetipo.vestimenta || sugerenciaArquetipo.ropa_tipica}
                    </p>
                  </div>
                )}
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
                {/* Nombre del Personaje */}
                <div className="sm:col-span-2 space-y-1">
                  <label className="text-xs font-bold text-[var(--mep-text-muted)] uppercase tracking-wider font-titulo flex items-center gap-1">
                    <span>Nombre del Personaje</span>
                    <span className="text-red-500">*</span>
                  </label>
                  <input
                    type="text"
                    name="nombre"
                    value={form.nombre}
                    onChange={handleChange}
                    placeholder="Ej: Kaelen, Lyra, Sensei Takeshi..."
                    className="w-full text-xs font-medium p-3 rounded-lg border border-[var(--mep-border)] bg-[var(--mep-bg)] text-[var(--mep-text)] placeholder:text-[var(--mep-text-muted)] focus:outline-none focus:ring-1 focus:ring-[var(--mep-accent)] font-titulo font-semibold"
                    required
                  />
                </div>

                {/* Rol Narrativo */}
                <div className="space-y-1">
                  <label className="text-xs font-bold text-[var(--mep-text-muted)] uppercase tracking-wider font-titulo flex items-center gap-1">
                    <span>Rol en la Historia</span>
                  </label>
                  <select
                    name="rol"
                    value={form.rol}
                    onChange={handleChange}
                    className="w-full text-xs font-medium p-3 rounded-lg border border-[var(--mep-border)] bg-[var(--mep-bg)] text-[var(--mep-text)] focus:outline-none focus:ring-1 focus:ring-[var(--mep-accent)] font-titulo font-bold cursor-pointer"
                  >
                    {ROLES.map(r => (
                      <option key={r.id} value={r.id} className="bg-[var(--mep-surface)] text-[var(--mep-text)]">
                        {r.label}
                      </option>
                    ))}
                  </select>
                </div>
              </div>

              {/* Descripción Física y Rasgos */}
              <div className="space-y-1">
                <label className="text-xs font-bold text-[var(--mep-text-muted)] uppercase tracking-wider font-titulo">
                  Descripción Física y Rasgos Clave
                </label>
                <textarea
                  rows={3}
                  name="descripcion_fisica"
                  value={form.descripcion_fisica}
                  onChange={handleChange}
                  placeholder="Silueta, peinado, color de ojos, cicatrices o marcas distintivas..."
                  className="w-full text-xs font-medium p-3 rounded-lg border border-[var(--mep-border)] bg-[var(--mep-bg)] text-[var(--mep-text)] placeholder:text-[var(--mep-text-muted)] focus:outline-none focus:ring-1 focus:ring-[var(--mep-accent)] leading-relaxed"
                />
              </div>

              {/* Vestimenta y Accesorios */}
              <div className="space-y-1">
                <label className="text-xs font-bold text-[var(--mep-text-muted)] uppercase tracking-wider font-titulo">
                  Vestimenta, Uniforme y Armas
                </label>
                <textarea
                  rows={2}
                  name="ropa_tipica"
                  value={form.ropa_tipica}
                  onChange={handleChange}
                  placeholder="Ropa habitual, gabardina, armadura, katana de fuego, guantes entintados..."
                  className="w-full text-xs font-medium p-3 rounded-lg border border-[var(--mep-border)] bg-[var(--mep-bg)] text-[var(--mep-text)] placeholder:text-[var(--mep-text-muted)] focus:outline-none focus:ring-1 focus:ring-[var(--mep-accent)] leading-relaxed"
                />
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                {/* Personalidad y Actitud */}
                <div className="space-y-1">
                  <label className="text-xs font-bold text-[var(--mep-text-muted)] uppercase tracking-wider font-titulo">
                    Personalidad y Actitud Dominante
                  </label>
                  <input
                    type="text"
                    name="personalidad"
                    value={form.personalidad}
                    onChange={handleChange}
                    placeholder="Ej: Impulsivo, leal, estratega frío, alegre..."
                    className="w-full text-xs font-medium p-3 rounded-lg border border-[var(--mep-border)] bg-[var(--mep-bg)] text-[var(--mep-text)] placeholder:text-[var(--mep-text-muted)] focus:outline-none focus:ring-1 focus:ring-[var(--mep-accent)]"
                  />
                </div>

                {/* Motivación / Objetivo */}
                <div className="space-y-1">
                  <label className="text-xs font-bold text-[var(--mep-text-muted)] uppercase tracking-wider font-titulo">
                    Motivación u Objetivo
                  </label>
                  <input
                    type="text"
                    name="motivacion"
                    value={form.motivacion}
                    onChange={handleChange}
                    placeholder="Ej: Proteger a su gremio, descubrir la verdad..."
                    className="w-full text-xs font-medium p-3 rounded-lg border border-[var(--mep-border)] bg-[var(--mep-bg)] text-[var(--mep-text)] placeholder:text-[var(--mep-text-muted)] focus:outline-none focus:ring-1 focus:ring-[var(--mep-accent)]"
                  />
                </div>
              </div>

              {/* ADN Visual Inmutable (SDXL / ComfyUI Local) */}
              {form.adn_visual && (
                <div className="space-y-1">
                  <div className="flex items-center justify-between">
                    <label className="text-xs font-bold text-[var(--mep-accent)] uppercase tracking-wider font-titulo flex items-center gap-1">
                      <Dna className="w-3.5 h-3.5" />
                      <span>ADN Visual Inmutable (ComfyUI Local)</span>
                    </label>
                    {modoEdicion && (personajeEditar?.avatar_url || avatarTemp) && (
                      <button
                        type="button"
                        onClick={handleCalibrarAdnModal}
                        disabled={calibrandoAdnId === personajeEditar.id}
                        className="text-[11px] text-[var(--mep-accent)] hover:underline font-bold flex items-center gap-1 cursor-pointer"
                      >
                        <RefreshCw className={`w-3 h-3 ${calibrandoAdnId === personajeEditar.id ? 'animate-spin' : ''}`} />
                        <span>Recalibrar con Visión</span>
                      </button>
                    )}
                  </div>
                  <textarea
                    rows={2}
                    name="adn_visual"
                    value={form.adn_visual}
                    onChange={handleChange}
                    placeholder="Rasgos físicos inmutables en inglés extraídos por Ollama Visión..."
                    className="w-full text-xs font-mono p-3 rounded-lg border border-[var(--mep-border)] bg-[var(--mep-bg)] text-[var(--mep-text)] focus:outline-none focus:ring-1 focus:ring-[var(--mep-accent)] leading-relaxed"
                  />
                  <p className="text-[11px] text-[var(--mep-text-muted)]">
                    Tokens técnicos en inglés inyectados en cada viñeta para garantizar consistencia anatómica absoluta.
                  </p>
                </div>
              )}

            </form>
          )}

          {/* ── PESTAÑA 2: GENERADOR DE RETRATO CON FIRMA VISUAL ── */}
          {pestanaActiva === 'retrato' && (
            <div className="space-y-5">
              
              <div className="grid grid-cols-1 md:grid-cols-12 gap-5 items-start">
                
                {/* Columna Izquierda: Configuración del Prompt y Aspect Ratio (7 cols) */}
                <div className="md:col-span-7 space-y-4">
                  
                  {/* Selector de Aspect Ratio */}
                  <div className="space-y-1.5">
                    <label className="text-xs font-bold text-[var(--mep-text-muted)] uppercase tracking-wider font-titulo flex items-center gap-1.5">
                      <ImageIcon className="w-4 h-4 text-[var(--mep-accent)]" />
                      <span>Formato del Retrato</span>
                    </label>
                    <div className="grid grid-cols-2 gap-2">
                      {[
                        { id: '1:1', label: '1:1 (Avatar Cuadrado)', desc: '1024x1024' },
                        { id: '3:4', label: '3:4 (Ficha Vertical)', desc: '832x1216' }
                      ].map((ar) => (
                        <button
                          key={ar.id}
                          type="button"
                          onClick={() => setAspectRatio(ar.id)}
                          className={`p-2.5 rounded-xl border text-center transition-all cursor-pointer ${
                            aspectRatio === ar.id
                              ? 'border-[var(--mep-accent)] bg-[var(--mep-accent)] text-[var(--mep-accent-text)] font-bold shadow-xs'
                              : 'border-[var(--mep-border)] bg-[var(--mep-bg)] text-[var(--mep-text)] hover:border-[var(--mep-accent)]'
                          }`}
                        >
                          <span className="block font-mono text-xs font-bold">{ar.label}</span>
                          <span className={`block text-[10px] ${aspectRatio === ar.id ? 'opacity-80' : 'text-[var(--mep-text-muted)]'}`}>{ar.desc}</span>
                        </button>
                      ))}
                    </div>
                  </div>

                  {/* Prompt de Retrato compilado */}
                  <div className="space-y-1.5">
                    <div className="flex items-center justify-between">
                      <label className="text-xs font-bold text-[var(--mep-text-muted)] uppercase tracking-wider font-titulo flex items-center gap-1">
                        <Sliders className="w-3.5 h-3.5 text-[var(--mep-accent)]" />
                        <span>Prompt del Retrato (Firma Visual)</span>
                      </label>
                      <button
                        type="button"
                        onClick={() => setPromptRetrato(construirPromptSugerido())}
                        className="text-[11px] text-[var(--mep-accent)] hover:underline font-bold flex items-center gap-1 cursor-pointer"
                        title="Restaurar prompt desde la ficha"
                      >
                        <RotateCcw className="w-3 h-3" />
                        <span>Recompilar desde Ficha</span>
                      </button>
                    </div>
                    <textarea
                      rows={4}
                      value={promptRetrato}
                      onChange={(e) => setPromptRetrato(e.target.value)}
                      placeholder="Prompt visual detallado para el render en ComfyUI Local..."
                      className="w-full text-xs font-mono font-medium p-3 rounded-lg border border-[var(--mep-border)] bg-[var(--mep-bg)] text-[var(--mep-text)] placeholder:text-[var(--mep-text-muted)] focus:outline-none focus:ring-1 focus:ring-[var(--mep-accent)] leading-relaxed"
                    />
                    <p className="text-[11px] text-[var(--mep-text-muted)]">
                      Inyecta la descripción física, vestimenta y la Firma Visual activa del proyecto ({proyecto?.estilo_visual || proyecto?.estilo_legendario || 'Firma Activa'}).
                    </p>
                  </div>

                  {/* Aviso de descripción mínima obligatoria */}
                  {promptRetrato.trim().length < 15 && (
                    <div className="p-2.5 rounded-xl border border-[var(--mep-border)] bg-[var(--mep-bg)] text-[var(--mep-text)] text-[11px] font-medium flex items-start gap-2">
                      <AlertTriangle className="w-4 h-4 text-[var(--mep-accent)] flex-shrink-0 mt-0.5" />
                      <span>
                        Completa primero los rasgos físicos o la vestimenta del personaje (mínimo 15 caracteres; actual: {promptRetrato.trim().length}) antes de generar el retrato.
                      </span>
                    </div>
                  )}

                  {/* Botón de Generación */}
                  <button
                    type="button"
                    onClick={handleGenerarRetrato}
                    disabled={generandoAvatar || (!form.nombre && !personajeEditar?.nombre) || promptRetrato.trim().length < 15}
                    className="w-full py-3 px-4 rounded-xl border border-[var(--mep-accent)] bg-[var(--mep-accent)] hover:opacity-90 text-[var(--mep-accent-text)] font-titulo font-black text-xs shadow-sm transition-all flex items-center justify-center gap-2 cursor-pointer disabled:opacity-50 disabled:cursor-not-allowed"
                  >
                    {generandoAvatar ? (
                      <>
                        <RefreshCw className="w-4 h-4 animate-spin" />
                        <span>Generando retrato con ComfyUI Local...</span>
                      </>
                    ) : (
                      <>
                        <Sparkles className="w-4 h-4" />
                        <span>Generar Retrato con Firma Visual</span>
                      </>
                    )}
                  </button>

                </div>

                {/* Columna Derecha: Visor de Retrato Generado (5 cols) */}
                <div className="md:col-span-5 flex flex-col items-center justify-center p-4 rounded-xl border border-[var(--mep-border)] bg-[var(--mep-bg)] space-y-3">
                  
                  <div className={`w-full ${aspectRatio === '1:1' ? 'aspect-square max-w-[220px]' : 'aspect-[3/4] max-w-[200px]'} rounded-xl overflow-hidden border border-[var(--mep-border)] bg-[var(--mep-surface)] relative group`}>
                    <img
                      src={avatarDisplay}
                      alt={form.nombre || 'Retrato'}
                      className="w-full h-full object-cover"
                      onError={(e) => {
                        e.target.onerror = null
                        e.target.src = getDefaultAvatar(form.rol)
                      }}
                    />
                    <div className="absolute top-2 right-2 bg-black/80 backdrop-blur-xs text-white text-[9px] font-mono font-bold px-1.5 py-0.5 rounded border border-white/20">
                      {aspectRatio}
                    </div>
                  </div>

                  {avatarTemp ? (
                    <div className="w-full space-y-2">
                      <button
                        type="button"
                        onClick={handleAsignarAvatarOficial}
                        className="w-full py-2 px-2.5 rounded-lg border border-[var(--mep-accent)] bg-[var(--mep-accent)] hover:opacity-90 text-[var(--mep-accent-text)] font-titulo font-bold text-xs flex items-center justify-center gap-1 cursor-pointer"
                      >
                        <Star className="w-3.5 h-3.5" />
                        <span>Asignar como Avatar Oficial</span>
                      </button>

                      {modoEdicion && (
                        <button
                          type="button"
                          onClick={handleCalibrarAdnModal}
                          disabled={calibrandoAdnId === personajeEditar.id}
                          className="w-full py-2 px-2.5 rounded-lg border border-[var(--mep-ai-border)] bg-[var(--mep-ai-bg)] hover:opacity-90 text-[var(--mep-ai-text)] font-titulo font-bold text-xs flex items-center justify-center gap-1.5 cursor-pointer disabled:opacity-50"
                          title="Extraer ADN técnico en inglés con Visión IA (Ollama)"
                        >
                          {calibrandoAdnId === personajeEditar.id ? (
                            <>
                              <RefreshCw className="w-3.5 h-3.5 animate-spin" />
                              <span>Calibrando ADN con Ollama...</span>
                            </>
                          ) : (
                            <>
                              <Eye className="w-3.5 h-3.5 text-[var(--mep-accent)]" />
                              <span>Calibrar ADN con Visión</span>
                            </>
                          )}
                        </button>
                      )}

                      <button
                        type="button"
                        onClick={handleDescargarAvatar}
                        className="w-full py-1.5 px-2 rounded-lg border border-[var(--mep-border)] bg-[var(--mep-surface)] hover:border-[var(--mep-accent)] text-[var(--mep-text)] font-titulo font-bold text-xs flex items-center justify-center gap-1 cursor-pointer"
                      >
                        <Download className="w-3.5 h-3.5" />
                        <span>Descargar Retrato</span>
                      </button>

                      {form.adn_visual && (
                        <div className="w-full p-2.5 rounded-xl border border-[var(--mep-border)] bg-[var(--mep-surface)] text-left mt-2">
                          <span className="text-[10px] font-bold uppercase tracking-wider text-[var(--mep-accent)] font-titulo flex items-center gap-1">
                            <Dna className="w-3 h-3" />
                            <span>ADN Visual Inmutable</span>
                          </span>
                          <p className="text-[11px] font-mono text-[var(--mep-text-muted)] mt-1 leading-snug break-words">
                            {form.adn_visual}
                          </p>
                        </div>
                      )}
                    </div>
                  ) : (
                    <p className="text-[11px] text-[var(--mep-text-muted)] text-center">
                      Pulsa 'Generar Retrato' para crear la primera ilustración con la Firma Visual.
                    </p>
                  )}

                </div>

              </div>

            </div>
          )}

        </div>

        {/* Pie del Modal con Acciones de Guardado */}
        <div className="px-6 py-4 border-t border-[var(--mep-border)] bg-[var(--mep-bg)] flex items-center justify-between">
          <button
            type="button"
            onClick={onCerrar}
            className="py-2 px-4 rounded-xl border border-[var(--mep-border)] bg-[var(--mep-surface)] hover:border-[var(--mep-accent)] text-[var(--mep-text)] font-titulo font-bold text-xs cursor-pointer"
          >
            Cancelar
          </button>

          <button
            type="button"
            onClick={handleGuardarFicha}
            disabled={guardando || !form.nombre.trim()}
            className="py-2.5 px-6 rounded-xl border border-[var(--mep-accent)] bg-[var(--mep-accent)] hover:opacity-90 text-[var(--mep-accent-text)] font-titulo font-black text-xs shadow-sm transition-all flex items-center gap-2 cursor-pointer disabled:opacity-50"
          >
            <Save className="w-4 h-4" />
            <span>{guardando ? 'Guardando...' : (modoEdicion ? 'Guardar Cambios' : 'Crear Personaje')}</span>
          </button>
        </div>

      </div>
    </div>
  )
}