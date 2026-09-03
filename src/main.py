#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import asyncio
import base64
import json
import threading
import time
import os
from vision.os_check import check_linux
check_linux()

from contextlib import asynccontextmanager
from typing import Set, Dict, Any, Optional

import cv2
import numpy as np

from fastapi import FastAPI, WebSocket, WebSocketDisconnect, Request, UploadFile, File
from fastapi.responses import HTMLResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel

from vision.interfaces import FrameSource, PerceptionEngine
from vision.realsense_source import RealsenseSource, REALSENSE_AVAILABLE
from vision.fallback_source import FallbackSource
from vision.engines import YoloEngine
from vision import VisionPipeline

# --- CONFIGURAÇÃO OPCIONAL DO ROS 2 ---
# Verificação de disponibilidade do rclpy (apenas detecta se o módulo existe)
ROS2_AVAILABLE = False
ROS2String: Any = None
ROS2Image: Any = None

try:
    import rclpy
    from std_msgs.msg import String as ROS2String  # type: ignore
    from sensor_msgs.msg import Image as ROS2Image    # type: ignore
    ROS2_AVAILABLE = True
except ImportError:
    print("[ROS 2] rclpy não disponível. Executando em modo Standalone puro.")
    class DummyROS2String:
        data: str = ""
    class DummyROS2Image:
        class DummyHeader:
            stamp: Any = None
            frame_id: str = ""
        header: DummyHeader = DummyHeader()
        height: int = 0
        width: int = 0
        encoding: str = ""
        is_bigendian: int = 0
        step: int = 0
        data: bytes = b""
    ROS2String = DummyROS2String
    ROS2Image = DummyROS2Image
except Exception as e:
    print(f"[ROS 2] Erro ao detectar integração: {e}")

# Handles globais do ROS 2 — inicializados apenas no startup da aplicação
ros2_node: Any = None
ros2_detection_pub: Any = None
ros2_image_pub: Any = None

# Mensagens ROS 2 pré-alocadas para reutilização (evita criação no hot loop)
_ros2_det_msg: Any = None
_ros2_img_msg: Any = None


# --- CONFIGURAÇÃO E ESTADO GLOBAL ---
class SystemState:
    def __init__(self):
        self.input_source_type: str = "realsense" if REALSENSE_AVAILABLE else "laptop"
        self.video_file_path: str = "video.mp4"
        self.yolo_threshold: float = 0.45
        self.yolo_model_name: str = "yolov8n.pt"  # yolov8n.pt, yolov8s.pt, yolov8m.pt, custom
        self.enable_yolo: bool = True
        self.enable_face_rec: bool = False
        self.view_mode: str = "rgb"  # rgb, depth, edge, motion
        self.enable_tracking: bool = True
        self.show_trajectory: bool = True
        self.camera_resolution: str = "1280x720"
        self.target_fps: int = 60
        
        self.active_source: Optional[FrameSource] = None
        self.yolo_engine: Optional[PerceptionEngine] = None
        self.face_engine: Optional[Any] = None
        self.inference_worker: Optional[Any] = None
        self.is_running: bool = False
        self.is_realsense_active: bool = False
        self.is_switching_source: bool = False
        
        # Threads
        self.thread: Optional[threading.Thread] = None
        self.lock = threading.Lock()
        
        # Conexões WebSocket
        self.websockets: Set[WebSocket] = set()

state = SystemState()

# Caminhos absolutos das pastas do projeto
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
static_dir = os.path.join(BASE_DIR, "static")
templates_dir = os.path.join(BASE_DIR, "templates")

# Criar pastas caso não existam
os.makedirs(static_dir, exist_ok=True)
os.makedirs(templates_dir, exist_ok=True)


# --- GERENCIADOR DE CONEXÕES WEBSOCKET ---
class ConnectionManager:
    def __init__(self):
        self.has_connected = False

    async def connect(self, websocket: WebSocket):
        await websocket.accept()
        state.websockets.add(websocket)
        self.has_connected = True
        print(f"[WS] Novo cliente conectado. Total: {len(state.websockets)}")

    def disconnect(self, websocket: WebSocket):
        if websocket in state.websockets:
            state.websockets.remove(websocket)
            print(f"[WS] Cliente desconectado. Restantes: {len(state.websockets)}")
            if len(state.websockets) == 0 and self.has_connected:
                asyncio.create_task(self.shutdown_if_no_connections())

    async def shutdown_if_no_connections(self):
        await asyncio.sleep(3.0)
        if len(state.websockets) == 0:
            print("[SYS] Nenhum cliente conectado por mais de 3 segundos. Encerrando o servidor...")
            import signal
            os.kill(os.getpid(), signal.SIGINT)

    async def broadcast_json(self, data: Dict[str, Any]):
        if not state.websockets:
            return
        
        # Serializar e enviar para todos os clientes
        payload = json.dumps(data)
        disconnected = []
        for ws in list(state.websockets):
            try:
                await ws.send_text(payload)
            except Exception:
                disconnected.append(ws)
                
        for ws in disconnected:
            self.disconnect(ws)

    async def broadcast_bytes(self, data: bytes):
        if not state.websockets:
            return
        
        disconnected = []
        for ws in list(state.websockets):
            try:
                await ws.send_bytes(data)
            except Exception:
                disconnected.append(ws)
                
        for ws in disconnected:
            self.disconnect(ws)

