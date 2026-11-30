"""
Reglas del Bloque 3 (clasificación de roles por título).

Las expresiones se escriben SIN lookahead/lookbehind para que funcionen igual
en Polars (motor de regex de Rust) y en el módulo `re` de Python, que se usa
en las pruebas. Se aplican sobre el título en minúsculas.
"""
import re

ROLES = {
    "DA": "Data Analyst",
    "DS": "Data Scientist",
    "DE": "Data Engineer",
}

PATRONES_ROL = {
    "DA": r"\b(data[\s\-_/]+analysts?|analistas?[\s\-]+de[\s\-]+datos)\b",
    "DS": r"\b(data[\s\-_/]+scientists?|cient[ií]fic[oa]s?[\s\-]+de[\s\-]+datos)\b",
    "DE": r"\b(data[\s\-_/]+engineers?|ingenier[oa]s?[\s\-]+de[\s\-]+datos)\b",
}

# Títulos que contienen el rol pero con otro sentido, o que no son el puesto
# en sí (reclutadores, docentes, cursos). Se descartan como "otro_sentido".
PATRON_OTRO_SENTIDO = (
    r"data\s*entry|entrada\s+de\s+datos|digitador|captura\s+de\s+datos"
    r"|recruit|reclut|talent\s+acquisition|headhunt"
    r"|teacher|instructor|profesor|docente|\btutor\b|trainer|capacitador"
    r"|bootcamp|\bcourse\b|\bcurso\b|diplomado"
)

# Para la muestra de validación: descartados "cercanos" que ponen a prueba las reglas.
PATRON_CERCANO = r"\bdata\b|\bdatos\b|analyst|analista|scientist|cient[ií]fic|engineer|ingenier"

PERIODOS = {
    "anterior": ("2021-01-01", "2022-12-31"),
    "posterior": ("2023-01-01", "2024-12-31"),
}

MOTIVOS_DESCARTE = ["sin_rol", "otro_sentido", "multirol", "sin_fecha_o_fuera_de_rango"]

_R_ROL = {k: re.compile(v) for k, v in PATRONES_ROL.items()}
_R_OTRO = re.compile(PATRON_OTRO_SENTIDO)


def clasificar_titulo(titulo):
    """Versión en Python puro de la regla (la misma lógica que 03_roles_periodo.py).
    Devuelve (rol, motivo_descarte); uno de los dos es None."""
    t = (titulo or "").lower()
    roles = [k for k, r in _R_ROL.items() if r.search(t)]
    if not roles:
        return None, "sin_rol"
    if _R_OTRO.search(t):
        return None, "otro_sentido"
    if len(roles) > 1:
        return None, "multirol"
    return roles[0], None
