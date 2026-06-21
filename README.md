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

- **Plataforma Alvo (Homologação Oficial)**: Ubuntu 22.04 LTS (Jammy Jellyfish).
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
├── datasets/              # Estrutura local para treinamento personalizado
├── docs/                  # Manuais técnicos, práticos e de execução
├── models/                # Pasta central de pesos (.pt) do YOLOv8
├── scripts/               # Scripts de validação e treinamento
│   ├── test_env.py        # Validador de integridade das dependências
│   ├── train_custom.py    # Script de treinamento via Roboflow (nuvem)
│   └── train_local.py     # Script de treinamento local (com CUDA/RTX GPU)
├── src/                   # Código fonte e pacote ROS 2
│   ├── main.py            # Servidor FastAPI e WebSocket (decolplado de CV)
│   ├── templates/         # Dashboard visual (HTML)
│   ├── static/            # CSS premium, JS client e banco de conhecidos
│   └── vision/            # Core de processamento de imagem e nó ROS 2
├── README.md              # Este manual geral
├── start_test.py          # Validador e inicializador do Dashboard
├── start_train.py         # Orquestrador interativo de treinos YOLOv8
└── start_robot.py         # Orquestrador de testes e execução no robô
```

---

## 🏁 Como Começar (Instalação Rápida - Linux)

1. **Clone o repositório** e entre na pasta.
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

   Cole fotos frontais nítidas dos integrantes da equipe na pasta [`src/static/known_faces/`](file:///home/maycon/Documentos/GitHub/Computer_Vision_Unip_Droidians/src/static/known_faces/) salvando como `nome.jpg`.

5. **Execute a aplicação com um único comando**:
 
   ```bash
   python3 start_test.py
   ```
 
6. Abra seu navegador em: **`http://127.0.0.1:8000`**
 
---

## 🎮 Roteadores e Inicializadores (Scripts da Raiz)

Para facilitar o desenvolvimento, fornecemos três scripts de entrada interativos no diretório raiz:

* **[`start_test.py`](file:///c:/Users/mayco/Documents/GitHub/Computer_Vision_Unip_Droidians/start_test.py) (Dashboard / Simulação)**:
  - Valida dependências, recupera automaticamente problemas de incompatibilidade NumPy/PyTorch destravando portas de rede, e inicia o Dashboard local (abrirá automaticamente o navegador em `http://127.0.0.1:8000`).
* **[`start_train.py`](file:///c:/Users/mayco/Documents/GitHub/Computer_Vision_Unip_Droidians/start_train.py) (Assistente de Treinamento YOLOv8)**:
  - Verifica se a aceleração CUDA está ativa no PyTorch (mostra placa dedicada NVIDIA ativa como a RTX 4060).
  - Menu CLI para escolher entre **Treino Local** (imagens salvas em `datasets/custom_dataset/`) ou **Treino via Roboflow** (nuvem).
  - Limpa logs de rascunhos e organiza automaticamente os pesos gerados (`best.pt`) dentro da pasta `models/`.
* **[`start_robot.py`](file:///home/maycon/Documentos/GitHub/Computer_Vision_Unip_Droidians/start_robot.py) (Execução e Integração no Robô)**:
  - Analisa se o ambiente do ROS 2 está disponível (`rclpy`).
  - Se rodar em máquina de desenvolvimento sem ROS 2, fornece um tutorial passo a passo formatado de sourcing e compilação do colcon no Ubuntu.
  - Se rodar no robô com ROS 2 ativo:
    - **Opção 1**: Executar Nó Standalone headless (sem dashboard para economizar CPU no computador embarcado do robô).
    - **Opção 2**: Executar Ponte Híbrida (FastAPI Dashboard + Tópicos ROS 2).
    - **Opção 3**: Ajustar parâmetros dinâmicos de visão via CLI.

---
 
## 🤖 Integração com ROS 2 Humble (Linux)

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

## 🐧 Executando no Linux (Dashboard Web)

Para iniciar o painel web em sistemas Linux (como Ubuntu ou Zorin OS):
```bash

# Ativar ambiente virtual linux

source .venv/bin/activate

# Iniciar stack de visão

python3 start_test.py
```
*(O script buscará automaticamente o navegador Google Chrome, Chromium ou Firefox para abrir a janela do dashboard local).*

---

## ☁️ Servidor de Inferência Local do Roboflow (Self-Hosted)

O projeto suporta o uso de um servidor de inferência local (`roboflow/inference`) em vez da nuvem padrão. Isso reduz drasticamente a latência de rede e permite rodar o processamento dos workflows do Roboflow de forma 100% offline e local (utilizando GPU ou CPU).

### 1. Executando o Servidor de Inferência Local

Você pode iniciar o servidor localmente via Docker (recomendado para suporte a GPU) ou usando a ferramenta CLI do Roboflow:

**Via Docker (com suporte a GPU Nvidia):**
```bash
docker run -d --gpus all -p 9001:9001 roboflow/inference:latest
```

**Via Python CLI (execução nativa):**
```bash
# Instale a ferramenta CLI do Roboflow
pip install inference-cli

# Inicie o servidor local na porta 9001
inference server start
```

### 2. Configurando o Projeto

Modifique o seu arquivo `.env` para apontar para o servidor local:
```env
ROBOFLOW_API_KEY=sua_chave_privada_aqui
ROBOFLOW_WORKSPACE=seu_workspace_aqui
ROBOFLOW_WORKFLOW=seu_workflow_aqui

# Apontar para o servidor de inferência local
ROBOFLOW_API_URL=http://localhost:9001
```

Com essa configuração, quando você selecionar a opção **"Roboflow API (Nuvem - find-trakinas)"** no painel de controle, o sistema passará a se conectar ao seu servidor local rodando na porta `9001`, executando o workflow localmente e de forma rápida.

---

## 📘 Manuais Detalhados

Para instruções aprofundadas, consulte a pasta [`.docs/`](.docs/):

* 📄 [Manual Prático de Instalação, Execução e Operação](.docs/MANUAL_PRATICO.md)
* 📄 [Manual Técnico de Arquitetura](.docs/MANUAL_TECNICO.md)


