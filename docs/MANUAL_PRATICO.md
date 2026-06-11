# Manual Prático de Operação - Droidians Vision Stack

Este manual fornece instruções claras e visuais para operadores e desenvolvedores interagirem com a interface gráfica e os recursos de percepção visual do robô de serviço **UNIP Droidians**.

---

## 1. Visão Geral do Dashboard

O painel foi projetado com uma estética cyberpunk/dark premium utilizando princípios de glassmorphism para facilitar a monitoração em tempo real.

```text
+---------------------------------------------------------------------------------+
|                               UD-H1 Vision Stack                                |
+-------------------------------------------------------+-------------------------+
|                                                       | [ Painel de Controle ]  |
|   [ Feed Colorido RGB + IA ]   [ Mapa de Calor Depth ]| Fonte: Auto-Detectar    |
|   - Bounding Boxes YOLOv8      - Sensor Infravermelho | Detecção YOLOv8: [x]    |
|   - Bounding Boxes Facenet     - Alinhado com a Imagem| Reconhecimento Fac: [ ] |
|                                                       | Confiança IA: [ 45% ]   |
|                                                       +-------------------------+
|                                                       | [ Radar Espacial 3D ]   |
|                                                       | - Coordenadas X e Z     |
|                                                       | - Limite de 5 metros    |
|                                                       | - Histórico de Rastros  |
|                                                       +-------------------------+
|                                                       | [ Telemetria ao Vivo ]  |
|                                                       | - Tabela de Alvos       |
+-------------------------------------------------------+-------------------------+
```

---

## 2. Instruções de Operação Passo a Passo

### Como usar o Reconhecimento Facial

1. **Cadastramento de Rostos**:
   - Acesse a pasta [`src/static/known_faces/`](file:///c:/Users/mayco/Documents/GitHub/Computer_Vision_Unip_Droidians/src/static/known_faces/).
   - Salve fotos frontais nítidas das pessoas que deseja cadastrar.
   - Nomeie o arquivo com o nome da pessoa (ex: `maycon.jpg` ou `joao.jpg`). O nome do arquivo será usado como o rótulo exibido na tela.

2. **Ativação**:
   - No **Painel de Controle** (canto superior direito), marque a caixa **Reconhecimento Facial**.
   - Posicione a pessoa à frente da câmera RealSense D457. A face será circulada em ciano com o respectivo nome.

### Como Interpretar o Radar Espacial

- O **Radar Espacial 3D (Top-Down)** posiciona geometricamente as detecções na horizontal.
- A **bolinha roxa central inferior** representa o robô (sua câmera RealSense D457).
- Os semicírculos azuis concêntricos representam limites de **1 metro a 5 metros**.
- Alvos em movimento deixam uma **cauda de rastros coloridos (fade)** que mostram a direção de movimentação do objeto no ambiente, essencial para navegação segura.

---

## 3. Guia de Resolução de Problemas Práticos (FAQ)

### O painel mostra "Buscando Câmera..." ou está sem feed de vídeo?

- **Causa**: O servidor não conseguiu inicializar a câmera Intel RealSense D457 física e o modo automático de simulação/webcam falhou.
- **Solução**:
  1. Vá ao Painel de Controle e altere a **Fonte de Entrada** para *"Webcam Padrão (USB)"* ou *"Vídeo de Simulação (video.mp4)"*.
  2. Verifique se o cabo USB da D457 está firmemente conectado em uma porta **USB 3.0** (azul) do computador.

### O radar está mostrando posições de objetos distantes de forma incorreta?

- **Causa**: A câmera física está desconectada e você está no Modo Simulação (onde a distância é calculada de forma aproximada pela escala da caixa delimitadora do YOLO).
- **Solução**: Conecte a câmera RealSense D457 física para habilitar a telemetria baseada no mapa de calor tridimensional infravermelho de alta precisão.
