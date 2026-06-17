@echo off
cd /d "%~dp0"
title Droidians Vision Stack - WSL Linux Launcher
echo ======================================================================
echo          DROIDIANS REAL CV - INICIANDO NO LINUX (WSL2/UBUNTU)
echo ======================================================================
echo.
echo [WSL CAMERA] Compartilhando a camera integrada (1-6) com o Linux...
echo (Nota: Para dar certo, execute este arquivo .bat como Administrador)
usbipd bind --force --busid 1-6

echo [WSL CAMERA] Inicializando a maquina virtual do WSL em segundo plano...
wsl echo "WSL Ativo." >nul 2>nul

echo [WSL CAMERA] Anexando a camera ao WSL...
usbipd attach --wsl --busid 1-6
echo.
echo [LAUNCHER] Inicializando a aplicacao no Linux (WSL)...
echo.

wsl bash -c "if [ ! -d .venv_linux ] || ! .venv_linux/bin/python3 -c 'import fastapi, torch, ultralytics' 2>/dev/null; then echo '[LAUNCHER] Configurando ambiente virtual Linux (.venv_linux) e instalando dependencias...'; if [ ! -d .venv_linux ]; then python3 -m venv .venv_linux; fi; if [ ! -f .venv_linux/bin/activate ]; then echo '[ERRO] Nao foi possivel criar o ambiente virtual.'; echo 'Por favor, instale o python3-venv no Linux executando: sudo apt install python3-venv'; read -p 'Pressione ENTER para fechar...'; exit 1; fi; source .venv_linux/bin/activate && pip install --upgrade pip && pip install -r requirements.txt; fi; source .venv_linux/bin/activate && python3 start_test.py; echo ''; echo '=================================================='; echo 'Processo encerrado. Pressione ENTER para fechar...'; read"

echo.
echo [WSL CAMERA] Restaurando a camera de volta para o Windows host...
usbipd detach --busid 1-6
usbipd unbind --busid 1-6
echo [WSL CAMERA] Concluido. Câmera restaurada nativamente no Windows!
echo.
pause
