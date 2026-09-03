#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Orquestrador de Integração com o Robô - Droidians Computer Vision Suite
-----------------------------------------------------------------------
Este script gerencia o ciclo de execução do sistema de visão computacional em
um robô físico integrado ao ecossistema ROS 2 Humble.
Ele valida a presença da biblioteca ROS 2 'rclpy', fornece tutoriais guiados
para depuração ou instalação em Windows/Linux e oferece menus para execução
em modo headless (apenas o nó ROS 2) ou modo híbrido (servidor web + ROS 2).
"""

import os
import sys
import socket
import signal
import subprocess
import threading
import time

# Garante compatibilidade exclusiva com Linux
src_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "src")
if src_path not in sys.path:
    sys.path.insert(0, src_path)

from vision.os_check import check_linux
check_linux()

HOST = "127.0.0.1"
PORT = 8000
_active_proc = None # Guarda referência do subprocesso em execução (FastAPI ou nó ROS 2)

def clear_terminal():
    """Limpa a tela do terminal (Linux)."""
    os.system("cls" if sys.platform == "win32" else "clear")

def print_banner():
    """Exibe um cabeçalho gráfico estilizado no console indicando a inicialização do módulo do Robô."""
    print("======================================================================")
    print("   DROIDIANS REAL CV - INTEGRACAO E EXECUCAO NO ROBO (ROS 2)")
    print("======================================================================")
    print("Este script gerencia a execucao do sistema de visao computacional no robô,")
    print("permitindo rodar o Nó ROS 2 Standalone ou a Ponte Hibrida com Dashboard.")
    print("======================================================================\n")

def is_port_in_use(host: str, port: int) -> bool:
    """Verifica de forma assíncrona se uma determinada porta TCP está em uso."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.5)
        return s.connect_ex((host, port)) == 0


def _matar_porta_windows(port: int) -> bool:
    """
    Equivalente Windows do fuser/lsof: netstat lista quem esta LISTENING na porta e
    taskkill encerra o PID. Existe porque signal.SIGKILL NAO existe no Windows -
    usa-lo la levanta AttributeError antes mesmo de tentar matar o processo.
    """
    try:
        saida = subprocess.run(["netstat", "-ano"], capture_output=True, text=True).stdout
    except Exception:
        return False

    pids = set()
    for linha in saida.splitlines():
        p = linha.split()
        # TCP  0.0.0.0:8000  0.0.0.0:0  LISTENING  1234
        if (len(p) >= 5 and p[0].upper().startswith("TCP")
                and p[1].endswith(f":{port}") and p[3].upper() == "LISTENING"
                and p[4].isdigit() and p[4] != "0"):
            pids.add(p[4])

    matou = False
    for pid in pids:
        try:
            r = subprocess.run(["taskkill", "/F", "/PID", pid], capture_output=True)
            matou = matou or r.returncode == 0
        except Exception:
            pass
    return matou

def kill_port(port: int):
    """
    Libera a porta de rede informada matando os processos associados.
    Usa fuser/lsof no Linux e netstat/taskkill no Windows.
    """
    # SIGKILL/fuser/lsof nao existem no Windows: desvia antes de tocar neles.
    if sys.platform == "win32":
        if _matar_porta_windows(port):
            print(f"[SYS] Porta {port} liberada via taskkill.")
            return True
        return False

    try:
        subprocess.run(["fuser", "-k", f"{port}/tcp"], capture_output=True)
    except Exception:
        try:
            result = subprocess.run(["lsof", "-t", f"-i:{port}"], capture_output=True, text=True)
            pids = result.stdout.strip().split()
            for pid in pids:
                os.kill(int(pid), signal.SIGKILL)
        except Exception:
            pass


def shutdown_active_process():
    """
    Encerra o processo ativo (`_active_proc`) de forma limpa.
    Garante que nenhuma câmera física ou simulação permaneça travada na memória.
    """
    global _active_proc
    if _active_proc:
        print("\n[SYS] Encerrando subprocesso de forma graciosa...")
        try:
            _active_proc.terminate()
            _active_proc.wait(timeout=2)
        except Exception:
            try:
                _active_proc.kill()
            except Exception:
                pass
        _active_proc = None

def handle_exit(signum=None, frame=None):
    """Handler centralizado para interrupções (SIGINT/Ctrl+C). Limpa recursos e encerra o script."""
    shutdown_active_process()
    kill_port(PORT)
    print("[SYS] Execução do Robô encerrada com sucesso.")
    os._exit(0)

