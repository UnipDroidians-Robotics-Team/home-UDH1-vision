#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import os
import sys
import shutil
import time
import locale
import yaml
import re
from datetime import datetime

# Forçar codificação UTF-8 para evitar erros de decodificação 'ascii' no Ultralytics
locale.getpreferredencoding = lambda: "UTF-8"

# Permite importar train_utils tanto rodando 'python scripts/train_x.py' quanto
# a partir da raiz do projeto.
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from train_utils import salvar_pesos_treinados, obter_credencial  # noqa: E402

def print_banner():
    print("=" * 70)
    print("   DROIDIANS REALSE CV - TREINAMENTO DE MODELO PERSONALIZADO (YOLOv8)")
    print("=" * 70)
    print("Este script ira guiar voce no processo de baixar um dataset do Roboflow")
    print("e treinar um modelo de visao computacional personalizado para o seu projeto.")
    print("=" * 70)

def main():
    print_banner()
    
    # 1. Verificar dependencias necessarias
    print("[1/5] Verificando dependencias instaladas...")
    try:
        import ultralytics
        from ultralytics import YOLO
        print("  - Ultralytics (YOLO) ok!")
    except ImportError:
        print("[ERRO] A biblioteca 'ultralytics' nao esta instalada.")
        print("Instale usando: pip install ultralytics")
        sys.exit(1)
        
    try:
        from roboflow import Roboflow
        print("  - Roboflow CLI/API ok!")
    except ImportError:
        # Nao instalamos pacote por conta propria no meio da execucao: alterar o
        # ambiente do usuario sem ele pedir e efeito colateral escondido. O pacote
        # esta declarado no requirements.txt.
        print("[ERRO] A biblioteca 'roboflow' nao esta instalada.")
        print("Instale com: pip install roboflow")
        print("(ela consta do requirements.txt: pip install -r requirements.txt)")
        sys.exit(1)

    print("-" * 70)
    
    # 2. Solicitar credenciais do Roboflow do usuario
    print("[2/5] Insira as informacoes do seu projeto do Roboflow.")
    print("Voce pode obter essas informacoes na pagina de exportacao do Roboflow (YOLOv8 format).")
    print("-" * 70)
    
    # A chave sai do .env (gitignored), como o resto do projeto ja faz. So pergunta
    # se faltar - e via getpass, que nao ecoa: digitada por input() ela ficaria
    # visivel no terminal e no historico do shell.
    api_key = obter_credencial("ROBOFLOW_API_KEY", "Private API Key do Roboflow", segredo=True)
    if not api_key:
        print("[ERRO] API Key nao pode ser vazia. Defina ROBOFLOW_API_KEY no arquivo .env.")
        sys.exit(1)

    workspace_name = obter_credencial("ROBOFLOW_WORKSPACE", "Workspace (ex: droidians-robotica)")
    if not workspace_name:
        print("[ERRO] O nome do Workspace nao pode ser vazio.")
        sys.exit(1)

    project_name = obter_credencial("ROBOFLOW_PROJECT", "Projeto no Roboflow (ex: detect-box)")
    if not project_name:
        print("[ERRO] O nome do Projeto nao pode ser vazio.")
        sys.exit(1)
        
    try:
        version_num = int(input("Digite o numero da versao do dataset (padrao: 1): ").strip() or "1")
    except ValueError:
        print("[ERRO] Numero de versao invalido.")
        sys.exit(1)
        
    print("-" * 70)
    
    # 3. Parametros do treinamento
    print("[3/5] Configurando parametros de treinamento...")
    try:
        epochs = int(input("Digite a quantidade de epocas de treino (padrao: 50): ").strip() or "50")
        imgsz = int(input("Digite o tamanho da imagem de entrada (padrao: 640): ").strip() or "640")
        batch = input("Digite o tamanho do batch (padrao: -1 - auto adaptativo): ").strip() or "-1"
        try:
            batch = int(batch)
        except ValueError:
            batch = -1
    except ValueError:
        print("[ERRO] Parametros invalidos, usando valores padrao.")
        epochs = 50
        imgsz = 640
        batch = -1

    print("-" * 70)
    
    # 4. Baixar o dataset do Roboflow
    print("[4/5] Conectando ao Roboflow e baixando dataset...")
    try:
        rf = Roboflow(api_key=api_key)
        project = rf.workspace(workspace_name).project(project_name)
        dataset = project.version(version_num).download("yolov8")
        
        # Obter o caminho absoluto do data.yaml
        data_yaml_path = os.path.abspath(os.path.join(dataset.location, "data.yaml"))
        print(f"[SUCESSO] Dataset baixado em: {dataset.location}")
        print(f"Caminho do data.yaml: {data_yaml_path}")
    except Exception as e:
        print(f"[ERRO] Falha ao baixar o dataset do Roboflow: {e}")
        print("Verifique suas credenciais e se a versao do dataset esta correta.")
        sys.exit(1)

    print("-" * 70)
    
    # 5. Iniciar o Treinamento YOLOv8
    print("[5/5] Inicializando treinamento do YOLOv8...")
    print(f"Treinando por {epochs} epocas a {imgsz}px...")
    
    try:
        # Carrega o modelo YOLOv8 Nano base
        model = YOLO("yolov8n.pt")
        
        # Auto-detectar aceleracao por GPU (CUDA) se disponivel
        import torch
        train_device = 0 if torch.cuda.is_available() else "cpu"
        print(f"[YOLO] Dispositivo de treinamento selecionado: {train_device} "
              f"({'GPU NVIDIA' if train_device == 0 else 'CPU'})")
        
        # Ler o nome da classe principal do dataset baixado para nomear a pasta
        class_name = "Custom"
        try:
            with open(data_yaml_path, 'r', encoding='utf-8') as f:
                yaml_data = yaml.safe_load(f)
                first_class = yaml_data.get('names', {}).get(0, 'Custom')
                class_name = str(first_class).capitalize()
        except Exception:
            pass
            
        project_dir = os.path.abspath("runs/roboflow_training")
        
        # Encontrar o próximo número incremental
        n = 1
        if os.path.exists(project_dir):
            existing_runs = [d for d in os.listdir(project_dir) if os.path.isdir(os.path.join(project_dir, d))]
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
            data=data_yaml_path,
            epochs=epochs,
            imgsz=imgsz,
            batch=batch,
            workers=2,     # otimizado para windows
            device=train_device,
            project=project_dir,
            name=run_name
        )
        
        print("\n" + "=" * 70)
        print("[TREINO CONCLUIDO] Processo de treinamento finalizado!")
        
        # Encontra o caminho dos pesos gerados
        # results.save_dir contem a pasta da rodada (ex: runs/detect/train)
        save_dir = getattr(results, "save_dir", None)
        if save_dir and os.path.exists(save_dir):
            best_weights_src = os.path.join(save_dir, "weights", "best.pt")
        else:
            # Fallback caso results nao exponha save_dir
            best_weights_src = os.path.join(project_dir, run_name, "weights", "best.pt")
            # Procura a pasta mais recente caso train2, train3, etc existam
            if not os.path.exists(best_weights_src):
                runs_detect = os.path.join(project_dir)
                if os.path.exists(runs_detect):
                    dirs = [os.path.join(runs_detect, d) for d in os.listdir(runs_detect) if d.startswith("train")]
                    dirs.sort(key=os.path.getmtime)
                    if dirs:
                        best_weights_src = os.path.join(dirs[-1], "weights", "best.pt")
 
        if os.path.exists(best_weights_src):
            # Copiar os pesos para o diretorio models/ do projeto
            # Preserva os pesos anteriores antes de sobrescrever: 'models/best.pt'
            # e treinado pela equipe e nao tem download.
            dest_path = os.path.join("models", "best.pt")
            salvar_pesos_treinados(best_weights_src, dest_path)
            print("=" * 70)
            print("O Droidians RealSense CV Stack detectara automaticamente esse modelo")
            print("na proxima execucao!")
            print("Para testar, inicie o stack usando: python start_test.py")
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
