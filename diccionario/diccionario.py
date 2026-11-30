"""
Bloque 4 - Diccionario de competencias técnicas (instrumento de medición).

Carga diccionario_competencias_v1.0.csv, compila una expresión regular por
competencia, aplica las reglas de contexto y permite:

  python diccionario/diccionario.py validar      # compila todo y corre las pruebas
  python diccionario/diccionario.py congelar     # guarda la huella SHA-256 de la versión
  python diccionario/diccionario.py resumen      # tabla por categoría (CSV + LaTeX)
  python diccionario/diccionario.py buscar "texto de una oferta"

Uso desde otro script (Bloque 5, extracción):

  from diccionario import Diccionario
  d = Diccionario.cargar("diccionario_competencias_v1.0.csv")
  ids = d.buscar(titulo, descripcion)          # {'C1_01', 'C2_01', ...}
  M = d.matriz_binaria(df, "titulo", "descripcion")

Convenciones del CSV:
  * variantes_en / variantes_es: separadas por "|", en minúsculas y SIN tildes.
    El texto se pasa a minúsculas y se le quitan las tildes antes de buscar.
    Espacios y guiones dentro de una variante aceptan "power bi", "power-bi"
    y "powerbi". Cada variante acepta plural con "s" o "es".
  * patron_regex: expresión adicional sobre el texto en minúsculas sin tildes.
  * patron_mayusculas: expresión sobre el texto original sin tildes (para siglas
    como RAG, que en minúsculas se confunden con palabras comunes).
  * excluir_contexto: términos separados por "|". Si aparecen a menos de
    VENTANA caracteres de una coincidencia, esa coincidencia no cuenta. La
    competencia cuenta si al menos una coincidencia sobrevive.
"""
from __future__ import annotations

import csv
import hashlib
import json
import re
import sys
import unicodedata
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

VENTANA = 40
CATEGORIAS = {
    "C1": "Programación",
    "C2": "Bases de datos",
    "C3": "Visualización y BI",
    "C4": "Estadística",
    "C5": "Aprendizaje automático",
    "C6": "Ingeniería de datos",
    "C7": "Nube y plataformas",
    "C8": "IA generativa",
}
AQUI = Path(__file__).resolve().parent
CSV_POR_DEFECTO = AQUI / "diccionario_competencias_v1.0.csv"


def normalizar(texto: str, minusculas: bool = True) -> str:
    """Quita tildes (á->a, ñ->n) y, por defecto, pasa a minúsculas."""
    if not isinstance(texto, str):
        return ""
    t = unicodedata.normalize("NFKD", texto)
    t = "".join(c for c in t if not unicodedata.combining(c))
    t = re.sub(r"\s+", " ", t)
    return t.lower() if minusculas else t


def _variante_a_regex(v: str) -> str:
    v = v.strip()
    partes = re.split(r"[\s\-]+", v)
    cuerpo = r"[\s\-]*".join(re.escape(p) for p in partes if p)
    return rf"(?<![a-z0-9]){cuerpo}(?:s|es)?(?![a-z0-9])"


@dataclass
class Competencia:
    id: str
    categoria: str
    nombre: str
    regex_min: re.Pattern | None
    regex_may: re.Pattern | None
    excluir: re.Pattern | None
    origen: str = ""
    fila: dict = field(default_factory=dict)

    def coincide(self, t_min: str, t_orig: str) -> bool:
        for regex, texto in ((self.regex_min, t_min), (self.regex_may, t_orig)):
            if regex is None:
                continue
            for m in regex.finditer(texto):
                if self.excluir is None:
                    return True
                ini, fin = max(0, m.start() - VENTANA), m.end() + VENTANA
                if not self.excluir.search(t_min[ini:fin]):
                    return True
        return False


