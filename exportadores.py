# """Exportaciones deterministas desde datos validados: no requieren un LLM."""


# def prd_a_markdown(prd) -> str:
#     pass


# def documento_tecnico_a_markdown(documento) -> str:
#     pass


# def historias_a_csv(prd) -> str:
#     pass


"""Exportaciones deterministas desde datos validados: no requieren un LLM."""
import csv
import io


def _celda(texto: str) -> str:
    """Prepara un texto para una celda de tabla Markdown: una sola línea y sin '|' sueltos."""
    return " ".join(str(texto).split()).replace("|", "\\|")


def _lista(elementos: list[str], vacio: str) -> str:
    """Convierte una lista en viñetas Markdown; si está vacía, indica que no hay elementos."""
    if not elementos:
        return f"- {vacio}"
    return "\n".join(f"- {elemento}" for elemento in elementos)


def prd_a_markdown(prd) -> str:
    lineas = [
        "# PRD",
        "",
        "## 1. Introducción",
        "",
        prd.introduccion.strip(),
        "",
        "## 2. Objetivos de la aplicación",
        "",
        _lista(prd.objetivos, "Sin objetivos definidos."),
        "",
        "## 3. Casos de uso",
        "",
        "| Identificador | Nombre | Actor | Descripción |",
        "|---|---|---|---|",
    ]
    for caso in prd.casos_uso:
        lineas.append(f"| {_celda(caso.identificador)} | {_celda(caso.nombre)} | "
                      f"{_celda(caso.actor)} | {_celda(caso.descripcion)} |")
    lineas += ["", "## 4. Historias de usuario", ""]
    for historia in prd.historias_usuario:
        lineas += [
            f"### {historia.identificador}. {historia.titulo}",
            "",
            f"**Caso de uso asociado:** {historia.caso_uso_asociado}.",
            "",
            historia.enunciado.strip(),
            "",
            "**Criterios de aceptación**",
            "",
            _lista(historia.criterios_aceptacion, "Sin criterios de aceptación definidos."),
            "",
        ]
    return "\n".join(lineas).rstrip() + "\n"


def documento_tecnico_a_markdown(documento) -> str:
    lineas = [
        "# Documento técnico",
        "",
        "## 1. Contexto y restricciones",
        "",
        documento.contexto_restricciones.strip(),
        "",
        "## 2. Tecnologías seleccionadas",
        "",
    ]
    for tecnologia in documento.tecnologias:
        lineas += [
            f"### {tecnologia.nombre}",
            "",
            f"**Estado:** {tecnologia.estado}.",
            "",
            f"**Función:** {tecnologia.funcion}",
            "",
            f"**Justificación:** {tecnologia.justificacion}",
            "",
        ]
    lineas += [
        "## 3. Organización e integración de componentes",
        "",
        documento.organizacion_integracion.strip(),
        "",
        "## 4. Reglas de desarrollo",
        "",
        _lista(documento.reglas_desarrollo, "Sin reglas de desarrollo definidas."),
        "",
        "## 5. Fuentes y decisiones pendientes",
        "",
        _lista([f"**{fuente.fuente}:** {fuente.uso}" for fuente in documento.fuentes],
               "No se han utilizado fuentes del corpus."),
        "",
        "**Decisiones pendientes**",
        "",
        _lista(documento.decisiones_pendientes, "No hay decisiones pendientes registradas."),
    ]
    return "\n".join(lineas).rstrip() + "\n"


def historias_a_csv(prd) -> str:
    """Genera un CSV con una fila por historia, con las columnas que Jira usa al importar."""
    salida = io.StringIO()
    escritor = csv.writer(salida, lineterminator="\n")
    escritor.writerow(["Summary", "Issue Type", "Description", "Labels"])
    for historia in prd.historias_usuario:
        descripcion = (
            f"{historia.enunciado.strip()}\n\n"
            f"Caso de uso: {historia.caso_uso_asociado}\n\n"
            "Criterios de aceptación:\n"
            + "\n".join(f"- {criterio}" for criterio in historia.criterios_aceptacion)
        )
        escritor.writerow([f"{historia.identificador}. {historia.titulo}", "Story",
                           descripcion, "speclab"])
    return salida.getvalue()