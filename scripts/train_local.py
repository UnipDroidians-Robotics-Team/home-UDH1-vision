#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import os
import sys
import shutil
import locale
import yaml
import re
from datetime import datetime

# Forçar codificação UTF-8 para evitar erros de decodificação 'ascii' no Ultralytics
locale.getpreferredencoding = lambda: "UTF-8"

# Permite importar train_utils tanto rodando 'python scripts/train_x.py' quanto
# a partir da raiz do projeto.
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from train_utils import salvar_pesos_treinados  # noqa: E402

def print_banner():
    print("=" * 70)
    print("   DROIDIANS REAL CV - TREINAMENTO LOCAL PERSONALIZADO (YOLOv8)")
    print("=" * 70)
    print("Este script ira treinar um modelo de visao computacional personalizado")
    print("usando as imagens e anotacoes salvas na pasta 'datasets/custom_dataset/'.")
    print("=" * 70)

def main():
    print_banner()
    
    # 1. Verificar dependências necessárias
    print("[1/3] Verificando dependencias instaladas...")
    try:
        import ultralytics
        from ultralytics import YOLO
        print("  - Ultralytics (YOLO) ok!")
    except ImportError:
        print("[ERRO] A biblioteca 'ultralytics' nao esta instalada.")
        print("Instale usando: pip install ultralytics")
        sys.exit(1)
        
    print("-" * 70)
    
    # 2. Configurar parâmetros do treinamento
    print("[2/3] Configurando parametros de treinamento...")
    try:
        epochs = int(input("Digite a quantidade de epocas de treino (padrao: 150): ").strip() or "150")
        imgsz = int(input("Digite o tamanho da imagem de entrada (padrao: 640): ").strip() or "640")
        batch = input("Digite o tamanho do batch (padrao: -1 - auto adaptativo): ").strip() or "-1"
        try:
            batch = int(batch)
        except ValueError:
            batch = -1
    except ValueError:
        print("[ERRO] Parametros invalidos, usando valores padrao.")
        epochs = 150
        imgsz = 640
        batch = -1

    # Verificar caminhos do dataset
    yaml_path = os.path.abspath(os.path.join("datasets", "custom_dataset.yaml"))
    if not os.path.exists(yaml_path):
        print(f"[ERRO] Arquivo de configuracao do dataset nao encontrado em: {yaml_path}")
        sys.exit(1)

    print("-" * 70)
    
    # 3. Iniciar o Treinamento YOLOv8
    print("[3/3] Inicializando treinamento do YOLOv8...")
    print(f"Treinando por {epochs} epocas a {imgsz}px...")
    
    try:
        # Carrega o modelo YOLOv8 Nano base da pasta models/
        base_model_path = os.path.join("models", "yolov8n.pt")
        if not os.path.exists(base_model_path):
            print("[INFO] Pesos base 'yolov8n.pt' nao encontrados em 'models/'. Baixando...")
            # Ultralytics baixa no CWD por padrão se passarmos apenas o nome
            # Mas vamos rodar e depois mover para manter limpo
            model = YOLO("yolov8n.pt")
            if os.path.exists("yolov8n.pt"):
                os.makedirs("models", exist_ok=True)
                shutil.move("yolov8n.pt", base_model_path)
            model = YOLO(base_model_path)
        else:
            model = YOLO(base_model_path)
        
        # Auto-detectar aceleração por GPU (CUDA) se disponível
        import torch
        train_device = 0 if torch.cuda.is_available() else "cpu"
        print(f"[YOLO] Dispositivo de treinamento: {train_device} "
              f"({'GPU NVIDIA' if train_device == 0 else 'CPU'})")
        
        # Ler o nome da classe principal do dataset.yaml para nomear a pasta
        class_name = "Custom"
        try:
            with open(yaml_path, 'r', encoding='utf-8') as f:
                yaml_data = yaml.safe_load(f)
                first_class = yaml_data.get('names', {}).get(0, 'Custom')
                class_name = str(first_class).capitalize()
        except Exception:
            pass
            
        project_dir = os.path.abspath("runs/local_training")
        
        # Encontrar o próximo número incremental
        n = 1
        if os.path.exists(project_dir):
            existing_runs = [d for d in os.listdir(project_dir) if os.path.isdir(os.path.join(project_dir, d))]
            # Expressão regular para casar com train_<numero>_<classe>
            pattern = re.compile(rf"^train_(\d+)_{class_name}$", re.IGNORECASE)
            numbers = []
            for d in existing_runs:
                match = pattern.match(d)
                if match:
                    numbers.append(int(match.group(1)))
            if numbers:
                n = max(numbers) + 1
                
        run_name = f"train_{n}_{class_name}"
        
        # Executa o treino
        results = model.train(
            data=yaml_path,
            epochs=epochs,
            imgsz=imgsz,
            batch=batch,
            workers=2,     # otimizado para windows
            device=train_device,
            project=project_dir,
            name=run_name,
            # Congela as primeiras 12 camadas do backbone pré-treinado no COCO.
            # Isso é CRÍTICO para datasets minúsculos (como o nosso com 11 imagens),
            # pois preserva extratores de feature e evita overfitting severo!
            freeze=12,
            # Parâmetros otimizados para evitar overfitting em datasets muito pequenos:
            optimizer="AdamW",
            lr0=0.001,
            lrf=0.01,
            weight_decay=0.0005,
            # Augmentation agressiva para maximizar a generalização com poucas imagens:
            degrees=15.0,      # Rotaciona imagens levemente
            translate=0.1,     # Deslocamento
            scale=0.5,         # Zoom in / zoom out aleatório
            shear=2.0,         # Cisalhamento
            flipud=0.5,        # Permite virar de ponta cabeça (biscoito em qualquer rotação)
            fliplr=0.5,        # Espelhamento horizontal
            mosaic=0.5,        # Reduz mosaic de 1.0 para 0.5 para datasets ultra pequenos
            mixup=0.15,        # Mistura imagens de treino
            close_mosaic=10    # Desliga mosaic nas últimas 10 épocas para refinar bordas
        )
        
        print("\n" + "=" * 70)
        print("[TREINO CONCLUIDO] Processo de treinamento finalizado!")
        
        # Encontra o caminho dos pesos gerados
        save_dir = getattr(results, "save_dir", None)
        if save_dir and os.path.exists(save_dir):
            best_weights_src = os.path.join(save_dir, "weights", "best.pt")
        else:
            best_weights_src = os.path.join(project_dir, run_name, "weights", "best.pt")
            if not os.path.exists(best_weights_src):
                runs_detect = os.path.join(project_dir)
                if os.path.exists(runs_detect):
                    dirs = [os.path.join(runs_detect, d) for d in os.listdir(runs_detect) if d.startswith("train")]
                    dirs.sort(key=os.path.getmtime)
                    if dirs:
                        best_weights_src = os.path.join(dirs[-1], "weights", "best.pt")
        
        if os.path.exists(best_weights_src):
            # Copiar os pesos para o diretório models/ do projeto
            # Preserva os pesos anteriores antes de sobrescrever: 'models/best.pt'
            # e treinado pela equipe e nao tem download.
            dest_path = os.path.join("models", "best.pt")
            salvar_pesos_treinados(best_weights_src, dest_path)
            print("=" * 70)
            print("Para testar no dashboard, inicie o stack usando: python start_test.py")
            print("E selecione a opcao 'Modelo Personalizado (best.pt)' no painel!")
            print("=" * 70)
        else:
            print(f"[AVISO] Nao encontramos os pesos gerados em: {best_weights_src}")
            print("Por favor, localize o arquivo 'best.pt' na pasta 'runs/detect/'")
            print("e copie-o manualmente para a pasta 'models/' com o nome 'best.pt'")
            
    except Exception as e:
        print(f"[ERRO] Falha durante o treinamento do modelo: {e}")
        sys.exit(1)

if __name__ == "__main__":
    main()
