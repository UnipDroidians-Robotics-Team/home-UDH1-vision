# Manual Técnico de Arquitetura - Droidians Vision Stack

Este documento detalha os aspectos de arquitetura, algoritmos, fluxos de dados e princípios de design que estruturam o Módulo de Visão Computacional Standalone da equipe **UNIP Droidians**.

---

## 1. Princípios de Design e Arquitetura (SOLID)

O software segue estritamente a separação de preocupações definida em [`GEMINI.md`](file:///c:/Users/mayco/Documents/GitHub/Computer_Vision_Unip_Droidians/.agents/GEMINI.md). Nenhuma biblioteca específica de processamento gráfico ou hardware (OpenCV, PyTorch ou pyrealsense2) é acoplada diretamente à lógica do servidor web (`src/main.py`).

### Interfaces Abstratas ([`interfaces.py`](file:///c:/Users/mayco/Documents/GitHub/Computer_Vision_Unip_Droidians/src/vision/interfaces.py))

- **`FrameSource`**: Contrato para aquisição de imagens. Abstrai a diferença de inicialização e captura entre uma câmera RealSense de alta performance e um fallback simulado.
- **`PerceptionEngine`**: Contrato para algoritmos de processamento inteligente. Define os métodos `process()` e `draw_overlay()`, permitindo alternar de forma transparente entre o YOLOv8 e o detector facial.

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
        Core --> |Recorte Facial| Face[FaceRecognitionEngine]
        YOLO --> |HSV ROI| Color[ColorAnalyzer]
        YOLO --> |Pixel central| Dist[DistanceEstimator]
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

### Motor RealSense ([`realsense_source.py`](file:///c:/Users/mayco/Documents/GitHub/Computer_Vision_Unip_Droidians/src/vision/realsense_source.py))

- **Alinhamento Espacial**: Utiliza a classe `rs.align` para projetar a malha de profundidade ($Z16$) exatamente em cima das coordenadas de pixels da imagem colorida ($RGB8$), corrigindo o paralaxe físico das lentes separadas da D457.
- **Intrínsecos Dinâmicos**: A de-projeção é calibrada em tempo de execução consultando os dados focais oficiais do firmware da câmera física ligada:

  ```python
  color_stream = profile.get_stream(rs.stream.color).as_video_stream_profile()
  intrinsics = color_stream.get_intrinsics()
  ```

### Análise Cromática HSV (`ColorAnalyzer` em [`engines.py`](file:///c:/Users/mayco/Documents/GitHub/Computer_Vision_Unip_Droidians/src/vision/engines.py))

- Para classificar a cor dominante do objeto contido em uma bounding box, extrai-se uma sub-região (ROI) encolhida em **25% nas bordas**. Isso elimina os pixels do cenário de fundo e foca no miolo central do objeto.
- A ROI é convertida de BGR para o espaço de cores **HSV** (Hue, Saturation, Value) e classificada baseando-se em limites de matiz típicos (0-180).

### Rastreamento de Alvos 3D (De-projeção Pinhole)

- As coordenadas cartesianas reais $(X_{spatial}, Y_{spatial}, Z_{spatial})$ em metros são obtidas projetando o pixel central $(cx, cy)$ usando as distâncias focais ($fx, fy$) obtidas na calibração:
  - $Z = \text{distância física em metros}$
  - $X = (cx - center_x) \times Z / fx$
  - $Y = (center_y - cy) \times Z / fy$
- O azimute de varredura lateral (Bearing) calcula a orientação angular em graus:
  - $Bearing = \text{arctan2}(X, Z) \times \frac{180}{\pi}$

### Reconhecimento Facial Local ([`face_engine.py`](file:///c:/Users/mayco/Documents/GitHub/Computer_Vision_Unip_Droidians/src/vision/face_engine.py))

- **MTCNN**: Executa o corte e alinhamento geométrico de rostos no frame de vídeo.
- **InceptionResnetV1 (VGGFace2)**: Processa o corte e gera um vetor de características faciais de 512 dimensões (embedding).
- **Proximidade Euclidiana/Cosseno**: As semelhanças entre os embeddings ao vivo e o banco local de cadastros (`static/known_faces/`) são verificadas por distância de cosseno:
  - $\text{distancia} = 1.0 - \frac{A \cdot B}{\|A\| \|B\|}$
  - Threshold adotado: **0.50** (limiar ótimo para mitigar falsos positivos).
