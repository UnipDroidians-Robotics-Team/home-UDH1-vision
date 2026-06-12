#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import os
import cv2
import numpy as np
from typing import Tuple, Optional
from PIL import ImageGrab
from .interfaces import FrameSource

class ScreenSource(FrameSource):
    """
    Fonte de captura de tela para processar visualmente a área de trabalho do Windows.
    Permite rodar a visão computacional em simuladores, jogos ou janelas abertas.
    """
    
    def __init__(self, target_width: int = 640, target_height: int = 480):
        self.target_width = target_width
        self.target_height = target_height
        
        # Parâmetros intrínsecos simulados semelhantes a uma webcam padrão
        self.fx = 550.0
        self.fy = 550.0
        self.ppx = target_width / 2.0
        self.ppy = target_height / 2.0
        
        print("[SCREEN SOURCE] Captura de tela inicializada.")

    def read_frames(self) -> Tuple[bool, Optional[np.ndarray], Optional[np.ndarray]]:
        try:
            # Captura a tela principal do Windows
            screenshot = ImageGrab.grab()
            
            # Converter de PIL Image para Numpy array (RGB -> BGR para OpenCV)
            frame_rgb = np.array(screenshot)
            frame_bgr = cv2.cvtColor(frame_rgb, cv2.COLOR_RGB2BGR)
            
            # Redimensionar para tamanho alvo mantendo aspect ratio ou direto
            frame_resized = cv2.resize(frame_bgr, (self.target_width, self.target_height))
            
            # Mapa de profundidade simulado (nulo/vazio)
            depth_dummy = np.zeros((self.target_height, self.target_width), dtype=np.uint16)
            
            return True, frame_resized, depth_dummy
        except Exception as e:
            print(f"[SCREEN SOURCE] Erro ao capturar tela: {e}")
            return False, None, None

    def get_distance_at(self, x: int, y: int) -> float:
        # Sem mapa de profundidade físico: retorna 0.0 para que a estimativa baseada em pixel seja usada
        return 0.0

    def get_depth_colormap(self) -> Optional[np.ndarray]:
        # Retorna imagem cinza ou azul para o colormap simulado
        colormap = np.zeros((self.target_height, self.target_width, 3), dtype=np.uint8)
        cv2.putText(colormap, "Sem profundidade (Captura de Tela)", (50, self.target_height // 2),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 229, 255), 1, cv2.LINE_AA)
        return colormap

    def get_intrinsics(self) -> Tuple[float, float, float, float]:
        return self.fx, self.fy, self.ppx, self.ppy

    def release(self) -> None:
        pass
