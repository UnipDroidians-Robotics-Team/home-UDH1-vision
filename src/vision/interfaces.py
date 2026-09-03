#!/usr/bin/env python3
# -*- coding: utf-8 -*-

from abc import ABC, abstractmethod
from typing import Tuple, Optional, Any
import numpy as np

class FrameSource(ABC):
    """
    Interface abstrata para fontes de quadros (Color + Depth).
    Permite ler de câmeras RealSense físicas, webcams comuns ou arquivos de vídeo.
    """
    
    @abstractmethod
    def read_frames(self) -> Tuple[bool, Optional[np.ndarray], Optional[np.ndarray]]:
        """
        Lê e retorna o próximo par de quadros (Colorido, Profundidade).
        
        Returns:
            Tuple[bool, Optional[np.ndarray], Optional[np.ndarray]]: 
                (Sucesso na leitura, Frame BGR OpenCV, Frame de profundidade bruto uint16)
        """
        pass
        
    @abstractmethod
    def get_distance_at(self, x: int, y: int) -> float:
        """
        Mede a distância em metros no pixel correspondente (x, y).
        
        Args:
            x (int): Coordenada X do pixel.
            y (int): Coordenada Y do pixel.
            
        Returns:
            float: Distância física real em metros. Retorna 0.0 se for inválida ou indisponível.
        """
        pass
        
    @abstractmethod
    def get_depth_colormap(self) -> Optional[np.ndarray]:
        """
        Retorna o mapa de profundidade colorido (colormap) para renderização gráfica.
        
        Returns:
            Optional[np.ndarray]: Imagem BGR correspondente ao mapa de calor de profundidade.
        """
        pass

    @abstractmethod
    def get_intrinsics(self) -> Tuple[float, float, float, float]:
        """
        Retorna os parâmetros intrínsecos da câmera (focal_x, focal_y, center_x, center_y).
        
        Returns:
            Tuple[float, float, float, float]: (fx, fy, ppx, ppy)
        """
        pass

    def get_depth_scale(self) -> float:
        """
        Fator que converte o valor bruto de profundidade em METROS.

        NAO e abstrato de proposito: o padrao 0.001 (milimetros) vale para a
        maioria das fontes. A RealSense sobrescreve com o valor real do sensor,
        que varia por modelo e por modo - assumir 0.001 nela daria nuvem com
        escala errada, e um erro de escala em obstaculo e perigoso.
        """
        return 0.001

    @abstractmethod
    def release(self) -> None:
        """
        Libera os recursos de captura de hardware ou arquivos de vídeo.
        """
        pass


class PerceptionEngine(ABC):
    """
    Interface abstrata para motores de inferência e análise de visão.
    """
    
    @abstractmethod
    def process(self, color_frame: np.ndarray, depth_frame: Optional[np.ndarray], source: FrameSource, tracking_enabled: bool = True) -> Any:
        """
        Processa a imagem e executa inferências de IA (objetos, cores, distância).
        
        Args:
            color_frame (np.ndarray): Quadro colorido BGR de entrada.
            depth_frame (Optional[np.ndarray]): Quadro de profundidade alinhado de entrada.
            source (FrameSource): Referência da fonte para consulta de distâncias.
            
        Returns:
            Any: Dados brutos ou estruturados da inferência.
        """
        pass
        
    @abstractmethod
    def draw_overlay(self, color_frame: np.ndarray, results: Any) -> np.ndarray:
        """
        Desenha overlays gráficos (bounding boxes, textos) no frame colorido.
        
        Args:
            color_frame (np.ndarray): Quadro colorido original.
            results (Any): Resultados da inferência gerados pelo process().
            
        Returns:
            np.ndarray: Quadro com anotações visuais aplicadas.
        """
        pass
