# Guia Completo: Treinamento de Modelo com Dataset Local (YOLOv8 + Makesense.ai)

Este guia orienta você na preparação de um conjunto de dados (dataset) local no seu próprio computador, na rotulagem rápida usando a ferramenta online gratuita **Makesense.ai** e na execução do treinamento do YOLOv8 sem depender de integrações em nuvem.

---

## 📋 Pré-requisitos

Certifique-se de que o seu ambiente virtual (`.venv`) está ativo e com as dependências necessárias instaladas:

```bash
# Ativar o ambiente virtual no Linux
source .venv/bin/activate

# Instalar biblioteca de visão do YOLO
pip install ultralytics
```

---

## 🚀 Passo a Passo

### Passo 1: Captura de Imagens e Rotulagem Local

1. **Tirar Fotos**: Tire de **50 a 200 fotos** dos objetos reais que deseja que o robô detecte (ex: chaves de fenda, canecas, peças de robótica). Varie o fundo, a iluminação, a distância e o ângulo para tornar o modelo robusto.
2. **Rotulagem com Makesense.ai**:
   - Acesse o site gratuito **[Makesense.ai](https://www.makesense.ai/)** (não exige login ou criação de conta).
   - Arraste e solte todas as fotos que você tirou na tela inicial e clique em **"Object Detection"**.
   - Crie uma lista com os nomes das classes que você deseja treinar (ex: `0: copo`, `1: chave_de_fenda`).
   - Use o cursor do mouse para desenhar caixas delimitadoras (*bounding boxes*) ao redor de cada objeto em cada foto, selecionando a etiqueta correta para cada um.
3. **Exportar Marcações**:
   - Clique em **Actions** -> **Export Annotations**.
   - Selecione a opção **"Single .zip package containing files in YOLO format"** e faça o download.
   - Extraia o arquivo `.zip` baixado. Ele conterá um arquivo `.txt` para cada uma das fotos que você rotulou.

---

### Passo 2: Organização das Pastas do Dataset

Você precisa dividir suas fotos e marcações `.txt` nas pastas internas do projeto. A recomendação padrão é separar **80% para Treino** e **20% para Validação**.

Mova seus arquivos para que fiquem exatamente nesta estrutura:

```text
datasets/custom_dataset/
├── images/
│   ├── train/               # Coloque ~80% das fotos (.jpg/.png) aqui
│   └── val/                 # Coloque ~20% das fotos (.jpg/.png) aqui
└── labels/
    ├── train/               # Coloque os arquivos .txt das fotos de treino correspondentes aqui
    └── val/                 # Coloque os arquivos .txt das fotos de validação correspondentes aqui
```

> [!IMPORTANT]
> O arquivo de imagem (ex: `foto1.jpg`) e seu arquivo de marcação (ex: `foto1.txt`) devem possuir **exatamente o mesmo nome** e estar nas respectivas pastas `images` e `labels`.

---

### Passo 3: Configuração do Arquivo do Dataset (`custom_dataset.yaml`)

O arquivo **`datasets/custom_dataset.yaml`** diz ao YOLO onde as fotos estão localizadas e quais são os nomes das classes. Abra o arquivo no editor e configure-o da seguinte forma:

> **Importante:** não use a chave `path:` com um caminho absoluto da sua máquina —
> isso quebra o treino para todos os outros membros da equipe. Omitindo `path:`,
> o Ultralytics usa o diretório do próprio `.yaml` como raiz do dataset, e os
> caminhos abaixo passam a funcionar em qualquer clone.
> (Um `path:` *relativo* também não resolve: o Ultralytics o interpreta a partir
> do `DATASETS_DIR` global, tipicamente `~/datasets`.)

```yaml
# Sem 'path:' — a raiz do dataset é a pasta deste .yaml (datasets/)
# Subpastas de imagens, relativas a datasets/
train: custom_dataset/images/train
val: custom_dataset/images/val

# Mapeamento numérico das classes
# O índice (0, 1...) deve seguir exatamente a mesma ordem criada no Makesense.ai
names:
  0: copo
  1: chave_de_fenda
```

---

### Passo 4: Executar o Treinamento

1. Abra o terminal no diretório raiz do projeto e certifique-se de que o ambiente virtual está ativo.
2. Execute o assistente de treinamento centralizado:
   ```bash
   python3 start_train.py
   ```
3. No menu principal, selecione a **Opção `[1]` (Treinamento Local)**.
4. O console pedirá os parâmetros de treino (pressione **Enter** em cada uma para aceitar os padrões otimizados):
   - **Épocas**: Padrão `50` (ideal para treino inicial).
   - **Tamanho da imagem**: Padrão `640` pixels.
   - **Batch size**: Padrão `-1` (detecta a memória da placa de vídeo RTX 4060 automaticamente).

O script rodará o treino local, aproveitará a aceleração da GPU NVIDIA (ou CPU, se não houver)
e copiará os pesos finais para **`models/best.pt`**, **preservando antes** a versão anterior em
`models/backups/best_<data>.pt`. Se o treino sair pior que o modelo atual, é só restaurar o backup.

---

### Passo 5: Testar o Modelo no Dashboard

1. Inicie a interface gráfica e o servidor:
   ```bash
   python3 start_test.py
   ```
2. Acesse o dashboard no seu navegador (`http://localhost:8000`).
3. No painel de controle (canto superior direito), mude o seletor de pesos para **"Modelo Personalizado (best.pt)"**.
4. O robô começará a rastrear os objetos rotulados localmente!
