// UD-H1 Vision Dashboard - Client Logic
// Tech Stack: Vanilla JS with WebSockets

(function() {
    // Referências do DOM
    const rgbCanvas = document.getElementById("rgb-canvas");
    const depthCanvas = document.getElementById("depth-canvas");
    const edgeCanvas = document.getElementById("edge-canvas");
    const motionCanvas = document.getElementById("motion-canvas");
    const noSignalRgb = document.getElementById("no-signal-rgb");
    const noSignalDepth = document.getElementById("no-signal-depth");
    const noSignalEdge = document.getElementById("no-signal-edge");
    const noSignalMotion = document.getElementById("no-signal-motion");
    
    const fpsValue = document.getElementById("fps-value");
    const telemetryCount = document.getElementById("telemetry-count");
    const tableBody = document.getElementById("detection-table-body");
    
    // Canvas do Radar
    const radarCanvas = document.getElementById("radar-canvas");
    const radarCtx = radarCanvas.getContext("2d");
    
    // Pills de Status
    const statusCameraPill = document.getElementById("status-camera-pill");
    const statusCameraText = document.getElementById("status-camera-text");
    const statusWsPill = document.getElementById("status-ws-pill");
    const statusWsText = document.getElementById("status-ws-text");
    
    // Controles
    const sourceSelect = document.getElementById("input-source-select");
    const yoloToggle = document.getElementById("yolo-toggle-checkbox");
    const faceRecToggle = document.getElementById("face-rec-toggle-checkbox");
    const thresholdRange = document.getElementById("threshold-range");
    const thresholdDisplay = document.getElementById("threshold-val-display");
    
    // Toggles de visualização de feeds
    const toggleDepthView = document.getElementById("toggle-depth-view");
    const toggleEdgeView = document.getElementById("toggle-edge-view");
    const toggleMotionView = document.getElementById("toggle-motion-view");
    
    const panelDepth = document.getElementById("panel-depth");
    const panelEdge = document.getElementById("panel-edge");
    const panelMotion = document.getElementById("panel-motion");
    const streamsContainer = document.querySelector(".streams-container");
    

    let socket = null;
    let reconnectInterval = 2000;
    let trailHistory = [];
    const MAX_TRAILS = 8;

    // Estado de cada painel (true = ativo, false = desativado)
    const panelState = { rgb: true, depth: true, edge: true, motion: true };

    // Configura os botões de toggle de cada painel
    document.querySelectorAll(".panel-toggle-btn").forEach(btn => {
        btn.addEventListener("click", () => {
            const panel = btn.dataset.panel;
            panelState[panel] = !panelState[panel];
            const box = document.getElementById(`panel-${panel}`);

            if (panelState[panel]) {
                // Reativar
                box.classList.remove("disabled");
                btn.classList.add("active");
                btn.title = "Desligar painel";
            } else {
                // Desativar
                box.classList.add("disabled");
                btn.classList.remove("active");
                btn.title = "Ligar painel";
            }
        });
    });

    // Desenhar a grade inicial do Radar
    drawRadarGrid();

    // --- CONEXÃO WEBSOCKET ---
    function connectWebSocket() {
        // Constrói a URL do WebSocket com base no host atual do navegador
        const protocol = window.location.protocol === "https:" ? "wss:" : "ws:";
        const wsUrl = `${protocol}//${window.location.host}/ws/stream`;
        
        console.log(`[WS] Conectando ao servidor em: ${wsUrl}`);
        socket = new WebSocket(wsUrl);

        socket.onopen = function() {
            console.log("[WS] Conexão estabelecida com sucesso!");
            updateWsStatus(true, "Conectado");
            
            // Envia o estado inicial dos controles para sincronizar o backend
            sendSettings();
        };

        socket.onmessage = function(event) {
            try {
                const data = JSON.parse(event.data);
                processStreamPayload(data);
            } catch (err) {
                console.error("[WS] Erro ao processar payload JSON:", err);
            }
        };

        socket.onclose = function() {
            console.log("[WS] Conexão encerrada pelo servidor. Tentando reconectar...");
            updateWsStatus(false, "Desconectado");
            resetFeeds();
            setTimeout(connectWebSocket, reconnectInterval);
        };

        socket.onerror = function(err) {
            console.error("[WS] Erro de rede na conexão:", err);
            socket.close();
        };
    }

    // --- CONTROLE DE STATUS NA UI ---
    function updateWsStatus(connected, text) {
        statusWsPill.className = `status-pill ${connected ? 'status-active' : 'status-inactive'}`;
        statusWsText.textContent = text;
    }

    function updateCameraStatus(isRealSense) {
        if (isRealSense) {
            statusCameraPill.className = "status-pill status-active";
            statusCameraText.textContent = "Intel RealSense D457 Ativa";
        } else {
            statusCameraPill.className = "status-pill status-simulated";
            statusCameraText.textContent = "Modo Simulação";
        }
    }

    function resetFeeds() {
        // Limpar imagens e re-exibir placeholders de sinal
        rgbCanvas.src = "";
        depthCanvas.src = "";
        edgeCanvas.src = "";
        motionCanvas.src = "";
        noSignalRgb.style.display = "block";
        noSignalDepth.style.display = "block";
        noSignalEdge.style.display = "block";
        noSignalMotion.style.display = "block";
        fpsValue.textContent = "0.0 FPS";
        telemetryCount.textContent = "0 Detectados";
        tableBody.innerHTML = `<tr><td colspan="3" class="table-empty">Sem conexão com o servidor</td></tr>`;
        
        statusCameraPill.className = "status-pill status-inactive";
        statusCameraText.textContent = "Buscando Câmera...";
        trailHistory = [];
        drawRadarGrid();
    }

    // --- PROCESSAMENTO DO PAYLOAD RECEBIDO ---
    function processStreamPayload(data) {
        // 1. Atualiza FPS
        fpsValue.textContent = `${data.fps.toFixed(1)} FPS`;
        
        // 2. Atualiza status da câmera (RealSense física vs Simulada)
        updateCameraStatus(data.is_realsense);
        
        // 3. Renderiza frames de vídeo (apenas se o painel estiver ativo)
        if (panelState.rgb && data.color_frame) {
            rgbCanvas.src = data.color_frame;
            noSignalRgb.style.display = "none";
        }
        if (panelState.depth && data.depth_frame) {
            depthCanvas.src = data.depth_frame;
            noSignalDepth.style.display = "none";
        }
        if (panelState.edge && data.edge_frame) {
            edgeCanvas.src = data.edge_frame;
            noSignalEdge.style.display = "none";
        }
        if (panelState.motion && data.motion_frame) {
            motionCanvas.src = data.motion_frame;
            noSignalMotion.style.display = "none";
        }
        
        // 4. Renderiza tabela e plota os pontos 3D no Canvas do Radar
        renderTelemetryTable(data.detections);
        drawRadarDetections(data.detections);
    }

    function renderTelemetryTable(detections) {
        const count = detections.length;
        telemetryCount.textContent = `${count} ${count === 1 ? 'Detectado' : 'Detectados'}`;
        
        if (count === 0) {
            tableBody.innerHTML = `<tr><td colspan="3" class="table-empty">Nenhum objeto detectado no momento</td></tr>`;
            return;
        }

        let html = "";
        detections.forEach(det => {
            const className = det.class;
            const colorName = det.color;
            const x = det.x_spatial.toFixed(2);
            const y = det.y_spatial.toFixed(2);
            const z = det.z_spatial.toFixed(2);
            const bearing = det.bearing.toFixed(1);
            
            // Tratamento de classes de cores para mapear CSS
            const cssColorClass = `badge-${colorName.toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "")}`;
            
            html += `
                <tr>
                    <td><span class="obj-badge">${className}</span></td>
                    <td><span class="color-indicator-badge ${cssColorClass}">${colorName}</span></td>
                    <td><span class="dist-badge">[${x}, ${y}, ${z}]m (${bearing}°)</span></td>
                </tr>
            `;
        });
        
        tableBody.innerHTML = html;
    }

    // --- LÓGICA DE RENDERIZAÇÃO DO RADAR ESPACIAL ---
    function drawRadarGrid() {
        const w = radarCanvas.width;
        const h = radarCanvas.height;
        const cx = w / 2;
        const cy = h - 25; // O robô fica na parte inferior central do canvas
        
        // Limpar fundo
        radarCtx.fillStyle = "#050608";
        radarCtx.fillRect(0, 0, w, h);
        
        // Desenhar grades semicirculares (alcance de 1 a 5 metros)
        const pixelsPerMeter = (h - 45) / 5.0; // max 5 metros na tela
        
        radarCtx.strokeStyle = "rgba(0, 229, 255, 0.15)";
        radarCtx.lineWidth = 1;
        
        for (let m = 1; m <= 5; m++) {
            const r = m * pixelsPerMeter;
            radarCtx.beginPath();
            radarCtx.arc(cx, cy, r, Math.PI, 2 * Math.PI);
            radarCtx.stroke();
            
            // Texto de distância
            radarCtx.fillStyle = "rgba(0, 229, 255, 0.4)";
            radarCtx.font = "9px Inter, sans-serif";
            radarCtx.fillText(`${m}m`, cx + r - 15, cy - 4);
        }
        
        // Linhas radiais de ângulo (-60°, -30°, 0°, 30°, 60°)
        const angles = [-60, -30, 0, 30, 60];
        angles.forEach(ang => {
            const rad = (ang - 90) * Math.PI / 180;
            const x = cx + Math.cos(rad) * (pixelsPerMeter * 5);
            const y = cy + Math.sin(rad) * (pixelsPerMeter * 5);
            
            radarCtx.beginPath();
            radarCtx.moveTo(cx, cy);
            radarCtx.lineTo(x, y);
            radarCtx.stroke();
            
            // Texto de ângulos
            radarCtx.fillStyle = "rgba(0, 229, 255, 0.3)";
            radarCtx.font = "8px Inter, sans-serif";
            radarCtx.fillText(`${ang}°`, x - 10, y < cy ? y - 5 : y + 10);
        });
        
        // Marcador central do Robô
        radarCtx.fillStyle = "#8a2be2"; // Roxo do design
        radarCtx.beginPath();
        radarCtx.arc(cx, cy, 6, 0, 2 * Math.PI);
        radarCtx.fill();
        radarCtx.strokeStyle = "#00e5ff"; // Borda ciano
        radarCtx.lineWidth = 1.5;
        radarCtx.stroke();
        
        // Rótulo ROBÔ
        radarCtx.fillStyle = "#fff";
        radarCtx.font = "bold 9px Outfit, sans-serif";
        radarCtx.fillText("ROBÔ", cx - 14, cy + 16);
    }

    function drawRadarDetections(detections) {
        // Adiciona a detecção atual ao histórico de rastros
        trailHistory.unshift(detections.map(d => ({
            x_spatial: d.x_spatial,
            z_spatial: d.z_spatial,
            color: d.color,
            class: d.class
        })));
        
        // Limita o tamanho do histórico
        if (trailHistory.length > MAX_TRAILS) {
            trailHistory.pop();
        }

        drawRadarGrid();
        
        const w = radarCanvas.width;
        const h = radarCanvas.height;
        const cx = w / 2;
        const cy = h - 25;
        const pixelsPerMeter = (h - 45) / 5.0; // 5.0m no radar para a navegação do robô
        
        // Função auxiliar para mapear cor
        const getColorHex = (c) => {
            if (c === "Verde") return "#00e676";
            if (c === "Azul") return "#00e5ff";
            if (c === "Amarelo" || c === "Laranja") return "#ffb300";
            if (c === "Vermelho") return "#ff1744";
            return "#b388ff";
        };

        // 1. Desenhar RASTROS (do mais antigo para o mais recente, com opacidade decrescente)
        for (let i = trailHistory.length - 1; i > 0; i--) {
            const pastDetections = trailHistory[i];
            const opacity = ((MAX_TRAILS - i) / MAX_TRAILS) * 0.35; // Opacidade gradual
            const radius = 3.5 - (i * 0.2); // Reduz o tamanho das bolinhas do rastro
            
            pastDetections.forEach(det => {
                const canvasX = cx + (det.x_spatial * pixelsPerMeter);
                const canvasY = cy - (det.z_spatial * pixelsPerMeter);
                
                if (canvasY >= 0 && canvasX >= 0 && canvasX <= w && radius > 0.5) {
                    radarCtx.shadowBlur = 4;
                    radarCtx.fillStyle = getColorHex(det.color);
                    radarCtx.shadowColor = getColorHex(det.color);
                    
                    radarCtx.globalAlpha = opacity;
                    
                    radarCtx.beginPath();
                    radarCtx.arc(canvasX, canvasY, radius, 0, 2 * Math.PI);
                    radarCtx.fill();
                }
            });
        }
        
        // Restaurar opacidade padrão e limpar blur de sombra
        radarCtx.globalAlpha = 1.0;
        radarCtx.shadowBlur = 0;

        // 2. Desenhar DETECÇÕES ATUAIS (em cima dos rastros, com destaque completo)
        detections.forEach(det => {
            const x = det.x_spatial;
            const z = det.z_spatial;
            const className = det.class;
            
            const canvasX = cx + (x * pixelsPerMeter);
            const canvasY = cy - (z * pixelsPerMeter);
            
            if (canvasY >= 0 && canvasX >= 0 && canvasX <= w) {
                const hexColor = getColorHex(det.color);
                
                // Brilho neon forte
                radarCtx.shadowBlur = 10;
                radarCtx.fillStyle = hexColor;
                radarCtx.shadowColor = hexColor;
                
                // Desenhar ponto central principal
                radarCtx.beginPath();
                radarCtx.arc(canvasX, canvasY, 6, 0, 2 * Math.PI);
                radarCtx.fill();
                
                // Desenhar anel externo branco de alto contraste
                radarCtx.strokeStyle = "rgba(255, 255, 255, 0.85)";
                radarCtx.lineWidth = 1;
                radarCtx.stroke();
                
                // Limpar sombra para garantir nitidez ao texto
                radarCtx.shadowBlur = 0;
                
                // Fundo escuro atrás do texto para máxima legibilidade
                const labelText = className.toUpperCase();
                radarCtx.font = "bold 9px Inter, sans-serif";
                const labelWidth = radarCtx.measureText(labelText).width;
                
                radarCtx.fillStyle = "rgba(5, 6, 8, 0.8)";
                radarCtx.fillRect(canvasX + 8, canvasY - 7, labelWidth + 6, 12);
                radarCtx.strokeStyle = "rgba(0, 229, 255, 0.25)";
                radarCtx.strokeRect(canvasX + 8, canvasY - 7, labelWidth + 6, 12);
                
                // Texto do rótulo
                radarCtx.fillStyle = "#ffffff";
                radarCtx.fillText(labelText, canvasX + 11, canvasY + 2);
            }
        });
    }

    // --- ENVIO DE CONFIGURAÇÃO PARA O BACKEND ---
    function sendSettings() {
        if (!socket || socket.readyState !== WebSocket.OPEN) return;
        
        const payload = {
            action: "update_settings",
            source: sourceSelect.value,
            enable_yolo: yoloToggle.checked,
            enable_face_rec: faceRecToggle.checked,
            threshold: parseFloat(thresholdRange.value) / 100
        };
        
        socket.send(JSON.stringify(payload));
    }



    // --- LÓGICA DE DISSOCIAÇÃO DE LAYOUT DE STREAMS ---
    function updateStreamsLayout() {
        const showDepth = toggleDepthView.checked;
        const showEdge = toggleEdgeView.checked;
        const showMotion = toggleMotionView.checked;

        panelDepth.classList.toggle("hidden-panel", !showDepth);
        panelEdge.classList.toggle("hidden-panel", !showEdge);
        panelMotion.classList.toggle("hidden-panel", !showMotion);

        let visibleCount = 1; // RGB sempre visível
        if (showDepth) visibleCount++;
        if (showEdge) visibleCount++;
        if (showMotion) visibleCount++;

        streamsContainer.classList.remove("columns-1", "columns-2", "columns-4");
        if (visibleCount === 1) {
            streamsContainer.classList.add("columns-1");
        } else if (visibleCount === 2) {
            streamsContainer.classList.add("columns-2");
        } else {
            streamsContainer.classList.add("columns-4");
        }
    }

    // --- BIND DE EVENT LISTENERS ---
    sourceSelect.addEventListener("change", sendSettings);
    yoloToggle.addEventListener("change", sendSettings);
    faceRecToggle.addEventListener("change", sendSettings);
    
    thresholdRange.addEventListener("input", function() {
        thresholdDisplay.textContent = `${this.value}%`;
    });
    
    thresholdRange.addEventListener("change", sendSettings);

    toggleDepthView.addEventListener("change", updateStreamsLayout);
    toggleEdgeView.addEventListener("change", updateStreamsLayout);
    toggleMotionView.addEventListener("change", updateStreamsLayout);

    // Inicialização automática e layout inicial
    updateStreamsLayout();
    connectWebSocket();

})();