manager = ConnectionManager()


class InferenceWorker:
    """
    Worker que processa inferências YOLOv8 e reconhecimento facial
    em uma thread dedicada para não travar a transmissão de vídeo do dashboard.
    """
    def __init__(self):
        self.frame_to_process: Optional[np.ndarray] = None
        self.depth_to_process: Optional[np.ndarray] = None
        self.source_to_process: Optional[FrameSource] = None
        
        self.enable_yolo: bool = True
        self.enable_face: bool = False
        self.enable_tracking: bool = True
        
        self.latest_yolo_detections: list = []
        self.latest_face_detections: list = []
        
        self.lock = threading.Lock()
        self.new_frame_event = threading.Event()
        self.is_running: bool = False
        self.thread: Optional[threading.Thread] = None

    def start(self):
        self.is_running = True
        self.thread = threading.Thread(target=self._run, name="InferenceWorkerThread", daemon=True)
        self.thread.start()
        print("[INFERENCE] Worker de inferência assíncrona ativado.")

    def stop(self):
        self.is_running = False
        self.new_frame_event.set()
        if self.thread:
            self.thread.join(timeout=1.0)
            print("[INFERENCE] Worker de inferência assíncrona parado.")

    def submit_frame(
        self, 
        color_frame: np.ndarray, 
        depth_frame: Optional[np.ndarray], 
        source: FrameSource,
        enable_yolo: bool,
        enable_face: bool,
        enable_tracking: bool
    ):
        with self.lock:
            # Substitui os frames antigos pelo mais novo (Frame Dropping)
            self.frame_to_process = color_frame.copy() if color_frame is not None else None
            self.depth_to_process = depth_frame.copy() if depth_frame is not None else None
            self.source_to_process = source
            self.enable_yolo = enable_yolo
            self.enable_face = enable_face
            self.enable_tracking = enable_tracking
        self.new_frame_event.set()

    def get_latest_detections(self):
        with self.lock:
            return list(self.latest_yolo_detections), list(self.latest_face_detections)

    def _run(self):
        while self.is_running:
            self.new_frame_event.wait()
            self.new_frame_event.clear()
            
            if not self.is_running:
                break
                
            with self.lock:
                color_frame = self.frame_to_process
                depth_frame = self.depth_to_process
                source = self.source_to_process
                enable_yolo = self.enable_yolo
                enable_face = self.enable_face
                enable_tracking = self.enable_tracking
                
                # Consumidos
                self.frame_to_process = None
                self.depth_to_process = None
                
            if color_frame is None or source is None:
                continue
                
            yolo_dets = []
            if enable_yolo and state.yolo_engine is not None:
                try:
                    yolo_dets = state.yolo_engine.process(
                        color_frame, depth_frame, source,
                        tracking_enabled=enable_tracking
                    )
                except Exception as e:
                    print(f"[INFERENCE] Erro no processamento YOLOv8: {e}")
                    
            face_dets = []
            if enable_face:
                if state.face_engine is None:
                    try:
                        from vision.face_engine import FaceRecognitionEngine
                        state.face_engine = FaceRecognitionEngine()
                    except Exception as e:
                        print(f"[INFERENCE] Erro ao instanciar FaceRecognitionEngine: {e}")
                        
                if state.face_engine is not None:
                    try:
                        face_dets = state.face_engine.process(color_frame, depth_frame, source)
                    except Exception as e:
                        print(f"[INFERENCE] Erro no processamento Facial: {e}")
                        
            with self.lock:
                self.latest_yolo_detections = yolo_dets
                self.latest_face_detections = face_dets


def get_video_device_name(idx: int) -> str:
    try:
        path = f"/sys/class/video4linux/video{idx}/name"
        if os.path.exists(path):
            with open(path, "r") as f:
                return f.read().strip()
    except Exception:
        pass
    return ""


