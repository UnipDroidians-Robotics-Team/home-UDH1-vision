# Manual Prático de Instalação, Execução e Operação - Droidians Vision Stack

Este manual descreve o passo a passo para configurar o ambiente virtual, instalar as dependências, executar o módulo de visão computacional (tanto de forma standalone quanto integrada ao robô) e operar a interface do dashboard do robô de serviço **UNIP Droidians**.

---

## 1. Requisitos de Sistema

* **SO**: Linux (Ubuntu 22.04 LTS nativo - Homologado e Recomendado; compatível com outras distribuições Linux como Zorin OS 18.1).
* **Python**: Versão 3.10 ou 3.11 (versão estável e recomendada: 3.11).
* **Hardware**: Câmera Intel RealSense D457 conectada em porta **USB 3.0** nativa (ou webcam convencional para simulação).
* **Aceleração (Opcional)**: Placa de vídeo dedicada Nvidia com drivers CUDA instalados (para execução de alto desempenho do YOLOv8 e do Reconhecimento Facial).

---

## 2. Configuração do Ambiente e Instalação

Abra um terminal Bash na pasta raiz do projeto de Visão Computacional e execute:

### Passo 1: Criar o Ambiente Virtual (.venv)

```bash
python3 -m venv .venv
```

### Passo 2: Ativar o Ambiente Virtual

```bash
source .venv/bin/activate
```

### Passo 3: Atualizar o Pip e Instalar as Dependências

```bash
python3 -m pip install --upgrade pip
pip install -r requirements.txt
```

### Passo 4: Configurar as Variáveis de Ambiente (.env)

Copie o arquivo de exemplo `.env.example` para `.env` e configure suas credenciais do Roboflow:

```bash
cp .env.example .env
```

Abra o arquivo `.env` e insira sua **Private API Key** do Roboflow (obtida em suas configurações de conta do Roboflow):

```env
ROBOFLOW_API_KEY=sua_chave_privada_aqui
ROBOFLOW_WORKSPACE=maycons-workspace-tccno
ROBOFLOW_WORKFLOW=find-trakinas
```

---

## 3. Verificação do Ambiente

Após a instalação, execute o validador automático para conferir se todos os módulos estão carregando corretamente e se o hardware de câmera ou fallback foi configurado:

```bash
python scripts/test_env.py
```

Se tudo estiver correto, o script retornará `Resultado: AMBIENTE INTEGRADO COM SUCESSO!`.

---

## 4. Executando a Aplicação Standalone (Com Dashboard Web)

Para rodar a interface de telemetria local e a percepção de visão no seu computador:

1. Certifique-se de que o ambiente virtual está ativo (`(.venv)` aparecendo no início da linha do terminal).
2. Inicialize o servidor e a interface gráfica usando o script unificado:

   ```bash
   python start_test.py
   ```

3. O navegador será aberto automaticamente na página do painel. Caso não abra, acesse no navegador:

   👉 **`http://127.0.0.1:8000`**

---

## 5. Execução Integrada com o Módulo de Navegação (Robô Real)

Para rodar a pilha completa do robô (Visão Computacional + Navegação Autônoma), siga as instruções de execução integrada abaixo:

### Passo A: Estrutura do Workspace no Linux (Ubuntu 22.04 ou Zorin OS 18.1)

Coloque ambos os projetos na pasta `src/` do seu workspace do ROS 2 Humble no Ubuntu:

```text
~/athome_ws/src/
├── Navigation_Unip_Droidians/
└── Computer_Vision_Unip_Droidians/
```

Compile o workspace a partir do diretório raiz:

```bash
cd ~/athome_ws
colcon build --symlink-install
source install/setup.bash
```

### Passo B: Permissões de Dispositivos e Periféricos no Linux Nativo

* **Arduino, LIDAR e Sensores:** Ao plugar os cabos serial do robô, conceda as devidas permissões às portas de comunicação serial `/dev/ttyUSB*` ou `/dev/ttyACM*`:
  
  ```bash
  sudo chmod 666 /dev/ttyUSB*
  sudo chmod 666 /dev/ttyACM*
  ```

* **Câmera RealSense:** Conecte o cabo da câmera RealSense diretamente a uma porta **USB 3.0** nativa do robô. O SDK `pyrealsense2` a identificará de forma transparente.

### Passo C: Inicialização dos Nós e Dashboard no Linux

1. **Nó de Movimentação e Sensores (Navegação):** Inicialize os drivers e controladores do robô.
2. **Nó de Visão Computacional (Visão):** Em um terminal com suporte ao ROS 2 Humble, execute:

   ```bash
   cd ~/athome_ws
   source /opt/ros/humble/setup.bash
   source install/setup.bash
   ros2 run computer_vision_unip_droidians vision_node
   ```

3. **Dashboard Web:** Para monitorar o feed e radar localmente com interface visual:

   ```bash
   python3 start_test.py
   ```

   Abra o navegador em `http://localhost:8000`.

### Passo D: Comunicação via Tópicos ROS 2

