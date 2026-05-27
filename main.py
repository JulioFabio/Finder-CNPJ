import os
import sys
import json
import asyncio
import threading
import logging
import traceback
import pandas as pd
from typing import Dict, List, Optional
from fastapi import FastAPI, Request, BackgroundTasks, HTTPException
from fastapi.staticfiles import StaticFiles
from fastapi.responses import StreamingResponse, JSONResponse, FileResponse
from fastapi.middleware.cors import CORSMiddleware

# Configuração do Logger
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("FinderCNPJ")

# Criação do App FastAPI
app = FastAPI(title="Finder CNPJ", description="Extrator e Higienizador de CNPJ da Receita Federal")

# Permite CORS para facilitar desenvolvimento local
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Caminho dos Arquivos
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
STATIC_DIR = os.path.join(BASE_DIR, "static")
CONFIG_PATH = os.path.join(BASE_DIR, "config.json")
OUTPUT_CSV_PATH = os.path.join(BASE_DIR, "base_construtoras_sudeste.csv")

# Estado Global de Extração
extraction_state = {
    "status": "idle",  # idle, running, success, error
    "progress": 0,
    "logs": [],
    "data_preview": [],
    "total_rows": 0,
    "error_message": None
}

# Configurações Padrão
DEFAULT_CONFIG = {
    "project_id": "",
    "credentials_path": "",
    "limit_per_group": 100,
    "states": ["SP", "RJ", "MG", "ES"],
    "cnaes": {
        "Grupo_41": ["4120400"],
        "Grupo_42": ["4211101", "4213800", "4299599"],
        "Grupo_43": ["4313400", "4321500", "4330404", "4399199"]
    }
}

# Carrega configurações
def load_config() -> dict:
    if os.path.exists(CONFIG_PATH):
        try:
            with open(CONFIG_PATH, "r", encoding="utf-8") as f:
                return {**DEFAULT_CONFIG, **json.load(f)}
        except Exception as e:
            logger.error(f"Erro ao carregar config.json: {e}")
    return DEFAULT_CONFIG.copy()

# Salva configurações
def save_config(config: dict):
    try:
        with open(CONFIG_PATH, "w", encoding="utf-8") as f:
            json.dump(config, f, indent=4, ensure_ascii=False)
    except Exception as e:
        logger.error(f"Erro ao salvar config.json: {e}")

# Interceptador de logs para a interface
class SSELogHandler(logging.Handler):
    def emit(self, record):
        try:
            log_entry = self.format(record)
            extraction_state["logs"].append(log_entry)
        except Exception:
            self.handleError(record)

# Adiciona o handler customizado
custom_handler = SSELogHandler()
custom_handler.setFormatter(logging.Formatter("[%(asctime)s] %(levelname)s: %(message)s", "%H:%M:%S"))
logger.addHandler(custom_handler)

# Função auxiliar de logs na aplicação
def log_app(msg: str):
    import datetime
    timestamp = datetime.datetime.now().strftime("%H:%M:%S")
    log_line = f"[{timestamp}] {msg}"
    extraction_state["logs"].append(log_line)
    logger.info(msg)

