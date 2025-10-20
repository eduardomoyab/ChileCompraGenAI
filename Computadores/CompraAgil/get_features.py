from langchain_community.document_loaders import PyPDFLoader, TextLoader, UnstructuredFileLoader
from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_google_genai import GoogleGenerativeAIEmbeddings
from langchain_community.vectorstores import FAISS
import tiktoken
from langchain.schema.runnable import RunnableLambda
from langchain.schema import Document


from langchain_core.runnables import RunnablePassthrough
from langchain_core.prompts import PromptTemplate
from langchain_core.output_parsers import StrOutputParser

# llm
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_community.embeddings import HuggingFaceInferenceAPIEmbeddings
from langchain_community.llms import HuggingFaceHub
from langchain_openai import ChatOpenAI
#import logging

#from langchain_ollama import ChatOllama, OllamaLLM


import os
from tqdm import tqdm
import os
import yaml
import pandas as pd
import time
import warnings
import re
import json
import random
warnings.filterwarnings("ignore")

PATH_RAG_ADJ = 'RAG_adjuntos.yaml'
PATH_RAG_DIC = 'RAG_diccionario.yaml'

PATH_API_KEYS = 'api_keys.yaml'
PATH_CONFIG = 'config_llm.yaml'
ATTACHMENTS = True
SAMPLE = False
SAMPLES_POR_PROMPT = 1
N_SAMPLES = 15000
MAX_REQUESTS = 5000
TIME_WINDOW = 3600  #en segundos (1 hora)
OCR = True
AUX = False

