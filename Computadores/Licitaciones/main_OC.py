import os
import requests
import pandas as pd
import logging
import glob
import json
import re
from datetime import datetime
from unidecode import unidecode
from zipfile import ZipFile
from io import BytesIO
from tqdm import tqdm
import sys
from pathlib import Path

# Import parameters
from parameters_OC import *

# Setup paths relative to the script location
SCRIPT_DIR = Path(os.path.dirname(os.path.abspath(__file__)))
TEMP_FOLDER_PATH = SCRIPT_DIR / "temp"
INSTANCES_FOLDER_PATH = SCRIPT_DIR / "created_instances" 
INSTANCE_FOLDER_PATH = INSTANCES_FOLDER_PATH / INSTANCE_NAME
LOG_FILE_PATH = INSTANCE_FOLDER_PATH / f"{INSTANCE_NAME}.log"
OUTPUT_FILE_PATH = INSTANCE_FOLDER_PATH / f"{INSTANCE_NAME}.xlsx"
PARAMS_FILE_PATH = INSTANCE_FOLDER_PATH / "params.txt"

def setup_environment():
    """
    Set up the environment by checking if instance already exists and creating necessary folders.
    """
    # Check if instance already exists
    if os.path.exists(INSTANCE_FOLDER_PATH):
        raise ValueError(f"Instance '{INSTANCE_NAME}' already exists. Please choose a different name.")
    
    # Create necessary folders
    os.makedirs(INSTANCE_FOLDER_PATH, exist_ok=True)
    os.makedirs(TEMP_FOLDER_PATH, exist_ok=True)
    
    # Set up logging
    logging.basicConfig(filename=str(LOG_FILE_PATH), level=logging.INFO,
                        format='%(asctime)s - %(levelname)s - %(message)s')
    
    # Save parameters to file
    save_parameters()
    
    logging.info(f"Environment set up for instance: {INSTANCE_NAME}")
    print(f"Environment set up for instance: {INSTANCE_NAME}")

def save_parameters():
    """
    Save the parameters used for this instance to a text file.
    """
    import parameters_OC as parameters
    with open(PARAMS_FILE_PATH, 'w') as f:
        f.write(f"Parameters used for instance: {INSTANCE_NAME}\n")
        f.write(f"Created on: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n\n")
        
        # Extract parameters from the parameters module
        for param_name in dir(parameters):
            if not param_name.startswith('__') and not param_name.startswith('_'):
                param_value = getattr(parameters, param_name)
                if not callable(param_value):
                    if isinstance(param_value, list) and len(param_value) > 5:
                        f.write(f"{param_name} = {param_value[:5]}... (truncated)\n")
                    else:
                        f.write(f"{param_name} = {param_value}\n")
        
        # Add generated paths information
        f.write("\nGenerated Paths:\n")
        f.write(f"SCRIPT_DIR = {SCRIPT_DIR}\n")
        f.write(f"TEMP_FOLDER_PATH = {TEMP_FOLDER_PATH}\n")
        f.write(f"INSTANCES_FOLDER_PATH = {INSTANCES_FOLDER_PATH}\n")
        f.write(f"INSTANCE_FOLDER_PATH = {INSTANCE_FOLDER_PATH}\n")
        f.write(f"LOG_FILE_PATH = {LOG_FILE_PATH}\n")
        f.write(f"OUTPUT_FILE_PATH = {OUTPUT_FILE_PATH}\n")
        f.write(f"PARAMS_FILE_PATH = {PARAMS_FILE_PATH}\n")
    
    logging.info(f"Parameters saved to {PARAMS_FILE_PATH}")
    print(f"Parameters saved to {PARAMS_FILE_PATH}")

def download_file(url, save_path):
    """
    Download a file with progress indication.
    
    Args:
        url (str): URL to download from
        save_path (str): Path to save the file to
    
    Returns:
        bool: True if download successful, False otherwise
    """
    try:
        response = requests.get(url, stream=True)
        response.raise_for_status()

        total_size = int(response.headers.get('content-length', 0))
        block_size = 1024  # 1 Kibibyte
        t = tqdm(total=total_size, unit='iB', unit_scale=True, desc=f"Downloading {os.path.basename(str(save_path))}")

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

def open_multiple_csv_zip(zip_file_path):
    """
    Open and combine multiple CSV files within a ZIP archive.
    
    Args:
        zip_file_path (str): Path to the ZIP file
    
    Returns:
        pd.DataFrame: Combined DataFrame from all CSV files in the ZIP
    """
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



