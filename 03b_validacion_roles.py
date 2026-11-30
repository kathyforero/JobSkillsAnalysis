"""
BLOQUE 3: validación manual de 600 títulos.

  python 03b_validacion_roles.py muestra   [--registro ./datos_roles/registro_clasificacion.parquet]
  python 03b_validacion_roles.py metricas

muestra:   150 títulos por rol (mitad por período) + 150 descartados, priorizando
           los "cercanos" (mencionan data, analyst, engineer...). Crea una ficha por
           anotador SIN la etiqueta automática y una clave aparte.
metricas:  kappa de Cohen entre anotadores (exigido >= 0,81). Crea un archivo de
           desacuerdos para que se resuelva el consenso y, con él, calcula la precisión,
           la exhaustividad y el F1 de las reglas por rol (exigido: precisión >= 0,90).
"""
import argparse
import csv
import os
import random
import sys
from collections import Counter

from roles_reglas import PATRON_CERCANO, ROLES

SEMILLA = 2026
CARPETA = "./validacion_roles"
ETIQUETAS = list(ROLES) + ["NINGUNO"]


# ------------------------------------------------------------------ muestra
def cmd_muestra(a):
    import polars as pl
    reg = pl.scan_parquet(a.registro)
    partes = []
    for k in ROLES:
        for per in ("anterior", "posterior"):
            sub = reg.filter((pl.col("rol") == k) & (pl.col("periodo") == per)).collect()
            n = min(len(sub), a.n_por_rol // 2)
            if n < a.n_por_rol // 2:
                print(f"Aviso: solo hay {len(sub)} títulos de {ROLES[k]} en {per}")
            partes.append(sub.sample(n, seed=SEMILLA))
    desc = reg.filter(pl.col("rol").is_null())
    cerc = desc.filter(pl.col("title").cast(pl.String).str.to_lowercase().str.contains(PATRON_CERCANO))
    cerc = cerc.collect()
    n_c = min(len(cerc), a.n_descartados)
    partes.append(cerc.sample(n_c, seed=SEMILLA))
    if n_c < a.n_descartados:
        resto = desc.filter(~pl.col("title").cast(pl.String).str.to_lowercase()
                            .str.contains(PATRON_CERCANO)).head(200_000).collect()
        partes.append(resto.sample(min(len(resto), a.n_descartados - n_c), seed=SEMILLA))

    m = pl.concat([p.select(["title", "rol", "periodo", "motivo_descarte"]) for p in partes])
    filas = m.to_dicts()
    random.Random(SEMILLA).shuffle(filas)

    os.makedirs(CARPETA, exist_ok=True)
    with open(f"{CARPETA}/clave_NO_COMPARTIR.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["id_muestra", "titulo", "periodo", "motivo_descarte", "etiqueta_auto"])
        for i, r in enumerate(filas, 1):
            w.writerow([f"V{i:03d}", r["title"], r["periodo"] or "", r["motivo_descarte"] or "", r["rol"] or "NINGUNO"])
    for anot in ("A", "B"):
        with open(f"{CARPETA}/anotador_{anot}.csv", "w", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f)
            w.writerow(["id_muestra", "titulo", "etiqueta", "comentario"])
            for i, r in enumerate(filas, 1):
                w.writerow([f"V{i:03d}", r["title"], "", ""])
    print(f"Muestra de {len(filas)} títulos en {CARPETA}/")
    print(Counter(r["rol"] or "NINGUNO" for r in filas))
    print("Valores permitidos en 'etiqueta': DA, DS, DE, NINGUNO")


# ----------------------------------------------------------------- métricas
def leer(ruta, enc="utf-8-sig"):
    with open(ruta, encoding=enc, newline="") as f:
        return list(csv.DictReader(f))


def kappa_cohen(a, b, etiquetas):
    n = len(a)
    po = sum(x == y for x, y in zip(a, b)) / n
    ca, cb = Counter(a), Counter(b)
    pe = sum(ca[e] * cb[e] for e in etiquetas) / (n * n)
    return (po - pe) / (1 - pe) if pe < 1 else 1.0, po


def prf(real, pred, etiqueta):
    tp = sum(r == etiqueta and p == etiqueta for r, p in zip(real, pred))
    fp = sum(r != etiqueta and p == etiqueta for r, p in zip(real, pred))
    fn = sum(r == etiqueta and p != etiqueta for r, p in zip(real, pred))
    p = tp / (tp + fp) if tp + fp else 0.0
    r = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * p * r / (p + r) if p + r else 0.0
    return p, r, f1, tp + fn


def cmd_metricas(a):
    clave = {r["id_muestra"]: r for r in leer(f"{CARPETA}/clave_NO_COMPARTIR.csv", "utf-8")}
    A = {r["id_muestra"]: (r["etiqueta"] or "").strip().upper() for r in leer(a.anotador_a)}
    B = {r["id_muestra"]: (r["etiqueta"] or "").strip().upper() for r in leer(a.anotador_b)}
    ids = sorted(clave)
    for nom, d in (("A", A), ("B", B)):
        malas = [i for i in ids if d.get(i) not in ETIQUETAS]
        if malas:
            sys.exit(f"Anotador {nom}: {len(malas)} etiquetas vacías o inválidas (ej. {malas[:3]})")

    kappa, acuerdo = kappa_cohen([A[i] for i in ids], [B[i] for i in ids], ETIQUETAS)
    desac = [i for i in ids if A[i] != B[i]]
    ruta_cons = f"{CARPETA}/desacuerdos_consenso.csv"
    consenso = {i: A[i] for i in ids if A[i] == B[i]}
    if os.path.exists(ruta_cons):  # no se sobrescribe lo que ya llenaron
        for r in leer(ruta_cons):
            e = (r.get("consenso") or "").strip().upper()
            if e in ETIQUETAS:
                consenso[r["id_muestra"]] = e
    elif desac:
        with open(ruta_cons, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f)
            w.writerow(["id_muestra", "titulo", "A", "B", "consenso"])
            for i in desac:
                w.writerow([i, clave[i]["titulo"], A[i], B[i], ""])
    pend = [i for i in ids if i not in consenso]
    ev = [i for i in ids if i in consenso]
    real = [consenso[i] for i in ev]
    auto = [clave[i]["etiqueta_auto"] for i in ev]

    tabla = []
    for e in ETIQUETAS:
        p, r, f1, n = prf(real, auto, e)
        tabla.append((ROLES.get(e, "Ninguno (descartado)"), p, r, f1, n))
    with open(f"{CARPETA}/tabla_validacion_roles.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["rol", "precision", "exhaustividad", "f1", "n_consenso"])
        w.writerows([(t[0], f"{t[1]:.3f}", f"{t[2]:.3f}", f"{t[3]:.3f}", t[4]) for t in tabla])
    with open(f"{CARPETA}/errores_reglas.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["id_muestra", "titulo", "etiqueta_auto", "consenso", "motivo_descarte"])
        for i in ev:
            if consenso[i] != clave[i]["etiqueta_auto"]:
                w.writerow([i, clave[i]["titulo"], clave[i]["etiqueta_auto"], consenso[i], clave[i]["motivo_descarte"]])
    escribir_latex(tabla, kappa, acuerdo, len(ids))

    print(f"Títulos: {len(ids)}   acuerdo simple: {acuerdo:.1%}")
    print(f"Kappa de Cohen: {kappa:.3f} -> {'CUMPLE' if kappa >= 0.81 else 'NO CUMPLE'} (>= 0,81)")
    print(f"Desacuerdos: {len(desac)} (resolver en {ruta_cons}); pendientes sin consenso: {len(pend)}")
    print("\nReglas vs consenso      precisión  exhaust.    F1    n")
    for t in tabla:
        print(f"  {t[0]:22s} {t[1]:8.3f} {t[2]:9.3f} {t[3]:6.3f} {t[4]:4d}")
    print("\nMatriz de confusión (filas = consenso, columnas = reglas):")
    print("           " + "".join(f"{e:>9s}" for e in ETIQUETAS))
    for e in ETIQUETAS:
        print(f"  {e:8s} " + "".join(f"{sum(r == e and p == g for r, p in zip(real, auto)):>9d}" for g in ETIQUETAS))
    ok = kappa >= 0.81 and all(t[1] >= 0.90 for t in tabla[:3]) and not pend
    print("\nCONTROL DEL BLOQUE 3:", "SUPERADO" if ok else
          "NO SUPERADO o pendiente -> revisar errores_reglas.csv y ajustar roles_reglas.py")


def escribir_latex(tabla, kappa, acuerdo, n):
    c = lambda x: f"{x:.2f}".replace(".", ",")
    L = [r"\begin{table}[!t]", rf"\caption{{Validación de la clasificación por título ($n={n}$)}}",
         r"\label{tab:validacion-roles}", r"\centering\footnotesize", r"\begin{tabular}{@{}lccc@{}}",
         r"\toprule", r"Rol & Precisión & Exhaustividad & F1 \\", r"\midrule"]
    L += [f"{t[0]} & {c(t[1])} & {c(t[2])} & {c(t[3])} \\\\" for t in tabla]
    L += [r"\midrule", rf"\multicolumn{{4}}{{@{{}}l}}{{$\kappa$ de Cohen = {c(kappa)}; acuerdo = {acuerdo * 100:.1f}\,\%}} \\".replace(".", ","),
          r"\bottomrule", r"\end{tabular}", r"\end{table}"]
    with open(f"{CARPETA}/tabla_validacion_roles.tex", "w", encoding="utf-8") as f:
        f.write("\n".join(L))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    m = sub.add_parser("muestra")
    m.add_argument("--registro", default="./datos_roles/registro_clasificacion.parquet")
    m.add_argument("--n-por-rol", type=int, default=150)
    m.add_argument("--n-descartados", type=int, default=150)
    k = sub.add_parser("metricas")
    k.add_argument("--anotador-a", default=f"{CARPETA}/anotador_A.csv")
    k.add_argument("--anotador-b", default=f"{CARPETA}/anotador_B.csv")
    a = ap.parse_args()
    {"muestra": cmd_muestra, "metricas": cmd_metricas}[a.cmd](a)


if __name__ == "__main__":
    main()
