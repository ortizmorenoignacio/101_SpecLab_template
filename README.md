# Guía de ejecución de SpecLab

SpecLab es un asistente conversacional que ayuda a definir un producto de software. A partir de una conversación genera un **PRD** (con casos de uso e historias de usuario) y, tras recoger las preferencias técnicas del usuario, un **documento técnico** fundamentado en un corpus de 46 fichas mediante RAG. Ambos documentos se pueden descargar en Markdown, y las historias de usuario también en CSV para importarlas en Jira.

## 1. Requisitos

- **Python 3.11** (versión con la que se ha probado; 3.12 debería funcionar).
- Una **API key de Gemini**, que se obtiene en [Google AI Studio](https://aistudio.google.com/). El plan gratuito es suficiente, pero tiene límites de uso por minuto (ver «Solución de problemas»).
- Conexión a Internet, porque los embeddings y el modelo de chat se consultan a la API de Google.

## 2. Instalación

Desde la carpeta del proyecto:

```bash
python -m venv .venv
# Windows (PowerShell):  .venv\Scripts\Activate.ps1
# Windows (cmd):         .venv\Scripts\activate.bat
# macOS / Linux:         source .venv/bin/activate
pip install -r requirements.txt
```

Las dependencias están fijadas en `requirements.txt` con las versiones utilizadas en las pruebas: `chromadb`, `langchain-core`, `langchain-google-genai`, `langchain-community`, `unstructured[md]`, `pydantic` y `streamlit`.

## 3. Configuración

**API key.** No se guarda en ningún archivo del repositorio. Hay dos formas de proporcionarla:

1. Como variable de entorno antes de ejecutar (recomendado, la usan el indexador y la app):

   ```bash
   # Windows (PowerShell)
   $env:GOOGLE_API_KEY="tu_clave"
   # macOS / Linux
   export GOOGLE_API_KEY="tu_clave"
   ```

2. Escribiéndola en el campo «API key de Google» de la barra lateral de la aplicación (el indexador, si no encuentra la variable, la pide por consola con la entrada oculta).

**Parámetros del proyecto** (`config.py`):

| Parámetro         | Valor                                      | Uso                                                                                   |
| ----------------- | ------------------------------------------ | ------------------------------------------------------------------------------------- |
| `CORPUS_PATH`     | `corpus/`                                  | Carpeta con las 46 fichas Markdown                                                    |
| `CHROMA_DB_PATH`  | `chroma_db/`                               | Base vectorial generada por el indexador                                              |
| `COLLECTION_NAME` | `speclab`                                  | Colección de ChromaDB                                                                 |
| `EMBEDDING_MODEL` | `gemini-embedding-001`                     | Modelo de embeddings (indexador y RAG deben usar el mismo)                            |
| `MODELOS`         | `gemini-flash-latest`, `gemini-pro-latest` | Opciones del selector de modelo                                                       |
| `TEMPERATURE`     | `0.2`                                      | Valor inicial de la temperatura                                                       |
| `SEARCH_K`        | `3`                                        | Valor inicial del selector de fichas recuperadas (ajustable de 1 a 10 en la interfaz) |
| `BATCH_SIZE`      | `16`                                       | Fichas por petición de embeddings en la indexación                                    |

## 4. Preparación: indexar el corpus

Hay que ejecutarlo **una vez**, y repetirlo solo si cambia el corpus:

```bash
python indexador.py
```

Carga cada ficha Markdown como un único documento (sin fragmentar), calcula su embedding con Gemini y lo guarda en ChromaDB junto con su texto y su ruta de origen. Al terminar lista las 46 fichas indexadas. Si la API devuelve un error de cuota (429), el script espera 60 segundos y reintenta (hasta 5 veces), así que en el plan gratuito puede tardar unos minutos. Los embeddings se calculan antes de modificar la base, de modo que un fallo no deja la colección a medias.

## 5. Ejecución

```bash
streamlit run app.py
```

Se abre en `http://localhost:8501`. Si Windows pregunta por el firewall, puedes cancelar el aviso; para que la app solo escuche en tu equipo usa `streamlit run app.py --server.address localhost`.

## 6. Uso

1. **Configuración (barra lateral):** API key, modelo, temperatura y número de fichas recuperadas (`k`).
2. **Definición:** en la pestaña _Conversación_, cuenta tu idea. El asistente hace una pregunta de aclaración por turno y avisa cuando hay información suficiente.
3. **PRD:** pulsa **Generar PRD**. Se muestra en la pestaña _PRD_ con sus descargas (`PRD.md` y `historias_usuario.csv`). La fase pasa a _técnica_.
4. **Preferencias técnicas:** el asistente recoge restricciones y decisiones en el mismo hilo.
5. **Documento técnico:** pulsa **Generar documento técnico**. Se recupera documentación del corpus, se genera el documento y aparece en su pestaña, con el desplegable de fichas recuperadas y la descarga `documento_tecnico.md`.
6. **Correcciones:** ver el apartado siguiente.

### Correcciones y documentos pendientes

| Situación                                               | Resultado                                                                                                |
| ------------------------------------------------------- | -------------------------------------------------------------------------------------------------------- |
| **Corregir el PRD** (botón visible tras generar el PRD) | Vuelve la fase a _producto_ y el PRD queda marcado como pendiente hasta regenerarlo.                     |
| **Regenerar PRD** correcto                              | Limpia el pendiente, vuelve a la fase técnica y, si ya había documento técnico, lo marca como pendiente. |
| Nuevo mensaje técnico tras generar el documento técnico | El documento técnico se marca como pendiente.                                                            |
| **Regenerar documento técnico** correcto                | Limpia su pendiente.                                                                                     |
| Cualquier generación que falla                          | Se conserva la última versión válida, se explica el error y la conversación no se pierde.                |

Las descargas usan siempre los resultados ya guardados en la sesión: no se vuelve a llamar al modelo. La recuperación del corpus solo se ejecuta al generar el documento técnico, nunca durante la conversación ni al exportar.

### Revisión de coherencia

Pydantic valida los tipos, pero no las relaciones. La pestaña _PRD_ avisa si una historia apunta a un caso de uso inexistente, si un caso de uso no tiene historias, si hay identificadores repetidos o si una historia no tiene criterios de aceptación. Aun así, conviene revisar a mano el contenido.

## 7. Estructura del proyecto

| Archivo           | Función                                                                        |
| ----------------- | ------------------------------------------------------------------------------ |
| `config.py`       | Rutas y parámetros compartidos                                                 |
| `esquemas.py`     | Modelos Pydantic de `PRD` y `DocumentoTecnico`                                 |
| `prompts.py`      | Prompts de conversación (producto y técnica) y de generación                   |
| `indexador.py`    | Carga el corpus, calcula embeddings y crea la colección de ChromaDB            |
| `rag.py`          | Recupera las fichas más cercanas a una consulta y devuelve contexto y fuentes  |
| `cadenas.py`      | Cadenas de LangChain: conversación, generación del PRD y del documento técnico |
| `exportadores.py` | Conversión de los documentos validados a Markdown y del PRD a CSV              |
| `app.py`          | Interfaz de Streamlit, estado de sesión y control de las fases                 |
| `corpus/`         | 46 fichas técnicas en Markdown                                                 |

## 8. Gestión de errores

La interfaz explica qué ha ocurrido y conserva el trabajo válido:

- **Clave no disponible:** si el campo está vacío, los botones y el chat muestran un aviso en lugar de llamar al modelo.
- **Ausencia de base documental:** al generar el documento técnico se indica que hay que ejecutar `python indexador.py`; el PRD y la conversación no se ven afectados.
- **Salida estructurada inválida o fallo del modelo:** se muestra el error y no se modifica ningún documento ya generado; si existía una versión anterior, sigue disponible.

Para provocar el error de salida inválida de forma reproducible, añade temporalmente como primera línea de `generar_prd` en `cadenas.py` la instrucción `PRD.model_validate({"introduccion": "x"})`, que lanza un `ValidationError`; recuerda quitarla después.

## 9. Solución de problemas

- **`429 RESOURCE_EXHAUSTED`:** se ha superado la cuota por minuto del plan gratuito. El indexador espera y reintenta solo; en la app, espera unos segundos y vuelve a pulsar. Si el mensaje habla de límite diario, hay que esperar al día siguiente o usar otra clave.
- **«No existe la base documental»:** ejecuta `python indexador.py` en la carpeta del proyecto.
- **`KeyError: 'GOOGLE_API_KEY'` al probar `rag.py`:** define la variable de entorno en esa misma terminal.
- **Aviso `langchain-community is being sunset`:** es informativo y no afecta al funcionamiento. El cartel de Unstructured se oculta con `UNSTRUCTURED_DISABLE_NOTICE=1`.
- **El CSV muestra mal las tildes en Excel:** el archivo es UTF-8 sin BOM; Jira lo importa correctamente y en Excel conviene usar «Datos > Desde texto/CSV» eligiendo UTF-8.

## 10. Alcance y límites conocidos

- La recuperación usa **una sola consulta** (el final del diálogo técnico más los objetivos del PRD) y devuelve las `k` fichas más cercanas. Con un stack de muchas piezas conviene subir `k`; una mejora posible sería lanzar una consulta por tema.
- El corpus no cubre cualquier tecnología. Cuando algo no aparece en las fichas, el documento debe indicarlo y dejarlo como decisión pendiente, pero la calidad final depende del modelo y debe revisarse.
- Las correcciones se detectan con reglas explícitas de Python (botón «Corregir el PRD» y mensajes posteriores a la generación), sin clasificar con un modelo cada mensaje.
- Las claves no se almacenan: se usan solo durante la sesión y no se incluyen en el repositorio (`.env` y `chroma_db/` están en `.gitignore`).
