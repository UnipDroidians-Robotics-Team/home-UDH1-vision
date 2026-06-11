#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import asyncio
import base64
import json
import threading
import time
import os
from typing import Set, Dict, Any, Optional
import cv2
import numpy as np

from fastapi import FastAPI, WebSocket, WebSocketDisconnect, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel

from vision.interfaces import FrameSource
from vision.realsense_source import RealsenseSource, REALSENSE_AVAILABLE
from vision.fallback_source import FallbackSource
from vision.engines import YoloEngine

# --- CONFIGURAÇÃO OPCIONAL DO ROS 2 ---
ROS2_AVAILABLE = False
ros2_node = None
ros2_detection_pub = None
ros2_image_pub = None

try:
    import rclpy
    from std_msgs.msg import String
    from sensor_msgs.msg import Image
    
    # Se rclpy não foi inicializado ainda, inicializa
    if not rclpy.ok():
        rclpy.init()
        
    ros2_node = rclpy.create_node('droidians_cv_bridge')
    ros2_detection_pub = ros2_node.create_publisher(String, '/droidians/vision/detections', 10)
    ros2_image_pub = ros2_node.create_publisher(Image, '/droidians/vision/image_raw', 10)
    ROS2_AVAILABLE = True
    print("[ROS 2] Inicializado com sucesso em modo Híbrido!")
except ImportError:
    print("[ROS 2] rclpy não disponível. Executando em modo Standalone puro.")
except Exception as e:
    print(f"[ROS 2] Erro ao carregar integração: {e}")

app = FastAPI(title="Droidians RealSense CV Stack")

# Caminhos absolutos das pastas do projeto
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
static_dir = os.path.join(BASE_DIR, "static")
templates_dir = os.path.join(BASE_DIR, "templates")

# Criar pastas caso não existam
os.makedirs(static_dir, exist_ok=True)
os.makedirs(templates_dir, exist_ok=True)

# Montar arquivos estáticos e templates
app.mount("/static", StaticFiles(directory=static_dir), name="static")
templates = Jinja2Templates(directory=templates_dir)

# --- CONFIGURAÇÃO E ESTADO GLOBAL ---
class SystemState:
    def __init__(self):
        self.input_source_type: str = "auto"  # auto, realsense, webcam, video
        self.video_file_path: str = "video.mp4"
        self.yolo_threshold: float = 0.45
        self.enable_yolo: bool = True
        self.enable_face_rec: bool = False
        self.view_mode: str = "rgb"  # rgb, depth, edge, motion
        
        self.active_source: Optional[FrameSource] = None
        self.yolo_engine: Optional[YoloEngine] = None
        self.face_engine: Optional[Any] = None
        self.is_running: bool = False
        self.is_realsense_active: bool = False
        
        # Threads
        self.thread: Optional[threading.Thread] = None
        self.lock = threading.Lock()
        
        # Conexões WebSocket
        self.websockets: Set[WebSocket] = set()

state = SystemState()

# --- GERENCIADOR DE CONEXÕES WEBSOCKET ---
class ConnectionManager:
    async def connect(self, websocket: WebSocket):
        await websocket.accept()
        state.websockets.add(websocket)
        print(f"[WS] Novo cliente conectado. Total: {len(state.websockets)}")

    def disconnect(self, websocket: WebSocket):
        if websocket in state.websockets:
            state.websockets.remove(websocket)
            print(f"[WS] Cliente desconectado. Restantes: {len(state.websockets)}")

    async def broadcast_json(self, data: Dict[str, Any]):
        if not state.websockets:
            return
        
        # Serializar e enviar para todos os clientes
        payload = json.dumps(data)
        disconnected = []
        for ws in state.websockets:
            try:
                await ws.send_text(payload)
            except Exception:
                disconnected.append(ws)
                
        for ws in disconnected:
            self.disconnect(ws)

manager = ConnectionManager()