def filter_by_mecanismo(df):
    """
    Filter the DataFrame to include only rows with specific mechanism types.
    
    Args:
        df (pd.DataFrame): Input DataFrame
    
    Returns:
        pd.DataFrame: Filtered DataFrame
    """
    return df[df[COLUMN_FILTER_MECANISMO].isin(FILTER_MECANISMO)].copy()

def filter_by_status_oc(df):
    """
    Args:
        df (pd.DataFrame): Input DataFrame
    
    Returns:
        pd.DataFrame: Filtered DataFrame
    """
    return df[df[STATUS_OC_COLUMN].isin(FILTER_STATUS_OC)].copy()

def extract_codigo_ca(df):
    """
    Extract external codes using regex from the specified column and create a new column.
    
    Args:
        df (pd.DataFrame): Input DataFrame
    
    Returns:
        pd.DataFrame: DataFrame with the new code column
    """
    # Create a copy to avoid modifying the original DataFrame
    result_df = df.copy()
    
    # Create a new column for the extracted codes
    result_df[NEW_COLUMN_CODE_NAME] = ""
    
    # Apply regex extraction to each row in the specified column
    for idx, row in result_df.iterrows():
        if pd.notna(row[COLUMN_SEARCH_CODE]):
            match = re.search(REGEX, str(row[COLUMN_SEARCH_CODE]))
            if match:
                result_df.at[idx, NEW_COLUMN_CODE_NAME] = match.group(0)
    
    logging.info(f"External codes extracted and added to column: {NEW_COLUMN_CODE_NAME}")
    print(f"External codes extracted and added to column: {NEW_COLUMN_CODE_NAME}")
    
    return result_df

def filter_by_category(row):
    """
    Check if a row belongs to the desired product categories.
    The category filter checks the column specified in COLUMN_FILTER_CATEGORIES.
    
    Args:
        row (pd.Series): Row to check
    
    Returns:
        bool: True if the row passes the filter, False otherwise
    """
    if CATEGORY_FILTER_ON:
        # Check if the product is in the desired categories
        if row[COLUMN_FILTER_CATEGORIES] not in CATEGORY_FILTER:
            return False
    return True

def filter_by_text(row):
    """
    Apply whitelist and blacklist filters to a row.
    
    Args:
        row (pd.Series): Row to check
    
    Returns:
        bool: True if the row passes the filter, False otherwise
    """
    if WHITE_BLACK_FILTER_ON:
        text = ' '.join(row[WB_LIST_COLS_SEARCH].fillna('').astype(str)).lower()
        text = unidecode(text)    
        if not any(word in text for word in WHITE_LIST):
            return False
        if any(word in text for word in BLACK_LIST):
            return False
    return True

