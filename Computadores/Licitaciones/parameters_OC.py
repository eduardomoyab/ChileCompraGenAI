"""
OC
Parameters file for the data collection and processing script.
This file contains all the configurable parameters for the script.
"""

# Instance Name - This will be used to create a folder and name the output file
#INSTANCE_NAME = "OC_Medicamentos_202404_202503"
INSTANCE_NAME = "OC_Computadores_Licitaciones_202404-202503"

# API Parameters
BASE_URL= "https://transparenciachc.blob.core.windows.net/oc-da/[date].zip"

# List of dates to process (YYYY-M format)
DATES = ['2025-3', '2025-2', '2025-1', '2024-12', '2024-11', '2024-10',
         '2024-9', '2024-8', '2024-7', '2024-6', '2024-5', '2024-4']

#DATES = ['2025-3']

# Filter mecanismo
# AG: compra agil
FILTER_MECANISMO_ON = True
FILTER_MECANISMO = ["SE"]
COLUMN_FILTER_MECANISMO = "Tipo"

# To get codigo compra agil of type 5613-42-COT25
GET_CODE_CA_ON = True
COLUMN_SEARCH_CODE = "Nombre"
REGEX = r"(\d+)-(\d+)-COT(\d{2})"  # Regex to extract codes like 5613-42-COT25
NEW_COLUMN_CODE_NAME = "CodigoExterno"


######### FILTER AND SAMPLE PURCHASES #########

# Filter Estado OC
#
FILTER_STATUS_OC_ON = True
STATUS_OC_COLUMN = "Estado"
FILTER_STATUS_OC = ["Aceptada", "Recepcion Conforme"] 

# Filter and sample by.
# Works for every filter below
# IDItem: por Item, si se filtran notebooks y una oc tiene notebooks y pantallas, se guardan solo los notebooks
# ID: por OC, si una OC tiene un notebook se guardan todas sus filas, aunque las otras sean productos de otro rubro
FILTER_BY = "IDItem"

# Filter Categories - Define which product categories to include
# These are the categories corresponding to computer equipment
computadores_list = [
    'Computadores personales',
    'Computadores de escritorio',
    'Notebook, laptop o computador portátil excepto Tab',
    'Notebook, laptop o computador portátil excepto Tablet PC',
    'Notebook'
]

medicamentos_list = ['Medicamentos y productos farmacéuticos']

# Enable/disable category filtering
CATEGORY_FILTER_ON = True  # Set to True to filter by categories
#COLUMN_FILTER_CATEGORIES = "RubroN1" 
COLUMN_FILTER_CATEGORIES = "NombreroductoGenerico"  
CATEGORY_FILTER = computadores_list

# Text-based filtering using white/black lists
# White list: Only include items containing these words
# Black list: Exclude items containing these words
WHITE_BLACK_FILTER_ON = False  # Set to True to enable text-based filtering
WHITE_LIST = ["notebook", "laptop"]  # Only include items with these words
BLACK_LIST = ["arriendo"]  # Exclude items with these words

# Columns to search for WHITE_LIST and BLACK_LIST text filtering
# "NombreProductoGenerico": Category Level 4 ONU
# "EspecificacionComprador": Buyer product fields
# 'EspecificacionProveedor': Seller product fields, NA for compra agil
# 'Nombre', Descripcion/Obervaciones': Buyer requirement field 
WB_LIST_COLS_SEARCH = [
    "NombreProductoGenerico"
]

# Sampling parameters
SAMPLE = False  # Set to True to take a sample of the data
NSAMPLE = 50   # Number of unique quotes to sample
SEED = 777     # Random seed for reproducibility
#############################