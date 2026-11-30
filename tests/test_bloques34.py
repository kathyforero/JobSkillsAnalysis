"""
Pruebas de los Bloques 3 y 4 (no necesitan los datos reales).

    python tests/test_bloques34.py
"""
import csv
import importlib.util
import os
import random
import sys
import tempfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

from roles_reglas import clasificar_titulo  # noqa: E402
from diccionario import Diccionario  # noqa: E402
from diccionario.diccionario import correr_pruebas  # noqa: E402

spec = importlib.util.spec_from_file_location("validacion", RAIZ / "03b_validacion_roles.py")
validacion = importlib.util.module_from_spec(spec)
spec.loader.exec_module(validacion)

CASOS_ROLES = [
    ("Senior Data Analyst", "DA", None),
    ("Data Analyst II", "DA", None),
    ("data-analyst intern", "DA", None),
    ("Marketing Data Analyst (Remote)", "DA", None),
    ("Analista de Datos Jr.", "DA", None),
    ("Analistas de datos", "DA", None),
    ("Data Scientist", "DS", None),
    ("Lead Data Scientist - NLP", "DS", None),
    ("Científica de Datos", "DS", None),
    ("CIENTÍFICO DE DATOS SENIOR", "DS", None),
    ("Data Engineer", "DE", None),
    ("Big Data Engineer", "DE", None),
    ("Ingeniera de Datos", "DE", None),
    # títulos que arrastran el bug de 01_extraccion.py siguen clasificando
    ('"Senior Data Engineer"@en <https://jobs.example.com/1>', "DE", None),
    ("Data Analyst / Data Scientist", None, "multirol"),
    ("Recruiter for Data Engineers", None, "otro_sentido"),
    ("Data Science Instructor - Data Scientist Bootcamp", None, "otro_sentido"),
    ("Profesor de Analista de Datos", None, "otro_sentido"),
    ("Data Entry Clerk", None, "sin_rol"),
    ("Data Entry Analyst", None, "sin_rol"),
    ("Data Engineering Manager", None, "sin_rol"),
    ("Analytics Engineer", None, "sin_rol"),
    ("Data Architect", None, "sin_rol"),
    ("Business Analyst", None, "sin_rol"),
    ("Database Analyst", None, "sin_rol"),
]


def test_roles():
    fallos = 0
    for titulo, rol, motivo in CASOS_ROLES:
        r = clasificar_titulo(titulo)
        if r != (rol, motivo):
            fallos += 1
            print(f"  FALLA rol: {titulo!r} -> {r}, esperado {(rol, motivo)}")
    print(f"Roles: {len(CASOS_ROLES) - fallos}/{len(CASOS_ROLES)} correctos")
    return fallos == 0


def test_diccionario():
    return correr_pruebas(Diccionario.cargar())


def test_kappa():
    # Ejemplo con valor conocido: po = 0,8; pe = 0,5 -> kappa = 0,6
    a = ["DA"] * 5 + ["DS"] * 5
    b = ["DA"] * 4 + ["DS"] + ["DS"] * 4 + ["DA"]
    k, po = validacion.kappa_cohen(a, b, ["DA", "DS"])
    ok = abs(k - 0.6) < 1e-9 and abs(po - 0.8) < 1e-9
    print(f"Kappa: {'correcto' if ok else f'FALLA ({k})'}")
    return ok


def test_metricas_punta_a_punta():
    """Simula una validación completa: clave, dos anotadores, consenso."""
    rnd = random.Random(1)
    etiquetas = ["DA", "DS", "DE", "NINGUNO"]
    with tempfile.TemporaryDirectory() as tmp:
        cwd = os.getcwd()
        os.chdir(tmp)
        try:
            os.makedirs(validacion.CARPETA)
            ids = [f"V{i:03d}" for i in range(1, 601)]
            auto = [etiquetas[i % 4] for i in range(600)]
            with open(f"{validacion.CARPETA}/clave_NO_COMPARTIR.csv", "w", newline="", encoding="utf-8") as f:
                w = csv.writer(f)
                w.writerow(["id_muestra", "titulo", "periodo", "motivo_descarte", "etiqueta_auto"])
                for i, e in zip(ids, auto):
                    w.writerow([i, f"titulo {i}", "anterior", "", e])
            for anot, err in (("A", 0.03), ("B", 0.05)):
                with open(f"{validacion.CARPETA}/anotador_{anot}.csv", "w", newline="", encoding="utf-8-sig") as f:
                    w = csv.writer(f)
                    w.writerow(["id_muestra", "titulo", "etiqueta", "comentario"])
                    for i, e in zip(ids, auto):
                        w.writerow([i, "", rnd.choice(etiquetas) if rnd.random() < err else e.lower(), ""])

            class Args:
                anotador_a = f"{validacion.CARPETA}/anotador_A.csv"
                anotador_b = f"{validacion.CARPETA}/anotador_B.csv"

            validacion.cmd_metricas(Args)  # 1.ª corrida: crea el archivo de desacuerdos
            ruta = f"{validacion.CARPETA}/desacuerdos_consenso.csv"
            filas = list(csv.DictReader(open(ruta, encoding="utf-8-sig")))
            clave = {i: e for i, e in zip(ids, auto)}
            with open(ruta, "w", newline="", encoding="utf-8-sig") as f:
                w = csv.DictWriter(f, fieldnames=filas[0].keys())
                w.writeheader()
                for r in filas:
                    r["consenso"] = clave[r["id_muestra"]]
                    w.writerow(r)
            validacion.cmd_metricas(Args)  # 2.ª corrida: con consenso completo
            tabla = list(csv.DictReader(open(f"{validacion.CARPETA}/tabla_validacion_roles.csv", encoding="utf-8")))
            ok = os.path.exists(f"{validacion.CARPETA}/tabla_validacion_roles.tex") and len(tabla) == 4
        finally:
            os.chdir(cwd)
    print(f"Métricas punta a punta: {'correcto' if ok else 'FALLA'}")
    return ok


if __name__ == "__main__":
    resultados = [test_roles(), test_diccionario(), test_kappa(), test_metricas_punta_a_punta()]
    print("\nTODO OK" if all(resultados) else "\nHAY FALLAS")
    sys.exit(0 if all(resultados) else 1)