def process_file(zip_file_name):
    """
    Process and filter a downloaded zip file.
    
    Args:
        zip_file_name (str): Name of the zip file (without extension)
    
    Returns:
        pd.DataFrame: Filtered DataFrame or empty DataFrame if no data matches
    """
    print(f"Processing file: {zip_file_name}")
    logging.info(f"Processing file: {zip_file_name}")

    zip_file_path = TEMP_FOLDER_PATH / f"{zip_file_name}.zip"
    df = open_multiple_csv_zip(zip_file_path)

    if df.empty:
        logging.info(f"No relevant data found in file: {zip_file_name}")
        print(f"  -> No relevant data in file: {zip_file_name}")
        return pd.DataFrame()
    
    initial_row_count = df.shape[0]
    
    # Apply filters in a logical order
    
    # 1. First filter by mecanismo if required
    if FILTER_MECANISMO_ON:
        df = filter_by_mecanismo(df)
        after_mecanismo_count = df.shape[0]
        logging.info(f"After mecanismo filter: {after_mecanismo_count} rows out of {initial_row_count} for {zip_file_name}")
        print(f"  -> After mecanismo filter: {after_mecanismo_count} rows out of {initial_row_count} for {zip_file_name}")
        
        if df.empty:
            logging.info(f"No matching mecanismo found in file: {zip_file_name}")
            print(f"  -> No matching mecanismo found in file: {zip_file_name}")
            return pd.DataFrame()

    # 2. First Status of Purchase Order
    if FILTER_STATUS_OC_ON:
        df = filter_by_status_oc(df)
        after_statusoc_count = df.shape[0]
        logging.info(f"After status_oc filter: {after_statusoc_count} rows out of {df.shape[0]} for {zip_file_name}")
        print(f"  -> After status_oc filter: {after_statusoc_count} rows out of {df.shape[0]} for {zip_file_name}")
        
        if df.empty:
            logging.info(f"No matching status_oc found in file: {zip_file_name}")
            print(f"  -> No matching status_oc found in file: {zip_file_name}")
            return pd.DataFrame()
    

    
    # 3. Extract external codes if required
    if GET_CODE_CA_ON:
        df = extract_codigo_ca(df)
        code_extraction_count = df[df[NEW_COLUMN_CODE_NAME] != ""].shape[0]
        logging.info(f"Extracted {code_extraction_count} external codes for {zip_file_name}")
        print(f"  -> Extracted {code_extraction_count} external codes for {zip_file_name}")
    
    # 4. Then apply category and text filters
    if CATEGORY_FILTER_ON or WHITE_BLACK_FILTER_ON:
        filtered_codes = {row[FILTER_BY] for _, row in tqdm(df.iterrows(), total=df.shape[0],
                                                                  desc=f"Filtering rows in {zip_file_name}")
                          if filter_by_category(row) and filter_by_text(row)}
        
        df_filtered = df[df[FILTER_BY].isin(filtered_codes)].copy()
        filtered_row_count = df_filtered.shape[0]

        logging.info(f"After category/text filter: {filtered_row_count} rows out of {df.shape[0]} for {zip_file_name}")
        print(f"  -> After category/text filter: {filtered_row_count} rows out of {df.shape[0]} for {zip_file_name}")
        
        if df_filtered.empty:
            logging.info(f"No data matched the filter criteria in file: {zip_file_name}")
            print(f"  -> No data matched the filter criteria in file: {zip_file_name}")
            return pd.DataFrame()
    else:
        df_filtered = df
    
    # Clean up the temp file after processing
    os.remove(zip_file_path)
    logging.info(f"Deleted temp file: {zip_file_path}")
    print(f"  -> Deleted temp file: {zip_file_path}")
    
    return df_filtered

def clean_dataframe_for_excel(df):
    """
    Clean the DataFrame to remove characters that Excel can't handle.
    
    Args:
        df (pd.DataFrame): Input DataFrame
    
    Returns:
        pd.DataFrame: Cleaned DataFrame
    """
    # Create a copy to avoid modifying the original
    cleaned_df = df.copy()
    
    # Excel doesn't support certain control characters (Unicode U+0000 through U+001F)
    # except for tab (U+0009), LF (U+000A), and CR (U+000D)
    for col in cleaned_df.columns:
        if cleaned_df[col].dtype == object or cleaned_df[col].dtype == str:  # Only clean string columns
            # Replace control characters and other problematic characters with empty string
            cleaned_df[col] = cleaned_df[col].astype(str).apply(
                lambda x: re.sub(r'[\x00-\x08\x0B\x0C\x0E-\x1F\x7F]', '', x)
            )
    
    logging.info(f"DataFrame cleaned for Excel compatibility")
    return cleaned_df

def save_checkpoint(df, suffix=""):
    """
    Save the current DataFrame as a checkpoint.
    
    Args:
        df (pd.DataFrame): DataFrame to save
        suffix (str): Optional suffix to add to the filename
    """
    if df.empty:
        logging.info(f"Checkpoint not saved as DataFrame is empty")
        return
    
    try:
        # Try to save the DataFrame directly first
        try:
            df.to_excel(OUTPUT_FILE_PATH, index=False)
            logging.info(f"Checkpoint saved to {OUTPUT_FILE_PATH} - {len(df)} rows{' ' + suffix if suffix else ''}")
            print(f"Checkpoint saved to {OUTPUT_FILE_PATH} - {len(df)} rows{' ' + suffix if suffix else ''}")
        except Exception as excel_error:
            # If there's an error (likely due to illegal characters), then clean and try again
            logging.warning(f"Error saving raw data: {excel_error}, attempting to clean data")
            print(f"Error saving raw data, cleaning data and retrying...")
            
            # Clean the DataFrame only when needed
            clean_df = clean_dataframe_for_excel(df)
            clean_df.to_excel(OUTPUT_FILE_PATH, index=False)
            logging.info(f"Checkpoint saved with cleaned data to {OUTPUT_FILE_PATH} - {len(clean_df)} rows{' ' + suffix if suffix else ''}")
            print(f"Checkpoint saved with cleaned data to {OUTPUT_FILE_PATH} - {len(clean_df)} rows{' ' + suffix if suffix else ''}")
    except Exception as e:
        logging.error(f"Error saving checkpoint: {e}")
        print(f"Error saving checkpoint: {e}")

