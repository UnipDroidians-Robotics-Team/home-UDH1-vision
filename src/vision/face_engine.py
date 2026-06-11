#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import os
import cv2
import numpy as np
from typing import Tuple, List, Dict, Any, Optional
from PIL import Image

from .interfaces import FrameSource, PerceptionEngine
from .engines import DistanceEstimator

# Lazy import support for torch and facenet-pytorch to avoid loading if not used
facenet_loaded = False
MTCNN_model = None
Resnet_model = None
torch_module = None

def load_facenet():
    global facenet_loaded, MTCNN_model, Resnet_model, torch_module
    if facenet_loaded:
        return True
    try:
        import torch
        from facenet_pytorch import MTCNN, InceptionResnetV1
        
        torch_module = torch
        # Inicializa o detector de faces (reduzido para 160px para melhor performance)
        MTCNN_model = MTCNN(image_size=160, keep_all=True, device='cpu')
        # Inicializa o extrator de embeddings VGGFace2
        Resnet_model = InceptionResnetV1(pretrained='vggface2').eval()
        
        facenet_loaded = True
        print("[FACE RECOGNITION] Modelos MTCNN e InceptionResnetV1 carregados com sucesso.")
        return True
    except Exception as e:
        print(f"[FACE RECOGNITION] Erro ao carregar dependências do facenet-pytorch: {e}")
        return False


