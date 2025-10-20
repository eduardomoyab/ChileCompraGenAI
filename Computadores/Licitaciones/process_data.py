import os
import pandas as pd
import glob
import logging
from datetime import datetime
from tqdm import tqdm

PATH_MAIN = "/Users/rodrigoguerra/git/ScrapMP"
PATH_MAIN = "D:/Tesis 2024 Compras Publicas/ScrapMP/Medicamentos"
PATH_CHANNEL = os.path.join(PATH_MAIN, "Licitacion")
INPUT_FOLDER_PATH = os.path.join(PATH_CHANNEL, "filtered_data")
OUTPUT_FOLDER_PATH = os.path.join(PATH_CHANNEL, "processed_data")
LOG_FILE_PATH = os.path.join(PATH_CHANNEL, "process_data.log")
SAMPLE = True
NSAMPLE = 50
ONLY_WINNERS = True
SEED = 777

# Configure logging
if os.path.exists(LOG_FILE_PATH):
    os.remove(LOG_FILE_PATH)
logging.basicConfig(filename=LOG_FILE_PATH, level=logging.WARNING, 
                    format='%(asctime)s - %(levelname)s - %(message)s')

def get_excel_files(directory):
    """Get all Excel files from the specified directory."""
    print("Fetching Excel files...")
    excel_files = glob.glob(os.path.join(directory, "*.xlsx"))
    if not excel_files:
        logging.warning("No Excel files found in the specified directory.")
        print("Warning: No Excel files found.")
    else:
        print(f"Found {len(excel_files)} Excel files.")
    return excel_files

def merge_excel_files(excel_files):
    """Merge all Excel files into a single DataFrame."""
    print("Merging Excel files...")
    df_list = []
    base_columns = None
    
    for file in tqdm(excel_files, desc="Processing files"):
        df = pd.read_excel(file)
        if base_columns is None:
            base_columns = df.columns
        elif not df.columns.equals(base_columns):
            logging.warning(f"File {file} has different columns than the base structure.")
            print(f"Warning: {file} has different columns. Skipping this file.")
            continue
        df_list.append(df)
    
    if not df_list:
        logging.warning("No data to merge. Returning an empty DataFrame.")
        print("Warning: No data to merge.")
        return pd.DataFrame()
    
    big_df = pd.concat(df_list, ignore_index=True)
    print("Merge completed.")
    return big_df

def filter_df(df):
    """ Filter by some criteria like only adjudicadas"""
    df = df[df["Estado"]=="Adjudicada"].copy()
    if ONLY_WINNERS:
        df = df[df["Oferta seleccionada"] == "Seleccionada"].copy()
    return df

def create_idofertaproveedor(df):
    """
    Creates a new column 'IdOfertaProveedor' that assigns a unique ID for each combination of 
    'CodigoExterno' and 'RutProveedor', while handling cases where there are multiple offers 
    for the same combination of 'CodigoExterno', 'RutProveedor', and 'Correlativo'.
    
    Parameters:
    df (pd.DataFrame): The input DataFrame containing 'CodigoExterno', 'RutProveedor', and 'Correlativo' columns.
    
    Returns:
    pd.DataFrame: The modified DataFrame with a new 'IdOfertaProveedor' column.
    """
    
    # Create a helper column that combines 'CodigoExterno' and 'RutProveedor'
    df['OfertaKey'] = df['CodigoExterno'] + df['RutProveedor']
    
    # Use groupby to apply a cumulative count for identical 'OfertaKey' + 'Correlativo'
    df['N_OfertaProveedor'] = df.groupby(['OfertaKey', 'Correlativo']).cumcount() + 1
    df['Id_OfertaProveedor'] = df['RutProveedor'].astype(str) + "_" + df['N_OfertaProveedor'].astype(str)
    
    # Drop the helper column
    df.drop(columns=['OfertaKey'], inplace=True)
    
    return df


def sample_data(big_df, n=NSAMPLE, seed=SEED):
    """Sample N unique 'CodigoExterno' and return all rows associated with those sampled 'CodigoExterno'."""
    print(f"Sampling {n} unique 'CodigoExterno' from the DataFrame...")
    unique_codes = big_df['CodigoExterno'].drop_duplicates().sample(n=n, random_state=seed)
    sample_df = big_df[big_df['CodigoExterno'].isin(unique_codes)]
    print("Sampling completed.")
    return sample_df

def get_filename(directory, SAMPLE = SAMPLE, NSAMPLE = NSAMPLE, ONLY_WINNERS = ONLY_WINNERS, SEED = SEED):
    """Generate a filename based on the min and max date of Excel files in the folder."""
    
    excel_files = get_excel_files(directory)
    
    # Extract dates from filenames in the format YYYY-MM
    dates = []
    for file in excel_files:
        # Extract the basename and remove the extension, assuming the format is YYYY-MM.xlsx
        file_name = os.path.basename(file).replace('.xlsx', '')
        
        try:
            # Convert the file name to a datetime object
            file_date = datetime.strptime(file_name, "%Y-%m")
            dates.append(file_date)
        except ValueError:
            logging.warning(f"File name {file_name} does not match the expected format YYYY-MM.")
            print(f"Warning: File name {file_name} does not match the expected format YYYY-MM.")
    
    if not dates:
        logging.error("No valid dates found in Excel filenames.")
        return None

    # Get the minimum and maximum dates
    min_date = min(dates).strftime("%Y%m")
    max_date = max(dates).strftime("%Y%m")
    
    # Create the filename
    if SAMPLE and ONLY_WINNERS:
        filename = f"{min_date}_{max_date}_SAMPLE{NSAMPLE}_SEED{SEED}_WINNERS"
    elif SAMPLE:
        filename = f"{min_date}_{max_date}_SAMPLE{NSAMPLE}_SEED{SEED}"
    elif ONLY_WINNERS:
        filename = f"{min_date}_{max_date}_WINNERS"
    else:
        filename = f"{min_date}_{max_date}"
    
    return filename

def save_to_excel(df, output_file):
    """Save DataFrame to an Excel file."""
    print(f"Saving {df.shape[0]} rows to {output_file}...")
    logging.info(f"Saving {df.shape[0]} rows to {output_file}...")
    df.to_excel(output_file, index=False)
    print(f"Saved to {output_file}.")

if __name__ == "__main__":
    # Get data
    excel_files = get_excel_files(INPUT_FOLDER_PATH)
    
    # Step 2: Merge Excel files
    df = merge_excel_files(excel_files)
    
    if df.empty:
        logging.warning("The merged DataFrame is empty. Exit.")
        print("Warning: The merged DataFrame is empty. Exit.")
        raise ValueError("The merged DataFrame is empty")
    
    if ONLY_WINNERS:
        df = filter_df(df)
    if SAMPLE:
        df = sample_data(df)

    df = create_idofertaproveedor(df)
    
    # Save
    filename = get_filename(INPUT_FOLDER_PATH)
    save_to_excel(df, output_file = os.path.join(OUTPUT_FOLDER_PATH, filename + ".xlsx"))
