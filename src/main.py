#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import asyncio
import base64
import json
import threading
import time
import os
from contextlib import asynccontextmanager
from typing import Set, Dict, Any, Optional

from fastapi import FastAPI, WebSocket, WebSocketDisconnect, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel

from vision.interfaces import FrameSource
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
        self.input_source_type: str = "auto"  # auto, realsense, webcam, video
        self.video_file_path: str = "video.mp4"
        self.yolo_threshold: float = 0.45
        self.yolo_model_name: str = "yolov8n.pt"  # yolov8n.pt, yolov8s.pt, yolov8m.pt, custom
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

# Caminhos absolutos das pastas do projeto
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
static_dir = os.path.join(BASE_DIR, "static")
templates_dir = os.path.join(BASE_DIR, "templates")

# Criar pastas caso não existam
os.makedirs(static_dir, exist_ok=True)
os.makedirs(templates_dir, exist_ok=True)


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
    
    # Inicializa o pipeline de processamento visual
    pipeline = VisionPipeline()
    
    # Inicializa o modelo YOLOv8 com o modelo selecionado no estado
    try:
        state.yolo_engine = YoloEngine(model_path=state.yolo_model_name, threshold=state.yolo_threshold)
    except Exception as e:
        print(f"[CORE] Erro fatal ao carregar YOLO: {e}")
        state.is_running = False
        return

    last_source_type = None
    fps_time = time.time()
    frame_count = 0
    fps = 0.0

    while state.is_running:
        with state.lock:
            current_source_type = state.input_source_type
            current_threshold = state.yolo_threshold
            current_yolo_model = state.yolo_model_name
            
        # Atualiza o limiar do YOLO se foi alterado
        if state.yolo_engine.threshold != current_threshold:
            state.yolo_engine.threshold = current_threshold
            
        # Atualiza o modelo do YOLO se foi alterado em tempo de execução
        engine_model = getattr(state.yolo_engine, "model_path", "")
        target_model = current_yolo_model
        if target_model == "custom":
            target_model = os.path.join("models", "best.pt")
        elif not os.path.isabs(target_model) and not "/" in target_model and not "\\" in target_model:
            target_model = os.path.join("models", target_model)
            
        if os.path.normpath(engine_model) != os.path.normpath(target_model):
            state.yolo_engine.change_model(current_yolo_model)
            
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
            elif current_source_type == "screen":
                try:
                    from vision.screen_source import ScreenSource
                    state.active_source = ScreenSource()
                except Exception as e:
                    print(f"[CORE] Falha ao iniciar ScreenSource: {e}")
                    state.active_source = FallbackSource(source_input=0)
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
            # Processa e codifica a imagem de visualização encapsulada no pipeline
            frame_base64 = pipeline.process_view(
                current_view_mode, 
                color_frame, 
                depth_frame, 
                state.active_source, 
                annotated_frame
            )
            key_name = "color" if current_view_mode == "rgb" else current_view_mode
            payload[f"{key_name}_frame"] = frame_base64

            # Enviar dados para os clientes conectados
            if main_loop is not None:
                asyncio.run_coroutine_threadsafe(
                    manager.broadcast_json(payload), 
                    main_loop
                )
            
            # Publicação nos tópicos do ROS 2 se disponível
            # (mensagens pré-alocadas fora do loop para reduzir pressão no GC)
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
            
        # Controlar taxa de frames dinamicamente para atingir ~30 FPS (33ms por loop)
        elapsed_loop = time.time() - start_time
        sleep_time = max(0.001, 0.033 - elapsed_loop)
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
    
    # Inicia a thread de processamento de visão
    state.thread = threading.Thread(target=video_processing_loop, daemon=True)
    state.thread.start()
    print("[SYS] Servidor iniciado e thread de visão ativada.")
    
    yield  # ——— APLICAÇÃO RODANDO ———
    
    # ——— SHUTDOWN ———
    state.is_running = False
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
                    if "yolo_model" in cmd:
                        state.yolo_model_name = str(cmd["yolo_model"])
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


if __name__ == "__main__":
    import uvicorn
    # Executa o uvicorn localmente na porta 8000
    uvicorn.run(app, host="127.0.0.1", port=8000)