# Thread de Execução da Consulta BigQuery
def run_extraction_thread(config: dict):
    global extraction_state
    
    # Define a credencial caso o usuário tenha fornecido um arquivo JSON
    if config.get("credentials_path") and os.path.exists(config["credentials_path"]):
        os.environ["GOOGLE_APPLICATION_CREDENTIALS"] = config["credentials_path"]
        log_app(f"Credenciais do GCP carregadas de: {config['credentials_path']}")
    else:
        # Limpa variável caso esteja vazia
        if "GOOGLE_APPLICATION_CREDENTIALS" in os.environ and not config.get("credentials_path"):
            del os.environ["GOOGLE_APPLICATION_CREDENTIALS"]

    project_id = config.get("project_id", "").strip()
    if not project_id:
        extraction_state["status"] = "error"
        extraction_state["error_message"] = "Project ID do Google Cloud não foi configurado."
        log_app("ERRO: Google Cloud Project ID é obrigatório!")
        return

    import basedosdados as bd

    log_app("Conectando-se ao Google BigQuery...")
    extraction_state["progress"] = 5
    
    cnaes_dict = config.get("cnaes", {})
    limit = config.get("limit_per_group", 100)
    states_list = ", ".join([f"'{uf}'" for uf in config.get("states", ["SP", "RJ", "MG", "ES"])])
    
    try:
        # Coleta todos os CNAEs em uma lista única
        todos_cnaes = []
        cases = []
        for nome_grupo, cnaes in cnaes_dict.items():
            if not cnaes:
                continue
            todos_cnaes.extend(cnaes)
            cnaes_sql = ", ".join([f"'{c}'" for c in cnaes])
            cases.append(f"WHEN cnae IN ({cnaes_sql}) THEN '{nome_grupo}'")
            
        if not todos_cnaes:
            raise Exception("Nenhum CNAE foi configurado.")
            
        lista_todos_cnaes_sql = "(" + ", ".join([f"'{c}'" for c in todos_cnaes]) + ")"
        case_statement = " ".join(cases)
        
        log_app("Construindo consulta de varredura única otimizada...")
        extraction_state["progress"] = 15
        
        # Query ultra otimizada que faz o filtro e a divisão por lote em uma ÚNICA varredura de tabela!
        query = f"""
            WITH joined_query AS (
                SELECT 
                    e.cnpj,
                    emp.razao_social,
                    e.nome_fantasia,
                    e.cnae_fiscal_principal AS cnae,
                    e.logradouro,
                    e.bairro,
                    m.nome AS cidade,
                    e.sigla_uf AS uf,
                    e.cep,
                    e.situacao_cadastral,
                    e.email,
                    CONCAT(e.ddd_1, e.telefone_1) AS telefone,
                    ROW_NUMBER() OVER (
                        PARTITION BY e.cnpj
                        ORDER BY e.cnpj
                    ) as rn_dup
                FROM `basedosdados.br_me_cnpj.estabelecimentos` AS e
                INNER JOIN `basedosdados.br_me_cnpj.empresas` AS emp
                    ON e.cnpj_basico = emp.cnpj_basico
                LEFT JOIN `basedosdados.br_bd_diretorios_brasil.municipio` AS m
                    ON e.id_municipio = m.id_municipio
                WHERE 
                    e.cnae_fiscal_principal IN {lista_todos_cnaes_sql}
                    AND e.situacao_cadastral = '2' -- '2' ativa
                    AND e.sigla_uf IN ({states_list})
            ),
            deduplicated_query AS (
                SELECT * EXCEPT(rn_dup)
                FROM joined_query
                WHERE rn_dup = 1
            ),
            query_base AS (
                SELECT 
                    *,
                    ROW_NUMBER() OVER (
                        PARTITION BY CASE 
                            {case_statement}
                            ELSE 'Outro'
                        END
                        ORDER BY cnpj
                    ) as rn
                FROM deduplicated_query
            )
            SELECT * EXCEPT(rn)
            FROM query_base
            WHERE rn <= {limit}
        """
        
        log_app("Disparando consulta SQL única no BigQuery...")
        extraction_state["progress"] = 30
        
        # Executa a query
        df_final = bd.read_sql(query, billing_project_id=project_id)
        extraction_state["progress"] = 80
        
        log_app(f"Sucesso! Encontradas {len(df_final)} empresas no total.")
        log_app("Higienizando e padronizando os dados...")
        
        if df_final.empty:
            raise Exception("Nenhum dado foi retornado do BigQuery. Verifique se o seu Project ID está correto e se há empresas ativas nos filtros de estado.")
        
        # Limpeza e Padronização
        log_app("Aplicando formatação nos campos de CNPJ...")
        df_final['cnpj'] = df_final['cnpj'].apply(
            lambda x: f"{x[:2]}.{x[2:5]}.{x[5:8]}/{x[8:12]}-{x[12:]}" if pd.notnull(x) and len(str(x)) == 14 else x
        )
        
        # Garante a coluna Site vazia por padrão
        df_final['site'] = ""
        
        # Organiza as colunas na ordem solicitada pelo Odoo
        ordem_colunas = [
            'cnpj', 'razao_social', 'nome_fantasia', 'cnae', 'logradouro', 
            'bairro', 'cidade', 'uf', 'cep', 'situacao_cadastral', 
            'site', 'email', 'telefone'
        ]
        
        # Filtra e reordena as colunas
        df_final = df_final.reindex(columns=ordem_colunas)
        
        # Salva o arquivo CSV final no disco
        log_app("Salvando arquivo base_construtoras_sudeste.csv...")
        df_final.to_csv(OUTPUT_CSV_PATH, index=False, sep=";", encoding="utf-8-sig")
        
        # Salva pré-visualização (máx 100 linhas para o frontend ficar super veloz)
        preview_data = df_final.head(100).fillna("").to_dict(orient="records")
        
        extraction_state["data_preview"] = preview_data
        extraction_state["total_rows"] = len(df_final)
        extraction_state["progress"] = 100
        extraction_state["status"] = "success"
        
        log_app(f"Extração Concluída com Sucesso! {len(df_final)} registros salvos.")
        
    except Exception as e:
        error_trace = traceback.format_exc()
        logger.error(f"Erro na extração: {error_trace}")
        extraction_state["status"] = "error"
        extraction_state["error_message"] = str(e)
        log_app(f"ERRO CRÍTICO na extração: {e}")

