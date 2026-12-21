import os

import streamlit as st
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage
from langchain_google_genai import ChatGoogleGenerativeAI

from cadenas import generar_documento_tecnico, generar_prd, responder_conversacion
from config import MODELOS, SEARCH_K, TEMPERATURE
from exportadores import documento_tecnico_a_markdown, historias_a_csv, prd_a_markdown
from rag import BaseDocumentalNoDisponible, recuperar_documentos


st.set_page_config(page_title="101_SpecLab", page_icon="🧭", layout="wide")
st.title("101_SpecLab")
st.caption("Asistente para definir productos de software")

MENSAJE_PASO_A_TECNICA = (
    "He generado el PRD: puedes verlo y descargarlo en la pestaña «PRD». Ahora cuéntame tus "
    "preferencias técnicas: tecnologías obligatorias o descartadas, despliegue, integraciones, "
    "datos, seguridad o experiencia del equipo. Cuando termines, podrás generar el documento técnico.")


MENSAJE_PRD_ACTUALIZADO = "He actualizado el PRD con lo acordado en la conversación."
MENSAJE_DOCUMENTO_GENERADO = (
    "He generado el documento técnico a partir del PRD y de la documentación del corpus. "
    "Lo tienes en la pestaña «Documento técnico». Si quieres cambiar algo, dímelo y regéneralo.")
MENSAJE_VOLVER_A_PRODUCTO = (
    "De acuerdo, volvemos a la definición del producto. ¿Qué quieres cambiar o añadir? "
    "Cuando terminemos, pulsa «Regenerar PRD» para que el documento recoja los cambios.")
# Mensajes escritos por Python (no por el modelo): no forman parte del diálogo técnico real.
MENSAJES_AUTOMATICOS = {MENSAJE_PASO_A_TECNICA, MENSAJE_PRD_ACTUALIZADO, MENSAJE_DOCUMENTO_GENERADO,
                        MENSAJE_VOLVER_A_PRODUCTO}


def iniciar_estado() -> None:
    """Inicializa la información que vive solo durante esta sesión de Streamlit."""
    valores = {
        "mensajes": [{
            "rol": "assistant",
            "contenido": "Soy SpecLab, tu asistente para definir productos de software. Cuéntame qué aplicación quieres crear.",
            "fase": "producto"}],
        "fase": "producto",
        "preferencias_tecnicas": [],
        "prd": None,
        "prd_markdown": None,
        "documento_tecnico": None,
        "documento_tecnico_markdown": None,
        "historias_csv": None,
        "fuentes_recuperadas": [],
        "documento_tecnico_pendiente": False,
        "prd_pendiente": False,
        "error": None,
        "mensaje_exito": None}
    for clave, valor in valores.items():
        st.session_state.setdefault(clave, valor)


def a_mensajes_langchain(mensajes: list[dict]) -> list[BaseMessage]:
    """Convierte los mensajes guardados en sesión en mensajes de LangChain.

    El saludo inicial del asistente es solo de interfaz: se omite todo lo anterior
    al primer mensaje del usuario para que el modelo reciba un historial que empieza por él.
    """
    convertidos: list[BaseMessage] = []
    for mensaje in mensajes:
        if mensaje["rol"] == "user":
            convertidos.append(HumanMessage(content=mensaje["contenido"]))
        elif convertidos:
            convertidos.append(AIMessage(content=mensaje["contenido"]))
    return convertidos


def revisar_coherencia_prd(prd) -> list[str]:
    """Comprueba relaciones que el esquema Pydantic no valida y devuelve los avisos encontrados."""
    avisos = []
    casos = [caso.identificador for caso in prd.casos_uso]
    historias = [historia.identificador for historia in prd.historias_usuario]
    repetidos = {i for i in casos if casos.count(i) > 1} | {i for i in historias if historias.count(i) > 1}
    for identificador in sorted(repetidos):
        avisos.append(f"El identificador {identificador} aparece repetido.")
    for historia in prd.historias_usuario:
        if historia.caso_uso_asociado not in casos:
            avisos.append(f"{historia.identificador} apunta a {historia.caso_uso_asociado}, "
                          "que no existe entre los casos de uso.")
        if not historia.criterios_aceptacion:
            avisos.append(f"{historia.identificador} no tiene criterios de aceptación.")
    cubiertos = {historia.caso_uso_asociado for historia in prd.historias_usuario}
    for caso in prd.casos_uso:
        if caso.identificador not in cubiertos:
            avisos.append(f"{caso.identificador} no tiene ninguna historia de usuario asociada.")
    return avisos


