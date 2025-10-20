##########
"""
To do:
* Some Rut offer more than one time, make code robust to this. 
Right now assigning them random, working only with winners, 
if the winner have more than one offer im getting the first of the table

Nota: Creo que esto quedó resuelto al reemplazar scraper por version de API

NOTA EDU OCT 2025: ESTE ARCHIVO MEZCLA WEB SCRAPING Y CONSULTAS DIRECTAS A LA API QUE OPTIMIZARON LA DESCARGA DE ARCHIVOS. EL SCRIPT GET_ATTACHMENTS.PY SOLO USA WEB SCRAPING. ES UN PROCESO MAS LENTO Y POR ESO QUEDÓ DEPRECADO. 
"""
##########

import requests
import os
import pandas as pd
import logging
from tqdm import tqdm
from datetime import datetime
import re
from urllib.parse import unquote
from html import unescape
from bs4 import BeautifulSoup


# Constants
FILE_TO_PROCESS = '202301_202312_SAMPLE50_SEED777_WINNERS'

GET_ATTACHMENTS = True
SEE_DOWNLOADS= True #True si se quieren imprimir los nombres de los archivos descargados

INPUT_BASE_PATH = 'processed_data'
OUTPUT_BASE_PATH= 'attachments'
#GECKO_DRIVER_PATH = '/usr/local/bin/geckodriver' #dir Rodrigo
GECKO_DRIVER_PATH = 'C:/SeleniumDrivers/geckodriver.exe' #Eduardo
LOG_NAME = 'get_attachments.log'

# Aditional waitimes
DEFAULT_ADDITIONAL_WAIT = 2  # Wait time after each interaction on the site

# Customizable wait times
MAX_WAIT_TIME = 10  # For general WebDriverWait conditions
ATTACHMENT_WAIT_TIME = 5  # Specific for attachment waits (technical and economical)


