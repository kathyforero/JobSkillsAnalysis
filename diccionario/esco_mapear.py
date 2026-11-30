"""
Busca en la API pública de ESCO el término equivalente de cada competencia del
diccionario y propone etiqueta y URI para revisarlas a mano.

Necesita internet (córrelo en tu PC o en Colab):
    pip install requests pandas
    python esco_mapear.py

Genera esco_candidatos.csv con hasta 3 candidatos por competencia. Revísalo y
copia la etiqueta y la URI correctas a las columnas esco_label y esco_uri del
diccionario. En la columna origen escribe "esco" si hay equivalente y
"ampliacion" si ESCO no cubre el término. Hazlo antes de congelar la v1.0.
"""
import time

import pandas as pd
import requests

API = "https://ec.europa.eu/esco/api/search"
dic = pd.read_csv("diccionario_competencias_v1.0.csv", dtype=str).fillna("")

filas = []
for _, c in dic.iterrows():
    termino = c["competencia"].split(" / ")[0]
    try:
        r = requests.get(API, params={"text": termino, "type": "skill", "language": "en",
                                      "limit": 3, "full": "false"}, timeout=20)
        r.raise_for_status()
        resultados = r.json().get("_embedded", {}).get("results", [])
    except Exception as e:  # noqa: BLE001
        print(f"{c['id']}: error {e}")
        resultados = []
    if not resultados:
        filas.append({"id": c["id"], "competencia": c["competencia"], "rank": "",
                      "esco_label": "", "esco_uri": ""})
    for i, res in enumerate(resultados, 1):
        filas.append({"id": c["id"], "competencia": c["competencia"], "rank": i,
                      "esco_label": res.get("title", ""), "esco_uri": res.get("uri", "")})
    time.sleep(0.3)

pd.DataFrame(filas).to_csv("esco_candidatos.csv", index=False, encoding="utf-8")
print("Listo: esco_candidatos.csv")