* O módulo de visão publica no tópico `/droidians/vision/detections` mensagens do tipo `std_msgs/msg/String` com as detecções estruturadas em formato JSON (contendo coordenadas cartesianas 3D `x_spatial`, `y_spatial`, `z_spatial` relativas à câmera).
* O módulo de navegação pode ler esse tópico para desvios de obstáculo dinâmico em tempo de execução.

---

## 6. Operação do Dashboard

O painel foi projetado com uma estética cyberpunk/dark premium utilizando princípios de glassmorphism para facilitar a monitoração em tempo real.

```text
+---------------------------------------------------------------------------------+
|                               UD-H1 Vision Stack                                |
|-------------------------------------------------------+-------------------------|
|                                                       | [ Painel de Controle ]  |
|   [ Feed Colorido RGB + IA ]   [ Mapa de Calor Depth ]| Fonte: Auto-Detectar    |
|   - Bounding Boxes YOLOv8      - Sensor Infravermelho | Detecção YOLOv8: [x]    |
|   - Bounding Boxes Facenet     - Alinhado com a Imagem| Reconhecimento Fac: [ ] |
|                                                       | Confiança IA: [ 45% ]   |
|                                                       |-------------------------|
|                                                       | [ Radar Espacial 3D ]   |
|                                                       | - Coordenadas X e Z     |
|                                                       | - Limite de 5 metros    |
|                                                       | - Histórico de Rastros  |
|                                                       |-------------------------|
|                                                       | [ Telemetria ao Vivo ]  |
|                                                       | - Tabela de Alvos       |
+---------------------------------------------------------------------------------+
```

### Instruções de Operação Passo a Passo

#### Como usar o modelo do Roboflow (Nuvem)

1. **Ativação**:
   * No **Painel de Controle** (canto superior direito do Dashboard), localize o seletor **Fonte/Pesos do YOLOv8**.
   * Escolha a opção **"Roboflow API (Nuvem - find-trakinas)"**.
   * O pipeline de visão fará o chaveamento dinâmico (hot-swap) e passará a enviar os frames para processamento na nuvem da Roboflow através do workflow `find-trakinas`.
2. **Requisitos**:
   * Uma conexão ativa com a internet.
   * O arquivo `.env` configurado corretamente com sua **Private API Key** do Roboflow para evitar erros de autenticação (401 Unauthorized).

#### Como usar o Reconhecimento Facial

1. **Cadastramento de Rostos**:
   * Acesse a pasta [`src/static/known_faces/`](file:///c:/Users/mayco/Documents/GitHub/Computer_Vision_Unip_Droidians/src/static/known_faces/).
   * Salve fotos frontais nítidas das pessoas que deseja cadastrar.
   * Nomeie o arquivo com o nome da pessoa (ex: `maycon.jpg` ou `joao.jpg`). O nome do arquivo será usado como o rótulo exibido na tela.

2. **Ativação**:
   * No **Painel de Controle** (canto superior direito do Dashboard), marque a caixa **Reconhecimento Facial**.
   * Posicione a pessoa à frente da câmera RealSense D457. A face será circulada em ciano com o respectivo nome.

#### Como Interpretar o Radar Espacial

* O **Radar Espacial 3D (Top-Down)** posiciona geometricamente as detecções na horizontal e profundidade no display ampliado de **680x370px**.
* A **bolinha roxa central inferior** representa o robô (sua câmera RealSense D457 ou o centro focal).
* Os semicírculos azuis concêntricos representam limites de **0.5 metros a 2 metros** no display tático de varredura de curta distância.
* Alvos em movimento deixam uma **cauda de rastros coloridos (fade)** que mostram a direção de movimentação do objeto no ambiente, essencial para navegação segura.

#### Como Funciona a Telemetria ao Vivo

* A tabela exibe as detecções ativas contendo classe, confiança (YOLO), distância em metros e cor dominante.
* O sistema conta com **re-mapeamento de IDs locais** (ex: `Person #1`, `Cup #1`) gerados de forma sequencial para facilitar a leitura visual, em vez dos IDs numéricos globais e crescentes do ByteTrack.
* O card de telemetria é protegido por scroll interno e limitado a **20 linhas simultâneas** com indicação visual caso existam mais alvos no ambiente, garantindo que o layout permaneça centralizado com o radar e o painel de controles (sidebar de **420px**).


---

## 7. Guia de Resolução de Problemas Práticos (FAQ)

### O painel mostra "Buscando Câmera..." ou está sem feed de vídeo?

* **Causa**: O servidor não conseguiu inicializar a câmera Intel RealSense D457 física e o modo automático de simulação/webcam falhou.
* **Solução**:
  1. Vá ao Painel de Controle e altere a **Fonte de Entrada** para *"Webcam Padrão (USB)"* ou *"Vídeo de Simulação"*.
  2. Verifique se o cabo USB da D457 está firmemente conectado em uma porta **USB 3.0** (azul) do computador.

### O radar está mostrando posições de objetos distantes de forma incorreta?

* **Causa**: A câmera física está desconectada e você está no Modo Simulação (onde a distância é calculada de forma aproximada pela escala da caixa delimitadora do YOLO).
* **Solução**: Conecte a câmera RealSense D457 física para habilitar a telemetria baseada no mapa de calor tridimensional infravermelho de alta precisão.
