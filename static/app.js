// ==========================================
// Finder CNPJ - Lógica Frontend (JS)
// ==========================================

document.addEventListener("DOMContentLoaded", () => {
    // Referências dos Elementos da UI
    const projectIdInput = document.getElementById("project-id");
    const credentialsPathInput = document.getElementById("credentials-path");
    const limitInput = document.getElementById("limit-per-group");
    const ufCheckboxes = document.querySelectorAll('input[name="uf"]');
    const cnaesG41Textarea = document.getElementById("cnaes-grupo41");
    const cnaesG42Textarea = document.getElementById("cnaes-grupo42");
    const cnaesG43Textarea = document.getElementById("cnaes-grupo43");
    
    const btnSaveConfig = document.getElementById("btn-save-config");
    const btnStart = document.getElementById("btn-start");
    const btnDownload = document.getElementById("btn-download");
    const btnClearLogs = document.getElementById("btn-clear-logs");
    
    const statusBadge = document.getElementById("status-badge");
    const statusText = statusBadge.querySelector(".status-text");
    const metricTotalRows = document.getElementById("metric-total-rows");
    const metricCnaeCount = document.getElementById("metric-cnae-count");
    
    const progressBar = document.getElementById("progress-bar");
    const progressText = document.getElementById("progress-text");
    const terminalLogs = document.getElementById("terminal-logs");
    const loadingSpinner = document.getElementById("loading-spinner");
    
    const tableSearch = document.getElementById("table-search");
    const tableBody = document.getElementById("table-body");
    
    let eventSource = null;
    let currentPreviewData = [];

    // Inicialização
    init();

    async function init() {
        // Carrega configurações do backend
        await loadConfig();
        
        // Verifica se há alguma extração rodando ou dados já prontos
        await checkCurrentStatus();
        
        // Listeners de Eventos
        btnSaveConfig.addEventListener("click", saveConfig);
        btnStart.addEventListener("click", startExtraction);
        btnDownload.addEventListener("click", downloadCSV);
        btnClearLogs.addEventListener("click", clearLogs);
        tableSearch.addEventListener("input", filterTable);
    }

    // --- Funções de Comunicação com a API ---

    // Carrega Configurações
    async function loadConfig() {
        try {
            const response = await fetch("/api/config");
            if (!response.ok) throw new Error("Erro ao obter configurações.");
            const config = await response.json();
            
            // Popula os campos da UI
            projectIdInput.value = config.project_id || "";
            credentialsPathInput.value = config.credentials_path || "";
            limitInput.value = config.limit_per_group || 100;
            
            // Popula checkboxes UFs
            const states = config.states || [];
            ufCheckboxes.forEach(cb => {
                cb.checked = states.includes(cb.value);
            });
            
            // Popula CNAEs
            if (config.cnaes) {
                cnaesG41Textarea.value = (config.cnaes.Grupo_41 || []).join(", ");
                cnaesG42Textarea.value = (config.cnaes.Grupo_42 || []).join(", ");
                cnaesG43Textarea.value = (config.cnaes.Grupo_43 || []).join(", ");
            }
            
            updateCnaeMetricCount();
            addLogLine("system-msg", "[SISTEMA] Configurações locais carregadas com sucesso.");
        } catch (error) {
            console.error(error);
            addLogLine("system-msg", "[ERRO] Falha ao carregar configurações do backend.");
        }
    }

    // Salva Configurações
    async function saveConfig() {
        const config = getUIConfig();
        try {
            const response = await fetch("/api/config", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify(config)
            });
            if (!response.ok) throw new Error("Erro ao salvar.");
            
            updateCnaeMetricCount();
            alert("Configurações salvas com sucesso!");
            addLogLine("system-msg", "[SISTEMA] Configurações salvas com sucesso no backend.");
        } catch (error) {
            console.error(error);
            alert("Erro ao salvar as configurações.");
        }
    }

    // Verifica Status do Servidor
    async function checkCurrentStatus() {
        try {
            const response = await fetch("/api/status");
            const status = await response.json();
            
            updateStatusUI(status.status);
            
            if (status.status === "running") {
                // Reconecta ao stream se já estiver rodando
                connectToLogStream();
            } else if (status.status === "success" || status.has_data) {
                // Se já houver extração bem sucedida, busca o preview
                progressBar.style.width = "100%";
                progressText.innerText = "100%";
                metricTotalRows.innerText = (status.total_rows !== undefined && status.total_rows !== null) ? status.total_rows : "0";
                await fetchPreview();
                btnDownload.disabled = false;
                tableSearch.disabled = false;
            }
        } catch (error) {
            console.error(error);
        }
    }

    // Dispara a Extração
    async function startExtraction() {
        // Primeiro, salva as configurações atuais
        const config = getUIConfig();
        if (!config.project_id.trim()) {
            alert("Por favor, informe o Google Project ID antes de iniciar.");
            projectIdInput.focus();
            return;
        }

        btnStart.disabled = true;
        loadingSpinner.style.display = "block";
        clearLogs();
        
        try {
            // Salva
            await fetch("/api/config", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify(config)
            });
            
            // Dispara
            const response = await fetch("/api/extract", { method: "POST" });
            if (!response.ok) {
                const err = await response.json();
                throw new Error(err.detail || "Erro ao iniciar.");
            }
            
            addLogLine("system-msg", "[SISTEMA] Conectando ao BigQuery da Receita Federal...");
            connectToLogStream();
            
        } catch (error) {
            alert("Falha ao iniciar extração: " + error.message);
            btnStart.disabled = false;
            loadingSpinner.style.display = "none";
            updateStatusUI("error");
        }
    }

    // Conecta ao Stream SSE de Logs
    function connectToLogStream() {
        if (eventSource) {
            eventSource.close();
        }
        
        updateStatusUI("running");
        loadingSpinner.style.display = "block";
        btnStart.disabled = true;
        btnDownload.disabled = true;
        tableSearch.disabled = true;
        
        eventSource = new EventSource("/api/logs/stream");
        
        eventSource.onmessage = (event) => {
            const data = JSON.parse(event.data);
            
            if (data.type === "log") {
                // Adiciona log no console
                let logClass = "";
                if (data.message.includes("ERRO") || data.message.includes("CRÍTICO")) {
                    logClass = "log-error";
                } else if (data.message.includes("Sucesso") || data.message.includes("Concluída")) {
                    logClass = "log-success";
                }
                
                addLogLine(logClass, data.message);
                
                // Atualiza progresso
                progressBar.style.width = data.progress + "%";
                progressText.innerText = data.progress + "%";
                
            } else if (data.type === "status") {
                // Fim do stream (Success ou Error)
                updateStatusUI(data.status);
                progressBar.style.width = data.progress + "%";
                progressText.innerText = data.progress + "%";
                loadingSpinner.style.display = "none";
                btnStart.disabled = false;
                
                if (data.status === "success") {
                    metricTotalRows.innerText = data.total_rows;
                    fetchPreview();
                    btnDownload.disabled = false;
                    tableSearch.disabled = false;
                    addLogLine("log-success", `[SISTEMA] Processo concluído com êxito! ${data.total_rows} registros salvos.`);
                } else {
                    addLogLine("log-error", `[ERRO CRÍTICO] Extração falhou: ${data.error_message}`);
                    alert("Ocorreu um erro durante a extração de dados. Verifique os logs no console.");
                }
                
                eventSource.close();
            }
        };
        
        eventSource.onerror = (err) => {
            console.error("Erro no SSE:", err);
            addLogLine("log-error", "[SISTEMA] Conexão com o servidor interrompida. Tentando reconectar...");
            // Se falhar de vez, fecha o stream
            if (eventSource.readyState === EventSource.CLOSED) {
                loadingSpinner.style.display = "none";
                btnStart.disabled = false;
                updateStatusUI("error");
            }
        };
    }

    // Busca Pré-visualização da tabela
    async function fetchPreview() {
        try {
            const response = await fetch("/api/preview");
            currentPreviewData = await response.json();
            renderTable(currentPreviewData);
        } catch (error) {
            console.error("Erro ao carregar prévia:", error);
        }
    }

    // Baixa o CSV Finalizado
    function downloadCSV() {
        window.location.href = "/api/download";
    }

    // --- Utilitários da UI ---

    function getUIConfig() {
        const checkedUfs = Array.from(ufCheckboxes)
            .filter(cb => cb.checked)
            .map(cb => cb.value);
            
        const cleanCnaeList = (text) => {
            return text.split(",")
                .map(c => c.trim())
                .filter(c => c.length > 0);
        };

        return {
            project_id: projectIdInput.value.trim(),
            credentials_path: credentialsPathInput.value.trim(),
            limit_per_group: parseInt(limitInput.value, 10) || 100,
            states: checkedUfs,
            cnaes: {
                Grupo_41: cleanCnaeList(cnaesG41Textarea.value),
                Grupo_42: cleanCnaeList(cnaesG42Textarea.value),
                Grupo_43: cleanCnaeList(cnaesG43Textarea.value)
            }
        };
    }

    function updateCnaeMetricCount() {
        const config = getUIConfig();
        const total = (config.cnaes.Grupo_41.length || 0) + 
                      (config.cnaes.Grupo_42.length || 0) + 
                      (config.cnaes.Grupo_43.length || 0);
        metricCnaeCount.innerText = total;
    }

    function updateStatusUI(status) {
        statusBadge.className = `status-badge status-${status}`;
        let statusLabel = "Ocioso";
        if (status === "running") statusLabel = "Extraindo...";
        if (status === "success") statusLabel = "Concluído";
        if (status === "error") statusLabel = "Falhou";
        statusText.innerText = statusLabel;
    }

    function addLogLine(cssClass, text) {
        const line = document.createElement("div");
        line.className = `log-line ${cssClass}`;
        line.innerText = text;
        terminalLogs.appendChild(line);
        terminalLogs.scrollTop = terminalLogs.scrollHeight;
    }

    function clearLogs() {
        terminalLogs.innerHTML = "";
    }

    function renderTable(data) {
        tableBody.innerHTML = "";
        
        if (!data || data.length === 0) {
            tableBody.innerHTML = `
                <tr class="empty-row">
                    <td colspan="10">Nenhum registro encontrado para visualização.</td>
                </tr>`;
            return;
        }

        data.forEach(row => {
            const tr = document.createElement("tr");
            
            // Trata situação cadastral com badge formatado
            const sitBadg = row.situacao_cadastral === "2" || row.situacao_cadastral === 2
                ? '<span class="badge badge-active">Ativa</span>' 
                : `<span class="badge">${row.situacao_cadastral}</span>`;
                
            tr.innerHTML = `
                <td style="font-weight: 700; color: #fff;">${row.cnpj || ""}</td>
                <td>${row.razao_social || ""}</td>
                <td>${row.nome_fantasia || "-"}</td>
                <td>${row.cnae || ""}</td>
                <td>${row.logradouro || ""}</td>
                <td>${row.bairro || ""}</td>
                <td>${row.cidade || "-"}</td>
                <td style="font-weight: 700;">${row.uf || ""}</td>
                <td>${row.email || "-"}</td>
                <td>${row.telefone || "-"}</td>
            `;
            tableBody.appendChild(tr);
        });
    }

    // Filtra localmente na pré-visualização da tabela
    function filterTable() {
        const query = tableSearch.value.toLowerCase().trim();
        
        if (!query) {
            renderTable(currentPreviewData);
            return;
        }
        
        const filtered = currentPreviewData.filter(row => {
            return (row.cnpj && row.cnpj.toLowerCase().includes(query)) ||
                   (row.razao_social && row.razao_social.toLowerCase().includes(query)) ||
                   (row.nome_fantasia && row.nome_fantasia.toLowerCase().includes(query)) ||
                   (row.cidade && row.cidade.toLowerCase().includes(query)) ||
                   (row.cnae && row.cnae.toLowerCase().includes(query)) ||
                   (row.uf && row.uf.toLowerCase().includes(query));
        });
        
        renderTable(filtered);
    }

    // Filtro do Catálogo Rápido de CNAEs
    const cnaeCatalogSearch = document.getElementById("cnae-catalog-search");
    const cnaeCatalogItems = document.querySelectorAll(".cnae-catalog-item");

    if (cnaeCatalogSearch) {
        cnaeCatalogSearch.addEventListener("input", () => {
            const query = cnaeCatalogSearch.value.toLowerCase().trim();
            cnaeCatalogItems.forEach(item => {
                const searchText = item.getAttribute("data-search").toLowerCase();
                if (searchText.includes(query)) {
                    item.style.display = "flex";
                } else {
                    item.style.display = "none";
                }
            });
        });
    }
});