class AttachmentProcessor:
    def __init__(self, file_name):
        self.file_name = file_name
        self.file_path = os.path.join(INPUT_BASE_PATH, f"{file_name}.xlsx")
        self.output_path = os.path.join(OUTPUT_BASE_PATH, file_name)
        self.output_seller_path = os.path.join(self.output_path, "seller")
        self.output_purchase_orders_path = os.path.join(self.output_path, "purchase_orders")
        
        # Ensure directories exist before setting up logging
        self.setup_folders()
        self.setup_logging()

        # Add two blank lines and re-run message in log file
        self.add_rerun_info()

        # Load previously completed tasks based on folder contents
        self.completed_tasks = self.read_completed_tasks()

    def setup_folders(self):
        # Create the necessary output folders
        os.makedirs(self.output_seller_path, exist_ok=True)
        #os.makedirs(self.output_purchase_orders_path, exist_ok=True)

    def setup_logging(self):
        # Set up logging to append to the existing log file
        logfile = os.path.join(self.output_path, LOG_NAME)
        logging.basicConfig(filename=logfile, level=logging.INFO, 
                            format='%(asctime)s - %(levelname)s - %(message)s')

    def add_rerun_info(self):
        # Add two blank lines and a message about rerunning the script
        logging.info("\n\n")
        logging.info("Re-running the script...")

    def read_completed_tasks(self, prints = True):
        df = self.load_data()
        completed = set()
        message = None

        for index, row in df.iterrows():
            codigo_externo = str(row['CodigoExterno'])
            rut_proveedor = row['RutProveedor']

            codigo_folder = os.path.join(self.output_seller_path, codigo_externo)
            rut_folder = os.path.join(codigo_folder, str(rut_proveedor))

            if os.path.exists(rut_folder):
                completed.add((codigo_externo, str(rut_proveedor)))
                message = f"Skipping {len(completed)}/{len(df)} Rows. CodigoExterno: {codigo_externo}, Rut: {rut_proveedor} - already processed"
                if prints:
                    print(message, end="\r")
                logging.info(message)
        if prints and message != None:
            print(message)
        return completed

    def load_data(self):
        df = pd.read_excel(self.file_path)
        df = df[["CodigoExterno", "Link", "RutProveedor", "NombreProveedor", "RazonSocialProveedor"]].drop_duplicates().copy()
        return df



    def process_links(self, df):
        for index, row in tqdm(df.iterrows(), total=df.shape[0], desc="Processing links"):
            logging.info(f"df row {index + 1}; CodigoExterno: {row['CodigoExterno']}; RutProveedor: {row['RutProveedor']}")
            start_time = datetime.now()
            self.process_link(row, index + 1)
            end_time = datetime.now()
            time_spent = (end_time - start_time).total_seconds()
            logging.info(f"    Time spent processing df row {index + 1}: {time_spent} seconds.")

    def process_link(self, row, df_row):
        codigo = str(row['CodigoExterno'])
        link = row['Link']
        rut = str(row['RutProveedor'])
        nombre_proveedor = str(row['NombreProveedor']).upper()
        razon_social_proveedor = str(row['RazonSocialProveedor']).upper()

        if (codigo, rut) in self.completed_tasks:
            return

        # Create folders for seller and purchase orders
        codigo_seller_folder = os.path.join(self.output_seller_path, codigo)
        rut_seller_folder = os.path.join(codigo_seller_folder, rut)
        tech_files_folder = os.path.join(rut_seller_folder, "tech")
        econ_files_folder = os.path.join(rut_seller_folder, "econ")
        codigo_purchase_order_folder = os.path.join(self.output_purchase_orders_path, codigo)
        rut_purchase_order_folder = os.path.join(codigo_purchase_order_folder, rut)

        
        os.makedirs(tech_files_folder, exist_ok=True)
        os.makedirs(econ_files_folder, exist_ok=True)
        #os.makedirs(rut_purchase_order_folder, exist_ok=True)

        
        logging.info(f"    Created folders for seller: {tech_files_folder}, {econ_files_folder}")
        logging.info(f"    Created folder for purchase orders: {rut_purchase_order_folder}")

        try:
            # Process attachments

            encs_tech, encs_seller = self.obtener_anexos_rut(codigo, rut)

            if encs_tech is not None:
                for enc_tech in encs_tech:
                    logging.info(f"    Technical attachments found for Rut {rut}.")
                    warning_count = self.download_attachments(rut, tech_files_folder, enc_tech)
            if encs_seller is not None:
                for enc_seller in encs_seller:
                    logging.info(f"    Seller attachments found for Rut {rut}.")
                    warning_count += self.download_attachments(rut, econ_files_folder, enc_seller)

            logging.info(f"    Completed with {warning_count} warnings.")

        except Exception as e:
            logging.exception(f"    Error processing Rut {rut}: {e}")

    # Detección de tipo de archivo por magic bytes
    def detectar_extension(self, bin_data):
        if bin_data.startswith(b'%PDF'):
            return 'pdf'
        elif bin_data.startswith(b'PK'):
            return 'zip'
        elif bin_data.startswith(b'\x89PNG'):
            return 'png'
        elif bin_data.startswith(b'\xff\xd8'):
            return 'jpg'
        elif bin_data.startswith(b'Rar!'):
            return 'rar'
        elif bin_data.startswith(b'\xd0\xcf\x11\xe0'):
            return 'xls'
        elif bin_data.startswith(b'\x50\x4b\x03\x04') and b'[Content_Types].xml' in bin_data:
            return 'xlsx'
        elif b',' in bin_data[:100] and b'\n' in bin_data[:100]:
            return 'csv'
        else:
            return 'bin'

    def extraer_campos_hidden(self,html):
        campos = {}
        for name in ["__VIEWSTATE", "__VIEWSTATEGENERATOR", "__EVENTTARGET", "__EVENTARGUMENT"]:
            pattern = rf'id="{name}"[^>]*value="([^"]+)"'
            match = re.search(pattern, html)
            campos[name] = match.group(1) if match else ""
        return campos

    def obtener_anexos_rut(self, id_licitacion, rut):
        session = requests.Session()
        headers = {
            "User-Agent": "Mozilla/5.0"
        }

        # Paso 1: Página principal
        url_main = f"https://www.mercadopublico.cl/Procurement/Modules/RFB/DetailsAcquisition.aspx?idLicitacion={id_licitacion}"
        response = session.get(url_main, headers=headers)
        if response.status_code != 200:
            return None, None

        # Paso 2: ENC de OpeningFrame
        match = re.search(r'OpeningFrame\.aspx\?enc=([^"&]+)', response.text)
        if not match:
            return None, None
        enc_frame = unquote(match.group(1))

        # Paso 3: HTML de OpeningFrame
        url_frame = "https://www.mercadopublico.cl/Procurement/Modules/RFB/StepsProcessAward/OpeningFrame.aspx"
        response_frame = session.get(url_frame, params={"enc": enc_frame}, headers=headers)
        html_frame = response_frame.text

        # Paso 4: ENC de OpeningHeader
        match_header = re.search(r'OpeningHeader\.aspx\?enc=([^"\s]+)', html_frame)
        if not match_header:
            return None, None
        enc_header = unquote(match_header.group(1))

        # Paso 5: HTML de OpeningHeader
        url_header = "https://www.mercadopublico.cl/Procurement/Modules/RFB/StepsProcessAward/OpeningHeader.aspx"
        headers["Referer"] = url_frame
        response_header = session.get(url_header, params={"enc": enc_header}, headers=headers)
        html_header = response_header.text

        # Paso 6: ENC de SupplySummary
        match_summary = re.search(r'SupplySummary\.aspx\?enc=([^"\';]+)', html_header)
        if not match_summary:
            return None, None
        enc_summary = unquote(match_summary.group(1))


        # Paso 7: GET real para obtener VIEWSTATE correcto
        url_summary = "https://www.mercadopublico.cl/Procurement/Modules/RFB/StepsProcessAward/SupplySummary.aspx"
        params_summary = {"enc": enc_summary}
        response_get = session.get(url_summary, params=params_summary, headers=headers)
        html_get = response_get.text
        campos = self.extraer_campos_hidden(html_get)

        # Paso 8: POST con RUT
        data = {
            "__VIEWSTATE": campos["__VIEWSTATE"],
            "__VIEWSTATEGENERATOR": campos["__VIEWSTATEGENERATOR"],
            "__EVENTTARGET": campos["__EVENTTARGET"],
            "__EVENTARGUMENT": campos["__EVENTARGUMENT"],
            "txtBuscarPorRut": rut,
            "btnBuscarPorRut": "Buscar",
            "WucPagerGridShidIndex": "0",
            "WucPagerGridShidCountRows": "5",
            "WucPagerGridShidMaxRowCount": "10",
            "WucPagerGridShidSort": ""
        }

        response_post = session.post(url_summary, params=params_summary, data=data, headers=headers)
        if response_post.status_code != 200:
            return None, None

        html_result = response_post.text

        # Paso 9: Buscar el RUT en filas y extraer los enc
        html_unescaped = unescape(html_result)

        bloques = re.findall(r'<tr[^>]*class="[^"]*?"[^>]*>.*?</tr>', html_unescaped, re.DOTALL | re.IGNORECASE)
        enc_tecnicos = []
        enc_economicos = []

        for bloque in bloques:
            if rut in bloque:
                # Buscar Anexos Técnicos
                tecnicos = re.findall(
                    r'title="Anexos Técnicos".*?openPopUp\(\'.*?enc=([^\'"]+)', 
                    bloque, re.DOTALL
                )
                enc_tecnicos.extend(tecnicos)

                # Buscar Anexos Económicos
                economicos = re.findall(
                    r'title="Anexos econ[oó]micos".*?openPopUp\(\'.*?enc=([^\'"]+)', 
                    bloque, re.DOTALL
                )
                enc_economicos.extend(economicos)
                break


        return enc_tecnicos or None, enc_economicos or None


    # Obtener estado de la página (viewstate) y HTML
    def get_html_and_state(self, page_number=1):
        r = requests.get(self.full_url, headers=self.headers)
        soup = BeautifulSoup(r.text, "html.parser")
        viewstate = soup.find("input", {"id": "__VIEWSTATE"})["value"]
        viewstategen = soup.find("input", {"id": "__VIEWSTATEGENERATOR"})["value"]

        if page_number == 1:
            return soup, viewstate, viewstategen

        data = {
            "__EVENTTARGET": "DWNL$grdId",
            "__EVENTARGUMENT": f"Page${page_number}",
            "__VIEWSTATE": viewstate,
            "__VIEWSTATEGENERATOR": viewstategen,
            "DWNL$ctl10": ""
        }

        r = requests.post(self.full_url, headers=self.headers, data=data)
        soup = BeautifulSoup(r.text, "html.parser")
        viewstate = soup.find("input", {"id": "__VIEWSTATE"})["value"]
        return soup, viewstate, viewstategen


    def contar_paginas(self, soup):
        eventos = soup.find_all("a", href=True)
        paginas = set()
        for a in eventos:
            if "__doPostBack" in a["href"] and "Page$" in a["href"]:
                pagina = a["href"].split("Page$")[-1].split("'")[0]
                if pagina.isdigit():
                    paginas.add(int(pagina))
        return max(paginas) if paginas else 1

    # Encontrar todos los anexos reales con sus nombres
    def anexos_presentes(self, soup):
        anexos = {}
        for input_tag in soup.find_all("input", {"type": "image", "name": True}):
            if "search" in input_tag['name']:
                ctl_id = input_tag['name'].split('$')[2]
                span_id = f"DWNL_grdId_{ctl_id}_File"
                span_tag = soup.find("span", {"id": span_id})
                if span_tag:
                    nombre_archivo = span_tag.text.strip()
                    anexos[ctl_id] = nombre_archivo
        return anexos

    # Descargar un archivo y guardarlo con su nombre original
    def descargar_anexo(self, viewstate, viewstategen, ctl_id, nombre_archivo, folder):
        data = {
            "__VIEWSTATE": viewstate,
            "__VIEWSTATEGENERATOR": viewstategen,
            f"DWNL$grdId${ctl_id}$search.x": "6",
            f"DWNL$grdId${ctl_id}$search.y": "14",
            "DWNL$ctl10": ""
        }
        r = requests.post(self.full_url, headers=self.headers, data=data)
        content = r.content
        ext = self.detectar_extension(content)

        # Asegurar extensión
        if '.' not in nombre_archivo:
            nombre_archivo += f".{ext}"

        # Limpiar y hacer nombre único
        safe_name = nombre_archivo.replace(" ", "_").replace("/", "_").replace("\\", "_")
        original_safe_name = safe_name
        count = 1
        while os.path.exists(safe_name):
            safe_name = f"{os.path.splitext(original_safe_name)[0]}_{count}{os.path.splitext(original_safe_name)[1]}"
            count += 1

        os.makedirs(folder, exist_ok=True)
        safe_name = os.path.join(folder, safe_name)
        if SEE_DOWNLOADS:
            print(f'Downloading {nombre_archivo} to {safe_name}')
        with open(safe_name, "wb") as f:
            f.write(content)
        

        return True


    def download_attachments(self, rut, folder, enc_value):
        warning_count = 0
        try:
            base_url = "https://www.mercadopublico.cl/BID/Modules/POPUPS/ViewBidAttachment.aspx"
            full_url = f"{base_url}?enc={enc_value}"

            self.base_url = base_url
            self.full_url = full_url

            self.headers = {
                "User-Agent": "Mozilla/5.0",
                "Content-Type": "application/x-www-form-urlencoded",
                "Referer": self.full_url
            }
            # 🚀 EJECUCIÓN PRINCIPAL
            soup, viewstate, viewstategen = self.get_html_and_state(page_number=1)
            
            pagina_actual = 1
            anexos_previos = set()

            while True:
                
                soup, viewstate, viewstategen = self.get_html_and_state(pagina_actual)

                anexos_dict = self.anexos_presentes(soup)
                anexos_actuales = set(anexos_dict.values())

                # Si ya vimos estos anexos, probablemente estamos repitiendo página
                if not anexos_actuales or anexos_actuales == anexos_previos:
                    break

                anexos_previos = anexos_actuales

                for ctl_id, nombre_archivo in anexos_dict.items():
                    try:
                        self.descargar_anexo(viewstate, viewstategen, ctl_id, nombre_archivo, folder)
                    except Exception as e:
                        logging.warning(f"    Error downloading attachment {nombre_archivo}: {e}")
                        warning_count += 1
                pagina_actual += 1

        except Exception as e:
            logging.warning(f"    Rut {rut} doesn't have technical attachments: {e}")
            warning_count += 1

        return warning_count

def main():
    processor = AttachmentProcessor(FILE_TO_PROCESS)
    df = processor.load_data()
    completed_tasks = processor.read_completed_tasks(prints=False)
    #Eliminamos los que ya están completos
    df = df[~df.apply(lambda x: (str(x['CodigoExterno']), str(x['RutProveedor'])) in completed_tasks, axis=1)].reset_index(drop=True)
    processor.process_links(df)
    logging.info("Script completed.")

if __name__ == "__main__":
    main()
