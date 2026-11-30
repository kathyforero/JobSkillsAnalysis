# Bloques 3 y 4: roles, período y diccionario de competencias

Rama: `bloques-3-4-roles-diccionario`. No modifica los scripts 01, 02 ni 03 existentes.

| Archivo | Bloque | Qué hace |
| :--- | :--- | :--- |
| `roles_reglas.py` | 3 | Expresiones de rol, exclusiones y períodos (compatibles con Polars y Python) |
| `03_roles_periodo.py` | 3 | Clasifica las ofertas limpias por rol y período → `T2_roles_periodo.parquet`, tablas y gráfico |
| `03b_validacion_roles.py` | 3 | Muestra de 600 títulos, fichas de anotadores, kappa, precisión y exhaustividad |
| `diccionario/diccionario_competencias_v1.0.csv` | 4 | 92 competencias en 8 categorías, con variantes en inglés y español y reglas de contexto |
| `diccionario/diccionario.py` | 4 | Compila y valida el diccionario, lo congela (SHA-256) y extrae competencias (`matriz_binaria`) |
| `diccionario/esco_mapear.py` | 4 | Propone la etiqueta y la URI de ESCO de cada competencia (necesita internet) |
| `tests/test_bloques34.py` | 3 y 4 | Pruebas sin datos reales: `python tests/test_bloques34.py` |

## Orden de ejecución

```bash
# Bloque 4 (no depende de los datos)
python diccionario/diccionario.py validar
python diccionario/esco_mapear.py            # revisar esco_candidatos.csv y completar esco_label/esco_uri/origen
python diccionario/diccionario.py congelar   # versión 1.0 fija antes del procesamiento completo
python diccionario/diccionario.py resumen    # resultados/bloque4/tabla_diccionario.tex

# Bloque 3 (cuando estén los limpios de los cuatro años)
python 03_roles_periodo.py --entrada "./datos_limpios/*.parquet" --salida ./datos_roles
python 03b_validacion_roles.py muestra
#   -> cada anotador llena validacion_roles/anotador_A.csv o _B.csv (DA, DS, DE o NINGUNO)
python 03b_validacion_roles.py metricas
#   -> resolver validacion_roles/desacuerdos_consenso.csv y volver a correr metricas
```

## Reglas de clasificación (Bloque 3)
- El rol se asigna por el **título** en minúsculas: data analyst o analista de datos, data scientist o científico/a de datos, data engineer o ingeniero/a de datos. Se aceptan singular, plural y separadores como espacio, guion o barra.
- Se descartan, en este orden: los títulos **sin rol**; los de **otro sentido** (data entry, reclutadores, docentes, cursos o bootcamps); los **multirol** (coinciden con más de un rol); y los que tienen **fecha ausente o fuera de 2021–2024**.
- Período: 2021-01-01 a 2022-12-31 es el anterior; 2023-01-01 a 2024-12-31 es el posterior.
- "Data Engineering Manager", "Analytics Engineer", "Data Architect" y "Database Analyst" no se clasifican.

## Diccionario (Bloque 4)
- El texto se pasa a minúsculas y se le quitan las tildes antes de buscar. Las variantes se escriben así en el CSV.
- `excluir_contexto`: si aparece a ±40 caracteres de la coincidencia, esa mención no cuenta. Ejemplos: "regression testing", "airflow" en HVAC, "transformer" eléctrico y "DBT" como terapia.
- `patron_mayusculas`: para siglas que se confunden en minúsculas (RAG frente a "rags").
- Uso desde el Bloque 5:
  ```python
  from diccionario import Diccionario
  d = Diccionario.cargar()
  M = d.matriz_binaria(df_pandas, "title", "description", col_id="id_oferta")
  ```
  El diccionario usa el módulo `re` de Python, porque necesita reglas de contexto que el motor de Polars no admite. Por eso se aplica solo sobre T2 y no sobre toda la base.
