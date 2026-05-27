import sys
import os
import urllib.request
import json

def test_api():
    print("--- TESTANDO API LOCAL DO FASTAPI ---")
    try:
        # Testa o status
        req = urllib.request.urlopen("http://127.0.0.1:8000/api/status", timeout=5)
        status = json.loads(req.read().decode('utf-8'))
        print(f"Status da API: {status['status']}")
        print(f"Progresso: {status['progress']}%")
        print(f"Linhas extraídas anteriormente: {status['total_rows']}")
        if status['error_message']:
            print(f"Última mensagem de erro da API: {status['error_message']}")
        
        # Testa a configuração salva
        req_config = urllib.request.urlopen("http://127.0.0.1:8000/api/config", timeout=5)
        config = json.loads(req_config.read().decode('utf-8'))
        print(f"Configuração ativa do Project ID: '{config.get('project_id')}'")
        print(f"Limite configurado: {config.get('limit_per_group')}")
        print(f"UFs ativas: {config.get('states')}")
        return config.get('project_id')
    except Exception as e:
        print(f"ERRO ao conectar à API local na porta 8000: {e}")
        print("Certifique-se de que o python main.py está rodando no terminal.")
        return None

def test_bigquery(project_id):
    print("\n--- TESTANDO CONEXÃO DO BIGQUERY (BASEDOSDADOS) ---")
    if not project_id:
        print("Project ID não disponível para testar. Por favor salve as configurações na interface primeiro.")
        return
        
    print(f"Tentando executar uma consulta de teste no BigQuery usando o Project ID '{project_id}'...")
    print("Atenção: Se for a primeira execução, o Google pode tentar abrir o navegador para autenticar.")
    
    try:
        import basedosdados as bd
        # Executa uma query extremamente rápida e barata apenas para validar a conexão e cobrança
        query = "SELECT 1 AS teste"
        df = bd.read_sql(query, billing_project_id=project_id)
        print("CONEXÃO COM BIGQUERY BEM-SUCEDIDA!")
        print("Resultado do teste:")
        print(df)
    except Exception as e:
        print("ERRO na conexão com BigQuery:")
        print(e)
        print("\nDica de Solução:")
        print("1. Certifique-se de que o Google Cloud Project ID existe e está ativo.")
        print("2. Verifique se a API do BigQuery está habilitada no console do Google Cloud.")
        print("3. Se o terminal não tiver interface, você pode precisar definir a variável GOOGLE_APPLICATION_CREDENTIALS")
        print("   apontando para um arquivo JSON de Conta de Serviço na barra lateral.")

if __name__ == "__main__":
    project_id = test_api()
    # Se a API estiver rodando, usamos o project_id configurado por ela, senão tenta do config.json
    if not project_id:
        if os.path.exists("config.json"):
            try:
                with open("config.json", "r") as f:
                    config = json.load(f)
                    project_id = config.get("project_id")
            except:
                pass
    
    # Se ainda assim não encontrar, usa o do print
    if not project_id:
        project_id = "finder-497616"
        
    test_bigquery(project_id)
