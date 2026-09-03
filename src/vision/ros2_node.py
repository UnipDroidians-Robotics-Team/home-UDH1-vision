#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import rclpy
from rclpy.node import Node
from rclpy.callback_groups import MutuallyExclusiveCallbackGroup, ReentrantCallbackGroup
from rclpy.executors import MultiThreadedExecutor
from rclpy.qos import qos_profile_sensor_data
from std_msgs.msg import String
from sensor_msgs.msg import Image, PointCloud2, CameraInfo
import json
import cv2
import numpy as np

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

        # --- Nuvem de pontos (integracao com o costmap do udh1_navigation) ---
        self.declare_parameter('publish_pointcloud', True)
        # stride=4 medido: 21.7k pontos, 0.3 ms/frame, 254 KB/msg. Com stride=1
        # seriam 346k pontos e 4 MB por mensagem - a 30 Hz satura a rede sem
        # nenhum ganho de precisao para um costmap de 5 cm de resolucao.
        self.declare_parameter('pointcloud_stride', 4)
        # Faixa alinhada com o voxel_layer do nav2_params (0.05 m a 1.80 m de
        # altura); aqui e distancia da camera, com folga nas duas pontas.
        self.declare_parameter('pointcloud_z_min', 0.15)
        self.declare_parameter('pointcloud_z_max', 4.0)
        # Frame otico da camera. Precisa existir na arvore de TF do robo, ligado
        # ao base_footprint - senao o costmap descarta a nuvem inteira.
        self.declare_parameter('camera_frame_id', 'camera_color_optical_frame')
        
        # Recuperar parâmetros
        self.source_type = self.get_parameter('input_source').value
        self.yolo_threshold = self.get_parameter('yolo_threshold').value
        self.enable_yolo = self.get_parameter('enable_yolo').value
        self.enable_face_rec = self.get_parameter('enable_face_rec').value
        self.loop_rate = self.get_parameter('loop_rate').value
        self.publish_pointcloud = bool(self.get_parameter('publish_pointcloud').value)
        self.pointcloud_stride = max(1, int(self.get_parameter('pointcloud_stride').value))
        self.pointcloud_z_min = float(self.get_parameter('pointcloud_z_min').value)
        self.pointcloud_z_max = float(self.get_parameter('pointcloud_z_max').value)
        self.camera_frame_id = str(self.get_parameter('camera_frame_id').value)

        if not self.loop_rate or self.loop_rate <= 0:
            self.get_logger().warn(
                f"loop_rate invalido ({self.loop_rate}); usando 30.0 Hz."
            )
            self.loop_rate = 30.0

        # Grupos de callback separados.
        #
        # Sem isso, todos os callbacks caem no default_callback_group do no, que e
        # MutuallyExclusive: com o executor de thread unica, o timer de inferencia
        # (YOLO, dezenas ou centenas de ms) impede os callbacks de imagem de rodar.
        # Com input_source:=ros_topic isso e fatal — os frames nunca chegam e o no
        # publica silenciosamente nada. Timer e sensores em grupos distintos, sob
        # um MultiThreadedExecutor (ver main()), rodam em paralelo.
        self.sensor_cb_group = ReentrantCallbackGroup()
        self.timer_cb_group = MutuallyExclusiveCallbackGroup()
        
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
        # Deteccoes: payload pequeno, vale a pena ser RELIABLE (nao perder evento).
        self.detections_pub = self.create_publisher(String, '/droidians/vision/detections', 10)
        # Imagens: stream continuo e pesado. RELIABLE forcaria buffers de
        # retransmissao por frame e travaria o no se um assinante nao acompanhasse.
        # BEST_EFFORT (sensor data) e a convencao do ROS 2 para imagem, e tambem
        # o que torna o topico legivel por rviz2 e pelos demais nos do robo.
        self.image_pub = self.create_publisher(Image, '/droidians/vision/image_raw', qos_profile_sensor_data)

        # ATENCAO: '/droidians/vision/depth_raw' publicava o COLORMAP (BGR de
        # visualizacao), apesar do nome. Isso e inutil para navegacao. Agora sao
        # dois topicos com nomes honestos:
        #   depth        -> 16UC1 em milimetros, profundidade metrica de verdade
        #   depth_colormap -> BGR, so para o olho humano / rviz
        self.depth_pub = self.create_publisher(Image, '/droidians/vision/depth', qos_profile_sensor_data)
        self.depth_colormap_pub = self.create_publisher(
            Image, '/droidians/vision/depth_colormap', qos_profile_sensor_data)

        # PointCloud2: e assim que a camera entra no costmap do udh1_navigation.
        # O VoxelLayer de la ja e 3D e aceita varias observation_sources; hoje so
        # recebe o LIDAR planar, que nao ve tampo de mesa nem obstaculo suspenso.
        self.points_pub = self.create_publisher(
            PointCloud2, '/droidians/vision/points', qos_profile_sensor_data)

        # CameraInfo: sem os intrinsecos publicados, ninguem consegue reprojetar.
        self.camera_info_pub = self.create_publisher(
            CameraInfo, '/droidians/vision/camera_info', qos_profile_sensor_data)
        
        # Criar loop de execução periódico
        timer_period = 1.0 / self.loop_rate
        self.timer = self.create_timer(timer_period, self.process_frame, callback_group=self.timer_cb_group)
        self.get_logger().info(f"Nó de visão ativo a {self.loop_rate} Hz.")
        
    def init_source(self):
        source_type = self.source_type
        if source_type == "ros_topic":
            try:
                from vision.ros_topic_source import RosTopicSource
                self.active_source = RosTopicSource(self, callback_group=self.sensor_cb_group)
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
            
            # 3. Colormap de profundidade (SO visualizacao)
            depth_colormap = self.active_source.get_depth_colormap()
            if depth_colormap is not None:
                self.depth_colormap_pub.publish(
                    self.convert_cv_to_img_msg(depth_colormap, stamp, self.camera_frame_id))

            # 4. Profundidade metrica + nuvem de pontos + intrinsecos.
            # E o que a navegacao consegue consumir de verdade.
            self.publish_depth_products(depth_frame, stamp)
                
        except Exception as e:
            self.get_logger().error(f"Erro geral no loop de visão: {e}")
            
    def publish_depth_products(self, depth_frame, stamp):
        """
        Publica profundidade metrica (16UC1), nuvem de pontos e CameraInfo.

        Tudo aqui carrega header com stamp e frame_id. Sem isso o tf2 nao
        consegue transformar nada para odom/map e o costmap descarta a mensagem
        silenciosamente - foi o motivo de a visao nao poder alimentar a navegacao.
        """
        if depth_frame is None:
            return

        try:
            escala = self.active_source.get_depth_scale()
        except Exception:
            escala = 0.001

        try:
            from vision.pointcloud import (
                depth_para_pontos, pontos_para_pointcloud2,
                montar_camera_info, depth_para_16uc1,
            )
        except Exception as e:
            self.get_logger().warn(f"Nuvem de pontos indisponivel: {e}")
            return

        # --- Profundidade metrica em milimetros (convencao ROS: 16UC1) ---
        try:
            depth_mm = depth_para_16uc1(depth_frame, escala)
            if depth_mm is not None:
                msg = Image()
                msg.header.stamp = stamp
                msg.header.frame_id = self.camera_frame_id
                msg.height, msg.width = depth_mm.shape
                msg.encoding = "16UC1"
                msg.is_bigendian = 0
                msg.step = msg.width * 2
                msg.data = np.ascontiguousarray(depth_mm).tobytes()
                self.depth_pub.publish(msg)
        except Exception as e:
            self.get_logger().warn(f"Falha ao publicar profundidade metrica: {e}")

        # --- Intrinsecos e nuvem ---
        try:
            fx, fy, cx, cy = self.active_source.get_intrinsics()
        except Exception:
            return
        if not fx or not fy:
            # Sem intrinsecos validos a reprojecao daria nuvem sem sentido.
            return

        try:
            altura, largura = depth_frame.shape[:2]
            self.camera_info_pub.publish(
                montar_camera_info(largura, altura, (fx, fy, cx, cy),
                                   stamp, self.camera_frame_id))
        except Exception as e:
            self.get_logger().warn(f"Falha ao publicar CameraInfo: {e}")

        if not self.publish_pointcloud:
            return
        try:
            pontos = depth_para_pontos(
                depth_frame, fx, fy, cx, cy,
                depth_scale=escala,
                stride=self.pointcloud_stride,
                z_min=self.pointcloud_z_min,
                z_max=self.pointcloud_z_max,
            )
            self.points_pub.publish(
                pontos_para_pointcloud2(pontos, stamp, self.camera_frame_id))
        except Exception as e:
            self.get_logger().warn(f"Falha ao publicar nuvem de pontos: {e}")

    def convert_cv_to_img_msg(self, cv_image, stamp, frame_id):
        """Conversão nativa de frame OpenCV BGR para sensor_msgs.msg.Image sem cv_bridge"""
        # Normaliza para BGR de 3 canais: um frame mono publicado como "bgr8"
        # produz step/data inconsistentes e corrompe a imagem no assinante.
        if cv_image.ndim == 2:
            cv_image = cv2.cvtColor(cv_image, cv2.COLOR_GRAY2BGR)
        elif cv_image.shape[2] == 4:
            cv_image = cv2.cvtColor(cv_image, cv2.COLOR_BGRA2BGR)

        msg = Image()
        msg.header.stamp = stamp
        msg.header.frame_id = frame_id
        msg.height = cv_image.shape[0]
        msg.width = cv_image.shape[1]
        msg.encoding = "bgr8"
        msg.is_bigendian = 0
        msg.step = cv_image.shape[1] * 3
        msg.data = np.ascontiguousarray(cv_image).tobytes()
        return msg

    def destroy_node(self):
        if self.active_source:
            self.active_source.release()
        super().destroy_node()

def main(args=None):
    rclpy.init(args=args)

    # node/executor comecam como None: se o construtor levantar, o finally antigo
    # explodia com NameError e escondia a excecao real que derrubou o no.
    node = None
    executor = None
    try:
        node = DroidiansVisionNode()

        # MultiThreadedExecutor: junto com os callback groups do no, permite que
        # os callbacks de imagem continuem recebendo frames enquanto o timer esta
        # ocupado com a inferencia. Com o executor de thread unica os assinantes
        # ficariam sem CPU e o modo ros_topic nao funcionaria.
        executor = MultiThreadedExecutor(num_threads=4)
        executor.add_node(node)
        executor.spin()
    except KeyboardInterrupt:
        pass
    except Exception as e:
        print(f"[VISION] Falha fatal no no de visao: {type(e).__name__}: {e}")
        raise
    finally:
        if executor is not None:
            executor.shutdown()
        if node is not None:
            node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()

if __name__ == '__main__':
    main()
