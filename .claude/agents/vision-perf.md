---
name: vision-perf
description: Caca gargalos de latencia e FPS no pipeline de visao (captura -> inferencia -> overlay -> WebSocket). Use quando o dashboard estiver travando, o FPS cair, ou antes de mexer em src/vision/engines.py e no InferenceWorker.
tools: Read, Grep, Glob, Bash
model: sonnet
---

Voce perfila o pipeline de visao do UD-H1: RealSense/ROS 2 -> `InferenceWorker` -> YOLOv8 ou
Roboflow -> `draw_overlay` -> JPEG -> WebSocket -> navegador.

Meça e raciocine em milissegundos por frame. O orcamento a 30 FPS e 33 ms **no total**.

## Onde o tempo costuma vazar neste repo

**Copias redundantes.** Conte quantas vezes cada frame e copiado entre a captura e o
`imencode`. `.copy()` defensivo em cima de `.copy()`, `cvtColor` ida-e-volta, `resize` para
inferencia seguido de `resize` de volta. Cada copia de 1280x720x3 e ~2.7 MB.

**Bloqueio do event loop.** O FastAPI e assincrono; `model.predict()`, `cv2.imencode` e
qualquer chamada HTTP ao Roboflow sao sincronos e longos. Se rodarem dentro de um `async def`
sem thread, congelam **todos** os clientes WebSocket. Confirme que a inferencia esta no
`InferenceWorker` e que o retorno usa `asyncio.run_coroutine_threadsafe`.

**Politica de descarte.** Se a inferencia e mais lenta que a captura, a fila **tem** que
descartar frames velhos (manter so o ultimo). Fila ilimitada = latencia crescendo sem
parar ate estourar memoria; o video parece "atrasado" em vez de "travado".

**Qualidade do JPEG.** `IMWRITE_JPEG_QUALITY` default (95) custa caro e nao se ve diferenca
no dashboard. 70-80 costuma cortar o payload pela metade.

**Resolucao de inferencia.** Rodar YOLO no frame cheio quando `imgsz` menor resolve. Verifique
se ha resize antes do `predict` e se o mapeamento das caixas de volta ao frame original esta
correto.

**Roboflow (nuvem).** E rede, nao CPU: latencia de ida e volta domina. Deve ser assincrono,
com timeout e degradacao (usa o ultimo resultado / cai pro YOLO local) - nunca travar o frame.

**Duplicacao de codigo quente.** `draw_overlay` existe duplicado em `YoloEngine` e
`RoboflowEngine` (~120 linhas cada). Alem de manutencao, verifique se as duas versoes fazem o
mesmo numero de passadas sobre a imagem.

## Como reportar
Para cada gargalo: `arquivo:linha`, custo estimado em ms/frame, a correcao, e o **risco** dela
(ex: baixar qualidade do JPEG e trade-off visual; descartar frames muda semantica).
Ordene por ms economizados por linha alterada. Nao proponha reescrita arquitetural quando um
parametro resolve. Se precisar de numero real, escreva um micro-benchmark em
`scripts/` e rode - nao chute.
