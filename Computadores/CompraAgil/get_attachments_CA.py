import os
import time
import logging
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.firefox.options import Options
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
import pandas as pd
from tqdm import tqdm
from selenium.webdriver.firefox.service import Service
import requests
import shutil
from datetime import datetime
import zipfile
import rarfile

# Configuración de constantes
#GECKO_DRIVER_PATH = '/usr/local/bin/geckodriver' #Rodrigo
GECKO_DRIVER_PATH = 'C:/SeleniumDrivers/geckodriver.exe'# Eduardo

LOG_NAME = 'get_attachments.log'

MAX_WAIT_TIME = 60  # Tiempo de espera para elementos
WAIT_LOGIN_EXTRA = 5  # Tiempo adicional después de login
CLICK_RETRY_COUNT = 5  # Intentos de clic adicionales
SLEEP_BEFORE_CLICK = 3  # Tiempo de espera antes de cada clic para asegurar carga
LOGIN_BUTTON_DELAY = 5  # Tiempo de espera para que el botón de login se active

#Entramos a la carpeta processed_data uniendolo con la ruta actual
INPUT_BASE_PATH =  'processed_data'
OUTPUT_BASE_PATH = "attachments"
FILE_TO_PROCESS = 'sample_OC_100_rows_computadores'

## COLUMNAS DATA INPUT
CodigoCotizacion = 'CodigoExterno'
RutProveedor = 'RutSucursal'
RazonSocialProveedor = 'NombreProveedor'
CodigoOC = 'Codigo'