def generar_y_guardar_prd(llm: ChatGoogleGenerativeAI) -> None:
    """Genera el PRD y, solo si todo sale bien, actualiza el estado de sesión.

    Si algo falla, la excepción sale hacia quien llama y el estado no se toca:
    se conserva la última versión válida.
    """
    historial = a_mensajes_langchain(st.session_state["mensajes"])
    if not historial:
        raise ValueError("Antes de generar el PRD cuéntame tu idea de aplicación en el chat.")
    prd = generar_prd(historial, llm)
    prd_markdown = prd_a_markdown(prd)
    historias_csv = historias_a_csv(prd)

    habia_prd = st.session_state["prd"] is not None

    # Hasta aquí no se ha modificado nada: todo lo anterior podía fallar sin consecuencias.
    st.session_state["prd"] = prd
    st.session_state["prd_markdown"] = prd_markdown
    st.session_state["historias_csv"] = historias_csv
    st.session_state["prd_pendiente"] = False
    if st.session_state["documento_tecnico"] is not None:
        # El documento técnico se generó con un PRD anterior: queda pendiente de actualizar.
        st.session_state["documento_tecnico_pendiente"] = True

    st.session_state["fase"] = "tecnica"
    texto_asistente = MENSAJE_PRD_ACTUALIZADO if habia_prd else MENSAJE_PASO_A_TECNICA
    st.session_state["mensajes"].append(
        {"rol": "assistant", "contenido": texto_asistente, "fase": st.session_state["fase"]})


def dialogo_tecnico() -> str:
    """Devuelve la conversación de la fase técnica (usuario y asistente) como texto.

    Las respuestas cortas del usuario («sí, me parece bien») solo tienen sentido junto a la
    pregunta o propuesta del asistente, por eso se incluyen los dos lados del diálogo.
    """
    lineas = []
    for mensaje in st.session_state["mensajes"]:
        if mensaje["fase"] != "tecnica" or mensaje["contenido"] in MENSAJES_AUTOMATICOS:
            continue
        autor = "Usuario" if mensaje["rol"] == "user" else "Asistente"
        lineas.append(f"{autor}: {mensaje['contenido']}")
    return "\n\n".join(lineas)


def construir_consulta_rag(prd, dialogo: str) -> str:
    """Texto que se busca en el corpus: el final del diálogo técnico y los objetivos del PRD.

    Se limita su longitud para no superar el tamaño de entrada del modelo de embeddings.
    """
    partes = [dialogo[-2500:], *prd.objetivos]
    return "\n".join(parte for parte in partes if parte)[:4000]


def generar_y_guardar_documento_tecnico(llm: ChatGoogleGenerativeAI, api_key: str, k: int) -> None:
    """Recupera documentación (RAG), genera el documento técnico y, si todo sale bien, lo guarda.

    Si algo falla, la excepción sale hacia quien llama y el estado no se toca.
    """
    prd = st.session_state["prd"]
    if prd is None:
        raise ValueError("Primero genera el PRD: el documento técnico se construye a partir de él.")
    dialogo = dialogo_tecnico() if st.session_state["preferencias_tecnicas"] else ""
    preferencias_texto = dialogo or "No se han expresado preferencias técnicas."

    # Único punto de la aplicación donde se consulta el corpus.
    contexto, fuentes = recuperar_documentos(
        construir_consulta_rag(prd, dialogo), api_key, k)
    documento = generar_documento_tecnico(
        st.session_state["prd_markdown"], preferencias_texto, contexto, llm)
    documento_markdown = documento_tecnico_a_markdown(documento)

    # Hasta aquí no se ha modificado nada.
    st.session_state["documento_tecnico"] = documento
    st.session_state["documento_tecnico_markdown"] = documento_markdown
    st.session_state["fuentes_recuperadas"] = fuentes
    st.session_state["documento_tecnico_pendiente"] = False
    st.session_state["mensajes"].append({
        "rol": "assistant",
        "contenido": MENSAJE_DOCUMENTO_GENERADO,
        "fase": st.session_state["fase"]})


# El estado debe existir antes de usarlo en cualquier otro punto del script.
iniciar_estado()

# Configuración del modelo en la barra lateral.
with st.sidebar:
    st.header("Configuración")
    api_key = st.text_input(
        "API key de Google",
        type="password",
        value=os.environ.get("GOOGLE_API_KEY", ""),
        help="No se guarda en el repositorio. Puede venir de la variable de entorno GOOGLE_API_KEY.")
    modelo = st.selectbox("Modelo", MODELOS)
    temperatura = st.slider("Temperatura", min_value=0.0, max_value=1.0,
                            value=TEMPERATURE, step=0.1)
    k_documentos = st.slider(
        "Documentos técnicos recuperados (k)", min_value=1, max_value=10,
        value=SEARCH_K, step=1,
        help="Número de fichas del corpus que el RAG recupera para el documento técnico. "
             "Más fichas dan más cobertura pero un contexto más largo (cada una son unos 1.300 tokens).")

