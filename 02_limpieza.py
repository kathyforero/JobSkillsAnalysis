import polars as pl
import os
import time

input_parquet = "./datos_parquet/*.parquet"
output_file = "./datos_limpios/job_postings_2021_2024_limpio.parquet"
os.makedirs("./datos_limpios", exist_ok=True)

# Forzar a Polars a usar lotes pequeños en streaming (Protección estricta de RAM)
pl.Config.set_streaming_chunk_size(50000)

print("="*60)
print(" FASE 2: AUDITORÍA Y LIMPIEZA DE DATOS (LAZY STREAMING)")
print("="*60)

# 1. Análisis del estado inicial
print("\n[1/3] Calculando métricas estructurales iniciales...")
q_base = pl.scan_parquet(input_parquet)

total_inicial = q_base.select(pl.len()).collect().item()
print(f"  -> Total de registros en bruto: {total_inicial:,}")

q_validos = q_base.filter(pl.col("title").is_not_null() & pl.col("description").is_not_null())
total_validos = q_validos.select(pl.len()).collect().item()
eliminados_nulos = total_inicial - total_validos
print(f"  -> Eliminados por falta de Título o Descripción: {eliminados_nulos:,} registros.")

# 2. Ejecución del pipeline principal 
print("\n[2/3] Ejecutando deduplicación criptográfica y normalización...")
t0 = time.time()

regex_fecha_pura = r"(\d{4}-\d{2}-\d{2})"

q_limpieza = (
    q_validos
    # Deduplicación exacta nativa: Polars genera los hashes internamente sin duplicar el texto en RAM
    .unique(subset=["title", "description"], keep="first")
    .with_columns(
        fecha_limpia = pl.col("datePosted").str.extract(regex_fecha_pura, 1)
    )
    .with_columns(
        pl.col("fecha_limpia").str.to_datetime(format="%Y-%m-%d", strict=False).alias("datePosted")
    )
    .drop("fecha_limpia")
)

# sink_parquet guarda directamente a disco respetando el chunk_size configurado arriba
q_limpieza.sink_parquet(output_file)
t1 = time.time()
print(f"  -> Procesamiento masivo y escritura completados en {round(t1-t0, 2)} segundos.")

# 3. Auditoría de resultados finales
print("\n[3/3] Calculando métricas del dataset resultante...")
q_final = pl.scan_parquet(output_file)
total_final = q_final.select(pl.len()).collect().item()

eliminados_duplicados = total_validos - total_final
print(f"  -> Eliminados por ser duplicados exactos: {eliminados_duplicados:,} registros.")

fechas_nulas = q_final.select(pl.col("datePosted").is_null().sum()).collect().item()
fechas_validas = total_final - fechas_nulas

print("\n" + "="*60)
print(" REPORTE METODOLÓGICO FINAL")
print("="*60)
print(f" Ingreso total (Bruto):             {total_inicial:,}")
print(f" (-) Descarte por Nulos Estructurales:  {eliminados_nulos:,}")
print(f" (-) Descarte por Duplicados:           {eliminados_duplicados:,}")
print("-" * 60)
print(f" Volumen Final (Limpio):            {total_final:,} ofertas únicas")
print(f" Tasa de Supervivencia:             {round((total_final/total_inicial)*100, 2)}%")
print("\n Calidad de Fechas en el Dataset Final:")
print(f"  - Fechas válidas (ISO 8601):      {fechas_validas:,}")
print(f"  - Fechas omitidas (corruptas):    {fechas_nulas:,}")
print(f" Archivo listo en: {output_file}")
print("="*60)