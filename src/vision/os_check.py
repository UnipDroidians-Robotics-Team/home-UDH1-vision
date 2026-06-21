#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import sys

def check_linux():
    """
    Verifica se o sistema operacional atual é Linux.
    Caso contrário, emite uma mensagem explicativa no terminal e encerra o processo.
    """
    if not sys.platform.startswith("linux"):
        print("\n" + "=" * 70)
        print("[ERRO CRÍTICO] COMPATIBILIDADE DE AMBIENTE RESTRITA")
        print("=" * 70)
        print("Este projeto foi configurado para rodar EXCLUSIVAMENTE em ambiente Linux.")
        print(f"Sistema operacional detectado: '{sys.platform}'")
        print("Por favor, execute este sistema em uma distribuição Linux (como Ubuntu ou Zorin OS).")
        print("=" * 70 + "\n")
        sys.exit(1)
