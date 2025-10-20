# Sistema de Extracción de Características en Compras Públicas con LLM

Este repositorio contiene un sistema de procesamiento y análisis de datos de compras públicas de Chile, utilizando modelos de lenguaje (LLM) y técnicas de Retrieval-Augmented Generation (RAG) para extraer características de productos.

## Estructura del Proyecto

El proyecto está organizado en dos categorías principales:
- **Computadores**: Análisis de licitaciones y compras de equipos computacionales
- **Medicamentos**: Análisis de licitaciones y compras de productos farmacéuticos

Cada categoría contiene dos mecanismos de compra:
- **CompraAgil**: Sistema de compra ágil (cotizaciones)
- **Licitaciones**: Sistema de licitaciones públicas

```
Repo/
├── Computadores/
│   ├── CompraAgil/
│   └── Licitaciones/
└── Medicamentos/
    ├── CompraAgil/
    └── Licitaciones/
```

## Flujo de Procesamiento

El pipeline de procesamiento sigue un flujo secuencial de 5 etapas principales. Todos los mecanismos (CompraAgil y Licitaciones) siguen la misma estructura:

### 1. get_and_filter_data.py
**Objetivo**: Descargar y filtrar datos desde el portal de transparencia de ChileCompra.

**Funcionalidades**:
- Descarga archivos ZIP mensuales desde las URLs de transparencia
- Descomprime y lee archivos CSV
- Filtra datos por categoría de producto (medicamentos o computadores) usando:
  - Listas blancas (palabras clave que deben estar presentes)
  - Listas negras (palabras clave que deben excluirse)
  - Códigos de producto (para CompraAgil) o Rubros (para Licitaciones)
- Guarda los datos filtrados en archivos Excel mensuales

**Salida**: Carpeta `filtered_data/` con archivos Excel por mes (ej: `2023-01.xlsx`)

---

### 2. process_data.py
**Objetivo**: Consolidar datos mensuales y crear muestras para procesamiento.

**Funcionalidades**:
- Combina todos los archivos Excel mensuales en un único DataFrame
- Filtra por estado (OC Emitida para CompraAgil, Adjudicada para Licitaciones)
- Filtra por ofertas ganadoras (ProveedorSeleccionado/Oferta seleccionada)
- Crea identificadores únicos para ofertas (`IdOfertaProveedor` en Licitaciones)
- Genera muestras aleatorias de licitaciones/cotizaciones si se especifica
- Genera nombres de archivo descriptivos con metadatos (fechas, tamaño de muestra, semilla)

**Salida**: Carpeta `processed_data/` con archivo Excel consolidado (ej: `202301_202312_SAMPLE50_SEED777_WINNERS.xlsx`)

---

### 3. get_attachments_CA.py (CompraAgil) / get_attachments.py (Licitaciones)
**Objetivo**: Descargar documentos adjuntos asociados a las ofertas ganadoras.

**Funcionalidades**:
- Automatización de navegación web usando Selenium
- Login automático en portal de Mercado Público con Clave Única
- Obtención de token de autenticación Bearer
- Descarga de adjuntos por cotización/licitación y proveedor mediante API REST
- Organización de archivos por estructura: `{CodigoExterno}/{RutProveedor}/`
- Extracción automática de archivos comprimidos (ZIP/RAR)
- Sistema de reintentos en caso de errores de red
- Registro de progreso (skip de archivos ya descargados)

**Salida**: Carpeta `attachments/{nombre_dataset}/seller/` con subcarpetas organizadas por código y RUT

---

### 4. process_attachments.py
**Objetivo**: Extraer texto de todos los documentos descargados usando OCR y otras técnicas.

**Funcionalidades**:
- Procesamiento de múltiples formatos:
  - PDF (con PyPDF2 y OCR como respaldo)
  - Imágenes (JPG, PNG) usando EasyOCR
  - Documentos Word (DOCX)
  - Hojas de cálculo (XLSX)
  - HTML
- OCR para PDFs con texto escaneado usando ocrmypdf
- Normalización de nombres de archivo
- Sistema de blacklist para filtrar documentos irrelevantes
- Conversión a archivos .txt con metadatos estructurados:
  ```
  Codigo Externo: {codigo}
  Rut Proveedor: {rut}
  Nombre Original: {nombre_archivo}

  Contenido:
  {texto_extraido}
  ```
- Gestión de archivos omitidos (skip_files_attachments.txt)

**Salida**: Carpeta `processed_attachments/{nombre_dataset}/seller/` con archivos .txt

---

### 5. get_features.py
**Objetivo**: Extraer características específicas de productos usando LLM y RAG.

Este es el punto final del pipeline.

**Funcionalidades principales**:

#### Configuración y Setup
- `RAG_adjuntos.yaml`: Template de prompts para adjuntos
- `RAG_diccionario.yaml`: Template de prompts para diccionarios
- `api_keys.yaml`: Claves API para servicios LLM
- `config_llm.yaml`: Configuración de hiperparámetros


#### Sistema RAG (Retrieval-Augmented Generation)
- **Vector Store Creation**:
  - Carga de documentos procesados (PDFs, TXT, DOCX, etc.)
  - Chunking de documentos con RecursiveCharacterTextSplitter
  - Creación de embeddings (Google o HuggingFace)
  - Almacenamiento en FAISS vector database

- **Document Retrieval**:
  - Búsqueda de chunks relevantes por similitud semántica
  - Configuración de número de documentos a recuperar (k)
  - Tipos de búsqueda: similarity (usada en esta tesis, distancia coseno)

#### Procesamiento con LLM
- **Doble fase de extracción** (si AUX=True):
  1. **Fase 1 - Adjuntos**: Extracción de características desde documentos del proveedor
  2. **Fase 2 - Diccionarios**: Enriquecimiento con información de diccionarios auxiliares
     - Diccionario de características generales
     - Diccionario de procesadores (núcleos, hilos, especificaciones)

- **Formato de entrada/salida**:
  - Convierte filas del DataFrame a JSON
  - Envía batch de productos al LLM
  - Recibe respuestas en formato JSON estructurado
  - Parsing y validación de respuestas

#### Features extraídas
Según la categoría:
- **Medicamentos**: Principio Activo, Concentración, Forma Farmacéutica
- **Computadores**: Procesador, RAM, Almacenamiento, Pantalla, etc.


---

## Resumen del Flujo Completo

```
get_and_filter_data.py
    ↓ (filtered_data/*.xlsx)
process_data.py
    ↓ (processed_data/*.xlsx)
get_attachments_CA.py / get_attachments.py
    ↓ (attachments/seller/...)
process_attachments.py
    ↓ (processed_attachments/seller/*.txt)
get_features.py
    ↓ (processed_features/*.csv)
```


## Variables de Entorno Requeridas
```bash
CU_USER=<tu_usuario_clave_unica>
CU_PASSWORD=<tu_password_clave_unica>
```