# Modelo creado una vez leída la configuración.
llm = None
if api_key.strip():
    llm = ChatGoogleGenerativeAI(
        model=modelo,
        google_api_key=api_key.strip(),
        temperature=float(temperatura))

if llm is None:
    st.sidebar.warning("Introduce tu API key para poder conversar.")
else:
    st.sidebar.success("Modelo configurado.")
st.sidebar.caption(f"Fase actual: {st.session_state['fase']}")

st.sidebar.divider()
st.sidebar.subheader("Documentos")
etiqueta_prd = "Regenerar PRD" if st.session_state["prd"] else "Generar PRD"
pulsado_prd = st.sidebar.button(etiqueta_prd, use_container_width=True)
etiqueta_tecnico = ("Regenerar documento técnico" if st.session_state["documento_tecnico"]
                    else "Generar documento técnico")
pulsado_tecnico = st.sidebar.button(etiqueta_tecnico, use_container_width=True)
pulsado_corregir = False
if st.session_state["prd"] is not None and st.session_state["fase"] == "tecnica":
    pulsado_corregir = st.sidebar.button(
        "Corregir el PRD", use_container_width=True,
        help="Vuelve a la fase de producto para cambiar o añadir requisitos. "
             "El PRD se actualiza al pulsar «Regenerar PRD».")

# Se leen las dos entradas posibles (botón y caja de texto) antes de dibujar la página.
texto = st.chat_input("Escribe tu mensaje...")
if texto or pulsado_prd or pulsado_tecnico or pulsado_corregir:
    st.session_state["error"] = None
    st.session_state["mensaje_exito"] = None

# --- Acción: volver a la definición del producto para corregir el PRD ---
if pulsado_corregir:
    st.session_state["fase"] = "producto"
    st.session_state["prd_pendiente"] = True
    st.session_state["mensajes"].append(
        {"rol": "assistant", "contenido": MENSAJE_VOLVER_A_PRODUCTO, "fase": "producto"})
    st.rerun()

# --- Acción: generar el PRD ---
if pulsado_prd:
    if llm is None:
        st.session_state["error"] = "Falta la API key. Introdúcela en la barra lateral para poder generar el PRD."
    else:
        try:
            with st.spinner("Generando el PRD..."):
                generar_y_guardar_prd(llm)
            st.session_state["mensaje_exito"] = "PRD generado. Lo tienes en la pestaña «PRD»."
        except Exception as error:
            conserva = " Se conserva la versión anterior del PRD." if st.session_state["prd"] else ""
            st.session_state["error"] = (
                f"No se pudo generar el PRD.{conserva}\n\nDetalle: {str(error)[:300]}")
    st.rerun()

# --- Acción: generar el documento técnico (aquí se ejecuta el RAG) ---
if pulsado_tecnico:
    if llm is None:
        st.session_state["error"] = "Falta la API key. Introdúcela en la barra lateral para poder generar el documento técnico."
    else:
        try:
            with st.spinner("Recuperando documentación y generando el documento técnico..."):
                generar_y_guardar_documento_tecnico(llm, api_key.strip(), k_documentos)
            st.session_state["mensaje_exito"] = "Documento técnico generado. Lo tienes en la pestaña «Documento técnico»."
        except BaseDocumentalNoDisponible as error:
            st.session_state["error"] = (
                f"No se pudo generar el documento técnico porque falta la base documental.\n\nDetalle: {error}")
        except Exception as error:
            conserva = (" Se conserva la versión anterior del documento técnico."
                        if st.session_state["documento_tecnico"] else "")
            st.session_state["error"] = (
                f"No se pudo generar el documento técnico.{conserva}\n\nDetalle: {str(error)[:300]}")
    st.rerun()

# --- Mensajes de estado ---
if st.session_state["mensaje_exito"]:
    st.success(st.session_state["mensaje_exito"])
if st.session_state["error"]:
    st.error(st.session_state["error"])

pestana_chat, pestana_prd, pestana_tecnico = st.tabs(["Conversación", "PRD", "Documento técnico"])

