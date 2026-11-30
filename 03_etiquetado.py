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