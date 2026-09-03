#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Geracao de nuvem de pontos a partir do mapa de profundidade.

Fica separado do no ROS 2 de proposito: aqui e numpy puro, sem rclpy, entao a
matematica da reprojecao pode ser testada em qualquer maquina (inclusive Windows,
sem ROS instalado). O no so embrulha o resultado num sensor_msgs/PointCloud2.

Motivo de existir: o costmap do udh1_navigation usa nav2_costmap_2d::VoxelLayer,
que ja e 3D (z_voxels=16, obstaculos de 0.05 m a 1.80 m) mas hoje recebe uma unica
observation_source, o LIDAR 2D. Um LIDAR planar nao enxerga tampo de mesa, objeto
baixo no chao nem obstaculo suspenso. Publicando PointCloud2 a camera vira uma
segunda observation_source e cobre exatamente esse ponto cego.
"""

from typing import Optional, Tuple

import numpy as np


def depth_para_pontos(
    depth: np.ndarray,
    fx: float,
    fy: float,
    cx: float,
    cy: float,
    depth_scale: float = 0.001,
    stride: int = 4,
    z_min: float = 0.15,
    z_max: float = 4.0,
) -> np.ndarray:
    """
    Reprojeta um mapa de profundidade para pontos 3D no frame OTICO da camera.

    Convencao do frame optico (REP 103, ..._optical_frame): X para a direita,
    Y para baixo, Z para a frente. E o mesmo frame que o realsense2_camera usa, e
    difere do frame do corpo do robo - por isso o consumidor precisa da TF.

    Modelo pinhole:
        Z = depth[v, u] * depth_scale
        X = (u - cx) * Z / fx
        Y = (v - cy) * Z / fy

    Args:
        depth: mapa de profundidade 2-D (uint16 tipico, ou float32 ja em metros
            se depth_scale=1.0).
        fx, fy: distancias focais em pixels.
        cx, cy: ponto principal em pixels.
        depth_scale: fator para converter o valor bruto em METROS. A RealSense
            informa o seu em get_depth_scale() (nao assuma 0.001: varia por
            sensor e por modo).
        stride: amostra 1 pixel a cada `stride` em cada eixo. stride=4 reduz a
            nuvem em 16x. Isso importa: 848x480 inteiro sao ~407 mil pontos por
            frame, o que sufoca o costmap e a rede sem ganho de precisao.
        z_min, z_max: descarta pontos fora dessa faixa em metros. Alem do ruido,
            evita alimentar o costmap com leitura invalida (0) ou distante demais
            para ser confiavel.

    Returns:
        Array (N, 3) float32 com os pontos validos. Vazio (0, 3) se nao houver.
    """
    if depth is None or depth.ndim != 2 or depth.size == 0:
        return np.zeros((0, 3), dtype=np.float32)

    if stride < 1:
        stride = 1

    recorte = depth[::stride, ::stride]

    # Coordenadas de pixel REAIS (multiplicadas de volta pelo stride): usar o
    # indice do recorte deslocaria o ponto principal e entortaria a nuvem.
    altura, largura = recorte.shape
    us = (np.arange(largura, dtype=np.float32) * stride)
    vs = (np.arange(altura, dtype=np.float32) * stride)
    grade_u, grade_v = np.meshgrid(us, vs)

    z = recorte.astype(np.float32) * float(depth_scale)

    validos = (z > z_min) & (z < z_max) & np.isfinite(z)
    if not np.any(validos):
        return np.zeros((0, 3), dtype=np.float32)

    z = z[validos]
    u = grade_u[validos]
    v = grade_v[validos]

    x = (u - cx) * z / fx
    y = (v - cy) * z / fy

    return np.stack((x, y, z), axis=-1).astype(np.float32)


def pontos_para_pointcloud2(pontos: np.ndarray, stamp, frame_id: str):
    """
    Embrulha um array (N, 3) num sensor_msgs/PointCloud2 XYZ float32.

    Monta a mensagem na mao em vez de usar sensor_msgs_py.point_cloud2: aquele
    pacote nao vem instalado por padrao no Humble, e create_cloud_xyz32() itera
    em Python ponto a ponto - inviavel a 30 FPS. Aqui os bytes saem direto do
    buffer numpy.

    Importa rclpy/sensor_msgs so aqui dentro para este modulo continuar
    importavel (e testavel) em maquina sem ROS.
    """
    from sensor_msgs.msg import PointCloud2, PointField

    msg = PointCloud2()
    msg.header.stamp = stamp
    msg.header.frame_id = frame_id

    if pontos is None or len(pontos) == 0:
        pontos = np.zeros((0, 3), dtype=np.float32)

    pontos = np.ascontiguousarray(pontos, dtype=np.float32)

    # Nuvem "unordered": 1 linha, N colunas. E o formato que o costmap espera
    # quando nao ha estrutura de imagem preservada.
    msg.height = 1
    msg.width = int(pontos.shape[0])
    msg.fields = [
        PointField(name="x", offset=0, datatype=PointField.FLOAT32, count=1),
        PointField(name="y", offset=4, datatype=PointField.FLOAT32, count=1),
        PointField(name="z", offset=8, datatype=PointField.FLOAT32, count=1),
    ]
    msg.is_bigendian = False
    msg.point_step = 12
    msg.row_step = msg.point_step * msg.width
    msg.is_dense = True
    msg.data = pontos.tobytes()
    return msg


def montar_camera_info(
    largura: int,
    altura: int,
    intrinsecos: Tuple[float, float, float, float],
    stamp,
    frame_id: str,
):
    """
    Monta um sensor_msgs/CameraInfo a partir de (fx, fy, cx, cy).

    Sem CameraInfo publicado, qualquer consumidor que queira reprojetar pixel em
    raio 3D fica sem os intrinsecos. O modelo de distorcao vai como "plumb_bob"
    com coeficientes zerados: os frames que o projeto entrega ja vem retificados
    pelo SDK da RealSense.
    """
    from sensor_msgs.msg import CameraInfo

    fx, fy, cx, cy = intrinsecos

    msg = CameraInfo()
    msg.header.stamp = stamp
    msg.header.frame_id = frame_id
    msg.width = int(largura)
    msg.height = int(altura)
    msg.distortion_model = "plumb_bob"
    msg.d = [0.0, 0.0, 0.0, 0.0, 0.0]
    msg.k = [fx, 0.0, cx,
             0.0, fy, cy,
             0.0, 0.0, 1.0]
    msg.r = [1.0, 0.0, 0.0,
             0.0, 1.0, 0.0,
             0.0, 0.0, 1.0]
    msg.p = [fx, 0.0, cx, 0.0,
             0.0, fy, cy, 0.0,
             0.0, 0.0, 1.0, 0.0]
    return msg


def depth_para_16uc1(depth: Optional[np.ndarray], depth_scale: float = 0.001) -> Optional[np.ndarray]:
    """
    Normaliza um mapa de profundidade para uint16 em MILIMETROS (encoding 16UC1).

    E a convencao do ecossistema ROS para depth inteiro, e o que o
    depth_image_proc e o realsense2_camera usam. Um float32 ja em metros
    (depth_scale=1.0) tambem e aceito e convertido.
    """
    if depth is None or depth.ndim != 2:
        return None
    metros = depth.astype(np.float32) * float(depth_scale)
    milimetros = np.clip(metros * 1000.0, 0, 65535)
    return milimetros.astype(np.uint16)
