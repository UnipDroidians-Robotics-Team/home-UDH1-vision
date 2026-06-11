from setuptools import find_packages, setup
import os

package_name = 'computer_vision_unip_droidians'

setup(
    name=package_name,
    version='1.0.0',
    packages=find_packages(where='src'),
    package_dir={'': 'src'},
    data_files=[
        ('share/ament_index/resource_index/packages',
            ['resource/' + package_name]),
        ('share/' + package_name, ['package.xml']),
    ],
    install_requires=['setuptools'],
    zip_safe=True,
    maintainer='Droidians',
    maintainer_email='droidians@unip.br',
    description='Modulo de Visao Computacional para o robo de servico domestico UD-H1 (YOLOv8 + RealSense D457)',
    license='MIT',
    tests_require=['pytest'],
    entry_points={
        'console_scripts': [
            'vision_node = vision.ros2_node:main',
        ],
    },
)
