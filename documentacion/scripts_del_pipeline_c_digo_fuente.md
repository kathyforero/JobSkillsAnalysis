# Código Fuente del Pipeline de Procesamiento WDC

Este documento consolida los tres scripts principales (`.py`) desarrollados en Python y Polars para extraer, limpiar y etiquetar el corpus de ofertas laborales.

## 1. `01_extraccion.py`
Este script procesa los archivos N-Quads comprimidos, transpone los grafos de Schema.org a formato relacional e inyecta la variable temporal `AnioLote` basada en el nombre del archivo.

```python
import polars as pl
import gzip
import glob
import os
from collections import defaultdict

# Configuración de rutas
input_dir = "./datos_wdc_brutos"
output_dir = "./datos_parquet"
os.makedirs(output_dir, exist_ok=True)

# Mapeo de terminaciones URI a nombres de columnas
PREDICADOS_CLAVE = {
    "title>": "title",
    "description>": "description",
    "datePosted>": "datePosted",
    "hiringOrganization>": "hiringOrganization"
}

archivos_gz = glob.glob(os.path.join(input_dir, "*.gz"))
print(f"Iniciando Fase 1: Detectados {len(archivos_gz)} fragmentos N-Quads.")

for archivo in archivos_gz:
    nombre_archivo = os.path.basename(archivo)
    nombre_parquet = nombre_archivo.replace(".gz", ".parquet")
    ruta_salida = os.path.join(output_dir, nombre_parquet)
    
    # Extraemos el año del nombre del archivo asumiendo el formato "anio_nro.gz" (ej. "2023_1.gz")
    try:
        # Separa por "_" y remueve ".gz" por si el archivo no tiene guion bajo (ej. "2023.gz")
        string_anio = nombre_archivo.split("_")[0].replace(".gz", "")
        anio_lote = int(string_anio)
    except ValueError:
        print(f"Advertencia: No se pudo extraer el año de {nombre_archivo}. Usando 9999 por defecto.")
        anio_lote = 9999

    if os.path.exists(ruta_salida):
        print(f"Omitiendo {nombre_parquet} (Ya procesado).")
        continue

    print(f"Extrayendo entidades de {nombre_archivo} (Lote asignado: {anio_lote})...")
    ofertas = defaultdict(dict)
    
    # Procesamiento en streaming línea por línea para proteger la memoria RAM
    with gzip.open(archivo, 'rt', encoding='utf-8', errors='ignore') as f:
        for linea in f:
            partes = linea.split(" ", 2)
            if len(partes) < 3:
                continue
                
            sujeto, predicado, resto = partes[0], partes[1], partes[2]
            
            # Buscamos coincidencias con los sufijos de Schema.org
            for clave, columna in PREDICADOS_CLAVE.items():
                if predicado.endswith(clave):
                    obj = resto.rsplit(" ", 1)[0].strip()
                    if obj.startswith('"') and obj.endswith('"'):
                        obj = obj[1:-1]
                    
                    ofertas[sujeto][columna] = obj
                    break

    # Conversión a Polars y adición de la columna AnioLote
    if ofertas:
        df = pl.DataFrame(list(ofertas.values()))
        
        # Inyectamos la columna estática con el tipo de dato Int32
        df = df.with_columns(pl.lit(anio_lote, dtype=pl.Int32).alias("AnioLote"))
        
        df.write_parquet(ruta_salida)
        print(f"  -> {df.height} ofertas guardadas con AnioLote = {anio_lote}.")
    else:
        print(f"  -> No se encontraron entidades válidas en este fragmento.")

print("\nFase 1 completada.")
```

## 2. `02_limpieza.py`
Filtra registros inválidos, elimina duplicados exactos usando el motor interno de Rust, y normaliza la columna de fechas aislando el formato `YYYY-MM-DD` mediante expresiones regulares.

```python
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
```

## 3. `03_etiquetado.py`
Implementa las reglas metodológicas para identificar los tres roles de datos mediante sus títulos y genera una matriz binaria para las 8 categorías de competencias usando el diccionario ESCO (adaptado a Polars Expressions para evitar bloqueos del motor).

