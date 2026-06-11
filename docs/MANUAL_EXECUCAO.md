# Manual de Execução e Instalação - Droidians Vision Stack

Este manual descreve o passo a passo para configurar o ambiente virtual no Windows, instalar as dependências, cadastrar faces e executar o servidor de visão.

---

## 1. Requisitos de Sistema

- **SO**: Windows 10/11 de 64 bits.
- **Python**: Versão 3.10 ou 3.11 (versão estável e testada: 3.11).
- **Hardware**: Câmera Intel RealSense D457 conectada em porta **USB 3.0** nativa (ou webcam para simulação).
- **Opcional**: Placa de vídeo dedicada Nvidia com drivers CUDA instalados (para execução ultrarápida do YOLOv8 e do Reconhecimento Facial).

---

## 2. Configuração do Ambiente Virtual (Passo a Passo)

Abra um terminal (PowerShell ou CMD) na pasta raiz do projeto e execute:

### Passo 1: Criar o Ambiente Virtual (.venv)

```powershell
python -m venv .venv
```

### Passo 2: Ativar o Ambiente Virtual

- **No PowerShell**:

  ```powershell
  .venv\Scripts\Activate.ps1
  ```

- **No CMD**:

  ```cmd
  .venv\Scripts\activate.bat
  ```

### Passo 3: Atualizar o Gerenciador de Pacotes (Pip)

```powershell
python -m pip install --upgrade pip
```

### Passo 4: Instalar as Dependências do Projeto

Execute o comando a seguir para instalar todos os pacotes nas versões alinhadas e sem conflitos no Windows:

```powershell
pip install opencv-python ultralytics mediapipe fastapi uvicorn numpy==1.26.4 pyrealsense2 facenet-pytorch torch==2.2.2 torchvision==0.17.2 pillow
```

---

## 3. Verificação do Ambiente

Após concluir a instalação de todas as dependências, execute o script validador automático para conferir se todos os módulos estão carregando corretamente e se o SDK da RealSense foi detectado:

```powershell
python scripts/test_env.py
```

### Exemplo de Retorno de Sucesso

```text
==================================================
 VERIFICAÇÃO DE AMBIENTE - DROIDIANS REAL SENSE CV
==================================================
[OK] OpenCV carregado. Versão: 4.13.0
[OK] NumPy carregado. Versão: 1.26.4
[OK] PyTorch carregado. Versão: 2.2.2+cpu
     Aceleração CUDA (GPU): Indisponível (Execução em CPU)
[OK] Ultralytics (YOLO) carregado. Versão: 8.4.64
[OK] RealSense SDK (pyrealsense2) instalado.
     -> O sistema poderá ler dados de profundidade reais da câmera física.
[OK] FastAPI (0.136.3) e Uvicorn (0.49.0) instalados.
==================================================
Resultado: AMBIENTE INTEGRADO COM SUCESSO!
Para iniciar o servidor, execute: python src/main.py
```

---

## 4. Executando a Aplicação

1. Certifique-se de que o ambiente virtual está ativo (`(.venv)` aparecendo no início do terminal).
2. Execute o servidor de backend:

   ```powershell
   python src/main.py
   ```

3. O terminal exibirá:

   `INFO: Uvicorn running on http://127.0.0.1:8000 (Press CTRL+C to quit)`

4. Abra o seu navegador web favorito (Chrome, Edge ou Firefox) e acesse:

   👉 **`http://127.0.0.1:8000`**

---

## 5. Estrutura de Arquivos Criada

```text
Computer_Vision_Unip_Droidians/
├── docs/
│   ├── MANUAL_PRATICO.md
│   ├── MANUAL_TECNICO.md
│   └── MANUAL_EXECUCAO.md
├── scripts/
│   ├── test_env.py            # Validador de dependências
│   └── train_custom.py        # Script de treinamento YOLO personalizado
├── requirements.txt
├── src/                       # Pacote principal e metadados ROS 2
│   ├── package.xml            # Manifesto do pacote ROS 2
│   ├── setup.py               # Script de instalação do pacote ROS 2
│   ├── setup.cfg              # Configuração de scripts de execução
│   ├── main.py                # Servidor FastAPI e WebSocket
│   ├── static/
│   │   ├── style.css          # Design Glassmorphism
│   │   ├── app.js             # WebSocket e Canvas Radar
│   │   └── known_faces/       # Cadastro de fotos faciais
│   │       └── README.txt
│   ├── templates/
│   │   └── index.html         # Painel HTML5 Semântico
│   └── vision/
│       ├── __init__.py
│       ├── interfaces.py      # Contratos SOLID
│       ├── realsense_source.py# Driver alinhado da RealSense D457
│       ├── fallback_source.py # Simulador / Fallback USB webcam
│       ├── engines.py         # YOLO, HSV e Estimador
│       ├── face_engine.py     # Reconhecimento facial facenet
│       └── ros2_node.py       # Nó standalone do ROS 2 Humble
```
