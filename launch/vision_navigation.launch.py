#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Sobe o no de visao ja publicando a nuvem de pontos para o costmap do
udh1_navigation, mais a TF estatica que liga a camera ao corpo do robo.

POR QUE ESTA TF EXISTE AQUI
---------------------------
O udh1_navigation publica apenas 'odom -> base_footprint' (base_driver.py) e o
AMCL fecha 'map -> odom'. NINGUEM publica o frame da camera. Sem ele, o costmap
recebe a nuvem, tenta transformar para 'odom', o tf2 falha e a nuvem inteira e
descartada - em silencio, sem erro obvio. Era o bloqueio nº 1 da integracao.

>>> OS VALORES ABAIXO SAO PLACEHOLDERS. PRECISAM SER MEDIDOS NO ROBO. <<<

Meca com trena, do centro do 'base_footprint' (projecao do centro do robo no
chao) ate a lente COLOR da RealSense:

    x -> para FRENTE, em metros
    y -> para ESQUERDA, em metros
    z -> para CIMA a partir do chao, em metros
    yaw/pitch/roll -> rotacao em radianos (0 se a camera aponta reto para frente)

Um erro de 5 cm aqui vira um obstaculo 5 cm fora do lugar no costmap. Meca com
cuidado antes de confiar no desvio de obstaculo.

A cadeia montada e:
    base_footprint -> camera_link -> camera_color_optical_frame

O segundo elo NAO e configuravel: e a rotacao fixa que converte o eixo do corpo
(x frente, y esquerda, z cima) para o eixo optico (x direita, y baixo, z frente),
conforme a REP 103. E o mesmo que o realsense2_camera publica.
"""

import os

from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, ExecuteProcess
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node

# Raiz do repositorio: este arquivo vive em <raiz>/launch/
RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# ---------------------------------------------------------------------------
# MEDIR NO ROBO E SUBSTITUIR (metros / radianos)
# ---------------------------------------------------------------------------
CAMERA_X = "0.10"     # frente
CAMERA_Y = "0.00"     # esquerda
CAMERA_Z = "0.45"     # altura a partir do chao
CAMERA_YAW = "0.0"
CAMERA_PITCH = "0.0"
CAMERA_ROLL = "0.0"
# ---------------------------------------------------------------------------


def generate_launch_description():
    input_source = LaunchConfiguration("input_source")
    stride = LaunchConfiguration("pointcloud_stride")

    return LaunchDescription([
        DeclareLaunchArgument(
            "input_source", default_value="realsense",
            description="realsense | ros_topic | auto"),
        DeclareLaunchArgument(
            "pointcloud_stride", default_value="4",
            description=(
                "Amostragem da nuvem. Medido: stride=4 da 21.7k pontos e 0.3 ms/frame; "
                "stride=1 da 346k pontos e 4 MB por mensagem, que satura a rede a 30 Hz "
                "sem ganho para um costmap de 5 cm."),
        ),

        # base_footprint -> camera_link  (POSICAO FISICA - MEDIR!)
        Node(
            package="tf2_ros",
            executable="static_transform_publisher",
            name="tf_base_para_camera",
            arguments=[
                "--x", CAMERA_X, "--y", CAMERA_Y, "--z", CAMERA_Z,
                "--yaw", CAMERA_YAW, "--pitch", CAMERA_PITCH, "--roll", CAMERA_ROLL,
                "--frame-id", "base_footprint",
                "--child-frame-id", "camera_link",
            ],
        ),

        # camera_link -> camera_color_optical_frame  (REP 103 - NAO alterar)
        # Rotacao fixa: -90 deg em Z seguido de -90 deg em X.
        Node(
            package="tf2_ros",
            executable="static_transform_publisher",
            name="tf_camera_para_optico",
            arguments=[
                "--x", "0", "--y", "0", "--z", "0",
                "--yaw", "-1.5707963", "--pitch", "0", "--roll", "-1.5707963",
                "--frame-id", "camera_link",
                "--child-frame-id", "camera_color_optical_frame",
            ],
        ),

        # Este repositorio ainda NAO e um pacote ament (nao tem package.xml), entao
        # o no e executado como script. Transforma-lo em pacote ament_python - como
        # o udh1_navigation ja e - e o proximo passo natural, mas mexe no layout do
        # workspace e deve ser combinado com a equipe antes.
        ExecuteProcess(
            cmd=[
                "python3", os.path.join(RAIZ, "src", "vision", "ros2_node.py"),
                "--ros-args",
                "-p", ["input_source:=", input_source],
                "-p", "publish_pointcloud:=true",
                "-p", ["pointcloud_stride:=", stride],
                "-p", "camera_frame_id:=camera_color_optical_frame",
            ],
            cwd=RAIZ,
            output="screen",
        ),
    ])
