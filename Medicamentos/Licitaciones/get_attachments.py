##########
"""
To do:
* Some Rut offer more than one time, make code robust to this. 
Right now assigning them random, working only with winners, 
if the winner have more than one offer im getting the first of the table

NOTA EDU OCT 2025: ESTE METODO QUEDO DEPRECADO, EXPLICACION EN EL OTRO SCRIPT DE ATTACHMENTS.
"""
##########

import requests
import os
import time
import pandas as pd
import shutil
import logging
import urllib.parse
from selenium import webdriver
from selenium.webdriver.firefox.service import Service
from selenium.webdriver.common.by import By
from selenium.webdriver.firefox.options import Options
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from tqdm import tqdm
from datetime import datetime
import zipfile


# Constants
FILE_TO_PROCESS = '202301_202312_SAMPLE50_SEED777_WINNERS'
#FILE_TO_PROCESS = '202301_202312_SAMPLE5_SEED777_WINNERS' #Ejemplo con 5
TESTING = False  # Set to True to enable additional logging
HEADLESS = False
GET_ATTACHMENTS = False
GET_PURCHASE_ORDER =True

INPUT_BASE_PATH = "Licitacion/processed_data"
INPUT_BASE_PATH = 'D:/Tesis 2024 Compras Publicas/ScrapMP/Medicamentos/Licitacion/processed_data'
OUTPUT_BASE_PATH = "Licitacion/attachments"
OUTPUT_BASE_PATH= 'D:/Tesis 2024 Compras Publicas/ScrapMP/Medicamentos/Licitacion/attachments'
GECKO_DRIVER_PATH = '/usr/local/bin/geckodriver'
GECKO_DRIVER_PATH = 'C:/SeleniumDrivers/geckodriver.exe'
DEFAULT_DOWNLOAD_DIR = os.path.expanduser('~/Downloads')
DEFAULT_DOWNLOAD_DIR = 'D:\Tesis 2024 Compras Publicas\Descargas'
LOG_NAME = 'get_attachments.log'

# Aditional waitimes
OC_IFRAME_ADDITIONAL_WAIT = 5  # Additional wait time after the iframe is fully loaded
DOWNLOAD_ADDITIONAL_WAIT = 10  # Wait time after each file download
DEFAULT_ADDITIONAL_WAIT = 2  # Wait time after each interaction on the site

# Customizable wait times
MAX_WAIT_TIME = 30  # For general WebDriverWait conditions
ATTACHMENT_WAIT_TIME = 20  # Specific for attachment waits (technical and economical)
DOWNLOAD_WAIT_TIMEOUT = 60  # Max wait time for downloads in seconds
NUM_RETRIES = 5  # Number of retries for downloading attachments

