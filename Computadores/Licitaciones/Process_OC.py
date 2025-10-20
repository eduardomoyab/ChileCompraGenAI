import pandas as pd
import requests
from bs4 import BeautifulSoup
from tqdm import tqdm
import time

# Variable global: ruta al archivo Excel de entrada
MAIN_FOLDER = "created_instances/OC_Computadores_Licitaciones_202404-202503/"
INPUT_DATA = "OC_Computadores_Licitaciones_202404-202503.xlsx"
FULL_PATH = MAIN_FOLDER + INPUT_DATA

# Leer Excel
df = pd.read_excel(FULL_PATH, engine='openpyxl')

# Filtrar por "licitación" en ProcedenciaOC
df = df[df['ProcedenciaOC'].str.contains("licitación", case=False, na=False)].copy()

# Asegurarse de que exista la columna
if "CodigoLicitacionOC" not in df.columns:
    df["CodigoLicitacionOC"] = None

# Función para obtener el código de licitación
def obtener_codigo_licitacion(codigo_oc):
    url = f"https://www.mercadopublico.cl/PurchaseOrder/Modules/PO/DetailsPurchaseOrder.aspx?codigoOC={codigo_oc}"
    try:
        response = requests.get(url, timeout=10)
        soup = BeautifulSoup(response.text, "html.parser")
        span = soup.find("span", id="lblProvenienceValue")
        if span:
            return span.text.strip()
    except Exception as e:
        print(f"Error con código {codigo_oc}: {e}")
    return None

# Procesar fila a fila con tqdm
for idx in tqdm(df.index, desc="Procesando OCs"):
    if pd.isna(df.at[idx, "CodigoLicitacionOC"]):
        codigo_oc = df.at[idx, "Codigo"]
        codigo_licitacion = obtener_codigo_licitacion(codigo_oc)
        df.at[idx, "CodigoLicitacionOC"] = codigo_licitacion
        #tqdm.write(f"{codigo_oc} → {codigo_licitacion}")
        df.to_excel(MAIN_FOLDER + 'PROCESSED_' + INPUT_DATA, index=False, engine='openpyxl')
        

print("Proceso finalizado.")
