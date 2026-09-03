#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import cv2
import numpy as np
import os
import threading
from typing import Tuple, Any, Dict, List, Optional
from .interfaces import FrameSource, PerceptionEngine

# Patch de segurança para PyTorch 2.6+ se necessário
try:
    import torch
    original_load = torch.load
    def patched_load(*args, **kwargs):
        kwargs['weights_only'] = False
        return original_load(*args, **kwargs)
    torch.load = patched_load
except Exception:
    pass

from ultralytics import YOLO

class ColorAnalyzer:
    """
    Componente para analisar e classificar a cor dominante de um objeto
    dentro de sua caixa delimitadora (bounding box).
    """
    
    @staticmethod
    def get_dominant_color(frame: np.ndarray, box: Tuple[int, int, int, int]) -> str:
        """
        Analisa o recorte da bounding box, converte para HSV e classifica a cor.
        Aplica uma máscara para ignorar pixels neutros (sombras e reflexos) ao calcular a matiz média.
        """
        x1, y1, x2, y2 = box
        h, w, _ = frame.shape
        
        # Garantir limites da imagem
        x1, y1 = max(0, x1), max(0, y1)
        x2, y2 = min(w, x2), min(h, y2)
        
        if (x2 - x1) < 5 or (y2 - y1) < 5:
            return "Indefinida"
            
        # Reduzir a caixa de análise para focar no centro do objeto e evitar o fundo
        box_w = x2 - x1
        box_h = y2 - y1
        cx1 = x1 + int(box_w * 0.25)
        cx2 = x2 - int(box_w * 0.25)
        cy1 = y1 + int(box_h * 0.25)
        cy2 = y2 - int(box_h * 0.25)
        
        # Garante tamanho mínimo após encolher
        if (cx2 - cx1) < 2 or (cy2 - cy1) < 2:
            cx1, cx2, cy1, cy2 = x1, x2, y1, y2
            
        crop = frame[cy1:cy2, cx1:cx2]
        
        # Proteção contra recorte vazio
        if crop is None or crop.size == 0:
            return "Indefinida"
            
        # Converter para HSV
        hsv = cv2.cvtColor(crop, cv2.COLOR_BGR2HSV)
        
        # Extrair canais individuais
        h_chan = hsv[:, :, 0]
        s_chan = hsv[:, :, 1]
        v_chan = hsv[:, :, 2]
        
        # Calcular médias globais para determinar se o objeto inteiro é neutro
        mean_s = np.mean(s_chan)
        mean_v = np.mean(v_chan)
        
        # Classificação inicial para cores neutras globais
        if mean_v < 40:
            return "Preto"
        elif mean_s < 40 and mean_v > 180:
            return "Branco"
        elif mean_s < 45:
            return "Cinza"
            
        # Para objetos coloridos, filtrar pixels neutros (sombras V < 45 ou reflexos/desbotados S < 45)
        non_neutral_mask = (v_chan >= 45) & (s_chan >= 45)
        
        # Se restarem pixels coloridos após a filtragem, calcula a matiz (Hue) média deles
        if np.any(non_neutral_mask):
            mean_h = np.mean(h_chan[non_neutral_mask])
        else:
            mean_h = np.mean(h_chan)
            
        # Classificação de cor baseada em limiares HSV típicos (H de 0 a 180 no OpenCV)
        if mean_h < 8 or mean_h > 172:
            return "Vermelho"
        elif 8 <= mean_h < 22:
            return "Laranja"
        elif 22 <= mean_h < 38:
            return "Amarelo"
        elif 38 <= mean_h < 85:
            return "Verde"
        elif 85 <= mean_h < 130:
            return "Azul"
        elif 130 <= mean_h <= 172:
            return "Roxo"
            
        return "Indefinida"


