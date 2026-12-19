# """Carga cada Markdown con Unstructured y lo indexa como un documento en ChromaDB."""
# import os
# from getpass import getpass


# from config import CORPUS_PATH


# def indexar() -> None:
#     """Carga los Markdown, los indexa y muestra los registros almacenados."""
#     # 1. Obtenemos la clave del proveedor.
#     api_key = os.environ.get("GOOGLE_API_KEY", "").strip()
#     if not api_key:
#         api_key = getpass("Introduce tu API key de Google (entrada oculta): ").strip()
#     if not api_key:
#         raise ValueError("La API key no puede estar vacía. No se ha modificado la base.")

#     # 2. Cargamos un documento por Markdown, sin fragmentación.
#     archivos = sorted(archivo for archivo in CORPUS_PATH.rglob("*")
#                       if archivo.is_file() and archivo.suffix.lower() == ".md")
#     if not archivos:
#         raise ValueError(f"No hay documentos Markdown en {CORPUS_PATH}")

#     # TODO LOADER

#     # 3. Configuramos embeddings e indexamos en lotes.
#     # TODO

#     # Indexamos. Previamente borramos la colección en caso de que exista
#     # TODO

#     # 4. Comprobamos y mostramos lo guardado en ChromaDB.
#     # TODO


# if __name__ == "__main__":
#     indexar()
"""Carga cada Markdown con Unstructured y lo indexa como un documento en ChromaDB."""
import os
from getpass import getpass

import chromadb
from langchain_community.document_loaders import UnstructuredMarkdownLoader
from langchain_google_genai import GoogleGenerativeAIEmbeddings

from config import (BATCH_SIZE, CHROMA_DB_PATH, COLLECTION_NAME, CORPUS_PATH,
                    EMBEDDING_MODEL)


def indexar() -> None:
    """Carga los Markdown, los indexa y muestra los registros almacenados."""
    # 1. Obtenemos la clave del proveedor.
    api_key = os.environ.get("GOOGLE_API_KEY", "").strip()
    if not api_key:
        api_key = getpass("Introduce tu API key de Google (entrada oculta): ").strip()
    if not api_key:
        raise ValueError("La API key no puede estar vacía. No se ha modificado la base.")

    # 2. Cargamos un documento por Markdown, sin fragmentación.
    archivos = sorted(archivo for archivo in CORPUS_PATH.rglob("*")
                      if archivo.is_file() and archivo.suffix.lower() == ".md")
    if not archivos:
        raise ValueError(f"No hay documentos Markdown en {CORPUS_PATH}")

    documentos = []
    for archivo in archivos:
        # mode="single" devuelve el archivo entero como un único Document.
        documento = UnstructuredMarkdownLoader(str(archivo), mode="single").load()[0]
        if not documento.page_content.strip():
            print(f"Aviso: {archivo.name} está vacío y no se indexa.")
            continue
        primera_linea = archivo.read_text(encoding="utf-8").splitlines()[0]
        documento.metadata = {
            "fuente": archivo.relative_to(CORPUS_PATH).as_posix(),
            "area": archivo.parent.name,
            "titulo": primera_linea.lstrip("#").strip(),
        }
        documentos.append(documento)
    print(f"Cargados {len(documentos)} documentos desde {CORPUS_PATH}")

    # 3. Configuramos embeddings y los calculamos en lotes.
    # Se calculan ANTES de tocar la base: si la clave falla, la base anterior sigue intacta.
    embeddings = GoogleGenerativeAIEmbeddings(model=EMBEDDING_MODEL, google_api_key=api_key)
    textos = [documento.page_content for documento in documentos]
    vectores = []
    for inicio in range(0, len(textos), BATCH_SIZE):
        lote = textos[inicio:inicio + BATCH_SIZE]
        vectores.extend(embeddings.embed_documents(lote))
        print(f"Embeddings calculados: {len(vectores)}/{len(textos)}")

    # Indexamos. Previamente borramos la colección en caso de que exista.
    cliente = chromadb.PersistentClient(path=str(CHROMA_DB_PATH))
    if COLLECTION_NAME in [coleccion.name for coleccion in cliente.list_collections()]:
        cliente.delete_collection(COLLECTION_NAME)
        print(f"Colección anterior «{COLLECTION_NAME}» eliminada.")
    coleccion = cliente.create_collection(COLLECTION_NAME)
    coleccion.add(
        ids=[documento.metadata["fuente"] for documento in documentos],
        embeddings=vectores,
        documents=textos,
        metadatas=[documento.metadata for documento in documentos],
    )

    # 4. Comprobamos y mostramos lo guardado en ChromaDB.
    total = coleccion.count()
    if total != len(documentos):
        raise RuntimeError(f"Se esperaban {len(documentos)} registros y hay {total}.")
    guardado = coleccion.get(include=["metadatas", "documents"])
    print(f"\nColección «{COLLECTION_NAME}» en {CHROMA_DB_PATH}: {total} registros")
    for metadatos, texto in zip(guardado["metadatas"], guardado["documents"]):
        print(f"  - {metadatos['fuente']} | {metadatos['titulo']} | {len(texto)} caracteres")


if __name__ == "__main__":
    indexar()