# --- Pestaña de conversación ---
with pestana_chat:
    for mensaje in st.session_state["mensajes"]:
        with st.chat_message(mensaje["rol"]):
            st.markdown(mensaje["contenido"])

    if texto:
        if llm is None:
            st.session_state["error"] = "Falta la API key. Introdúcela en la barra lateral para poder conversar."
            st.rerun()

        with st.chat_message("user"):
            st.markdown(texto)

        respuesta = None
        with st.chat_message("assistant"):
            try:
                with st.spinner("SpecLab está pensando..."):
                    respuesta = responder_conversacion(
                        texto,
                        a_mensajes_langchain(st.session_state["mensajes"]),
                        st.session_state["fase"],
                        llm)
                if not respuesta.strip():
                    raise ValueError("El modelo devolvió una respuesta vacía.")
                st.markdown(respuesta)
            except Exception as error:
                respuesta = None
                st.session_state["error"] = (
                    f"No se pudo obtener respuesta del modelo. Tu mensaje no se ha añadido a la "
                    f"conversación: «{texto}». Puedes volver a enviarlo.\n\nDetalle: {str(error)[:300]}")
        if respuesta is None:
            st.rerun()

        # Solo se guarda el turno si se completó: el historial siempre queda válido.
        fase = st.session_state["fase"]
        st.session_state["mensajes"].append({"rol": "user", "contenido": texto, "fase": fase})
        st.session_state["mensajes"].append({"rol": "assistant", "contenido": respuesta, "fase": fase})
        if fase == "tecnica":
            st.session_state["preferencias_tecnicas"].append(texto)
            if st.session_state["documento_tecnico"] is not None:
                # La conversación ha avanzado desde que se generó el documento técnico.
                st.session_state["documento_tecnico_pendiente"] = True

# --- Pestaña del PRD ---
with pestana_prd:
    if st.session_state["prd_markdown"]:
        if st.session_state["prd_pendiente"]:
            st.warning("Estás corrigiendo el PRD: este documento todavía no incluye los cambios. "
                       "Cuando termines la conversación, pulsa «Regenerar PRD».")
        for aviso in revisar_coherencia_prd(st.session_state["prd"]):
            st.warning(f"Revisión de coherencia: {aviso}")
        st.markdown(st.session_state["prd_markdown"])
        col_md, col_csv = st.columns(2)
        # Las descargas usan los textos ya guardados: no se vuelve a llamar al modelo.
        col_md.download_button("Descargar PRD (.md)", data=st.session_state["prd_markdown"],
                               file_name="PRD.md", mime="text/markdown",
                               use_container_width=True)
        col_csv.download_button("Descargar historias para Jira (.csv)",
                                data=st.session_state["historias_csv"],
                                file_name="historias_usuario.csv", mime="text/csv",
                                use_container_width=True)
    else:
        st.info("Todavía no has generado el PRD. Cuéntale tu idea al asistente y, cuando te lo indique, "
                "pulsa «Generar PRD» en la barra lateral.")

# --- Pestaña del documento técnico ---
with pestana_tecnico:
    if st.session_state["documento_tecnico_markdown"]:
        if st.session_state["documento_tecnico_pendiente"]:
            st.warning("Este documento técnico puede estar desactualizado: el PRD o la conversación "
                       "técnica han cambiado desde que se generó. "
                       "Pulsa «Regenerar documento técnico» para actualizarlo.")
        st.markdown(st.session_state["documento_tecnico_markdown"])

        recuperadas = st.session_state["fuentes_recuperadas"]
        with st.expander(f"Fichas del corpus recuperadas por el RAG ({len(recuperadas)})"):
            for ruta in recuperadas:
                st.markdown(f"- `{ruta}`")
        citadas = [fuente.fuente for fuente in st.session_state["documento_tecnico"].fuentes]
        ajenas = [fuente for fuente in citadas if fuente not in recuperadas]
        if ajenas:
            st.warning("El documento cita fuentes que no estaban entre las fichas recuperadas: "
                       + ", ".join(f"`{fuente}`" for fuente in ajenas)
                       + ". Revísalas antes de darlas por válidas.")

        st.download_button("Descargar documento técnico (.md)",
                           data=st.session_state["documento_tecnico_markdown"],
                           file_name="documento_tecnico.md", mime="text/markdown",
                           use_container_width=True)
    else:
        st.info("Todavía no has generado el documento técnico. Primero genera el PRD, cuéntale tus "
                "preferencias técnicas al asistente y pulsa «Generar documento técnico» en la barra lateral.")

# # --- Depuración: oculta por defecto; puede eliminarse sin afectar al resto de la aplicación. ---
# if st.sidebar.toggle("Mostrar estado de sesión (depuración)"):
#     with st.expander("Estado de sesión (depuración)", expanded=True):
#         st.write(dict(st.session_state))