#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import os
import sys
import socket
import signal
import subprocess
import threading
import time
import webbrowser

# Garante compatibilidade exclusiva com Linux
src_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "src")
if src_path not in sys.path:
    sys.path.insert(0, src_path)

from vision.os_check import check_linux
check_linux()

HOST = "127.0.0.1"
PORT = 8000
URL  = f"http://{HOST}:{PORT}"

# Handles globais
_browser_proc = None
_server_pid   = None   # PID do processo Uvicorn filho


# ---------------------------------------------------------------------------
# Utilitarios
# ---------------------------------------------------------------------------

def is_port_in_use(host: str, port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(1)
        return s.connect_ex((host, port)) == 0


def find_browser_exe():
    candidates = [
        "/usr/bin/google-chrome",
        "/usr/bin/chromium-browser",
        "/usr/bin/firefox",
        "/usr/bin/microsoft-edge",
        "/usr/bin/chromium",
        "/snap/bin/chromium"
    ]
    for path in candidates:
        if os.path.exists(path):
            return path
    return None


def monitor_browser_process() -> None:
    """Monitora o processo do browser."""
    global _browser_proc
    proc = _browser_proc
    if proc is None:
        return
    while True:
        if proc.poll() is not None:
            if _browser_proc == proc:
                print("\n[BROWSER] Janela do dashboard fechada.")
                # shutdown()  # Comentado para evitar que o servidor caia se o Chrome desanexar/encerrar o processo wrapper
            break
        time.sleep(0.5)


def open_browser(url: str) -> None:
    import webbrowser
    webbrowser.open(url)
    print(f"[BROWSER] Dashboard aberto em: {url}")


def close_browser() -> None:
    global _browser_proc
    if _browser_proc is None:
        return
    if _browser_proc.poll() is not None:
        _browser_proc = None
        return
    pid = _browser_proc.pid
    print(f"[BROWSER] Fechando browser (PID {pid})...")
    try:
        _browser_proc.terminate()
        _browser_proc.wait(timeout=2)
    except Exception:
        try:
            _browser_proc.kill()
        except Exception:
            pass
    _browser_proc = None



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

def kill_port(port: int) -> bool:
    """
    Mata o processo que esta usando a porta (fuser/lsof no Linux, netstat/taskkill no Windows).
    Retorna True se conseguiu matar.
    """
    # SIGKILL/fuser/lsof nao existem no Windows: desvia antes de tocar neles.
    if sys.platform == "win32":
        if _matar_porta_windows(port):
            print(f"[SYS] Porta {port} liberada via taskkill.")
            return True
        return False

    try:
        # Tenta fuser
        subprocess.run(["fuser", "-k", f"{port}/tcp"], capture_output=True)
        print(f"[SYS] Porta {port} liberada via fuser.")
        return True
    except Exception:
        try:
            # Fallback para lsof
            result = subprocess.run(["lsof", "-t", f"-i:{port}"], capture_output=True, text=True)
            pids = result.stdout.strip().split()
            for pid in pids:
                os.kill(int(pid), signal.SIGKILL)
            print(f"[SYS] Porta {port} liberada via lsof.")
            return True
        except Exception as e:
            print(f"[ERRO] Nao foi possivel liberar a porta {port}: {e}")
    return False


def shutdown(signum=None, frame=None) -> None:
    """Handler central de encerramento — chamado pelo Ctrl+C ou signal."""
    print("\n[SYS] Encerrando servidor e liberando camera...")
    close_browser()

    global _server_pid
    if _server_pid:
        try:
            os.kill(_server_pid, signal.SIGTERM)
            print(f"[SYS] Servidor (PID {_server_pid}) encerrado.")
        except Exception:
            pass
        _server_pid = None

    # Garantia final: mata qualquer processo na porta
    time.sleep(0.5)
    if is_port_in_use(HOST, PORT):
        kill_port(PORT)

    print("[SYS] Ate mais!")
    os._exit(0)



# ---------------------------------------------------------------------------
# Verificacao de dependencias
# ---------------------------------------------------------------------------

def check_dependencies() -> bool:
    print("[INIT] Verificando dependencias antes de iniciar o servidor...")
    env_script = os.path.join("scripts", "test_env.py")
    if not os.path.exists(env_script):
        print(f"[ERRO] Script validador nao encontrado em: {env_script}")
        return False
    try:
        result = subprocess.run([sys.executable, env_script], capture_output=False)
        if result.returncode == 0:
            return True
        elif result.returncode == 2:
            print("\n[DESEMPENHO] Foi detectado que seu sistema possui uma GPU NVIDIA dedicada,")
            print("             mas o PyTorch esta instalado na versao CPU (sem suporte CUDA).")
            if not sys.stdin.isatty():
                print("[INFO] Console nao interativo. Mantendo execucao em CPU.")
                return True
                
            try:
                print("\nDeseja instalar automaticamente a versao do PyTorch com suporte a GPU (CUDA)?")
                print("Isso acelerara a deteccao YOLO em ate 20x, usando o desempenho da GPU + CPU.")
                resp = input("Instalar agora? [S/N]: ").strip().lower()
                if resp in ['s', 'sim', 'y', 'yes', '']:
                    print("\n[INIT] Instalando PyTorch + CUDA 12.1...")
                    print("[INFO] Esta operacao pode levar alguns minutos. Aguarde...")
                    
                    pip_cmd = [
                        sys.executable, "-m", "pip", "install", 
                        "torch==2.2.2", "torchvision==0.17.2", 
                        "--index-url", "https://download.pytorch.org/whl/cu121", 
                        "--force-reinstall"
                    ]
                    install_res = subprocess.run(pip_cmd, capture_output=False)
                    if install_res.returncode == 0:
                        print("[OK] PyTorch com suporte a GPU (CUDA) instalado com sucesso!")
                        print("[INFO] Re-executando validacao de dependencias...")
                        recheck_res = subprocess.run([sys.executable, env_script], capture_output=False)
                        return recheck_res.returncode == 0
                    else:
                        print("[AVISO] Falha ao instalar versao CUDA do PyTorch. Continuando com CPU...")
                        return True
                else:
                    print("[INFO] Continuando com a execucao em CPU...")
                    return True
            except Exception as e:
                print(f"[AVISO] Erro ao obter input ou instalar: {e}")
                print("[INFO] Continuando com a execucao em CPU...")
                return True
        elif result.returncode == 3:
            print("\n[CONFLITO] Foi detectada uma incompatibilidade entre as versoes do NumPy e PyTorch.")
            print("           Geralmente, isso ocorre quando o NumPy 2.x esta instalado com uma versao antiga do PyTorch.")
            if not sys.stdin.isatty():
                print("[INFO] Console nao interativo. Nao e possivel corrigir automaticamente.")
                return False
                
            try:
                print("\nDeseja instalar automaticamente uma versao compativel do NumPy (numpy<2)?")
                resp = input("Corrigir agora? [S/N]: ").strip().lower()
                if resp in ['s', 'sim', 'y', 'yes', '']:
                    # Liberar porta 8000 para evitar arquivos travados
                    if is_port_in_use(HOST, PORT):
                        print(f"[INFO] Liberando porta {PORT} para destravar arquivos do NumPy...")
                        kill_port(PORT)
                        time.sleep(1.0)
                        
                    print("\n[INIT] Instalando NumPy compativel (numpy<2)...")
                    pip_cmd = [
                        sys.executable, "-m", "pip", "install", 
                        "numpy<2", "--force-reinstall", "--no-cache-dir"
                    ]
                    install_res = subprocess.run(pip_cmd, capture_output=False)
                    if install_res.returncode == 0:
                        print("[OK] NumPy compativel instalado com sucesso!")
                        print("[INFO] Re-executando validacao de dependencias...")
                        recheck_res = subprocess.run([sys.executable, env_script], capture_output=False)
                        return recheck_res.returncode == 0
                    else:
                        print("[AVISO] Falha ao instalar versao compativel do NumPy.")
                        return False
                else:
                    print("[INFO] Downgrade cancelado. A execucao nao podera continuar sem a interoperabilidade NumPy-PyTorch.")
                    return False
            except Exception as e:
                print(f"[AVISO] Erro ao obter input ou instalar: {e}")
                return False
        else:
            return False
    except Exception as e:
        print(f"[ERRO] Falha ao validar dependencias: {e}")
        return False


# ---------------------------------------------------------------------------
# Servidor
# ---------------------------------------------------------------------------

def open_browser_when_ready() -> None:
    for _ in range(120):
        time.sleep(0.5)
        if is_port_in_use(HOST, PORT):
            open_browser(URL)
            return
    print("[BROWSER] Timeout: servidor nao detectado na porta 8000.")


def start_server() -> None:
    global _server_pid

    # Se a porta ja esta em uso, pergunta se quer matar o servidor existente
    if is_port_in_use(HOST, PORT):
        print(f"\n[AVISO] Porta {PORT} ja em uso.")
        print("[AVISO] Matando servidor existente para iniciar um novo...")
        kill_port(PORT)
        time.sleep(1.5)  # aguarda a porta ser liberada

    print(f"\n[INIT] Iniciando servidor Uvicorn ({URL})...")

    # Garante src/ no path para 'from main import app'
    src_path = os.path.abspath("src")
    if src_path not in sys.path:
        sys.path.insert(0, src_path)

    # Este e o fluxo de dashboard local: encerrar o servidor quando o navegador
    # fecha e o comportamento desejado aqui. No robo (start_robot.py) o padrao do
    # main.py mantem o servidor vivo, para nao derrubar a percepcao ROS 2.
    # Precisa ser definido ANTES do 'from main import app'.
    os.environ.setdefault("DROIDIANS_AUTOSHUTDOWN", "1")

    # Registra Ctrl+C antes de iniciar o uvicorn
    signal.signal(signal.SIGINT,  shutdown)
    signal.signal(signal.SIGTERM, shutdown)

    # Thread que abre o browser assim que o servidor estiver pronto
    threading.Thread(target=open_browser_when_ready, daemon=True).start()

    try:
        import uvicorn
        from main import app  # noqa: E402

        # Executa uvicorn — quando Ctrl+C chegar, o signal handler acima cuida
        uvicorn.run(app, host=HOST, port=PORT)

    except SystemExit:
        pass  # lancado pelo shutdown()
    except ImportError as e:
        print(f"[ERRO] Dependencias nao carregadas: {e}")
        sys.exit(1)
    except OSError as e:
        print(f"[ERRO] Porta {PORT} em uso: {e}")
        sys.exit(1)
    except Exception as e:
        print(f"[ERRO] Servidor encerrou com erro inesperado: {e}")
        sys.exit(1)
    finally:
        close_browser()


# ---------------------------------------------------------------------------
# Entry-point
# ---------------------------------------------------------------------------

def clean_temp_files() -> None:
    # Remove pasta acidental se criada por erro de digitação de caminho
    import shutil
    if os.path.exists(" .planning"):
        try:
            shutil.rmtree(" .planning")
        except Exception:
            pass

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
        print("[SYS] Arquivos de pesos YOLO movidos para a pasta 'models/'.")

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
    try:
        clean_temp_files()
        organize_models()
        if check_dependencies():
            start_server()
        else:
            print("\n[FALHA] Validacao de dependencias falhou.")
            sys.exit(1)
    except KeyboardInterrupt:
        shutdown()
