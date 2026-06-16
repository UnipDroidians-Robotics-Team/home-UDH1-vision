@echo off
title Droidians Robot ROS2 - WSL Linux Launcher
echo ======================================================================
echo          DROIDIANS ROBOT ROS2 - INICIANDO NO LINUX (WSL2/UBUNTU)
echo ======================================================================
echo.
echo [LAUNCHER] Inicializando o terminal nativo do Linux (WSL)...
echo.

start "WSL - Droidians Robot" wsl --cd . bash -c "if [ ! -d .venv_linux ] || ! .venv_linux/bin/python3 -c 'import fastapi, torch, ultralytics' 2>/dev/null; then echo '[LAUNCHER] Configurando ambiente virtual Linux (.venv_linux) e instalando dependencias...'; if [ ! -d .venv_linux ]; then python3 -m venv .venv_linux; fi; if [ ! -f .venv_linux/bin/activate ]; then echo '[ERRO] Nao foi possivel criar o ambiente virtual.'; echo 'Por favor, instale o python3-venv no Linux executando: sudo apt install python3-venv'; read -p 'Pressione ENTER para fechar...'; exit 1; fi; source .venv_linux/bin/activate && pip install --upgrade pip && pip install -r requirements.txt; fi; source .venv_linux/bin/activate; if [ -f /opt/ros/humble/setup.bash ]; then source /opt/ros/humble/setup.bash; fi; python3 start_robot.py; echo ''; echo '=================================================='; echo 'Processo encerrado. Pressione ENTER para fechar...'; read"

exit