def sample_data(df, n=NSAMPLE, seed=SEED):
    """
    Sample N unique FILTER_BY and return all rows associated with those codes.
    
    Args:
        df (pd.DataFrame): Input DataFrame
        n (int): Number of unique codes to sample
        seed (int): Random seed for reproducibility
    
    Returns:
        pd.DataFrame: Sampled DataFrame
    """
    print(f"Sampling {n} unique {FILTER_BY} from the DataFrame...")
    if df[FILTER_BY].nunique() <= n:
        logging.info(f"Less than {n} unique codes found ({df[FILTER_BY].nunique()}). Returning all data.")
        print(f"Less than {n} unique codes found ({df[FILTER_BY].nunique()}). Returning all data.")
        return df
        
    unique_codes = df[FILTER_BY].drop_duplicates().sample(n=n, random_state=seed)
    sample_df = df[df[FILTER_BY].isin(unique_codes)]
    logging.info(f"Sampled {len(unique_codes)} unique codes, resulting in {sample_df.shape[0]} rows")
    print(f"Sampled {len(unique_codes)} unique codes, resulting in {sample_df.shape[0]} rows")
    return sample_df

def create_filename_from_dates():
    """
    Generate a filename based on the min and max date in DATES list.
    
    Returns:
        str: Generated filename
    """
    dates = []
    for date_str in DATES:
        try:
            date_obj = datetime.strptime(date_str, "%Y-%m")
            dates.append(date_obj)
        except ValueError:
            logging.warning(f"Date {date_str} does not match the expected format YYYY-MM.")
    
    if not dates:
        return INSTANCE_NAME
    
    min_date = min(dates).strftime("%Y%m")
    max_date = max(dates).strftime("%Y%m")
    
    filename = f"{min_date}_{max_date}"
    return filename

def main():
    """
    Main function to handle the downloading, processing, and saving of data.
    """
    try:
        # Set up environment (check if instance exists, create folders, etc.)
        setup_environment()
        
        # List to store DataFrames from all dates
        all_dfs = []
        
        # Initialize combined DataFrame
        combined_df = pd.DataFrame()
        
        # Process each date
        for i, date in enumerate(tqdm(DATES, desc="Processing dates")):
            # Format the date for the filename
            zip_file_name = date.replace("-", "0") if len(date.split("-")[1]) == 1 else date
            zip_file_name = f"{date[:4]}-{zip_file_name[-2:]}"
            
            # Download and process the file
            url = BASE_URL.replace("[date]", date)
            if download_file(url, TEMP_FOLDER_PATH / f"{zip_file_name}.zip"):
                df = process_file(zip_file_name)
                if not df.empty:
                    all_dfs.append(df)
                    
                    # Update combined DataFrame
                    if combined_df.empty:
                        combined_df = df
                    else:
                        combined_df = pd.concat([combined_df, df], ignore_index=True)
                    
                    # Save checkpoint after processing each date
                    save_checkpoint(combined_df, f"after processing {i+1}/{len(DATES)} dates")
        
        # Check if we collected any data
        if not all_dfs:
            logging.warning("No data collected from any date. Exiting.")
            print("Warning: No data collected from any date. Exiting.")
            return
        
        # Make sure we have a combined DataFrame
        if combined_df.empty:
            combined_df = pd.concat(all_dfs, ignore_index=True)
        
        logging.info(f"Combined DataFrame has {combined_df.shape[0]} rows")
        print(f"Combined DataFrame has {combined_df.shape[0]} rows")
        
        # Sample if required
        if SAMPLE and not combined_df.empty:
            combined_df = sample_data(combined_df)
            # Save checkpoint after sampling
            save_checkpoint(combined_df, "after sampling")
        
        # Save the final DataFrame (with cleaning)
        save_checkpoint(combined_df, "final")
        
        print(f"Processing complete. Check the log file for detailed information: {LOG_FILE_PATH}")
        
    except Exception as e:
        logging.error(f"Error in main function: {e}", exc_info=True)
        print(f"Error: {e}")
        raise

if __name__ == "__main__":
    print(f"Starting data processing for instance: {INSTANCE_NAME}")
    main()