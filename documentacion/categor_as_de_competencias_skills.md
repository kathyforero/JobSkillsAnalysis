# Diccionario de Columnas de Competencias (Skills)

En la Fase 3 del pipeline (`03_etiquetado.py`), se genera la matriz binaria de competencias. Cada oferta laboral evaluada contiene 8 nuevas columnas numéricas (tipo `Int8`), correspondientes a las categorías definidas en la Tabla I de la metodología.

Cada columna toma el valor de `1` si la descripción de la oferta contiene al menos uno de los términos clave definidos (ignorando mayúsculas y minúsculas), y `0` en caso contrario.

## Estructura de las Columnas

| Nombre de la Columna | Categoría | Términos Clave (Regex) | Notas de Extracción |
| :--- | :--- | :--- | :--- |
| `C1_Programacion` | Programación | Python, R, Scala, Java | Busca palabras exactas (`\b`). |
| `C2_BasesDatos` | Bases de Datos | SQL, PostgreSQL, MongoDB | Busca palabras exactas (`\b`). |
| `C3_Visualizacion_BI` | Visualización y BI | Tableau, Power BI, Looker, Excel | Excluye explícitamente "excel" cuando va seguido de la preposición "in" (ej. "excel in communication"). Evaluado mediante álgebra de conteos. |
| `C4_Estadistica` | Estadística | Inferencia, Pruebas A/B, A/B Testing, Regresión | Busca palabras exactas, admitiendo tilde en "regresión". |
| `C5_MachineLearning` | Aprendizaje Automático | scikit-learn, TensorFlow, PyTorch | Busca palabras exactas. |
| `C6_IngenieriaDatos` | Ingeniería de Datos | ETL, Spark, Airflow, Kafka, dbt | Busca palabras exactas. |
| `C7_Nube_Plataformas`| Nube y Plataformas | AWS, Azure, Google Cloud, GCP, Databricks | Busca palabras y frases exactas. |
| `C8_IAGenerativa` | IA Generativa | LLM, Prompt Engineering, RAG, LangChain, ChatGPT | Busca palabras y frases exactas. |

## Uso en el Análisis
Estas columnas binarias permiten el cálculo directo de la **demanda relativa** propuesta en la metodología: agrupando los datos por `Rol_Asignado` y calculando el promedio (`mean()`) de cada una de estas columnas (C1 a C8), se obtiene directamente la proporción de ofertas que solicitan dicha competencia.