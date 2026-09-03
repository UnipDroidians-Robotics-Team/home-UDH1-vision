#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Testes da reprojecao de profundidade -> nuvem de pontos.

Roda SEM ROS 2 instalado: a matematica vive em src/vision/pointcloud.py em numpy
puro, e as mensagens sensor_msgs sao substituidas por stubs. Isso e proposital -
e a unica parte do caminho de integracao com a navegacao que o CI consegue
proteger de verdade, ja que o CI nao tem rclpy nem camera.

Erro de escala ou de sinal aqui vira obstaculo no lugar errado no costmap, que e
uma falha de seguranca. Por isso os valores sao conferidos contra o modelo
pinhole calculado na mao, e nao contra a saida da propria funcao.
"""

import os
import sys
import types

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src"))

FALHAS = []


def checar(condicao, descricao):
    if condicao:
        print(f"  [OK] {descricao}")
    else:
        print(f"  [FALHA] {descricao}")
        FALHAS.append(descricao)


def instalar_stubs_sensor_msgs():
    """Substitui sensor_msgs por stubs, para testar a montagem sem ROS instalado."""
    if "sensor_msgs.msg" in sys.modules:
        return

    class Header:
        def __init__(self):
            self.stamp = None
            self.frame_id = ""

    def fabrica(nome, campos):
        def init(self):
            self.header = Header()
            for chave, valor in campos.items():
                setattr(self, chave, valor)
        return type(nome, (object,), {"__init__": init})

    class PointField:
        FLOAT32 = 7

        def __init__(self, name="", offset=0, datatype=0, count=1):
            self.name = name
            self.offset = offset
            self.datatype = datatype
            self.count = count

    mod = types.ModuleType("sensor_msgs.msg")
    mod.PointCloud2 = fabrica("PointCloud2", dict(
        height=0, width=0, fields=[], is_bigendian=False,
        point_step=0, row_step=0, is_dense=False, data=b""))
    mod.CameraInfo = fabrica("CameraInfo", dict(
        width=0, height=0, distortion_model="", d=[], k=[], r=[], p=[]))
    mod.PointField = PointField

    pacote = types.ModuleType("sensor_msgs")
    pacote.msg = mod
    sys.modules["sensor_msgs"] = pacote
    sys.modules["sensor_msgs.msg"] = mod


def main():
    print("=" * 60)
    print(" TESTES DA NUVEM DE PONTOS (visao -> navegacao) ")
    print("=" * 60)

    instalar_stubs_sensor_msgs()
    from vision.pointcloud import (
        depth_para_pontos, pontos_para_pointcloud2,
        montar_camera_info, depth_para_16uc1,
    )

    fx = fy = 400.0
    cx, cy = 320.0, 240.0
    H, W = 480, 640

    print("\n[1] Geometria da reprojecao (modelo pinhole)")

    d = np.zeros((H, W), dtype=np.uint16)
    d[240, 320] = 2000
    p = depth_para_pontos(d, fx, fy, cx, cy, 0.001, stride=1)
    checar(p.shape == (1, 3) and np.allclose(p[0], [0.0, 0.0, 2.0]),
           "pixel no centro optico -> (0, 0, Z)")

    d = np.zeros((H, W), dtype=np.uint16)
    d[240, 420] = 2000
    p = depth_para_pontos(d, fx, fy, cx, cy, 0.001, stride=1)
    checar(np.isclose(p[0][0], (420 - cx) * 2.0 / fx),
           "X segue (u - cx) * Z / fx")

    d = np.zeros((H, W), dtype=np.uint16)
    d[340, 320] = 2000
    p = depth_para_pontos(d, fx, fy, cx, cy, 0.001, stride=1)
    checar(p[0][1] > 0, "Y positivo aponta para BAIXO (REP 103, frame optico)")

    print("\n[2] O stride nao pode deslocar a geometria")
    d = np.zeros((H, W), dtype=np.uint16)
    d[240, 420] = 2000
    a = depth_para_pontos(d, fx, fy, cx, cy, 0.001, stride=1)
    b = depth_para_pontos(d, fx, fy, cx, cy, 0.001, stride=4)
    checar(len(b) == 1 and np.allclose(a[0], b[0]),
           "mesmo ponto 3D com stride 1 e 4")

    print("\n[3] Escala do sensor (erro aqui = obstaculo na distancia errada)")
    d = np.zeros((H, W), dtype=np.uint16)
    d[240, 320] = 2000
    checar(np.isclose(depth_para_pontos(d, fx, fy, cx, cy, 0.001, stride=1)[0][2], 2.0),
           "depth_scale 0.001 -> 2.0 m")
    checar(np.isclose(depth_para_pontos(d, fx, fy, cx, cy, 0.0005, stride=1)[0][2], 1.0),
           "depth_scale 0.0005 -> 1.0 m (nao assume milimetro)")

    print("\n[4] Filtros de faixa e leitura invalida")
    d = np.zeros((H, W), dtype=np.uint16)
    d[100, 100] = 0
    d[110, 110] = 50
    d[120, 120] = 9000
    d[130, 130] = 1500
    p = depth_para_pontos(d, fx, fy, cx, cy, 0.001, stride=1, z_min=0.15, z_max=4.0)
    checar(len(p) == 1 and np.isclose(p[0][2], 1.5),
           "descarta 0, perto demais e longe demais")

    print("\n[5] Entradas degeneradas nao derrubam o no")
    for descricao, arr in (("None", None),
                           ("array vazio", np.zeros((0, 0), dtype=np.uint16)),
                           ("tudo zero", np.zeros((H, W), dtype=np.uint16))):
        checar(depth_para_pontos(arr, fx, fy, cx, cy).shape == (0, 3),
               f"{descricao} -> (0, 3) sem excecao")

    print("\n[6] Invariantes do PointCloud2")
    d = np.zeros((H, W), dtype=np.uint16)
    d[::10, ::10] = 1500
    pts = depth_para_pontos(d, fx, fy, cx, cy, 0.001, stride=2)
    msg = pontos_para_pointcloud2(pts, "stamp", "camera_color_optical_frame")
    checar(msg.point_step == 12, "point_step = 12 (3 float32)")
    checar(msg.row_step == msg.point_step * msg.width, "row_step = point_step * width")
    checar(len(msg.data) == msg.row_step * msg.height, "len(data) = row_step * height")
    checar([f.name for f in msg.fields] == ["x", "y", "z"], "campos x, y, z")
    checar([f.offset for f in msg.fields] == [0, 4, 8], "offsets 0, 4, 8")
    checar(msg.header.frame_id == "camera_color_optical_frame",
           "frame_id preenchido (sem ele o tf2 descarta a nuvem)")
    volta = np.frombuffer(msg.data, dtype=np.float32).reshape(-1, 3)
    checar(np.array_equal(volta, pts), "bytes voltam identicos aos pontos")

    vazio = pontos_para_pointcloud2(np.zeros((0, 3), np.float32), "s", "f")
    checar(vazio.width == 0 and len(vazio.data) == 0 and vazio.row_step == 0,
           "nuvem vazia gera mensagem valida")

    print("\n[7] CameraInfo")
    ci = montar_camera_info(W, H, (fx, fy, cx, cy), "stamp", "frame")
    checar(ci.k == [fx, 0.0, cx, 0.0, fy, cy, 0.0, 0.0, 1.0], "matriz K correta")
    checar(len(ci.p) == 12 and ci.p[0] == fx and ci.p[2] == cx, "matriz P correta")
    checar(len(ci.d) == 5 and ci.width == W and ci.height == H, "D, largura e altura")

    print("\n[8] Profundidade metrica 16UC1")
    d = np.zeros((4, 4), dtype=np.uint16)
    d[0, 0] = 1234
    mm = depth_para_16uc1(d, 0.001)
    checar(mm.dtype == np.uint16 and mm[0, 0] == 1234, "uint16 em milimetros")
    f32 = np.zeros((4, 4), dtype=np.float32)
    f32[0, 0] = 1.5
    checar(depth_para_16uc1(f32, 1.0)[0, 0] == 1500, "float32 em metros -> 1500 mm")
    checar(depth_para_16uc1(None) is None, "None -> None")

    print("\n" + "=" * 60)
    if FALHAS:
        print(f"Resultado: {len(FALHAS)} FALHA(S)")
        for f in FALHAS:
            print(f"  - {f}")
        print("=" * 60)
        sys.exit(1)
    print("Resultado: NUVEM DE PONTOS VALIDADA!")
    print("=" * 60)


if __name__ == "__main__":
    main()