// Acordeão de CNAEs
window.toggleAccordion = function(id) {
    const item = document.getElementById(id).parentElement;
    item.classList.toggle("active");
};

// Adiciona CNAE selecionado ao respectivo grupo de textarea e atualiza métricas
window.addCnaeToGroup = function(code, groupCode) {
    let textarea;
    if (groupCode === 'G41') textarea = document.getElementById("cnaes-grupo41");
    if (groupCode === 'G42') textarea = document.getElementById("cnaes-grupo42");
    if (groupCode === 'G43') textarea = document.getElementById("cnaes-grupo43");
    
    if (!textarea) return;
    
    let currentValue = textarea.value.trim();
    let codes = currentValue ? currentValue.split(",").map(c => c.trim()) : [];
    
    if (codes.includes(code)) {
        alert(`O CNAE ${code} já está adicionado neste grupo!`);
        return;
    }
    
    codes.push(code);
    textarea.value = codes.join(", ");
    
    // Abre o acordeão correspondente
    const accordionBody = document.getElementById(`acc-${groupCode.toLowerCase()}`);
    if (accordionBody && accordionBody.parentElement) {
        accordionBody.parentElement.classList.add("active");
    }
    
    // Atualiza a métrica de total de CNAEs mapeados na UI
    const totalRowsCount = document.getElementById("metric-cnae-count");
    if (totalRowsCount) {
        const cleanCnaeList = (text) => {
            return text.split(",")
                .map(c => c.trim())
                .filter(c => c.length > 0);
        };
        const g41 = cleanCnaeList(document.getElementById("cnaes-grupo41").value).length;
        const g42 = cleanCnaeList(document.getElementById("cnaes-grupo42").value).length;
        const g43 = cleanCnaeList(document.getElementById("cnaes-grupo43").value).length;
        totalRowsCount.innerText = g41 + g42 + g43;
    }
    
    // Efeito sutil de highlight verde para feedback visual de sucesso
    textarea.style.borderColor = "var(--color-success)";
    textarea.style.boxShadow = "0 0 10px var(--color-success-glow)";
    setTimeout(() => {
        textarea.style.borderColor = "";
        textarea.style.boxShadow = "";
    }, 1000);
};
