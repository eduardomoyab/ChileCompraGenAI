import os
import shutil
import subprocess
import logging
from tqdm import tqdm

# Configuración de entrada
INPUT_FOLDER = '202301_202312_SAMPLE5_SEED777_WINNERS'

# Configuración de logging
logging.basicConfig(
    filename=os.path.join(os.path.dirname(__file__), 'extract_attachments.log'),
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)

def extract_with_winrar(file_path, destination_folder):
    """
    Extrae un archivo .zip o .rar en la carpeta destino usando WinRAR, solo iniciando desde la primera parte.
    """
    try:
        winrar_path = r"C:\Program Files\WinRAR\WinRAR.exe"
        winrar_command = [winrar_path, 'x', '-o+', file_path, destination_folder]
        subprocess.run(winrar_command, check=True)
        logging.info(f"Archivo extraído: {file_path}")

    except subprocess.CalledProcessError as e:
        logging.error(f"Error al extraer {file_path} con WinRAR: {e}. Omitiendo este archivo y continuando.")

def delete_macosx_folders(folder_path):
    """
    Elimina todas las carpetas `__MACOSX` encontradas en la estructura de `folder_path`.
    """
    for root, dirs, _ in os.walk(folder_path):
        if '__MACOSX' in dirs:
            macosx_folder = os.path.join(root, '__MACOSX')
            shutil.rmtree(macosx_folder, ignore_errors=True)
            logging.info(f"Carpeta __MACOSX eliminada en: {macosx_folder}")

def move_files_out_of_subfolders(folder_path):
    """
    Mueve todos los archivos de subcarpetas a la carpeta principal y elimina las subcarpetas vacías.
    """
    # Eliminar todas las carpetas `__MACOSX` antes de procesar
    delete_macosx_folders(folder_path)

    # Procesar los archivos y subcarpetas restantes
    for root, dirs, files in os.walk(folder_path, topdown=False):
        dirs[:] = [d for d in dirs if d.lower() != '__macosx']

        for file in files:
            file_path = os.path.join(root, file)
            destination_path = os.path.join(folder_path, file)

            # Mover archivo si está en una subcarpeta
            if root != folder_path and os.path.exists(file_path):
                try:
                    if os.path.exists(destination_path):
                        os.remove(destination_path)  # Reemplazar archivo si ya existe
                        logging.info(f"Archivo existente eliminado: {destination_path}")
                    
                    shutil.move(file_path, destination_path)
                    logging.info(f"Archivo movido: {file_path} -> {destination_path}")
                except PermissionError:
                    logging.warning(f"No se pudo eliminar o mover el archivo por permisos insuficientes: {destination_path}")
                except FileNotFoundError:
                    logging.warning(f"Archivo ya no existe: {destination_path}")

        # Eliminar subcarpetas vacías después de mover los archivos
        for dir in dirs:
            dir_path = os.path.join(root, dir)
            if os.path.isdir(dir_path):
                shutil.rmtree(dir_path, ignore_errors=True)
                logging.info(f"Carpeta eliminada: {dir_path}")

def has_multiple_parts(base_name, category_path):
    """
    Verifica si un archivo .rar dividido tiene múltiples partes (part2, part3, etc.).
    """
    return os.path.exists(os.path.join(category_path, f"{base_name}.part2.rar"))

def clean_category_folder(category_path):
    """
    Extrae archivos comprimidos y mueve todos los archivos de subcarpetas a la carpeta principal.
    """
    compressed_files = sorted(os.listdir(category_path))
    for item in compressed_files:
        item_path = os.path.join(category_path, item)

        # Solo extrae si es la primera parte o no tiene `.part`
        if item.lower().endswith(('.zip', '.rar')) and ('.part' not in item or '.part1' in item):
            base_name = item.split('.part')[0]
            
            # Verificar si el archivo es de varias partes
            if '.part' in item and not has_multiple_parts(base_name, category_path):
                # Si solo tiene una parte (por ejemplo, .part1 sin .part2), omitir y eliminar
                logging.warning(f"Omitiendo archivo incompleto de una sola parte: {item_path}")
                try:
                    os.remove(item_path)
                except FileNotFoundError:
                    logging.warning(f"Archivo ya eliminado: {item_path}")
                continue

            # Intentar extraer el archivo
            logging.info(f"Iniciando extracción para: {item_path}")
            extract_with_winrar(item_path, category_path)

    # Eliminar todos los archivos comprimidos después de la extracción
    for item in compressed_files:
        item_path = os.path.join(category_path, item)
        if item.lower().endswith(('.zip', '.rar')):
            try:
                os.remove(item_path)
                logging.info(f"Archivo comprimido eliminado: {item_path}")
            except FileNotFoundError:
                logging.warning(f"Archivo ya eliminado: {item_path}")

    # Mover archivos de subcarpetas a la carpeta principal y eliminar las subcarpetas
    move_files_out_of_subfolders(category_path)

def process_folder(input_folder):
    """
    Recorre la estructura de carpetas y aplica limpieza a cada carpeta `econ` y `tech`.
    """
    seller_path = os.path.join(input_folder, 'seller')
    
    if not os.path.isdir(seller_path):
        logging.error(f"No se encontró la carpeta 'seller' en {input_folder}.")
        return

    # Aplicar tqdm a nivel de carpetas dentro de `seller`
    for first_level_folder in tqdm(os.listdir(seller_path), desc="Procesando carpetas de primer nivel en seller"):
        first_level_path = os.path.join(seller_path, first_level_folder)

        if os.path.isdir(first_level_path):
            for second_level_folder in os.listdir(first_level_path):
                second_level_path = os.path.join(first_level_path, second_level_folder)

                if os.path.isdir(second_level_path):
                    for category_folder in ['econ', 'tech']:
                        category_path = os.path.join(second_level_path, category_folder)
                        
                        if os.path.isdir(category_path):
                            clean_category_folder(category_path)

def main():
    # Ruta a la carpeta 'attachments'
    attachments_folder = os.path.join(os.path.dirname(__file__), 'attachments')
    input_folder_path = os.path.join(attachments_folder, INPUT_FOLDER)

    if not os.path.isdir(input_folder_path):
        logging.error(f"La carpeta de entrada '{input_folder_path}' no existe.")
        return

    # Procesar la carpeta especificada
    process_folder(input_folder_path)

if __name__ == "__main__":
    main()
