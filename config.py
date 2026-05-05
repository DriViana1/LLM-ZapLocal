import os
import sys
import pyodbc
from pathlib import Path
import chromadb
from datetime import datetime, timedelta
from chromadb import Settings
from langchain_huggingface import HuggingFaceEmbeddings



PATH_FILE=r'C:\Users\adriana.viana\Documents\PDFs'

BACKEND_DIR = Path(__file__).parent
DATA_DIR = Path(os.getenv("DATA_DIR", BACKEND_DIR / "data")).resolve()

UPLOAD_DIR=f"{DATA_DIR}/upload"
Path(UPLOAD_DIR).mkdir(parents=True, exist_ok=True)

SESSION_TIMEOUT=timedelta(minutes=5)

####################################
# BANCO DE DADOS
####################################

# Extrair dados do SQL SERVER
def acessar_banco():
    DRIVER = 'ODBC Driver 17 for SQL Server'
    SERVER = 'CURIAIA1-10-3\BI'
    DATABASE = 'NESA_GRT_DW'
    USERNAME =r'NORTEENERGIA\bi_databases'
    PASSWORD=r'!8c5&@bidata'    

    conect_string = f'DRIVER={DRIVER};SERVER={SERVER};DATABASE={DATABASE};Trusted_Connection=yes;UID={USERNAME};PWD={PASSWORD};'

    conn = pyodbc.connect(conect_string)

    return conn

####################################
# OLLAMA
####################################
OLLAMA_BASE_URL='http://localhost:11434/api'

AIOHTTP_CLIENT_TIMEOUT = ''

if AIOHTTP_CLIENT_TIMEOUT == "":
    AIOHTTP_CLIENT_TIMEOUT = None
else:
    try:
        AIOHTTP_CLIENT_TIMEOUT = int(AIOHTTP_CLIENT_TIMEOUT)
    except Exception:
        AIOHTTP_CLIENT_TIMEOUT = 300

####################################
# CHROMA
####################################

CHROMA_DATA_PATH = f"{DATA_DIR}/vector_db"
CHROMA_TENANT = os.environ.get("CHROMA_TENANT", chromadb.DEFAULT_TENANT)
CHROMA_DATABASE = os.environ.get("CHROMA_DATABASE", chromadb.DEFAULT_DATABASE)
CHROMA_HTTP_HOST = os.environ.get("CHROMA_HTTP_HOST", "")
CHROMA_HTTP_PORT = int(os.environ.get("CHROMA_HTTP_PORT", "8000"))
# Comma-separated list of header=value pairs
CHROMA_HTTP_HEADERS = os.environ.get("CHROMA_HTTP_HEADERS", "")
if CHROMA_HTTP_HEADERS:
    CHROMA_HTTP_HEADERS = dict(
        [pair.split("=") for pair in CHROMA_HTTP_HEADERS.split(",")]
    )
else:
    CHROMA_HTTP_HEADERS = None
CHROMA_HTTP_SSL = os.environ.get("CHROMA_HTTP_SSL", "false").lower() == "true"

if CHROMA_HTTP_HOST != "":
    CHROMA_CLIENT = chromadb.HttpClient(
        host=CHROMA_HTTP_HOST,
        port=CHROMA_HTTP_PORT,
        headers=CHROMA_HTTP_HEADERS,
        ssl=CHROMA_HTTP_SSL,
        tenant=CHROMA_TENANT,
        database=CHROMA_DATABASE,
        settings=Settings(allow_reset=True, anonymized_telemetry=False),
    )
else:
    CHROMA_CLIENT = chromadb.PersistentClient(
        path=CHROMA_DATA_PATH,
        settings=Settings(allow_reset=True, anonymized_telemetry=False),
        tenant=CHROMA_TENANT,
        database=CHROMA_DATABASE,
    )


####################################
# CHROMA
####################################
DEFAULT_RAG_TEMPLATE = """You are a helpful assistant called Darci from Norte Energia and answer the questions from the context always in portuguese. 
                    If the answer is not in context, just say I don't know. 
                    <context>
                        [context]
                    </context>

                    Query: [query]"""


RAG_TOP_K = 5

RAG_RELEVANCE_THRESHOLD = "0.1"

CHUNK_SIZE =  3500

CHUNK_OVERLAP = 350

####################################
# EMBEDDING MODEL
####################################

# EMBEDDING MODEL
EMBEDDING_MODEL = HuggingFaceEmbeddings(model_name="all-MiniLM-L6-v2")
model_name="all-MiniLM-L6-v2"
####################################
# Data Base
####################################
# The pourpose is store the conversation and interactions with the bot

DATABASE_URL = f"sqlite:///{DATA_DIR}/db.db"

if 'postgres://' in DATABASE_URL:
    DATABASE_URL = DATABASE_URL.replace('postgres://', 'postgresql://')
