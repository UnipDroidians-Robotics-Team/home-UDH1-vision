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
├── src/
│   ├── main.py            # Servidor HTTP/WebSocket FastAPI
│   ├── test_env.py        # Validador de integridade das bibliotecas
│   ├── templates/         # Interface visual (HTML)
│   ├── static/            # Estilos, scripts JS e banco co-facial
│   └── vision/            # Core de visão (SOLID interfaces e motores)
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

## 📘 Manuais Detalhados
Para instruções aprofundadas, consulte a pasta [`docs/`](file:///c:/Users/mayco/Documents/GitHub/Computer_Vision_Unip_Droidians/docs):
- 📄 [Manual de Instalação e Execução](file:///c:/Users/mayco/Documents/GitHub/Computer_Vision_Unip_Droidians/docs/MANUAL_EXECUCAO.md)
- 📄 [Manual Prático de Operação](file:///c:/Users/mayco/Documents/GitHub/Computer_Vision_Unip_Droidians/docs/MANUAL_PRATICO.md)
- 📄 [Manual Técnico de Arquitetura](file:///c:/Users/mayco/Documents/GitHub/Computer_Vision_Unip_Droidians/docs/MANUAL_TECNICO.md)