class Diccionario:
    def __init__(self, competencias: list[Competencia], ruta: Path):
        self.competencias = competencias
        self.ruta = ruta
        self.por_id = {c.id: c for c in competencias}

    # ------------------------------------------------------------------ carga
    @classmethod
    def cargar(cls, ruta: str | Path = CSV_POR_DEFECTO) -> "Diccionario":
        ruta = Path(ruta)
        comps = []
        with open(ruta, encoding="utf-8") as f:
            for fila in csv.DictReader(f):
                partes = []
                for col in ("variantes_en", "variantes_es"):
                    for v in (fila.get(col) or "").split("|"):
                        if v.strip():
                            partes.append(_variante_a_regex(normalizar(v)))
                if (fila.get("patron_regex") or "").strip():
                    partes.append(f"(?:{fila['patron_regex'].strip()})")
                regex_min = re.compile("|".join(partes)) if partes else None
                pm = (fila.get("patron_mayusculas") or "").strip()
                regex_may = re.compile(pm) if pm else None
                ex = [normalizar(e) for e in (fila.get("excluir_contexto") or "").split("|") if e.strip()]
                excluir = re.compile("|".join(re.escape(e) for e in ex)) if ex else None
                if fila["categoria"] not in CATEGORIAS:
                    raise ValueError(f"{fila['id']}: categoría desconocida {fila['categoria']}")
                comps.append(Competencia(fila["id"], fila["categoria"], fila["competencia"],
                                         regex_min, regex_may, excluir, fila.get("origen", ""), fila))
        ids = [c.id for c in comps]
        dup = {i for i in ids if ids.count(i) > 1}
        if dup:
            raise ValueError(f"IDs repetidos: {dup}")
        return cls(comps, ruta)

    # --------------------------------------------------------------- búsqueda
    def buscar(self, titulo: str = "", descripcion: str = "") -> set[str]:
        texto = f"{titulo or ''} \n {descripcion or ''}"
        t_min = normalizar(texto)
        t_orig = normalizar(texto, minusculas=False)
        return {c.id for c in self.competencias if c.coincide(t_min, t_orig)}

    def categorias_de(self, ids: set[str]) -> set[str]:
        return {self.por_id[i].categoria for i in ids}

    def matriz_binaria(self, df, col_titulo="titulo", col_desc="descripcion", col_id=None):
        """Devuelve la matriz M: una fila por oferta, una columna 0/1 por
        competencia y una por categoría (C1..C8 = 1 si aparece alguna)."""
        import pandas as pd
        filas = []
        for tit, desc in zip(df[col_titulo], df[col_desc]):
            ids = self.buscar(tit, desc)
            fila = {c.id: int(c.id in ids) for c in self.competencias}
            cats = self.categorias_de(ids)
            fila.update({k: int(k in cats) for k in CATEGORIAS})
            filas.append(fila)
        M = pd.DataFrame(filas, index=df.index)
        if col_id:
            M.insert(0, col_id, df[col_id].values)
        return M

    # ---------------------------------------------------------------- versión
    def huella(self) -> str:
        return hashlib.sha256(self.ruta.read_bytes()).hexdigest()

    def congelar(self, version="1.0"):
        info = {
            "version": version,
            "archivo": self.ruta.name,
            "sha256": self.huella(),
            "competencias": len(self.competencias),
            "por_categoria": {k: sum(c.categoria == k for c in self.competencias) for k in CATEGORIAS},
            "congelado_en": datetime.now().isoformat(timespec="seconds"),
        }
        destino = self.ruta.with_name(f"diccionario_v{version}_congelado.json")
        destino.write_text(json.dumps(info, indent=2, ensure_ascii=False), encoding="utf-8")
        return destino, info

    def resumen(self, carpeta: Path):
        import pandas as pd
        filas = []
        for k, nombre in CATEGORIAS.items():
            cs = [c for c in self.competencias if c.categoria == k]
            filas.append({"categoria": k, "nombre": nombre, "n_competencias": len(cs),
                          "ejemplos": ", ".join(c.nombre for c in cs[:4])})
        df = pd.DataFrame(filas)
        carpeta.mkdir(parents=True, exist_ok=True)
        df.to_csv(carpeta / "resumen_diccionario.csv", index=False, encoding="utf-8")
        lineas = [r"\begin{table}[!t]", r"\caption{Categorías del diccionario de competencias técnicas (v1.0)}",
                  r"\label{tab:diccionario}", r"\centering\footnotesize",
                  r"\begin{tabular}{@{}llc@{}}", r"\toprule", r"Categoría & Ejemplos & $n$ \\", r"\midrule"]
        for f in filas:
            lineas.append(f"{f['categoria']}. {f['nombre']} & {_tex(f['ejemplos'])} & {f['n_competencias']} \\\\")
        lineas += [r"\midrule", f"Total & & {len(self.competencias)} \\\\", r"\bottomrule", r"\end{tabular}", r"\end{table}"]
        (carpeta / "tabla_diccionario.tex").write_text("\n".join(lineas), encoding="utf-8")
        return df


def _tex(s: str) -> str:
    for a, b in (("&", r"\&"), ("%", r"\%"), ("#", r"\#"), ("_", r"\_")):
        s = s.replace(a, b)
    return s


