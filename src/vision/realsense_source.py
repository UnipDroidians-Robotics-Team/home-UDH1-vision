#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import numpy as np
import cv2
from typing import Tuple, Optional
from .interfaces import FrameSource

# Tentar importar o pyrealsense2 de forma resiliente
REALSENSE_AVAILABLE = False
try:
    import pyrealsense2 as rs
    REALSENSE_AVAILABLE = True
except ImportError:
    pass

class RealsenseSource(FrameSource):
    """
    Fonte de captura real baseada no hardware Intel RealSense.
    Usa o SDK pyrealsense2 para obter imagens alinhadas de Cor e Profundidade.
    """
    
    def __init__(self, width: int = 640, height: int = 480, fps: int = 30):
        if not REALSENSE_AVAILABLE:
            raise RuntimeError(
                "pyrealsense2 não está instalado ou não pôde ser carregado. "
                "Certifique-se de que a biblioteca está instalada (pip install pyrealsense2)."
            )
            
        self.width = width
        self.height = height
        self.fps = fps
        
        self.pipeline = None
        self.align = None
        self.colorizer = None
        self.depth_scale = 0.0
        self.last_aligned_depth_frame = None
        self.last_depth_colormap = None
        
        # Padrões iniciais de intrínsecos (serão substituídos dinamicamente pelo hardware)
        self.fx = 525.0
        self.fy = 525.0
        self.ppx = 320.0
        self.ppy = 240.0
        
        self.init_camera()
        
    def init_camera(self) -> None:
        """Inicializa a câmera RealSense e inicia o pipeline."""
        try:
            self.pipeline = rs.pipeline()
            config = rs.config()
            
            # Ativa os streams coloridos e de profundidade nas resoluções desejadas
            config.enable_stream(rs.stream.depth, self.width, self.height, rs.format.z16, self.fps)
            config.enable_stream(rs.stream.color, self.width, self.height, rs.format.bgr8, self.fps)
            
            # Inicia o pipeline
            profile = self.pipeline.start(config)
            
            # Obtém a escala do sensor de profundidade
            depth_sensor = profile.get_device().first_depth_sensor()
            self.depth_scale = depth_sensor.get_depth_scale()
            
            # Obtém os parâmetros intrínsecos reais da lente da câmera ativa (ex: D457)
            color_stream = profile.get_stream(rs.stream.color).as_video_stream_profile()
            intrinsics = color_stream.get_intrinsics()
            self.fx = float(intrinsics.fx)
            self.fy = float(intrinsics.fy)
            self.ppx = float(intrinsics.ppx)
            self.ppy = float(intrinsics.ppy)
            
            # Cria o objeto de alinhamento (alinhar profundidade para imagem colorida)
            align_to = rs.stream.color
            self.align = rs.align(align_to)
            
            # Colorizador para o mapa de profundidade
            self.colorizer = rs.colorizer()
            
            print(f"[REAL SENSE] Câmera D457 conectada com sucesso! Escala de Profundidade: {self.depth_scale:.6f}m")
            print(f"[REAL SENSE] Intrínsecos ópticos ativos: fx={self.fx:.2f}, fy={self.fy:.2f}, cx={self.ppx:.2f}, cy={self.ppy:.2f}")
            
        except Exception as e:
            self.pipeline = None
            raise RuntimeError(f"Erro ao inicializar câmera RealSense física: {e}")
            
    def get_intrinsics(self) -> Tuple[float, float, float, float]:
        """Retorna os parâmetros intrínsecos (fx, fy, cx, cy) obtidos do hardware."""
        return self.fx, self.fy, self.ppx, self.ppy
            
    def get_depth_scale(self) -> float:
        """Escala real informada pelo sensor (D457 tipicamente 0.001, mas nao garantido)."""
        return self.depth_scale if self.depth_scale else 0.001

    def read_frames(self) -> Tuple[bool, Optional[np.ndarray], Optional[np.ndarray]]:
        """Lê os quadros alinhados da câmera."""
        if self.pipeline is None:
            return False, None, None
            
        try:
            # Espera pelos quadros (timeout padrão de 5 segundos)
            frames = self.pipeline.wait_for_frames()
            
            # Alinha os quadros
            aligned_frames = self.align.process(frames)
            
            # Obtém os quadros alinhados
            aligned_depth_frame = aligned_frames.get_depth_frame()
            color_frame = aligned_frames.get_color_frame()
            
            if not aligned_depth_frame or not color_frame:
                return False, None, None
                
            # Salva o frame de profundidade bruto para consultas de distância
            self.last_aligned_depth_frame = aligned_depth_frame
            
            # Converte para numpy arrays do OpenCV
            color_image = np.asanyarray(color_frame.get_data())
            depth_image = np.asanyarray(aligned_depth_frame.get_data())
            
            # Gera a representação colorida do mapa de profundidade
            colorized_depth = self.colorizer.colorize(aligned_depth_frame)
            self.last_depth_colormap = np.asanyarray(colorized_depth.get_data())
            
            return True, color_image, depth_image
            
        except Exception as e:
            print(f"[REAL SENSE] Erro ao capturar frames: {e}")
            return False, None, None
            
    def get_distance_at(self, x: int, y: int) -> float:
        """Obtém a distância exata em metros a partir do quadro de profundidade alinhado."""
        if self.last_aligned_depth_frame is None:
            return 0.0
            
        try:
            # Validação de limites do pixel
            if 0 <= x < self.width and 0 <= y < self.height:
                # O SDK calcula a distância em metros automaticamente aplicando a escala do sensor
                return float(self.last_aligned_depth_frame.get_distance(x, y))
            return 0.0
        except Exception:
            return 0.0
            
    def get_depth_colormap(self) -> Optional[np.ndarray]:
        """Retorna a última imagem de calor de profundidade renderizada."""
        return self.last_depth_colormap
        
    def release(self) -> None:
        """Libera o hardware da câmera."""
        if self.pipeline is not None:
            try:
                self.pipeline.stop()
                print("[REAL SENSE] Pipeline finalizado e recursos liberados.")
            except Exception as e:
                print(f"[REAL SENSE] Erro ao finalizar pipeline: {e}")
            finally:
                self.pipeline = None
                self.last_aligned_depth_frame = None
                self.last_depth_colormap = None