class AttachmentProcessor:
    def __init__(self, file_name, testing=TESTING, headless=HEADLESS):
        self.file_name = file_name
        self.testing = testing
        self.headless = headless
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
        os.makedirs(self.output_purchase_orders_path, exist_ok=True)

    def setup_logging(self):
        # Set up logging to append to the existing log file
        logfile = os.path.join(self.output_path, LOG_NAME)
        logging.basicConfig(filename=logfile, level=logging.INFO, 
                            format='%(asctime)s - %(levelname)s - %(message)s')

    def add_rerun_info(self):
        # Add two blank lines and a message about rerunning the script
        logging.info("\n\n")
        logging.info("Re-running the script...")

    def read_completed_tasks(self):
        df = self.load_data()
        completed = set()

        for index, row in df.iterrows():
            codigo_externo = str(row['CodigoExterno'])
            rut_proveedor = row['RutProveedor']

            codigo_folder = os.path.join(self.output_seller_path, codigo_externo)
            rut_folder = os.path.join(codigo_folder, str(rut_proveedor))
            tech_files_folder = os.path.join(rut_folder, "tech")
            econ_files_folder = os.path.join(rut_folder, "econ")

            tech_files = [f for f in os.listdir(tech_files_folder) if not f.endswith('.part')] if os.path.exists(tech_files_folder) else []
            econ_files = [f for f in os.listdir(econ_files_folder) if not f.endswith('.part')] if os.path.exists(econ_files_folder) else []

            tech_has_part_files = any(f.endswith('.part') for f in os.listdir(tech_files_folder)) if os.path.exists(tech_files_folder) else False
            econ_has_part_files = any(f.endswith('.part') for f in os.listdir(econ_files_folder)) if os.path.exists(econ_files_folder) else False

            if tech_files and econ_files and not tech_has_part_files and not econ_has_part_files:
                completed.add((codigo_externo, str(rut_proveedor)))
                message = f"Skipping CodigoExterno: {codigo_externo}, Rut: {rut_proveedor} - already processed."
                print(message)
                logging.info(message)

        return completed

    def load_data(self):
        df = pd.read_excel(self.file_path)
        df = df[["CodigoExterno", "Link", "RutProveedor", "NombreProveedor", "RazonSocialProveedor"]].drop_duplicates().copy()
        return df

    def setup_driver(self):
        firefox_profile = webdriver.FirefoxProfile()
        firefox_profile.set_preference("browser.download.folderList", 2)
        firefox_profile.set_preference("browser.download.manager.showWhenStarting", False)
        firefox_profile.set_preference("browser.download.dir", DEFAULT_DOWNLOAD_DIR)
        firefox_profile.set_preference("browser.helperApps.neverAsk.saveToDisk",
                                       "application/pdf, application/msword, application/vnd.openxmlformats-officedocument.wordprocessingml.document, "
                                       "application/vnd.ms-excel, application/vnd.openxmlformats-officedocument.spreadsheetml.sheet, image/jpeg, "
                                       "image/png, image/gif, image/bmp, image/tiff, application/zip, application/octet-stream")
        firefox_profile.set_preference("pdfjs.disabled", True)
        firefox_profile.set_preference("browser.helperApps.alwaysAsk.force", False)

        firefox_options = Options()
        if self.headless:
            firefox_options.add_argument("--headless")

        return webdriver.Firefox(firefox_profile=firefox_profile, 
                                 executable_path=GECKO_DRIVER_PATH, 
                                 options=firefox_options)

    def move_downloaded_files(self, destination_folder, prev_files, df_row, codigo, rut):
        for file_name in os.listdir(DEFAULT_DOWNLOAD_DIR):
            if file_name not in prev_files:
                src_path = os.path.join(DEFAULT_DOWNLOAD_DIR, file_name)
                dest_path = os.path.join(destination_folder, file_name)
                try:
                    shutil.move(src_path, dest_path)
                    logging.info(f"    Moved file: {file_name} to {destination_folder}")
                except Exception as e:
                    logging.error(f"    Error moving file {file_name}: {e}")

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
        os.makedirs(rut_purchase_order_folder, exist_ok=True)

        logging.info(f"    Created folders for seller: {tech_files_folder}, {econ_files_folder}")
        logging.info(f"    Created folder for purchase orders: {rut_purchase_order_folder}")

        driver = self.setup_driver()
        try:
            # Process attachments
            warning_count = self.visit_link(driver, link, rut, nombre_proveedor, tech_files_folder, econ_files_folder, rut_purchase_order_folder, df_row, codigo)
            logging.info(f"    Completed with {warning_count} warnings.")

            if GET_PURCHASE_ORDER:
                # Revisit original link and process purchase orders
                self.process_purchase_orders(driver, link, rut, nombre_proveedor, razon_social_proveedor, rut_purchase_order_folder)

        except Exception as e:
            logging.exception(f"    Error processing Rut {rut}: {e}")
        finally:
            driver.quit()

    def visit_link(self, driver, link, rut, nombre_proveedor, tech_files_folder, econ_files_folder, purchase_order_folder, df_row, codigo):
        driver.get(link)
        logging.info(f"    Visited {link}")
        time.sleep(DEFAULT_ADDITIONAL_WAIT)  # Wait after page load
        warning_count = 0

        if GET_ATTACHMENTS:
            try:
                cuadro_button = WebDriverWait(driver, MAX_WAIT_TIME).until(EC.element_to_be_clickable((By.ID, "imgCuadroOferta")))
                cuadro_button.click()
                logging.info(f"    Clicked on 'Cuadro de oferta'")
                time.sleep(DEFAULT_ADDITIONAL_WAIT)  # Wait after clicking

                iframe_wrapper = WebDriverWait(driver, MAX_WAIT_TIME).until(
                    EC.presence_of_element_located((By.XPATH, '//*[@id="RadWindowWrapper_PopupFicha"]')))
                
                if iframe_wrapper.is_displayed():
                    warning_count += self.handle_iframe(driver, iframe_wrapper, rut, tech_files_folder, econ_files_folder, df_row, codigo)
                else:
                    logging.warning(f"    'RadWindowWrapper_PopupFicha' found but not visible")
                    warning_count += 1
            except Exception as e:
                logging.exception(f"    Error in link {link}: {e}")
                warning_count += 1

        return warning_count

    def handle_iframe(self, driver, iframe_wrapper, rut, tech_files_folder, econ_files_folder, df_row, codigo):
        warning_count = 0
        try:
            inner_iframe = iframe_wrapper.find_element(By.XPATH, '/html/body/form/div[1]/table/tbody/tr[2]/td[2]/iframe')
            iframe_src = inner_iframe.get_attribute("src")
            full_url = f"https://www.mercadopublico.cl{iframe_src}" if urllib.parse.urlparse(iframe_src).scheme == "" else iframe_src
            print(full_url)
            driver.get(full_url)
            logging.info(f"    Visited iframe URL: {full_url}")
            time.sleep(DEFAULT_ADDITIONAL_WAIT)  # Wait after iframe load

            driver.switch_to.frame("Cuerpo")
            logging.info(f"    Switched to 'Cuerpo' frame")
            time.sleep(DEFAULT_ADDITIONAL_WAIT)  # Wait after frame switch

            input_element = driver.find_element(By.ID, "txtBuscarPorRut")
            input_element.clear()
            input_element.send_keys(rut)
            logging.info(f"    Filled input with Rut: {rut}")
            time.sleep(DEFAULT_ADDITIONAL_WAIT)  # Wait after sending input

            buscar_button = driver.find_element(By.ID, "btnBuscarPorRut")
            buscar_button.click()
            logging.info(f"    Searching Rut: {rut}")
            time.sleep(DEFAULT_ADDITIONAL_WAIT)  # Wait after clicking search

            rows = driver.find_elements(By.CSS_SELECTOR, "tr.cssFwkItemStyle")
            if len(rows) == 1:
                prev_files = set(os.listdir(DEFAULT_DOWNLOAD_DIR))
                warning_count += self.download_technical_attachments(driver, rut, tech_files_folder, prev_files, df_row, codigo)
                
                if len(driver.window_handles) > 1:
                    driver.close()
                    driver.switch_to.window(driver.window_handles[0])

                warning_count += self.download_economical_attachments(driver, rut, econ_files_folder, prev_files, df_row, codigo)
            else:
                logging.error(f"    Error on table for Rut {rut}: {len(rows)} rows found.")
                warning_count += 1
        except Exception as e:
            logging.exception(f"    Exception while finding inner iframe for rut {rut}: {e}")
            warning_count += 1

        return warning_count


    def download_technical_attachments(self, driver, rut, tech_files_folder, prev_files, df_row, codigo):
        warning_count = 0
        try:
            attachment_button = WebDriverWait(driver, ATTACHMENT_WAIT_TIME).until(
                EC.element_to_be_clickable((By.XPATH, '//*[@id="grdSupplies_ctl02__GvImgbTechnicalAttachment"]')))
            attachment_button.click()
            logging.info(f"    Clicked technical attachments button")
            time.sleep(DEFAULT_ADDITIONAL_WAIT)  # Wait after clicking

            driver.switch_to.window(driver.window_handles[-1])
            logging.info(f"    Switched to new window for technical attachments")

            #Revisamos la cantidad de páginas de anexos técnicos
            page_anexos = WebDriverWait(driver, 10).until(
                EC.presence_of_all_elements_located((By.XPATH, "//a[contains(@href,'javascript:__doPostBack')]")))
            page_anexos = len(page_anexos)-1
            logging.info(f"    Found {page_anexos} pages of technical anexos")

            #Iteramos sobre las páginas de anexos técnicos
            for page in range(1,page_anexos+1):

                anexos = WebDriverWait(driver, ATTACHMENT_WAIT_TIME).until(EC.presence_of_all_elements_located((By.XPATH, '//input[@title="Ver Anexo"]')))
                logging.info(f"    Found {len(anexos)} technical anexos")

                if not anexos:
                    logging.warning(f"    No technical attachments found")
                    warning_count += 1
                else:
                    for idx, anexo in enumerate(anexos, start=1):
                        anexo.click()
                        logging.info(f"    Downloading technical file {idx}/{len(anexos)}")
                        self.wait_for_download_completion()
                        time.sleep(DOWNLOAD_ADDITIONAL_WAIT)  # Wait after each download
                        # Revisamos que se haya descargado el archivo, sino, lo intentamos nuevamente. Para eso vemos si existe un archivo .part
                        if any(f.endswith('.part') for f in os.listdir(DEFAULT_DOWNLOAD_DIR)):
                            logging.warning(f"    File not found after download. Retrying...")
                            for _ in range(NUM_RETRIES):
                                #Revisamos si hay archivos .part, si no hay, detenemos la iteración
                                if not any(f.endswith('.part') for f in os.listdir(DEFAULT_DOWNLOAD_DIR)) and not any(os.path.getsize(os.path.join(DEFAULT_DOWNLOAD_DIR, f)) == 0 for f in os.listdir(DEFAULT_DOWNLOAD_DIR)):
                                    break
                                else:
                                    #Primero eliminamos los archivos .part y cualquier archivo que pesa 0 bytes
                                    for f in os.listdir(DEFAULT_DOWNLOAD_DIR):
                                        if f.endswith('.part') or os.path.getsize(os.path.join(DEFAULT_DOWNLOAD_DIR, f)) == 0:
                                            os.remove(os.path.join(DEFAULT_DOWNLOAD_DIR, f))
                                    anexo.click()
                                    logging.info(f"    Downloading technical file {idx}/{len(anexos)}")
                                    self.wait_for_download_completion()
                                    time.sleep(DOWNLOAD_ADDITIONAL_WAIT)  # Wait after each download
                        #Eliminamos los archivos .part
                        for f in os.listdir(DEFAULT_DOWNLOAD_DIR):
                            if f.endswith('.part'):
                                os.remove(os.path.join(DEFAULT_DOWNLOAD_DIR, f))

                if page < page_anexos:
                    #Clickeamos en el botón de siguiente página
                    next_page_button_xpath = f"//a[@href=\"javascript:__doPostBack('DWNL$grdId','Page${page+1}')\"]"
                    next_page_button = WebDriverWait(driver, 20).until(EC.element_to_be_clickable((By.XPATH, next_page_button_xpath)))
                    next_page_button.click()
                    time.sleep(DEFAULT_ADDITIONAL_WAIT)
                    logging.info(f"    Clicked on next page button, page {page+1}")

            self.move_downloaded_files(tech_files_folder, prev_files, df_row, codigo, rut)
            time.sleep(DEFAULT_ADDITIONAL_WAIT)  # Wait after moving files

            # Verificar si alguno de los archivos descargados es un archivo ZIP o RAR
            for _ in range(NUM_RETRIES):
                for file_name in os.listdir(tech_files_folder):
                    if file_name.endswith('.zip') or file_name.endswith('.rar'):
                        compressed_file_path = os.path.join(tech_files_folder, file_name)
                        try:
                            # Extraer el archivo comprimido en la misma carpeta y eliminar el archivo comprimido
                            with zipfile.ZipFile(compressed_file_path, 'r') as archive:
                                archive.extractall(path=tech_files_folder)
                                time.sleep(2*DEFAULT_ADDITIONAL_WAIT)  # Wait after extraction
                            os.remove(compressed_file_path)
                            time.sleep(DEFAULT_ADDITIONAL_WAIT)  # Wait after removal
                            logging.info(f"    Extracted and removed archive: {file_name}")

                        except Exception as e:
                            logging.warning(f"    Failed to extract archive file {file_name}: {e}")



        except Exception as e:
            logging.warning(f"    Rut {rut} doesn't have technical attachments: {e}")
            warning_count += 1

        return warning_count


    def download_economical_attachments(self, driver, rut, econ_files_folder, prev_files, df_row, codigo):
        warning_count = 0
        try:
            driver.switch_to.default_content()
            driver.switch_to.frame("Cuerpo")

            attachment_button = WebDriverWait(driver, ATTACHMENT_WAIT_TIME).until(
                EC.element_to_be_clickable((By.XPATH, '//*[@id="grdSupplies_ctl02__GvImgbEconomicAttachment"]')))
            attachment_button.click()
            logging.info(f"    Clicked economical attachments button")
            time.sleep(DEFAULT_ADDITIONAL_WAIT)  # Wait after clicking

            driver.switch_to.window(driver.window_handles[-1])
            logging.info(f"    Switched to new window for economical attachments")

            #Revisamos la cantidad de páginas de anexos técnicos
            page_anexos = WebDriverWait(driver, 10).until(
                EC.presence_of_all_elements_located((By.XPATH, "//a[contains(@href,'javascript:__doPostBack')]")))
            page_anexos = len(page_anexos)-1
            logging.info(f"    Found {page_anexos} pages of economical anexos")

            #Iteramos sobre las páginas de anexos técnicos
            for page in range(1,page_anexos+1):

                anexos = WebDriverWait(driver, ATTACHMENT_WAIT_TIME).until(EC.presence_of_all_elements_located((By.XPATH, '//input[@title="Ver Anexo"]')))
                logging.info(f"    Found {len(anexos)} economical anexos")

                if not anexos:
                    logging.warning(f"    No economical attachments found")
                    warning_count += 1
                else:
                    for idx, anexo in enumerate(anexos, start=1):
                        anexo.click()
                        logging.info(f"    Downloading economical file {idx}/{len(anexos)}")
                        self.wait_for_download_completion()
                        time.sleep(DOWNLOAD_ADDITIONAL_WAIT)  # Wait after each download
                        # Revisamos que se haya descargado el archivo, sino, lo intentamos nuevamente. Para eso vemos si existe un archivo .part
                        if any(f.endswith('.part') for f in os.listdir(DEFAULT_DOWNLOAD_DIR)):
                            logging.warning(f"    File not found after download. Retrying...")
                            for _ in range(NUM_RETRIES):
                                #Revisamos si hay archivos .part, si no hay, detenemos la iteración
                                if not any(f.endswith('.part') for f in os.listdir(DEFAULT_DOWNLOAD_DIR)):
                                    break
                                else:

                                    #Primero eliminamos los archivos .part y cualquier archivo que pesa 0 bytes
                                    for f in os.listdir(DEFAULT_DOWNLOAD_DIR):
                                        if f.endswith('.part') or os.path.getsize(os.path.join(DEFAULT_DOWNLOAD_DIR, f)) == 0:
                                            os.remove(os.path.join(DEFAULT_DOWNLOAD_DIR, f))
                                    anexo.click()
                                    logging.info(f"    Downloading economical file {idx}/{len(anexos)}")
                                    self.wait_for_download_completion()
                                    time.sleep(DOWNLOAD_ADDITIONAL_WAIT)  # Wait after each download
                        #Eliminamos los archivos .part
                        for f in os.listdir(DEFAULT_DOWNLOAD_DIR):
                            if f.endswith('.part'):
                                os.remove(os.path.join(DEFAULT_DOWNLOAD_DIR, f))

                if page < page_anexos:
                    #Clickeamos en el botón de siguiente página
                    next_page_button_xpath = f"//a[@href=\"javascript:__doPostBack('DWNL$grdId','Page${page+1}')\"]"
                    next_page_button = WebDriverWait(driver, 20).until(EC.element_to_be_clickable((By.XPATH, next_page_button_xpath)))
                    next_page_button.click()
                    time.sleep(DEFAULT_ADDITIONAL_WAIT)
                    logging.info(f"    Clicked on next page button, page {page+1}")

            self.move_downloaded_files(econ_files_folder, prev_files, df_row, codigo, rut)
            time.sleep(DEFAULT_ADDITIONAL_WAIT)  # Wait after moving files

            # Verificar si alguno de los archivos descargados es un archivo ZIP o RAR
            for _ in range(NUM_RETRIES):
                for file_name in os.listdir(econ_files_folder):
                    if file_name.endswith('.zip') or file_name.endswith('.rar'):
                        compressed_file_path = os.path.join(econ_files_folder, file_name)
                        try:
                            # Extraer el archivo comprimido en la misma carpeta y eliminar el archivo comprimido
                            with zipfile.ZipFile(compressed_file_path, 'r') as archive:
                                archive.extractall(path=econ_files_folder)
                                time.sleep(2*DEFAULT_ADDITIONAL_WAIT)  # Wait after extraction
                            os.remove(compressed_file_path)
                            time.sleep(DEFAULT_ADDITIONAL_WAIT)  # Wait after removal
                            logging.info(f"    Extracted and removed archive: {file_name}")

                        except Exception as e:
                            logging.warning(f"    Failed to extract archive file {file_name}: {e}")

        except Exception as e:
            logging.warning(f"    Rut {rut} doesn't have economical attachments: {e}")
            warning_count += 1

        return warning_count


    def process_purchase_orders(self, driver, link, rut, nombre_proveedor, razon_social_proveedor, purchase_order_folder):
        warning_count = 0
        try:
            # Revisit the original link
            driver.get(link)
            logging.info(f"    Revisited {link} to process purchase orders")
            time.sleep(DEFAULT_ADDITIONAL_WAIT)  # Wait after page load

            # Click on the purchase order image
            oc_button = WebDriverWait(driver, MAX_WAIT_TIME).until(EC.element_to_be_clickable((By.XPATH, '//*[@id="imgOrdenCompra"]')))
            oc_button.click()
            logging.info(f"    Clicked on 'Orden de Compra'")
            time.sleep(DEFAULT_ADDITIONAL_WAIT)  # Wait after clicking

            # Wait for the iframe to appear and load fully
            iframe = WebDriverWait(driver, MAX_WAIT_TIME).until(
                EC.presence_of_element_located((By.XPATH, "//iframe[starts-with(@id, 'fancybox-frame')]")))
            driver.switch_to.frame(iframe)
            logging.info("Switched to 'Orden de Compra' iframe")

            # Additional wait after the iframe is fully loaded
            time.sleep(OC_IFRAME_ADDITIONAL_WAIT)
            logging.info(f"    Waited {OC_IFRAME_ADDITIONAL_WAIT} seconds after iframe load")

            # Locate the table and first search for 'NombreProveedor'
            table_rows = driver.find_elements(By.XPATH, '/html/body/form/div[3]/table[3]/tbody/tr')
            matched_row = None
            found_by = None

            for row in table_rows:
                if nombre_proveedor in row.text:
                    matched_row = row
                    found_by = 'NombreProveedor'
                    break

            # If not found by 'NombreProveedor', search by 'RazonSocialProveedor'
            if not matched_row:
                for row in table_rows:
                    if razon_social_proveedor in row.text:
                        matched_row = row
                        found_by = 'RazonSocialProveedor'
                        break

            if matched_row:
                logging.info(f"    Matched row found by {found_by} for {nombre_proveedor if found_by == 'NombreProveedor' else razon_social_proveedor}")
            else:
                logging.warning(f"    No matching row found for {nombre_proveedor} or {razon_social_proveedor}")
                return 1

            # Click on the first column in the matched row and get the purchase order code
            purchase_order_link = matched_row.find_element(By.XPATH, './/td[1]/a')
            purchase_order_code = purchase_order_link.text
            time.sleep(5)
            purchase_order_link.click()
            logging.info(f"    Clicked on purchase order {purchase_order_code}")

            # Handle the new window (popup)
            driver.switch_to.window(driver.window_handles[-1])  # Switch to the new window

            # Wait for the PDF button in the new window
            pdf_button = WebDriverWait(driver, MAX_WAIT_TIME).until(EC.presence_of_element_located((By.ID, "imgPDF")))

            # Log if testing is enabled
            if self.testing:
                if pdf_button:
                    logging.info(f"Found PDF button in new window for {purchase_order_code}")
                else:
                    logging.warning(f"PDF button not found in new window for {purchase_order_code}")

            # Click the PDF button to download
            pdf_button.click()
            logging.info(f"    Downloaded purchase order PDF {purchase_order_code}")
            time.sleep(2*DOWNLOAD_ADDITIONAL_WAIT)  # Wait after download
            

            prev_files = set(os.listdir(DEFAULT_DOWNLOAD_DIR))
            self.wait_for_download_completion()

            # Revisamos que se haya descargado el archivo, sino, lo intentamos nuevamente. Para eso vemos si existe un archivo .part o si el archivo pesa 0 bytes
            if any(f.endswith('.part') for f in os.listdir(DEFAULT_DOWNLOAD_DIR)) or any(os.path.getsize(os.path.join(DEFAULT_DOWNLOAD_DIR, f)) == 0 for f in os.listdir(DEFAULT_DOWNLOAD_DIR)):
                logging.warning(f"    PDF not found after download. Retrying...")
                for _ in range(NUM_RETRIES):
                    #Revisamos si hay archivos .part, si no hay, detenemos la iteración
                    if not any(f.endswith('.part') for f in os.listdir(DEFAULT_DOWNLOAD_DIR)) and not any(os.path.getsize(os.path.join(DEFAULT_DOWNLOAD_DIR, f)) == 0 for f in os.listdir(DEFAULT_DOWNLOAD_DIR)):
                        break
                    else:
                        #Primero eliminamos los archivos .part y cualquier archivo que pesa 0 bytes
                        for f in os.listdir(DEFAULT_DOWNLOAD_DIR):
                            if f.endswith('.part') or os.path.getsize(os.path.join(DEFAULT_DOWNLOAD_DIR, f)) == 0:
                                os.remove(os.path.join(DEFAULT_DOWNLOAD_DIR, f))
                        pdf_button.click()
                        logging.info(f"    Downloaded purchase order PDF {purchase_order_code}")
                        self.wait_for_download_completion()
                        time.sleep(2*DOWNLOAD_ADDITIONAL_WAIT)
            #Eliminamos los archivos .part
            for f in os.listdir(DEFAULT_DOWNLOAD_DIR):
                if f.endswith('.part'):
                    os.remove(os.path.join(DEFAULT_DOWNLOAD_DIR, f))


            # Move and rename the downloaded file (output.pdf) to the correct folder with the correct name
            download_path = os.path.join(DEFAULT_DOWNLOAD_DIR, "output.pdf")
            if os.path.exists(download_path):
                new_file_name = f"{purchase_order_code}.pdf"
                new_file_path = os.path.join(purchase_order_folder, new_file_name)
                shutil.move(download_path, new_file_path)
                logging.info(f"    Moved and renamed purchase order PDF to {new_file_path}")
            else:
                logging.warning(f"    PDF not found after download for {purchase_order_code}")

            # Close the popup window and switch back to the original window
            driver.close()
            driver.switch_to.window(driver.window_handles[0])

        except Exception as e:
            logging.warning(f"    No purchase order found or error occurred: {e}")
            warning_count += 1

        return warning_count


    def wait_for_download_completion(self):
        timeout = time.time() + DOWNLOAD_WAIT_TIMEOUT
        while any(f.endswith('.part') for f in os.listdir(DEFAULT_DOWNLOAD_DIR)):
            if time.time() > timeout:
                logging.error(f"    Download timeout after {DOWNLOAD_WAIT_TIMEOUT} seconds.")
                break
            time.sleep(2)

def main():
    processor = AttachmentProcessor(FILE_TO_PROCESS)
    df = processor.load_data()
    processor.process_links(df)
    logging.info("Script completed.")

if __name__ == "__main__":
    main()