def make_loading_frame(w: int, h: int, source_type: str, resolution: str) -> np.ndarray:
    """Gera um frame de transição animado para quando a câmera está trocando."""
    # Fundo escuro azulado
    frame = np.zeros((h, w, 3), dtype=np.uint8)
    frame[:] = (42, 23, 15)  # BGR (#0f172a)
    
    # Borda azul neon
    cv2.rectangle(frame, (8, 8), (w - 8, h - 8), (255, 140, 0), 2, cv2.LINE_AA)
    cv2.rectangle(frame, (10, 10), (w - 10, h - 10), (255, 70, 0), 1, cv2.LINE_AA)
    
    # Spinner circular
    center = (w // 2, h // 2 - 50)
    radius = 35
    cv2.circle(frame, center, radius, (55, 40, 30), 3, cv2.LINE_AA)
    
    # Ponteiro giratório baseado no tempo atual
    angle = int((time.time() * 250) % 360)
    import math
    rad = math.radians(angle)
    end_x = int(center[0] + radius * math.cos(rad))
    end_y = int(center[1] + radius * math.sin(rad))
    cv2.line(frame, center, (end_x, end_y), (0, 220, 255), 4, cv2.LINE_AA)
    cv2.circle(frame, center, 4, (0, 220, 255), -1, cv2.LINE_AA)
    
    # Textos centralizados
    text_primary = "CONECTANDO DISPOSITIVO"
    text_secondary = f"Carregando: {source_type.upper()} ({resolution})"
    text_hint = "Por favor, aguarde..."
    
    font = cv2.FONT_HERSHEY_SIMPLEX
    
    # Efeito piscante no hint
    hint_color = (180, 180, 180)
    if int(time.time() * 2) % 2 == 0:
        hint_color = (100, 100, 100)
        
    size_p = cv2.getTextSize(text_primary, font, 0.7, 2)[0]
    size_s = cv2.getTextSize(text_secondary, font, 0.6, 1)[0]
    size_h = cv2.getTextSize(text_hint, font, 0.5, 1)[0]
    
    cv2.putText(frame, text_primary, (w // 2 - size_p[0] // 2, h // 2 + 30), font, 0.7, (255, 255, 255), 2, cv2.LINE_AA)
    cv2.putText(frame, text_secondary, (w // 2 - size_s[0] // 2, h // 2 + 70), font, 0.6, (220, 220, 0), 1, cv2.LINE_AA)
    cv2.putText(frame, text_hint, (w // 2 - size_h[0] // 2, h // 2 + 105), font, 0.5, hint_color, 1, cv2.LINE_AA)
    
    return frame


def change_source_async_task(
    old_source: Optional[FrameSource],
    target_source_type: str,
    target_resolution: str,
    video_file_path: str,
    camera_fps: int,
    w: int,
    h: int
):
    """
    Função executada em thread separada para liberar a fonte anterior
    e inicializar a nova fonte de vídeo sem travar a thread de loop principal.
    """
    print(f"[CORE-ASYNC] Iniciando troca de fonte para: {target_source_type} em background...")
    
    # 1. Liberação assíncrona da fonte antiga
    if old_source:
        try:
            print("[CORE-ASYNC] Fechando e liberando dispositivo anterior...")
            old_source.release()
        except Exception as e:
            print(f"[CORE-ASYNC] Erro ao liberar fonte anterior: {e}")
        # Aumentado para 0.8s para garantir que o SO Linux libere completamente o descritor V4L2 da câmera
        time.sleep(0.8)

    # 2. Inicialização da nova fonte
    new_source = None
    is_realsense = False
    
    try:
        if target_source_type == "ros_topic":
            if ROS2_AVAILABLE and ros2_node is not None:
                from vision.ros_topic_source import RosTopicSource
                new_source = RosTopicSource(ros2_node)
                is_realsense = True
                print("[CORE-ASYNC] Fonte ROS Topics iniciada com sucesso.")
            else:
                raise RuntimeError("ROS 2 não está disponível.")
        elif target_source_type == "realsense" or (target_source_type == "auto" and REALSENSE_AVAILABLE):
            try:
                new_source = RealsenseSource(width=w, height=h, fps=camera_fps)
                is_realsense = True
            except Exception as e:
                print(f"[CORE-ASYNC] Falha ao iniciar RealSense física: {e}")
                if target_source_type == "realsense":
                    new_source = None
                    is_realsense = False
                else:
                    new_source = FallbackSource(source_input=0, width=w, height=h, fps=camera_fps)
                    is_realsense = False
        elif target_source_type == "laptop":
            found = False
            target_indices = []
            for idx in range(10):
                name = get_video_device_name(idx)
                if name and any(k in name.lower() for k in ["facing", "integrated", "built-in", "acer", "front", "back", "laptop"]):
                    if not any(k in name.lower() for k in ["iriun", "droidcam", "loopback", "virtual", "realsense"]):
                        target_indices.append(idx)
            
            if not target_indices:
                target_indices = [0, 1, 2]
                        
            for idx in target_indices:
                try:
                    print(f"[CORE-ASYNC] Tentando abrir câmera do notebook no índice {idx}...")
                    candidate = FallbackSource(source_input=idx, width=w, height=h, fps=camera_fps)
                    if candidate.cap and candidate.cap.isOpened():
                        new_source = candidate
                        found = True
                        break
                    if candidate:
                        candidate.release()
                except Exception as e:
                    print(f"[CORE-ASYNC] Erro no índice {idx}: {e}")
            
            if not found:
                new_source = None
            is_realsense = False
        elif target_source_type == "webcam":
            found = False
            target_indices = []
            for idx in range(10):
                name = get_video_device_name(idx)
                if name:
                    is_virtual = any(k in name.lower() for k in ["iriun", "droidcam", "loopback", "virtual"])
                    is_integrated = any(k in name.lower() for k in ["facing", "integrated", "built-in", "acer", "front", "back", "laptop"])
                    is_realsense = "realsense" in name.lower()
                    if not is_virtual and not is_integrated and not is_realsense:
                        target_indices.append(idx)
            
            if not target_indices:
                target_indices = [0, 1, 2]
                        
            for idx in target_indices:
                try:
                    print(f"[CORE-ASYNC] Tentando abrir câmera USB externa no índice {idx}...")
                    candidate = FallbackSource(source_input=idx, width=w, height=h, fps=camera_fps)
                    if candidate.cap and candidate.cap.isOpened():
                        new_source = candidate
                        found = True
                        break
                    if candidate:
                        candidate.release()
                except Exception as e:
                    print(f"[CORE-ASYNC] Erro no índice {idx}: {e}")
            
            if not found:
                new_source = None
            is_realsense = False
        elif target_source_type == "wifi":
            found = False
            target_indices = []
            for idx in range(10):
                name = get_video_device_name(idx)
                if name and any(k in name.lower() for k in ["iriun", "droidcam", "loopback", "virtual"]):
                    target_indices.append(idx)
            
            if not target_indices:
                target_indices = [0]
                        
            for idx in target_indices:
                try:
                    print(f"[CORE-ASYNC] Tentando conectar à câmera virtual Wi-Fi no índice {idx}...")
                    candidate = FallbackSource(source_input=idx, width=w, height=h, fps=camera_fps)
                    if candidate.cap and candidate.cap.isOpened():
                        new_source = candidate
                        found = True
                        break
                    if candidate:
                        candidate.release()
                except Exception as e:
                    print(f"[CORE-ASYNC] Erro no índice {idx}: {e}")
            
            if not found:
                new_source = None
            is_realsense = False
        elif target_source_type == "video":
            new_source = FallbackSource(source_input=video_file_path, width=w, height=h, allow_synthetic=True, fps=camera_fps)
            is_realsense = False
        elif target_source_type == "screen":
            try:
                from vision.screen_source import ScreenSource
                new_source = ScreenSource()
            except Exception as e:
                print(f"[CORE-ASYNC] Falha ao iniciar ScreenSource: {e}")
                new_source = None
            is_realsense = False
        else:
            new_source = FallbackSource(source_input=0, width=w, height=h, fps=camera_fps)
            is_realsense = False
    except Exception as e:
        print(f"[CORE-ASYNC] Erro catastrófico ao criar nova fonte: {e}")
        new_source = None
        is_realsense = False

    # 3. Atualiza o estado global
    with state.lock:
        state.active_source = new_source
        state.is_realsense_active = is_realsense
        state.is_switching_source = False
    print(f"[CORE-ASYNC] Troca de fonte finalizada! Nova fonte ativa: {target_source_type}")


# --- LOOP DE PROCESSAMENTO DE VÍDEO EM SEGUNDO PLANO ---
def video_processing_loop():
    """
    Loop que captura frames, executa a inferência YOLOv8, 
    calcula cores e distâncias e envia para o frontend.
    """
    print("[CORE] Loop de processamento de vídeo iniciado em thread separada.")
    state.is_running = True
    
    # Inicializa o pipeline de processamento visual
    pipeline = VisionPipeline()
    
    # Inicializa o modelo selecionado no estado
    try:
        if state.yolo_model_name in ["roboflow", "trakinas"]:
            from vision.engines import RoboflowEngine
            state.yolo_engine = RoboflowEngine(threshold=state.yolo_threshold)
        else:
            state.yolo_engine = YoloEngine(model_path=state.yolo_model_name, threshold=state.yolo_threshold)
    except Exception as e:
        print(f"[CORE] Erro fatal ao carregar o motor de visão: {e}")
        state.is_running = False
        return

    last_source_type = None
    last_camera_resolution = None
    last_video_file_path = None
    fps_time = time.time()
    frame_count = 0
    fps = 0.0
    consecutive_failures = 0
    last_attempted_yolo_model = None

    while state.is_running:
        start_time = time.time()
        with state.lock:
            current_source_type = state.input_source_type
            current_threshold = state.yolo_threshold
            current_yolo_model = state.yolo_model_name
            current_enable_yolo = state.enable_yolo
            current_enable_face_rec = state.enable_face_rec
            current_video_file_path = state.video_file_path
            current_view_mode = state.view_mode
            current_enable_tracking = state.enable_tracking
            current_show_trajectory = state.show_trajectory
            current_camera_resolution = state.camera_resolution
            
        if state.yolo_engine is not None and state.yolo_engine.threshold != current_threshold:
            state.yolo_engine.threshold = current_threshold
            
        # Atualiza o modelo do YOLO se foi alterado em tempo de execução
        engine_model = getattr(state.yolo_engine, "model_path", "")
        target_model = current_yolo_model
        
        if target_model in ["roboflow", "trakinas"]:
            target_model = "roboflow"
        elif target_model == "custom":
            target_model = os.path.join("models", "best.pt")
        elif not os.path.isabs(target_model) and not "/" in target_model and not "\\" in target_model:
            target_model = os.path.join("models", target_model)
            
        if os.path.normpath(engine_model) != os.path.normpath(target_model) and target_model != last_attempted_yolo_model:
            last_attempted_yolo_model = target_model
            if target_model == "roboflow":
                from vision.engines import RoboflowEngine
                state.yolo_engine = RoboflowEngine(threshold=state.yolo_threshold)
            else:
                from vision.engines import RoboflowEngine
                if isinstance(state.yolo_engine, RoboflowEngine):
                    state.yolo_engine = YoloEngine(model_path=target_model, threshold=state.yolo_threshold)
                else:
                    state.yolo_engine.change_model(target_model)
            
        # Verifica se o dispositivo de entrada, a resolução ou o arquivo de vídeo mudou e se não há uma troca em andamento
        if (current_source_type != last_source_type or 
            current_camera_resolution != last_camera_resolution or
            (current_source_type == "video" and current_video_file_path != last_video_file_path)) and not state.is_switching_source:
            # Reseta o rastreador
            if state.yolo_engine is not None:
                state.yolo_engine.reset_tracker()
            
            # Configura os parâmetros de resolução e FPS
            w, h = 1280, 720
            parts = current_camera_resolution.split('x')
            if len(parts) == 2:
                try:
                    w, h = int(parts[0]), int(parts[1])
                except ValueError:
                    pass
            
            camera_fps = 60 if (w <= 640 or current_source_type in ["video", "screen", "wifi"]) else 30
            with state.lock:
                state.target_fps = camera_fps
                state.is_switching_source = True
            
            # Passa a fonte anterior para liberação assíncrona e marca os tipos anteriores
            old_source = state.active_source
            state.active_source = None  # Remove imediatamente para entrar no modo carregamento
            
            # Dispara a thread em background para trocar a fonte
            t = threading.Thread(
                target=change_source_async_task,
                args=(old_source, current_source_type, current_camera_resolution, current_video_file_path, camera_fps, w, h),
                name="ChangeSourceAsyncThread",
                daemon=True
            )
            t.start()
            
            last_source_type = current_source_type
            last_camera_resolution = current_camera_resolution
            last_video_file_path = current_video_file_path
            frame_count = 0
            fps_time = time.time()

        # Se estiver trocando de fonte, gera e transmite o frame de transição fluido
        if state.is_switching_source:
            # Configura largura/altura provisórias baseadas na resolução atual
            w, h = 1280, 720
            parts = current_camera_resolution.split('x')
            if len(parts) == 2:
                try:
                    w, h = int(parts[0]), int(parts[1])
                except ValueError:
                    pass
            
            # Gera o frame de transição animado
            loading_frame = make_loading_frame(w, h, current_source_type, current_camera_resolution)
            
            # Transmite o frame de transição via websocket
            try:
                _, loading_jpg = cv2.imencode('.jpg', loading_frame, [cv2.IMWRITE_JPEG_QUALITY, 70])
                loading_bytes = loading_jpg.tobytes()
                
                # Simula metadados vazios
                metadata = {
                    "fps": 0.0,
                    "is_realsense": state.is_realsense_active,
                    "detections": [],
                    "view_mode": current_view_mode,
                    "is_loading": True
                }
                
                json_bytes = json.dumps(metadata).encode('utf-8')
                json_len = len(json_bytes)
                
                import struct
                binary_payload = struct.pack(f">I{json_len}s", json_len, json_bytes) + loading_bytes
                
                if main_loop is not None:
                    asyncio.run_coroutine_threadsafe(
                        manager.broadcast_bytes(binary_payload), 
                        main_loop
                    )
            except Exception as e:
                print(f"[CORE] Erro ao enviar frame de transição: {e}")
                
            # Controla a taxa de atualização do frame de transição (~30 FPS)
            time.sleep(0.033)
            continue

        # Captura os frames (Cor e Profundidade)
        if state.active_source is None:
            success = False
            color_frame = None
            depth_frame = None
            consecutive_failures = max(consecutive_failures, 30)
        else:
            success, color_frame, depth_frame = state.active_source.read_frames()
        
        if not success or color_frame is None:
            consecutive_failures += 1
            if consecutive_failures >= 30:  # ~1 segundo de falhas consecutivas
                # Tenta reiniciar a fonte de vídeo após 10 segundos de tela preta (300 falhas consecutivas)
                if consecutive_failures % 300 == 0:
                    print(f"[CORE] Câmera offline há {consecutive_failures // 30} segundos. Tentando reiniciar a fonte...")
                    if state.active_source:
                        try:
                            state.active_source.release()
                        except Exception:
                            pass
                        state.active_source = None
                    last_source_type = None  # Força a recriação da fonte na próxima iteração

                with state.lock:
                    is_realsense_active = state.is_realsense_active
                
                # Envia um payload especial de diagnóstico para o frontend com mensagens claras baseadas no tipo de fonte
                error_msg = "Câmera indisponível ou bloqueada por outro processo (ex: Teams, Zoom)."
                if current_source_type == "wifi":
                    error_msg = "Câmera Wi-Fi não conectada. Certifique-se de que o aplicativo Iriun/DroidCam esteja aberto no celular e PC."
                elif current_source_type == "realsense":
                    error_msg = "Câmera Intel RealSense D457 não detectada. Certifique-se de que o dispositivo está conectado."
                elif current_source_type == "webcam":
                    error_msg = "Webcam USB externa não detectada ou em uso."
                elif current_source_type == "laptop":
                    error_msg = "Câmera integrada do notebook não detectada ou bloqueada."

                error_payload = {
                    "fps": 0.0,
                    "is_realsense": is_realsense_active,
                    "detections": [],
                    "view_mode": current_view_mode,
                    "camera_error": error_msg
                }
                
                # Gera uma imagem preta simulando sinal fora do ar
                black_frame = np.zeros((480, 640, 3), dtype=np.uint8)
                cv2.putText(
                    black_frame,
                    "CAMERA OFFLINE / EM USO",
                    (120, 250),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.8,
                    (0, 0, 255),
                    2,
                    cv2.LINE_AA
                )
                _, black_jpg = cv2.imencode('.jpg', black_frame, [cv2.IMWRITE_JPEG_QUALITY, 60])
                black_bytes = black_jpg.tobytes()
                
                json_bytes = json.dumps(error_payload).encode('utf-8')
                json_len = len(json_bytes)
                
                import struct
                binary_payload = struct.pack(f">I{json_len}s", json_len, json_bytes) + black_bytes
                
                if main_loop is not None:
                    asyncio.run_coroutine_threadsafe(
                        manager.broadcast_bytes(binary_payload), 
                        main_loop
                    )
                # Aguarda um intervalo maior para evitar desperdício de CPU
                time.sleep(0.25)
            else:
                time.sleep(0.033)
            continue
        else:
            consecutive_failures = 0
            
        # Executa a inferência YOLOv8 e extrai os 3 componentes (Objeto, Cor, Distância)
        detections = []
        annotated_frame = color_frame.copy()
        
        is_source_synthetic = getattr(state.active_source, "is_synthetic", False)
        
        if is_source_synthetic:
            # Fonte sintética: injeta as detecções simuladas diretamente e pula a inferência pesada
            synthetic_dets = getattr(state.active_source, "_synthetic_detections", [])
            detections.extend(synthetic_dets)
        else:
            # Submete o frame para o InferenceWorker processar paralelamente (Assíncrono)
            if state.inference_worker is not None:
                state.inference_worker.submit_frame(
                    color_frame, depth_frame, state.active_source,
                    enable_yolo=current_enable_yolo,
                    enable_face=current_enable_face_rec,
                    enable_tracking=current_enable_tracking
                )
                
                # Obtém os resultados calculados mais recentes (assíncronos)
                yolo_dets, face_dets = state.inference_worker.get_latest_detections()
            else:
                yolo_dets, face_dets = [], []
                
            # Desenha overlays correspondentes usando as detecções assíncronas no frame atual
            if current_enable_yolo and state.yolo_engine is not None and len(yolo_dets) > 0:
                try:
                    annotated_frame = state.yolo_engine.draw_overlay(
                        annotated_frame, yolo_dets, 
                        show_trajectory=current_show_trajectory
                    )
                    detections.extend(yolo_dets)
                except Exception as e:
                    print(f"[CORE] Erro ao desenhar overlay YOLOv8: {e}")
                    
            if current_enable_face_rec and state.face_engine is not None and len(face_dets) > 0:
                try:
                    annotated_frame = state.face_engine.draw_overlay(annotated_frame, face_dets)
                    detections.extend(face_dets)
                except Exception as e:
                    print(f"[CORE] Erro ao desenhar overlay facial: {e}")

        # Calcula o FPS
        frame_count += 1
        elapsed = time.time() - fps_time
        if elapsed >= 1.0:
            fps = frame_count / elapsed
            frame_count = 0
            fps_time = time.time()

        try:
            # Processa e codifica a imagem de visualização encapsulada no pipeline (em bytes brutos)
            jpeg_bytes = pipeline.process_view_raw(
                current_view_mode, 
                color_frame, 
                depth_frame, 
                state.active_source, 
                annotated_frame
            )
            
            with state.lock:
                is_realsense_active = state.is_realsense_active

            # Estruturar o pacote de metadados JSON
            metadata = {
                "fps": round(fps, 1),
                "is_realsense": is_realsense_active,
                "detections": detections,
                "view_mode": current_view_mode
            }
            
            json_bytes = json.dumps(metadata).encode('utf-8')
            json_len = len(json_bytes)
            
            # Pacote Binário: [4 bytes: Big-Endian uint32 json_len] + [json_bytes] + [jpeg_bytes]
            import struct
            binary_payload = struct.pack(f">I{json_len}s", json_len, json_bytes) + jpeg_bytes

            # Enviar dados binários para os clientes conectados
            if main_loop is not None:
                asyncio.run_coroutine_threadsafe(
                    manager.broadcast_bytes(binary_payload), 
                    main_loop
                )
            
            # Publicação nos tópicos do ROS 2 se disponível
            if ROS2_AVAILABLE and ros2_node is not None:
                try:
                    if ros2_detection_pub is not None and _ros2_det_msg is not None:
                        _ros2_det_msg.data = json.dumps(detections)
                        ros2_detection_pub.publish(_ros2_det_msg)
                        
                    if ros2_image_pub is not None and annotated_frame is not None and _ros2_img_msg is not None:
                        stamp = ros2_node.get_clock().now().to_msg()
                        _ros2_img_msg.header.stamp = stamp
                        _ros2_img_msg.header.frame_id = "camera_color_optical_frame"
                        _ros2_img_msg.height = annotated_frame.shape[0]
                        _ros2_img_msg.width = annotated_frame.shape[1]
                        _ros2_img_msg.encoding = "bgr8"
                        _ros2_img_msg.is_bigendian = 0
                        _ros2_img_msg.step = annotated_frame.shape[1] * 3
                        _ros2_img_msg.data = annotated_frame.tobytes()
                        ros2_image_pub.publish(_ros2_img_msg)
                except Exception:
                    pass  # Nunca travar o loop principal por erro de ROS
            
        except Exception as e:
            print(f"[CORE] Erro de compressão/transmissão: {e}")
            
        # Controlar taxa de frames dinamicamente baseada no target_fps do estado
        with state.lock:
            current_target_fps = state.target_fps
        elapsed_loop = time.time() - start_time
        sleep_time = max(0.001, (1.0 / current_target_fps) - elapsed_loop)
        time.sleep(sleep_time)

    print("[CORE] Loop de processamento de vídeo finalizado.")


# --- EVENTOS DE INICIALIZAÇÃO E SHUTDOWN (Lifespan) ---

main_loop: Optional[asyncio.AbstractEventLoop] = None

@asynccontextmanager
async def lifespan(app):
    """Gerenciador de ciclo de vida da aplicação FastAPI (substitui @app.on_event)."""
    global main_loop, ros2_node, ros2_detection_pub, ros2_image_pub
    global _ros2_det_msg, _ros2_img_msg
    
    # ——— STARTUP ———
    main_loop = asyncio.get_event_loop()
    
    # Auto-download do favicon se não existir localmente
    favicon_path = os.path.join(static_dir, "favicon.ico")
    if not os.path.exists(favicon_path):
        try:
            import urllib.request
            import ssl
            urls = [
                "https://www.google.com/s2/favicons?domain=app.roboflow.com&sz=128",
                "https://www.google.com/s2/favicons?domain=roboflow.com&sz=128",
                "https://roboflow.com/favicon.ico"
            ]
            downloaded = False
            ctx = ssl.create_default_context()
            ctx.check_hostname = False
            ctx.verify_mode = ssl.CERT_NONE
            
            for url in urls:
                try:
                    print(f"[SYS] Tentando baixar favicon de {url}...")
                    req = urllib.request.Request(
                        url, 
                        headers={'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36'}
                    )
                    with urllib.request.urlopen(req, context=ctx, timeout=5) as response:
                        data = response.read()
                        if len(data) > 100:
                            with open(favicon_path, "wb") as f:
                                f.write(data)
                            print(f"[SYS] Favicon baixado e salvo com sucesso de {url}!")
                            downloaded = True
                            break
                except Exception as e:
                    print(f"[SYS] Falha ao baixar de {url}: {e}")
            
            if not downloaded:
                print("[SYS] Nao foi possivel baixar o favicon de nenhuma fonte.")
        except Exception as e:
            print(f"[SYS] Erro ao inicializar download do favicon: {e}")
    
    # Inicializa ROS 2 de forma segura (apenas no startup, nunca no escopo do módulo)
    if ROS2_AVAILABLE:
        try:
            if not rclpy.ok():
                rclpy.init()
            ros2_node = rclpy.create_node('droidians_cv_bridge')
            ros2_detection_pub = ros2_node.create_publisher(ROS2String, '/droidians/vision/detections', 10)
            ros2_image_pub = ros2_node.create_publisher(ROS2Image, '/droidians/vision/image_raw', 10)
            # Pré-alocar mensagens reutilizáveis
            _ros2_det_msg = ROS2String()
            _ros2_img_msg = ROS2Image()
            print("[ROS 2] Inicializado com sucesso em modo Híbrido!")
        except Exception as e:
            print(f"[ROS 2] Erro ao inicializar integração no startup: {e}")
    
    # Inicializa e inicia o InferenceWorker para processamento paralelo
    state.inference_worker = InferenceWorker()
    state.inference_worker.start()
    
    # Inicia a thread de processamento de visão
    state.thread = threading.Thread(target=video_processing_loop, daemon=True)
    state.thread.start()
    print("[SYS] Servidor iniciado e thread de visão ativada.")
    
    yield  # ——— APLICAÇÃO RODANDO ———
    
    # ——— SHUTDOWN ———
    state.is_running = False
    if state.inference_worker is not None:
        state.inference_worker.stop()
        state.inference_worker = None
    if state.thread:
        state.thread.join(timeout=2.0)
    if state.active_source:
        state.active_source.release()
        
    # Finalizar ROS 2 se inicializado
    if ROS2_AVAILABLE:
        try:
            if ros2_node:
                ros2_node.destroy_node()
                ros2_node = None
            if rclpy.ok():
                rclpy.shutdown()
        except Exception:
            pass
            
    print("[SYS] Servidor desligado e recursos limpos.")


# Criar a aplicação FastAPI com lifespan (padrão moderno, sem deprecation warnings)
app = FastAPI(title="Droidians RealSense CV Stack", lifespan=lifespan)

# Montar arquivos estáticos e templates
app.mount("/static", StaticFiles(directory=static_dir), name="static")
templates = Jinja2Templates(directory=templates_dir)


# --- ENDPOINTS HTTP ---

@app.get("/", response_class=HTMLResponse)
async def get_dashboard(request: Request):
    """Retorna a página HTML do dashboard."""
    return templates.TemplateResponse(request=request, name="index.html", context={"realsense_available": REALSENSE_AVAILABLE})


@app.get("/favicon.ico", include_in_schema=False)
async def favicon():
    """Retorna o favicon do site."""
    return FileResponse(os.path.join(static_dir, "favicon.ico"))


@app.post("/upload_video")
async def upload_video(file: UploadFile = File(...)):
    """Recebe um arquivo de vídeo do usuário e salva localmente."""
    try:
        # Garante que a pasta static/uploads existe
        uploads_dir = os.path.join(static_dir, "uploads")
        os.makedirs(uploads_dir, exist_ok=True)
        
        # Salva o arquivo com o nome original (limpo)
        filename = os.path.basename(file.filename)
        filename = filename.replace(" ", "_")
        dest_path = os.path.join(uploads_dir, filename)
        
        with open(dest_path, "wb") as buffer:
            while content := await file.read(1024 * 1024):
                buffer.write(content)
                
        print(f"[SYS] Vídeo enviado com sucesso: {dest_path}")
        return {"success": True, "video_path": dest_path, "filename": filename}
    except Exception as e:
        print(f"[SYS] Erro ao fazer upload do vídeo: {e}")
        return {"success": False, "error": str(e)}


# --- ENDPOINT WEBSOCKET ---

@app.websocket("/ws/stream")
async def websocket_endpoint(websocket: WebSocket):
    await manager.connect(websocket)
    try:
        while True:
            # Recebe comandos de controle do cliente
            data = await websocket.receive_text()
            cmd = json.loads(data)
            
            # Processar comandos vindos do Dashboard Frontend
            action = cmd.get("action")
            if action == "update_settings":
                with state.lock:
                    if "threshold" in cmd:
                        state.yolo_threshold = float(cmd["threshold"])
                    if "source" in cmd:
                        state.input_source_type = str(cmd["source"])
                    if "video_file_path" in cmd:
                        state.video_file_path = str(cmd["video_file_path"])
                    if "camera_resolution" in cmd:
                        state.camera_resolution = str(cmd["camera_resolution"])
                    if "enable_yolo" in cmd:
                        state.enable_yolo = bool(cmd["enable_yolo"])
                    if "yolo_model" in cmd:
                        state.yolo_model_name = str(cmd["yolo_model"])
                    if "enable_face_rec" in cmd:
                        state.enable_face_rec = bool(cmd["enable_face_rec"])
                    if "view_mode" in cmd:
                        state.view_mode = str(cmd["view_mode"])
                    if "enable_tracking" in cmd:
                        state.enable_tracking = bool(cmd["enable_tracking"])
                    if "show_trajectory" in cmd:
                        state.show_trajectory = bool(cmd["show_trajectory"])
                print(f"[WS] Configurações atualizadas: {cmd}")
                
    except WebSocketDisconnect:
        manager.disconnect(websocket)
    except Exception as e:
        print(f"[WS] Erro na conexão: {e}")
        manager.disconnect(websocket)


if __name__ == "__main__":
    import uvicorn
    # Executa o uvicorn localmente na porta 8000
    uvicorn.run(app, host="127.0.0.1", port=8000)