# Rotas da API

@app.get("/api/config")
def get_config():
    return load_config()

@app.post("/api/config")
def update_config(config: dict):
    save_config(config)
    return {"message": "Configurações atualizadas!"}

@app.get("/api/status")
def get_status():
    return {
        "status": extraction_state["status"],
        "progress": extraction_state["progress"],
        "total_rows": extraction_state["total_rows"],
        "error_message": extraction_state["error_message"],
        "has_data": os.path.exists(OUTPUT_CSV_PATH)
    }

@app.get("/api/preview")
def get_preview():
    return extraction_state["data_preview"]

@app.post("/api/extract")
def start_extraction(background_tasks: BackgroundTasks):
    global extraction_state
    
    if extraction_state["status"] == "running":
        raise HTTPException(status_code=400, detail="Uma extração já está em andamento.")
        
    # Reinicia o estado global
    extraction_state = {
        "status": "running",
        "progress": 0,
        "logs": [],
        "data_preview": [],
        "total_rows": 0,
        "error_message": None
    }
    
    config = load_config()
    log_app("Iniciando processo de extração assíncrono...")
    
    # Roda a extração em uma thread em segundo plano
    threading.Thread(target=run_extraction_thread, args=(config,), daemon=True).start()
    
    return {"message": "Extração iniciada."}

@app.get("/api/logs/stream")
async def logs_stream(request: Request):
    """
    Server-Sent Events (SSE) endpoint para transmitir os logs e status da extração
    em tempo real para a interface web.
    """
    async def event_generator():
        last_idx = 0
        while True:
            if await request.is_disconnected():
                break
                
            current_logs = list(extraction_state["logs"])
            if last_idx < len(current_logs):
                for i in range(last_idx, len(current_logs)):
                    data = {
                        "type": "log",
                        "message": current_logs[i],
                        "progress": extraction_state["progress"],
                        "status": extraction_state["status"]
                    }
                    yield f"data: {json.dumps(data)}\n\n"
                last_idx = len(current_logs)
                
            # Se terminou ou deu erro, avisa e encerra o stream
            if extraction_state["status"] in ["success", "error"] and last_idx >= len(current_logs):
                data = {
                    "type": "status",
                    "status": extraction_state["status"],
                    "progress": extraction_state["progress"],
                    "error_message": extraction_state["error_message"],
                    "total_rows": extraction_state["total_rows"]
                }
                yield f"data: {json.dumps(data)}\n\n"
                break
                
            await asyncio.sleep(0.3)
            
    return StreamingResponse(event_generator(), media_type="text/event-stream")

@app.get("/api/download")
def download_csv():
    if not os.path.exists(OUTPUT_CSV_PATH):
        raise HTTPException(status_code=404, detail="Arquivo CSV não encontrado. Faça uma extração primeiro.")
    return FileResponse(
        OUTPUT_CSV_PATH, 
        media_type="text/csv", 
        filename="base_construtoras_sudeste.csv"
    )

# Rota para carregar o index.html padrão caso o frontend seja acessado
@app.get("/")
def read_root():
    return FileResponse(os.path.join(STATIC_DIR, "index.html"))

# Monta arquivos estáticos
if not os.path.exists(STATIC_DIR):
    os.makedirs(STATIC_DIR)

app.mount("/", StaticFiles(directory=STATIC_DIR, html=True), name="static")

if __name__ == "__main__":
    import uvicorn
    # Inicia o servidor Uvicorn localmente na porta 8000
    uvicorn.run(app, host="127.0.0.1", port=8000)
