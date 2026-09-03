#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Utilitarios compartilhados pelos scripts de treinamento (local e via Roboflow).

Existe por dois motivos concretos:

1. Os dois scripts sobrescreviam 'models/best.pt' sem backup. Esse arquivo guarda os
   pesos treinados pela equipe e nao tem download: um treino ruim (ou interrompido no
   meio) apagava trabalho real. Agora todo treino guarda a versao anterior antes.
2. O train_custom.py pedia a chave da Roboflow com input(), que ECOA no terminal e fica
   no scrollback e no historico do shell. Este repo ja vazou uma chave uma vez; a leitura
   agora vem do .env, como o resto do projeto ja fazia, e o fallback nao ecoa.
"""

import os
import shutil
from datetime import datetime


def carregar_env(caminho: str = ".env") -> dict:
    """
    Le pares CHAVE=VALOR de um arquivo .env. Mesmo formato usado por
    src/vision/engines.py. Retorna dict vazio se o arquivo nao existir.
    """
    valores = {}
    if not os.path.exists(caminho):
        return valores
    try:
        with open(caminho, "r", encoding="utf-8") as f:
            for linha in f:
                linha = linha.strip()
                if not linha or linha.startswith("#") or "=" not in linha:
                    continue
                chave, _, valor = linha.partition("=")
                valores[chave.strip()] = valor.strip().strip("'\"")
    except Exception as e:
        print(f"[AVISO] Nao foi possivel ler '{caminho}': {e}")
    return valores


def obter_credencial(nome: str, descricao: str, segredo: bool = False) -> str:
    """
    Busca a credencial em .env, depois no ambiente, e so entao pergunta.

    Quando segredo=True usa getpass, que NAO ecoa o valor digitado - assim a chave nao
    fica visivel no terminal nem no historico.
    """
    valor = carregar_env().get(nome) or os.environ.get(nome, "")
    if valor:
        print(f"  - {nome}: obtido do .env/ambiente.")
        return valor.strip()

    if segredo:
        from getpass import getpass
        print(f"  - {nome} nao encontrado no .env. Digite abaixo (nao sera exibido).")
        return getpass(f"    {descricao}: ").strip()

    print(f"  - {nome} nao encontrado no .env.")
    return input(f"    {descricao}: ").strip()


def salvar_pesos_treinados(origem: str, destino: str = os.path.join("models", "best.pt")) -> bool:
    """
    Copia os pesos recem-treinados para 'destino', preservando o arquivo anterior.

    O backup vai para models/backups/best_<data>.pt. Retorna True se copiou.
    """
    if not os.path.exists(origem):
        print(f"[AVISO] Pesos nao encontrados na origem: {origem}")
        return False

    os.makedirs(os.path.dirname(destino) or ".", exist_ok=True)

    if os.path.exists(destino):
        pasta_backup = os.path.join(os.path.dirname(destino), "backups")
        os.makedirs(pasta_backup, exist_ok=True)
        carimbo = datetime.now().strftime("%Y%m%d_%H%M%S")
        backup = os.path.join(pasta_backup, f"best_{carimbo}.pt")
        try:
            shutil.copy2(destino, backup)
            print(f"[BACKUP] Pesos anteriores preservados em: '{backup}'")
        except Exception as e:
            # Falhar aqui e preferivel a sobrescrever sem backup.
            print(f"[ERRO] Nao foi possivel fazer backup de '{destino}': {e}")
            print("       Abortando a copia para nao perder os pesos existentes.")
            return False

    shutil.copy2(origem, destino)
    print(f"[SUCESSO] Pesos copiados para: '{destino}'")
    return True
