#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import cv2
import numpy as np
import os
from typing import Tuple, Optional, Union
from .interfaces import FrameSource

class FallbackSource(FrameSource):
    """
    Fonte de captura alternativa para quando a RealSense não está conectada.
    Suporta webcams USB comuns ou arquivos de vídeo locais (.mp4).
    Simula o mapa de profundidade e estimativa de distâncias para testes locais.
    """
    
    def __init__(self, source_input: Union[int, str] = 0, width: int = 640, height: int = 480, allow_synthetic: bool = False):
        self.source_input = source_input
        self.width = width
        self.height = height
        self.allow_synthetic = allow_synthetic
        
        self.cap = None
        self.last_frame = None
        self.last_depth_colormap = None
        self.last_depth_raw = None
        self.is_synthetic = False
        self.synthetic_time = 0.0
        self._synthetic_detections = []
        
        self.init_capture()
        
    def init_capture(self) -> None:
        """Inicializa o OpenCV VideoCapture com suporte multi-backend e validação de frames."""
        import sys
        import time
        
        # Se for um caminho de vídeo, verifica se o arquivo existe
        if isinstance(self.source_input, str):
            if not os.path.exists(self.source_input):
                print(f"[FALLBACK] Arquivo de vídeo não encontrado: {self.source_input}.")
                if self.allow_synthetic:
                    print("[FALLBACK] Ativando modo de simulação sintética pois allow_synthetic=True.")
                    self.is_synthetic = True
                    return
                else:
                    print("[FALLBACK] Usando webcam padrão (0) pois allow_synthetic=False.")
                    self.source_input = 0
                
        # Caso seja índice numérico (câmera física)
        if isinstance(self.source_input, int):
            backends_to_try = []
            if sys.platform == "win32":
                backends_to_try = [
                    ("DSHOW", cv2.CAP_DSHOW),
                    ("PADRAO/MSMF", None)
                ]
            else:
                backends_to_try = [
                    ("V4L2", cv2.CAP_V4L2),
                    ("PADRAO", None)
                ]
                
            for name, backend_flag in backends_to_try:
                print(f"[FALLBACK] Tentando inicializar câmera {self.source_input} com backend {name}...")
                if backend_flag is not None:
                    self.cap = cv2.VideoCapture(self.source_input, backend_flag)
                else:
                    self.cap = cv2.VideoCapture(self.source_input)
                    
                if self.cap.isOpened():
                    # Configura a resolução desejada antes de ler os frames
                    if self.width and self.height:
                        self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, self.width)
                        self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self.height)
                        
                    # Warm-up e teste de leitura real de frame
                    frame_ok = False
                    for attempt in range(12):  # Tenta até 12 frames de warm-up
                        ret, test_frame = self.cap.read()
                        if ret and test_frame is not None:
                            frame_ok = True
                            actual_w = int(self.cap.get(cv2.CAP_PROP_FRAME_WIDTH))
                            actual_h = int(self.cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
                            print(f"[FALLBACK] Sucesso com backend {name}! Resolução obtida: {actual_w}x{actual_h}. Câmera respondeu no attempt {attempt+1}.")
                            break
                        time.sleep(0.1)
                        
                    if frame_ok:
                        # Tudo certo, podemos usar este backend
                        break
                    else:
                        print(f"[FALLBACK] Backend {name} abriu, mas falhou ao ler frames após warm-up. Liberando...")
                        self.cap.release()
                        self.cap = None
                else:
                    print(f"[FALLBACK] Backend {name} falhou ao abrir.")
                    self.cap = None
                    
            if self.cap is None or not self.cap.isOpened():
                print(f"[FALLBACK] Erro crítico: Todos os backends falharam para a câmera {self.source_input}.")
                if self.allow_synthetic:
                    print("[FALLBACK] Entrando automaticamente no MODO SIMULAÇÃO SINTÉTICA (Geração de quadros virtuais).")
                    self.is_synthetic = True
                else:
                    print("[FALLBACK] Não será ativado o modo de simulação sintética para fontes físicas.")
                    self.is_synthetic = False
        else:
            # Caso seja arquivo de vídeo
            self.cap = cv2.VideoCapture(self.source_input)
            if not self.cap.isOpened():
                print(f"[FALLBACK] Erro ao abrir arquivo de vídeo: {self.source_input}")
                if self.allow_synthetic:
                    print("[FALLBACK] Entrando automaticamente no MODO SIMULAÇÃO SINTÉTICA (Geração de quadros virtuais).")
                    self.is_synthetic = True
                else:
                    self.is_synthetic = False
            else:
                print(f"[FALLBACK] Arquivo de vídeo aberto com sucesso: {self.source_input}")

    def generate_synthetic_frames(self) -> Tuple[bool, Optional[np.ndarray], Optional[np.ndarray]]:
        """Gera frames coloridos e mapa de profundidade simulados dinamicamente."""
        try:
            # Cor de fundo: cinza escuro azulado
            frame = np.ones((self.height, self.width, 3), dtype=np.uint8) * 18
            
            # Desenhar grade de radar futurista
            grid_size = 40
            for x in range(0, self.width, grid_size):
                cv2.line(frame, (x, 0), (x, self.height), (35, 35, 25), 1)
            for y in range(0, self.height, grid_size):
                cv2.line(frame, (0, y), (self.width, y), (35, 35, 25), 1)
                
            # HUD Centro
            cx, cy = self.width // 2, self.height // 2
            cv2.drawMarker(frame, (cx, cy), (0, 180, 180), cv2.MARKER_CROSS, 20, 1)
            
            # Atualiza o tempo para as trajetórias dos alvos
            self.synthetic_time += 0.05
            t = self.synthetic_time
            
            # Inicializa o mapa de profundidade
            # Fundo tem gradiente vertical (longe em cima, perto embaixo)
            depth_simulated = np.zeros((self.height, self.width), dtype=np.uint8)
            for y in range(self.height):
                # Gradiente de 200 (longe) no topo a 50 (perto) embaixo
                val = int(200 - (y / self.height) * 150)
                depth_simulated[y, :] = val
                
            self._synthetic_detections = []
            
            # --- ALVO 1: Robô (Obstáculo) ---
            # Movimento circular suave
            r_path = 120
            x1_center = int(cx + r_path * np.cos(t * 0.5))
            y1_center = int(cy + 60 * np.sin(t * 0.5))
            
            w, h = 80, 80
            bx1, by1 = x1_center - w//2, y1_center - h//2
            bx2, by2 = x1_center + w//2, y1_center + h//2
            
            bx1, bx2 = max(0, bx1), min(self.width, bx2)
            by1, by2 = max(0, by1), min(self.height, by2)
            
            cv2.rectangle(frame, (bx1, by1), (bx2, by2), (0, 255, 255), 2)
            cv2.putText(frame, "OBSTACLE (ROBOT)", (bx1, by1 - 8), cv2.FONT_HERSHEY_SIMPLEX, 0.4, (0, 255, 255), 1, cv2.LINE_AA)
            
            # Calcular distância 3D
            # Distância em Z varia de 1.5m a 4.5m
            z1 = float(3.0 + 1.5 * np.sin(t * 0.5))
            fx, fy, ppx, ppy = self.get_intrinsics()
            x1_sp = (x1_center - ppx) * z1 / fx
            y1_sp = (ppy - y1_center) * z1 / fy
            bearing1 = float(np.arctan2(x1_sp, z1) * (180.0 / np.pi))
            
            self._synthetic_detections.append({
                "class": "robot_target",
                "class_id": 99,
                "confidence": 0.89,
                "box": [bx1, by1, bx2, by2],
                "center": [x1_center, y1_center],
                "color": "yellow",
                "distance": round(z1, 2),
                "x_spatial": round(x1_sp, 2),
                "y_spatial": round(y1_sp, 2),
                "z_spatial": round(z1, 2),
                "bearing": round(bearing1, 1)
            })
            
            # Pintar no mapa de profundidade
            # Z1 varia de 1.5 a 4.5. Mapeamos Z de 0m a 6m para valores de brilho 255 a 0
            depth_val1 = int(max(0, min(255, (1.0 - (z1 / 6.0)) * 255)))
            cv2.circle(depth_simulated, (x1_center, y1_center), 40, depth_val1, -1)
            
            # --- ALVO 2: Humano (Rosto) ---
            # Movimento em formato 8 (lemniscata)
            x2_center = int(cx + 160 * np.sin(t * 0.8))
            y2_center = int(cy + 80 * np.sin(t * 0.4) * np.cos(t * 0.4))
            
            w2, h2 = 60, 65
            cx2_1, cy2_1 = x2_center - w2//2, y2_center - h2//2
            cx2_2, cy2_2 = x2_center + w2//2, y2_center + h2//2
            
            cx2_1, cx2_2 = max(0, cx2_1), min(self.width, cx2_2)
            cy2_1, cy2_2 = max(0, cy2_1), min(self.height, cy2_2)
            
            cv2.rectangle(frame, (cx2_1, cy2_1), (cx2_2, cy2_2), (0, 255, 0), 2)
            cv2.putText(frame, "HUMAN FACE", (cx2_1, cy2_1 - 8), cv2.FONT_HERSHEY_SIMPLEX, 0.4, (0, 255, 0), 1, cv2.LINE_AA)
            
            # Distância em Z do Alvo 2 varia de 1.0m a 3.0m
            z2 = float(2.0 + 1.0 * np.cos(t * 0.8))
            x2_sp = (x2_center - ppx) * z2 / fx
            y2_sp = (ppy - y2_center) * z2 / fy
            bearing2 = float(np.arctan2(x2_sp, z2) * (180.0 / np.pi))
            
            self._synthetic_detections.append({
                "class": "face_target",
                "class_id": 98,
                "confidence": 0.94,
                "box": [cx2_1, cy2_1, cx2_2, cy2_2],
                "center": [x2_center, y2_center],
                "color": "green",
                "distance": round(z2, 2),
                "x_spatial": round(x2_sp, 2),
                "y_spatial": round(y2_sp, 2),
                "z_spatial": round(z2, 2),
                "bearing": round(bearing2, 1)
            })
            
            depth_val2 = int(max(0, min(255, (1.0 - (z2 / 6.0)) * 255)))
            cv2.circle(depth_simulated, (x2_center, y2_center), 30, depth_val2, -1)
            
            # Aplicar blur suave no mapa de profundidade
            depth_simulated = cv2.GaussianBlur(depth_simulated, (15, 15), 0)
            
            # Salva o mapa de profundidade raw em Z16 (multiplica por 40 para escala de 10m)
            self.last_depth_raw = (depth_simulated.astype(np.uint16) * 40)
            
            # Colormap do mapa de profundidade
            self.last_depth_colormap = cv2.applyColorMap(depth_simulated, cv2.COLORMAP_JET)
            
            # Marca d'água de simulação
            cv2.putText(frame, "SIMULATOR ACTIVE (NO CAMERA)", (15, 30), 
                        cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 165, 255), 1, cv2.LINE_AA)
            
            self.last_frame = frame
            return True, self.last_frame, self.last_depth_raw
        except Exception as e:
            print(f"[FALLBACK] Erro ao gerar frames sintéticos: {e}")
            return False, None, None

    def read_frames(self) -> Tuple[bool, Optional[np.ndarray], Optional[np.ndarray]]:
        """Lê os quadros e simula o mapa de profundidade com tratamento robusto de erros."""
        try:
            if self.is_synthetic:
                return self.generate_synthetic_frames()
                
            if self.cap is None or not self.cap.isOpened():
                if self.allow_synthetic:
                    self.is_synthetic = True
                    return self.generate_synthetic_frames()
                else:
                    return False, None, None
                
            ret, frame = self.cap.read()
            
            # Reinicia o vídeo em loop se chegar ao fim
            if not ret and isinstance(self.source_input, str):
                self.cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                ret, frame = self.cap.read()
                
            if not ret or frame is None:
                if self.allow_synthetic:
                    # Entra no modo sintético se o vídeo/camera sumir no meio da execução
                    print("[FALLBACK] Falha de leitura contínua. Iniciando simulação sintética de segurança.")
                    self.is_synthetic = True
                    return self.generate_synthetic_frames()
                else:
                    print("[FALLBACK] Falha de leitura da câmera física.")
                    return False, None, None
                
            # Garante a resolução correta
            if frame.shape[1] != self.width or frame.shape[0] != self.height:
                frame = cv2.resize(frame, (self.width, self.height))
                
            self.last_frame = frame
            
            # --- SIMULAÇÃO DE MAPA DE PROFUNDIDADE ---
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            blurred = cv2.GaussianBlur(gray, (7, 7), 0)
            
            y_indices = np.linspace(0.2, 1.0, self.height)
            y_gradient = np.tile(y_indices, (self.width, 1)).T
            
            depth_simulated = (blurred.astype(float) / 255.0) * 0.4 + y_gradient * 0.6
            depth_simulated = np.clip(depth_simulated * 255, 0, 255).astype(np.uint8)
            
            self.last_depth_raw = (depth_simulated.astype(np.uint16) * 40)
            self.last_depth_colormap = cv2.applyColorMap(depth_simulated, cv2.COLORMAP_JET)
            
            return True, self.last_frame, self.last_depth_raw
        except Exception as e:
            print(f"[FALLBACK] Erro crítico ao ler/processar frames da câmera: {e}")
            if self.allow_synthetic:
                self.is_synthetic = True
                return self.generate_synthetic_frames()
            else:
                return False, None, None
        
    def get_distance_at(self, x: int, y: int) -> float:
        """Retorna uma distância simulada em metros para a coordenada (x, y)."""
        if self.last_depth_raw is None:
            return 0.0
            
        try:
            if 0 <= x < self.width and 0 <= y < self.height:
                # O valor raw varia de 0 a ~10200 (equivalente a 0 a 10.2 metros)
                raw_val = float(self.last_depth_raw[y, x])
                # Converter para metros (escala típica RealSense de 0.001)
                dist = raw_val * 0.001
                # Limitar valores plausíveis (0.3m a 6m)
                return max(0.3, min(dist, 6.0))
            return 0.0
        except Exception:
            return 0.0
            
    def get_depth_colormap(self) -> Optional[np.ndarray]:
        """Retorna a imagem do colormap de profundidade simulado."""
        return self.last_depth_colormap
        
    def get_intrinsics(self) -> Tuple[float, float, float, float]:
        """Retorna parâmetros intrínsecos simulados padrão (fx, fy, cx, cy) baseado na resolução."""
        return 525.0, 525.0, self.width / 2.0, self.height / 2.0
        
    def release(self) -> None:
        """Libera o objeto de captura de vídeo."""
        if self.cap is not None:
            self.cap.release()
            self.cap = None
            self.last_frame = None
            self.last_depth_colormap = None
            self.last_depth_raw = None
            print("[FALLBACK] Captura de vídeo encerrada.")
