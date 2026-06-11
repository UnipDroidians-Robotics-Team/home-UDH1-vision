#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import sys

def verify_environment():
    print("==================================================")
    print(" VERIFICAÇÃO DE AMBIENTE - DROIDIANS REAL SENSE CV ")
    print("==================================================")
    
    all_ok = True
    
    # 1. Verificar OpenCV
    try:
        import cv2
        print(f"[OK] OpenCV carregado. Versão: {cv2.__version__}")
    except ImportError as e:
        print(f"[FALHA] OpenCV não instalado: {e}")
        all_ok = False
        
    # 2. Verificar NumPy
    try:
        import numpy as np
        print(f"[OK] NumPy carregado. Versão: {np.__version__}")
    except ImportError as e:
        print(f"[FALHA] NumPy não instalado: {e}")
        all_ok = False
        
    # 3. Verificar PyTorch
    try:
        import torch
        cuda_ok = torch.cuda.is_available()
        print(f"[OK] PyTorch carregado. Versão: {torch.__version__}")
        print(f"     Aceleração CUDA (GPU): {'Disponível (Execução ultrarápida)' if cuda_ok else 'Indisponível (Execução em CPU)'}")
        if cuda_ok:
            print(f"     GPU ativa: {torch.cuda.get_device_name(0)}")
    except ImportError as e:
        print(f"[FALHA] PyTorch não instalado: {e}")
        all_ok = False

    # 4. Verificar YOLOv8 (Ultralytics)
    try:
        import ultralytics
        print(f"[OK] Ultralytics (YOLO) carregado. Versão: {ultralytics.__version__}")
    except ImportError as e:
        print(f"[FALHA] Ultralytics não instalado: {e}")
        all_ok = False
        
    # 5. Verificar RealSense SDK (pyrealsense2)
    try:
        import pyrealsense2 as rs
        print("[OK] RealSense SDK (pyrealsense2) instalado.")
        print("     -> O sistema poderá ler dados de profundidade reais da câmera física.")
    except ImportError:
        print("[AVISO] RealSense SDK (pyrealsense2) NÃO instalado.")
        print("        -> O sistema rodará em MODO SIMULAÇÃO (usará webcam convencional ou arquivos de vídeo).")

    # 6. Verificar FastAPI e Uvicorn
    try:
        import fastapi
        import uvicorn
        print(f"[OK] FastAPI ({fastapi.__version__}) e Uvicorn ({uvicorn.__version__}) instalados.")
    except ImportError as e:
        print(f"[FALHA] FastAPI ou Uvicorn não instalados: {e}")
        all_ok = False

    print("==================================================")
    if all_ok:
        print("Resultado: AMBIENTE INTEGRADO COM SUCESSO!")
        print("Para iniciar o servidor, execute: python src/main.py")
        sys.exit(0)
    else:
        print("Resultado: FALTAM DEPENDÊNCIAS ESSENCIAIS. Verifique o arquivo requirements.txt.")
        sys.exit(1)

if __name__ == "__main__":
    verify_environment()
