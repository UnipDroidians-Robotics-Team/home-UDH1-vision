#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Smoke test de inicializacao do Dashboard.

Importa src/main.py e valida que a aplicacao FastAPI e construida por completo,
sem subir servidor nem abrir camera (o lifespan nao e executado pelo import).

Existe para travar uma classe de regressao que os testes de ambiente nao pegam:
dependencias exigidas apenas na DEFINICAO das rotas. Ex.: o endpoint
/upload_video usa UploadFile/File, e sem 'python-multipart' o FastAPI levanta
RuntimeError no momento do import — o servidor nunca sobe, mesmo com todas as
libs de visao instaladas corretamente.
"""

import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "src")
if SRC not in sys.path:
    sys.path.insert(0, SRC)


def main() -> int:
    print("=" * 60)
    print(" SMOKE TEST - IMPORTACAO DA APLICACAO FASTAPI ")
    print("=" * 60)

    try:
        from main import app
    except Exception as e:
        print(f"[FALHA] Nao foi possivel importar a aplicacao: {type(e).__name__}: {e}")
        print("        O Dashboard nao subiria neste ambiente.")
        return 1

    print("[OK] src/main.py importado e app FastAPI construido.")

    # Rotas que o Dashboard precisa expor para funcionar de ponta a ponta.
    esperadas = {"/", "/favicon.ico", "/upload_video", "/ws/stream"}
    registradas = {getattr(r, "path", None) for r in app.routes}

    faltando = esperadas - registradas
    if faltando:
        print(f"[FALHA] Rotas ausentes na aplicacao: {sorted(faltando)}")
        return 1

    for rota in sorted(esperadas):
        print(f"[OK] Rota registrada: {rota}")

    print("=" * 60)
    print("Resultado: APLICACAO INTEGRA E PRONTA PARA SUBIR!")
    return 0


if __name__ == "__main__":
    sys.exit(main())