# --- LOOP DE PROCESSAMENTO DE VÍDEO EM SEGUNDO PLANO ---
def video_processing_loop():
    """
    Loop que captura frames, executa a inferência YOLOv8, 
    calcula cores e distâncias e envia para o frontend.
    """
    print("[CORE] Loop de processamento de vídeo iniciado em thread separada.")
    state.is_running = True
    
    # Inicializa o modelo YOLOv8
    try:
        state.yolo_engine = YoloEngine(threshold=state.yolo_threshold)
    except Exception as e:
        print(f"[CORE] Erro fatal ao carregar YOLO: {e}")
        state.is_running = False
        return

    last_source_type = None
    fps_time = time.time()
    frame_count = 0
    fps = 0.0
    prev_gray = None  # Frame anterior para cálculo de movimento

    while state.is_running:
        with state.lock:
            current_source_type = state.input_source_type
            current_threshold = state.yolo_threshold
            
        # Atualiza o limiar do YOLO se foi alterado
        if state.yolo_engine.threshold != current_threshold:
            state.yolo_engine.threshold = current_threshold
            
        # Verifica se o dispositivo de entrada mudou
        if current_source_type != last_source_type:
            print(f"[CORE] Mudando fonte de vídeo para: {current_source_type}")
            if state.active_source:
                state.active_source.release()
                state.active_source = None
            
            # Tenta inicializar a fonte selecionada
            if current_source_type == "realsense" or (current_source_type == "auto" and REALSENSE_AVAILABLE):
                try:
                    state.active_source = RealsenseSource()
                    state.is_realsense_active = True
                except Exception as e:
                    print(f"[CORE] Falha ao iniciar RealSense física: {e}")
                    if current_source_type == "realsense":
                        # Forçou RealSense mas deu erro: cria Dummy/Simulador
                        state.active_source = FallbackSource(source_input=0)
                        state.is_realsense_active = False
                    else:
                        # Auto mode: fallback para webcam comum
                        print("[CORE] Auto-mode: Trocando automaticamente para FallbackSource...")
                        state.active_source = FallbackSource(source_input=0)
                        state.is_realsense_active = False
            elif current_source_type == "webcam":
                state.active_source = FallbackSource(source_input=0)
                state.is_realsense_active = False
            elif current_source_type == "laptop":
                # Câmera integrada do notebook — tenta índice 1 primeiro,
                # pois o índice 0 geralmente é ocupado por uma câmera USB ou RealSense.
                # Se não encontrar no índice 1, faz fallback para índice 0.
                try:
                    candidate = FallbackSource(source_input=1)
                    ok, test_frame, _ = candidate.read_frames()
                    if ok and test_frame is not None:
                        state.active_source = candidate
                        print("[CORE] Câmera do notebook detectada no índice 1.")
                    else:
                        candidate.release()
                        raise ValueError("Índice 1 sem sinal")
                except Exception:
                    print("[CORE] Fallback: câmera do notebook no índice 0.")
                    state.active_source = FallbackSource(source_input=0)
                state.is_realsense_active = False
            elif current_source_type == "video":
                state.active_source = FallbackSource(source_input=state.video_file_path)
                state.is_realsense_active = False
            else:
                # Fallback genérico caso tudo falhe
                state.active_source = FallbackSource(source_input=0)
                state.is_realsense_active = False
                
            last_source_type = current_source_type
            frame_count = 0
            fps_time = time.time()

        if state.active_source is None:
            time.sleep(0.1)
            continue

        # Captura os frames (Cor e Profundidade)
        success, color_frame, depth_frame = state.active_source.read_frames()
        
        if not success or color_frame is None:
            time.sleep(0.01)
            continue
            
        # Executa a inferência YOLOv8 e extrai os 3 componentes (Objeto, Cor, Distância)
        detections = []
        annotated_frame = color_frame.copy()
        

            
        if state.enable_yolo and state.yolo_engine is not None:
            try:
                yolo_detections = state.yolo_engine.process(color_frame, depth_frame, state.active_source)
                annotated_frame = state.yolo_engine.draw_overlay(annotated_frame, yolo_detections)
                detections.extend(yolo_detections)
            except Exception as e:
                print(f"[CORE] Erro durante inferência YOLOv8: {e}")
                
        # Executa o reconhecimento facial se estiver habilitado
        if state.enable_face_rec:
            if state.face_engine is None:
                try:
                    from vision.face_engine import FaceRecognitionEngine
                    state.face_engine = FaceRecognitionEngine()
                except Exception as e:
                    print(f"[CORE] Falha ao inicializar FaceRecognitionEngine: {e}")
            
            if state.face_engine is not None:
                try:
                    face_detections = state.face_engine.process(color_frame, depth_frame, state.active_source)
                    annotated_frame = state.face_engine.draw_overlay(annotated_frame, face_detections)
                    detections.extend(face_detections)
                except Exception as e:
                    print(f"[CORE] Erro durante inferência facial: {e}")
                
        # No início da iteração, capturar o tempo inicial e o modo de visualização
        start_time = time.time()
        with state.lock:
            current_view_mode = state.view_mode

        # Calcula o FPS
        frame_count += 1
        elapsed = time.time() - fps_time
        if elapsed >= 1.0:
            fps = frame_count / elapsed
            frame_count = 0
            fps_time = time.time()

        # Estruturar o pacote de transmissão básico
        payload = {
            "fps": round(fps, 1),
            "is_realsense": state.is_realsense_active,
            "detections": detections,
            "view_mode": current_view_mode
        }

        try:
            # Compressão e codificação seletiva: economiza CPU e banda de rede
            if current_view_mode == "rgb":
                _, color_jpg = cv2.imencode('.jpg', annotated_frame, [int(cv2.IMWRITE_JPEG_QUALITY), 80])
                color_base64 = base64.b64encode(color_jpg).decode('utf-8')
                payload["color_frame"] = "data:image/jpeg;base64," + color_base64
                
            elif current_view_mode == "depth":
                depth_colormap = state.active_source.get_depth_colormap()
                if depth_colormap is None:
                    depth_colormap = np.zeros_like(color_frame)
                _, depth_jpg = cv2.imencode('.jpg', depth_colormap, [int(cv2.IMWRITE_JPEG_QUALITY), 80])
                depth_base64 = base64.b64encode(depth_jpg).decode('utf-8')
                payload["depth_frame"] = "data:image/jpeg;base64," + depth_base64
                
            elif current_view_mode == "edge":
                gray = cv2.cvtColor(color_frame, cv2.COLOR_BGR2GRAY)
                blurred = cv2.GaussianBlur(gray, (5, 5), 0)
                edges = cv2.Canny(blurred, 40, 120)
                edge_bgr = cv2.cvtColor(edges, cv2.COLOR_GRAY2BGR)
                edge_bgr[edges > 0] = [255, 220, 0]  # Âmbar neon
                _, edge_jpg = cv2.imencode('.jpg', edge_bgr, [int(cv2.IMWRITE_JPEG_QUALITY), 75])
                edge_base64 = base64.b64encode(edge_jpg).decode('utf-8')
                payload["edge_frame"] = "data:image/jpeg;base64," + edge_base64
                
            elif current_view_mode == "motion":
                gray = cv2.cvtColor(color_frame, cv2.COLOR_BGR2GRAY)
                if prev_gray is not None:
                    diff = cv2.absdiff(prev_gray, gray)
                    _, motion_mask = cv2.threshold(diff, 20, 255, cv2.THRESH_BINARY)
                    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
                    motion_mask = cv2.dilate(motion_mask, kernel, iterations=2)
                    motion_bgr = np.zeros_like(color_frame)
                    motion_bgr[motion_mask > 0] = [226, 43, 138]  # Magenta neon
                    motion_overlay = cv2.addWeighted(color_frame, 0.25, motion_bgr, 0.85, 0)
                else:
                    motion_overlay = np.zeros_like(color_frame)
                _, motion_jpg = cv2.imencode('.jpg', motion_overlay, [int(cv2.IMWRITE_JPEG_QUALITY), 75])
                motion_base64 = base64.b64encode(motion_jpg).decode('utf-8')
                payload["motion_frame"] = "data:image/jpeg;base64," + motion_base64

            # Atualiza prev_gray de forma rápida para futura detecção de movimento
            prev_gray = cv2.cvtColor(color_frame, cv2.COLOR_BGR2GRAY)

            # Enviar dados para os clientes conectados
            asyncio.run_coroutine_threadsafe(
                manager.broadcast_json(payload), 
                main_loop
            )
            
            # Publicação nos tópicos do ROS 2 se disponível
            if ROS2_AVAILABLE and ros2_node is not None:
                try:
                    if ros2_detection_pub is not None:
                        from std_msgs.msg import String
                        det_msg = String()
                        det_msg.data = json.dumps(detections)
                        ros2_detection_pub.publish(det_msg)
                        
                    if ros2_image_pub is not None and annotated_frame is not None:
                        from sensor_msgs.msg import Image
                        stamp = ros2_node.get_clock().now().to_msg()
                        img_msg = Image()
                        img_msg.header.stamp = stamp
                        img_msg.header.frame_id = "camera_color_optical_frame"
                        img_msg.height = annotated_frame.shape[0]
                        img_msg.width = annotated_frame.shape[1]
                        img_msg.encoding = "bgr8"
                        img_msg.is_bigendian = 0
                        img_msg.step = annotated_frame.shape[1] * 3
                        img_msg.data = annotated_frame.tobytes()
                        ros2_image_pub.publish(img_msg)
                except Exception as ros_err:
                    pass
            
        except Exception as e:
            print(f"[CORE] Erro de compressão/transmissão: {e}")
            
        # Controlar taxa de frames dinamicamente para atingir ~30 FPS (33ms por loop)
        elapsed_loop = time.time() - start_time
        sleep_time = max(0.001, 0.033 - elapsed_loop)
        time.sleep(sleep_time)

    print("[CORE] Loop de processamento de vídeo finalizado.")


