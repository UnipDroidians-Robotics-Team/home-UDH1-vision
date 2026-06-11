# UD-H1 Vision Stack - Droidians Computer Vision Suite

Módulo de Visão Computacional Standalone de alta fidelidade desenvolvido para robôs de serviço doméstico pela equipe **UNIP Droidians**. O sistema integra detecção de objetos por Inteligência Artificial, classificação de cor por análise cromática de miolo, telemetria tridimensional via câmera de profundidade, rastreamento no radar circular e reconhecimento facial local.

---

## 🚀 Principais Funcionalidades

- **Detecção de Objetos (YOLOv8)**: Reconhecimento de classes domésticas como pessoas, copos, laptops e garrafas com limiares de confiança ajustáveis em tempo real.
- **Classificação de Cor Dominante (HSV)**: Filtro de redução de 25% nas bordas da caixa delimitadora para isolar o objeto e extrair sua matiz média real, livre do cenário de fundo.
- **Coordenadas 3D e Bearing**: De-projeção matemática baseada nas lentes ópticas da câmera **Intel RealSense D457** para mapear as coordenadas $(X, Y, Z)$ em metros e azimute lateral em graus.
- **Radar Top-Down 2D**: Visualizador geométrico circular calibrado para 5 metros com efeito visual premium de cauda/rastro de movimentação degradê para alvos móveis.
- **Reconhecimento Facial Local**: Cadastro dinâmico de pessoas via fotos salvas em pasta local (`known_faces`) analisadas de forma offline via redes MTCNN e InceptionResnetV1.

---

## 🛠️ Tecnologias e Dependências

- **Core**: Python 3.11, OpenCV 4.13.0, NumPy 1.26.4.
- **Inteligência Artificial**: PyTorch 2.2.2 (CPU/CUDA), Ultralytics YOLOv8, facenet-pytorch, Hugging Face transformers.
- **Hardware Integration**: pyrealsense2 (Intel RealSense SDK 2.0).
- **Backend & Network**: FastAPI, WebSockets assíncronos, Uvicorn.
- **Frontend UI**: HTML5 Semântico, Vanilla CSS (Glassmorphism, Neon HSL), Vanilla JS.

---

## 📂 Organização do Repositório

```text
Computer_Vision_Unip_Droidians/
├── .planning/             # Planos de desenvolvimento e metas GSD
├── docs/                  # Manuais técnicos, práticos e de execução
├── scripts/               # Scripts de validação e ferramentas auxiliares
│   ├── test_env.py        # Validador de integridade das bibliotecas
│   └── train_custom.py    # Script de treinamento da rede personalizada
├── src/                   # Pacote principal e metadados ROS 2
│   ├── package.xml        # Manifesto do pacote ROS 2
│   ├── setup.py           # Script de instalação do pacote ROS 2
│   ├── setup.cfg          # Configuração de scripts de execução
│   ├── main.py            # Servidor HTTP/WebSocket FastAPI
│   ├── templates/         # Interface visual (HTML)
│   ├── static/            # Estilos, scripts JS e banco co-facial
│   └── vision/            # Core de visão e nó ROS 2 Humble
├── README.md              # Este manual geral
└── start_test.py          # Script único de validação e início
```

---

## 🏁 Como Começar (Instalação Rápida)

1. **Clone o repositório** e entre na pasta.
2. **Crie e ative o ambiente virtual**:

   ```powershell
   python -m venv .venv
   .venv\Scripts\Activate.ps1
   ```

3. **Instale as dependências**:

   ```powershell
   pip install opencv-python ultralytics mediapipe fastapi uvicorn numpy==1.26.4 pyrealsense2 facenet-pytorch torch==2.2.2 torchvision==0.17.2 pillow
   ```

4. **Cadastre rostos conhecidos (Opcional)**:

   Cole fotos frontais nítidas dos integrantes da equipe na pasta [`src/static/known_faces/`](file:///c:/Users/mayco/Documents/GitHub/Computer_Vision_Unip_Droidians/src/static/known_faces/) salvando como `nome.jpg`.

5. **Execute a aplicação com um único comando**:

   ```powershell
   python start_test.py
   ```

6. Abra seu navegador em: **`http://127.0.0.1:8000`**

---

## 🤖 Integração com ROS 2 Humble (Linux / WSL2)

O repositório é estruturado como um pacote nativo do ROS 2 (`ament_python`), permitindo sua compilação em workspaces como o `colcon`.

### 1. Compilação no Workspace

Mova ou faça link simbólico do repositório dentro do seu workspace (ex: `~/athome_ws/src/`) e compile:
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

- `/droidians/vision/detections` (`std_msgs/msg/String`): Payload JSON contendo as classes, coordenadas 3D $(X,Y,Z)$, distância e cor dominante dos alvos.
- `/droidians/vision/image_raw` (`sensor_msgs/msg/Image`): Imagem colorida anotada (com bounding boxes).
- `/droidians/vision/depth_raw` (`sensor_msgs/msg/Image`): Mapa de calor da profundidade (colormap).

---

## 🐧 Executando no Linux / WSL2 (Dashboard Web)

O script `start_test.py` é totalmente multiplataforma. Para iniciar o painel web no Ubuntu ou WSL2:
```bash

# Ativar ambiente virtual linux

source .venv/bin/activate

# Iniciar stack de visão

python start_test.py
```
*(No Linux, o script buscará automaticamente o navegador Google Chrome, Chromium ou Edge para abrir a janela do dashboard local).*

---

## 📘 Manuais Detalhados

Para instruções aprofundadas, consulte a pasta [`docs/`](file:///c:/Users/mayco/Documents/GitHub/Computer_Vision_Unip_Droidians/docs):

- 📄 [Manual de Instalação e Execução](file:///c:/Users/mayco/Documents/GitHub/Computer_Vision_Unip_Droidians/docs/MANUAL_EXECUCAO.md)
- 📄 [Manual Prático de Operação](file:///c:/Users/mayco/Documents/GitHub/Computer_Vision_Unip_Droidians/docs/MANUAL_PRATICO.md)
- 📄 [Manual Técnico de Arquitetura](file:///c:/Users/mayco/Documents/GitHub/Computer_Vision_Unip_Droidians/docs/MANUAL_TECNICO.md)
