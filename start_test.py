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
    if sys.platform == "win32":
        candidates = [
            r"C:\Program Files\Google\Chrome\Application\chrome.exe",
            r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
            r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
            r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        ]
    else:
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
    """Monitora o processo do browser. Se fechado pelo usuario, finaliza o fluxo."""
    global _browser_proc
    proc = _browser_proc
    if proc is None:
        return
    while True:
        if proc.poll() is not None:
            if _browser_proc == proc:
                print("\n[BROWSER] Janela do dashboard fechada pelo usuario. Finalizando fluxo...")
                shutdown()
            break
        time.sleep(0.5)


def open_browser(url: str) -> None:
    global _browser_proc
    exe = find_browser_exe()
    if exe:
        if sys.platform == "win32":
            profile_dir = os.path.join(os.environ.get("TEMP", "."), "droidians_cv_profile")
        else:
            profile_dir = os.path.join(os.environ.get("TEMP", os.environ.get("TMPDIR", "/tmp")), "droidians_cv_profile")
        _browser_proc = subprocess.Popen(
            [exe, f"--app={url}", "--new-window",
             f"--user-data-dir={profile_dir}",
             "--no-first-run", "--disable-default-apps"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        print(f"[BROWSER] Dashboard aberto (PID {_browser_proc.pid})")
        # Inicia a thread de monitoramento do browser
        threading.Thread(target=monitor_browser_process, daemon=True).start()
    else:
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


def kill_port(port: int) -> bool:
    """
    Mata o processo que esta usando a porta (Windows & Linux).
    Retorna True se conseguiu matar.
    """
    if sys.platform == "win32":
        try:
            result = subprocess.run(
                ["netstat", "-ano"],
                capture_output=True, text=True
            )
            for line in result.stdout.splitlines():
                if f":{port}" in line and "LISTENING" in line:
                    pid = line.strip().split()[-1]
                    subprocess.run(["taskkill", "/PID", pid, "/F"],
                                   capture_output=True)
                    print(f"[SYS] Processo da porta {port} (PID {pid}) encerrado.")
                    return True
        except Exception as e:
            print(f"[ERRO] Nao foi possivel matar a porta {port}: {e}")
    else:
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
            if sys.platform == "win32":
                subprocess.run(["taskkill", "/PID", str(_server_pid), "/T", "/F"],
                               capture_output=True)
            else:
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
        return result.returncode == 0
    except Exception as e:
        print(f"[ERRO] Falha ao validar dependencias: {e}")
        return False


# ---------------------------------------------------------------------------
# Servidor
# ---------------------------------------------------------------------------

def open_browser_when_ready() -> None:
    for _ in range(30):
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

if __name__ == "__main__":
    try:
        if check_dependencies():
            start_server()
        else:
            print("\n[FALHA] Validacao de dependencias falhou.")
            sys.exit(1)
    except KeyboardInterrupt:
        shutdown()
