"""Recuperación de documentación técnica desde ChromaDB."""
import chromadb
from langchain_google_genai import GoogleGenerativeAIEmbeddings

from config import CHROMA_DB_PATH, COLLECTION_NAME, EMBEDDING_MODEL, SEARCH_K


class BaseDocumentalNoDisponible(Exception):
    """La base documental no existe o está vacía: hay que ejecutar indexador.py."""


def recuperar_documentos(consulta: str, api_key: str, k: int):
    """Busca en ChromaDB las k fichas más cercanas a la consulta.

    Devuelve una tupla (contexto, fuentes):
    - contexto: texto de las fichas, cada una precedida por su ruta, listo para
      insertarlo en el {contexto} del prompt técnico.
    - fuentes: lista con la ruta de cada ficha recuperada (p. ej. "02_backend/django.md").
    """
    if not consulta.strip():
        raise ValueError("La consulta de recuperación no puede estar vacía.")

    # Comprobamos la base ANTES de abrirla: PersistentClient crearía una carpeta vacía.
    if not CHROMA_DB_PATH.exists():
        raise BaseDocumentalNoDisponible(
            "No existe la base documental. Ejecuta primero `python indexador.py`.")
    cliente = chromadb.PersistentClient(path=str(CHROMA_DB_PATH))
    try:
        coleccion = cliente.get_collection(COLLECTION_NAME)
    except Exception as error:
        raise BaseDocumentalNoDisponible(
            f"No se encuentra la colección «{COLLECTION_NAME}». "
            "Ejecuta primero `python indexador.py`.") from error
    total = coleccion.count()
    if total == 0:
        raise BaseDocumentalNoDisponible(
            "La colección está vacía. Ejecuta de nuevo `python indexador.py`.")

    # Convertimos la consulta en vector con el MISMO modelo que usó el indexador.
    embeddings = GoogleGenerativeAIEmbeddings(model=EMBEDDING_MODEL, google_api_key=api_key)
    vector = embeddings.embed_query(consulta)

    # Pedimos a ChromaDB los vectores más cercanos al de la consulta.
    resultado = coleccion.query(
        query_embeddings=[vector],
        n_results=min(k, total),
        include=["documents", "metadatas"],
    )
    textos = resultado["documents"][0]
    metadatos = resultado["metadatas"][0]

    fuentes = [meta["fuente"] for meta in metadatos]
    fragmentos = [f"[Fuente: {meta['fuente']}]\n{texto}"
                  for meta, texto in zip(metadatos, textos)]
    contexto = "\n\n---\n\n".join(fragmentos)
    return contexto, fuentes


if __name__ == "__main__":
    # Prueba rápida: python rag.py "tu consulta"   (requiere GOOGLE_API_KEY en el entorno)
    import os
    import sys

    consulta_prueba = " ".join(sys.argv[1:]) or "base de datos relacional y API REST para una tienda online"
    _, fuentes_prueba = recuperar_documentos(consulta_prueba, os.environ["GOOGLE_API_KEY"], SEARCH_K)
    print(f"Consulta: {consulta_prueba}")
    for ruta in fuentes_prueba:
        print(f"  - {ruta}")