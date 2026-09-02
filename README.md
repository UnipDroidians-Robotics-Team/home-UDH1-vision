# 🤖 home-UDH1-vision — UD-H1 Vision Stack

<p align="center">
  <img src="https://img.shields.io/badge/Robotics%20Team-UnipDroidians-0A66C2?style=for-the-badge&logo=robot&logoColor=white" alt="Team UnipDroidians">
  <img src="https://img.shields.io/badge/Robot-UD--H1%20%28Home%20Service%29-107C41?style=for-the-badge" alt="Robot UD-H1">
  <img src="https://img.shields.io/badge/Competition-RoboCup%20%40Home-E4405F?style=for-the-badge" alt="RoboCup @Home">
  <img src="https://img.shields.io/badge/ROS%202-Humble%20Hawksbill-22314E?style=for-the-badge&logo=ros&logoColor=white" alt="ROS 2 Humble">
  <img src="https://img.shields.io/badge/Python-3.11-3776AB?style=for-the-badge&logo=python&logoColor=white" alt="Python 3.11">
</p>

Módulo de Visão Computacional Standalone de alta fidelidade e nó ROS 2 desenvolvido para o robô de serviço doméstico **UD-H1** pela equipe **UnipDroidians Robotics Team** (Universidade Paulista — UNIP). 

O sistema integra detecção de objetos por Inteligência Artificial (YOLOv8), classificação de cor por análise cromática de miolo (HSV), telemetria tridimensional $(X,Y,Z)$ com a câmera de profundidade **Intel RealSense D457**, radar top-down 2D em tempo real e reconhecimento facial local.

---

## 🏛️ Contexto no Ecossistema UD-H1

O robô **UD-H1** é a plataforma robótica desenvolvida pela equipe para pesquisa, desenvolvimento tecnológico e participação em competições de robótica de serviço (como **RoboCup @Home** e **OBR**).

