import os
import shutil
import logging
from tqdm import tqdm
from PyPDF2 import PdfReader
import easyocr
import subprocess
import unicodedata
import gc
from docx import Document
from openpyxl import load_workbook
from bs4 import BeautifulSoup
import time

INPUT_FOLDER = 'Set_validacion'
MAX_PAGES = 15
TEXT_THRESHOLD = 100
MAX_FILENAME_LENGTH = 100
BLACKLIST = ['Contrato','Orden de Compra','formulario','patente']
BLACKLIST_FILENAME = ['Contrato','Orden de Compra','formulario','patente', 'certificado','_OC_']
WHITELIST = ['Especificaciones','Tecnicas','Técnicas', 'Procesador','RAM','Marca','Modelo','Disco Duro','Almacenamiento','SSD','HDD','Windows','MAC','Sistema Operativo','Pantalla']
SKIP_FILES_PATH = 'skip_files_attachments.txt'  # Ruta para el archivo de omitidos

# Configuración de logging
logging.basicConfig(
    filename='process_attachments.log',
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)

class AttachmentProcessor:
    def __init__(self, input_folder, blacklist=None, blacklist_filename=None, whitelist = None,skip_files_path=None):
        self.base_folder = os.path.abspath('attachments')
        self.input_folder = input_folder
        self.processed_folder = os.path.abspath('processed_attachments')
        self.reader = easyocr.Reader(['es'], gpu=False)
        self.blacklist = blacklist if blacklist else []
        self.blacklist_filename = blacklist_filename if blacklist_filename else []
        self.whitelist = whitelist if whitelist else []
        self.skip_files_path = skip_files_path or SKIP_FILES_PATH
        self.initialize_directories()
        self.load_skipped_files()

    def initialize_directories(self):
        self.purchase_orders_path = os.path.join(self.processed_folder, self.input_folder, 'purchase_orders')
        self.seller_path = os.path.join(self.processed_folder, self.input_folder, 'seller')
        os.makedirs(self.purchase_orders_path, exist_ok=True)
        os.makedirs(self.seller_path, exist_ok=True)

    def load_skipped_files(self):
        self.skipped_files = set()
        if os.path.exists(self.skip_files_path):
            with open(self.skip_files_path, 'r', encoding='utf-8') as file:
                self.skipped_files = set(line.strip() for line in file)

    def add_to_skipped_files(self, file_name):
        if file_name not in self.skipped_files:
            with open(self.skip_files_path, 'a', encoding='utf-8') as file:
                file.write(f"{file_name}\n")
            self.skipped_files.add(file_name)

    def normalize_filename(self, filename):
        normalized_filename = unicodedata.normalize('NFKD', filename).encode('ASCII', 'ignore').decode('ASCII').replace(' ', '_')
        if len(normalized_filename) > MAX_FILENAME_LENGTH:
            normalized_filename = normalized_filename[:MAX_FILENAME_LENGTH]
            logging.warning(f"Nombre de archivo truncado a {MAX_FILENAME_LENGTH} caracteres: {normalized_filename}")
        return normalized_filename

    def collect_and_copy_files(self):
        # print("Omitiendo archivos de carpeta: Ordenes de Compra.", end="\r")
        # purchase_orders_path = os.path.join(self.base_folder, self.input_folder, 'purchase_orders')
        # if os.path.isdir(purchase_orders_path):
        #     for x_folder in os.listdir(purchase_orders_path):
        #         x_path = os.path.join(purchase_orders_path, x_folder)
        #         if os.path.isdir(x_path):
        #             for z_folder in os.listdir(x_path):
        #                 z_path = os.path.join(x_path, z_folder)
        #                 if os.path.isdir(z_path):
        #                     for file in os.listdir(z_path):
        #                         if file.lower().endswith(('.pdf', '.jpg', '.jpeg', '.png', '.docx', '.html', '.xlsx')):
        #                             file_path = os.path.join(z_path, file)
        #                             self.copy_if_not_exists(file_path, x_folder, z_folder, "purchase_orders")

        #print("Omitiendo archivos de carpeta: Anexos Económicos.", end="\r")
        seller_path = os.path.join(self.base_folder, self.input_folder, 'seller')
        if os.path.isdir(seller_path):
            for x_folder in os.listdir(seller_path):
                x_path = os.path.join(seller_path, x_folder)
                if os.path.isdir(x_path):
                    for z_folder in os.listdir(x_path):
                        z_path = os.path.join(x_path, z_folder)
                        if os.path.isdir(z_path):
                            for w_folder in os.listdir(z_path):
                                w_path = os.path.join(z_path, w_folder)
                                for file in os.listdir(w_path):
                                    if file.lower().endswith(('.pdf', '.jpg', '.jpeg', '.png', '.docx', '.html', '.xlsx')):
                                        file_path = os.path.join(w_path, file)
                                        self.copy_if_not_exists(file_path, x_folder, z_folder, '')

        # print("Omitiendo archivos de carpeta: Anexos Técnicos.", end="\r")
        # if os.path.isdir(seller_path):
        #     for x_folder in os.listdir(seller_path):
        #         x_path = os.path.join(seller_path, x_folder)
        #         if os.path.isdir(x_path):
        #             for z_folder in os.listdir(x_path):
        #                 z_path = os.path.join(x_path, z_folder)
        #                 if os.path.isdir(z_path):
        #                     category_path = os.path.join(z_path, 'tech')
        #                     if os.path.isdir(category_path):
        #                         for file in os.listdir(category_path):
        #                             if file.lower().endswith(('.pdf', '.jpg', '.jpeg', '.png', '.docx', '.html', '.xlsx')):
        #                                 file_path = os.path.join(category_path, file)
        #                                 self.copy_if_not_exists(file_path, x_folder, z_folder, 'tech')

    def copy_if_not_exists(self, file_path, x_folder, z_folder, category):
        category_folder = 'purchase_orders' if category == 'purchase_orders' else os.path.join('seller', category)
        output_folder = os.path.join(self.processed_folder, self.input_folder, category_folder)
        os.makedirs(output_folder, exist_ok=True)

        # Normalizar nombre de archivo y definir ruta en el nuevo formato
        original_filename = os.path.splitext(os.path.basename(file_path))[0]
        normalized_filename = self.normalize_filename(original_filename)
        extension = os.path.splitext(file_path)[1].lower()
        new_filename = f"{x_folder}___{z_folder}___{normalized_filename}{extension}"
        
        # Revisar si el archivo está en la lista de omitidos
        if new_filename in self.skipped_files:
            logging.info(f"Archivo omitido previamente: {new_filename}")
            return

        new_file_path = os.path.join(output_folder, new_filename)
        txt_file_path = os.path.join(output_folder, f"{x_folder}___{z_folder}___{normalized_filename}.txt")
        if not os.path.exists(new_file_path) and not os.path.exists(txt_file_path):
            try:
                shutil.copy2(file_path, new_file_path)
                logging.info(f"Archivo copiado: {new_file_path}")
            except Exception as e:
                logging.error(f"Error al copiar {file_path} a {new_file_path}: {e}")

    def process_files(self):
        #self.process_folder(self.purchase_orders_path, "Procesando Archivos Ordenes de Compra", check_blacklist=False)
        self.process_folder(os.path.join(self.seller_path, ''), "Procesando Archivos Anexos", check_blacklist=True)
        #self.process_folder(os.path.join(self.seller_path, 'tech'), "Procesando Archivos Anexos Técnicos", check_blacklist=True)

    def process_folder(self, folder_path, description, check_blacklist):
        if not os.path.isdir(folder_path):
            return

        # Filtrar solo los archivos que no tienen su versión .txt
        files_to_process = [
            file for file in os.listdir(folder_path)
            if file.lower().endswith(('.pdf', '.jpg', '.jpeg', '.png', '.docx', '.html', '.xlsx')) 
            and not os.path.exists(os.path.join(folder_path, os.path.splitext(file)[0] + ".txt"))
        ]

        # Iniciar tqdm solo con los archivos que deben ser procesados
        for file in tqdm(files_to_process, desc=description, leave=False):
            file_path = os.path.join(folder_path, file)
            txt_filename = os.path.splitext(file)[0] + ".txt"
            txt_path = os.path.join(folder_path, txt_filename)

            # Procesar archivo
            #concatenamos desde el tercer split para evitar problemas con el nombre del archivo
            x_folder = file.split('___')[0]
            z_folder = file.split('___')[1]
            original_filename = file.split('___')[2:]
            #concatenamos todo lo que queda en el nombre del archivo, es decir, concatenamos toda la lista de original_filename independiente del resto de ___
            original_filename = ''.join(original_filename)

            #x_folder, z_folder, original_filename = file.split('___')
            self.process_and_save_text(file_path, x_folder, z_folder, original_filename, txt_path, check_blacklist)

    def process_and_save_text(self, file_path, x_folder, z_folder, original_filename, txt_path, check_blacklist):

        #Primero vemos si el nombre del archivo contiene palabras de la blacklist y no contiene palabras de la whitelist
        if self.contains_blacklisted_word(original_filename, self.blacklist_filename) and not self.contains_blacklisted_word(original_filename, self.whitelist):
            
            print(f"Archivo omitido por contener palabras en la blacklist")
            self.add_to_skipped_files(os.path.basename(file_path))
        
        else:
            text_content = self.extract_text_from_file(file_path)
            
            # Si el texto contiene una palabra de la blacklist y se debe verificar, omite el archivo
            if check_blacklist and text_content and self.contains_blacklisted_word(text_content, self.blacklist) and not self.contains_blacklisted_word(text_content, self.whitelist):
                logging.info(f"Archivo omitido por contener palabras en la blacklist: {file_path}")
                self.add_to_skipped_files(os.path.basename(file_path))
                if os.path.exists(file_path):  # Verificar existencia antes de eliminar
                    os.remove(file_path)
                else:
                    logging.warning(f"Archivo omitido no encontrado para eliminar: {file_path}")
                return

            elif text_content is not None:
                #print('¿vacio sd')
                self.save_text_file(txt_path, x_folder, z_folder, original_filename, text_content)
            else:
                print(f'{file_path} contiene texto: {text_content}')
                logging.warning(f"No se pudo extraer texto del archivo: {file_path}")
                self.add_to_skipped_files(os.path.basename(file_path))

        # Verificar existencia antes de eliminar después de procesar
        if os.path.exists(file_path):
            time.sleep(1)  # Esperar 1 segundo antes de eliminar
            try:
                os.remove(file_path)
                logging.info(f"Archivo procesado y eliminado: {file_path}")
            except Exception as e:
                logging.error(f"Error al eliminar archivo procesado {file_path}: {e}")
        else:
            logging.warning(f"Archivo procesado no encontrado para eliminar: {file_path}")
        
        gc.collect()


    def contains_blacklisted_word(self, text, bl):
        value = any(word.lower() in text.lower() for word in bl)
        return value

    def extract_text_from_file(self, file_path):
        if file_path.lower().endswith('.pdf'):
            return self.extract_text_from_pdf(file_path)
        elif file_path.lower().endswith(('.jpg', '.jpeg', '.png')):
            return self.extract_text_with_ocr(file_path)
        elif file_path.lower().endswith('.docx'):
            return self.extract_text_from_docx(file_path)
        elif file_path.lower().endswith('.html'):
            return self.extract_text_from_html(file_path)
        elif file_path.lower().endswith('.xlsx'):
            return self.extract_text_from_xlsx(file_path)
        return None

    def extract_text_from_pdf(self, pdf_path, ocr_ok = False):
        try:
            reader = PdfReader(pdf_path)
            text = ''.join(page.extract_text() for page in reader.pages if page.extract_text())
            text_por_pagina = [page.extract_text() for page in reader.pages if page.extract_text()]
            #Vemos si el texto es muy corto, en cuyo caso usamos OCR o si tiene paginas con menos de N palabras
            if len(text) < TEXT_THRESHOLD or any(len(page.split()) < TEXT_THRESHOLD/10 for page in text_por_pagina) and ocr_ok == True: ####### ----->Cambio
                
                return self.extract_text_from_pdf_with_ocrmypdf(pdf_path)
            else:
                return text
        except Exception as e:
            logging.error(f"Error al leer el PDF {pdf_path}: {e}")
            print(f"Error al leer el PDF {pdf_path}: {e}")
            return None

    def extract_text_from_pdf_with_ocrmypdf(self, pdf_path):
        #print(f"Procesando PDF con OCR: {pdf_path}")
        try:
            
            temp_pdf_path = pdf_path.replace('.pdf', '_ocr.pdf')

            print(f'Procesando con OCR archivo: {pdf_path}')
            #command = ['ocrmypdf', '--force-ocr', '--output-type', 'pdf', pdf_path, temp_pdf_path]
            command = ['ocrmypdf','--force-ocr','--rotate-pages','--deskew','--output-type', 'pdf',pdf_path,temp_pdf_path]

            with subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True) as proc:
                for line in proc.stdout:
                    tqdm.write(line.strip(), end='\r')

            text = self.extract_text_from_pdf(temp_pdf_path, ocr_ok=False)
            os.remove(temp_pdf_path)
            print('OCR Finalizado!')
            return text
        except Exception as e:
            print(f"Error al procesar PDF con OCR {pdf_path}: {e}")
            logging.error(f"Error al procesar PDF con OCR {pdf_path}: {e}")
            return None

    def extract_text_with_ocr(self, image_path):
        try:
            result = self.reader.readtext(image_path, detail=0)
            return '\n'.join(result)
        except Exception as e:
            logging.error(f"Error en OCR para {image_path}: {e}")
            return None

    def extract_text_from_docx(self, docx_path):
        try:
            doc = Document(docx_path)
            text = '\n'.join([paragraph.text for paragraph in doc.paragraphs])
            return text
        except Exception as e:
            logging.error(f"Error al extraer texto de DOCX {docx_path}: {e}")
            return None

    def extract_text_from_html(self, html_path):
        try:
            with open(html_path, 'r', encoding='utf-8') as file:
                soup = BeautifulSoup(file, 'html.parser')
                text = soup.get_text(separator='\n')
            return text
        except Exception as e:
            logging.error(f"Error al extraer texto de HTML {html_path}: {e}")
            return None

    def extract_text_from_xlsx(self, xlsx_path):
        try:
            workbook = load_workbook(xlsx_path, data_only=True)
            text = ""
            for sheet in workbook.sheetnames:
                worksheet = workbook[sheet]
                for row in worksheet.iter_rows(values_only=True):
                    row_text = "\t".join([str(cell) if cell is not None else "" for cell in row])
                    text += row_text + "\n"
            return text
        except Exception as e:
            logging.error(f"Error al extraer texto de XLSX {xlsx_path}: {e}")
            return None

    def save_text_file(self, txt_path, x_folder, z_folder, original_filename, content):
        with open(txt_path, 'w', encoding='utf-8') as txt_file:
            txt_file.write(f"Codigo Externo: {x_folder}\n")
            txt_file.write(f"Rut Proveedor: {z_folder}\n")
            txt_file.write(f"Nombre Original: {original_filename}\n\n")
            txt_file.write("Contenido:\n")
            txt_file.write(content)
        logging.info(f"Archivo de texto guardado: {txt_path}")

def main():
    input_folder = INPUT_FOLDER
    processor = AttachmentProcessor(input_folder, blacklist=BLACKLIST, blacklist_filename=BLACKLIST_FILENAME, whitelist=WHITELIST)
    processor.collect_and_copy_files()  # Fase 1: Copia de archivos
    processor.process_files()           # Fase 2: Procesamiento de archivos

if __name__ == "__main__":
    main()
