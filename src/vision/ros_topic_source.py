#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import numpy as np
import cv2
from typing import Tuple, Optional
from .interfaces import FrameSource

# Tentar importar ROS 2 de forma resiliente
ROS2_AVAILABLE = False
try:
    import rclpy
    from sensor_msgs.msg import Image, CameraInfo
    ROS2_AVAILABLE = True
except ImportError:
    pass

class RosTopicSource(FrameSource):
    """
    Fonte de quadros baseada em tópicos ativos do ROS 2.
    Assina tópicos de Imagem e Profundidade publicados por drivers como o realsense2_camera.
    """
    
    def __init__(self, node, color_topic: str = '/camera/camera/color/image_raw', depth_topic: str = '/camera/camera/aligned_depth_to_color/image_raw'):
        if not ROS2_AVAILABLE:
            raise RuntimeError("ROS 2 (rclpy/sensor_msgs) não está disponível no ambiente atual.")
            
        self.node = node
        self.color_topic = color_topic
        self.depth_topic = depth_topic
        
        self.last_color_frame = None
        self.last_depth_frame = None
        self.last_depth_colormap = None
        
        # Padrões iniciais de intrínsecos (serão atualizados dinamicamente pelo camera_info se disponível)
        self.fx = 525.0
        self.fy = 525.0
        self.ppx = 320.0
        self.ppy = 240.0
        
        self.width = 640
        self.height = 480
        
        # Inicializar os assinantes (Subscribers)
        self.color_sub = self.node.create_subscription(
            Image,
            self.color_topic,
            self.color_callback,
            10
        )
        self.depth_sub = self.node.create_subscription(
            Image,
            self.depth_topic,
            self.depth_callback,
            10
        )
        
        # Assinar informações intrínsecas da câmera
        info_topic = self.color_topic.replace('image_raw', 'camera_info')
        self.info_sub = self.node.create_subscription(
            CameraInfo,
            info_topic,
            self.info_callback,
            10
        )
        
        self.node.get_logger().info(f"[ROS TOPIC] Assinaturas criadas nos tópicos: {self.color_topic} e {self.depth_topic}")

    def color_callback(self, msg: Image) -> None:
        try:
            self.width = msg.width
            self.height = msg.height
            
            # Conversão manual resiliente sem depender estritamente de cv_bridge
            try:
                from cv_bridge import CvBridge
                bridge = CvBridge()
                self.last_color_frame = bridge.imgmsg_to_cv2(msg, "bgr8")
            except Exception:
                # Fallback manual em caso de erro/ausência do cv_bridge
                im = np.frombuffer(msg.data, dtype=np.uint8).reshape((msg.height, msg.width, 3))
                if msg.encoding == "rgb8":
                    self.last_color_frame = cv2.cvtColor(im, cv2.COLOR_RGB2BGR)
                else:
                    self.last_color_frame = im
        except Exception as e:
            self.node.get_logger().error(f"[ROS TOPIC] Erro ao converter imagem colorida: {e}")

    def depth_callback(self, msg: Image) -> None:
        try:
            try:
                from cv_bridge import CvBridge
                bridge = CvBridge()
                self.last_depth_frame = bridge.imgmsg_to_cv2(msg, "16UC1")
            except Exception:
                # Fallback manual em caso de erro/ausência do cv_bridge
                if msg.encoding in ["16UC1", "mono16"]:
                    self.last_depth_frame = np.frombuffer(msg.data, dtype=np.uint16).reshape((msg.height, msg.width))
                elif msg.encoding == "32FC1":
                    # Profundidade em metros (float32): converter para milímetros (uint16)
                    depth_f32 = np.frombuffer(msg.data, dtype=np.float32).reshape((msg.height, msg.width))
                    self.last_depth_frame = (depth_f32 * 1000.0).astype(np.uint16)
                    
            if self.last_depth_frame is not None:
                # Gerar o colormap para visualização do radar/dashboard
                # Limitamos escala para 0 a 10 metros (0 a 10000 milímetros)
                depth_scaled = cv2.convertScaleAbs(self.last_depth_frame, alpha=255.0 / 10000.0)
                self.last_depth_colormap = cv2.applyColorMap(depth_scaled, cv2.COLORMAP_JET)
        except Exception as e:
            self.node.get_logger().error(f"[ROS TOPIC] Erro ao converter imagem de profundidade: {e}")

    def info_callback(self, msg: CameraInfo) -> None:
        # A matriz K é organizada como: [fx, 0, ppx, 0, fy, ppy, 0, 0, 1]
        if len(msg.k) >= 6:
            self.fx = float(msg.k[0])
            self.ppx = float(msg.k[2])
            self.fy = float(msg.k[4])
            self.ppy = float(msg.k[5])

    def read_frames(self) -> Tuple[bool, Optional[np.ndarray], Optional[np.ndarray]]:
        if self.last_color_frame is None:
            return False, None, None
        return True, self.last_color_frame, self.last_depth_frame

    def get_distance_at(self, x: int, y: int) -> float:
        if self.last_depth_frame is None:
            return 0.0
        try:
            h, w = self.last_depth_frame.shape
            if 0 <= x < w and 0 <= y < h:
                # O valor padrão da RealSense em 16UC1 é em milímetros
                depth_val = float(self.last_depth_frame[y, x])
                return depth_val * 0.001  # Converter para metros
            return 0.0
        except Exception:
            return 0.0

    def get_depth_colormap(self) -> Optional[np.ndarray]:
        return self.last_depth_colormap

    def get_intrinsics(self) -> Tuple[float, float, float, float]:
        return self.fx, self.fy, self.ppx, self.ppy

    def release(self) -> None:
        # Tópicos são gerenciados pelo rclpy, nenhuma liberação física de recurso é necessária
        self.last_color_frame = None
        self.last_depth_frame = None
        self.last_depth_colormap = None
