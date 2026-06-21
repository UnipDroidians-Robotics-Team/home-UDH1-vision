#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import sys
import cv2
import numpy as np
from typing import Tuple, Optional
from .interfaces import FrameSource


class ScreenSource(FrameSource):
    """
    Fonte de captura de tela para processar visualmente a área de trabalho.
    Captura APENAS o monitor primário (monitor 1), mesmo em configurações multi-monitor.
    Permite rodar a visão computacional em simuladores, jogos ou janelas abertas.
    """

    def __init__(self, target_width: int = 640, target_height: int = 480):
        self.target_width = target_width
        self.target_height = target_height
        self._backend = None  # "mss" | "pil"

        # Parâmetros intrínsecos simulados semelhantes a uma webcam padrão
        self.fx  = 550.0
        self.fy  = 550.0
        self.ppx = target_width  / 2.0
        self.ppy = target_height / 2.0

        self._init_backend()

    # ------------------------------------------------------------------
    # Inicialização do backend de captura
    # ------------------------------------------------------------------

    def _init_backend(self) -> None:
        """Tenta inicializar o backend mais adequado para o SO atual."""

        # 1. Tenta mss — funciona em Windows, Linux (X11/Wayland) e macOS
        try:
            import mss  # noqa: F401
            self._backend = "mss"
            print("[SCREEN SOURCE] Backend: mss (monitor primário).")
            return
        except ImportError:
            pass

        # 2. Fallback: PIL ImageGrab — funciona bem no Windows
        try:
            from PIL import ImageGrab  # noqa: F401
            self._backend = "pil"
            print("[SCREEN SOURCE] Backend: PIL ImageGrab (monitor primário).")
            return
        except ImportError:
            pass

        print("[SCREEN SOURCE] AVISO: Nenhum backend de captura de tela disponível.")
        print("                Instale com: pip install mss  ou  pip install pillow")

    # ------------------------------------------------------------------
    # Leitura de frames
    # ------------------------------------------------------------------

    def read_frames(self) -> Tuple[bool, Optional[np.ndarray], Optional[np.ndarray]]:
        try:
            frame_bgr = None

            if self._backend == "mss":
                frame_bgr = self._capture_mss()
            elif self._backend == "pil":
                frame_bgr = self._capture_pil()

            if frame_bgr is None:
                return False, None, None

            # Redimensiona para a resolução alvo
            frame_resized = cv2.resize(frame_bgr, (self.target_width, self.target_height))

            # Mapa de profundidade simulado (vazio)
            depth_dummy = np.zeros((self.target_height, self.target_width), dtype=np.uint16)

            return True, frame_resized, depth_dummy

        except Exception as e:
            print(f"[SCREEN SOURCE] Erro ao capturar tela: {e}")
            return False, None, None

    def _capture_mss(self) -> Optional[np.ndarray]:
        """Captura apenas o monitor primário usando mss (monitor index 1)."""
        import mss
        with mss.mss() as sct:
            # monitors[0] = área virtual total (todos os monitores)
            # monitors[1] = monitor primário
            monitor = sct.monitors[1]
            screenshot = sct.grab(monitor)
            # mss retorna BGRA — converte para BGR
            frame = np.array(screenshot)
            return cv2.cvtColor(frame, cv2.COLOR_BGRA2BGR)

    def _capture_pil(self) -> Optional[np.ndarray]:
        """Captura apenas o monitor primário via PIL (all_screens=False)."""
        from PIL import ImageGrab
        # all_screens=False garante captura somente do monitor primário no Windows
        screenshot = ImageGrab.grab(all_screens=False)
        frame_rgb = np.array(screenshot)
        return cv2.cvtColor(frame_rgb, cv2.COLOR_RGB2BGR)

    # ------------------------------------------------------------------
    # Interface FrameSource
    # ------------------------------------------------------------------

    def get_distance_at(self, x: int, y: int) -> float:
        # Sem mapa de profundidade físico — estimativa baseada em tamanho de pixel será usada
        return 0.0

    def get_depth_colormap(self) -> Optional[np.ndarray]:
        colormap = np.zeros((self.target_height, self.target_width, 3), dtype=np.uint8)
        cv2.putText(
            colormap,
            "Sem profundidade (Captura de Tela)",
            (20, self.target_height // 2),
            cv2.FONT_HERSHEY_SIMPLEX, 0.55,
            (0, 229, 255), 1, cv2.LINE_AA
        )
        return colormap

    def get_intrinsics(self) -> Tuple[float, float, float, float]:
        return self.fx, self.fy, self.ppx, self.ppy

    def release(self) -> None:
        pass
