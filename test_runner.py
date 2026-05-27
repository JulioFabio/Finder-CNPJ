import os
import sys
import json
import time
import urllib.request
import urllib.error
import traceback
import csv

# Definições de caminhos
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
ERROR_REPORT_PATH = os.path.join(BASE_DIR, "relatorio_erro.md")
CSV_OUTPUT_PATH = os.path.join(BASE_DIR, "base_construtoras_sudeste.csv")
CONFIG_PATH = os.path.join(BASE_DIR, "config.json")

def api_request(url, method="GET", data=None):
    """Auxiliar para requisições HTTP locais na API do FastAPI"""
    req_data = None
    if data:
        req_data = json.dumps(data).encode("utf-8")
        
    req = urllib.request.Request(url, method=method, data=req_data)
    if data:
        req.add_header("Content-Type", "application/json")
        
    try:
        with urllib.request.urlopen(req, timeout=10) as response:
            return response.status, json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8")
        try:
            body = json.loads(body)
        except:
            pass
        return e.code, body
    except Exception as e:
        return 0, str(e)

def generate_error_report(stage, error_msg, tb_str, config_used=None):
    """Gera um arquivo markdown rico detalhando o erro encontrado durante o teste"""
    report_content = f"""# ⚠️ Relatório de Erro de Execução - Finder CNPJ

O executor de testes automatizados detectou uma falha durante o processo. Este arquivo foi gerado automaticamente para conter o erro e facilitar o diagnóstico.

## 📅 Informações Gerais
- **Data/Hora:** {time.strftime('%Y-%m-%d %H:%M:%S')}
- **Fase da Falha:** `{stage}`
- **Mensagem de Erro:** `{error_msg}`

---

## 🛠️ Configuração Utilizada nos Testes
```json
{json.dumps(config_used, indent=4, ensure_ascii=False) if config_used else "Nenhuma configuração ativa."}
```

---

## 🚨 Rastreamento do Erro (Traceback)
```python
{tb_str}
```

---

## 💡 Sugestões de Diagnóstico
1. **Erro de BigQuery Quota / Permissão:**
   - Crie um novo projeto no Google Cloud (totalmente gratuito) para redefinir as cotas de 1TB.
   - Certifique-se de que a API do BigQuery está ativada no seu console Google Cloud.
2. **Servidor Não Respondendo:**
   - Certifique-se de que o backend FastAPI está rodando em um terminal ativo (`python main.py` na porta 8000).
3. **Erros de Sintaxe SQL:**
   - Verifique se houve mudanças no esquema oficial de tabelas da Receita Federal na Base dos Dados.
"""
    try:
        with open(ERROR_REPORT_PATH, "w", encoding="utf-8") as f:
            f.write(report_content.strip())
        print(f"\n[FALHA] O teste encontrou um erro. Relatório detalhado gerado em: {ERROR_REPORT_PATH}")
    except Exception as e:
        print(f"Erro crítico ao tentar salvar o arquivo de relatório: {e}")

