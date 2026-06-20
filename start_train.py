#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Orquestrador de Treinamento - Droidians Computer Vision Suite
-------------------------------------------------------------
Este script atua como uma interface centralizada (CLI launcher) na raiz do projeto.
Ele prepara o ambiente (limpeza de rascunhos, organização de pesos), valida
as dependências do PyTorch/CUDA e oferece menus interativos para o usuário rodar
o treinamento local de rede neural (YOLOv8) ou integrar e baixar do Roboflow.
"""

import os
import sys
import subprocess
import shutil
import locale

# Forçar codificação UTF-8 para evitar erros de decodificação 'ascii' no Ultralytics
locale.getpreferredencoding = lambda: "UTF-8"

def clear_terminal():
    """Limpa a tela do terminal de acordo com a plataforma (Windows ou Linux/macOS)."""
    if sys.platform == "win32":
        os.system("cls")
    else:
        os.system("clear")

def print_banner():
    """Exibe um cabeçalho gráfico estilizado no console indicando o nome do módulo."""
    print("======================================================================")
    print("   DROIDIANS REAL CV - MENU DE TREINAMENTO DO MODELO YOLOv8")
    print("======================================================================")
    print("Este assistente ira guiar voce na preparacao e execucao do treinamento")
    print("para obter o modelo de visao computacional personalizado (best.pt).")
    print("======================================================================\n")

def check_cuda_and_torch():
    """
    Verifica a presença do PyTorch no ambiente virtual e analisa se a placa
    de vídeo NVIDIA (ex: RTX 4060) está com suporte a aceleração CUDA ativa.
    Informa ao desenvolvedor o status do hardware que será utilizado.
    """
    print("[INIT] Verificando hardware e suporte a aceleracao por GPU...")
    try:
        import torch
        print(f"  - PyTorch instalado: v{torch.__version__}")
        if torch.cuda.is_available():
            gpu_name = torch.cuda.get_device_name(0)
            print(f"  - Aceleração por GPU (CUDA): ATIVA")
            print(f"  - Placa de Vídeo Detectada: \033[96m{gpu_name}\033[0m")
            print("    (Seu treinamento local usara poder de processamento da GPU!)")
        else:
            print("  - Aceleração por GPU (CUDA): INATIVA (Executara em CPU)")
            print("    Nota: O treinamento em CPU sera significativamente mais lento.")
    except ImportError:
        print("  - PyTorch nao localizado no ambiente virtual.")
        print("    Certifique-se de executar este script dentro do ambiente virtual (.venv).")

def check_dependencies():
    """
    Verifica se a dependência pesada de visão 'ultralytics' está disponível.
    Se estiver ausente, oferece a instalação guiada e automática via pip no
    ambiente virtual ativo para evitar travamentos ou abortamentos de fluxo.
    """
    missing = []
    try:
        import ultralytics
    except ImportError:
        missing.append("ultralytics")
    
    if missing:
        print("\n[AVISO] Faltam dependencias essenciais para o treinamento:")
        for pkg in missing:
            print(f"  - {pkg}")
        try:
            resp = input("\nDeseja instalar as dependencias agora? [S/N]: ").strip().lower()
            if resp in ['s', 'sim', 'y', 'yes', '']:
                print("\n[INIT] Instalando dependencias de treinamento...")
                # Instala os pacotes necessários utilizando o interpretador do ambiente virtual ativo
                subprocess.run([sys.executable, "-m", "pip", "install", "ultralytics", "roboflow"], check=True)
                print("[OK] Dependencias instaladas com sucesso!")
                return True
            else:
                print("[INFO] Treinamento cancelado devido a falta de dependencias.")
                return False
        except Exception as e:
            print(f"[ERRO] Falha ao instalar dependencias: {e}")
            return False
    return True

def clean_temp_files() -> None:
    """
    Remove arquivos de diagnóstico e rascunhos temporários criados acidentalmente
    ou por execuções antigas na raiz do projeto. Isso mantém o espaço de
    trabalho do Git sempre limpo e livre de arquivos lixo.
    """
    temp_files = [
        "cuda_check.py",
        "cuda_check_run_out.txt",
        "cuda_check_out.txt",
        "cwd_check.txt",
        "dump_info.py",
        "echo_ascii.txt",
        "echo_out.txt",
        "nvidia_out.txt",
        "pip_list.txt",
        "process_list.txt",
        "python_path.txt",
        "test_env_ascii.txt",
    ]
    cleaned = False
    for filename in temp_files:
        if os.path.exists(filename):
            try:
                os.remove(filename)
                cleaned = True
            except Exception:
                pass
    if cleaned:
        print("[SYS] Arquivos temporarios de diagnostico limpos do diretorio raiz.")

def organize_models() -> None:
    """
    Verifica se existem arquivos de pesos do YOLO (.pt) soltos na pasta raiz do
    repositório e move-os automaticamente para o diretório de destino 'models/'.
    Garante a organização sistemática e evita poluição de arquivos grandes na raiz.
    """
    models_dir = "models"
    os.makedirs(models_dir, exist_ok=True)
    moved = False
    
    # Procura por qualquer arquivo yolo*.pt ou yolov*.pt na raiz
    for filename in os.listdir("."):
        if filename.startswith("yolo") and filename.endswith(".pt") and os.path.isfile(filename):
            dest = os.path.join(models_dir, filename)
            try:
                if os.path.exists(dest):
                    os.remove(filename)
                else:
                    os.rename(filename, dest)
                moved = True
            except Exception:
                pass
    if moved:
        print("[SYS] Arquivos de pesos base YOLO movidos para a pasta 'models/'.")

def run_local_training():
    """
    Executa o script de treinamento local a partir de 'scripts/train_local.py'.
    Usa um subprocesso isolado apontando para o interpretador Python do próprio
    ambiente virtual para manter o isolamento de escopo.
    """
    clear_terminal()
    print("======================================================================")
    print(" INICIANDO TREINAMENTO LOCAL (DATASET LOCAL)")
    print("======================================================================")
    print("Carregando o script de treinamento local a partir de 'scripts/train_local.py'...")
    script_path = os.path.join("scripts", "train_local.py")
    if not os.path.exists(script_path):
        print(f"[ERRO] Script de treinamento nao encontrado em: {script_path}")
        return
    try:
        # Executa o script utilizando o mesmo interpretador virtual
        subprocess.run([sys.executable, script_path], check=True)
    except subprocess.CalledProcessError:
        print("\n[FALHA] O processo de treinamento local falhou.")
    except KeyboardInterrupt:
        print("\n[INFO] Treinamento local interrompido pelo usuario.")

def run_roboflow_training():
    """
    Executa o script de treinamento via Roboflow a partir de 'scripts/train_custom.py'.
    Permite baixar conjuntos de dados anotados hospedados na nuvem e treinar localmente.
    """
    clear_terminal()
    print("======================================================================")
    print(" INICIANDO TREINAMENTO COM INTEGRACAO ROBOFLOW")
    print("======================================================================")
    print("Carregando o script de treinamento Roboflow a partir de 'scripts/train_custom.py'...")
    script_path = os.path.join("scripts", "train_custom.py")
    if not os.path.exists(script_path):
        print(f"[ERRO] Script de treinamento nao encontrado em: {script_path}")
        return
    try:
        # Executa o script utilizando o mesmo interpretador virtual
        subprocess.run([sys.executable, script_path], check=True)
    except subprocess.CalledProcessError:
        print("\n[FALHA] O processo de treinamento do Roboflow falhou.")
    except KeyboardInterrupt:
        print("\n[INFO] Treinamento Roboflow interrompido pelo usuario.")

def main():
    """Fluxo principal do menu interativo no console."""
    # Garante a limpeza inicial ao ligar
    clean_temp_files()
    organize_models()
    
    while True:
        clear_terminal()
        print_banner()
        check_cuda_and_torch()
        
        print("\nComo voce deseja treinar seu modelo personalizado?")
        print("-" * 70)
        print("  \033[92m[1]\033[0m Treinamento Local (usando imagens de 'datasets/custom_dataset/')")
        print("  \033[92m[2]\033[0m Treinamento via Roboflow (baixar dataset da nuvem e treinar)")
        print("  \033[91m[3]\033[0m Sair")
        print("-" * 70)
        
        try:
            choice = input("Digite a opcao desejada [1-3]: ").strip()
            if choice == "1":
                if check_dependencies():
                    run_local_training()
                    input("\nPressione ENTER para voltar ao menu...")
            elif choice == "2":
                if check_dependencies():
                    run_roboflow_training()
                    input("\nPressione ENTER para voltar ao menu...")
            elif choice == "3":
                print("\n[SYS] Saindo do assistente de treinamento. Ate logo!")
                break
            else:
                print("\n[AVISO] Opcao invalida. Tente novamente.")
                import time
                time.sleep(1.5)
        except KeyboardInterrupt:
            print("\n\n[SYS] Assistente de treinamento encerrado.")
            break

def ensure_venv():
    """
    Verifica se o script esta rodando dentro de um ambiente virtual.
    Caso nao esteja e a pasta '.venv' exista, re-executa o script usando o Python do '.venv'.
    """
    in_venv = (sys.prefix != sys.base_prefix) or ("VIRTUAL_ENV" in os.environ)
    if in_venv:
        return

    venv_dir = ".venv"
    if sys.platform == "win32":
        venv_python = os.path.join(venv_dir, "Scripts", "python.exe")
    else:
        venv_python = os.path.join(venv_dir, "bin", "python")

    if os.path.exists(venv_python):
        print(f"[BOOT] Detectamos execucao fora do ambiente virtual. Re-executando com '{venv_dir}'...")
        try:
            args = [venv_python] + sys.argv
            if sys.platform != "win32":
                os.execv(venv_python, args)
            else:
                sys.exit(subprocess.call(args))
        except Exception as e:
            print(f"[BOOT] Falha ao re-executar com o ambiente virtual: {e}")

if __name__ == "__main__":
    ensure_venv()
    main()
