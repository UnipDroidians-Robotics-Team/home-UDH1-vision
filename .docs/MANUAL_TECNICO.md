# Manual Técnico de Arquitetura - Droidians Vision Stack

Este documento detalha os aspectos de arquitetura, algoritmos, fluxos de dados e princípios de design que estruturam o Módulo de Visão Computacional Standalone da equipe **UNIP Droidians**.

---

## 1. Princípios de Design e Arquitetura (SOLID)

O software segue estritamente a separação de preocupações definida em [`GEMINI.md`](../.agents/GEMINI.md). Nenhuma biblioteca específica de processamento gráfico ou hardware (OpenCV, PyTorch ou pyrealsense2) é acoplada diretamente à lógica do servidor web (`src/main.py`).

### Interfaces Abstratas ([`interfaces.py`](../src/vision/interfaces.py))

- **`FrameSource`**: Contrato para aquisição de imagens. Abstrai a diferença de inicialização e captura entre uma câmera RealSense de alta performance e um fallback simulado.
- **`PerceptionEngine`**: Contrato para algoritmos de processamento inteligente. Define os métodos `process(..., tracking_enabled=...)` e `draw_overlay()`, permitindo alternar de forma transparente entre o YOLOv8 local, o Roboflow em nuvem e o detector facial.

---

## 2. Visão Detalhada dos Componentes

```mermaid
graph TD
    subgraph Hardware / Simulador
        RS[RealSense D457 Stream] --> |pyrealsense2| RS_Src[RealsenseSource]
        WC[Webcam / Video File] --> |OpenCV| FB_Src[FallbackSource]
    end

    subgraph Core de Visão (vision/)
        RS_Src & FB_Src --> |FrameSource API| Core[Video Processing Loop]
        Core --> |Cor e Profundidade| YOLO[YoloEngine]
        Core --> |Imagem Colorida| RF[RoboflowEngine]
        Core --> |Recorte Facial| Face[FaceRecognitionEngine]
        YOLO & RF --> |HSV ROI| Color[ColorAnalyzer]
        YOLO & RF --> |Pixel central| Dist[DistanceEstimator]
    end

    subgraph Backend FastAPI (main.py)
        Core --> |Payload Base64 / JSON| WS[WebSocket Manager]
    end

    subgraph Dashboard Web (static/)
        WS --> |Frame RGB / Depth / Telemetry| JS[app.js]
        JS --> |Render Canvas| Radar[Radar Canvas]
        JS --> |Render HTML| UI[Tabela e FPS display]
    end
```

### Motor RealSense ([`realsense_source.py`](../src/vision/realsense_source.py))

- **Alinhamento Espacial**: Utiliza a classe `rs.align` para projetar a malha de profundidade ($Z16$) exatamente em cima das coordenadas de pixels da imagem colorida ($RGB8$), corrigindo o paralaxe físico das lentes separadas da D457.
- **Intrínsecos Dinâmicos**: A de-projeção é calibrada em tempo de execução consultando os dados focais oficiais do firmware da câmera física ligada:

  ```python
  color_stream = profile.get_stream(rs.stream.color).as_video_stream_profile()
  intrinsics = color_stream.get_intrinsics()
  ```

### Motor Roboflow em Nuvem (`RoboflowEngine` em [`engines.py`](../src/vision/engines.py))

- **Consumo Serverless**: Consome a API REST do Roboflow através do `inference-sdk`. Os frames capturados no OpenCV são enviados de forma thread-safe e otimizada (usando um semáforo de concorrência `threading.Lock`) para a nuvem.
- **Formato Unificado**: Retorna as marcações espaciais 3D (coordenadas cartesianas, distância e cores dominantes) mapeadas para o mesmo esquema estruturado do `YoloEngine`, permitindo o chaveamento dinâmico instantâneo (*hot-swap*) sem quebras de layout.

### Análise Cromática HSV (`ColorAnalyzer` em [`engines.py`](../src/vision/engines.py))

- Para classificar a cor dominante do objeto contido em uma bounding box, extrai-se uma sub-região (ROI) encolhida em **25% nas bordas**. Isso elimina os pixels do cenário de fundo e foca no miolo central do objeto.
- A ROI é convertida de BGR para o espaço de cores **HSV** (Hue, Saturation, Value) e classificada baseando-se em limites de matiz típicos (0-180).

### Rastreamento de Alvos 3D (De-projeção Pinhole)

- As coordenadas cartesianas reais $(X_{spatial}, Y_{spatial}, Z_{spatial})$ em metros são obtidas projetando o pixel central $(cx, cy)$ usando as distâncias focais ($fx, fy$) obtidas na calibração:
  - $Z = \text{distância física em metros}$
  - $X = (cx - center_x) \times Z / fx$
  - $Y = (center_y - cy) \times Z / fy$
- O azimute de varredura lateral (Bearing) calcula a orientação angular em graus:
  - $Bearing = \text{arctan2}(X, Z) \times \frac{180}{\pi}$

### Reconhecimento Facial Local ([`face_engine.py`](../src/vision/face_engine.py))

- **MTCNN**: Executa o corte e alinhamento geométrico de rostos no frame de vídeo.
- **InceptionResnetV1 (VGGFace2)**: Processa o corte e gera um vetor de características faciais de 512 dimensões (embedding).
- **Proximidade Euclidiana/Cosseno**: As semelhanças entre os embeddings ao vivo e o banco local de cadastros (`static/known_faces/`) são verificadas por distância de cosseno:
  - $\text{distancia} = 1.0 - \frac{A \cdot B}{\|A\| \|B\|}$
  - Threshold adotado: **0.50** (limiar ótimo para mitigar falsos positivos).

---

## 3. Otimizações de Frontend & UX (Sprint 5)

### Atualizações por DOM Diffing Manual (`app.js`)
Para evitar que a reconstrução completa do DOM com `innerHTML` dezenas de vezes por segundo cause *layout thrashing* e aumente excessivamente o uso de CPU, implementou-se uma lógica reativa baseada em diffing de nós usando o atributo `data-key` (composto por `class_name` + `local_id`):
1. **Identificação**: Cada detecção recebe uma chave única estável.
2. **Atualização cirúrgica**: O script localiza a linha pelo seletor `tr[data-key="${key}"]`. Se existir, atualiza apenas os nós de texto das colunas modificadas (ex: distância ou cor).
3. **Remoção e Inserção**: Linhas que deixaram de ser reportadas nos pacotes WebSocket são removidas e novas linhas são inseridas preservando a ordenação.

### Tradução de IDs de Rastreamento (Track IDs Locais)
Os rastreadores do YOLO (ByteTrack/BoT-SORT) geram identificadores acumulativos globais (`track_id` cresce indefinidamente). Para melhorar a clareza operacional:
* O frontend mantém um dicionário local associando cada classe a um contador sequencial.
* Quando uma classe é detectada pela primeira vez no frame, ela recebe o identificador `#1`.
* Se uma nova instância da classe surge, ela assume `#2`, e assim sucessivamente.
* Se um objeto desaparece por mais de 60 frames da tela, seu número é reciclado no contador daquela classe.

### Captura de Tela Multi-plataforma (Monitor Principal)
No Linux, `PIL.ImageGrab.grab()` falha ou une incorretamente os monitores em ambientes de display duplo. Para contornar esta limitação:
* O backend utiliza a biblioteca nativa C++ encapsulada no Python `mss` (`python-mss`).
* O backend lê apenas o monitor de índice `1` (monitor primário), garantindo a captura do simulador ou jogo com menor overhead e eliminando imagens espelhadas ou esticadas.