def run_suite():
    print("====================================================")
    print("       FINDER CNPJ - SUITE DE TESTES INTEGRADOS     ")
    print("====================================================\n")
    
    config_teste = None
    
    try:
        # 1. Carrega a configuração ativa existente para o teste
        print("[TESTE 1/6] Verificando Configuração Ativa...")
        if not os.path.exists(CONFIG_PATH):
            raise Exception("O arquivo 'config.json' não foi encontrado. Preencha e salve o Project ID no navegador primeiro.")
            
        with open(CONFIG_PATH, "r", encoding="utf-8") as f:
            config_original = json.load(f)
            
        project_id = config_original.get("project_id", "").strip()
        if not project_id:
            raise Exception("Project ID está vazio no 'config.json'. Salve um ID válido na interface.")
            
        print(f"-> Sucesso: Project ID localizado: '{project_id}'")
        
        # 2. Configura os parâmetros do teste (Limite Rigoroso de 4 empresas por CNAE)
        print("\n[TESTE 2/6] Atualizando Parâmetros de Teste (Limite: 4 empresas)...")
        config_teste = config_original.copy()
        config_teste["limit_per_group"] = 4
        
        status_code, response = api_request("http://127.0.0.1:8000/api/config", method="POST", data=config_teste)
        if status_code != 200:
            raise Exception(f"Falha ao salvar configuração temporária via API local. Código {status_code}: {response}")
        print("-> Sucesso: Limite de 4 empresas salvo temporariamente no servidor.")
        
        # 3. Dispara a Extração Assíncrona
        print("\n[TESTE 3/6] Iniciando Extração Assíncrona via API...")
        status_code, response = api_request("http://127.0.0.1:8000/api/extract", method="POST")
        if status_code != 200:
            raise Exception(f"Falha ao disparar extração via API. Código {status_code}: {response}")
        print("-> Sucesso: Processo de extração ativado.")
        
        # 4. Monitora o progresso da extração (Pooling do Status)
        print("\n[TESTE 4/6] Acompanhando Progresso no BigQuery...")
        max_attempts = 60  # Limite de 5 minutos (60 tentativas * 5 segs)
        attempts = 0
        status_final = "idle"
        
        while attempts < max_attempts:
            time.sleep(5)
            attempts += 1
            status_code, status_data = api_request("http://127.0.0.1:8000/api/status")
            
            if status_code != 200:
                raise Exception(f"Erro ao obter status da extração. Código {status_code}: {status_data}")
                
            prog = status_data.get("progress", 0)
            status_final = status_data.get("status", "idle")
            print(f"   -> Progresso: {prog}% | Status: {status_final.upper()}")
            
            if status_final == "success":
                print("-> Sucesso: Varredura BigQuery completada pelo servidor!")
                break
            elif status_final == "error":
                err_msg = status_data.get("error_message", "Erro desconhecido informado pela API.")
                raise Exception(f"O backend informou uma falha durante a extração do BigQuery: {err_msg}")
        
        if status_final != "success":
            raise Exception("Tempo limite excedido aguardando a finalização da consulta BigQuery.")
            
        # 5. Validação do CSV gerado
        print("\n[TESTE 5/6] Validando Integridade do Arquivo CSV Exportado...")
        if not os.path.exists(CSV_OUTPUT_PATH):
            raise Exception("O arquivo 'base_construtoras_sudeste.csv' não foi gerado pelo backend.")
            
        with open(CSV_OUTPUT_PATH, "r", encoding="utf-8-sig") as f:
            reader = csv.reader(f, delimiter=";")
            rows = list(reader)
            
        if len(rows) <= 1:
            raise Exception("O arquivo CSV exportado está vazio (apenas cabeçalhos ou totalmente em branco).")
            
        headers = rows[0]
        data_rows = rows[1:]
        print(f"   -> Total de linhas encontradas: {len(data_rows)} (excluindo cabeçalho)")
        print(f"   -> Colunas encontradas: {len(headers)} {headers}")
        
        # Validação do Limite Rigoroso de 4 empresas por CNAE
        print("\n[TESTE 6/6] Verificando Limite Rigoroso e Deduplicação...")
        cnpjs_vistos = set()
        erros_validacao = []
        
        for idx, row in enumerate(data_rows, start=1):
            if len(row) < len(headers):
                erros_validacao.append(f"Linha {idx}: quantidade de colunas menor que o cabeçalho.")
                continue
                
            cnpj = row[0]
            razao_social = row[1]
            cnae = row[3]
            uf = row[7]
            
            # Validação do Formato do CNPJ
            if len(cnpj) != 18 or "." not in cnpj or "/" not in cnpj or "-" not in cnpj:
                erros_validacao.append(f"Linha {idx} ({razao_social}): CNPJ '{cnpj}' não está no formato padrão XX.XXX.XXX/XXXX-XX.")
            
            # Validação de Duplicidade (Garante CNPJs únicos)
            if cnpj in cnpjs_vistos:
                erros_validacao.append(f"Linha {idx} ({razao_social}): CNPJ duplicado encontrado: '{cnpj}'.")
            cnpjs_vistos.add(cnpj)
            
            # Validação de Estado
            if uf not in config_teste.get("states", []):
                erros_validacao.append(f"Linha {idx} ({razao_social}): Empresa está no estado '{uf}', que não foi selecionado.")
                
        # Conta a quantidade de itens por grupo/CNAE para verificar se respeitou o limite de 4
        cnae_counts = {}
        for row in data_rows:
            cnae = row[3]
            cnae_counts[cnae] = cnae_counts.get(cnae, 0) + 1
            
        print("   -> Distribuição por CNAEs:")
        for cnae, count in cnae_counts.items():
            print(f"      - CNAE '{cnae}': {count} empresas")
            if count > 4:
                erros_validacao.append(f"CNAE '{cnae}' possui {count} empresas, ultrapassando o limite rigoroso de 4!")
                
        if erros_validacao:
            raise Exception("Falha nas validações de integridade dos dados:\n" + "\n".join(erros_validacao))
            
        print("\n====================================================")
        print(" [SUCESSO] TODOS OS TESTES PASSARAM COM EXCELÊNCIA! ")
        print(" - Deduplicação validada (100% único)")
        print(" - Formato de CNPJ correto")
        print(" - Limite de 4 empresas rigorosamente respeitado")
        print("====================================================")
        
        # Se houver relatório de erro antigo, remove para manter limpo
        if os.path.exists(ERROR_REPORT_PATH):
            os.remove(ERROR_REPORT_PATH)
            
    except Exception as e:
        tb_str = traceback.format_exc()
        print(f"\n[ERRO CRITICO] Erro detectado na suite de testes: {e}")
        generate_error_report(
            stage="Execução dos Testes Integrados", 
            error_msg=str(e), 
            tb_str=tb_str, 
            config_used=config_teste
        )
        sys.exit(1)

if __name__ == "__main__":
    run_suite()
