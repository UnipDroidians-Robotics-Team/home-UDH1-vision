# Datasets Personalizados para YOLOv8 (Droidians Vision Stack)

Esta pasta serve como o diretório centralizado para organizar suas imagens e anotações personalizadas para o treinamento de novos modelos (como detecção de ferramentas e materiais de escritório).

## Estrutura de Pastas Recomendada

O YOLOv8 exige que as imagens e as marcações correspondentes (labels) fiquem em subpastas separadas, mas com nomes de arquivos correspondentes (ex: `foto1.jpg` e `foto1.txt`). 

A estrutura recomendada criada para este projeto é:

```text
datasets/
├── data.yaml                # Arquivo de configuração do dataset (classes e caminhos)
├── train/
│   ├── images/              # Imagens utilizadas para treinar a rede neural
│   └── labels/              # Arquivos de marcação (.txt) das imagens de treino
└── val/
    ├── images/              # Imagens utilizadas para validação durante o treino
    └── labels/              # Arquivos de marcação (.txt) das imagens de validação
```

---

## Como Criar Seu Dataset Usando o [Makesense.ai](https://www.makesense.ai/)

1. **Tirar Fotos**: Tire de 50 a 200 fotos dos objetos que deseja detectar (ex: chaves de fenda, copos) sob diferentes ângulos e iluminações.
2. **Rotular Imagens**:
   - Acesse o [Makesense.ai](https://www.makesense.ai/).
   - Carregue suas imagens.
   - Adicione os nomes das classes (ex: `chave_de_fenda`, `copo`).
   - Use o cursor para criar caixas delimitadoras ao redor de cada objeto.
3. **Exportar Marcações**:
   - Vá em *Actions* -> *Export Annotations*.
   - Escolha o formato **Single .zip package containing files in YOLO format**.
4. **Distribuir os Arquivos**:
   - Separe as fotos (ex: 80% das fotos vão para `train/images` e 20% para `val/images`).
   - Extraia os arquivos `.txt` gerados pelo Makesense e coloque-os nas pastas correspondentes (`train/labels` e `val/labels`).
5. **Configurar o `data.yaml`**:
   Crie um arquivo chamado `data.yaml` na raiz da pasta `datasets/` com o seguinte conteúdo:
   ```yaml
   path: ../datasets  # caminho relativo a partir do script de treino
   train: train/images
   val: val/images

   names:
     0: chave_de_fenda
     1: copo
   ```
6. **Iniciar o Treinamento**:
   Rode o script [train_custom.py](file:///c:/Users/mayco/Documents/GitHub/Computer_Vision_Unip_Droidians/scripts/train_custom.py) ou execute a linha de comando do YOLO apontando para seu `data.yaml`:
   ```powershell
   yolo task=detect mode=train model=yolov8n.pt data=datasets/data.yaml epochs=100 imgsz=640
   ```
