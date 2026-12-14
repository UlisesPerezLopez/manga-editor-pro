// CharacterModal.jsx
// Modal completo para diseño, edición de ficha técnica y generación de retratos de personajes con Firma Visual.

import { useState, useEffect, useRef } from 'react'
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
  Dna,
  Upload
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

const ARQUETIPOS_SATIRICOS = [
  {
    id: 'satira_agente_torpe',
    label: 'Agente Despistado (Tebeo Satírico)',
    rol: 'protagonista',
    nombre: 'Don Pantaleón',
    descripcion_fisica: 'Hombre enjuto con dos pelos en la cabeza, nariz de patata y expresión de perenne agobio.',
    ropa_tipica: 'Camisa blanca de manga larga con pajarita negra y pantalones oscuros remangados.',
    personalidad: 'Se cree un líder autoritario y brillante, pero sus planes siempre terminan en catástrofe.',
    arco_narrativo: 'Intentará atrapar al sospechoso sorteando trampas ridículas que siempre le estallan a él.',
    motivacion: 'Cobrar el jornal sin que el jefe lo lance por la ventana.'
  },
  {
    id: 'satira_profesor_chiflado',
    label: 'Científico Chiflado (Tebeo Satírico)',
    rol: 'mentor',
    nombre: 'Profesor Chiflández',
    descripcion_fisica: 'Hombrecillo con calva reluciente, barba tupida desaliñada y gafas redondas de culo de vaso.',
    ropa_tipica: 'Bata blanca de laboratorio chamuscada con manchas de ácidos de colores y zapatillas de paño.',
    personalidad: 'Excéntrico, despistado y convencido de que sus catastróficos inventos son un éxito rotundo.',
    arco_narrativo: 'Fabricará artefactos imposibles que transformarán a sus aliados de formas ridículas.',
    motivacion: 'Probar su nuevo brebaje experimental aunque salte el edificio por los aires.'
  },
  {
    id: 'satira_jefe_colerico',
    label: 'Jefe Irascible (Tebeo Satírico)',
    rol: 'antagonista',
    nombre: 'El Inspector Rabietas',
    descripcion_fisica: 'Hombre corpulento con patillas pobladas, bigote espeso y cara roja de pura furia.',
    ropa_tipica: 'Traje azul marino de raya diplomática, chaleco abotonado y puro humeante en la mano.',
    personalidad: 'Colérico, gritón, exigente y propenso a arrojar pisapapeles cuando se enfada.',
    arco_narrativo: 'Perseguirá a sus agentes con una maza gigante al final de cada misión fallida.',
    motivacion: 'Mantener la disciplina a base de broncas y persecuciones implacables.'
  },
  {
    id: 'satira_rival_esbirro',
    label: 'Agente Rival (Tebeo Satírico)',
    rol: 'rival',
    nombre: 'Agente Torpínez',
    descripcion_fisica: 'Agente rival con gabardina tres tallas más grande y sombrero calado hasta las cejas.',
    ropa_tipica: 'Gabardina marrón arrugada, gafas oscuras torcidas y zapatones enormes.',
    personalidad: 'Presuntuoso, envidioso de los méritos ajenos y torpe de solemnidad.',
    arco_narrativo: 'Intentará boicotear las misiones ajenas pero acabará recibiendo el mamporro final.',
    motivacion: 'Ganarse la confianza del jefe y conseguir un ascenso inmerecido.'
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
    subirRetrato,
    calibrarAdnVision,
    calibrandoAdnId,
    guardando,
    generandoAvatar,
    subiendoRetrato,
    error,
    limpiarError
  } = useCharacterStore()

  const idProyecto = proyecto?.id
  const modoEdicion = Boolean(personajeEditar?.id)

  const ROLES = [
    { id: 'protagonista',   label: t('characters.roles.protagonista') },
    { id: 'coprotagonista', label: t('characters.roles.coprotagonista') },
    { id: 'antagonista',    label: t('characters.roles.antagonista') },
    { id: 'rival',          label: t('characters.roles.rival') },
    { id: 'mentor',         label: t('characters.roles.mentor') },
    { id: 'apoyo',          label: t('characters.roles.apoyo') },
    { id: 'secundario',     label: t('characters.roles.secundario') },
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
  const [recompilandoPrompt, setRecompilandoPrompt] = useState(false)
  const [enriqueciendoFicha, setEnriqueciendoFicha] = useState(false)
  const [personajeIdActual, setPersonajeIdActual] = useState(personajeEditar?.id || null)
  const [fichaFisicaModificada, setFichaFisicaModificada] = useState(false)
  const [modalHidratadoKey, setModalHidratadoKey] = useState(null)
  const autoRecompiladoKeyRef = useRef(null)
  const fileInputRetratoRef = useRef(null)
  const idPersonajeActivo = personajeEditar?.id || personajeIdActual

  const obtenerPrefijoEstiloReal = () => {
    const rawStyle = String(proyecto?.style_prompt || proyecto?.system_prompt_maestro || '').trim()
    if (!rawStyle) return ''
    const tokens = rawStyle
      .split(',')
      .map(t => t.trim())
      .filter(t => t && !/^mep_[a-z0-9_]+_style$/i.test(t))
    return (tokens[0] || '').toLowerCase()
  }

  const textoFichaVisual = `${form.descripcion_fisica || ''} ${form.ropa_tipica || ''}`.trim()
  const fichaIncompleta = textoFichaVisual.length < 20

  const esTextoContaminadoLegacy = (texto = '') => {
    const low = String(texto || '').toLowerCase()
    return ['mortadela_y_salchichon', 'satira_iberica'].some(k => low.includes(k))
  }

  // Barajar arquetipo predefinido según el estilo del proyecto
  const handleBarajarArquetipo = () => {
    const esModoPropio = proyecto?.modo_creacion === 'propio'
    const estiloTxt = `${proyecto?.nombre || ''} ${proyecto?.estilo_visual || ''} ${proyecto?.estilo_legendario || ''} ${proyecto?.style_prompt || ''} ${proyecto?.system_prompt_maestro || ''}`.toLowerCase()
    const esSatirico = !esModoPropio && ['mortadela', 'salchichon', 'satira_iberica', 'tebeo', 'caricatura', 'slapstick'].some(k => estiloTxt.includes(k))
    const pool = esSatirico ? ARQUETIPOS_SATIRICOS : ARQUETIPOS_PRESETS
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
    setMensajeExito(t('characters.modal.archetypeApplied'))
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

  // Recompilar prompt SDXL en inglés visual desde los campos canónicos actuales del formulario (sin apilar ni usar ADN viejo)
  const handleRecompilarDesdeFicha = async (datosForm = form) => {
    const baseTxt = `${datosForm.descripcion_fisica || ''} ${datosForm.ropa_tipica || ''}`.trim()
    if (!idProyecto || baseTxt.length < 5) {
      setErrorLocal(t('characters.modal.recompileNeedTraits'))
      return
    }
    setRecompilandoPrompt(true)
    setErrorLocal(null)
    try {
      const res = await charactersAPI.compilarPromptRetrato(idProyecto, {
        nombre: datosForm.nombre || 'Character',
        rol: datosForm.rol || 'protagonista',
        descripcion_fisica: datosForm.descripcion_fisica || '',
        ropa_tipica: datosForm.ropa_tipica || '',
        personalidad: datosForm.personalidad || '',
      })
      if (res?.data?.prompt_visual) {
        setPromptRetrato(res.data.prompt_visual)
        setForm(prev => ({ ...prev, prompt_visual: res.data.prompt_visual }))
        setMensajeExito(t('characters.modal.recompileSuccess'))
        setTimeout(() => setMensajeExito(null), 3000)
      }
    } catch (err) {
      setErrorLocal(err?.response?.data?.detail || t('characters.modal.recompileError'))
    } finally {
      setRecompilandoPrompt(false)
    }
  }

  // Completar/enriquecer ficha de personaje con IA desde la Biblia Narrativa y el Guion
  const handleCompletarFichaConIA = async () => {
    if (!idProyecto) return
    setEnriqueciendoFicha(true)
    setErrorLocal(null)
    setMensajeExito(null)
    try {
      let targetId = personajeEditar?.id || personajeIdActual
      if (!targetId) {
        if (!form.nombre.trim()) {
          setErrorLocal(t('characters.modal.enrichNeedName'))
          setEnriqueciendoFicha(false)
          return
        }
        const resCrear = await crearPersonaje(idProyecto, {
          ...form,
          nombre: form.nombre.trim(),
        })
        if (!resCrear?.exito || !resCrear.personaje?.id) {
          setErrorLocal(t('characters.modal.draftCreateError'))
          setEnriqueciendoFicha(false)
          return
        }
        targetId = resCrear.personaje.id
        setPersonajeIdActual(targetId)
      }

      const res = await charactersAPI.enriquecerIA(idProyecto, targetId)
      const pEnr = res?.data?.personaje
      const promptComp = res?.data?.prompt_visual || pEnr?.prompt_visual || ''
      if (pEnr) {
        setForm(prev => ({
          ...prev,
          rol: pEnr.rol || prev.rol,
          descripcion_fisica: pEnr.descripcion_fisica || prev.descripcion_fisica,
          ropa_tipica: pEnr.ropa_tipica || pEnr.vestimenta || prev.ropa_tipica,
          personalidad: pEnr.personalidad || prev.personalidad,
          motivacion: pEnr.motivacion || prev.motivacion,
          prompt_visual: promptComp || prev.prompt_visual,
        }))
        if (promptComp) {
          setPromptRetrato(promptComp)
        }
        setMensajeExito(t('characters.modal.enrichSuccess'))
        setTimeout(() => setMensajeExito(null), 4000)
        onGuardadoExitoso?.(pEnr)
      }
    } catch (err) {
      setErrorLocal(err?.response?.data?.detail || t('characters.modal.enrichError'))
    } finally {
      setEnriqueciendoFicha(false)
    }
  }

  // Rellenar formulario al abrir o cambiar de personaje
  useEffect(() => {
    if (abierto) {
      limpiarError()
      setErrorLocal(null)
      setMensajeExito(null)
      setPestanaActiva(pestanaInicial || 'ficha')
      setPersonajeIdActual(personajeEditar?.id || null)
      setFichaFisicaModificada(false)
      autoRecompiladoKeyRef.current = null
      const claveHidratacion = `${personajeEditar?.id || 'nuevo'}|${idProyecto || ''}|${proyecto?.estilo_visual || ''}`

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
        const contaminadoEnPropio = proyecto?.modo_creacion === 'propio' && esTextoContaminadoLegacy(promptGuardado)
        setPromptRetrato((promptGuardado && !contaminadoEnPropio) ? promptGuardado : construirPromptSugerido(nuevoForm))
      } else {
        setForm(FORM_INICIAL)
        setAvatarTemp(null)
        setPromptRetrato(construirPromptSugerido(FORM_INICIAL))
      }
      setModalHidratadoKey(claveHidratacion)
    } else {
      setModalHidratadoKey(null)
      autoRecompiladoKeyRef.current = null
    }
  }, [personajeEditar, abierto, pestanaInicial])

  // Auto-recompilar al abrir la pestaña 2 si el prompt está vacío o no comienza por el prefijo real del estilo activo
  useEffect(() => {
    if (!abierto || pestanaActiva !== 'retrato' || !idProyecto || recompilandoPrompt) return
    const claveBase = `${personajeEditar?.id || 'nuevo'}|${idProyecto}|${proyecto?.estilo_visual || ''}`
    if (modalHidratadoKey !== claveBase) return

    const baseTxt = `${form.descripcion_fisica || ''} ${form.ropa_tipica || ''}`.trim()
    if (baseTxt.length < 5) return

    const promptActual = (promptRetrato || '').trim().toLowerCase()
    const prefijoReal = obtenerPrefijoEstiloReal()
    const contaminadoEnPropio = proyecto?.modo_creacion === 'propio' && esTextoContaminadoLegacy(promptActual)
    const faltaPrefijoEstilo =
      !promptActual ||
      contaminadoEnPropio ||
      (prefijoReal ? !promptActual.startsWith(prefijoReal) : !promptActual.includes('solo character portrait')) ||
      fichaFisicaModificada

    const claveAuto = `${claveBase}|${fichaFisicaModificada ? 'dirty' : 'clean'}`
    if (faltaPrefijoEstilo && autoRecompiladoKeyRef.current !== claveAuto) {
      autoRecompiladoKeyRef.current = claveAuto
      if (fichaFisicaModificada) {
        setFichaFisicaModificada(false)
      }
      handleRecompilarDesdeFicha(form)
    }
  }, [abierto, pestanaActiva, modalHidratadoKey, idProyecto, proyecto?.estilo_visual, proyecto?.style_prompt, proyecto?.system_prompt_maestro, fichaFisicaModificada])

  const handleChange = (e) => {
    const { name, value } = e.target
    if (name === 'descripcion_fisica' || name === 'ropa_tipica') {
      setFichaFisicaModificada(true)
    }
    setForm(prev => {
      const nuevo = { ...prev, [name]: value }
      return nuevo
    })
  }

  // Calibrar ADN visual con Visión IA desde el modal
  const handleCalibrarAdnModal = async () => {
    if (!idProyecto || !idPersonajeActivo) return
    setErrorLocal(null)
    setMensajeExito(null)
    const res = await calibrarAdnVision(idProyecto, idPersonajeActivo)
    if (res?.exito) {
      const dna = res.data?.adn_visual
      setForm(prev => ({ ...prev, adn_visual: dna }))
      setMensajeExito(t('characters.modal.dnaCalibratedSuccess'))
      setTimeout(() => setMensajeExito(null), 3500)
      if (onGuardadoExitoso) onGuardadoExitoso()
    } else {
      setErrorLocal(res?.error || t('characters.modal.dnaCalibrateError'))
    }
  }

  // Guardar datos de la ficha técnica
  const handleGuardarFicha = async (e) => {
    if (e) e.preventDefault()
    if (!form.nombre.trim()) {
      setErrorLocal(t('characters.modal.nameRequired'))
      return
    }

    setErrorLocal(null)
    limpiarError()

    let res
    if (idPersonajeActivo) {
      res = await actualizarPersonaje(idProyecto, idPersonajeActivo, {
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
      if (res.personaje?.id) {
        setPersonajeIdActual(res.personaje.id)
      }
      setMensajeExito(t('characters.modal.sheetSaved'))
      setTimeout(() => {
        setMensajeExito(null)
        onGuardadoExitoso?.(res.personaje)
        onCerrar()
      }, 1200)
    } else {
      setErrorLocal(res?.error || t('characters.modal.saveError'))
    }
  }

  // Generar Retrato con Firma Visual (ComfyUI / Motor IA)
  const handleGenerarRetrato = async () => {
    if (!idProyecto) return
    let personajeId = idPersonajeActivo

    // Si es un personaje nuevo que no se ha guardado, guardarlo primero
    if (!personajeId) {
      if (!form.nombre.trim()) {
        setErrorLocal(t('characters.modal.nameRequiredForPortrait'))
        return
      }
      const resCrear = await crearPersonaje(idProyecto, form)
      if (!resCrear.exito || !resCrear.personaje) {
        setErrorLocal(t('characters.modal.draftCreateError'))
        return
      }
      personajeId = resCrear.personaje.id
      setPersonajeIdActual(personajeId)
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
      setMensajeExito(t('characters.modal.portraitGeneratedSuccess'))
      setTimeout(() => setMensajeExito(null), 4000)
      onGuardadoExitoso?.(resAvatar.data.personaje)
    } else {
      setErrorLocal(resAvatar?.error || t('characters.modal.portraitGenerateError'))
    }
  }

  // Subir o reemplazar retrato externo desde el PC (PNG, JPG, JPEG, WEBP)
  const handleAbrirSelectorRetratoPC = () => {
    if (subiendoRetrato || generandoAvatar) return
    if (!idPersonajeActivo && !form.nombre.trim()) {
      setErrorLocal(t('characters.modal.nameRequiredForUpload'))
      return
    }
    fileInputRetratoRef.current?.click()
  }

  const handleArchivoRetratoSeleccionado = async (e) => {
    const archivo = e.target.files?.[0]
    e.target.value = ''
    if (!archivo || !idProyecto) return

    const tiposValidos = ['image/png', 'image/jpeg', 'image/webp']
    const extValida = /\.(png|jpe?g|webp)$/i.test(archivo.name || '')
    if (!extValida && !tiposValidos.includes(archivo.type)) {
      setErrorLocal(t('characters.modal.uploadInvalidFormat'))
      return
    }
    if (archivo.size > 10 * 1024 * 1024) {
      setErrorLocal(t('characters.modal.uploadMaxSizeError'))
      return
    }

    setErrorLocal(null)
    setMensajeExito(null)

    let personajeId = idPersonajeActivo
    if (!personajeId) {
      if (!form.nombre.trim()) {
        setErrorLocal(t('characters.modal.nameRequiredForUpload'))
        return
      }
      const resCrear = await crearPersonaje(idProyecto, {
        ...form,
        nombre: form.nombre.trim(),
      })
      if (!resCrear?.exito || !resCrear.personaje?.id) {
        setErrorLocal(t('characters.modal.draftCreateError'))
        return
      }
      personajeId = resCrear.personaje.id
      setPersonajeIdActual(personajeId)
    }

    const resUpload = await subirRetrato(personajeId, archivo)
    if (resUpload?.exito && (resUpload.data?.avatar_url || resUpload.data?.portrait_url)) {
      const urlNueva = resUpload.data.avatar_url || resUpload.data.portrait_url
      setAvatarTemp(urlNueva)
      setForm(prev => ({ ...prev, avatar_url: urlNueva }))
      setMensajeExito(t('characters.modal.uploadSuccess'))
      setTimeout(() => setMensajeExito(null), 4500)
      onGuardadoExitoso?.(resUpload.data.personaje)
    } else {
      setErrorLocal(resUpload?.error || t('characters.modal.uploadError'))
    }
  }

  // Asignar el avatar generado como oficial del personaje
  const handleAsignarAvatarOficial = async () => {
    if (!idProyecto || !idPersonajeActivo || !avatarTemp) return
    try {
      const res = await actualizarPersonaje(idProyecto, idPersonajeActivo, {
        avatar_url: avatarTemp,
        prompt_visual: promptRetrato
      })
      if (res?.exito) {
        setMensajeExito(t('characters.modal.officialAvatarSet'))
        setTimeout(() => setMensajeExito(null), 3000)
        onGuardadoExitoso?.(res.personaje)
      }
    } catch (e) {
      setErrorLocal(t('characters.modal.officialAvatarError'))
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
                {modoEdicion ? t('characters.modal.editTitle', { name: form.nombre || t('characters.modal.defaultCharacterName') }) : t('characters.modal.createTitle')}
              </h3>
              <p className="text-xs text-[var(--mep-text-muted)] font-medium">
                {t('characters.modal.subtitle')}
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
            <span>{t('characters.modal.tabSheet')}</span>
          </button>

          <button
            type="button"
            onClick={() => {
              const contaminadoEnPropio = proyecto?.modo_creacion === 'propio' && esTextoContaminadoLegacy(promptRetrato)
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
            <span>{t('characters.modal.tabPortrait')}</span>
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
                      {t('characters.modal.archetypeAssistantTitle')}
                    </span>
                  </div>

                  <div className="flex flex-wrap items-center gap-2">
                    <button
                      type="button"
                      onClick={handleCompletarFichaConIA}
                      disabled={enriqueciendoFicha || (!form.nombre.trim() && !personajeEditar?.id)}
                      className="px-2.5 py-1 text-xs font-titulo font-bold rounded-lg border border-[var(--mep-border)] bg-[var(--mep-surface)] hover:border-[var(--mep-accent)] text-[var(--mep-text)] flex items-center gap-1 cursor-pointer disabled:opacity-50"
                      title={t('characters.modal.enrichFromScriptTooltip')}
                    >
                      {enriqueciendoFicha ? (
                        <RefreshCw className="w-3 h-3 animate-spin text-[var(--mep-accent)]" />
                      ) : (
                        <Sparkles className="w-3 h-3 text-[var(--mep-accent)]" />
                      )}
                      <span>{enriqueciendoFicha ? t('characters.modal.enrichingShort') : t('characters.modal.enrichFromScriptBtn')}</span>
                    </button>

                    <button
                      type="button"
                      onClick={handleBarajarArquetipo}
                      className="px-2.5 py-1 text-xs font-titulo font-bold rounded-lg border border-[var(--mep-border)] bg-[var(--mep-surface)] hover:border-[var(--mep-accent)] text-[var(--mep-text)] flex items-center gap-1 cursor-pointer"
                      title={t('characters.modal.shuffleArchetypeTooltip')}
                    >
                      <RotateCcw className="w-3 h-3 text-[var(--mep-accent)]" />
                      <span>{t('characters.modal.shuffleArchetypeBtn')}</span>
                    </button>

                    <button
                      type="button"
                      onClick={handleGenerarIdeaIA}
                      disabled={generandoIdeaIA}
                      className="px-2.5 py-1 text-xs font-titulo font-bold rounded-lg border border-[var(--mep-accent)] bg-[var(--mep-accent)] hover:opacity-90 text-[var(--mep-accent-text)] flex items-center gap-1 cursor-pointer disabled:opacity-50"
                      title={t('characters.modal.generateIdeaTooltip')}
                    >
                      {generandoIdeaIA ? (
                        <RefreshCw className="w-3 h-3 animate-spin" />
                      ) : (
                        <Sparkles className="w-3 h-3" />
                      )}
                      <span>{t('characters.modal.generateIdeaBtn')}</span>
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
                          {t(`characters.roles.${sugerenciaArquetipo.rol}`, { defaultValue: sugerenciaArquetipo.rol })}
                        </span>
                      </div>
                      <button
                        type="button"
                        onClick={() => handleAplicarSugerencia(sugerenciaArquetipo)}
                        className="px-3 py-1 rounded-md bg-[var(--mep-accent)] hover:opacity-90 text-[var(--mep-accent-text)] font-titulo font-black text-[11px] flex items-center gap-1 cursor-pointer"
                      >
                        <Sparkles className="w-3 h-3" />
                        <span>{t('characters.modal.applyToSheetBtn')}</span>
                      </button>
                    </div>
                    <p className="text-[var(--mep-text-muted)] text-[11px] leading-tight line-clamp-2">
                      <strong className="text-[var(--mep-text)]">{t('characters.modal.physicalShortLabel')}:</strong> {sugerenciaArquetipo.descripcion_fisica} · <strong className="text-[var(--mep-text)]">{t('characters.card.outfit')}:</strong> {sugerenciaArquetipo.vestimenta || sugerenciaArquetipo.ropa_tipica}
                    </p>
                  </div>
                )}
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
                {/* Nombre del Personaje */}
                <div className="sm:col-span-2 space-y-1">
                  <label className="text-xs font-bold text-[var(--mep-text-muted)] uppercase tracking-wider font-titulo flex items-center gap-1">
                    <span>{t('characters.modal.nameLabel')}</span>
                    <span className="text-red-500">*</span>
                  </label>
                  <input
                    type="text"
                    name="nombre"
                    value={form.nombre}
                    onChange={handleChange}
                    placeholder={t('characters.modal.namePlaceholder')}
                    className="w-full text-xs font-medium p-3 rounded-lg border border-[var(--mep-border)] bg-[var(--mep-bg)] text-[var(--mep-text)] placeholder:text-[var(--mep-text-muted)] focus:outline-none focus:ring-1 focus:ring-[var(--mep-accent)] font-titulo font-semibold"
                    required
                  />
                </div>

                {/* Rol Narrativo */}
                <div className="space-y-1">
                  <label className="text-xs font-bold text-[var(--mep-text-muted)] uppercase tracking-wider font-titulo flex items-center gap-1">
                    <span>{t('characters.role')}</span>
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
                  {t('characters.modal.physicalLabel')}
                </label>
                <textarea
                  rows={3}
                  name="descripcion_fisica"
                  value={form.descripcion_fisica}
                  onChange={handleChange}
                  placeholder={t('characters.modal.physicalPlaceholder')}
                  className="w-full text-xs font-medium p-3 rounded-lg border border-[var(--mep-border)] bg-[var(--mep-bg)] text-[var(--mep-text)] placeholder:text-[var(--mep-text-muted)] focus:outline-none focus:ring-1 focus:ring-[var(--mep-accent)] leading-relaxed"
                />
              </div>

              {/* Vestimenta y Accesorios */}
              <div className="space-y-1">
                <label className="text-xs font-bold text-[var(--mep-text-muted)] uppercase tracking-wider font-titulo">
                  {t('characters.modal.outfitLabel')}
                </label>
                <textarea
                  rows={2}
                  name="ropa_tipica"
                  value={form.ropa_tipica}
                  onChange={handleChange}
                  placeholder={t('characters.modal.outfitPlaceholder')}
                  className="w-full text-xs font-medium p-3 rounded-lg border border-[var(--mep-border)] bg-[var(--mep-bg)] text-[var(--mep-text)] placeholder:text-[var(--mep-text-muted)] focus:outline-none focus:ring-1 focus:ring-[var(--mep-accent)] leading-relaxed"
                />
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                {/* Personalidad y Actitud */}
                <div className="space-y-1">
                  <label className="text-xs font-bold text-[var(--mep-text-muted)] uppercase tracking-wider font-titulo">
                    {t('characters.modal.personalityLabel')}
                  </label>
                  <input
                    type="text"
                    name="personalidad"
                    value={form.personalidad}
                    onChange={handleChange}
                    placeholder={t('characters.modal.personalityPlaceholder')}
                    className="w-full text-xs font-medium p-3 rounded-lg border border-[var(--mep-border)] bg-[var(--mep-bg)] text-[var(--mep-text)] placeholder:text-[var(--mep-text-muted)] focus:outline-none focus:ring-1 focus:ring-[var(--mep-accent)]"
                  />
                </div>

                {/* Motivación / Objetivo */}
                <div className="space-y-1">
                  <label className="text-xs font-bold text-[var(--mep-text-muted)] uppercase tracking-wider font-titulo">
                    {t('characters.modal.motivationLabel')}
                  </label>
                  <input
                    type="text"
                    name="motivacion"
                    value={form.motivacion}
                    onChange={handleChange}
                    placeholder={t('characters.modal.motivationPlaceholder')}
                    className="w-full text-xs font-medium p-3 rounded-lg border border-[var(--mep-border)] bg-[var(--mep-bg)] text-[var(--mep-text)] placeholder:text-[var(--mep-text-muted)] focus:outline-none focus:ring-1 focus:ring-[var(--mep-accent)]"
                  />
                </div>
              </div>

              {/* ADN Visual Inmutable (SDXL / ComfyUI Local) — siempre editable manualmente */}
              <div className="space-y-1">
                <div className="flex items-center justify-between">
                  <label className="text-xs font-bold text-[var(--mep-accent)] uppercase tracking-wider font-titulo flex items-center gap-1">
                    <Dna className="w-3.5 h-3.5" />
                    <span>{t('characters.card.dnaLocal')}</span>
                  </label>
                  {idPersonajeActivo && (form.avatar_url || avatarTemp) && (
                    <button
                      type="button"
                      onClick={handleCalibrarAdnModal}
                      disabled={calibrandoAdnId === idPersonajeActivo}
                      className="text-[11px] text-[var(--mep-accent)] hover:underline font-bold flex items-center gap-1 cursor-pointer disabled:opacity-50"
                    >
                      <RefreshCw className={`w-3 h-3 ${calibrandoAdnId === idPersonajeActivo ? 'animate-spin' : ''}`} />
                      <span>{form.adn_visual ? t('characters.modal.recalibrateVisionBtn') : t('characters.modal.calibrateVisionShortBtn')}</span>
                    </button>
                  )}
                </div>
                <textarea
                  rows={2}
                  name="adn_visual"
                  value={form.adn_visual}
                  onChange={handleChange}
                  placeholder={t('characters.modal.dnaPlaceholder')}
                  className="w-full text-xs font-mono p-3 rounded-lg border border-[var(--mep-border)] bg-[var(--mep-bg)] text-[var(--mep-text)] placeholder:text-[var(--mep-text-muted)] focus:outline-none focus:ring-1 focus:ring-[var(--mep-accent)] leading-relaxed"
                />
                <p className="text-[11px] text-[var(--mep-text-muted)]">
                  {t('characters.modal.dnaHelp')}
                </p>
                {fichaFisicaModificada && form.adn_visual && (
                  <div className="p-2.5 rounded-lg border border-amber-500/40 bg-amber-500/10 text-amber-700 dark:text-amber-300 text-[11px] font-medium flex items-start gap-2 mt-1.5">
                    <AlertTriangle className="w-3.5 h-3.5 flex-shrink-0 mt-0.5" />
                    <span>{t('characters.modal.sheetModifiedWarning')}</span>
                  </div>
                )}
              </div>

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
                      <span>{t('characters.modal.portraitFormatLabel')}</span>
                    </label>
                    <div className="grid grid-cols-2 gap-2">
                      {[
                        { id: '1:1', label: t('characters.modal.formatSquare'), desc: '1024x1024' },
                        { id: '3:4', label: t('characters.modal.formatVertical'), desc: '832x1216' }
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
                        <span>{t('characters.modal.portraitPromptLabel')}</span>
                      </label>
                      <button
                        type="button"
                        onClick={() => handleRecompilarDesdeFicha()}
                        disabled={recompilandoPrompt}
                        className="text-[11px] text-[var(--mep-accent)] hover:underline font-bold flex items-center gap-1 cursor-pointer disabled:opacity-50"
                        title={t('characters.modal.recompileTooltip')}
                      >
                        <RotateCcw className={`w-3 h-3 ${recompilandoPrompt ? 'animate-spin' : ''}`} />
                        <span>{recompilandoPrompt ? t('characters.modal.recompilingBtn') : t('characters.modal.recompileBtn')}</span>
                      </button>
                    </div>
                    <textarea
                      rows={4}
                      value={promptRetrato}
                      onChange={(e) => setPromptRetrato(e.target.value)}
                      placeholder={t('characters.modal.portraitPromptPlaceholder')}
                      className="w-full text-xs font-mono font-medium p-3 rounded-lg border border-[var(--mep-border)] bg-[var(--mep-bg)] text-[var(--mep-text)] placeholder:text-[var(--mep-text-muted)] focus:outline-none focus:ring-1 focus:ring-[var(--mep-accent)] leading-relaxed"
                    />
                    <p className="text-[11px] text-[var(--mep-text-muted)]">
                      {t('characters.modal.portraitPromptHelp', { style: proyecto?.estilo_visual || proyecto?.estilo_legendario || t('characters.modal.activeSignatureFallback') })}
                    </p>
                  </div>

                  {/* Aviso discreto si se editó la ficha física/vestimenta y ya había ADN calibrado */}
                  {fichaFisicaModificada && form.adn_visual && (
                    <div className="p-2.5 rounded-xl border border-amber-500/40 bg-amber-500/10 text-amber-700 dark:text-amber-300 text-[11px] font-medium flex items-start gap-2">
                      <AlertTriangle className="w-4 h-4 flex-shrink-0 mt-0.5" />
                      <span>{t('characters.modal.sheetModifiedWarning')}</span>
                    </div>
                  )}

                  {/* Aviso de ficha incompleta o descripción mínima con acción directa de enriquecimiento IA */}
                  {(fichaIncompleta || promptRetrato.trim().length < 15) && (
                    <div className="p-3 rounded-xl border border-[var(--mep-accent)]/50 bg-[var(--mep-bg)] text-[var(--mep-text)] text-[11px] font-medium space-y-2">
                      <div className="flex items-start gap-2">
                        <AlertTriangle className="w-4 h-4 text-[var(--mep-accent)] flex-shrink-0 mt-0.5" />
                        <span>
                          {fichaIncompleta
                            ? t('characters.modal.incompleteSheetWarning', { name: form.nombre || t('characters.modal.thisCharacter'), count: textoFichaVisual.length })
                            : t('characters.modal.shortPromptWarning', { count: promptRetrato.trim().length })}
                        </span>
                      </div>
                      <button
                        type="button"
                        onClick={handleCompletarFichaConIA}
                        disabled={enriqueciendoFicha || (!form.nombre.trim() && !personajeEditar?.id)}
                        className="w-full py-2 px-3 rounded-lg border border-[var(--mep-accent)] bg-[var(--mep-accent)] hover:opacity-90 text-[var(--mep-accent-text)] font-titulo font-bold text-xs flex items-center justify-center gap-1.5 cursor-pointer disabled:opacity-50"
                      >
                        {enriqueciendoFicha ? (
                          <>
                            <RefreshCw className="w-3.5 h-3.5 animate-spin" />
                            <span>{t('characters.modal.enrichingLong')}</span>
                          </>
                        ) : (
                          <>
                            <Sparkles className="w-3.5 h-3.5" />
                            <span>{t('characters.modal.enrichFromScriptBtn')}</span>
                          </>
                        )}
                      </button>
                    </div>
                  )}

                  {/* Botonera de Generación IA y Subida Externa desde PC */}
                  <div className="space-y-2">
                    <button
                      type="button"
                      onClick={handleGenerarRetrato}
                      disabled={generandoAvatar || subiendoRetrato || (!form.nombre && !personajeEditar?.nombre) || promptRetrato.trim().length < 15}
                      className="w-full py-3 px-4 rounded-xl border border-[var(--mep-accent)] bg-[var(--mep-accent)] hover:opacity-90 text-[var(--mep-accent-text)] font-titulo font-black text-xs shadow-sm transition-all flex items-center justify-center gap-2 cursor-pointer disabled:opacity-50 disabled:cursor-not-allowed"
                    >
                      {generandoAvatar ? (
                        <>
                          <RefreshCw className="w-4 h-4 animate-spin" />
                          <span>{t('characters.modal.generatingPortraitBtn')}</span>
                        </>
                      ) : (
                        <>
                          <Sparkles className="w-4 h-4" />
                          <span>{t('characters.modal.generatePortraitBtn')}</span>
                        </>
                      )}
                    </button>

                    <input
                      ref={fileInputRetratoRef}
                      type="file"
                      accept="image/png,image/jpeg,image/webp"
                      onChange={handleArchivoRetratoSeleccionado}
                      className="hidden"
                    />
                    <button
                      type="button"
                      onClick={handleAbrirSelectorRetratoPC}
                      disabled={subiendoRetrato || generandoAvatar || (!form.nombre.trim() && !idPersonajeActivo)}
                      className="w-full py-2.5 px-4 rounded-xl border border-[var(--mep-border)] bg-[var(--mep-bg)] hover:border-[var(--mep-accent)] text-[var(--mep-text)] font-titulo font-bold text-xs transition-all flex items-center justify-center gap-2 cursor-pointer disabled:opacity-50 disabled:cursor-not-allowed"
                      title={t('characters.modal.uploadFromPcTooltip')}
                    >
                      {subiendoRetrato ? (
                        <>
                          <RefreshCw className="w-4 h-4 animate-spin text-[var(--mep-accent)]" />
                          <span>{t('characters.modal.uploadingFromPcBtn')}</span>
                        </>
                      ) : (
                        <>
                          <Upload className="w-4 h-4 text-[var(--mep-accent)]" />
                          <span>{t('characters.modal.uploadFromPcBtn')}</span>
                        </>
                      )}
                    </button>
                  </div>

                </div>

                {/* Columna Derecha: Visor de Retrato Generado (5 cols) */}
                <div className="md:col-span-5 flex flex-col items-center justify-center p-4 rounded-xl border border-[var(--mep-border)] bg-[var(--mep-bg)] space-y-3">
                  
                  <div className={`w-full ${aspectRatio === '1:1' ? 'aspect-square max-w-[220px]' : 'aspect-[3/4] max-w-[200px]'} rounded-xl overflow-hidden border border-[var(--mep-border)] bg-[var(--mep-surface)] relative group`}>
                    <img
                      src={avatarDisplay}
                      alt={form.nombre || t('characters.card.portraitBadge')}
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
                        <span>{t('characters.modal.setOfficialAvatarBtn')}</span>
                      </button>

                      {idPersonajeActivo && (
                        <button
                          type="button"
                          onClick={handleCalibrarAdnModal}
                          disabled={calibrandoAdnId === idPersonajeActivo}
                          className="w-full py-2 px-2.5 rounded-lg border border-[var(--mep-ai-border)] bg-[var(--mep-ai-bg)] hover:opacity-90 text-[var(--mep-ai-text)] font-titulo font-bold text-xs flex items-center justify-center gap-1.5 cursor-pointer disabled:opacity-50"
                          title={t('characters.modal.calibrateDnaTooltip')}
                        >
                          {calibrandoAdnId === idPersonajeActivo ? (
                            <>
                              <RefreshCw className="w-3.5 h-3.5 animate-spin" />
                              <span>{t('characters.modal.calibratingDnaModal')}</span>
                            </>
                          ) : (
                            <>
                              <Eye className="w-3.5 h-3.5 text-[var(--mep-accent)]" />
                              <span>{t('characters.modal.calibrateDnaBtn')}</span>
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
                        <span>{t('characters.modal.downloadPortraitBtn')}</span>
                      </button>

                      {form.adn_visual && (
                        <div className="w-full p-2.5 rounded-xl border border-[var(--mep-border)] bg-[var(--mep-surface)] text-left mt-2">
                          <span className="text-[10px] font-bold uppercase tracking-wider text-[var(--mep-accent)] font-titulo flex items-center gap-1">
                            <Dna className="w-3 h-3" />
                            <span>{t('characters.modal.dnaShortTitle')}</span>
                          </span>
                          <p className="text-[11px] font-mono text-[var(--mep-text-muted)] mt-1 leading-snug break-words">
                            {form.adn_visual}
                          </p>
                        </div>
                      )}
                    </div>
                  ) : (
                    <p className="text-[11px] text-[var(--mep-text-muted)] text-center">
                      {t('characters.modal.emptyPortraitHint')}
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
            {t('common.cancel')}
          </button>

          <button
            type="button"
            onClick={handleGuardarFicha}
            disabled={guardando || !form.nombre.trim()}
            className="py-2.5 px-6 rounded-xl border border-[var(--mep-accent)] bg-[var(--mep-accent)] hover:opacity-90 text-[var(--mep-accent-text)] font-titulo font-black text-xs shadow-sm transition-all flex items-center gap-2 cursor-pointer disabled:opacity-50"
          >
            <Save className="w-4 h-4" />
            <span>{guardando ? t('characters.modal.savingBtn') : (idPersonajeActivo ? t('characters.modal.saveChangesBtn') : t('characters.modal.createBtn'))}</span>
          </button>
        </div>

      </div>
    </div>
  )
}