class GetFeatures:
    def __init__(self, path_template_adj, path_template_dic, path_api_keys, path_config):
        self.path_template_adj = path_template_adj
        self.path_template_dic = path_template_dic
        self.path_api_keys = path_api_keys
        self.path_config = path_config
        self.switch_dict_features = False

    def load_inputs(self):
        with open(self.path_template_adj, 'r', encoding= 'utf-8-sig') as file:
            self.rag_template_adj = yaml.safe_load(file)
        with open(self.path_template_dic, 'r', encoding= 'utf-8-sig') as file:
            self.rag_template_dic = yaml.safe_load(file)
        with open(self.path_api_keys, 'r', encoding= 'utf-8-sig') as file:
            self.api_keys = yaml.safe_load(file)
        with open(self.path_config, 'r', encoding= 'utf-8-sig') as file:
            self.config = yaml.safe_load(file)
        
    def login_api_keys(self):
        self.load_inputs()
        os.environ['GOOGLE_API_KEY'] = self.api_keys['API_KEY_GOOGLE']
        os.environ['HUGGINGFACEHUB_API_TOKEN'] = self.api_keys['API_KEY_HF']
        os.environ['DEEPSEEK_API_KEY'] = self.api_keys['API_KEY_DEEPSEEK']
        os.environ['OPENAI_API_KEY'] = self.api_keys['API_KEY_OPENAI']

    def format_docs(self,docs):
        return "\n\n".join(doc.page_content for doc in docs)
    
    def select_embedding(self, model):
        if model == 'GOOGLE':
            return GoogleGenerativeAIEmbeddings(model="models/embedding-001")
        elif model == 'HF':
            return HuggingFaceInferenceAPIEmbeddings(api_key = os.environ["HUGGINGFACEHUB_API_TOKEN"], model_name="thenlper/gte-large")
        else:
            return None

    def prepare_vectorstore(self, doc_paths, chunk_size, chunk_overlap):
        splits = []
        
        #Creamos un documento vacio en caso de que no haya documentos
        #Primero lo escribimos
        if doc_paths == []:
            doc_empty = f'doc_empty_{random.randint(0, 1000)}.txt'
            with open(doc_empty, 'w') as f:
                f.write('documento de prueba')
            #Luego lo leemos
            loader = UnstructuredFileLoader(doc_empty)
            docs = loader.load()
            text_splitter = RecursiveCharacterTextSplitter(chunk_size=chunk_size, chunk_overlap=chunk_overlap)
            doc_splits = text_splitter.split_documents(docs)
            splits += doc_splits

            #Ahora eliminamos el archivo doc_empty
            os.remove(doc_empty)


        try:
            for path in doc_paths:
                #print(path)
                try:
                    
                    #definimos type como el tipo de archivo
                    type = path.split('.')[-1]
                    if type == 'pdf':
                        loader = PyPDFLoader(path)
                    elif type == 'txt':
                        loader = UnstructuredFileLoader(path)
                    elif type == 'docx':
                        loader = UnstructuredFileLoader(path)
                    elif type == 'xlsx':
                        loader = UnstructuredFileLoader(path)
                    elif type == 'csv':
                        loader = TextLoader(path, encoding='utf-8-sig')
                        
                    docs = loader.load()

                    text_splitter = RecursiveCharacterTextSplitter(chunk_size=chunk_size, chunk_overlap=chunk_overlap)
                    doc_splits = text_splitter.split_documents(docs)
                   
                    name_file = os.path.basename(path)
                    for chunk in doc_splits:
                        chunk.page_content = f'[Archivo: {name_file}]\n{chunk.page_content}'

                    splits += doc_splits
                    time.sleep(2)
                except Exception as e:
                    print(f'Error al cargar el documento {path}.')
                    print(f'Error: {e}')
                    pass
        except:
            pass
            #print("No hay documentos disponibles")

        # Cargar splits en Vector Store
        embedding_model = self.config['embedding_model']
        embedding = self.select_embedding(embedding_model)
        #print('hola\n')
        #print(embedding)
        vectorstore = FAISS.from_documents(documents=splits, embedding=embedding)

        return vectorstore

    def select_LLM(self, model, version, dic= False):
        if dic:
            temper = self.config['temperature_dic']
        else:
            temper = self.config['temperature_adj']

        if model == 'HF':
            llm = HuggingFaceHub(
                #repo_id="mistralai/Mistral-7B-Instruct-v0.3",
                repo_id = version,
                huggingfacehub_api_token = os.environ["HUGGINGFACEHUB_API_TOKEN"],
                model_kwargs= {
                    "temperature": temper, 
                    "max_tokens": self.config['max_tokens'], 
                }
            )
            
        elif model == 'GOOGLE':
            llm = ChatGoogleGenerativeAI(
                model=version, 
                temperature=temper, 
                max_tokens=self.config['max_tokens'], 
                timeout=self.config['timeout'], 
                max_retries=self.config['max_retries'], 
            )
        
        elif model == 'DEEPSEEK':
            llm = ChatOpenAI(
                model = version,
                api_key= self.api_keys['API_KEY_DEEPSEEK'],
                base_url="https://api.deepseek.com",
                temperature = temper,
                max_tokens = self.config['max_tokens'],
                timeout = self.config['timeout'],
                max_retries = self.config['max_retries'],
            )

        elif model == 'GPT':
            llm = ChatOpenAI(
                model = version,
                temperature = temper,
                max_tokens = self.config['max_tokens'],
                timeout = self.config['timeout'],
                max_retries = self.config['max_retries'],
            )

        else:
            llm = None
            print('Modelo no disponible')
        return llm

    def activate_dict_features(self, state = False):
        self.switch_dict_features = state


    def capture_prompt(self, inputs):

        if self.switch_dict_features:
            context_final = inputs['context'] +  '\n\n' + self.doc_features
        else:
            context_final = inputs['context']
        
        prompt = self.rag_prompt.format(context=context_final, question=inputs["question"])
        self.captured_prompt["prompt"] = prompt  # Guardamos el prompt generado
        return prompt  # Pasamos el prompt para que el pipeline siga funcionando

    def augment_query(self, question):
        # Acá añadís el texto que querís que influya en la búsqueda
        texto_extra = "\n\n Atributos: Procesador, Marca, Nucleos, Hilos, Threads, RAM, Almacenamiento, SSD, Disco Duro, DDR, Memoria Unificada, Pantalla, core, Especificaciones"
        return question + texto_extra


    def create_retrieval(self,doc_paths, vec_diccionarios = None):
        
        llm_model = self.config['llm_model']
        model_version = self.config['model_version']

        if vec_diccionarios is not None:

            chunk_size = self.config['chunk_size_dic']
            chunk_overlap = self.config['chunk_overlap_dic']
            search_kwargs = self.config['search_k_dic']
            rag_template = self.rag_template_dic['rag_template']
            search_type = self.config['search_type_dic']
            vectorstore = vec_diccionarios
            llm = self.select_LLM(llm_model, model_version, dic=True)
        else:

            chunk_size = self.config['chunk_size_adj']
            chunk_overlap = self.config['chunk_overlap_adj']
            search_kwargs = self.config['search_k_adj']
            search_type = self.config['search_type_adj']
            rag_template = self.rag_template_adj['rag_template']
            vectorstore = self.prepare_vectorstore(doc_paths, chunk_size, chunk_overlap)
            llm = self.select_LLM(llm_model, model_version)

        retriever = vectorstore.as_retriever(search_type=search_type, # método de búsqueda
                                            search_kwargs=search_kwargs, # n° documentos a recuperar
                                            )

        #retriever_chain = retriever | self.format_docs # chain

        retriever_chain = (
            RunnableLambda(self.augment_query)  # 🔁 primero modifica la query
            | retriever                    # 🔎 luego busca documentos similares a eso
            | self.format_docs             # 🧹 después los formatea
        )


        rag_prompt = PromptTemplate.from_template(rag_template)
        self.rag_prompt = rag_prompt

        self.captured_prompt = {"prompt": None}

        rag_chain = (
            {
                "context": retriever_chain, # context lo obtendremos del retriever_chain
                "question": RunnablePassthrough(), # question pasará directo hacia el prompt
            }
            | RunnableLambda(self.capture_prompt)  # prompt con las variables question y context
            | llm # llm recibe el prompt y responde
            | StrOutputParser() # recuperamos sólo la respuesta
        )

        return rag_chain, self.captured_prompt

    def table_to_json(self, table):
        #Transformamos un dataframe en un json. La idea es que cada fila se almacene como un diccionario en una lista.
        table_to_process = table.copy()
        for col in self.config['cols_target']:
            table_to_process[f'Predict {col}'] = None

        cols_predict = [f'Predict {col}' for col in self.config['cols_target']]
        cols_to_process = ['ROWNUM'] + self.config['cols_interes'] + cols_predict
        table_to_process = table_to_process[cols_to_process]
        return table_to_process.to_dict(orient='records')

    def calculate_tokens(self, text):
        try:
            text = text['prompt']
        except:
            pass
        encoder = tiktoken.get_encoding("cl100k_base")
        return len(encoder.encode(text))

    def input_llm(self, rag_chain, json_data, input_prompt ,calcular_tokens = False):
        
        #Transformamos el json en un string
        json_str = str(json_data) 
        response = rag_chain.invoke(json_str)
        


        if calcular_tokens:
            input_tokens = self.calculate_tokens(input_prompt)
            #Guardamos el input_prompt en un txt. Si no existe lo creamos. Si existe, añadimos el input_prompt sin borra el anterior
            os.makedirs('input_prompt', exist_ok=True)
            #Vemos la cantidad de archivos en input_prompt txt
            files = os.listdir('input_prompt')
            n_query = len(files) + 1
            with open(f'input_prompt/input_prompt_{n_query}.txt', 'w', encoding="utf-8") as f:
                f.write('--------------------------------------\n')
                f.write(str(input_prompt))
                f.write('--------------------------------------\n')
                #cerramos el archivo
                f.close()
            output_tokens = self.calculate_tokens(response)
            #Lo guardamos en un archivo excel. Primero vemos si existe, sino lo creamos, el que tendra la columna: N_query, tokens_input, tokens_output
            if not os.path.exists('tokens_input_output.xlsx'):
                df = pd.DataFrame(columns=['N_query', 'tokens_input', 'tokens_output'])
                df.to_excel('tokens_input_output.xlsx', index=False)
            #Ahora, vamos viendo desde la segunda fila si hay datos. Si no hay, se asigna 1 a N_query. Si hay, se asigna el valor de la ultima fila + 1
            df = pd.read_excel('tokens_input_output.xlsx')
            if df.empty:
                n_query = 1
            else:
                n_query = df['N_query'].iloc[-1] + 1
            #Guardamos en el archivo excel
            new_row = pd.DataFrame([{'N_query': n_query, 'tokens_input': input_tokens, 'tokens_output': output_tokens}])
            df = pd.concat([df, new_row], ignore_index=True)
            df.to_excel('tokens_input_output.xlsx', index=False)

        return response


    def load_dataset(self, all_cols = False, skip_no_CE = False):
        path_file = self.config['path_file']
        type_file = path_file.split('.')[-1]

        if type_file == 'csv':
            try:
                df = pd.read_csv(path_file, sep=';')
            except:
                df = pd.read_csv(path_file, sep=',')
        elif type_file == 'xlsx':
            df = pd.read_excel(path_file)

        if skip_no_CE:
            df = df[df['CodigoExterno'].notna()]

        if 'Unnamed: 0' in df.columns:
            df = df.rename(columns={'Unnamed: 0': 'ROWNUM'})
        cols = self.config['cols_interes']

        for col in self.config['cols_target']:
            if col not in df.columns:
                df[col] = None
        if all_cols:
            return df
        else:
            
            df= df[cols + self.config['cols_target']]
            return df
        
    def save_data(self, df, save= True):
        #Obtenemos el nombre del archivo de self.config[path_file], pero mantenemos el nombre del archivo desde el ultimo '/' en adelante
        self.name_file = self.config['path_file'].split('/')[-1]
        #Le quitamos la extension al archivo
        self.name_file = self.name_file.split('.')[0]
        self.name_file = 'processed_' + self.name_file
        if not os.path.exists('processed_features'):
            os.makedirs('processed_features')
        #llm_model = self.config['llm_model']
        model_version = self.config['model_version']
        features = self.config['cols_target']
        if len(features) == 1:
            feature = features[0]
            #Reemplazamos los ' ' por '-'
            feature = feature.replace(' ', '-')

        else:
            feature = 'ALL'

        temp_adj = self.config['temperature_adj']
        temp_dic = self.config['temperature_dic']
        chunk_size_adj = self.config['chunk_size_adj']
        chunk_overlap_adj = self.config['chunk_overlap_adj']
        kwargs = self.config['search_k_adj']
        k = kwargs['k']
        name_output = f'processed_features/{self.name_file}_{model_version}_{feature}_SAMPLES{N_SAMPLES}_tempADJ{temp_adj}_tempDIC{temp_dic}_chsADJ{chunk_size_adj}_choADJ{chunk_overlap_adj}_kwargs{k}.csv'

        if save:
            df.to_csv(name_output, index=False, sep=',', encoding='utf-8-sig')
        return name_output
    def convertir_a_texto(self, json_data_filtrado):
        texto = ""
        for i, item in enumerate(json_data_filtrado, 1):
            texto += f"\nProducto {i}:\n"
            for k, v in item.items():
                texto += f"  - {k}: {v}\n"
        return texto.strip()
    def save_dic_features(self, docs_features):
        self.doc_features = docs_features
        #return self.doc_features
        


