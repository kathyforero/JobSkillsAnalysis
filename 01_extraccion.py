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