class DistanceEstimator:
    """
    Componente para medir/estimar a distância física até um objeto.
    Usa dados do sensor RealSense ou calcula a estimativa de tamanho para simulação.
    """
    
    # Dicionário de alturas reais padrão em metros para objetos comuns
    # para usar na fórmula de pinhole em simulação
    REAL_HEIGHTS = {
        "person": 1.70,
        "bottle": 0.25,
        "cup": 0.12,
        "chair": 0.90,
        "dining table": 0.75,
        "tv": 0.60,
        "laptop": 0.25,
        "cell phone": 0.15,
        "book": 0.20,
        "backpack": 0.45,
        "handbag": 0.35,
        "umbrella": 0.80,
        "trakinas": 0.15,
    }
    
    @staticmethod
    def get_distance(
        source: FrameSource, 
        center: Tuple[int, int], 
        class_name: str, 
        box_height: int,
        is_simulation: bool,
        y2: Optional[int] = None,
        frame_height: Optional[int] = None,
        box_width: Optional[int] = None
    ) -> float:
        """
        Calcula a distância. Se for simulação, usa estimativa de tamanho.
        Se for RealSense física, lê a profundidade direta do sensor com tratamento de ruído.
        """
        cx, cy = center
        
        if not is_simulation:
            # Captura real da RealSense
            dist = source.get_distance_at(cx, cy)
            
            # Tratamento de ruído/sombras: se a profundidade for 0, 
            # testar uma pequena matriz de vizinhança (3x3) e pegar a mediana dos não nulos
            if dist == 0.0:
                dists = []
                for dy in [-5, 0, 5]:
                    for dx in [-5, 0, 5]:
                        d_val = source.get_distance_at(cx + dx, cy + dy)
                        if d_val > 0.0:
                            dists.append(d_val)
                if dists:
                    dist = float(np.median(dists))
            
            # Limites físicos de segurança do sensor
            if 0.1 < dist < 12.0:
                return round(dist, 2)
                
        # --- ESTIMATIVA DE SIMULAÇÃO / WEBCAM ---
        # Se for simulação ou se a leitura do sensor falhou (dist = 0.0)
        # Fórmula: Distância = (Altura_Real_Objeto * Distância_Focal_Simulada) / Altura_Pixel_Objeto
        # Distância focal típica simulada para 640x480 é ~500 pixels
        focal_length = 550.0
        real_h = DistanceEstimator.REAL_HEIGHTS.get(class_name, 0.35) # Default 35cm
        
        # Ajuste de calibração para pessoas sentadas em frente à webcam (monocular):
        # Se for uma pessoa e a caixa de detecção tocar ou estiver próxima do limite inferior da imagem,
        # ou se a proporção de aspecto (altura/largura) indicar um corpo cortado/sentado (geralmente < 2.0).
        if class_name == "person":
            is_upper_body = False
            if y2 is not None and frame_height is not None and y2 > (frame_height - 70):
                is_upper_body = True
            if box_width is not None and box_width > 0:
                aspect_ratio = box_height / box_width
                if aspect_ratio < 2.0:
                    is_upper_body = True
            
            if is_upper_body:
                real_h = 0.65  # Altura média estimada de cabeça e tronco (pessoa sentada)
        
        est_dist = (real_h * focal_length) / max(1, box_height)
        
        # Adiciona um limitador plausível para simulação
        return round(max(0.25, min(est_dist, 8.0)), 2)


