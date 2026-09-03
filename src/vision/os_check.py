#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import os
import sys

# Variavel de escape para desenvolvimento fora do Linux.
ESCAPE_VAR = "DROIDIANS_ALLOW_NON_LINUX"


def _autorizado_fora_do_linux() -> bool:
    return os.environ.get(ESCAPE_VAR, "").strip().lower() in ("1", "true", "yes")


def check_linux():
    """
    O ambiente homologado da equipe e Linux (Ubuntu 22.04 LTS) - ver commit 2f968a2.
    O robo UD-H1 roda ROS 2 Humble, que na pratica so existe la.

    Isso e politica de homologacao, nao limitacao tecnica do dashboard: no Windows o
    FastAPI, o OpenCV, o Ultralytics e ate o pyrealsense2 funcionam. O que NAO funciona
    fora do Linux e o 'rclpy' - ou seja, tudo que envolve topicos ROS 2.

    Por isso o bloqueio continua sendo o padrao, mas da para abrir explicitamente com:

        DROIDIANS_ALLOW_NON_LINUX=1

    Use isso apenas para mexer no dashboard/visao na sua maquina. Homologacao,
    testes de integracao e execucao no robo continuam sendo no Linux.
    """
    if sys.platform.startswith("linux"):
        return

    if _autorizado_fora_do_linux():
        print("\n" + "=" * 70)
        print(f"[AVISO] Executando fora do Linux ('{sys.platform}') via {ESCAPE_VAR}=1")
        print("=" * 70)
        print("Modo de desenvolvimento apenas. Nao homologado pela equipe.")
        print("")
        print("  NAO funciona aqui: nó ROS 2 (rclpy), publicacao/assinatura de topicos,")
        print("                     e portanto o modo hibrido do start_robot.py.")
        print("  Funciona: dashboard FastAPI, YOLOv8, webcam/video, analise de cor.")
        print("")
        print("O ambiente homologado e Ubuntu 22.04 LTS - use-o para validar de verdade.")
        print("=" * 70 + "\n")
        return

    print("\n" + "=" * 70)
    print("[ERRO CRÍTICO] COMPATIBILIDADE DE AMBIENTE RESTRITA")
    print("=" * 70)
    print("Este projeto foi configurado para rodar EXCLUSIVAMENTE em ambiente Linux.")
    print(f"Sistema operacional detectado: '{sys.platform}'")
    print("Por favor, execute este sistema em uma distribuição Linux (como Ubuntu ou Zorin OS).")
    print("")
    print("Para desenvolver o dashboard localmente mesmo assim (sem ROS 2), rode:")
    if sys.platform == "win32":
        print(f"    $env:{ESCAPE_VAR}=\"1\"; python start_test.py        # PowerShell")
    else:
        print(f"    {ESCAPE_VAR}=1 python start_test.py")
    print("=" * 70 + "\n")
    sys.exit(1)
