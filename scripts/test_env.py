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
    gpu_but_cpu_torch = False
    numpy_pytorch_broken = False
    try:
        import torch
        # Testar interoperabilidade NumPy-PyTorch para detectar incompatibilidade de versões (ex: NumPy 2.x com PyTorch antigo)
        try:
            _ = torch.zeros(1).numpy()
        except RuntimeError as re:
            if "Numpy is not available" in str(re):
                print(f"     [FALHA] Interoperabilidade PyTorch-NumPy quebrada: {re}")
                print("             Isso ocorre quando a versão do NumPy instalada é incompatível com o PyTorch.")
                numpy_pytorch_broken = True
                raise ImportError("Interoperabilidade PyTorch-NumPy quebrada.") from re
                
        cuda_ok = torch.cuda.is_available()
        print(f"[OK] PyTorch carregado. Versão: {torch.__version__}")
        print(f"     Aceleração CUDA (GPU): {'Disponível (Execução ultrarápida)' if cuda_ok else 'Indisponível (Execução em CPU)'}")
        if cuda_ok:
            print(f"     GPU ativa: {torch.cuda.get_device_name(0)}")
        else:
            # Verificar se há uma GPU NVIDIA instalada no sistema
            import shutil
            import subprocess
            has_nvidia_gpu = False
            if shutil.which("nvidia-smi") is not None:
                has_nvidia_gpu = True
            else:
                try:
                    res = subprocess.run(["nvidia-smi"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, shell=True)
                    if res.returncode == 0:
                        has_nvidia_gpu = True
                except Exception:
                    pass
            

            if has_nvidia_gpu:
                print("     [AVISO] Detectamos uma GPU NVIDIA no sistema, mas o PyTorch instalado não possui suporte a CUDA.")
                gpu_but_cpu_torch = True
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

    # 6b. Dependencias que o FastAPI exige na DEFINICAO das rotas: se faltarem, o
    # app inteiro falha ao importar, nao so o endpoint. Por isso sao essenciais.
    for _mod, _pkg, _porque in (
        ("multipart", "python-multipart", "endpoint /upload_video (UploadFile/File)"),
        ("jinja2", "jinja2", "Jinja2Templates do dashboard"),
    ):
        try:
            __import__(_mod)
            print(f"[OK] {_pkg} instalado.")
        except ImportError:
            print(f"[FALHA] {_pkg} não instalado — exigido por: {_porque}.")
            print(f"        -> Instale com: pip install {_pkg}")
            all_ok = False

    # 7. Verificar Reconhecimento Facial (facenet-pytorch e pillow)
    # OPCIONAL, igual ao pyrealsense2 acima: o reconhecimento facial e ligado por
    # parametro (enable_face_rec) e o resto do sistema roda sem ele. Reprovar o
    # ambiente inteiro por causa dele impedia ate o dashboard de subir.
    try:
        import PIL
        import facenet_pytorch
        print("[OK] Reconhecimento Facial (facenet-pytorch, pillow) instalado.")
    except ImportError as e:
        print(f"[AVISO] Reconhecimento Facial indisponível: {e}")
        print("        -> O sistema roda normalmente; apenas enable_face_rec ficará inativo.")

    print("==================================================")
    if all_ok:
        if gpu_but_cpu_torch:
            print("Resultado: AMBIENTE OK, MAS A GPU NVIDIA NÃO ESTÁ SENDO UTILIZADA PELO PYTORCH.")
            sys.exit(2)
        else:
            print("Resultado: AMBIENTE INTEGRADO COM SUCESSO!")
            print("Para iniciar o servidor, execute: python src/main.py")
            sys.exit(0)
    else:
        if numpy_pytorch_broken:
            print("Resultado: INTEROPERABILIDADE PYTORCH-NUMPY QUEBRADA.")
            sys.exit(3)
        else:
            print("Resultado: FALTAM DEPENDÊNCIAS ESSENCIAIS. Verifique o arquivo requirements.txt.")
            sys.exit(1)

if __name__ == "__main__":
    verify_environment()