class FaceRecognitionEngine(PerceptionEngine):
    """
    Motor para detectar e reconhecer rostos de pessoas cadastradas na pasta static/known_faces/.
    Associa 3D coordinates e bearing espacial para plotagem no radar.
    """
    
    def __init__(self, known_faces_dir: str = "src/static/known_faces", threshold: float = 0.50):
        self.known_faces_dir = known_faces_dir
        self.threshold = threshold
        self.known_embeddings: Dict[str, np.ndarray] = {}
        self.is_loaded = False
        
        # Garante que a pasta existe
        os.makedirs(self.known_faces_dir, exist_ok=True)
        
    def load_known_faces(self) -> None:
        """Carrega e calcula embeddings para todas as fotos salvas na pasta static/known_faces/."""
        if not load_facenet():
            return
            
        print(f"[FACE RECOGNITION] Carregando fotos de rostos conhecidos a partir de: {self.known_faces_dir}")
        self.known_embeddings.clear()
        
        valid_extensions = ('.jpg', '.jpeg', '.png')
        for filename in os.listdir(self.known_faces_dir):
            if filename.lower().endswith(valid_extensions):
                name = os.path.splitext(filename)[0]
                filepath = os.path.join(self.known_faces_dir, filename)
                
                try:
                    # Ler imagem e converter para RGB para MTCNN
                    img = Image.open(filepath).convert('RGB')
                    
                    # Detectar e alinhar face
                    with torch_module.no_grad():
                        face_tensor = MTCNN_model(img)
                        
                        if face_tensor is not None:
                            # Se retornar múltiplos rostos, pega o primeiro
                            if len(face_tensor.shape) == 4:
                                face_tensor = face_tensor[0]
                                
                            # Obter embedding
                            embedding = Resnet_model(face_tensor.unsqueeze(0)).detach().cpu().squeeze().numpy()
                            self.known_embeddings[name] = embedding
                            print(f"[FACE RECOGNITION] Cadastro concluído com sucesso: '{name}'")
                        else:
                            print(f"[FACE RECOGNITION] AVISO: Nenhum rosto detectado na foto de cadastro: {filename}")
                            
                except Exception as e:
                    print(f"[FACE RECOGNITION] Erro ao processar foto de cadastro {filename}: {e}")
                    
        self.is_loaded = True
        print(f"[FACE RECOGNITION] Total de rostos conhecidos cadastrados: {len(self.known_embeddings)}")

    def process(self, color_frame: np.ndarray, depth_frame: Optional[np.ndarray], source: FrameSource) -> List[Dict[str, Any]]:
        """
        Processa o frame, detecta rostos, compara embeddings e estima distância 3D.
        """
        if not self.is_loaded:
            self.load_known_faces()
            
        if not facenet_loaded or not self.known_embeddings:
            # Se não puder carregar ou não possuir rostos cadastrados, faz apenas detecção simples
            if not facenet_loaded:
                return []
                
        # Converter BGR do OpenCV para RGB para MTCNN
        color_rgb = cv2.cvtColor(color_frame, cv2.COLOR_BGR2RGB)
        pil_img = Image.fromarray(color_rgb)
        
        detections = []
        
        try:
            # Detectar caixas delimitadoras e probabilidades
            boxes, probs = MTCNN_model.detect(pil_img)
            
            if boxes is not None:
                for i, box in enumerate(boxes):
                    prob = probs[i]
                    if prob is None or prob < 0.82: # Ignora detecções fracas
                        continue
                        
                    x1, y1, x2, y2 = int(box[0]), int(box[1]), int(box[2]), int(box[3])
                    
                    # Garantir limites da imagem
                    w, h = pil_img.size
                    x1, y1 = max(0, x1), max(0, y1)
                    x2, y2 = min(w, x2), min(h, y2)
                    
                    box_w = x2 - x1
                    box_h = y2 - y1
                    
                    if box_w < 15 or box_h < 15:
                        continue
                        
                    # Recortar a face e redimensionar para 160x160
                    face_crop = pil_img.crop((x1, y1, x2, y2)).resize((160, 160))
                    
                    # Converter em tensor normalizado em [-1, 1]
                    face_np = np.array(face_crop).astype(np.float32)
                    face_tensor = torch_module.tensor(face_np).permute(2, 0, 1)
                    face_tensor = (face_tensor - 127.5) / 128.0
                    
                    # Extrair embedding da face recortada
                    with torch_module.no_grad():
                        embedding = Resnet_model(face_tensor.unsqueeze(0)).detach().cpu().squeeze().numpy()
                        
                    # Encontrar a face cadastrada mais próxima
                    best_name = "Desconhecido"
                    min_dist = 2.0
                    
                    for name, known_emb in self.known_embeddings.items():
                        norm_known = np.linalg.norm(known_emb)
                        norm_emb = np.linalg.norm(embedding)
                        
                        if norm_known > 0 and norm_emb > 0:
                            similarity = np.dot(known_emb, embedding) / (norm_known * norm_emb)
                            dist = float(1.0 - similarity) # Distância de Cosseno [0, 2]
                            
                            if dist < min_dist:
                                min_dist = dist
                                best_name = name
                                
                    # Classificação final com base no threshold
                    if min_dist > self.threshold:
                        name_label = "Desconhecido"
                    else:
                        name_label = best_name.replace("_", " ").title()
                        
                    # Coordenadas do centro do rosto
                    cx = x1 + box_w // 2
                    cy = y1 + box_h // 2
                    
                    # Estimar distância até a pessoa (usando bounding box da cabeça)
                    is_sim = hasattr(source, "source_input")
                    distance = DistanceEstimator.get_distance(
                        source=source,
                        center=(cx, cy),
                        class_name="person",
                        box_height=box_h * 5, # Multiplica por 5 para simular altura inteira de pessoa
                        is_simulation=is_sim
                    )
                    
                    # Coordenadas espaciais 3D
                    fx, fy, img_cx, img_cy = source.get_intrinsics()
                    z_spatial = distance
                    x_spatial = (cx - img_cx) * z_spatial / fx if fx != 0 else 0.0
                    y_spatial = (img_cy - cy) * z_spatial / fy if fy != 0 else 0.0
                    
                    if z_spatial > 0:
                        bearing = float(np.arctan2(x_spatial, z_spatial) * (180.0 / np.pi))
                    else:
                        bearing = 0.0
                        
                    # Cor do badge no radar/tabela
                    color_badge = "Azul" if name_label != "Desconhecido" else "Cinza"
                    
                    detections.append({
                        "class": f"Pessoa: {name_label}",
                        "class_id": 999,
                        "confidence": float(prob),
                        "box": [x1, y1, x2, y2],
                        "center": (cx, cy),
                        "color": color_badge,
                        "distance": distance,
                        "x_spatial": round(x_spatial, 2),
                        "y_spatial": round(y_spatial, 2),
                        "z_spatial": round(z_spatial, 2),
                        "bearing": round(bearing, 1)
                    })
                    
        except Exception as e:
            print(f"[FACE RECOGNITION] Erro durante inferência facial: {e}")
            
        return detections

    def draw_overlay(self, color_frame: np.ndarray, results: List[Dict[str, Any]]) -> np.ndarray:
        """
        Desenha overlays específicos para as faces detectadas.
        """
        annotated_frame = color_frame.copy()
        
        for det in results:
            x1, y1, x2, y2 = det["box"]
            cls_name = det["class"]
            conf = det["confidence"]
            
            # Azul claro/ciano para rostos conhecidos, cinza para desconhecidos
            is_unknown = "Desconhecido" in cls_name
            overlay_color = (192, 192, 192) if is_unknown else (255, 229, 0) # BGR (Cinza ou Ciano/Azul claro)
            
            # Desenha retângulo tracejado ou estilizado no rosto
            cv2.rectangle(annotated_frame, (x1, y1), (x2, y2), overlay_color, 2)
            
            # Desenhar cantos estilizados para visual premium
            length = int(min(x2 - x1, y2 - y1) * 0.2)
            # Canto Superior Esquerdo
            cv2.line(annotated_frame, (x1, y1), (x1 + length, y1), overlay_color, 4)
            cv2.line(annotated_frame, (x1, y1), (x1, y1 + length), overlay_color, 4)
            # Canto Superior Direito
            cv2.line(annotated_frame, (x2, y1), (x2 - length, y1), overlay_color, 4)
            cv2.line(annotated_frame, (x2, y1), (x2, y1 + length), overlay_color, 4)
            # Canto Inferior Esquerdo
            cv2.line(annotated_frame, (x1, y2), (x1 + length, y2), overlay_color, 4)
            cv2.line(annotated_frame, (x1, y2), (x1, y2 - length), overlay_color, 4)
            # Canto Inferior Direito
            cv2.line(annotated_frame, (x2, y2), (x2 - length, y2), overlay_color, 4)
            cv2.line(annotated_frame, (x2, y2), (x2, y2 - length), overlay_color, 4)
            
            label = f"{cls_name} ({conf*100:.0f}%)"
            
            # Texto superior
            font = cv2.FONT_HERSHEY_SIMPLEX
            font_scale = 0.4
            thickness = 1
            (text_w, text_h), _ = cv2.getTextSize(label, font, font_scale, thickness)
            
            cv2.rectangle(
                annotated_frame,
                (x1, max(y1 - 20, 0)),
                (x1 + text_w + 10, max(y1, 20)),
                overlay_color,
                -1
            )
            
            cv2.putText(
                annotated_frame,
                label,
                (x1 + 5, max(y1 - 6, 14)),
                font,
                font_scale,
                (0, 0, 0),
                thickness,
                cv2.LINE_AA
            )
            
        return annotated_frame
