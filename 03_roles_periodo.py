"""
BLOQUE 3: clasificación por rol y período (producto: T2).

Entrada: los Parquet limpios del Bloque 2 (columnas title, description, datePosted).
Salida (en --salida):
  T2_roles_periodo.parquet       ofertas de DA/DS/DE con período asignado (entrada del Bloque 5)
  registro_clasificacion.parquet todos los títulos con su rol o motivo de descarte
                                 (insumo de la validación de 600 títulos)
  tabla_T2_rol_periodo.csv/.tex  conteos para el paper
  tabla_descartes_bloque3.csv
  fig_T2_rol_periodo.pdf/.png    gráfico a una columna IEEE

Uso:
  python 03_roles_periodo.py --entrada "./datos_limpios/*.parquet" --salida ./datos_roles
"""
import argparse
import csv
import os
import time
from datetime import date

import polars as pl

from roles_reglas import MOTIVOS_DESCARTE, PATRON_OTRO_SENTIDO, PATRONES_ROL, PERIODOS, ROLES

MINIMO_POR_CELDA = 385  # ±5 pp al 95 % (Bloque 6)


def expresiones():
    titulo = pl.col("title").cast(pl.String).str.to_lowercase()
    flags = {k: titulo.str.contains(p).fill_null(False) for k, p in PATRONES_ROL.items()}
    n_roles = pl.sum_horizontal([f.cast(pl.Int8) for f in flags.values()])
    otro = titulo.str.contains(PATRON_OTRO_SENTIDO).fill_null(False)

    # datePosted puede venir como texto o como datetime: se toman los 10 primeros caracteres.
    fecha = pl.col("datePosted").cast(pl.String).str.slice(0, 10).str.to_date("%Y-%m-%d", strict=False)
    periodo = pl.lit(None, dtype=pl.String)
    for nombre, (ini, fin) in reversed(PERIODOS.items()):
        periodo = (pl.when(fecha.is_between(pl.lit(date.fromisoformat(ini)), pl.lit(date.fromisoformat(fin))))
                   .then(pl.lit(nombre)).otherwise(periodo))

    rol_unico = (pl.when(flags["DA"]).then(pl.lit("DA"))
                 .when(flags["DS"]).then(pl.lit("DS"))
                 .when(flags["DE"]).then(pl.lit("DE")))
    motivo = (pl.when(n_roles == 0).then(pl.lit("sin_rol"))
              .when(otro).then(pl.lit("otro_sentido"))
              .when(n_roles > 1).then(pl.lit("multirol"))
              .when(periodo.is_null()).then(pl.lit("sin_fecha_o_fuera_de_rango"))
              .otherwise(pl.lit(None, dtype=pl.String)))
    rol = pl.when(motivo.is_null()).then(rol_unico).otherwise(pl.lit(None, dtype=pl.String))
    return [fecha.alias("fecha"), periodo.alias("periodo"), rol.alias("rol"), motivo.alias("motivo_descarte")]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--entrada", default="./datos_limpios/*.parquet")
    ap.add_argument("--salida", default="./datos_roles")
    a = ap.parse_args()
    os.makedirs(a.salida, exist_ok=True)
    t0 = time.time()

    print("=" * 60)
    print(" BLOQUE 3: CLASIFICACIÓN POR ROL Y PERÍODO")
    print("=" * 60)
    q = pl.scan_parquet(a.entrada).with_columns(expresiones())
    columnas = q.collect_schema().names()
    extra = [c for c in ("AnioLote",) if c in columnas]

    ruta_reg = os.path.join(a.salida, "registro_clasificacion.parquet")
    ruta_t2 = os.path.join(a.salida, "T2_roles_periodo.parquet")
    q.select(["title", "fecha", *extra, "rol", "periodo", "motivo_descarte"]).sink_parquet(ruta_reg)
    (q.filter(pl.col("rol").is_not_null())
      .drop("motivo_descarte")
      .with_row_index("id_oferta")
      .sink_parquet(ruta_t2))

    reg = pl.scan_parquet(ruta_reg)
    total = reg.select(pl.len()).collect().item()
    conteo = reg.filter(pl.col("rol").is_not_null()).group_by(["rol", "periodo"]).len().collect()
    desc = reg.group_by("motivo_descarte").len().collect()

    c = {(r["rol"], r["periodo"]): r["len"] for r in conteo.iter_rows(named=True)}
    d = {r["motivo_descarte"]: r["len"] for r in desc.iter_rows(named=True)}
    filas = []
    for k, nombre in ROLES.items():
        ant, pos = c.get((k, "anterior"), 0), c.get((k, "posterior"), 0)
        filas.append((k, nombre, ant, pos, ant + pos))
    tot = ("Total", "Total", sum(f[2] for f in filas), sum(f[3] for f in filas), sum(f[4] for f in filas))

    with open(os.path.join(a.salida, "tabla_T2_rol_periodo.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["rol", "nombre", "2021_2022", "2023_2024", "total"])
        w.writerows(filas + [tot])
    with open(os.path.join(a.salida, "tabla_descartes_bloque3.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["motivo", "n"])
        w.writerows([(m, d.get(m, 0)) for m in MOTIVOS_DESCARTE])
    escribir_latex(filas, tot, os.path.join(a.salida, "tabla_T2.tex"))
    graficar(filas, a.salida)

    print(f"Títulos evaluados (T1): {total:,}")
    print(f"Ofertas en T2:          {tot[4]:,} ({tot[4] / max(total, 1):.2%})")
    print("\nRol             2021-2022  2023-2024     Total")
    for _, nombre, ant, pos, t in filas + [tot]:
        print(f"{nombre:15s} {ant:>10,} {pos:>10,} {t:>9,}")
    print("\nDescartes:")
    for m in MOTIVOS_DESCARTE:
        print(f"  {m:28s} {d.get(m, 0):>12,}")
    print(f"\nControl de volumen (mínimo {MINIMO_POR_CELDA} por rol y período):")
    for _, nombre, ant, pos, _ in filas:
        for per, n in (("2021-2022", ant), ("2023-2024", pos)):
            print(f"  {nombre:15s} {per}  {n:>9,}  {'OK' if n >= MINIMO_POR_CELDA else 'INSUFICIENTE'}")
    print(f"\nListo en {time.time() - t0:.1f} s. Archivos en {a.salida}/")


def miles(n):
    return f"{n:,}".replace(",", ".")


def escribir_latex(filas, tot, ruta):
    L = [r"\begin{table}[!t]", r"\caption{Ofertas clasificadas por rol y período (T2)}", r"\label{tab:t2}",
         r"\centering\footnotesize", r"\begin{tabular}{@{}lrrr@{}}", r"\toprule",
         r"Rol & 2021--2022 & 2023--2024 & Total \\", r"\midrule"]
    for _, nombre, ant, pos, t in filas:
        L.append(f"{nombre} & {miles(ant)} & {miles(pos)} & {miles(t)} \\\\")
    L += [r"\midrule", f"Total & {miles(tot[2])} & {miles(tot[3])} & {miles(tot[4])} \\\\",
          r"\bottomrule", r"\end{tabular}", r"\end{table}"]
    with open(ruta, "w", encoding="utf-8") as f:
        f.write("\n".join(L))


def graficar(filas, carpeta):
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        print("(matplotlib no está instalado: se omite el gráfico)")
        return
    nombres = [f[1] for f in filas]
    x = range(len(filas))
    w = 0.38
    fig, ax = plt.subplots(figsize=(3.5, 2.3))  # ancho de una columna IEEE
    b1 = ax.bar([i - w / 2 for i in x], [f[2] for f in filas], w, label="2021–2022", color="#4C72B0")
    b2 = ax.bar([i + w / 2 for i in x], [f[3] for f in filas], w, label="2023–2024", color="#DD8452")
    for b in (b1, b2):
        ax.bar_label(b, labels=[miles(int(v)) for v in b.datavalues], fontsize=6, padding=1)
    ax.set_xticks(list(x), nombres, fontsize=7)
    ax.set_ylabel("Ofertas únicas", fontsize=7)
    ax.tick_params(axis="y", labelsize=6)
    ax.spines[["top", "right"]].set_visible(False)
    ax.legend(fontsize=6, frameon=False)
    ax.margins(y=0.15)
    fig.tight_layout()
    for ext in ("pdf", "png"):
        fig.savefig(os.path.join(carpeta, f"fig_T2_rol_periodo.{ext}"), dpi=300)
    plt.close(fig)


if __name__ == "__main__":
    main()
