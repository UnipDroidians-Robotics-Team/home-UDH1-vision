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
    
    def __init__(self, source_input: Union[int, str] = 0, width: int = 640, height: int = 480):
        self.source_input = source_input
        self.width = width
        self.height = height
        
        self.cap = None
        self.last_frame = None
        self.last_depth_colormap = None
        self.last_depth_raw = None
        
        self.init_capture()
        
    def init_capture(self) -> None:
        """Inicializa o OpenCV VideoCapture."""
        # Se for um caminho de vídeo, verifica se o arquivo existe
        if isinstance(self.source_input, str):
            if not os.path.exists(self.source_input):
                print(f"[FALLBACK] Arquivo de vídeo não encontrado: {self.source_input}. Usando webcam padrão (0).")
                self.source_input = 0
                
        self.cap = cv2.VideoCapture(self.source_input)
        
        # Tenta definir resolução desejada
        self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, self.width)
        self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self.height)
        
        # Lê a resolução real configurada
        self.width = int(self.cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        self.height = int(self.cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        
        if not self.cap.isOpened():
            print(f"[FALLBACK] Erro ao abrir fonte de captura: {self.source_input}")
        else:
            source_type = "Webcam" if isinstance(self.source_input, int) else "Arquivo de Vídeo"
            print(f"[FALLBACK] Captura iniciada com sucesso ({source_type}: {self.source_input}) @ {self.width}x{self.height}")

    def read_frames(self) -> Tuple[bool, Optional[np.ndarray], Optional[np.ndarray]]:
        """Lê os quadros e simula o mapa de profundidade."""
        if self.cap is None or not self.cap.isOpened():
            return False, None, None
            
        ret, frame = self.cap.read()
        
        # Reinicia o vídeo em loop se chegar ao fim
        if not ret and isinstance(self.source_input, str):
            self.cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
            ret, frame = self.cap.read()
            
        if not ret or frame is None:
            return False, None, None
            
        # Garante a resolução correta
        if frame.shape[1] != self.width or frame.shape[0] != self.height:
            frame = cv2.resize(frame, (self.width, self.height))
            
        self.last_frame = frame
        
        # --- SIMULAÇÃO DE MAPA DE PROFUNDIDADE ---
        # 1. Converter o frame colorido para escala de cinza
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        
        # 2. Suavizar para remover ruído
        blurred = cv2.GaussianBlur(gray, (7, 7), 0)
        
        # 3. Gerar um degradê simulando que as bordas superiores estão mais distantes (teto/horizonte)
        # e as partes inferiores estão mais próximas (chão)
        y_indices = np.linspace(0.2, 1.0, self.height)
        y_gradient = np.tile(y_indices, (self.width, 1)).T
        
        # 4. Mesclar a escala de cinza da imagem com o gradiente vertical e alguma aleatoriedade suave
        depth_simulated = (blurred.astype(float) / 255.0) * 0.4 + y_gradient * 0.6
        depth_simulated = np.clip(depth_simulated * 255, 0, 255).astype(np.uint8)
        
        # Guardar representação crua simulada (Z16)
        # Multiplica por 40 para simular valores de distância até ~10 metros
        self.last_depth_raw = (depth_simulated.astype(np.uint16) * 40)
        
        # 5. Aplicar o Colormap JET (azul=longe, vermelho=perto) ou VIRIDIS
        # Invertemos para que áreas escuras/horizontes pareçam mais distantes (azul) e objetos em foco pareçam vermelhos
        self.last_depth_colormap = cv2.applyColorMap(depth_simulated, cv2.COLORMAP_JET)
        
        return True, self.last_frame, self.last_depth_raw
        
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
