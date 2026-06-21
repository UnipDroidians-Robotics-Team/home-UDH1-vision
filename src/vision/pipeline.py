#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import cv2
import numpy as np
import base64
from typing import Optional
from .interfaces import FrameSource

class VisionPipeline:
    """
    Pipeline que encapsula todo processamento, filtragem e conversão de imagens.
    Garante a separação entre lógica de rede (FastAPI) e processamento de imagem (OpenCV/NumPy).
    """
    
    def __init__(self):
        self._prev_gray: Optional[np.ndarray] = None

    def process_view(
        self, 
        view_mode: str, 
        color_frame: np.ndarray, 
        depth_frame: Optional[np.ndarray], 
        source: FrameSource, 
        annotated_frame: np.ndarray
    ) -> str:
        """
        Gera a string base64 correspondente ao frame de saída de acordo com o modo de visualização.
        """
        result_base64 = ""
        
        if view_mode == "rgb":
            _, color_jpg = cv2.imencode('.jpg', annotated_frame, [cv2.IMWRITE_JPEG_QUALITY, 80])
            color_bytes = color_jpg.tobytes()
            result_base64 = "data:image/jpeg;base64," + base64.b64encode(color_bytes).decode('utf-8')
            
        elif view_mode == "depth":
            depth_colormap = source.get_depth_colormap()
            if depth_colormap is None:
                depth_colormap = np.zeros_like(color_frame)
            _, depth_jpg = cv2.imencode('.jpg', depth_colormap, [cv2.IMWRITE_JPEG_QUALITY, 80])
            depth_bytes = depth_jpg.tobytes()
            result_base64 = "data:image/jpeg;base64," + base64.b64encode(depth_bytes).decode('utf-8')
            
        elif view_mode == "edge":
            gray = cv2.cvtColor(color_frame, cv2.COLOR_BGR2GRAY)
            blurred = cv2.GaussianBlur(gray, (5, 5), 0)
            edges = cv2.Canny(blurred, 40, 120)
            edge_bgr = cv2.cvtColor(edges, cv2.COLOR_GRAY2BGR)
            edge_bgr[edges > 0] = [255, 220, 0]  # Âmbar neon
            _, edge_jpg = cv2.imencode('.jpg', edge_bgr, [cv2.IMWRITE_JPEG_QUALITY, 75])
            edge_bytes = edge_jpg.tobytes()
            result_base64 = "data:image/jpeg;base64," + base64.b64encode(edge_bytes).decode('utf-8')
            self._prev_gray = gray
            
        elif view_mode == "motion":
            gray = cv2.cvtColor(color_frame, cv2.COLOR_BGR2GRAY)
            if self._prev_gray is not None and self._prev_gray.shape == gray.shape:
                diff = cv2.absdiff(self._prev_gray, gray)
                _, motion_mask = cv2.threshold(diff, 20, 255, cv2.THRESH_BINARY)
                kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
                motion_mask = cv2.dilate(motion_mask, kernel, iterations=2)
                motion_bgr = np.zeros_like(color_frame)
                motion_bgr[motion_mask > 0] = [226, 43, 138]  # Magenta neon
                motion_overlay = cv2.addWeighted(color_frame, 0.25, motion_bgr, 0.85, 0)
            else:
                motion_overlay = np.zeros_like(color_frame)
            _, motion_jpg = cv2.imencode('.jpg', motion_overlay, [cv2.IMWRITE_JPEG_QUALITY, 75])
            motion_bytes = motion_jpg.tobytes()
            result_base64 = "data:image/jpeg;base64," + base64.b64encode(motion_bytes).decode('utf-8')
            self._prev_gray = gray

        return result_base64

    def process_view_raw(
        self, 
        view_mode: str, 
        color_frame: np.ndarray, 
        depth_frame: Optional[np.ndarray], 
        source: FrameSource, 
        annotated_frame: np.ndarray
    ) -> bytes:
        """
        Gera os bytes brutos do JPEG correspondente ao frame de saída de acordo com o modo de visualização.
        Evita a codificação em base64 no loop quente de vídeo, economizando CPU e banda de rede.
        """
        img_bytes = b""
        
        if view_mode == "rgb":
            _, color_jpg = cv2.imencode('.jpg', annotated_frame, [cv2.IMWRITE_JPEG_QUALITY, 80])
            img_bytes = color_jpg.tobytes()
            
        elif view_mode == "depth":
            depth_colormap = source.get_depth_colormap()
            if depth_colormap is None:
                depth_colormap = np.zeros_like(color_frame)
            _, depth_jpg = cv2.imencode('.jpg', depth_colormap, [cv2.IMWRITE_JPEG_QUALITY, 80])
            img_bytes = depth_jpg.tobytes()
            
        elif view_mode == "edge":
            gray = cv2.cvtColor(color_frame, cv2.COLOR_BGR2GRAY)
            blurred = cv2.GaussianBlur(gray, (5, 5), 0)
            edges = cv2.Canny(blurred, 40, 120)
            edge_bgr = cv2.cvtColor(edges, cv2.COLOR_GRAY2BGR)
            edge_bgr[edges > 0] = [255, 220, 0]  # Âmbar neon
            _, edge_jpg = cv2.imencode('.jpg', edge_bgr, [cv2.IMWRITE_JPEG_QUALITY, 75])
            img_bytes = edge_jpg.tobytes()
            self._prev_gray = gray
            
        elif view_mode == "motion":
            gray = cv2.cvtColor(color_frame, cv2.COLOR_BGR2GRAY)
            if self._prev_gray is not None and self._prev_gray.shape == gray.shape:
                diff = cv2.absdiff(self._prev_gray, gray)
                _, motion_mask = cv2.threshold(diff, 20, 255, cv2.THRESH_BINARY)
                kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
                motion_mask = cv2.dilate(motion_mask, kernel, iterations=2)
                motion_bgr = np.zeros_like(color_frame)
                motion_bgr[motion_mask > 0] = [226, 43, 138]  # Magenta neon
                motion_overlay = cv2.addWeighted(color_frame, 0.25, motion_bgr, 0.85, 0)
            else:
                motion_overlay = np.zeros_like(color_frame)
            _, motion_jpg = cv2.imencode('.jpg', motion_overlay, [cv2.IMWRITE_JPEG_QUALITY, 75])
            img_bytes = motion_jpg.tobytes()
            self._prev_gray = gray

        return img_bytes
