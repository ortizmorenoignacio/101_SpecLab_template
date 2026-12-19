# from langchain_core.messages import BaseMessage
# from langchain_google_genai import ChatGoogleGenerativeAI

# from prompts import CONVERSACION_PRODUCTO_PROMPT, CONVERSACION_TECNICA_PROMPT


# def responder_conversacion(mensaje: str, historial: list[BaseMessage], fase: str,
#                             llm: ChatGoogleGenerativeAI) -> str:
#     """Ejecuta la cadena de conversación adecuada para la fase controlada por Python."""
#     prompt = CONVERSACION_PRODUCTO_PROMPT if fase == "producto" else CONVERSACION_TECNICA_PROMPT
#     cadena = prompt | llm
#     respuesta = cadena.invoke({"historial": historial, "mensaje": mensaje})
#     return respuesta.text


# def generar_prd(historial: list, llm):
#     pass


# def generar_documento_tecnico(prd_markdown: str, preferencias: str, contexto: str, llm):
#     pass
from langchain_core.messages import BaseMessage
from langchain_google_genai import ChatGoogleGenerativeAI

from esquemas import DocumentoTecnico, PRD
from prompts import (CONVERSACION_PRODUCTO_PROMPT, CONVERSACION_TECNICA_PROMPT,
                     DOCUMENTO_TECNICO_PROMPT, PRD_PROMPT)


def responder_conversacion(mensaje: str, historial: list[BaseMessage], fase: str,
                            llm: ChatGoogleGenerativeAI) -> str:
    """Ejecuta la cadena de conversación adecuada para la fase controlada por Python."""
    prompt = CONVERSACION_PRODUCTO_PROMPT if fase == "producto" else CONVERSACION_TECNICA_PROMPT
    cadena = prompt | llm
    respuesta = cadena.invoke({"historial": historial, "mensaje": mensaje})
    return respuesta.text


def generar_prd(historial: list, llm: ChatGoogleGenerativeAI) -> PRD:
    """Genera el PRD como objeto validado a partir de la conversación de la fase de producto.

    Si el modelo devuelve datos que no cumplen el esquema, la excepción (p. ej. ValidationError)
    se propaga para que app.py la capture y conserve el último PRD válido.
    """
    cadena = PRD_PROMPT | llm.with_structured_output(PRD)
    prd = cadena.invoke({"historial": historial})
    if not isinstance(prd, PRD):
        raise ValueError("El modelo no devolvió un PRD con la estructura esperada.")
    return prd


def generar_documento_tecnico(prd_markdown: str, preferencias: str, contexto: str,
                              llm: ChatGoogleGenerativeAI) -> DocumentoTecnico:
    """Genera el documento técnico validado a partir del PRD, las preferencias y el contexto RAG.

    Igual que generar_prd, deja propagar los errores de validación a quien la llama.
    """
    cadena = DOCUMENTO_TECNICO_PROMPT | llm.with_structured_output(DocumentoTecnico)
    documento = cadena.invoke({
        "prd": prd_markdown,
        "preferencias": preferencias,
        "contexto": contexto,
    })
    if not isinstance(documento, DocumentoTecnico):
        raise ValueError("El modelo no devolvió un documento técnico con la estructura esperada.")
    return documento