class YoloEngine(PerceptionEngine):
    """
    Motor de processamento principal que combina YOLOv8, ColorAnalyzer e DistanceEstimator.
    """
    
    def __init__(self, model_path: str = "yolov8n.pt", threshold: float = 0.45):
        self.lock = threading.RLock()
        
        if model_path == "custom":
            model_path = os.path.join("models", "best.pt")
            
        # Se for um nome simples de modelo (ex: 'yolov8n.pt'), direciona para a pasta 'models/'
        if not os.path.isabs(model_path) and not "/" in model_path and not "\\" in model_path:
            os.makedirs("models", exist_ok=True)
            model_path = os.path.join("models", model_path)

        # Se o modelo base resolvido for yolov8n.pt, tenta carregar o modelo personalizado primeiro
        if os.path.basename(model_path) == "yolov8n.pt":
            candidates = [
                os.path.join("models", "best.pt"),
                os.path.join("models", "custom_yolo.pt"),
                "custom_yolo.pt"
            ]
            for candidate in candidates:
                if os.path.exists(candidate):
                    model_path = candidate
                    print(f"[YOLO] Modelo personalizado detectado e priorizado: '{model_path}'")
                    break

        self.model_path = model_path
        self.threshold = threshold
        self.model = None
        self.track_history = {}
        self.track_ttl = {}
        
        self.init_model()
        
    def init_model(self) -> None:
        """Carrega o modelo YOLOv8."""
        with self.lock:
            # Se o modelo não existir localmente no CWD, tenta procurar em outros locais
            if not os.path.exists(self.model_path):
                # Tentar verificar a pasta raiz do outro projeto de robótica
                ref_path = "C:/Users/mayco/Documents/GitHub/UNIP_Droidians_Robotics/yolov8n.pt"
                if os.path.exists(ref_path) and self.model_path == "yolov8n.pt":
                    self.model_path = ref_path
                    print(f"[YOLO] Usando pesos YOLOv8 existentes em: {ref_path}")
                else:
                    print(f"[YOLO] Pesos não encontrados em '{self.model_path}'. O Ultralytics irá baixá-los automaticamente.")
                    
            self.model = YOLO(self.model_path)
            try:
                import torch
                if torch.cuda.is_available():
                    self.model.to("cuda")
                    print("[YOLO] Modelo enviado para aceleração de GPU (CUDA)")
            except Exception as e:
                print(f"[YOLO] Erro ao mover modelo para GPU: {e}")
            print(f"[YOLO] Modelo inicializado com sucesso de: {self.model_path} (Limiar: {self.threshold})")

    def change_model(self, new_model_name: str) -> None:
        """Altera dinamicamente os pesos do YOLOv8 em tempo de execução de forma thread-safe."""
        # Resolvendo o caminho de destino no mesmo padrão do construtor
        resolved_path = new_model_name
        if resolved_path == "custom":
            resolved_path = os.path.join("models", "best.pt")
        elif not os.path.isabs(resolved_path) and not "/" in resolved_path and not "\\" in resolved_path:
            resolved_path = os.path.join("models", resolved_path)
            
        with self.lock:
            if self.model_path and os.path.normpath(self.model_path) == os.path.normpath(resolved_path):
                return
                
        print(f"[YOLO] Mudando modelo de '{self.model_path}' para '{resolved_path}'...")
        
        # Verificar existência se for um modelo local customizado
        if not os.path.exists(resolved_path) and ("best.pt" in resolved_path or "custom" in resolved_path):
            print(f"[YOLO] ERRO: O modelo personalizado em '{resolved_path}' não foi encontrado. Certifique-se de realizar o treinamento e salvar em 'models/best.pt'.")
            return
            
        try:
            # Carrega fora do lock para não travar o loop de câmera enquanto baixa/processa
            new_model = YOLO(resolved_path)
            try:
                import torch
                if torch.cuda.is_available():
                    new_model.to("cuda")
                    print("[YOLO] Novo modelo enviado para aceleração de GPU (CUDA)")
            except Exception as e:
                print(f"[YOLO] Erro ao mover novo modelo para GPU: {e}")
            
            with self.lock:
                self.model = new_model
                self.model_path = resolved_path
            
            self.reset_tracker()
                
            print(f"[YOLO] Modelo carregado com sucesso: '{resolved_path}'")
            
            # Limpeza ativa da memória GPU (CUDA cache) para evitar vazamento de memória (VRAM)
            import gc
            gc.collect()
            try:
                import torch
                if torch.cuda.is_available():
                    torch.cuda.empty_cache()
                    print("[YOLO] Memória de cache da GPU (CUDA) limpa com sucesso.")
            except ImportError:
                pass
        except Exception as e:
            print(f"[YOLO] Falha ao alternar para o modelo '{resolved_path}': {e}")

    def reset_tracker(self) -> None:
        """Reseta o estado do rastreador ByteTrack e limpa históricos."""
        with self.lock:
            if self.model is not None and hasattr(self.model, 'predictor') and self.model.predictor is not None:
                if hasattr(self.model.predictor, 'trackers') and self.model.predictor.trackers:
                    try:
                        for tracker in self.model.predictor.trackers:
                            if tracker is not None:
                                tracker.reset()
                        print("[YOLO] Rastreador resetado com sucesso.")
                    except Exception as e:
                        print(f"[YOLO] Erro ao resetar rastreador: {e}")
            self.track_history.clear()
            self.track_ttl.clear()

    def process(self, color_frame: np.ndarray, depth_frame: Optional[np.ndarray], source: FrameSource, tracking_enabled: bool = True) -> List[Dict[str, Any]]:
        """
        Processa o frame e retorna a lista de objetos estruturados com cor, distância, ID de rastreamento e coordenadas 3D.
        """
        # Acessa o modelo de forma thread-safe copiando a referência
        with self.lock:
            current_model = self.model
            
        if current_model is None:
            return []
            
        # Detecção de objetos YOLOv8
        # Otimização: se rodando em CPU (sem CUDA), reduz imgsz para 320 para acelerar a inferência
        device_target = "cpu"
        try:
            import torch
            if torch.cuda.is_available():
                device_target = "cuda"
        except Exception:
            pass
        
        imgsz = 320 if device_target == "cpu" else 640
        use_half = (device_target == "cuda")
        
        # Decide se usa predição simples ou rastreamento (ByteTrack)
        if tracking_enabled:
            results = current_model.track(color_frame, persist=True, tracker="bytetrack.yaml", conf=self.threshold, iou=0.45, verbose=False, imgsz=imgsz, half=use_half, device=device_target)
        else:
            results = current_model(color_frame, conf=self.threshold, iou=0.45, verbose=False, imgsz=imgsz, half=use_half, device=device_target)
        
        detections = []
        is_sim = hasattr(source, "source_input") # Se tiver "source_input", é a classe FallbackSource (Simulação)
        
        if results and len(results) > 0:
            result = results[0]
            boxes = result.boxes
            
            for box in boxes:
                xyxy = box.xyxy[0].cpu().numpy()
                x1, y1, x2, y2 = int(xyxy[0]), int(xyxy[1]), int(xyxy[2]), int(xyxy[3])
                
                conf = float(box.conf[0].cpu().numpy())
                cls_id = int(box.cls[0].cpu().numpy())
                class_name = current_model.names[cls_id]
                
                # Coordenadas centrais da caixa
                cx = x1 + (x2 - x1) // 2
                cy = y1 + (y2 - y1) // 2
                
                # Obtém o ID de rastreamento se disponível
                track_id = None
                if tracking_enabled and hasattr(box, 'id') and box.id is not None:
                    track_id = int(box.id[0].cpu().numpy())
                
                # 1. Obter Cor Dominante
                color_name = ColorAnalyzer.get_dominant_color(color_frame, (x1, y1, x2, y2))
                
                # Validação de tamanho e cor para pacotes de Trakinas (evita falsos positivos em braços, pernas ou fundo)
                if "trakinas" in class_name.lower():
                    box_width = x2 - x1
                    box_height = y2 - y1
                    frame_h, frame_w = color_frame.shape[:2]
                    
                    # 1. Filtro de tamanho máximo relativo ao frame (relaxado para permitir close-ups)
                    if box_height > frame_h * 0.80 or box_width > frame_w * 0.80:
                        continue
                        
                    # 2. Filtro de cor dominante neutra
                    if color_name in ["Preto", "Branco", "Cinza", "Indefinida"]:
                        continue
                
                # 2. Obter Distância (sensor RealSense ou estimativa)
                distance = DistanceEstimator.get_distance(
                    source=source,
                    center=(cx, cy),
                    class_name=class_name,
                    box_height=(y2 - y1),
                    is_simulation=is_sim,
                    y2=y2,
                    frame_height=color_frame.shape[0],
                    box_width=(x2 - x1)
                )
                
                # 3. Obter coordenadas espaciais 3D (X, Y, Z) e Azimute (Bearing)
                # Parâmetros intrínsecos obtidos dinamicamente da fonte (suporta RealSense D457)
                fx, fy, img_cx, img_cy = source.get_intrinsics()
                
                z_spatial = distance
                x_spatial = (cx - img_cx) * z_spatial / fx if fx != 0 else 0.0
                y_spatial = (img_cy - cy) * z_spatial / fy if fy != 0 else 0.0  # Inverter Y para que cima seja positivo
                
                # Calcular bearing (azimute lateral em graus)
                # bearing positivo = direita, negativo = esquerda
                if z_spatial > 0:
                    bearing = float(np.arctan2(x_spatial, z_spatial) * (180.0 / np.pi))
                else:
                    bearing = 0.0
                
                # Atualizar histórico de trajetórias para alvos rastreados
                if track_id is not None:
                    # Rastro a partir dos pés para pessoas, e a partir da base/centro do objeto para os demais
                    pt = (cx, y2) if class_name == "person" else (cx, cy)
                    if track_id not in self.track_history:
                        self.track_history[track_id] = []
                    self.track_history[track_id].append(pt)
                    self.track_history[track_id] = self.track_history[track_id][-30:]  # Limita a 30 pontos
                    self.track_ttl[track_id] = 60  # Tempo de vida de 60 frames
                
                detections.append({
                    "class": class_name,
                    "class_id": cls_id,
                    "confidence": conf,
                    "box": [x1, y1, x2, y2],
                    "center": (cx, cy),
                    "color": color_name,
                    "distance": distance,
                    "x_spatial": round(x_spatial, 2),
                    "y_spatial": round(y_spatial, 2),
                    "z_spatial": round(z_spatial, 2),
                    "bearing": round(bearing, 1),
                    "track_id": track_id
                })
        
        # Gerenciamento de TTL para limpar histórico de tracks inativos
        if tracking_enabled:
            current_ids = {det["track_id"] for det in detections if det["track_id"] is not None}
            expired_ids = []
            for tid in list(self.track_history.keys()):
                if tid not in current_ids:
                    self.track_ttl[tid] = self.track_ttl.get(tid, 0) - 1
                    if self.track_ttl[tid] <= 0:
                        expired_ids.append(tid)
            for tid in expired_ids:
                if tid in self.track_history:
                    del self.track_history[tid]
                if tid in self.track_ttl:
                    del self.track_ttl[tid]
                
        return detections

    def draw_overlay(self, color_frame: np.ndarray, results: List[Dict[str, Any]], show_trajectory: bool = True) -> np.ndarray:
        """
        Desenha as caixas delimitadoras, o rastro de trajetória e o texto contendo "Objeto #ID | Cor | Coordenadas XYZ" no frame.
        """
        annotated_frame = color_frame

        
        # 1. Desenhar trajetórias (fundo do overlay) se show_trajectory estiver ativado
        if show_trajectory and len(self.track_history) > 0:
            mask = np.zeros_like(annotated_frame)
            
            color_map = {
                "Vermelho": (0, 0, 255),
                "Laranja": (0, 165, 255),
                "Amarelo": (0, 255, 255),
                "Verde": (0, 255, 0),
                "Azul": (255, 229, 0), # BGR ciano/azul
                "Roxo": (255, 0, 128),
                "Preto": (80, 80, 80),
                "Branco": (255, 255, 255),
                "Cinza": (128, 128, 128)
            }
            
            for det in results:
                track_id = det.get("track_id")
                if track_id is not None and track_id in self.track_history:
                    pts = self.track_history[track_id]
                    if len(pts) > 1:
                        det_color = color_map.get(det["color"], (0, 255, 255))
                        for i in range(1, len(pts)):
                            p1 = pts[i - 1]
                            p2 = pts[i]
                            alpha = float(i) / len(pts)
                            thickness = int(1 + 2 * alpha)
                            
                            cv2.line(mask, p1, p2, det_color, thickness, cv2.LINE_AA)
                            if i == len(pts) - 1 or i % 5 == 0:
                                cv2.circle(mask, p2, 2, det_color, -1, cv2.LINE_AA)
            
            mask_gray = cv2.cvtColor(mask, cv2.COLOR_BGR2GRAY)
            active_pixels = mask_gray > 0
            if np.any(active_pixels):
                annotated_frame[active_pixels] = cv2.addWeighted(
                    mask, 0.7, annotated_frame, 0.3, 0
                )[active_pixels]
        
        # 2. Desenhar caixas delimitadoras e rótulos
        for det in results:
            x1, y1, x2, y2 = det["box"]
            cls_name = det["class"]
            conf = det["confidence"]
            color_name = det["color"]
            x_sp = det["x_spatial"]
            y_sp = det["y_spatial"]
            z_sp = det["z_spatial"]
            track_id = det.get("track_id")
            
            # Formatar o texto exibindo o nome do objeto, opcionalmente ID de rastreamento, cor e as coordenadas espaciais
            if track_id is not None:
                label = f"{cls_name.upper()} #{track_id} | {color_name} | XYZ:[{x_sp:.2f}, {y_sp:.2f}, {z_sp:.2f}]m"
            else:
                label = f"{cls_name.upper()} | {color_name} | XYZ:[{x_sp:.2f}, {y_sp:.2f}, {z_sp:.2f}]m"
            
            # Escolher cor do overlay (Verde Neon)
            overlay_color = (0, 255, 0)
            
            # Encolher o retângulo 8% em cada lado (mais justo ao objeto detectado)
            shrink = 0.08
            dx = int((x2 - x1) * shrink)
            dy = int((y2 - y1) * shrink)
            x1 = x1 + dx
            y1 = y1 + dy
            x2 = x2 - dx
            y2 = y2 - dy

            # Caixa delimitadora
            cv2.rectangle(annotated_frame, (x1, y1), (x2, y2), overlay_color, 2)
            
            # Retângulo de fundo para o texto
            font = cv2.FONT_HERSHEY_SIMPLEX
            font_scale = 0.45
            thickness = 1
            (text_w, text_h), baseline = cv2.getTextSize(label, font, font_scale, thickness)
            
            text_y1 = max(y1 - 25, 0)
            cv2.rectangle(
                annotated_frame, 
                (x1, text_y1), 
                (x1 + text_w + 10, text_y1 + text_h + 10), 
                overlay_color, 
                -1
            )
            
            # Escrever o texto em preto sobre o retângulo verde neon
            cv2.putText(
                annotated_frame,
                label,
                (x1 + 5, text_y1 + text_h + 5),
                font,
                font_scale,
                (0, 0, 0),
                thickness,
                cv2.LINE_AA
            )
            
            # Desenhar um pequeno ponto no centro do objeto
            cx, cy = det["center"]
            cv2.circle(annotated_frame, (cx, cy), 4, (0, 0, 255), -1)
            
        return annotated_frame