# ------------------------------------------------------------------- pruebas
# (texto, competencias que DEBEN aparecer, competencias que NO deben aparecer)
PRUEBAS = [
    ("Experience with Python, SQL and Tableau", {"C1_01", "C2_01", "C3_01"}, set()),
    ("Dominio de Python y R para análisis estadístico", {"C1_01", "C1_02", "C4_01"}, set()),
    ("Strong R programming skills", {"C1_02"}, set()),
    ("Python/R, SQL", {"C1_01", "C1_02", "C2_01"}, set()),
    ("You will excel in a fast-paced team", set(), {"C3_05"}),
    ("Advanced Excel and Power-BI dashboards", {"C3_05", "C3_02", "C3_11"}, set()),
    ("Manejo de Excel avanzado y PowerBI", {"C3_05", "C3_02"}, set()),
    ("Run regression testing for the QA suite", set(), {"C4_05"}),
    ("Build logistic regression and A/B testing frameworks", {"C4_05", "C4_04"}, set()),
    ("Modelos de regresión lineal", {"C4_05"}, set()),
    ("HVAC technician: check airflow in ducts", set(), {"C6_03"}),
    ("Orchestrate pipelines with Apache Airflow and dbt", {"C6_03", "C6_05"}, set()),
    ("Experience with RAG and vector databases like Pinecone", {"C8_04", "C8_08"}, set()),
    ("Clean rags and towels", set(), {"C8_04"}),
    ("Experience with LLMs, prompt engineering and LangChain", {"C8_02", "C8_03", "C8_05"}, set()),
    ("Conocimientos de IA generativa y modelos de lenguaje de gran tamaño", {"C8_01", "C8_02"}, set()),
    ("Ingeniería de prompts con ChatGPT y GPT-4", {"C8_03", "C8_06"}, set()),
    ("Maintain power transformers in the substation", set(), {"C8_07"}),
    ("Fine-tuning of LLMs with LoRA", {"C8_10", "C8_02"}, set()),
    ("Fine-tune our hiring process", set(), {"C8_10"}),
    ("Spark joy in our customers", set(), {"C6_02"}),
    ("Big data with PySpark on Databricks and AWS", {"C6_02", "C7_04", "C7_01"}, set()),
    ("Oracle EBS financials consultant", set(), {"C2_05"}),
    ("Oracle and PostgreSQL databases", {"C2_05", "C2_02"}, set()),
    ("Java developer, not JavaScript", {"C1_04", "C1_09"}, set()),
    ("JavaScript only", {"C1_09"}, {"C1_04"}),
    ("C++ and C# experience", {"C1_07", "C1_08"}, set()),
    ("Aprendizaje automático con scikit-learn y TensorFlow", {"C5_01", "C5_03", "C5_04"}, set()),
    ("DBT therapist for dialectical behavior therapy", set(), {"C6_05"}),
    ("Visualización de datos y tableros de control", {"C3_10", "C3_11"}, set()),
    ("ETL con SSIS hacia el almacén de datos", {"C6_01", "C6_08", "C6_10"}, set()),
    ("Mysql and MongoDB", {"C2_03", "C2_06"}, {"C2_01"}),
]


def correr_pruebas(d: Diccionario) -> bool:
    fallos = 0
    for texto, deben, no_deben in PRUEBAS:
        r = d.buscar(texto)
        faltan, sobran = deben - r, no_deben & r
        if faltan or sobran:
            fallos += 1
            print(f"  FALLA: {texto!r}\n     faltan={sorted(faltan)} sobran={sorted(sobran)} obtenido={sorted(r)}")
    print(f"Pruebas: {len(PRUEBAS) - fallos}/{len(PRUEBAS)} correctas")
    return fallos == 0


if __name__ == "__main__":
    accion = sys.argv[1] if len(sys.argv) > 1 else "validar"
    ruta = CSV_POR_DEFECTO
    d = Diccionario.cargar(ruta)
    if accion == "validar":
        print(f"{len(d.competencias)} competencias cargadas de {ruta.name}")
        for k, n in CATEGORIAS.items():
            print(f"  {k} {n}: {sum(c.categoria == k for c in d.competencias)}")
        sys.exit(0 if correr_pruebas(d) else 1)
    elif accion == "congelar":
        if not correr_pruebas(d):
            sys.exit("No se congela: hay pruebas que fallan.")
        destino, info = d.congelar()
        print(f"Congelado en {destino.name}: sha256={info['sha256'][:16]}...")
    elif accion == "resumen":
        print(d.resumen(AQUI.parent / "resultados" / "bloque4").to_string(index=False))
    elif accion == "buscar":
        texto = " ".join(sys.argv[2:])
        for i in sorted(d.buscar(texto)):
            print(i, d.por_id[i].nombre)
    else:
        sys.exit(__doc__)