def print_ros2_tutorial():
    """
    Exibe um guia detalhado no console quando o ambiente ROS 2 não for detectado.
    Ensina de forma didática os comandos de instalação e compilação do Workspace no Ubuntu.
    """
    print("======================================================================")
    print(" \033[93mAVISO: AMBIENTE ROS 2 NÃO ENCONTRADO\033[0m")
    print("======================================================================")
    print("A biblioteca 'rclpy' não pôde ser importada neste ambiente Python.")
    print("A integração nativa com o robô necessita do ecossistema ROS 2 Humble (Linux).")
    print("\nPara configurar o ambiente no robô ou no WSL2, siga estes passos:")
    print("-" * 70)
    print("1. Certifique-se de estar rodando Ubuntu 22.04 LTS (nativo ou Docker).")
    print("2. Instale o ROS 2 Humble e o rclpy:")
    print("   \033[96msudo apt update && sudo apt install ros-humble-desktop python3-colcon-common-extensions\033[0m")
    print("3. Carregue as variáveis de ambiente do ROS 2:")
    print("   \033[96msource /opt/ros/humble/setup.bash\033[0m")
    print("4. Instale as dependências Python no ambiente ROS 2:")
    print("   \033[96mpip install ultralytics opencv-python pyrealsense2\033[0m")
    print("5. Compile o pacote Droidians Vision no Workspace:")
    print("   \033[96mcolcon build --symlink-install\033[0m")
    print("6. Dê source no Workspace compile-time:")
    print("   \033[96msource install/setup.bash\033[0m")
    print("-" * 70)
    print("\nComo você deseja prosseguir?")
    print("  [1] Executar em Modo de Simulação (FastAPI Standalone em Linux Sem ROS 2)")
    print("  [2] Sair")
    
    try:
        opt = input("\nEscolha uma opção [1-2]: ").strip()
        if opt == "1":
            print("\n[SYS] Iniciando Dashboard em Modo Simulação / Standalone...")
            script_path = "start_test.py"
            if os.path.exists(script_path):
                subprocess.run([sys.executable, script_path])
            else:
                print("[ERRO] start_test.py não encontrado na raiz.")
        else:
            print("[SYS] Encerrando.")
    except KeyboardInterrupt:
        pass

def run_headless_node(config):
    """
    Executa o nó ROS 2 Standalone (`src/vision/ros2_node.py`) em segundo plano (headless).
    Passa os parâmetros de configuração selecionados usando argumentos nativos do ROS 2 (`--ros-args`).
    Ideal para economizar recursos de CPU rodando diretamente no robô.
    """
    global _active_proc
    clear_terminal()
    print("======================================================================")
    print(" INICIANDO NÓ ROS 2 STANDALONE (HEADLESS - SEM DASHBOARD)")
    print("======================================================================")
    print("O nó rodará em segundo plano publicando tópicos do ROS 2:")
    print("  - Detecções:   /droidians/vision/detections (std_msgs/String)")
    print("  - Imagem BGR:  /droidians/vision/image_raw (sensor_msgs/Image)")
    print("  - Mapa Depth:  /droidians/vision/depth_raw (sensor_msgs/Image)")
    print("-" * 70)
    print(f"Configurações: Fonte={config['source']}, YOLO={config['enable_yolo']}, Face={config['enable_face_rec']}")
    print("Pressione Ctrl+C para encerrar o nó do robô.")
    print("=" * 70)

    # Constrói o comando repassando parâmetros nativamente ao ROS 2
    cmd = [
        sys.executable, 
        os.path.join("src", "vision", "ros2_node.py"),
        "--ros-args",
        "-p", f"input_source:={config['source']}",
        "-p", f"yolo_threshold:={config['threshold']}",
        "-p", f"enable_yolo:={str(config['enable_yolo']).lower()}",
        "-p", f"enable_face_rec:={str(config['enable_face_rec']).lower()}"
    ]

    try:
        # Executa e aguarda a finalização
        _active_proc = subprocess.Popen(cmd)
        _active_proc.wait()
    except KeyboardInterrupt:
        print("\n[INFO] Nó ROS 2 interrompido pelo usuário.")
    finally:
        shutdown_active_process()

def run_hybrid_bridge():
    """
    Inicializa o Dashboard FastAPI executando a ponte de WebSocket e
    publicadores de tópicos ROS 2 em concorrência.
    Permite monitorar a telemetria do robô de forma visual em tempo real no navegador.
    """
    global _active_proc
    clear_terminal()
    print("======================================================================")
    print(" INICIANDO PONTE HÍBRIDA (FASTAPI DASHBOARD + TÓPICOS ROS 2)")
    print("======================================================================")
    print("Inicializando o servidor FastAPI local e habilitando publicações do ROS 2.")
    print(f"Abra o painel web em http://{HOST}:{PORT} para monitoramento visual.")
    print("Pressione Ctrl+C para encerrar o stack híbrido do robô.")
    print("=" * 70)
    
    if is_port_in_use(HOST, PORT):
        print(f"[AVISO] Porta {PORT} em uso. Liberando...")
        kill_port(PORT)
        time.sleep(1.0)

    # Inicia start_test.py que gerencia uvicorn e abre navegador
    script_path = "start_test.py"
    if not os.path.exists(script_path):
        print("[ERRO] start_test.py não encontrado.")
        return
        
    # No robo o dashboard e acessorio: fechar a aba do navegador NAO pode
    # derrubar o servidor, senao a percepcao ROS 2 cai junto. O start_test.py
    # usa setdefault, entao este valor explicito prevalece sobre o padrao dele.
    child_env = os.environ.copy()
    child_env["DROIDIANS_AUTOSHUTDOWN"] = "0"

    try:
        _active_proc = subprocess.Popen([sys.executable, script_path], env=child_env)
        _active_proc.wait()
    except KeyboardInterrupt:
        print("\n[INFO] Stack Híbrido interrompido pelo usuário.")
    finally:
        shutdown_active_process()