# --- ENDPOINTS HTTP ---

@app.get("/", response_class=HTMLResponse)
async def get_dashboard(request: Request):
    """Retorna a página HTML do dashboard."""
    return templates.TemplateResponse(request=request, name="index.html", context={"realsense_available": REALSENSE_AVAILABLE})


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
                    if "enable_yolo" in cmd:
                        state.enable_yolo = bool(cmd["enable_yolo"])
                    if "enable_face_rec" in cmd:
                        state.enable_face_rec = bool(cmd["enable_face_rec"])
                    if "view_mode" in cmd:
                        state.view_mode = str(cmd["view_mode"])
                print(f"[WS] Configurações atualizadas: {cmd}")
                
    except WebSocketDisconnect:
        manager.disconnect(websocket)
    except Exception as e:
        print(f"[WS] Erro na conexão: {e}")
        manager.disconnect(websocket)


# --- EVENTOS DE INICIALIZAÇÃO E SHUTDOWN ---

main_loop = None

@app.on_event("startup")
def startup_event():
    """Inicia a thread de processamento ao ligar o servidor FastAPI."""
    global main_loop
    main_loop = asyncio.get_event_loop()
    
    # Inicia a thread de processamento de visão
    state.thread = threading.Thread(target=video_processing_loop, daemon=True)
    state.thread.start()
    print("[SYS] Servidor iniciado e thread de visão ativada.")

@app.on_event("shutdown")
def shutdown_event():
    """Libera os recursos de captura de imagem e encerra a thread ao desligar o servidor."""
    state.is_running = False
    if state.thread:
        state.thread.join(timeout=2.0)
    if state.active_source:
        state.active_source.release()
        
    # Finalizar ROS 2 se inicializado
    global ROS2_AVAILABLE, ros2_node
    if ROS2_AVAILABLE:
        try:
            if ros2_node:
                ros2_node.destroy_node()
            import rclpy
            if rclpy.ok():
                rclpy.shutdown()
        except Exception:
            pass
            
    print("[SYS] Servidor desligado e recursos limpos.")


if __name__ == "__main__":
    import uvicorn
    # Executa o uvicorn localmente na porta 8000
    uvicorn.run(app, host="127.0.0.1", port=8000)
