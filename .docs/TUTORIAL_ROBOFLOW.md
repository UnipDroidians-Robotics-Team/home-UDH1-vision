# Tutorial: Treinamento de Modelo Customizado com Roboflow + YOLOv8

Este tutorial guia você passo a passo na criação de um dataset no Roboflow, na rotulagem de imagens e no treinamento de um modelo de visão computacional personalizado (YOLOv8) para o robô **UD-H1**.

---

## Passo 1: Preparação do Dataset no Roboflow

1. **Criar Conta**: Acesse [Roboflow](https://roboflow.com/) e crie uma conta gratuita.
2. **Criar Novo Projeto**:
   - Clique em **"Create New Project"**.
   - Escolha o tipo de projeto: **"Object Detection"** (Detecção de Objetos).
   - Dê um nome ao projeto (ex: `droidians-detect-box`) e selecione o tipo de objeto que pretende detectar.
3. **Upload das Imagens**:
   - Arraste e solte fotos dos objetos reais (em diferentes iluminações e ângulos) para a área de upload.
   - Clique em **"Finish Uploading"** e atribua as imagens ao seu time ou a você para rotular.

---

## Passo 2: Rotulagem das Imagens (Labeling)

1. **Iniciar Anotações**: Vá para a guia **"Annotate"** no painel esquerdo.
2. **Desenhar Caixas (Bounding Boxes)**:
   - Clique em uma imagem.
   - Pressione `F` ou selecione a ferramenta de caixa delimitadora no menu lateral.
   - Desenhe caixas bem ajustadas ao redor do objeto que quer que a IA detecte.
   - Escreva ou selecione a classe correspondente (ex: `copo`, `caneca`, `controle-remoto`).
3. **Concluir Lote**: Quando terminar de rotular todas as fotos, adicione-as ao conjunto de dados clicando em **"Add to Dataset"** (sugerimos a divisão padrão de 70% Train, 20% Valid, 10% Test).

---

## Passo 3: Geração do Dataset (Dataset Version)

1. **Gerar Versão**: Vá em **"Generate"** no menu esquerdo.
2. **Pré-processamento (Opcional)**: Você pode redimensionar as imagens para `640x640` (padrão do YOLOv8).
3. **Aumentação de Dados (Augmentation - Opcional)**: Adicione variações (rotação, ruído, brilho) para tornar o modelo mais robusto.
4. **Criar**: Clique em **"Create"** para compilar a primeira versão do seu dataset (Versão 1).

---

## Passo 4: Obter Chaves e Exportar

1. Na página da versão do dataset que você acabou de gerar, clique em **"Export Dataset"** (no canto superior direito).
2. Escolha o formato: **YOLOv8**.
3. Selecione a opção: **"Show download code"** e clique em **"Continue"**.
4. Copie os dados fornecidos na janela. Exemplo de código exibido pelo Roboflow:
   ```python
   from roboflow import Roboflow
   rf = Roboflow(api_key="SUA_PRIVATE_API_KEY")
   project = rf.workspace("SEU_WORKSPACE").project("SEU_PROJETO")
   version = project.version(1)
   dataset = version.download("yolov8")
   ```

Guarde as seguintes variáveis de texto que você extraiu desse código:
* **`api_key`**: Ex: `aBcDeFgHiJkLmNoP`
* **`workspace`**: Ex: `droidians-robotica`
* **`project`**: Ex: `detect-box`
* **`version`**: Ex: `1`

---

## Passo 5: Executar o Treinamento no seu Computador

O script `train_custom.py` automatiza todo o processo de download e treinamento local utilizando a sua placa de vídeo **NVIDIA RTX 4060 (CUDA)**.

1. Abra o terminal na pasta raiz do projeto.
2. Execute o script:
   ```powershell
   python scripts/train_custom.py
   ```
3. O terminal solicitará as credenciais coletadas no Passo 4. Digite cada uma delas e pressione **Enter**:
   - `API Key Privada`
   - `Nome do Workspace`
   - `Nome do Projeto`
   - `Versão do Dataset`
4. O script irá:
   - Baixar o dataset do Roboflow para dentro da pasta `datasets/`.
   - Inicializar o treino do YOLOv8 usando aceleração por GPU.
   - Salvar e copiar automaticamente o melhor modelo final (`best.pt`) para a pasta **`models/best.pt`**.

---

## Passo 6: Executar e Testar

Inicie o servidor de testes:
```powershell
python start_test.py
```
No Painel de Controle (lado direito da tela do navegador), mude a opção **"Modelo YOLOv8 (Pesos)"** para **"Modelo Personalizado (best.pt)"**. O sistema começará a usar a sua IA treinada instantaneamente!