def main():
    """Fluxo principal do menu interativo no robô."""
    # Registra sinais para captura de Ctrl+C e interrupções
    signal.signal(signal.SIGINT, handle_exit)
    signal.signal(signal.SIGTERM, handle_exit)

    # Verifica a presença do ROS 2 Humble tentando importar a rclpy
    ros2_found = False
    try:
        import rclpy
        ros2_found = True
    except ImportError:
        pass

    if not ros2_found:
        print_ros2_tutorial()
        return

    # Dicionário local para guardar as configurações de execução
    config = {
        "source": "auto",
        "threshold": "0.45",
        "enable_yolo": True,
        "enable_face_rec": False
    }

    while True:
        clear_terminal()
        print_banner()
        print(f"\033[92m[ROS 2 Humble Detectado com Sucesso!]\033[0m")
        print("\nEscolha a forma de execução com o robô:")
        print("-" * 70)
        print("  \033[96m[1]\033[0m Executar Nó ROS 2 Standalone (Headless - para o robô físico)")
        print("  \033[96m[2]\033[0m Executar Ponte Híbrida (FastAPI Dashboard + Tópicos ROS 2)")
        print("  \033[96m[3]\033[0m Configurar Parâmetros de Entrada da Visão")
        print("  \033[91m[4]\033[0m Sair")
        print("-" * 70)
        
        try:
            choice = input("Digite a opção desejada [1-4]: ").strip()
            if choice == "1":
                run_headless_node(config)
                input("\nPressione ENTER para voltar ao menu...")
            elif choice == "2":
                run_hybrid_bridge()
                input("\nPressione ENTER para voltar ao menu...")
            elif choice == "3":
                clear_terminal()
                print("======================================================================")
                print(" CONFIGURAÇÃO DE PARÂMETROS DO ROBÔ")
                print("======================================================================")
                
                # Configurar Fonte de Vídeo
                print(f"1. Fonte de vídeo atual: {config['source']}")
                src = input("   Escolha: realsense, ros_topic, webcam, laptop, video, screen (ENTER p/ manter): ").strip()
                if src: config['source'] = src
                
                # Configurar Limiar de Confiança da detecção
                print(f"\n2. Limiar de confiança YOLOv8 atual: {config['threshold']}")
                thresh = input("   Digite novo valor entre 0.0 e 1.0 (ENTER p/ manter): ").strip()
                if thresh: config['threshold'] = thresh
                
                # Habilitar/Desabilitar YOLOv8
                print(f"\n3. Executar Detecção de Objetos YOLO: {'Sim' if config['enable_yolo'] else 'Não'}")
                yolo_opt = input("   Ativar? [S/N] (ENTER p/ manter): ").strip().lower()
                if yolo_opt in ['s', 'sim', 'y', 'yes']: config['enable_yolo'] = True
                elif yolo_opt in ['n', 'nao', 'não', 'no']: config['enable_yolo'] = False
                
                # Habilitar/Desabilitar Reconhecimento Facial offline
                print(f"\n4. Executar Reconhecimento Facial: {'Sim' if config['enable_face_rec'] else 'Não'}")
                face_opt = input("   Ativar? [S/N] (ENTER p/ manter): ").strip().lower()
                if face_opt in ['s', 'sim', 'y', 'yes']: config['enable_face_rec'] = True
                elif face_opt in ['n', 'nao', 'não', 'no']: config['enable_face_rec'] = False
                
                print("\n[OK] Parâmetros configurados com sucesso!")
                time.sleep(1.5)
            elif choice == "4":
                print("\n[SYS] Encerrando. Até mais!")
                break
            else:
                print("\n[AVISO] Opção inválida. Tente novamente.")
                time.sleep(1.5)
        except KeyboardInterrupt:
            handle_exit()

def ensure_venv():
    """
    Verifica se o script esta rodando dentro de um ambiente virtual.
    Caso nao esteja e a pasta '.venv' exista, re-executa o script usando o Python do '.venv'.
    """
    in_venv = (sys.prefix != sys.base_prefix) or ("VIRTUAL_ENV" in os.environ)
    if in_venv:
        return

    venv_dir = ".venv"
    venv_python = os.path.join(venv_dir, "bin", "python")

    if os.path.exists(venv_python):
        print(f"[BOOT] Detectamos execucao fora do ambiente virtual. Re-executando com '{venv_dir}'...")
        try:
            args = [venv_python] + sys.argv
            os.execv(venv_python, args)
        except Exception as e:
            print(f"[BOOT] Falha ao re-executar com o ambiente virtual: {e}")

if __name__ == "__main__":
    ensure_venv()
    main()
