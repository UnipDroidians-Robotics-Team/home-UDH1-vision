// UD-H1 Vision Dashboard - Client Logic
// Tech Stack: Vanilla JS with WebSockets

(function() {
    // Referências do DOM
    const mainVideoCanvas = document.getElementById("main-video-canvas");
    const noSignalMain = document.getElementById("no-signal-main");
    const mainStreamIcon = document.getElementById("main-stream-icon");
    const mainStreamTitleText = document.getElementById("main-stream-title-text");
    const mainStreamBadge = document.getElementById("main-stream-badge");
    
    const fpsValue = document.getElementById("fps-value");
    const telemetryCount = document.getElementById("telemetry-count");
    const tableBody = document.getElementById("detection-table-body");
    
    // Canvas do Radar
    const radarCanvas = document.getElementById("radar-canvas");
    const radarCtx = radarCanvas.getContext("2d");
    
    // Elementos da Varredura e Telemetria do Radar
    const radarClosestTarget = document.getElementById("radar-closest-target");
    const radarClosestDist = document.getElementById("radar-closest-dist");
    const radarClosestBearing = document.getElementById("radar-closest-bearing");
    const radarSensorStatus = document.getElementById("radar-sensor-status");
    const radarZoneStatus = document.getElementById("radar-zone-status");
    
    // Pills de Status
    const statusCameraPill = document.getElementById("status-camera-pill");
    const statusCameraText = document.getElementById("status-camera-text");
    const statusWsPill = document.getElementById("status-ws-pill");
    const statusWsText = document.getElementById("status-ws-text");
    
    // Controles
    const sourceSelect = document.getElementById("input-source-select");
    const cameraResolutionSelect = document.getElementById("camera-resolution-select");
    let lastValidSource = sourceSelect ? sourceSelect.value : "laptop";

    function adjustSelectWidth() {
        if (!cameraResolutionSelect) return;
        const text = cameraResolutionSelect.options[cameraResolutionSelect.selectedIndex]?.text || "HD";
        
        // Cria um span temporário com as mesmas propriedades tipográficas do badge para medição
        const tempSpan = document.createElement("span");
        tempSpan.style.fontFamily = "Outfit, Inter, sans-serif";
        tempSpan.style.fontSize = "0.9rem";
        tempSpan.style.fontWeight = "600";
        tempSpan.style.visibility = "hidden";
        tempSpan.style.position = "absolute";
        tempSpan.style.whiteSpace = "nowrap";
        tempSpan.textContent = text;
        document.body.appendChild(tempSpan);
        
        const width = tempSpan.getBoundingClientRect().width;
        document.body.removeChild(tempSpan);
        
        // Largura do texto + 34px (padding esquerdo 10px + padding direito 24px com espaço para seta)
        cameraResolutionSelect.style.setProperty("width", `${width + 34}px`, "important");
    }
    const yoloToggle = document.getElementById("yolo-toggle-checkbox");
    const yoloModelSelect = document.getElementById("yolo-model-select");
    const faceRecToggle = document.getElementById("face-rec-toggle-checkbox");
    const trackingToggle = document.getElementById("tracking-toggle-checkbox");
    const trajectoryToggle = document.getElementById("trajectory-toggle-checkbox");
    const thresholdRange = document.getElementById("threshold-range");
    const thresholdDisplay = document.getElementById("threshold-val-display");
    
    // Novos Controles de Configuração do Radar
    const radarRangeSelect = document.getElementById("radar-range-select");
    const radarFovToggle = document.getElementById("radar-fov-toggle");
    
    let socket = null;
    let reconnectInterval = 2000;
    let radarTrails = new Map(); // uniqueId -> Array of {x, z, color, timestamp}
    let trailHistory = [];
    const MAX_TRAILS = 8;

    let currentViewMode = "rgb";
    let maxRadarRange = 5.0; // Alcance dinâmico em metros
    let showFovCone = true;  // Estado de renderização do cone de campo de visão (FOV)

    // Limite de linhas exibidas na tabela de telemetria (evita explosão de layout)
    const MAX_TELEMETRY_ROWS = 20;

    // Cache da última renderização da telemetria para diff manual
    let _lastTelemetryKeys = [];
    let _lastTelemetryData = {}; // key -> {displayName, colorName, x, y, z, bearing}

    // Mapeamento de IDs globais (ByteTrack) -> IDs locais sequenciais por classe
    // Garante que o usuário veja Person #1, #2... em vez de Person #47, #83...
    const _localIdMap = {};   // { "person_47": 1, "person_83": 2, ... }
    const _localIdCounter = {}; // { "person": 2, ... }  -- próximo ID livre por classe
    const _activeGlobalIds = new Set(); // IDs globais ativos no frame atual

    function getLocalId(className, globalTrackId) {
        const mapKey = `${className}_${globalTrackId}`;
        if (!_localIdMap[mapKey]) {
            if (!_localIdCounter[className]) _localIdCounter[className] = 1;
            _localIdMap[mapKey] = _localIdCounter[className]++;
        }
        return _localIdMap[mapKey];
    }

    function pruneLocalIds(activeMapKeys) {
        // Remove do mapa os IDs que não apareceram nos últimos frames
        Object.keys(_localIdMap).forEach(k => {
            if (!activeMapKeys.has(k)) {
                const className = k.split('_').slice(0, -1).join('_');
                delete _localIdMap[k];
                // Quando não há mais nenhum track ativo dessa classe, reseta o contador
                const stillHas = Object.keys(_localIdMap).some(mk => mk.startsWith(className + '_'));
                if (!stillHas) delete _localIdCounter[className];
            }
        });
    }

    // Estado da animação contínua do radar (165Hz)
    let latestDetections = [];
    let sweepAngle = Math.PI; // Inicia na horizontal esquerda (180 graus)
    const sweepSpeed = 0.005; // Velocidade angular por frame (reduzida de 0.012)
    let sweepDirection = 1; // 1 = horário (esquerda para direita), -1 = anti-horário (direita para esquerda)
    
    // Inicia loop de renderização sincronizado com a taxa de atualização da tela
    requestAnimationFrame(animateRadar);

    // --- CONEXÃO WEBSOCKET ---
    function connectWebSocket() {
        // Constrói a URL do WebSocket com base no host atual do navegador
        const protocol = window.location.protocol === "https:" ? "wss:" : "ws:";
        const wsUrl = `${protocol}//${window.location.host}/ws/stream`;
        
        console.log(`[WS] Conectando ao servidor em: ${wsUrl}`);
        socket = new WebSocket(wsUrl);
        socket.binaryType = "arraybuffer";

        socket.onopen = function() {
            console.log("[WS] Conexão estabelecida com sucesso!");
            updateWsStatus(true, "Conectado");
            
            // Envia o estado inicial dos controles para sincronizar o backend
            sendSettings();
        };

        socket.onmessage = function(event) {
            try {
                if (event.data instanceof ArrayBuffer) {
                    const buffer = event.data;
                    const view = new DataView(buffer);
                    const jsonLen = view.getUint32(0, false); // big-endian
                    
                    const decoder = new TextDecoder("utf-8");
                    const jsonBytes = new Uint8Array(buffer, 4, jsonLen);
                    const jsonStr = decoder.decode(jsonBytes);
                    const data = JSON.parse(jsonStr);
                    
                    // O restante do buffer é a imagem JPEG crua
                    const imageBytes = new Uint8Array(buffer, 4 + jsonLen);
                    const blob = new Blob([imageBytes], { type: "image/jpeg" });
                    const imageUrl = URL.createObjectURL(blob);
                    
                    // Atualiza o canvas de vídeo principal e libera a URL antiga
                    const oldSrc = mainVideoCanvas.src;
                    mainVideoCanvas.src = imageUrl;
                    
                    if (data.camera_error) {
                        noSignalMain.style.display = "flex";
                        mainVideoCanvas.src = "data:image/gif;base64,R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7";
                    } else {
                        noSignalMain.style.display = "none";
                    }
                    
                    if (oldSrc && oldSrc.startsWith("blob:")) {
                        URL.revokeObjectURL(oldSrc);
                    }
                    
                    processStreamPayload(data, false); // false = não tentar atualizar src via Base64
                } else {
                    const data = JSON.parse(event.data);
                    processStreamPayload(data, true);
                }
            } catch (err) {
                console.error("[WS] Erro ao processar payload binário/JSON:", err);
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
            if (radarSensorStatus) {
                radarSensorStatus.className = "stat-value text-green";
                radarSensorStatus.textContent = "RealSense D457";
            }
        } else {
            statusCameraPill.className = "status-pill status-simulated";
            statusCameraText.textContent = "Modo Simulação";
            if (radarSensorStatus) {
                radarSensorStatus.className = "stat-value text-warning";
                radarSensorStatus.textContent = "Simulado (RGB)";
            }
        }
    }

    function resetFeeds() {
        // Limpar imagem e re-exibir placeholder de sinal
        mainVideoCanvas.src = "data:image/gif;base64,R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7";
        noSignalMain.style.display = "block";
        fpsValue.textContent = "0.0 FPS";
        telemetryCount.textContent = "0 Detectados";
        tableBody.innerHTML = `<tr><td colspan="3" class="table-empty">Sem conexão com o servidor</td></tr>`;
        
        statusCameraPill.className = "status-pill status-inactive";
        statusCameraText.textContent = "Buscando Câmera...";
        trailHistory = [];
        radarTrails.clear();
        latestDetections = [];
        
        // Reset do painel de telemetria do radar
        if (radarClosestTarget) {
            radarClosestTarget.textContent = "Nenhum";
            radarClosestTarget.className = "stat-value text-cyan";
        }
        if (radarClosestDist) {
            radarClosestDist.textContent = "-";
            radarClosestDist.className = "stat-value text-green";
        }
        if (radarClosestBearing) {
            radarClosestBearing.textContent = "-";
        }
        if (radarSensorStatus) {
            radarSensorStatus.textContent = "Desconectado";
            radarSensorStatus.className = "stat-value text-danger";
        }
        if (radarZoneStatus) {
            radarZoneStatus.textContent = "Livre";
            radarZoneStatus.className = "stat-value text-green";
        }
    }

    // --- PROCESSAMENTO DO PAYLOAD RECEBIDO ---
    function processStreamPayload(data, updateImage = true) {
        // 1. Atualiza FPS
        fpsValue.textContent = `${data.fps.toFixed(1)} FPS`;
        
        // 2. Atualiza status da câmera (RealSense física vs Simulada)
        updateCameraStatus(data.is_realsense);
        
        // Tratamento de Erro de Câmera (Diagnóstico)
        if (data.camera_error) {
            statusCameraPill.className = "status-pill status-inactive";
            statusCameraText.textContent = "Erro na Câmera";
            noSignalMain.style.display = "flex";
            mainVideoCanvas.src = "data:image/gif;base64,R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7";
            const textEl = noSignalMain.querySelector(".no-signal-text");
            if (textEl) {
                textEl.textContent = data.camera_error;
                textEl.style.color = "var(--color-danger)"; // Cor vermelha neon
            }
        } else if (data.is_loading) {
            statusCameraPill.className = "status-pill status-inactive";
            statusCameraText.textContent = "Carregando...";
            noSignalMain.style.display = "none";
            const textEl = noSignalMain.querySelector(".no-signal-text");
            if (textEl) {
                textEl.textContent = "AGUARDANDO SINAL...";
                textEl.style.color = "";
            }
        } else {
            // Restaura o estado normal do texto de sinal se a câmera estiver ok
            const textEl = noSignalMain.querySelector(".no-signal-text");
            if (textEl) {
                textEl.textContent = "AGUARDANDO SINAL...";
                textEl.style.color = "";
            }
        }
        
        // 3. Renderiza o frame correspondente ao modo de visualização atual (apenas se updateImage for true)
        if (updateImage && !data.camera_error) {
            let frameSrc = null;
            if (currentViewMode === "rgb") {
                frameSrc = data.color_frame;
            } else if (currentViewMode === "depth") {
                frameSrc = data.depth_frame;
            } else if (currentViewMode === "edge") {
                frameSrc = data.edge_frame;
            } else if (currentViewMode === "motion") {
                frameSrc = data.motion_frame;
            }

            if (frameSrc) {
                mainVideoCanvas.src = frameSrc;
                noSignalMain.style.display = "none";
            }
        }
        
        // 4. Renderiza a tabela de telemetria
        renderTelemetryTable(data.detections);
        
        // 5. Atualiza histórico de trajetórias coloridas do Radar por ID único
        const currentIds = new Set();
        data.detections.forEach((det, idx) => {
            const trackId = det.track_id !== undefined && det.track_id !== null ? det.track_id : null;
            const uniqueId = trackId !== null ? `${det.class}_${trackId}` : `${det.class}_idx_${idx}`;
            currentIds.add(uniqueId);
            
            if (!radarTrails.has(uniqueId)) {
                radarTrails.set(uniqueId, []);
            }
            const pts = radarTrails.get(uniqueId);
            pts.push({
                x: det.x_spatial,
                z: det.z_spatial,
                color: det.color,
                timestamp: Date.now()
            });
            if (pts.length > 15) {
                pts.shift();
            }
        });
        
        for (const [uid, pts] of radarTrails.entries()) {
            if (!currentIds.has(uid)) {
                pts.shift();
                if (pts.length === 0) {
                    radarTrails.delete(uid);
                }
            }
        }
        latestDetections = data.detections;
    }

    function renderTelemetryTable(detections) {
        const total = detections.length;
        telemetryCount.textContent = `${total} ${total === 1 ? 'Detectado' : 'Detectados'}`;

        // --- Caso vazio ---
        if (total === 0) {
            _lastTelemetryKeys = [];
            _lastTelemetryData = {};
            tableBody.innerHTML = `<tr><td colspan="3" class="table-empty">Nenhum objeto detectado no momento</td></tr>`;
            return;
        }

        // --- Fatia os dados ao limite máximo ---
        const visible = detections.slice(0, MAX_TELEMETRY_ROWS);
        const overflow = total - visible.length;

        // Gera chave única e dados formatados de cada detecção visível
        const newKeys = [];
        const newData = {};
        const activeMapKeys = new Set();
        visible.forEach((det, idx) => {
            const trackId = det.track_id;
            let key, displayName;
            if (trackId !== undefined && trackId !== null) {
                const localId = getLocalId(det.class, trackId);
                const mapKey = `${det.class}_${trackId}`;
                activeMapKeys.add(mapKey);
                key = `${det.class}_local_${localId}`;
                displayName = `${det.class} #${localId}`;
            } else {
                key = `${det.class}_idx_${idx}`;
                displayName = det.class;
            }
            const colorNorm = det.color.toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "");
            newKeys.push(key);
            newData[key] = {
                displayName,
                colorName: det.color,
                colorClass: `badge-${colorNorm}`,
                coords: `[${det.x_spatial.toFixed(2)}, ${det.y_spatial.toFixed(2)}, ${det.z_spatial.toFixed(2)}]m (${det.bearing.toFixed(1)}°)`
            };
        });

        // Limpa IDs locais de tracks que saíram do frame
        pruneLocalIds(activeMapKeys);

        // --- Remove a linha de estado vazio (sem data-key) se ainda estiver presente ---
        const emptyRow = tableBody.querySelector("tr td.table-empty");
        if (emptyRow) emptyRow.closest("tr").remove();

        // --- Diff: remove linhas que sumiram ---
        const existingRows = {}; // key -> <tr>
        Array.from(tableBody.querySelectorAll("tr[data-key]")).forEach(tr => {
            existingRows[tr.dataset.key] = tr;
        });

        // Remove linhas obsoletas
        Object.keys(existingRows).forEach(k => {
            if (!newData[k]) {
                existingRows[k].remove();
                delete existingRows[k];
            }
        });

        // Remove linha de overflow anterior se existir
        const oldOverflow = tableBody.querySelector("tr.table-overflow-row");
        if (oldOverflow) oldOverflow.remove();

        // --- Adiciona / atualiza linhas ---
        newKeys.forEach((key, idx) => {
            const d = newData[key];
            let tr = existingRows[key];

            if (!tr) {
                // Cria nova linha
                tr = document.createElement("tr");
                tr.dataset.key = key;
                tr.innerHTML = `
                    <td><span class="obj-badge"></span></td>
                    <td><span class="color-indicator-badge"></span></td>
                    <td><span class="dist-badge"></span></td>`;
                existingRows[key] = tr;
            }

            // Atualiza apenas o que mudou
            const [tdObj, tdColor, tdDist] = tr.children;
            const spanObj   = tdObj.querySelector(".obj-badge");
            const spanColor = tdColor.querySelector(".color-indicator-badge");
            const spanDist  = tdDist.querySelector(".dist-badge");

            if (spanObj.textContent !== d.displayName)
                spanObj.textContent = d.displayName;
            if (spanColor.textContent !== d.colorName) {
                spanColor.textContent = d.colorName;
                spanColor.className = `color-indicator-badge ${d.colorClass}`;
            }
            if (spanDist.textContent !== d.coords)
                spanDist.textContent = d.coords;

            // Reordena a linha na posição correta sem recriar
            const rows = tableBody.querySelectorAll("tr[data-key]");
            const currentAtIdx = rows[idx];
            if (currentAtIdx !== tr) {
                tableBody.insertBefore(tr, currentAtIdx || null);
            }
        });

        // --- Linha de overflow discreta ---
        if (overflow > 0) {
            const overflowTr = document.createElement("tr");
            overflowTr.className = "table-overflow-row";
            overflowTr.innerHTML = `<td colspan="3">+${overflow} objeto${overflow > 1 ? 's' : ''} não exibido${overflow > 1 ? 's' : ''} — use o radar para visão completa</td>`;
            tableBody.appendChild(overflowTr);
        }

        _lastTelemetryKeys = newKeys;
        _lastTelemetryData = newData;
    }

    // --- LÓGICA DE RENDERIZAÇÃO DO RADAR ESPACIAL (Otimização 165Hz) ---
    function drawRadarGrid() {
        const w = radarCanvas.width;
        const h = radarCanvas.height;
        const cx = w / 2;
        const cy = h - 25; // O robô fica na parte inferior central do canvas
        
        // Limpar fundo
        radarCtx.fillStyle = "#050608";
        radarCtx.fillRect(0, 0, w, h);
        
        // Desenhar grades semicirculares (alcance dinâmico em metros)
        const pixelsPerMeter = (w / 2 - 15) / maxRadarRange;
        
        radarCtx.strokeStyle = "rgba(0, 229, 255, 0.15)";
        radarCtx.lineWidth = 1;
        
        // Determina passos das linhas de grade baseado no alcance
        const steps = maxRadarRange === 2.0 ? [0.5, 1.0, 1.5, 2.0] : (maxRadarRange === 10.0 ? [2, 4, 6, 8, 10] : [1, 2, 3, 4, 5]);
        steps.forEach(m => {
            const r = m * pixelsPerMeter;
            radarCtx.beginPath();
            radarCtx.arc(cx, cy, r, Math.PI, 2 * Math.PI);
            radarCtx.stroke();
            
            // Texto de distância
            radarCtx.fillStyle = "rgba(0, 229, 255, 0.4)";
            radarCtx.font = "9px Inter, sans-serif";
            radarCtx.fillText(`${m}m`, cx + r - 15, cy - 4);
        });
        
        // Linhas radiais de ângulo (-60°, -30°, 0°, 30°, 60°)
        const angles = [-60, -30, 0, 30, 60];
        angles.forEach(ang => {
            const rad = (ang - 90) * Math.PI / 180;
            const x = cx + Math.cos(rad) * (pixelsPerMeter * maxRadarRange);
            const y = cy + Math.sin(rad) * (pixelsPerMeter * maxRadarRange);
            
            radarCtx.beginPath();
            radarCtx.moveTo(cx, cy);
            radarCtx.lineTo(x, y);
            radarCtx.stroke();
            
            // Texto de ângulos
            radarCtx.fillStyle = "rgba(0, 229, 255, 0.3)";
            radarCtx.font = "8px Inter, sans-serif";
            radarCtx.fillText(`${ang}°`, x - 10, y < cy ? y - 5 : y + 10);
        });
    }

    function drawRadarSweep(cx, cy, radius) {
        // Rastro de luz gradiente (desenhando fatias finas para trás)
        const slices = 25;
        for (let i = 0; i < slices; i++) {
            const alpha = (1.0 - (i / slices)) * 0.12;
            // O rastro deve seguir atrás da direção atual do feixe
            const angle = sweepAngle - sweepDirection * (i * 0.008);
            
            // Clipa visualmente no semicírculo superior
            if (angle >= Math.PI && angle <= 2 * Math.PI) {
                const targetX = cx + Math.cos(angle) * radius;
                const targetY = cy + Math.sin(angle) * radius;
                
                radarCtx.strokeStyle = `rgba(0, 229, 255, ${alpha})`;
                radarCtx.lineWidth = 2;
                radarCtx.beginPath();
                radarCtx.moveTo(cx, cy);
                radarCtx.lineTo(targetX, targetY);
                radarCtx.stroke();
            }
        }

        // Feixe principal ciano brilhante
        const beamX = cx + Math.cos(sweepAngle) * radius;
        const beamY = cy + Math.sin(sweepAngle) * radius;
        
        radarCtx.strokeStyle = "rgba(0, 229, 255, 0.75)";
        radarCtx.shadowBlur = 6;
        radarCtx.shadowColor = "#00e5ff";
        radarCtx.lineWidth = 1.8;
        radarCtx.beginPath();
        radarCtx.moveTo(cx, cy);
        radarCtx.lineTo(beamX, beamY);
        radarCtx.stroke();
        
        // Limpar sombra
        radarCtx.shadowBlur = 0;
    }

    function drawRadar() {
        drawRadarGrid();
        
        const w = radarCanvas.width;
        const h = radarCanvas.height;
        const cx = w / 2;
        const cy = h - 25;
        const radius = w / 2 - 15;
        const pixelsPerMeter = radius / maxRadarRange;
        
        // 1. Desenhar a Varredura Rotativa
        drawRadarSweep(cx, cy, radius);
        
        // Desenhar Cone de Campo de Visão (FOV)
        if (showFovCone) {
            radarCtx.save();
            const startAngle = (270 - 45) * Math.PI / 180; // -45° (ou 225°)
            const endAngle = (270 + 45) * Math.PI / 180;   // +45° (ou 315°)
            
            const grad = radarCtx.createRadialGradient(cx, cy, 5, cx, cy, radius);
            grad.addColorStop(0, "rgba(0, 229, 255, 0.05)");
            grad.addColorStop(1, "rgba(138, 43, 226, 0.0)");
            
            radarCtx.fillStyle = grad;
            radarCtx.beginPath();
            radarCtx.moveTo(cx, cy);
            radarCtx.arc(cx, cy, radius, startAngle, endAngle);
            radarCtx.closePath();
            radarCtx.fill();
            
            // Desenhar borda tracejada sutil para o cone
            radarCtx.strokeStyle = "rgba(0, 229, 255, 0.08)";
            radarCtx.lineWidth = 1;
            radarCtx.beginPath();
            radarCtx.moveTo(cx, cy);
            radarCtx.arc(cx, cy, radius, startAngle, endAngle);
            radarCtx.closePath();
            radarCtx.stroke();
            
            radarCtx.restore();
        }
        
        const getColorHex = (c) => {
            if (c === "Verde") return "#00e676";
            if (c === "Azul") return "#00e5ff";
            if (c === "Amarelo" || c === "Laranja") return "#ffb300";
            if (c === "Vermelho") return "#ff1744";
            return "#b388ff";
        };

        // 2. Desenhar RASTROS HISTÓRICOS INDIVIDUAIS POR ID se trajetórias estiverem habilitadas
        if (trajectoryToggle.checked) {
            radarTrails.forEach((pts, uid) => {
                if (pts.length < 2) return;
                
                const hexColor = getColorHex(pts[pts.length - 1].color);
                
                // Desenhar a linha conectando os pontos de rastro
                radarCtx.beginPath();
                const startX = cx + (pts[0].x * pixelsPerMeter);
                const startY = cy - (pts[0].z * pixelsPerMeter);
                radarCtx.moveTo(startX, startY);
                
                for (let i = 1; i < pts.length; i++) {
                    const canvasX = cx + (pts[i].x * pixelsPerMeter);
                    const canvasY = cy - (pts[i].z * pixelsPerMeter);
                    radarCtx.lineTo(canvasX, canvasY);
                }
                
                radarCtx.strokeStyle = hexColor;
                radarCtx.lineWidth = 1.8;
                radarCtx.globalAlpha = 0.25;
                radarCtx.stroke();
                
                // Desenhar pequenos marcadores com fading opacity
                pts.forEach((pt, i) => {
                    const canvasX = cx + (pt.x * pixelsPerMeter);
                    const canvasY = cy - (pt.z * pixelsPerMeter);
                    const opacity = (i / pts.length) * 0.45;
                    const r = 1.5 + (i / pts.length) * 2.0;
                    
                    if (canvasY >= 0 && canvasX >= 0 && canvasX <= w) {
                        radarCtx.fillStyle = hexColor;
                        radarCtx.globalAlpha = opacity;
                        radarCtx.beginPath();
                        radarCtx.arc(canvasX, canvasY, r, 0, 2 * Math.PI);
                        radarCtx.fill();
                    }
                });
            });
        }
        
        radarCtx.globalAlpha = 1.0;
        radarCtx.shadowBlur = 0;

        // 3. Desenhar DETECÇÕES ATUAIS
        latestDetections.forEach(det => {
            const x = det.x_spatial;
            const z = det.z_spatial;
            const className = det.class;
            const trackId = det.track_id;
            
            const canvasX = cx + (x * pixelsPerMeter);
            const canvasY = cy - (z * pixelsPerMeter);
            
            if (canvasY >= 0 && canvasX >= 0 && canvasX <= w) {
                const hexColor = getColorHex(det.color);
                
                radarCtx.shadowBlur = 10;
                radarCtx.fillStyle = hexColor;
                radarCtx.shadowColor = hexColor;
                
                radarCtx.beginPath();
                radarCtx.arc(canvasX, canvasY, 6, 0, 2 * Math.PI);
                radarCtx.fill();
                
                radarCtx.strokeStyle = "rgba(255, 255, 255, 0.85)";
                radarCtx.lineWidth = 1;
                radarCtx.stroke();
                
                radarCtx.shadowBlur = 0;
                
                // Texto do rótulo contendo ID se disponível
                const labelText = trackId !== undefined && trackId !== null ? `${className.toUpperCase()} #${trackId}` : className.toUpperCase();
                radarCtx.font = "bold 9px Inter, sans-serif";
                const labelWidth = radarCtx.measureText(labelText).width;
                
                radarCtx.fillStyle = "rgba(5, 6, 8, 0.8)";
                radarCtx.fillRect(canvasX + 8, canvasY - 7, labelWidth + 6, 12);
                radarCtx.strokeStyle = "rgba(0, 229, 255, 0.25)";
                radarCtx.strokeRect(canvasX + 8, canvasY - 7, labelWidth + 6, 12);
                
                radarCtx.fillStyle = "#ffffff";
                radarCtx.fillText(labelText, canvasX + 11, canvasY + 2);
            }
        });

        // 4. Desenhar Marcador central do Robô (Sempre por cima de tudo)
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

        // 5. Atualizar painel de estatísticas no HTML
        updateRadarStats();
    }

    function updateRadarStats() {
        let closestDet = null;
        let minDistance = Infinity;
        
        latestDetections.forEach(det => {
            if (det.distance < minDistance) {
                minDistance = det.distance;
                closestDet = det;
            }
        });
        
        if (closestDet) {
            if (radarClosestTarget) {
                radarClosestTarget.textContent = closestDet.class.toUpperCase();
            }
            if (radarClosestDist) {
                radarClosestDist.textContent = `${closestDet.distance.toFixed(2)} m`;
                if (minDistance < 1.5) {
                    radarClosestDist.className = "stat-value text-danger";
                } else if (minDistance < 3.0) {
                    radarClosestDist.className = "stat-value text-warning";
                } else {
                    radarClosestDist.className = "stat-value text-green";
                }
            }
            if (radarClosestBearing) {
                radarClosestBearing.textContent = `${closestDet.bearing.toFixed(1)}°`;
            }
            if (radarZoneStatus) {
                if (minDistance < 1.5) {
                    radarZoneStatus.textContent = "APROXIMAÇÃO!";
                    radarZoneStatus.className = "stat-value text-danger";
                } else if (minDistance < 3.0) {
                    radarZoneStatus.textContent = "Atenção";
                    radarZoneStatus.className = "stat-value text-warning";
                } else {
                    radarZoneStatus.textContent = "Seguro";
                    radarZoneStatus.className = "stat-value text-green";
                }
            }
        } else {
            if (radarClosestTarget) {
                radarClosestTarget.textContent = "Nenhum";
            }
            if (radarClosestDist) {
                radarClosestDist.textContent = "-";
                radarClosestDist.className = "stat-value text-green";
            }
            if (radarClosestBearing) {
                radarClosestBearing.textContent = "-";
            }
            if (radarZoneStatus) {
                radarZoneStatus.textContent = "Livre";
                radarZoneStatus.className = "stat-value text-green";
            }
        }
    }

    function animateRadar() {
        // Rotaciona o feixe indo e voltando (efeito ping-pong)
        // No semicírculo superior, vai de Math.PI (180° / esquerda) a 2 * Math.PI (360° / direita)
        sweepAngle += sweepSpeed * sweepDirection;
        
        if (sweepAngle > 2 * Math.PI) {
            sweepAngle = 2 * Math.PI;
            sweepDirection = -1; // Inverte direção para voltar (direita -> esquerda)
        } else if (sweepAngle < Math.PI) {
            sweepAngle = Math.PI;
            sweepDirection = 1; // Inverte direção para ir (esquerda -> direita)
        }
        
        // Redesenha o radar com os dados mais recentes
        drawRadar();
        
        requestAnimationFrame(animateRadar);
    }

    // --- ENVIO DE CONFIGURAÇÃO PARA O BACKEND ---
    function saveSettings() {
        localStorage.setItem("droidians_source", sourceSelect.value);
        localStorage.setItem("droidians_camera_resolution", cameraResolutionSelect.value);
        localStorage.setItem("droidians_yolo", yoloToggle.checked);
        localStorage.setItem("droidians_yolo_model", yoloModelSelect.value);
        localStorage.setItem("droidians_face", faceRecToggle.checked);
        localStorage.setItem("droidians_tracking", trackingToggle.checked);
        localStorage.setItem("droidians_trajectory", trajectoryToggle.checked);
        localStorage.setItem("droidians_threshold", thresholdRange.value);
        localStorage.setItem("droidians_view_mode", currentViewMode);
        localStorage.setItem("droidians_radar_range", radarRangeSelect.value);
        localStorage.setItem("droidians_fov_cone", radarFovToggle.checked);
    }

    function loadSavedSettings() {
        const savedSource = localStorage.getItem("droidians_source");
        const savedResolution = localStorage.getItem("droidians_camera_resolution");
        const savedYolo = localStorage.getItem("droidians_yolo");
        const savedYoloModel = localStorage.getItem("droidians_yolo_model");
        const savedFace = localStorage.getItem("droidians_face");
        const savedTracking = localStorage.getItem("droidians_tracking");
        const savedTrajectory = localStorage.getItem("droidians_trajectory");
        const savedThreshold = localStorage.getItem("droidians_threshold");
        const savedViewMode = localStorage.getItem("droidians_view_mode");
        const savedRadarRange = localStorage.getItem("droidians_radar_range");
        const savedFovCone = localStorage.getItem("droidians_fov_cone");
        
        if (savedSource !== null) {
            sourceSelect.value = savedSource;
            lastValidSource = savedSource;
        }
        if (savedResolution !== null) cameraResolutionSelect.value = savedResolution;
        adjustSelectWidth();
        if (savedYolo !== null) yoloToggle.checked = (savedYolo === "true");
        if (savedYoloModel !== null) yoloModelSelect.value = savedYoloModel;
        if (savedFace !== null) faceRecToggle.checked = (savedFace === "true");
        trackingToggle.checked = true;
        if (savedTrajectory !== null) trajectoryToggle.checked = (savedTrajectory === "true");
        if (savedThreshold !== null) {
            thresholdRange.value = savedThreshold;
            thresholdDisplay.textContent = `${savedThreshold}%`;
        }
        if (savedViewMode !== null) {
            const radio = document.querySelector(`input[name="video-view-mode"][value="${savedViewMode}"]`);
            if (radio) radio.checked = true;
            currentViewMode = savedViewMode;
        }
        if (savedRadarRange !== null) {
            radarRangeSelect.value = savedRadarRange;
            maxRadarRange = parseFloat(savedRadarRange);
        }
        if (savedFovCone !== null) {
            radarFovToggle.checked = (savedFovCone === "true");
            showFovCone = (savedFovCone === "true");
        }
        updateVideoContainerVisibility();
    }

    function updateVideoContainerVisibility() {
        const container = document.getElementById("video-upload-container");
        if (container) {
            if (sourceSelect.value === "video") {
                container.style.display = "block";
            } else {
                container.style.display = "none";
            }
        }
    }

    function sendSettings() {
        saveSettings();
        if (!socket || socket.readyState !== WebSocket.OPEN) return;
        
        const payload = {
            action: "update_settings",
            source: sourceSelect.value,
            camera_resolution: cameraResolutionSelect.value,
            enable_yolo: yoloToggle.checked,
            yolo_model: yoloModelSelect.value,
            enable_face_rec: faceRecToggle.checked,
            enable_tracking: true,
            show_trajectory: trajectoryToggle.checked,
            threshold: parseFloat(thresholdRange.value) / 100,
            view_mode: currentViewMode
        };
        
        socket.send(JSON.stringify(payload));
    }

    // --- LÓGICA DE SELEÇÃO DE MODO DE FEED ---
    function updateFeedViewMode() {
        const selectedMode = document.querySelector('input[name="video-view-mode"]:checked').value;
        currentViewMode = selectedMode;

        // Atualiza títulos e badges dinamicamente no painel do vídeo
        if (selectedMode === "rgb") {
            mainStreamIcon.textContent = "📷";
            mainStreamTitleText.textContent = "Stream Colorido (RGB)";
            mainStreamBadge.style.display = "none";
        } else if (selectedMode === "depth") {
            mainStreamIcon.textContent = "🌌";
            mainStreamTitleText.textContent = "Mapa de Profundidade (Depth Map)";
            mainStreamBadge.style.display = "none";
        } else if (selectedMode === "motion") {
            mainStreamIcon.textContent = "🌊";
            mainStreamTitleText.textContent = "Mapa de Movimento (Frame Diff)";
            mainStreamBadge.style.display = "inline-block";
            mainStreamBadge.textContent = "CV";
            mainStreamBadge.className = "stream-badge badge-purple";
        }

        // Notifica o backend sobre a mudança do feed para otimização de processamento
        sendSettings();
    }

    // --- BIND DE EVENT LISTENERS ---
    sourceSelect.addEventListener("change", function(e) {
        updateVideoContainerVisibility();
        if (sourceSelect.value === "video") {
            const fileInput = document.getElementById("video-file-input");
            if (fileInput) {
                fileInput.value = "";
                fileInput.click();
            }
        } else {
            lastValidSource = sourceSelect.value;
            sendSettings();
        }
    });

    const btnChooseVideo = document.getElementById("btn-choose-video");
    if (btnChooseVideo) {
        btnChooseVideo.addEventListener("click", function() {
            const fileInput = document.getElementById("video-file-input");
            if (fileInput) {
                fileInput.value = "";
                fileInput.click();
            }
        });
    }

    const videoFileInput = document.getElementById("video-file-input");
    if (videoFileInput) {
        videoFileInput.addEventListener("change", function(e) {
            if (videoFileInput.files.length > 0) {
                const file = videoFileInput.files[0];
                const fileNameDiv = document.getElementById("video-file-name");
                
                if (btnChooseVideo) {
                    btnChooseVideo.disabled = true;
                    btnChooseVideo.innerHTML = `<span>⏳</span> Enviando (0%)...`;
                }
                if (fileNameDiv) {
                    fileNameDiv.textContent = file.name;
                    fileNameDiv.style.color = "#a0a0a0";
                }
                
                sourceSelect.disabled = true;
                
                const formData = new FormData();
                formData.append("file", file);
                
                const xhr = new XMLHttpRequest();
                xhr.open("POST", "/upload_video", true);
                
                xhr.upload.onprogress = function(progressEvent) {
                    if (progressEvent.lengthComputable) {
                        const percentComplete = Math.round((progressEvent.loaded / progressEvent.total) * 100);
                        if (btnChooseVideo) {
                            btnChooseVideo.innerHTML = `<span>⏳</span> Enviando (${percentComplete}%)...`;
                        }
                    }
                };
                
                xhr.onload = function() {
                    sourceSelect.disabled = false;
                    if (btnChooseVideo) {
                        btnChooseVideo.disabled = false;
                        btnChooseVideo.innerHTML = `<span>📁</span> Escolher Arquivo de Vídeo`;
                    }
                    if (xhr.status === 200) {
                        try {
                            const data = JSON.parse(xhr.responseText);
                            if (data.success) {
                                console.log("[UPLOAD] Vídeo enviado com sucesso:", data.video_path);
                                lastValidSource = "video";
                                if (fileNameDiv) {
                                    fileNameDiv.textContent = `Ativo: ${data.filename}`;
                                    fileNameDiv.style.color = "#00e676";
                                }
                                
                                if (socket && socket.readyState === WebSocket.OPEN) {
                                    saveSettings();
                                    const payload = {
                                        action: "update_settings",
                                        source: "video",
                                        video_file_path: data.video_path,
                                        camera_resolution: cameraResolutionSelect.value,
                                        enable_yolo: yoloToggle.checked,
                                        yolo_model: yoloModelSelect.value,
                                        enable_face_rec: faceRecToggle.checked,
                                        enable_tracking: true,
                                        show_trajectory: trajectoryToggle.checked,
                                        threshold: parseFloat(thresholdRange.value) / 100,
                                        view_mode: currentViewMode
                                    };
                                    socket.send(JSON.stringify(payload));
                                }
                            } else {
                                alert("Erro ao carregar o vídeo: " + data.error);
                                sourceSelect.value = lastValidSource;
                                updateVideoContainerVisibility();
                            }
                        } catch (err) {
                            alert("Erro ao ler resposta do servidor.");
                            sourceSelect.value = lastValidSource;
                            updateVideoContainerVisibility();
                        }
                    } else {
                        alert("Erro no upload do arquivo.");
                        sourceSelect.value = lastValidSource;
                        updateVideoContainerVisibility();
                    }
                };
                
                xhr.onerror = function() {
                    sourceSelect.disabled = false;
                    if (btnChooseVideo) {
                        btnChooseVideo.disabled = false;
                        btnChooseVideo.innerHTML = `<span>📁</span> Escolher Arquivo de Vídeo`;
                    }
                    alert("Erro de conexão ao fazer upload.");
                    sourceSelect.value = lastValidSource;
                    updateVideoContainerVisibility();
                };
                
                xhr.send(formData);
            } else {
                sourceSelect.value = lastValidSource;
                updateVideoContainerVisibility();
            }
        });
        
        videoFileInput.addEventListener("cancel", function(e) {
            sourceSelect.value = lastValidSource;
            updateVideoContainerVisibility();
        });
    }
    cameraResolutionSelect.addEventListener("change", function() {
        adjustSelectWidth();
        sendSettings();
    });
    yoloToggle.addEventListener("change", sendSettings);
    yoloModelSelect.addEventListener("change", sendSettings);
    faceRecToggle.addEventListener("change", sendSettings);
    trackingToggle.addEventListener("change", sendSettings);
    trajectoryToggle.addEventListener("change", sendSettings);
    
    thresholdRange.addEventListener("input", function() {
        thresholdDisplay.textContent = `${this.value}%`;
    });
    
    thresholdRange.addEventListener("change", sendSettings);

    document.querySelectorAll('input[name="video-view-mode"]').forEach(radio => {
        radio.addEventListener("change", updateFeedViewMode);
    });

    // Novos listeners para o Radar
    radarRangeSelect.addEventListener("change", function() {
        maxRadarRange = parseFloat(this.value);
        saveSettings();
    });
    
    radarFovToggle.addEventListener("change", function() {
        showFovCone = this.checked;
        saveSettings();
    });

    // Inicialização automática e layout inicial
    loadSavedSettings();
    updateFeedViewMode();
    connectWebSocket();
    window.addEventListener("load", adjustSelectWidth);

})();
