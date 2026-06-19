#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import rclpy
from rclpy.node import Node
from std_msgs.msg import String
from sensor_msgs.msg import Image
import json
import cv2
import numpy as np
import time

from vision.realsense_source import RealsenseSource, REALSENSE_AVAILABLE
from vision.fallback_source import FallbackSource
from vision.engines import YoloEngine

class DroidiansVisionNode(Node):
    def __init__(self):
        super().__init__('droidians_vision_node')
        
        # Declarar parâmetros do nó
        self.declare_parameter('input_source', 'auto')
        self.declare_parameter('yolo_threshold', 0.45)
        self.declare_parameter('enable_yolo', True)
        self.declare_parameter('enable_face_rec', False)
        self.declare_parameter('loop_rate', 30.0)
        
        # Recuperar parâmetros
        self.source_type = self.get_parameter('input_source').value
        self.yolo_threshold = self.get_parameter('yolo_threshold').value
        self.enable_yolo = self.get_parameter('enable_yolo').value
        self.enable_face_rec = self.get_parameter('enable_face_rec').value
        self.loop_rate = self.get_parameter('loop_rate').value
        
        self.get_logger().info(f"Iniciando nó com fonte={self.source_type}, threshold={self.yolo_threshold}, yolo={self.enable_yolo}, face={self.enable_face_rec}")
        
        # Inicializar motores
        self.yolo_engine = None
        if self.enable_yolo:
            try:
                self.yolo_engine = YoloEngine(threshold=self.yolo_threshold)
                self.get_logger().info("[VISION] YOLOv8 carregado com sucesso.")
            except Exception as e:
                self.get_logger().error(f"[VISION] Falha ao carregar YOLO: {e}")
                
        self.face_engine = None
        if self.enable_face_rec:
            try:
                from vision.face_engine import FaceRecognitionEngine
                self.face_engine = FaceRecognitionEngine()
                self.get_logger().info("[VISION] Motor de Reconhecimento Facial carregado.")
            except Exception as e:
                self.get_logger().error(f"[VISION] Falha ao carregar reconhecimento facial: {e}")
        
        # Inicializar fonte de captura com tratamento robusto (Fallback de Câmera)
        self.active_source = None
        self.is_realsense_active = False
        self.init_source()
        
        # Criar publicadores
        self.detections_pub = self.create_publisher(String, '/droidians/vision/detections', 10)
        self.image_pub = self.create_publisher(Image, '/droidians/vision/image_raw', 10)
        self.depth_pub = self.create_publisher(Image, '/droidians/vision/depth_raw', 10)
        
        # Criar loop de execução periódico
        timer_period = 1.0 / self.loop_rate
        self.timer = self.create_timer(timer_period, self.process_frame)
        self.get_logger().info(f"Nó de visão ativo a {self.loop_rate} Hz.")
        
    def init_source(self):
        source_type = self.source_type
        if source_type == "ros_topic":
            try:
                from vision.ros_topic_source import RosTopicSource
                self.active_source = RosTopicSource(self)
                self.is_realsense_active = True
                self.get_logger().info("[VISION] Fonte ROS Topics (Subscribers) iniciada com sucesso.")
            except Exception as e:
                self.get_logger().error(f"[VISION] Erro ao inicializar fonte ROS Topics: {e}")
                self.get_logger().info("[VISION] Aplicando FallbackSource (Câmera USB comum / Simulação)...")
                self.active_source = FallbackSource(source_input=0)
                self.is_realsense_active = False
        elif source_type == "realsense" or (source_type == "auto" and REALSENSE_AVAILABLE):
            try:
                self.active_source = RealsenseSource()
                self.is_realsense_active = True
                self.get_logger().info("[VISION] Fonte RealSense física iniciada com sucesso.")
            except Exception as e:
                self.get_logger().error(f"[VISION] Erro ao carregar RealSense física: {e}")
                self.get_logger().info("[VISION] Aplicando FallbackSource (Câmera USB comum / Simulação)...")
                self.active_source = FallbackSource(source_input=0)
                self.is_realsense_active = False
        else:
            # Fallback para webcam comum
            self.active_source = FallbackSource(source_input=0)
            self.is_realsense_active = False
            self.get_logger().info(f"[VISION] Fonte padrão (FallbackSource) iniciada (input=0).")
            
    def process_frame(self):
        if self.active_source is None:
            return
            
        try:
            success, color_frame, depth_frame = self.active_source.read_frames()
            if not success or color_frame is None:
                return
                
            detections = []
            annotated_frame = color_frame.copy()
            
            # Executar YOLOv8
            if self.enable_yolo and self.yolo_engine is not None:
                try:
                    yolo_detections = self.yolo_engine.process(color_frame, depth_frame, self.active_source)
                    annotated_frame = self.yolo_engine.draw_overlay(annotated_frame, yolo_detections)
                    detections.extend(yolo_detections)
                except Exception as e:
                    self.get_logger().warn(f"Erro na inferência YOLOv8: {e}")
                    
            # Executar Reconhecimento Facial
            if self.enable_face_rec and self.face_engine is not None:
                try:
                    face_detections = self.face_engine.process(color_frame, depth_frame, self.active_source)
                    annotated_frame = self.face_engine.draw_overlay(annotated_frame, face_detections)
                    detections.extend(face_detections)
                except Exception as e:
                    self.get_logger().warn(f"Erro na inferência facial: {e}")
            
            # 1. Publicar Deteções JSON
            detection_msg = String()
            detection_msg.data = json.dumps(detections)
            self.detections_pub.publish(detection_msg)
            
            # 2. Publicar Imagem Anotada
            stamp = self.get_clock().now().to_msg()
            img_msg = self.convert_cv_to_img_msg(annotated_frame, stamp, "camera_color_optical_frame")
            self.image_pub.publish(img_msg)
            
            # 3. Publicar Mapa de Calor de Profundidade
            depth_colormap = self.active_source.get_depth_colormap()
            if depth_colormap is not None:
                depth_msg = self.convert_cv_to_img_msg(depth_colormap, stamp, "camera_depth_optical_frame")
                self.depth_pub.publish(depth_msg)
                
        except Exception as e:
            self.get_logger().error(f"Erro geral no loop de visão: {e}")
            
    def convert_cv_to_img_msg(self, cv_image, stamp, frame_id):
        """Conversão nativa de frame OpenCV BGR para sensor_msgs.msg.Image sem cv_bridge"""
        msg = Image()
        msg.header.stamp = stamp
        msg.header.frame_id = frame_id
        msg.height = cv_image.shape[0]
        msg.width = cv_image.shape[1]
        msg.encoding = "bgr8"
        msg.is_bigendian = 0
        msg.step = cv_image.shape[1] * 3
        msg.data = cv_image.tobytes()
        return msg

    def destroy_node(self):
        if self.active_source:
            self.active_source.release()
        super().destroy_node()

def main(args=None):
    rclpy.init(args=args)
    node = DroidiansVisionNode()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()

if __name__ == '__main__':
    main()