def wait_until_reset(start_time):
    # Calcular el tiempo transcurrido
    elapsed_time = time.time() - start_time
    remaining_time = TIME_WINDOW - elapsed_time

    if remaining_time > 0:
        for t in tqdm(range(int(remaining_time)), desc="Esperando límite de solicitudes", unit="segundos", leave=False):
            time.sleep(1)

# Función de reemplazo que envuelve los valores con comillas
def add_quotes(match):
    value = match.group(1).strip()
    if value.isnumeric():  # Mantiene los números como están
        return value
    if value.lower() in ["none", "null", "true", "false"]:  # Corrige valores especiales
        return value.lower()
    return f"'{value}'"  # Agrega comillas solo si no son números


def corregir_json(texto_json):
    # Asegurar que todas las claves estén entre comillas dobles
    texto_corregido = re.sub(r'(\b[A-Za-z0-9_]+\b)(\s*):', r'"\1":', texto_json)

    # Asegurar que todos los valores numéricos y null estén entre comillas
    texto_corregido = re.sub(r'(:\s*)(\d+)', r'\1"\2"', texto_corregido)  # Números
    texto_corregido = re.sub(r'(:\s*)(null|None)', r'\1""', texto_corregido, flags=re.IGNORECASE)  # null o None

    # Intentar convertir el JSON corregido en un objeto Python
    try:
        datos = json.loads(texto_corregido)
    except json.JSONDecodeError as e:
        raise ValueError(f"El texto no es un JSON válido después de la corrección: {e}")

    return datos