class RoboflowEngine(PerceptionEngine):
    """
    Motor de processamento que consome a API de Workflows do Roboflow (Nuvem).
    Mantém a mesma compatibilidade de coordenadas, cor, distância e rastreamento.
    """
    
    def __init__(self, threshold: float = 0.45):
        self.lock = threading.RLock()
        self.threshold = threshold
        self.model_path = "roboflow"
        self.track_history = {}
        self.track_ttl = {}
        self.client = None
        self.api_key = ""
        self.workspace_name = ""
        self.workflow_id = ""
        self.api_url = ""
        
        self.load_config()
        self.init_client()

    def load_config(self) -> None:
        # Tentar ler do arquivo .env no diretório raiz do projeto
        env_path = ".env"
        if os.path.exists(env_path):
            try:
                with open(env_path, "r", encoding="utf-8") as f:
                    for line in f:
                        line = line.strip()
                        if not line or line.startswith("#") or "=" not in line:
                            continue
                        key, val = line.split("=", 1)
                        key = key.strip()
                        val = val.strip().strip('"').strip("'")
                        if key == "ROBOFLOW_API_KEY":
                            self.api_key = val
                        elif key == "ROBOFLOW_WORKSPACE":
                            self.workspace_name = val
                        elif key == "ROBOFLOW_WORKFLOW":
                            self.workflow_id = val
                        elif key == "ROBOFLOW_API_URL":
                            self.api_url = val
            except Exception as e:
                print(f"[Roboflow] Erro ao ler arquivo .env: {e}")
                
        # Fallback para variáveis de ambiente
        if not self.api_key:
            self.api_key = os.environ.get("ROBOFLOW_API_KEY", "")
        if not self.workspace_name:
            self.workspace_name = os.environ.get("ROBOFLOW_WORKSPACE", "")
        if not self.workflow_id:
            self.workflow_id = os.environ.get("ROBOFLOW_WORKFLOW", "")
        if not self.api_url:
            self.api_url = os.environ.get("ROBOFLOW_API_URL", "https://detect.roboflow.com")

        print(f"[Roboflow] Configs: Workspace='{self.workspace_name}', Workflow='{self.workflow_id}', URL='{self.api_url}', Key={'Configurada' if self.api_key else 'AUSENTE'}")

    def init_client(self) -> None:
        # Sem credenciais nao ha fallback silencioso: o engine fica inativo e
        # diz exatamente o que falta, em vez de falhar depois com erro de HTTP.
        faltando = [nome for nome, valor in (
            ("ROBOFLOW_API_KEY", self.api_key),
            ("ROBOFLOW_WORKSPACE", self.workspace_name),
            ("ROBOFLOW_WORKFLOW", self.workflow_id),
        ) if not valor]
        if faltando:
            print(
                "[Roboflow] AVISO: engine desativado. Variaveis ausentes: "
                + ", ".join(faltando)
                + ". Configure-as no arquivo '.env' (veja .env.example)."
            )
            self.client = None
            return
            
        try:
            from inference_sdk import InferenceHTTPClient
            # Tentar o método moderno de inicialização .init() primeiro para compatibilidade com versões mais recentes
            if hasattr(InferenceHTTPClient, "init"):
                self.client = InferenceHTTPClient.init(
                    api_url=self.api_url,
                    api_key=self.api_key
                )
            else:
                self.client = InferenceHTTPClient(
                    api_url=self.api_url,
                    api_key=self.api_key
                )
            print(f"[Roboflow] Cliente HTTP da API inicializado com sucesso para: {self.api_url}")
        except ImportError:
            print("[Roboflow] AVISO: A biblioteca 'inference-sdk' não está instalada. Execute: pip install inference-sdk")
            self.client = None
        except Exception as e:
            print(f"[Roboflow] Falha ao inicializar o cliente do Roboflow em {self.api_url}: {e}")
            self.client = None

    def change_model(self, new_model_name: str) -> None:
        """Mantido para compatibilidade de interface."""
        pass

    def reset_tracker(self) -> None:
        """Reseta o histórico de trajetórias."""
        with self.lock:
            self.track_history.clear()
            self.track_ttl.clear()
            print("[Roboflow] Histórico do rastreador resetado.")

    def process(self, color_frame: np.ndarray, depth_frame: Optional[np.ndarray], source: FrameSource, tracking_enabled: bool = True) -> List[Dict[str, Any]]:
        if self.client is None:
            return []
            
        try:
            # Invocar o workflow do Roboflow (Nuvem) com o frame NumPy diretamente
            with self.lock:
                result = self.client.run_workflow(
                    workspace_name=self.workspace_name,
                    workflow_id=self.workflow_id,
                    images={"image": color_frame},
                    use_cache=True
                )
                
            # Buscar predições na resposta estruturada
            predictions = self.find_predictions(result)
            if not predictions:
                return []
                
            detections = []
            is_sim = hasattr(source, "source_input")
            
            for pred in predictions:
                conf = float(pred.get("confidence", 0.0))
                if conf < self.threshold:
                    continue
                    
                class_name = pred.get("class", "trakinas")
                cls_id = int(pred.get("class_id", 0))
                
                # Coordenadas retornadas pelo Roboflow (centro x, centro y, largura, altura)
                cx = int(pred.get("x", 0))
                cy = int(pred.get("y", 0))
                w = int(pred.get("width", 0))
                h = int(pred.get("height", 0))
                
                # Converter para caixa delimitadora xyxy padrão OpenCV/YOLO
                x1 = int(cx - w // 2)
                y1 = int(cy - h // 2)
                x2 = int(cx + w // 2)
                y2 = int(cy + h // 2)
                
                # 1. Obter Cor Dominante
                color_name = ColorAnalyzer.get_dominant_color(color_frame, (x1, y1, x2, y2))
                
                # Validação de tamanho e cor para pacotes de Trakinas (evita falsos positivos em braços, pernas ou fundo)
                if "trakinas" in class_name.lower():
                    frame_h, frame_w = color_frame.shape[:2]
                    
                    # 1. Filtro de tamanho máximo relativo ao frame (relaxado para permitir close-ups)
                    if h > frame_h * 0.80 or w > frame_w * 0.80:
                        continue
                        
                    # 2. Filtro de cor dominante neutra
                    if color_name in ["Preto", "Branco", "Cinza", "Indefinida"]:
                        continue
                
                # 2. Obter Distância (sensor RealSense ou estimativa)
                distance = DistanceEstimator.get_distance(
                    source=source,
                    center=(cx, cy),
                    class_name=class_name,
                    box_height=h,
                    is_simulation=is_sim,
                    y2=y2,
                    frame_height=color_frame.shape[0],
                    box_width=w
                )
                
                # 3. Obter coordenadas espaciais 3D (X, Y, Z) e Azimute (Bearing)
                fx, fy, img_cx, img_cy = source.get_intrinsics()
                
                z_spatial = distance
                x_spatial = (cx - img_cx) * z_spatial / fx if fx != 0 else 0.0
                y_spatial = (img_cy - cy) * z_spatial / fy if fy != 0 else 0.0
                
                if z_spatial > 0:
                    bearing = float(np.arctan2(x_spatial, z_spatial) * (180.0 / np.pi))
                else:
                    bearing = 0.0
                    
                # Rastreamento básico de IDs
                track_id = None
                if tracking_enabled:
                    track_id = pred.get("tracker_id") or pred.get("id") or pred.get("detection_id")
                    if isinstance(track_id, str):
                        try:
                            track_id = int(track_id)
                        except ValueError:
                            track_id = hash(track_id) % 10000
                    if track_id is None:
                        # Fallback: ID gerado temporariamente
                        track_id = 999
                        
                # Atualizar rastro
                if track_id is not None:
                    pt = (cx, y2) if class_name == "person" else (cx, cy)
                    if track_id not in self.track_history:
                        self.track_history[track_id] = []
                    self.track_history[track_id].append(pt)
                    self.track_history[track_id] = self.track_history[track_id][-30:]
                    self.track_ttl[track_id] = 60
                    
                detections.append({
                    "class": class_name,
                    "class_id": cls_id,
                    "confidence": conf,
                    "box": [x1, y1, x2, y2],
                    "center": (cx, cy),
                    "color": color_name,
                    "distance": distance,
                    "x_spatial": round(x_spatial, 2),
                    "y_spatial": round(y_spatial, 2),
                    "z_spatial": round(z_spatial, 2),
                    "bearing": round(bearing, 1),
                    "track_id": track_id
                })
                
            # Limpeza de tracks antigos
            if tracking_enabled:
                current_ids = {det["track_id"] for det in detections if det["track_id"] is not None}
                expired_ids = []
                for tid in list(self.track_history.keys()):
                    if tid not in current_ids:
                        self.track_ttl[tid] = self.track_ttl.get(tid, 0) - 1
                        if self.track_ttl[tid] <= 0:
                            expired_ids.append(tid)
                for tid in expired_ids:
                    if tid in self.track_history:
                        del self.track_history[tid]
                    if tid in self.track_ttl:
                        del self.track_ttl[tid]
                        
            return detections
            
        except Exception as e:
            print(f"[Roboflow] Erro ao processar frame: {e}")
            return []

    def find_predictions(self, data: Any) -> Optional[list]:
        if isinstance(data, list):
            for item in data:
                res = self.find_predictions(item)
                if res is not None:
                    return res
        elif isinstance(data, dict):
            if "predictions" in data and isinstance(data["predictions"], list):
                return data["predictions"]
            for key, val in data.items():
                res = self.find_predictions(val)
                if res is not None:
                    return res
        return None

    def draw_overlay(self, color_frame: np.ndarray, results: List[Dict[str, Any]], show_trajectory: bool = True) -> np.ndarray:
        """Desenha bounding boxes e informações no frame (idêntico ao YoloEngine)."""
        annotated_frame = color_frame
        
        if show_trajectory and len(self.track_history) > 0:
            mask = np.zeros_like(annotated_frame)
            color_map = {
                "Vermelho": (0, 0, 255),
                "Laranja": (0, 165, 255),
                "Amarelo": (0, 255, 255),
                "Verde": (0, 255, 0),
                "Azul": (255, 229, 0),
                "Roxo": (255, 0, 128),
                "Preto": (80, 80, 80),
                "Branco": (255, 255, 255),
                "Cinza": (128, 128, 128)
            }
            
            for det in results:
                track_id = det.get("track_id")
                if track_id is not None and track_id in self.track_history:
                    pts = self.track_history[track_id]
                    if len(pts) > 1:
                        det_color = color_map.get(det["color"], (0, 255, 255))
                        for i in range(1, len(pts)):
                            p1 = pts[i - 1]
                            p2 = pts[i]
                            alpha = float(i) / len(pts)
                            thickness = int(1 + 2 * alpha)
                            cv2.line(mask, p1, p2, det_color, thickness, cv2.LINE_AA)
                            if i == len(pts) - 1 or i % 5 == 0:
                                cv2.circle(mask, p2, 2, det_color, -1, cv2.LINE_AA)
            
            mask_gray = cv2.cvtColor(mask, cv2.COLOR_BGR2GRAY)
            active_pixels = mask_gray > 0
            if np.any(active_pixels):
                annotated_frame[active_pixels] = cv2.addWeighted(
                    mask, 0.7, annotated_frame, 0.3, 0
                )[active_pixels]
                
        for det in results:
            x1, y1, x2, y2 = det["box"]
            cls_name = det["class"]
            conf = det["confidence"]
            color_name = det["color"]
            x_sp = det["x_spatial"]
            y_sp = det["y_spatial"]
            z_sp = det["z_spatial"]
            track_id = det.get("track_id")
            
            if track_id is not None:
                label = f"{cls_name.upper()} #{track_id} | {color_name} | XYZ:[{x_sp:.2f}, {y_sp:.2f}, {z_sp:.2f}]m"
            else:
                label = f"{cls_name.upper()} | {color_name} | XYZ:[{x_sp:.2f}, {y_sp:.2f}, {z_sp:.2f}]m"
                
            overlay_color = (0, 255, 0)
            shrink = 0.08
            dx = int((x2 - x1) * shrink)
            dy = int((y2 - y1) * shrink)
            x1 = x1 + dx
            y1 = y1 + dy
            x2 = x2 - dx
            y2 = y2 - dy
            
            cv2.rectangle(annotated_frame, (x1, y1), (x2, y2), overlay_color, 2)
            
            font = cv2.FONT_HERSHEY_SIMPLEX
            font_scale = 0.45
            thickness = 1
            (text_w, text_h), baseline = cv2.getTextSize(label, font, font_scale, thickness)
            text_y1 = max(y1 - 25, 0)
            cv2.rectangle(
                annotated_frame,
                (x1, text_y1),
                (x1 + text_w + 10, text_y1 + text_h + 10),
                overlay_color,
                -1
            )
            cv2.putText(
                annotated_frame,
                label,
                (x1 + 5, text_y1 + text_h + 5),
                font,
                font_scale,
                (0, 0, 0),
                thickness,
                cv2.LINE_AA
            )
            cx, cy = det["center"]
            cv2.circle(annotated_frame, (cx, cy), 4, (0, 0, 255), -1)
            
        return annotated_frame