class MercadoPublicoScraper:
    def __init__(self, file_name,headless=True):
        self.headless = headless
        self.driver = self.setup_driver()
        self.file_name = file_name
        self.file_path = os.path.join(INPUT_BASE_PATH, f"{file_name}.xlsx")
        self.output_path = os.path.join(OUTPUT_BASE_PATH, file_name)
        self.output_seller_path = os.path.join(self.output_path, "seller")

        self.setup_folders()
        self.setup_logging()

        self.add_rerun_info()


    def setup_logging(self):
        # Set up logging to append to the existing log file
        logfile = os.path.join(self.output_path, LOG_NAME)
        logging.basicConfig(filename=logfile, level=logging.INFO, 
                            format='%(asctime)s - %(levelname)s - %(message)s')

    def setup_folders(self):
        # Create the necessary output folders
        os.makedirs(self.output_path, exist_ok=True)

    def add_rerun_info(self):
        # Add two blank lines and a message about rerunning the script
        logging.info("\n\n")
        logging.info("Re-running the script...")

    def read_completed_tasks(self):
        df = self.load_data()
        completed = set()

        for index, row in df.iterrows():
            codigo_cotizacion = str(row[CodigoCotizacion])
            rut_proveedor = row[RutProveedor]

            codigo_folder = os.path.join(self.output_seller_path, codigo_cotizacion)
            rut_folder = os.path.join(codigo_folder, str(rut_proveedor))


            attachments_files = [f for f in os.listdir(rut_folder) if not f.endswith('.part')] if os.path.exists(rut_folder) else []

            attachments_has_part_files = any(f.endswith('.part') for f in os.listdir(rut_folder)) if os.path.exists(rut_folder) else False

            if attachments_files and not attachments_has_part_files:
                completed.add((codigo_cotizacion, str(rut_proveedor)))
                message = f"Skipping Cotizacion: {codigo_cotizacion}, Rut: {rut_proveedor} - already processed."
                print(message)
                logging.info(message)

        return completed

    def load_data(self):
        try:
            df = pd.read_excel(self.file_path)
        except:
            #Transformamos el archivo a CSV
            self.file_path = self.file_path.replace('.xlsx', '.csv')
            df = pd.read_csv(self.file_path, encoding='utf-8-sig')
        #Eliminamos las filas en que la columna CodigoCotizacion sea NaN
        df = df[df[CodigoCotizacion].notna()]
        df = df[[CodigoCotizacion, RutProveedor, RazonSocialProveedor, CodigoOC]].drop_duplicates().copy()

        return df

    def setup_driver(self):
        # Configuración de opciones para Firefox
        firefox_options = Options()
        if self.headless:
            firefox_options.add_argument("--headless")

        # Seteo de preferencias directamente en las opciones
        firefox_options.set_preference("browser.download.folderList", 2)
        firefox_options.set_preference("browser.download.manager.showWhenStarting", False)
        firefox_options.set_preference("browser.helperApps.neverAsk.saveToDisk",
                                    "application/pdf, application/msword, application/vnd.openxmlformats-officedocument.wordprocessingml.document, "
                                    "application/vnd.ms-excel, application/vnd.openxmlformats-officedocument.spreadsheetml.sheet, image/jpeg, "
                                    "image/png, image/gif, image/bmp, image/tiff, application/zip, application/octet-stream")
        firefox_options.set_preference("pdfjs.disabled", True)
        firefox_options.set_preference("browser.helperApps.alwaysAsk.force", False)

        # Usar Service en lugar de executable_path directamente
        service = Service(executable_path=GECKO_DRIVER_PATH)

        # Retornar el driver
        return webdriver.Firefox(service=service, options=firefox_options)

    def login_mercado_publico(self):
        # Visitar el sitio principal
        self.driver.get("https://www.mercadopublico.cl/Home")
        logging.info("Visiting Mercado Publico home page")

        # Intentar hacer clic en el botón access_compraagil_button varias veces hasta que cargue la nueva página
        for attempt in range(CLICK_RETRY_COUNT):
            try:
                access_compraagil_button = WebDriverWait(self.driver, MAX_WAIT_TIME).until(
                    EC.element_to_be_clickable((By.XPATH, '/html/body/header/nav/div[2]/div[1]/div/button')))
                logging.info(f"access_compraagil_button found, attempt {attempt + 1}")
                
                # Hacer clic usando JavaScript para evitar problemas de superposición
                self.driver.execute_script("arguments[0].scrollIntoView(); arguments[0].click();", access_compraagil_button)
                logging.info(f"Clicked access_compraagil_button using JavaScript, attempt {attempt + 1}")
                
                # Esperar unos segundos para ver si carga la nueva página
                time.sleep(3)
                
                # Comprobar si se ha cargado la nueva página buscando el siguiente botón
                if self.check_clave_unica_login_button():
                    break
            except Exception as e:
                logging.error(f"Attempt {attempt + 1} failed to click access_compraagil_button: {e}")

        # Si después de los intentos no se ha logrado, salir
        if not self.check_clave_unica_login_button():
            logging.error(f"Failed to click access_compraagil_button after {CLICK_RETRY_COUNT} attempts")
            return

        # Intentar hacer clic en el botón clave_unica_login_button varias veces
        for attempt in range(CLICK_RETRY_COUNT):
            try:
                # Forzar un sleep para asegurar que el botón esté cargado completamente
                time.sleep(SLEEP_BEFORE_CLICK)

                clave_unica_login_button = WebDriverWait(self.driver, MAX_WAIT_TIME).until(
                    EC.element_to_be_clickable((By.XPATH, '/html/body/div[2]/div[2]/div/div/section/div/div[1]/div[2]/div/div/div/div/div/div/ul/a/img')))
                logging.info(f"clave_unica_login_button found, attempt {attempt + 1}")
                
                # Asegurar que el botón esté visible en la vista y luego hacer clic
                self.driver.execute_script("arguments[0].scrollIntoView(); arguments[0].click();", clave_unica_login_button)
                logging.info(f"Clicked clave_unica_login_button using JavaScript, attempt {attempt + 1}")
                
                # Esperar unos segundos para ver si carga la nueva página
                time.sleep(3)
                
                # Comprobar si se ha cargado la nueva página buscando un elemento en la página de login de Clave Única
                if self.check_login_page_loaded():
                    break
            except Exception as e:
                logging.error(f"Attempt {attempt + 1} failed to click clave_unica_login_button: {e}")

        # Si después de los intentos no se ha logrado, salir
        if not self.check_login_page_loaded():
            logging.error(f"Failed to click clave_unica_login_button after {CLICK_RETRY_COUNT} attempts")
            return

        # Esperar a que cargue la página de login con usuario y contraseña
        try:
            WebDriverWait(self.driver, MAX_WAIT_TIME).until(
                EC.presence_of_element_located((By.XPATH, '//*[@id="uname"]')))
            logging.info("User/pass login page loaded")
        except Exception as e:
            logging.error(f"Failed to load user/pass login page: {e}")
            return

        # Completar campos de usuario y contraseña con variables de entorno
        username = os.getenv("CU_USER")
        password = os.getenv("CU_PASSWORD")

        if username and password:
            self.driver.find_element(By.XPATH, '//*[@id="uname"]').send_keys(username)
            self.driver.find_element(By.XPATH, '//*[@id="pword"]').send_keys(password)
            logging.info("Filled login credentials")

            # Esperar para que el botón de login esté habilitado
            time.sleep(LOGIN_BUTTON_DELAY)

            # Click en el botón de submit
            login_button = self.driver.find_element(By.XPATH, '//*[@id="login-submit"]')
            
            # Verificar si el botón está habilitado
            if login_button.is_enabled():
                login_button.click()
                logging.info("Clicked login submit button")
            else:
                logging.error("Login submit button is not enabled")
                return
        else:
            logging.error("CU_USER or CU_PASSWORD environment variables not set")
            return

        # Esperar a que cargue la página de destino y tiempo extra
        try:
            WebDriverWait(self.driver, MAX_WAIT_TIME).until(
                EC.presence_of_element_located((By.XPATH, '/html/body/header/nav/div[2]/div[1]/div/div[2]/div/div/div/div[2]/div/table/tbody/tr/td/div[2]/label/span')))
            time.sleep(WAIT_LOGIN_EXTRA)
            logging.info("Login successful and extra wait time completed")
        except Exception as e:
            logging.error(f"Failed to complete login process: {e}")

        try:
            #BSeleccionamos el usuario
            select_user_button = self.driver.find_element(By.XPATH, '//*[@id="rdbOrg1984080"]')
            select_user_button.click()
            time.sleep(SLEEP_BEFORE_CLICK)

            access_button = WebDriverWait(self.driver, 10).until(EC.element_to_be_clickable((By.CSS_SELECTOR, "a.btn.btn-pri")))
            access_button.click()
            logging.info("Clicked access_button")
            time.sleep(WAIT_LOGIN_EXTRA)
            cookies = self.driver.get_cookies()
            for cookie in cookies:
                if cookie['name'] == 'access_token_ccr':
                    self.token_bearer = cookie['value']
        except Exception as e:
            logging.error(f"Failed to select user: {e}")


    def search_row(self,df):
        
        procesados = set()
        if os.path.exists(self.output_seller_path):
            for cod_cotizacion in os.listdir(self.output_seller_path):
                cod_path = os.path.join(self.output_seller_path, cod_cotizacion)
                if os.path.isdir(cod_path):
                    for rut in os.listdir(cod_path):
                        rut_path = os.path.join(cod_path, rut)
                        if os.path.isdir(rut_path):
                            procesados.add((cod_cotizacion, rut))
        
        #Eliminamos de df los dulpicados
        df = df.drop_duplicates(subset=[CodigoCotizacion, RutProveedor])

        cantidad_procesados = len(procesados)

        print(f'Se han saltado {cantidad_procesados} Cotizaciones con archivos ya descargados')
        #Filtramos los que ya han sido procesados
        df = df[~df.apply(lambda x: (str(x[CodigoCotizacion]), str(x[RutProveedor])) in procesados, axis=1)]
        if df.empty:
            logging.info("No new tasks to process")
            return

        for index, row in tqdm(df.iterrows(), total=df.shape[0], desc="Searching OCs"):
            logging.info(f"df row {index + 1}; Cotizacion: {row[CodigoCotizacion]}; Proveedor: {row[RutProveedor]}")
            start_time = datetime.now()
            self.process_row(row)
            end_time = datetime.now()
            time_spent = (end_time - start_time).total_seconds()
            logging.info(f"    Time spent processing df row {index + 1}: {time_spent} seconds.")


    def get_with_retries(self, url, headers=None, params=None, max_retries=5, wait_seconds=2):
        for intento in range(1, max_retries + 1):
            try:
                response = requests.get(url, headers=headers, params=params)
                if response.status_code == 200:
                    return response
                else:
                    print(f"Intento {intento}: Código {response.status_code}. Reintentando en {wait_seconds}s...")
            except requests.exceptions.RequestException as e:
                print(f"Intento {intento}: Error al hacer la solicitud: {e}")
            time.sleep(wait_seconds)
        
        raise Exception(f"No se pudo obtener respuesta 200 tras {max_retries} intentos.")

    def extract_and_flatten(self,file_path, target_dir):
        temp_extract_dir = os.path.join(target_dir, "__temp_extract__")
        os.makedirs(temp_extract_dir, exist_ok=True)

        try:
            # Extraer ZIP o RAR
            if file_path.lower().endswith('.zip'):
                with zipfile.ZipFile(file_path, 'r') as zf:
                    zf.extractall(temp_extract_dir)
            elif file_path.lower().endswith('.rar'):
                with rarfile.RarFile(file_path, 'r') as rf:
                    rf.extractall(temp_extract_dir)

            # Mover archivos al target_dir, omitiendo carpetas y _MACOSX
            for root, dirs, files in os.walk(temp_extract_dir):
                if "_MACOSX" in root:
                    continue
                for file in files:
                    origen = os.path.join(root, file)
                    destino = os.path.join(target_dir, file)
                    # Si hay archivos duplicados, renombrar
                    base, ext = os.path.splitext(file)
                    count = 1
                    while os.path.exists(destino):
                        destino = os.path.join(target_dir, f"{base}_{count}{ext}")
                        count += 1
                    shutil.move(origen, destino)

        finally:
            shutil.rmtree(temp_extract_dir, ignore_errors=True)
            os.remove(file_path)  # Borra el ZIP/RAR original

    def process_row(self,row):
        codigo = str(row[CodigoCotizacion])
        rut = str(row[RutProveedor])

        codigo_seller_folder = os.path.join(self.output_seller_path, codigo)
        rut_seller_folder = os.path.join(codigo_seller_folder, rut)


        os.makedirs(rut_seller_folder, exist_ok=True)

        logging.info(f"    Created folders for seller: {rut_seller_folder}")

        try:

            url_cotizacion_main = 'https://servicios-compra-agil.mercadopublico.cl/v1/compra-agil/solicitud/{}'
            url_attachments_main = 'https://servicios-compra-agil.mercadopublico.cl/v1/compra-agil/solicitud/cotizacion/{}'
            url_download_main = 'https://servicios-compra-agil.mercadopublico.cl/v1/compra-agil/proveedor/cotizacion/descargarAdjunto/{}'
        
            params_cotizacion = {
                'size': 500,
                'page': 0
            }

            headers = {
                            'Authorization': 'Bearer ' + self.token_bearer,
                            'Content-Type': 'application/json'
                        }
            
            url_cotizacion = url_cotizacion_main.format(codigo)
            response_cotizacion = self.get_with_retries(url_cotizacion, headers=headers, params=params_cotizacion)

            
            
            if response_cotizacion.status_code == 200:
                
                data = response_cotizacion.json()
                ofertas = data['payload']['ofertas']

                for oferta in ofertas:
                    if oferta['esOfertaSeleccionada'] == 1:
                        id = oferta['id']
                
                url_attachments = url_attachments_main.format(id)

                response_at = requests.get(url_attachments, headers=headers)
                adjuntos_seleccionados = []
                if response_at.status_code == 200:
                    data_at = response_at.json()

                    adjuntos = data_at['payload']['documentosAdjuntos']    

                    for adjunto in adjuntos:
                        adjunto_tupla = (adjunto['id'], adjunto['filename'])
                        adjuntos_seleccionados.append(adjunto_tupla)
                    
                    for archivo in adjuntos_seleccionados:
                        id_adjunto = archivo[0]
                        nombre_adjunto = archivo[1]
                        url_download = url_download_main.format(id_adjunto)
                        response_download = requests.get(url_download, headers=headers, stream=True)

                        #procesamos el nombre adjunto para no tener problemas
                        nombre_adjunto = nombre_adjunto.replace(" ", "_").replace(":", "_").replace("/", "_").replace("\\", "_").replace("|", "_").replace("?", "_").replace("*", "_").replace("<", "_").replace(">", "_")
                        nombre_adjunto = nombre_adjunto.replace('"', "_").replace("'", "_").replace(";", "_").replace(",", "_").replace("&", "_").replace("%", "_").replace("$", "_").replace("#", "_")

                        if response_download.status_code == 200:

                            if not os.path.exists(os.path.join(rut_seller_folder, f"{nombre_adjunto}")):
                                with open(os.path.join(rut_seller_folder, nombre_adjunto), 'wb') as f:
                                    shutil.copyfileobj(response_download.raw, f)

                                logging.info(f"    Downloaded attachment {nombre_adjunto} for Cotizacion {codigo} and Proveedor {rut}")

                                if os.path.join(rut_seller_folder, f"{nombre_adjunto}").lower().endswith(('.zip', '.rar')):
                                    self.extract_and_flatten(os.path.join(rut_seller_folder, f"{nombre_adjunto}"), rut_seller_folder)

                        else:
                            print(f"    Failed to download attachment {nombre_adjunto} for Cotizacion {codigo} and Proveedor {rut}: {response_download.status_code}")
                            logging.error(f"    Failed to download attachment {nombre_adjunto} for Cotizacion {codigo} and Proveedor {rut}: {response_download.status_code}")
                else:
                    print(f"    Failed to get attachments for Cotizacion {codigo} and Proveedor {rut}: {response_at.status_code}")
                    logging.error(f"    Failed to get attachments for Cotizacion {codigo} and Proveedor {rut}: {response_at.status_code}")
            else:
                print(f"    Failed to get Cotizacion for Cotizacion {codigo}: {response_cotizacion.status_code}")
                logging.error(f"    Failed to get Cotizacion for Cotizacion {codigo}: {response_cotizacion.status_code}")

                

        except Exception as e:
            logging.exception(f"    Error processing Cotizacion {codigo}: {e}")


    def check_clave_unica_login_button(self):
        # Verificar si el botón de 'clave_unica_login_button' está presente
        try:
            # Verificar si está dentro de un iframe
            if self.is_element_in_iframe('/html/body/div[2]/div[2]/div/div/section/div/div[1]/div[2]/div/div/div/div/div/div/ul/a/img'):
                return True
            self.driver.find_element(By.XPATH, '/html/body/div[2]/div[2]/div/div/section/div/div[1]/div[2]/div/div/div/div/div/div/ul/a/img')
            logging.info("clave_unica_login_button is present")
            return True
        except Exception as e:
            logging.warning(f"clave_unica_login_button not found: {e}")
            return False

    def check_login_page_loaded(self):
        # Verificar si la página de login de Clave Única se ha cargado correctamente
        try:
            self.driver.find_element(By.XPATH, '//*[@id="uname"]')
            logging.info("Login page is loaded")
            return True
        except Exception as e:
            logging.warning(f"Login page not loaded yet: {e}")
            return False

    def get_with_retries(self,url, headers=None, params=None, max_retries=5, wait_seconds=2):
        for intento in range(1, max_retries + 1):
            try:
                response = requests.get(url, headers=headers, params=params)
                if response.status_code == 200:
                    return response
                else:
                    print(f"Intento {intento}: Código {response.status_code}. Reintentando en {wait_seconds}s...")
            except requests.exceptions.RequestException as e:
                print(f"Intento {intento}: Error al hacer la solicitud: {e}")
            time.sleep(wait_seconds)
        
        raise Exception(f"No se pudo obtener respuesta 200 tras {max_retries} intentos.")



    def is_element_in_iframe(self, xpath):
        # Revisar todos los iframes si el elemento está dentro de alguno
        iframes = self.driver.find_elements(By.TAG_NAME, 'iframe')
        for iframe in iframes:
            self.driver.switch_to.frame(iframe)
            try:
                # Intentar encontrar el elemento dentro del iframe
                self.driver.find_element(By.XPATH, xpath)
                logging.info(f"Element found inside an iframe: {iframe.get_attribute('name')}")
                return True
            except:
                # No encontró el elemento, volver al contexto principal
                self.driver.switch_to.default_content()
        # No se encontró el elemento en ningún iframe
        self.driver.switch_to.default_content()
        return False

    def close_driver(self):
        self.driver.quit()
        logging.info("Driver closed")



# Función principal
def main():
    scraper = MercadoPublicoScraper(FILE_TO_PROCESS,headless=True)
    try:
        print('Iniciando Conexión en Mercado Público')
        print('Generando Token de acceso...')
        scraper.login_mercado_publico()
        print('Token de acceso generado!\n')
        df = scraper.load_data()
        scraper.search_row(df)
        logging.info("Scraping completed")
    except Exception as e:
        logging.exception(f"An error occurred during scraping: {e}")
    finally:
        print('\n Archivos descargados!\n')
        scraper.close_driver()

if __name__ == "__main__":
    main()
