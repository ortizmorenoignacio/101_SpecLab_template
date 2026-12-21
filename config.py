from pathlib import Path

DIRECTORIO = Path(__file__).resolve().parent
CORPUS_PATH = DIRECTORIO / "corpus"
CHROMA_DB_PATH = DIRECTORIO / "chroma_db"
COLLECTION_NAME = "speclab"
EMBEDDING_MODEL = "gemini-embedding-001"
MODELOS = ["gemini-flash-latest", "gemini-pro-latest"]
TEMPERATURE = 0.2
SEARCH_K = 3 #Cuantas fichas recupera el rag
BATCH_SIZE = 16 # Lo usa el indexador para enviar los embeddings en grupos de 16 y no las 46 fichas de golpe