* 📄 [Team Description Paper — UD-H1 | RoboCup Brazil 2025](https://drive.google.com/file/d/11ww-wr2phNZS1RJlTfM-87s0MKFhapgI/view?usp=sharing)
* 📐 **Padrão de Organização dos Módulos**: `{categoria}-{NOME-DO-ROBO}-{funcao}`
  * [`home-UDH1-vision`](https://github.com/UnipDroidians-Robotics-Team/home-UDH1-vision) — Percepção visual, detecção e coordenadas 3D *(este repositório)*
  * [`home-UDH1-navigation`](https://github.com/UnipDroidians-Robotics-Team/home-UDH1-navigation) — Navegação autônoma, mapeamento e odometria
  * [`home-UDH1-bringup`](https://github.com/UnipDroidians-Robotics-Team/home-UDH1-bringup) — Launch files e orquestração de nós
  * [`home-UDH1-firmware`](https://github.com/UnipDroidians-Robotics-Team/home-UDH1-firmware) — Controle de motores e atuadores de baixo nível
  * [`home-UDH1-description`](https://github.com/UnipDroidians-Robotics-Team/home-UDH1-description) — Modelo URDF, RViz e simulação Gazebo
  * [`home-UDH1-scripted-speech-face`](https://github.com/UnipDroidians-Robotics-Team/home-UDH1-scripted-speech-face) — Comunicação por voz e face animada

---

## 🚀 Principais Funcionalidades

- **Detecção de Objetos (YOLOv8)**: Reconhecimento de classes domésticas como pessoas, copos, laptops e garrafas com limiares de confiança ajustáveis em tempo real.
- **Classificação de Cor Dominante (HSV)**: Filtro de redução de 25% nas bordas da caixa delimitadora para isolar o objeto e extrair sua matiz média real, livre do ruído de fundo.
- **Coordenadas 3D e Bearing**: De-projeção matemática baseada nas lentes ópticas da câmera **Intel RealSense D457** para mapear as coordenadas $(X, Y, Z)$ em metros e azimute lateral em graus.
- **Radar Top-Down 2D**: Visualizador geométrico circular calibrado para 5 metros com rastro de movimentação degradê em tempo real para alvos móveis.
- **Reconhecimento Facial Local**: Cadastro dinâmico de pessoas via fotos salvas em pasta local (`known_faces`) analisadas de forma offline via redes MTCNN e InceptionResnetV1.
- **Dashboard Web Interativo**: Interface moderna em FastAPI + WebSockets com Glassmorphism, controles dinâmicos de FPS, limiares e alternância instantânea de câmeras/modelos.

---

## 🛠️ Tecnologias e Dependências

- **Plataforma Alvo (Homologação Oficial)**: Ubuntu 22.04 LTS (Jammy Jellyfish).
- **Core**: Python 3.11, OpenCV 4.13.0, NumPy 1.26.4.
- **Inteligência Artificial**: PyTorch 2.2.2 (CPU/CUDA), Ultralytics YOLOv8, facenet-pytorch, Hugging Face transformers.
- **Hardware Integration**: pyrealsense2 (Intel RealSense SDK 2.0).
- **Backend & Network**: FastAPI, WebSockets assíncronos, Uvicorn.
- **Frontend UI**: HTML5 Semântico, Vanilla CSS (Glassmorphism, Neon HSL), Vanilla JS.
- **Middleware Robótico**: ROS 2 Humble (`rclpy`, `sensor_msgs`, `std_msgs`).

---

## 📂 Organização do Repositório
 
```text
home-UDH1-vision/
├── .docs/                 # Manuais práticos, técnicos e guias de treinamento
│   ├── MANUAL_PRATICO.md
│   ├── MANUAL_TECNICO.md
│   ├── TREINAMENTO_LOCAL.md
│   └── TREINAMENTO_ROBOFLOW.md
├── .planning/             # Planos de desenvolvimento e arquitetura
├── datasets/              # Estrutura local para treinamento personalizado
├── models/                # Pasta central de pesos (.pt) do YOLOv8
├── scripts/               # Scripts utilitários de validação e treino
│   ├── test_env.py        # Validador de integridade do ambiente
│   ├── train_custom.py    # Pipeline de treino via Roboflow (nuvem)
│   └── train_local.py     # Pipeline de treino local (CUDA / RTX GPU)
├── src/                   # Código fonte da aplicação e pacote ROS 2
│   ├── main.py            # Servidor FastAPI e rotas de WebSocket
│   ├── templates/         # Interface web do Dashboard (HTML)
│   ├── static/            # Estilos CSS, scripts JS e fotos conhecidas
│   │   └── known_faces/   # Rostos cadastrados para reconhecimento facial
│   ├── vision/            # Core de processamento, pipelines e nó ROS 2
│   └── package.xml        # Manifesto do pacote ROS 2
├── start_test.py          # Validador de portas e inicializador do Dashboard
├── start_train.py         # Orquestrador interativo de treinos YOLOv8
├── start_robot.py         # Orquestrador de inicialização no robô (com/sem GUI)
└── README.md              # Documentação oficial do módulo
```

---

## 🏁 Como Começar (Instalação Rápida - Linux)

1. **Clone o repositório** e entre no diretório:
   ```bash
   git clone https://github.com/UnipDroidians-Robotics-Team/home-UDH1-vision.git
   cd home-UDH1-vision
   ```

2. **Crie e ative o ambiente virtual**:
   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   ```

3. **Instale as dependências**:
   ```bash
   pip install -r requirements.txt
   ```

4. **Cadastre rostos conhecidos (Opcional)**:
   Cole fotos frontais nítidas dos membros da equipe na pasta `src/static/known_faces/` com o nome `Nome_Sobrenome.jpg`.

5. **Execute a aplicação com o inicializador inteligente**:
   ```bash
   python3 start_test.py
   ```
 
6. Acesse o Dashboard em: **`http://127.0.0.1:8000`**
 
---

## 🎮 Scripts Interativos de Execução

Fornecemos três scripts utilitários na raiz para simplificar os fluxos de trabalho:

* **`start_test.py` (Dashboard / Simulação)**:
  - Valida dependências, libera portas de rede ocupadas e inicia o Dashboard local (abrindo o navegador automaticamente).
* **`start_train.py` (Assistente de Treinamento YOLOv8)**:
  - Detecta GPU dedicada NVIDIA / aceleração CUDA.
  - Menu interativo para alternar entre **Treino Local** (`datasets/custom_dataset/`) ou **Treino em Nuvem** via Roboflow.
  - Exporta e organiza automaticamente os pesos gerados (`best.pt`) para a pasta `models/`.
* **`start_robot.py` (Execução e Integração no Robô)**:
  - Avalia se o ambiente ROS 2 (`rclpy`) está disponível.
  - Fornece suporte passo a passo de compilação com `colcon`.
  - Permite escolher entre o **Nó Standalone Headless** (ideal para economizar CPU embarcada) ou a **Ponte Híbrida** (ROS 2 + Dashboard Web).

---
 
## 🤖 Integração com ROS 2 Humble (Linux)

O repositório é estruturado como um pacote nativo do ROS 2 (`ament_python`), permitindo sua compilação diretamente no workspace de trabalho do robô.

### 1. Compilação no Workspace

Crie um link simbólico ou copie o repositório para o diretório `src/` do seu workspace:
```bash
cd ~/athome_ws
colcon build --packages-select computer_vision_unip_droidians
source install/setup.bash
```

### 2. Executando o Nó Standalone (Headless)

Para rodar a percepção de imagem e publicar as detecções em tópicos do ROS 2 sem o servidor web:
```bash
ros2 run computer_vision_unip_droidians vision_node
```

**Tópicos Publicados:**
- `/droidians/vision/detections` (`std_msgs/msg/String`): Payload JSON com classes, coordenadas 3D $(X,Y,Z)$, bearing, distância e cor dominante.
- `/droidians/vision/image_raw` (`sensor_msgs/msg/Image`): Imagem colorida anotada (com bounding boxes).
- `/droidians/vision/depth_raw` (`sensor_msgs/msg/Image`): Mapa colormap de profundidade.

---

## ☁️ Servidor de Inferência Local do Roboflow (Self-Hosted)

O projeto suporta o uso de um servidor de inferência local (`roboflow/inference`) em vez da nuvem padrão. Isso reduz a latência e permite rodar os workflows de forma 100% offline.

**Via Docker (com GPU Nvidia):**
```bash
docker run -d --gpus all -p 9001:9001 roboflow/inference:latest
```

**Via Python CLI:**
```bash
pip install inference-cli
inference server start
```

No arquivo `.env`:
```env
ROBOFLOW_API_KEY=sua_chave_privada_aqui
ROBOFLOW_WORKSPACE=seu_workspace_aqui
ROBOFLOW_WORKFLOW=seu_workflow_aqui
ROBOFLOW_API_URL=http://localhost:9001
```

---

## 📘 Manuais Detalhados

Para instruções completas e guias aprofundados, consulte a pasta [`.docs/`](.docs/):

* 📄 [Manual Prático de Instalação, Execução e Operação](.docs/MANUAL_PRATICO.md)
* 📄 [Manual Técnico de Arquitetura](.docs/MANUAL_TECNICO.md)
* 📄 [Guia de Treinamento Local](.docs/TREINAMENTO_LOCAL.md)
* 📄 [Guia de Treinamento via Roboflow](.docs/TREINAMENTO_ROBOFLOW.md)

---

## 📞 Contato & Mídias da Equipe

<p align="left">
  <a href="mailto:Robotica@unip.br">
    <img src="https://img.shields.io/badge/E--mail%20Institucional-Robotica%40unip.br-0078D4?style=for-the-badge&logo=microsoftoutlook&logoColor=white" alt="E-mail Institucional">
  </a>
  <a href="mailto:unipdroidians@gmail.com">
    <img src="https://img.shields.io/badge/E--mail%20Equipe-unipdroidians%40gmail.com-D14836?style=for-the-badge&logo=gmail&logoColor=white" alt="E-mail da Equipe">
  </a>
  <a href="https://www.instagram.com/droidians.official/">
    <img src="https://img.shields.io/badge/Instagram-droidians.official-E4405F?style=for-the-badge&logo=instagram&logoColor=white" alt="Instagram">
  </a>
  <a href="https://www.unipdroidians.com">
    <img src="https://img.shields.io/badge/Site-unipdroidians.com-0A66C2?style=for-the-badge&logo=googlechrome&logoColor=white" alt="Website">
  </a>
  <a href="https://www.youtube.com/@droidiansunip">
    <img src="https://img.shields.io/badge/YouTube-Droidians%20UNIP-FF0000?style=for-the-badge&logo=youtube&logoColor=white" alt="YouTube">
  </a>
</p>