def eliminar_un_none_si_consecutivos(tupla, targets):
    lista = list(tupla)  # Convertimos la tupla en lista para modificarla

    if len(lista) != (len(targets)+1):
        for i in range(len(lista) - 1):
            if lista[i] is None and lista[i + 1] is None:
                del lista[i]  # Eliminamos el primer None
                break  # Salimos del bucle después de eliminar uno
        return tuple(lista)  # Convertimos de nuevo en tupla
    else:
        return tupla

def main():
    feature_extractor = GetFeatures(PATH_RAG_ADJ, PATH_RAG_DIC, PATH_API_KEYS, PATH_CONFIG)
    feature_extractor.login_api_keys()
    df = feature_extractor.load_dataset(skip_no_CE=True)
    
    #Cambiamos el nombre de Unnamed: 0 a ROWNUM
    if 'Unnamed: 0' in df.columns:
        df = df.rename(columns={'Unnamed: 0': 'ROWNUM'})
    df.columns = df.columns.str.strip()
    if SAMPLE:
        try:
            df = df.sample(N_SAMPLES, random_state=40)
        except:
            pass
    df_original = df.copy()
        #df.to_excel('sample.xlsx', index=False)

    name_output = feature_extractor.save_data(df, save=False)
    print(f'Guardando el archivo en {name_output}')

    #Verificamos que exista el csv con el name_output
    if os.path.exists(name_output):
        df_restored = pd.read_csv(name_output)
        #Transformamos la columna ROWNUMBER a numerica int
        df_restored['ROWNUM'] = df_restored['ROWNUM'].astype(int)
        #Eliminamos de df las filas que df_main contenga. Filtramos usando la columna ROWNUM
        df = df[~df['ROWNUM'].isin(df_restored['ROWNUM'])]
        #Transformamos la columna ROWNUMBER a numerica int
        df['ROWNUM'] = df['ROWNUM'].astype(int)
        #printeamosla fila en que se retomará el proceso. Para eso vemos el primer valor de la columna Unnamed: 0 en df
        print(f'Se retomará el proceso desde la fila {len(df_restored)}')
        
        #Eliminamos los espacios en blanco al final para cada columna de df_restored
        df_restored.columns = df_restored.columns.str.strip()

        df_main = df_restored.copy()#[['ROWNUM', 'Predict Principio Activo', 'Predict Concentracion', 'Predict Forma Farmaceutica']]
        #ELiminamos las columnas Principio Activo, Concentracion y Forma Farmaceutica en caso de existir
        if feature_extractor.config['Testing']:

            for col in feature_extractor.config['cols_target']:
                if col in df_main.columns:
                    df_main = df_main.drop(columns=col)
    if not os.path.exists(name_output):
        df_main = pd.DataFrame()
    
    if ATTACHMENTS == False:
            
        doc_paths = []

        start_time = time.time()
        request_count = 0

        if AUX:
            #Añadimos los documentos en Diccionario_auxiliares/Medicamentos
            diccionario_f = feature_extractor.config['path_diccionario_features']
            diccionario_procesador = feature_extractor.config['path_diccionario_procesador']

            #los añadimos a la lista de documentos
            doc_paths.append(diccionario_f)
            doc_paths.append(diccionario_procesador)


        rag_chain, input_prompt = feature_extractor.create_retrieval(doc_paths)
        request_count += 1

        #Dividimos el dataframe en partes de acuerdo al numero de samples N_SAMPLES

        dfs = [df[i:i + SAMPLES_POR_PROMPT] for i in range(0, df.shape[0], SAMPLES_POR_PROMPT)]

        #df_main = pd.DataFrame()
        for df_sample in tqdm(dfs, desc="Procesando DataFrames"):
            if request_count >= MAX_REQUESTS:
                print('Pausa en curso...', end='\r')
                wait_until_reset(start_time)
                print('Reanudando...', end='\r')
                start_time = time.time()
                request_count = 0

            #Primero transformamos el dataframe en un json
            json_data = feature_extractor.table_to_json(df_sample)
            #Luego, enviamos el json al modelo
            response = feature_extractor.input_llm(rag_chain, json_data, input_prompt, calcular_tokens=False)

            if not response.startswith('['):
                response = response.split('[')[1]


            if ']' in response:
                #Ahora eliminamos todo lo que se encuentre después de ']'
                if not response.endswith(']'):
                    response = response.split(']')[0]
                    #Nos aseguramos que el último elemento sea un ']'
                    #Reemplazamos "```" por ""
                    response = response.replace('```', '')
                    if response[-1] != ']':
                        response = response + ']'
        
            else:
                response = response + ']'


            #Verificamostambien que inicio con '['
            if not response.startswith('['):
                response = '[' + response


            passed= False

            try:
                data = eval(response)
                passed = True
            except:
                while not passed:
                    response = feature_extractor.input_llm(rag_chain, json_data, input_prompt, calcular_tokens=False)
                    if not response.startswith('['):
                        response = response.split('[')[1]
                    if ']' in response:
                        if not response.endswith(']'):
                            response = response.split(']')[0]
                            response = response.replace('```', '')
                            if response[-1] != ']':
                                response = response + ']'
                    else:
                        response = response + ']'
                    if not response.startswith('['):
                        response = '[' + response
                    try:
                        data = eval(response)
                        passed = True
                    except:
                        pass
                
                
            cols_targets = feature_extractor.config['cols_target']
            data = [eliminar_un_none_si_consecutivos(tupla, cols_targets) for tupla in data]

            extra_dict = {rownum: {f'Predict {col}': colval for col, colval in zip(cols_targets, tupla)} for rownum, *tupla in data}
            # extra_dict = {rownum: {f'Predict Principio Activo': colPA, 'Predict Concentracion': colC, 'Predict Forma Farmaceutica': colFF} for rownum, colPA, colC, colFF in data}

            # Agregar los nuevos campos al JSON
            for item in json_data:
                rownum = str(item['ROWNUM'])
                if rownum in extra_dict:
                    item.update(extra_dict[rownum])
                

            df_response = pd.DataFrame(json_data)

            df_main = pd.concat([df_main, df_response], ignore_index=True)

            df['ROWNUM'] = df['ROWNUM'].astype(int)
            df_main['ROWNUM'] = df_main['ROWNUM'].astype(int)	

            # for col in cols_targets:
            #     if col in df.columns:
            #         df[col] = df[col].str.strip()
            #     if col in df_main.columns:
            #         df_main[col] = df_main[col].str.strip()
            # for col in df_original:
            #     print(col)
            df_save = df_original[['ROWNUM'] + cols_targets].merge(df_main, how = 'right', on = 'ROWNUM')
            #df_save = df_original[['ROWNUM','Principio Activo', 'Concentracion', 'Forma Farmaceutica']].merge(df_main, how = 'right', on = 'ROWNUM')


            # df_save['Predict Concentracion'] = df_save['Predict Concentracion'].str.strip()
            # df_save['Concentracion'] = df_save['Concentracion'].str.strip()

            

            name_output = feature_extractor.save_data(df_save)
            
            request_count += 1
        
    
    else:

        #Dividimos el dataframe en partes de acuerdo al numero de samples N_SAMPLES

        #-------------------------------------------------------------------------------------------------------------------------------
        ## MODIFICADO PARA COMPUTADORES
        #Si EspecificacionProveedor no es None o '', entonces dejamos en None EspecificacionComprador para cada fila

        if 'EspecificacionComprador' in df.columns and 'EspecificacionProveedor' in df.columns:
            df.loc[df['EspecificacionProveedor'].notna() & (df['EspecificacionProveedor'] != ''), 'EspecificacionComprador'] = None
        #-------------------------------------------------------------------------------------------------------------------------------
        dfs = [df[i:i + SAMPLES_POR_PROMPT] for i in range(0, df.shape[0], SAMPLES_POR_PROMPT)]


        if AUX:
            docs_dic = []
            #Añadimos los documentos en Diccionario_auxiliares/Medicamentos
            diccionario_f = feature_extractor.config['path_diccionario_features']
            diccionario_procesador = feature_extractor.config['path_diccionario_procesador']

            #los añadimos a la lista de documentos
            #docs_dic.append(diccionario_f)
            #docs_dic.append(diccionario_procesador)

            # Carga el diccionario desde Excel
            df_proc = pd.read_excel(diccionario_procesador)
            name_proc = os.path.basename(diccionario_procesador)

            # Crea un Document por fila
            docs_procesadores = []
            for _, row in df_proc.iterrows():
                content = f"Procesador: {row['Procesador']}\nNucleos: {row['Nucleos']}\nHilos: {row['Hilos']}"
                content = f'[Archivo: {name_proc}]\n{content}'
                doc = Document(page_content=content)
                docs_procesadores.append(doc)
            
            loader_f = UnstructuredFileLoader(diccionario_f)
            docs_features = loader_f.load()

            # Añadir etiqueta del archivo a cada documento
            nombre_archivo = os.path.basename(diccionario_f)
            for doc in docs_features:
                doc.page_content = f"[Archivo: {nombre_archivo}]\n{doc.page_content}"

            docs_features_final = "\n\n".join([doc.page_content for doc in docs_features])
            feature_extractor.save_dic_features(docs_features_final)


            # chunk_size = feature_extractor.config['chunk_size_dic']
            # chunk_overlap = feature_extractor.config['chunk_overlap_dic']
            
            #vector_dic = feature_extractor.prepare_vectorstore(docs_dic, chunk_size, chunk_overlap)

            embedding_model_proc = feature_extractor.config['embedding_model']
            embedding_proc = feature_extractor.select_embedding(embedding_model_proc)
            vector_dic = FAISS.from_documents(documents=docs_procesadores, embedding=embedding_proc)





        #df_main = pd.DataFrame()
        for df_sample in tqdm(dfs, desc="Procesando DataFrames"):


            
            

            #Vemos
            df_documentos = feature_extractor.load_dataset(all_cols=True)[['ROWNUM','CodigoExterno', 'RutSucursal']]
            df_documentos = df_documentos.merge(df_sample, how = 'right', on = 'ROWNUM')
            #de df_documentos, guardamos como tupla los valores de las columnas ROWNUM, CodigoExterno y RutSucursal
            tuplas_docs = [tuple(x) for x in df_documentos[['ROWNUM', 'CodigoExterno', 'RutSucursal']].values]
            #Ahora guardamos los paths de los documentos para cada tupla. Los documentos estan en la carpeta attachments/{feature_extractor.config['path_file'].split('.')[0]}/seller/{CodigoExterno}/{RutSucursal}/ y dentro de esta los documentos estan en las carpetas econ y tech.
            doc_paths = []

            # if AUX:
            #     #Añadimos los documentos en Diccionario_auxiliares/Medicamentos
            #     diccionario_f = feature_extractor.config['path_diccionario_features']
            #     diccionario_procesador = feature_extractor.config['path_diccionario_procesador']

            #     #los añadimos a la lista de documentos
            #     doc_paths.append(diccionario_f)
            #     doc_paths.append(diccionario_procesador)
            for tupla in tuplas_docs:
                name_carpeta = feature_extractor.config["path_file"].split(".")[0]
                name_carpeta = name_carpeta.split('/')[-1]
                if OCR == False:
                    #Obtenemos el path del documento econ
                    path_econ = f'attachments/{name_carpeta}/seller/{tupla[1]}/{tupla[2]}/econ'
                    #Obtenemos el path del documento tech
                    path_tech = f'attachments/{name_carpeta}/seller/{tupla[1]}/{tupla[2]}/tech'
                    #Agregamos los paths a doc_paths
                    try:
                        for file in os.listdir(path_econ):
                            doc_paths.append(path_econ + '/' + file)
                    except:
                        print('Error al cargar el documento econ')
                        pass
                    try:
                        for file in os.listdir(path_tech):
                            doc_paths.append(path_tech + '/' + file)
                    except:
                        print('Error al cargar el documento tech')
                        pass
                else:
                    #Obtenemos el path del documento econ
                    path_files = f'processed_attachments/{name_carpeta}/seller'
                    #Agregamos los paths a doc_paths
                    for file in os.listdir(path_files):
                        #Vemos si el archivo inicia como {CodigoExterno}__{RutSucursal}
                        if file.startswith(f'{tupla[1]}___{tupla[2]}'):
                            doc_paths.append(path_files + '/' + file)
                        else:
                            pass
            
            #Eliminamos los duplicados en doc_paths
            doc_paths = list(set(doc_paths))
            print(f' Documentos cargados: {len(doc_paths)}')

            if len(doc_paths) == 0:
                #Primero eliminamos cualquier nombre de procesador que este incluido en la columna EspecificacionComprador. Por ejemplo, "AMD", "Ryzen", "Intel", "R5", "i5", "i7", "i9", etc.
                if 'EspecificacionComprador' in df_sample.columns and 'EspecificacionProveedor' in df_sample.columns:
                    df_sample['EspecificacionComprador'] = df_sample['EspecificacionComprador'].str.replace(r'\b(AMD|Ryzen|Intel|R5|i5|i7|i9|R3|i3|R9|Core|CORE|core|Ultra|ultra|ULTRA|amd|Amd)\b', '', regex=True)
                    df_sample['EspecificacionComprador'] = df_sample['EspecificacionComprador'].str.strip()
                    
                    df_sample['EspecificacionProveedor'] = df_sample['EspecificacionProveedor'].str.replace(r'\b(AMD|Ryzen|Intel|R5|i5|i7|i9|R3|i3|R9|Core|CORE|core|Ultra|ultra|ULTRA|amd|Amd)\b', '', regex=True)
                    df_sample['EspecificacionProveedor'] = df_sample['EspecificacionProveedor'].str.strip()

            start_time = time.time()
            request_count = 0

            rag_chain, input_prompt = feature_extractor.create_retrieval(doc_paths)
            request_count += 1

            if request_count >= MAX_REQUESTS:
                print('Pausa en curso...', end='\r')
                wait_until_reset(start_time)
                print('Reanudando...', end='\r')
                start_time = time.time()
                request_count = 0

            #Primero transformamos el dataframe en un json
            json_data = feature_extractor.table_to_json(df_sample)
            #Luego, enviamos el json al modelo
            response = feature_extractor.input_llm(rag_chain, json_data, input_prompt, calcular_tokens=True)

            if not response.startswith('['):
                response = response.split('[')[1]


            if ']' in response:
                #Ahora eliminamos todo lo que se encuentre después de ']'
                if not response.endswith(']'):
                    response = response.split(']')[0]
                    #Nos aseguramos que el último elemento sea un ']'
                    #Reemplazamos "```" por ""
                    response = response.replace('```', '')
                    if response[-1] != ']':
                        response = response + ']'
        
            else:
                response = response + ']'


            #Verificamostambien que inicio con '['
            if not response.startswith('['):
                response = '[' + response



            data = eval(response)
            cols_targets = feature_extractor.config['cols_target']
            data = [eliminar_un_none_si_consecutivos(tupla, cols_targets) for tupla in data]

            extra_dict = {rownum: {f'Predict {col}': colval for col, colval in zip(cols_targets, tupla)} for rownum, *tupla in data}
            # extra_dict = {rownum: {f'Predict Principio Activo': colPA, 'Predict Concentracion': colC, 'Predict Forma Farmaceutica': colFF} for rownum, colPA, colC, colFF in data}

            # Agregar los nuevos campos al JSON
            for item in json_data:
                rownum = str(item['ROWNUM'])
                if rownum in extra_dict:
                    item.update(extra_dict[rownum])
                

            # if AUX:
            #     #Añadimos los documentos en Diccionario_auxiliares/Medicamentos
            #     diccionario_f = feature_extractor.config['path_diccionario_features']
            #     diccionario_procesador = feature_extractor.config['path_diccionario_procesador']

            #     #los añadimos a la lista de documentos
            #     doc_paths.append(diccionario_f)
            #     doc_paths.append(diccionario_procesador)

            if AUX:
                #Cambiamos el switch de diccionario a True
                feature_extractor.activate_dict_features(True)
                rag_chain_dic, input_prompt_dic = feature_extractor.create_retrieval(docs_dic ,vec_diccionarios=vector_dic)
                #Transformamos json_data a un string
                json_data_str = feature_extractor.convertir_a_texto(json_data)
                response_dic = feature_extractor.input_llm(rag_chain_dic, json_data_str, input_prompt_dic, calcular_tokens=True)
                response_dic = response_dic.replace('`', '')  
                response_dic = response_dic.replace('json', '') 
                response_dic = response_dic.replace('null', '"null"')  # Reemplazamos "```" por ""
                #Vemos si cada key comienza con Predict, sino lo agregamos
                #print(response_dic)

                if feature_extractor.config['llm_model'] == 'DEEPSEEK':
                    #Seleccionamos el texto desde el "[{" hasta el "}]"
                    start_index = response_dic.find('[{')
                    end_index = response_dic.rfind('}]') + 2
                    response_dic = response_dic[start_index:end_index]
                #print('------------------------------------------------------------------')
                #print(response_dic)
                #print('------------------------------------------------------------------')
                json_data = eval(response_dic)
                #print(json_data)
                #Cambiamos el switch de diccionario a False
                feature_extractor.activate_dict_features(False)

            df_response = pd.DataFrame(json_data)
            

            #Si esta EspecificacionComprador en df_response, entonces lo eliminamos. Lo mismo con EspecificacionProveedor y NombreroductoGenerico
            if 'EspecificacionComprador' in df_response.columns:
                df_response = df_response.drop(columns=['EspecificacionComprador'])
            if 'EspecificacionProveedor' in df_response.columns:
                df_response = df_response.drop(columns=['EspecificacionProveedor'])
            if 'NombreProductoGenerico' in df_response.columns:
                df_response = df_response.drop(columns=['NombreProductoGenerico'])

            #Para cada columna excepto ROWNUM, si la columna no comienza con 'Predict', entonces le agregamos 'Predict ' al inicio del nombre de la columna
            for col in df_response.columns:
                if col != 'ROWNUM' and not col.startswith('Predict '):
                    df_response.rename(columns={col: f'Predict {col}'}, inplace=True)

            df_main = pd.concat([df_main, df_response], ignore_index=True)

            df['ROWNUM'] = df['ROWNUM'].astype(int)
            df_main['ROWNUM'] = df_main['ROWNUM'].astype(int)	

            # for col in cols_targets:
            #     if col in df.columns:
            #         df[col] = df[col].str.strip()
            #     if col in df_main.columns:
            #         df_main[col] = df_main[col].str.strip()
            # for col in df_original:
            #     print(col)
            df_save = df_original[['ROWNUM'] + cols_targets].merge(df_main, how = 'right', on = 'ROWNUM')
            #df_save = df_original[['ROWNUM','Principio Activo', 'Concentracion', 'Forma Farmaceutica']].merge(df_main, how = 'right', on = 'ROWNUM')


            # df_save['Predict Concentracion'] = df_save['Predict Concentracion'].str.strip()
            # df_save['Concentracion'] = df_save['Concentracion'].str.strip()

            

            name_output = feature_extractor.save_data(df_save)
            
            request_count += 1    


if __name__ == '__main__':
    #Medimos el tiempo de ejecución del script
    start_time = time.time()
    main()
    end_time = time.time()
    elapsed_time = end_time - start_time
    #Guardamos un log de la ejecución sin sobreescribir, añadiendo lineas al final del archivo
    with open('log_time.txt', 'a') as f:
        f.write(f'Archivo {PATH_RAG_ADJ} ejecutado con DICCIONARIOS AUX {AUX} Y SAMPLES {SAMPLES_POR_PROMPT}.\n')
        f.write(f'El script se ejecutó en {elapsed_time} segundos\n')
        f.write('--------------------------------------\n')

        