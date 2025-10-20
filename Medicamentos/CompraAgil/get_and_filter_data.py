import os
import requests
import pandas as pd
import logging
from unidecode import unidecode
from zipfile import ZipFile
from io import BytesIO
from tqdm import tqdm

# mensaje: este era el metodo antiguo. Con el main_oc deberias poder deescaqrgar en teoria la misma data, aunque con un schema distinto.


# Define constants
BASE_URL = "https://transparenciachc.blob.core.windows.net/trnspchc/COT_[date].zip"
DATES = ["2023-01", "2023-02", "2023-03", "2023-04", "2023-05", "2023-06",
         "2023-07", "2023-08", "2023-09", "2023-10", "2023-11", "2023-12"]

WHITE_LIST = ["medicamentos","medicamento"]
BLACK_LIST = ["servicios","alimentos","alimento"]
PATH_MAIN = "/Users/rodrigoguerra/git/ScrapMP"
PATH_MAIN = "D:/Tesis 2024 Compras Publicas/ScrapMP/Medicamentos"
PATH_CHANNEL = os.path.join(PATH_MAIN, "CompraAgil")
TEMP_FOLDER_PATH = os.path.join(PATH_CHANNEL, "temp")
OUTPUT_FOLDER_PATH = os.path.join(PATH_CHANNEL, "filtered_data")
LOG_FILE_PATH = os.path.join(PATH_CHANNEL, "get_and_filter_data.log")

cols_search = [
    "NombreCotizacion", "DescripcionCotizacion",
    "ProductoCotizado", "NombreProductoGenerico", "DetalleCotizacion"
]

#Codigo Producto. Rubro 1 Medicamentos y productos farmaceuticos asigna 51.
PRODUCT_FILTER = 51

# Set up logging
logging.basicConfig(filename=LOG_FILE_PATH, level=logging.INFO,
                    format='%(asctime)s - %(levelname)s - %(message)s')

# Function to download a file with progress indication
def download_file(url, save_path):
    try:
        response = requests.get(url, stream=True)
        response.raise_for_status()

        total_size = int(response.headers.get('content-length', 0))
        block_size = 1024  # 1 Kibibyte
        t = tqdm(total=total_size, unit='iB', unit_scale=True, desc=f"Downloading {os.path.basename(save_path)}")

        with open(save_path, 'wb') as file:
            for data in response.iter_content(block_size):
                t.update(len(data))
                file.write(data)
        t.close()

        if total_size != 0 and t.n != total_size:
            logging.warning(f"Download incomplete: {url}")
            return False

        logging.info(f"Successfully downloaded {save_path}")
        return True
    except requests.exceptions.RequestException as e:
        logging.warning(f"Failed to download {url}: {e}")
        return False

# Function to filter rows based on product and then on white and black lists
def filter_category(row, white_list, black_list, cols):
    # Step 1: Check if the product is the desired one. Vemos si el codigoproducto empieza con 51
    if not str(row["CodigoProducto"]).startswith(str(PRODUCT_FILTER)):
        return False

    # Step 2: Apply whitelist and blacklist filters
    text = ' '.join(row[cols].fillna('').astype(str)).lower()
    text = unidecode(text)
    
    if not any(word in text for word in white_list):
        return False
    if any(word in text for word in black_list):
        return False
    return True

# Function to open and combine multiple CSV files within a ZIP archive
def open_multiple_csv_zip(zip_file_path):
    try:
        with ZipFile(zip_file_path, 'r') as z:
            file_names = z.namelist()
            if len(file_names) > 2:
                logging.warning(f"Number of files in {zip_file_path} is more than 2.")
            
            dfs = [pd.read_csv(BytesIO(z.open(file_name).read()), sep=";", encoding='latin-1', low_memory=False)
                   for file_name in file_names]
        return pd.concat(dfs)
    except Exception as e:
        logging.warning(f"Failed to open or combine CSV files in {zip_file_path}: {e}")
        return pd.DataFrame()

# Function to process and filter files
def process_file(zip_file_name, white_list, black_list, cols_search):
    print(f"Processing file: {zip_file_name}")
    logging.info(f"Processing file: {zip_file_name}")

    zip_file_path = os.path.join(TEMP_FOLDER_PATH, f"{zip_file_name}.zip")
    df = open_multiple_csv_zip(zip_file_path)

    if df.empty:
        logging.info(f"No relevant data found in file: {zip_file_name}")
        print(f"  -> No relevant data in file: {zip_file_name}")
        return
    
    initial_row_count = df.shape[0]
    filtered_codes = {row["CodigoCotizacion"] for _, row in tqdm(df.iterrows(), total=df.shape[0],
                                                              desc=f"Filtering rows in {zip_file_name}")
                      if filter_category(row, white_list, black_list, cols_search)}
    
    df_filtered = df[df["CodigoCotizacion"].isin(filtered_codes)].copy()
    filtered_row_count = df_filtered.shape[0]

    logging.info(f"Filtered {filtered_row_count} rows out of {initial_row_count} for {zip_file_name}")
    print(f"  -> Filtered {filtered_row_count} rows out of {initial_row_count} for {zip_file_name}")

    if not df_filtered.empty:
        save_filtered_xlsx(df_filtered, zip_file_name)
    else:
        logging.info(f"No data matched the filter criteria in file: {zip_file_name}")
        print(f"  -> No data matched the filter criteria in file: {zip_file_name}")

    # Clean up the temp file after processing
    os.remove(zip_file_path)
    logging.info(f"Deleted temp file: {zip_file_path}")
    print(f"  -> Deleted temp file: {zip_file_path}")

# Function to save filtered data as an XLSX file
def save_filtered_xlsx(df, file_name):
    xlsx_path = os.path.join(OUTPUT_FOLDER_PATH, f"{file_name}.xlsx")
    df.to_excel(xlsx_path, index=False)
    logging.info(f"Saved filtered data as XLSX: {xlsx_path}")
    print(f"  -> Saved filtered data as XLSX: {xlsx_path}")

# Main function to handle the downloading and processing of files
def main():
    os.makedirs(TEMP_FOLDER_PATH, exist_ok=True)
    os.makedirs(OUTPUT_FOLDER_PATH, exist_ok=True)
    
    for date in tqdm(DATES, desc="Processing dates"):
        zip_file_name = date.replace("-", "0") if len(date.split("-")[1]) == 1 else date
        zip_file_name = f"{date[:4]}-{zip_file_name[-2:]}"
        xlsx_file_path = os.path.join(OUTPUT_FOLDER_PATH, f"{zip_file_name}.xlsx")
        
        # Check if the processed XLSX already exists
        if os.path.exists(xlsx_file_path):
            logging.info(f"File {zip_file_name} already processed. Skipping.")
            print(f"Skipping already processed file: {zip_file_name}")
            continue
        
        print(f"Processing date: {date}")
        url = BASE_URL.replace("[date]", date)
        
        if download_file(url, os.path.join(TEMP_FOLDER_PATH, f"{zip_file_name}.zip")):
            process_file(zip_file_name, WHITE_LIST, BLACK_LIST, cols_search=cols_search)
        else:
            print(f"Failed to download file for date {date}. Check log for details.")
    
    print("Processing complete. Check the log file for detailed information.")

# Execute the main function
if __name__ == "__main__":
    print("Starting the file processing script...")
    main()
    print("Processing complete. Check the log file for detailed information.")
