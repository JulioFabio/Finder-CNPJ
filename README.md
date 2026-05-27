# 🔍 Finder CNPJ - Premium Data Extractor

> Plataforma visual local ultra-premium de Engenharia de Dados desenvolvida para extração, higienização, deduplicação e filtragem automática de CNPJs diretamente da base bruta da Receita Federal (via Google BigQuery / `basedosdados`).

Desenhado especificamente para as necessidades de prospecção do setor de construção e infraestrutura, o **Finder CNPJ** converte dados brutos complexos em uma planilha de saída limpa, padronizada e 100% pronta para importação direta no Excel e ERPs de mercado.

---

## 🌟 Principais Funcionalidades

1. **Varredura Única Otimizada (Single-Scan SQL)**:
   - Uma arquitetura de banco de dados ultra eficiente baseada em CTEs e funções de janela analíticas (`ROW_NUMBER() OVER (PARTITION BY ...)`).
   - Reduz o consumo de cota do Google Cloud em **66% (3 vezes menos dados escaneados)** executando toda a filtragem e agrupamento de lotes de CNAE em uma única consulta BigQuery.

2. **Deduplicação Estrita à Prova de Falhas**:
   - Algoritmo integrado que garante **100% de exclusividade por CNPJ** no arquivo exportado, limpando automaticamente relações duplicadas geradas por tabelas de junção secundárias.

3. **Catálogo Rápido CNAE Integrado (UX)**:
   - Dicionário interativo acoplado na barra lateral contendo os 11 CNAEs mais importantes do setor de Construção, Infraestrutura e Obras Especializadas.
   - Pesquisa em tempo real com barra de busca instantânea e botões de atalho (`+41`, `+42`, `+43`) para inserção inteligente direto no grupo selecionado.

4. **Painel de Controle Futurista (Glassmorphism)**:
   - Design moderno com efeito de vidro reflexivo, Dark Mode HSL premium, gradientes de neon cyan/indigo e console de logs estilizado que transmite o status da nuvem em tempo real (via Server-Sent Events).

5. **Higienização de Dados ERP-Ready**:
   - Máscara automática de CNPJ (`00.000.000/0001-00`).
   - Criação da coluna `site` e ordenação estrita das colunas de saída.
   - Exportação delimitada por ponto e vírgula (`;`) com codificação `UTF-8-SIG` para compatibilidade total com Excel.

---

## 📂 Estrutura do Projeto

A pasta do projeto está estruturada de forma modular, limpa e padronizada:

```bash
Finder/
├── static/                 # Frontend da Plataforma (UI Premium)
│   ├── index.html          # Marcação semântica e esqueleto HTML5
│   ├── style.css           # Estilo Glassmorphism e Dark Mode
│   └── app.js              # Lógica de interação reativa e Logs SSE
├── main.py                 # Servidor FastAPI e pipelines do BigQuery
├── test_runner.py          # Harness de testes automatizados e robustez
├── verify_setup.py         # Script utilitário de diagnósticos de API
├── requirements.txt        # Gerenciamento de dependências Python
└── .gitignore              # Proteção de credenciais e arquivos locais
```

---

## 🛠️ Instalação e Execução Local

### Pré-requisitos
Certifique-se de ter instalado na sua máquina:
- **Python 3.10+**
- Um projeto ativo no **Google Cloud Console** (gratuito) para cotas do BigQuery.

### Passo 1: Clone o Repositório e Navegue até a Pasta
```bash
git clone https://github.com/SEU_USUARIO/Finder-CNPJ.git
cd Finder-CNPJ
```

### Passo 2: Instale as Dependências locais
Instale os pacotes no escopo de usuário (ótimo para contornar problemas de permissões administrativas no Windows):
```bash
pip install --user -r requirements.txt
```

### Passo 3: Inicie o Servidor Local
```bash
python main.py
```

### Passo 4: Acesse a Plataforma
Abra o seu navegador padrão e acesse o painel visual:
👉 **[http://localhost:8000](http://localhost:8000)**

---

## 🦾 Harness de Testes Integrados

Para verificar a integridade da sua conexão com a nuvem, formato de dados e deduplicação sem gastar sua cota de dados, você pode rodar o executor de testes com limite estrito de 4 empresas por CNAE:

```bash
python test_runner.py
```
*Se ocorrer qualquer falha durante a execução, o testador gerará automaticamente um arquivo de relatório detalhado (`relatorio_erro.md`) facilitando o diagnóstico.*

---

## 🤝 Autor e Direitos de Criação

Plataforma desenhada e estruturada com carinho.

**Powered by Clovis Guimarães** 👑🚀
