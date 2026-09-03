# Pesos de Redes Neurais (YOLOv8) - Droidians Vision Stack

Esta pasta é o local centralizado para armazenar os arquivos de pesos (.pt) dos seus modelos treinados do YOLOv8. 

## O que fica versionado nesta pasta

| Arquivo | No git? | Por que |
| :--- | :--- | :--- |
| `best.pt` | **Sim** | Treinado pela equipe no dataset proprio. Nao tem download: se perder, so retreinando. |
| `yolov8n.pt`, `yolov8s.pt`, `yolov8m.pt` | Nao | Pesos oficiais e publicos da Ultralytics (78 MB). Sao baixados automaticamente na primeira execucao, direto para esta pasta. |

Nao commite os pesos base de volta — o `.gitignore` ja os bloqueia. Se a pasta parecer
vazia depois de um clone, e o esperado: rode o sistema uma vez e os pesos aparecem.

## Como o Sistema Carrega os Modelos

1. **Priorização Automática**: O motor de visão (`YoloEngine`) procura por arquivos chamados `best.pt` nesta pasta por padrão.
2. **Seleção Dinâmica no Dashboard**: Você pode selecionar entre as redes pré-treinadas oficiais (`yolov8n.pt`, `yolov8s.pt`, `yolov8m.pt`) ou seu **Modelo Personalizado (best.pt)** através do Painel de Controle na interface web.

---

## Comparativo de Modelos YOLOv8

Ao escolher ou treinar um modelo, considere o trade-off entre **Velocidade (FPS)** e **Precisão (mAP)**. Como o sistema está rodando em CPU, a escolha do tamanho é crítica:

| Modelo | Parâmetros | Velocidade (CPU) | Precisão (mAP) | Uso Recomendado |
| :--- | :--- | :--- | :--- | :--- |
| **YOLOv8n (Nano)** | 3.2M | Muito Rápido (~30 FPS) | Média | Dispositivos leves, robôs móveis, CPUs fracas. |
| **YOLOv8s (Small)** | 11.2M | Moderado (~15 FPS) | Boa | **Recomendado para CPU equilibrada** (melhora detecção de pessoas/escritório). |
| **YOLOv8m (Medium)** | 25.9M | Lento (~5 FPS) | Alta | Computadores potentes, validações de alta precisão. |
| **YOLOv8l (Large)** | 43.7M | Muito Lento | Altíssima | Não recomendado para execução em CPU em tempo real. |
| **YOLOv8x (XLarge)** | 68.2M | Extremamente Lento | Máxima | Uso exclusivo com GPU dedicada potente (CUDA). |

---

## Formato de Exportação Recomendado para Futuras Otimizações

Se você deseja rodar modelos maiores em CPU sem perder taxa de quadros (FPS), o YOLOv8 permite exportar os pesos para formatos otimizados para hardware específico.

Você pode exportar o modelo treinado executando no terminal:

```bash
# Exportar para ONNX (formato universal leve)
yolo mode=export model=models/best.pt format=onnx

# Exportar para OpenVINO (otimizado para processadores Intel)
yolo mode=export model=models/best.pt format=openvino
```

Depois de exportado, você pode colocar os arquivos gerados (ex: `best.onnx` ou a pasta `best_openvino_model/`) aqui e carregá-los da mesma forma!
