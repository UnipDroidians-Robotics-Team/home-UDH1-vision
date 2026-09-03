#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Valida a configuracao do dataset de treino customizado.

Trava duas regressoes que ja quebraram o treino da equipe:
  1. 'path:' com caminho absoluto de uma maquina especifica — o treino falha
     em qualquer outro clone.
  2. Pares imagem/label descasados entre images/ e labels/.
"""

import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATASETS_DIR = os.path.join(ROOT, "datasets")
YAML_PATH = os.path.join(DATASETS_DIR, "custom_dataset.yaml")

IMG_EXTS = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}


def main() -> int:
    print("=" * 60)
    print(" VALIDACAO DA CONFIGURACAO DO DATASET ")
    print("=" * 60)

    try:
        import yaml
    except ImportError:
        print("[FALHA] pyyaml nao instalado (declare-o em requirements.txt).")
        return 1

    if not os.path.exists(YAML_PATH):
        print(f"[FALHA] Arquivo nao encontrado: {YAML_PATH}")
        return 1

    with open(YAML_PATH, "r", encoding="utf-8") as f:
        data = yaml.safe_load(f)

    ok = True

    # 1. 'path' nao pode ser um caminho absoluto de maquina especifica.
    declared = data.get("path")
    if declared and os.path.isabs(str(declared)):
        print(f"[FALHA] 'path' absoluto no yaml: {declared}")
        print("        Isso quebra o treino em qualquer outra maquina.")
        print("        Remova a chave 'path:' e use caminhos relativos a pasta datasets/.")
        ok = False
    elif declared:
        print(f"[AVISO] 'path' relativo declarado: {declared}")
        print("        O Ultralytics resolve 'path' relativo contra o DATASETS_DIR")
        print("        global (~/datasets), nao contra este yaml. Prefira omiti-lo.")
        ok = False
    else:
        print("[OK] Sem 'path' absoluto — raiz do dataset e a pasta do proprio yaml.")

    # 2. Splits existem e imagens batem com labels.
    for split in ("train", "val"):
        rel = data.get(split)
        if not rel:
            print(f"[FALHA] Split '{split}' ausente no yaml.")
            ok = False
            continue

        img_dir = os.path.normpath(os.path.join(DATASETS_DIR, rel))
        lbl_dir = img_dir.replace(os.sep + "images" + os.sep, os.sep + "labels" + os.sep)

        if not os.path.isdir(img_dir):
            print(f"[FALHA] Pasta de imagens inexistente: {img_dir}")
            ok = False
            continue

        imgs = {os.path.splitext(f)[0] for f in os.listdir(img_dir)
                if os.path.splitext(f)[1].lower() in IMG_EXTS}

        if not os.path.isdir(lbl_dir):
            print(f"[FALHA] Pasta de labels inexistente: {lbl_dir}")
            ok = False
            continue

        lbls = {os.path.splitext(f)[0] for f in os.listdir(lbl_dir) if f.endswith(".txt")}

        sem_label = imgs - lbls
        sem_imagem = lbls - imgs
        if sem_label:
            print(f"[FALHA] {split}: {len(sem_label)} imagem(ns) sem label: {sorted(sem_label)[:5]}")
            ok = False
        if sem_imagem:
            print(f"[FALHA] {split}: {len(sem_imagem)} label(s) sem imagem: {sorted(sem_imagem)[:5]}")
            ok = False
        if not sem_label and not sem_imagem:
            print(f"[OK] {split}: {len(imgs)} imagens pareadas com labels.")

    # 3. Indices de classe das labels dentro do mapa 'names'.
    names = data.get("names") or {}
    if not names:
        print("[FALHA] 'names' ausente ou vazio no yaml.")
        ok = False
    else:
        validos = set(names.keys())
        usados = set()
        for split in ("train", "val"):
            rel = data.get(split)
            if not rel:
                continue
            lbl_dir = os.path.normpath(os.path.join(DATASETS_DIR, rel)).replace(
                os.sep + "images" + os.sep, os.sep + "labels" + os.sep)
            if not os.path.isdir(lbl_dir):
                continue
            for fname in os.listdir(lbl_dir):
                if not fname.endswith(".txt"):
                    continue
                with open(os.path.join(lbl_dir, fname), "r", encoding="utf-8") as f:
                    for line in f:
                        parts = line.split()
                        if parts:
                            usados.add(int(parts[0]))
        desconhecidos = usados - validos
        if desconhecidos:
            print(f"[FALHA] Labels usam classes fora de 'names': {sorted(desconhecidos)}")
            ok = False
        else:
            print(f"[OK] Classes usadas {sorted(usados)} cobertas por names={dict(names)}.")

    print("=" * 60)
    if ok:
        print("Resultado: DATASET CONFIGURADO CORRETAMENTE!")
        return 0
    print("Resultado: CONFIGURACAO DO DATASET INVALIDA.")
    return 1


if __name__ == "__main__":
    sys.exit(main())