```python
import polars as pl
import os
import time

input_parquet = "./datos_limpios/job_postings_2021_2024_limpio.parquet"
output_dir = "./datos_etiquetados"
output_file = f"{output_dir}/matriz_competencias.parquet"
os.makedirs(output_dir, exist_ok=True)

print("="*60)
print(" FASE 3: ETIQUETADO DE ROLES Y MATRIZ DE COMPETENCIAS")
print("="*60)

# ==========================================
# 1. EXPRESIONES REGULARES DE ROLES
# ==========================================
regex_analyst = r"(?i)\b(data analyst|analista de datos)\b"
regex_scientist = r"(?i)\b(data scientist|cient[íi]fico de datos)\b"
regex_engineer = r"(?i)\b(data engineer|ingeniero de datos)\b"
regex_exclusion = r"(?i)\b(data entry)\b" 

# ==========================================
# 2. DEFINICIÓN LÓGICA DE COMPETENCIAS (Polars Expressions)
# ==========================================
# Usamos pl.Expr para ejecutar las reglas complejas sin bloqueos del motor Rust
EXPRESIONES_SKILLS = {
    "C1_Programacion": pl.col("description").str.contains(r"(?i)\b(python|r|scala|java)\b"),
    "C2_BasesDatos": pl.col("description").str.contains(r"(?i)\b(sql|postgresql|mongodb)\b"),
    
    # SOLUCIÓN C3: Cumple la metodología contando apariciones. 
    # Es 100% compatible con Rust/Polars y evita el look-ahead negativo.
    "C3_Visualizacion_BI": (
        pl.col("description").str.contains(r"(?i)\b(tableau|power\s*bi|looker)\b") |
        (pl.col("description").str.count_matches(r"(?i)\bexcel\b") > pl.col("description").str.count_matches(r"(?i)\bexcel\s+in\b"))
    ),
    
    "C4_Estadistica": pl.col("description").str.contains(r"(?i)\b(inferencia|pruebas a/b|a/b testing|regresi[óo]n)\b"),
    "C5_MachineLearning": pl.col("description").str.contains(r"(?i)\b(scikit-learn|tensorflow|pytorch)\b"),
    "C6_IngenieriaDatos": pl.col("description").str.contains(r"(?i)\b(etl|spark|airflow|kafka|dbt)\b"),
    "C7_Nube_Plataformas": pl.col("description").str.contains(r"(?i)\b(aws|azure|google cloud|gcp|databricks)\b"),
    "C8_IAGenerativa": pl.col("description").str.contains(r"(?i)\b(llm|prompt engineering|rag|langchain|chatgpt)\b")
}

# ==========================================
# 3. CONSTRUCCIÓN DEL PIPELINE
# ==========================================
t0 = time.time()
print("Construyendo árbol de operaciones lógicas...")

q_etiquetado = (
    pl.scan_parquet(input_parquet)
    
    # Filtro excluyente de la metodología (Data Entry)
    .filter(~pl.col("title").str.contains(regex_exclusion))
    
    # Asignación de Roles
    .with_columns(
        pl.when(pl.col("title").str.contains(regex_analyst)).then(pl.lit("Data Analyst"))
        .when(pl.col("title").str.contains(regex_scientist)).then(pl.lit("Data Scientist"))
        .when(pl.col("title").str.contains(regex_engineer)).then(pl.lit("Data Engineer"))
        .otherwise(pl.lit("Otro"))
        .alias("Rol_Asignado")
    )
    
    .filter(pl.col("Rol_Asignado") != "Otro")
    
    # Evalúa la lógica de cada categoría y transforma True/False a 1/0
    .with_columns([
        expr.cast(pl.Int8).alias(categoria)
        for categoria, expr in EXPRESIONES_SKILLS.items()
    ])
)

# ==========================================
# 4. EJECUCIÓN Y REPORTE
# ==========================================
print("Aplicando minería de texto sobre descripciones masivas (Streaming)...")
df_final = q_etiquetado.collect(engine="streaming")

df_final.write_parquet(output_file)
t1 = time.time()

print("\n" + "="*60)
print(" RESULTADOS DE CLASIFICACIÓN")
print("="*60)
print(f"Total de ofertas de datos identificadas: {df_final.height:,}")
print(f"Tiempo de minería de texto: {round(t1-t0, 2)} segundos")

print("\nDistribución por Rol:")
print(df_final.group_by("Rol_Asignado").len().sort("len", descending=True))

print(f"\nMatriz de competencias exportada a: {output_file}")
```