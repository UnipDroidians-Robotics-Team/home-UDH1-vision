# Guia de Configuração e Execução no Zorin OS (Linux Nativo)

Este guia prático fornece o passo a passo completo para configurar e executar o pipeline de visão computacional da equipe **UNIP Droidians** rodando nativamente no **Zorin OS (Dual Boot)**, aproveitando todo o desempenho da sua GPU NVIDIA GeForce RTX 4060 dedicada para inferência YOLOv8 ultrarrápida.

---

## 📋 Pré-requisitos do Sistema

Antes de iniciar, abra o terminal do Zorin OS e instale os pacotes básicos de desenvolvimento do Python e suporte a ambientes virtuais executando o comando:

```bash
sudo apt update
sudo apt install -y python3-pip python3-venv python3-dev build-essential
```

---

## 📂 Passo 1: Acessar a Pasta do Projeto

Você possui duas opções no seu setup de Dual Boot:

### Opção A: Clonar o Repositório Novamente (Recomendado)
Para evitar problemas de permissões de arquivo NTFS do Windows, clone o projeto diretamente na sua pasta Home do Zorin OS:
```bash
cd ~
git clone https://github.com/MayconDIS/Computer_Vision_Unip_Droidians.git
cd Computer_Vision_Unip_Droidians
```

### Opção B: Acessar a Partição do Windows (Mount)
Caso prefira usar a mesma pasta física do Windows, monte a partição NTFS do Windows pelo gerenciador de arquivos do Zorin OS, abra o terminal e navegue até o ponto de montagem (geralmente sob `/media/` ou `/mnt/`):
```bash
cd /media/usuario/Nome_do_Disco/Users/mayco/Documents/GitHub/Computer_Vision_Unip_Droidians
```

---

## 🐍 Passo 2: Criar e Ativar o Ambiente Virtual (.venv)

Para manter o Zorin OS limpo, criaremos um ambiente virtual exclusivo para o Linux nativo:

1. Crie o ambiente virtual:
   ```bash
   python3 -m venv .venv_zorin
   ```
2. Ative o ambiente:
   ```bash
   source .venv_zorin/bin/activate
   ```
   *(Você verá o indicador `(.venv_zorin)` aparecer no início do prompt do terminal).*

---

## ⚡ Passo 3: Instalar as Dependências (Com suporte a GPU NVIDIA CUDA)

Como o seu notebook possui uma placa **NVIDIA GeForce RTX 4060**, instalaremos o PyTorch com suporte a aceleração por hardware (CUDA) para que a inferência do YOLOv8 rode a mais de 30 FPS.

1. Atualize o gerenciador de pacotes pip:
   ```bash
   pip install --upgrade pip
   ```
2. Instale as bibliotecas principais do arquivo [requirements.txt](file:///c:/Users/mayco/Documents/GitHub/Computer_Vision_Unip_Droidians/requirements.txt):
   ```bash
   pip install -r requirements.txt
   ```
3. Instale a versão do PyTorch com suporte a CUDA 12.1:
   ```bash
   pip install torch==2.2.2 torchvision==0.17.2 --index-url https://download.pytorch.org/whl/cu121 --force-reinstall
   ```

---

## 📷 Passo 4: Adicionar Permissão para a Câmera Integrada

No Linux nativo, o acesso a dispositivos de imagem em `/dev/video*` é restrito por padrão. Para garantir que o Python acesse a webcam integrada sem precisar de privilégios de administrador (`sudo`), adicione seu usuário ao grupo de vídeo:

```bash
sudo usermod -aG video,dialout $USER
```

> [!IMPORTANT]
> Após executar este comando, **reinicie o Zorin OS** (ou faça logoff e login novamente) para que a sua nova associação de grupo seja ativada pelo sistema operacional.

---

## 🚀 Passo 5: Executar o Dashboard

Com o ambiente ativado e configurado, basta executar o orquestrador do projeto [start_test.py](file:///c:/Users/mayco/Documents/GitHub/Computer_Vision_Unip_Droidians/start_test.py):

```bash
python3 start_test.py
```

### O que acontecerá:
1. O script validará o ambiente e confirmará que a GPU RTX 4060 está ativa.
2. O servidor FastAPI e o loop de visão em [main.py](file:///c:/Users/mayco/Documents/GitHub/Computer_Vision_Unip_Droidians/src/main.py) serão inicializados.
3. O Zorin OS **abrirá o seu navegador padrão automaticamente** direcionando para a URL do Dashboard: `http://127.0.0.1:8000`.
4. A câmera integrada do notebook ligará imediatamente, fornecendo o feed real de vídeo com detecção YOLOv8 em tempo real nativo!

---

## 🛠️ Aplicativos Recomendados no Zorin OS

Para facilitar o setup, você pode instalar todos os aplicativos sugeridos diretamente pelo terminal do Zorin OS copiando e colando os comandos abaixo:

### 1. VS Code (Visual Studio Code)
O editor principal para programar e utilizar o **Antigravity IDE**.
* **Instalação via Terminal (Recomendado):**
  ```bash
  wget -O /tmp/vscode.deb "https://code.visualstudio.com/sha/download?build=stable&os=linux-deb-x64"
  sudo apt install -y /tmp/vscode.deb
  ```
* **Extensões sugeridas:** *Python*, *Pylance* e o **Antigravity IDE** logado na sua conta.

### 2. Driver Proprietário da NVIDIA (Essencial para CUDA/GPU)
Necessário para habilitar o uso da placa **NVIDIA GeForce RTX 4060** dedicada.
* **Instalação via Terminal:**
  ```bash
  # Detecta e instala automaticamente o driver proprietário recomendado para a sua GPU
  sudo ubuntu-drivers install
  ```
  *(Após a instalação, **reinicie o notebook** para ativar os drivers).*
* **Verificação no terminal:**
  ```bash
  nvidia-smi
  ```

### 3. Google Chrome (Navegador Chromium)
Recomendado para visualização suave do Dashboard devido ao excelente desempenho de rede para WebSockets.
* **Instalação via Terminal:**
  ```bash
  wget -O /tmp/google-chrome.deb "https://dl.google.com/linux/direct/google-chrome-stable_current_amd64.deb"
  sudo apt install -y /tmp/google-chrome.deb
  ```

### 4. Git (Controle de Versão)
Necessário para clonar e atualizar o código-fonte do repositório.
* **Instalação via Terminal:**
  ```bash
  sudo apt update
  sudo apt install -y git
  ```


