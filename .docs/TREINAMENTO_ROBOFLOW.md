# Guia Completo: Treinamento de Modelo Personalizado (YOLOv8 + Roboflow)

Este guia orienta você, passo a passo, na criação de um conjunto de dados (dataset) no Roboflow, na rotulagem de imagens e no treinamento de um modelo de visão computacional personalizado (YOLOv8) para o robô **UD-H1 Droidians**.

---

## 📋 Pré-requisitos

Certifique-se de que o seu ambiente virtual (`.venv`) está ativo e com as dependências necessárias instaladas:

```bash
# Ativar o ambiente virtual no Linux
source .venv/bin/activate

# Instalar dependências de visão e integração
pip install ultralytics roboflow
```

---

## 🚀 Passo a Passo

### Passo 1: Preparação do Dataset no Roboflow

1. **Criar Conta**: Acesse o **[Roboflow](https://roboflow.com/)** e crie uma conta gratuita.
2. **Criar Novo Projeto**:
   - No painel principal, clique em **"Create New Project"**.
   - Preencha as informações:
     - **Project Type**: Object Detection (Bounding Box).
     - **What are you detecting?**: Nome geral dos objetos (ex: `componentes-roboticos`, `copos`, `ferramentas`).
     - **Project Name**: Nome do projeto (ex: `detect-droidians-parts`).
   - Clique em **"Create Project"**.
3. **Upload das Imagens**:
   - Tire de **50 a 200 fotos** dos objetos reais sob diferentes ângulos, distâncias e condições de iluminação.
   - Arraste e solte as fotos na área de upload do Roboflow.
   - Clique em **"Finish Uploading"** para salvar as imagens.

---

### Passo 2: Rotulagem das Imagens (Labeling)

1. **Iniciar Anotações**: Vá para a guia **"Annotate"** no menu lateral esquerdo e selecione o lote de imagens recém-enviado.
2. **Desenhar Caixas (Bounding Boxes)**:
   - Clique em uma imagem para abri-la no editor.
   - Pressione a tecla `B` ou selecione a ferramenta de caixa delimitadora no menu lateral.
   - Desenhe caixas bem ajustadas ao redor do objeto que quer que a IA detecte.
   - Digite ou selecione a classe correspondente (ex: `copo`, `chave_de_fenda`, `caneta`).
3. **Concluir Lote**: Quando terminar de rotular todas as fotos, adicione-as ao conjunto de dados clicando em **"Add to Dataset"** (sugerimos a divisão padrão de **70% Train, 20% Valid e 10% Test**).

---

### Passo 3: Geração da Versão do Dataset

1. **Gerar Versão**: Vá em **"Generate"** no menu esquerdo.
2. **Pré-processamento (Opcional)**: Você pode redimensionar as imagens para `640x640` (padrão de entrada do YOLOv8).
3. **Aumentação de Dados (Augmentation - Opcional)**: Adicione variações (como pequenas rotações, brilho ou ruído) para ajudar a IA a aprender melhor e evitar decoreba (overfitting).
4. **Compilar**: Clique em **"Create"** ou **"Generate"** no canto superior direito para criar a primeira versão compilada do seu dataset (Versão 1).

---

### Passo 4: Obter Chaves de Integração

Na página da versão do dataset gerada no Roboflow:

1. Clique em **"Export Dataset"** (no canto superior direito).
2. Escolha o formato: **YOLOv8**.
3. Selecione a opção **"Show download code"** e clique em **"Continue"**.
4. Copie os dados fornecidos na janela. O código exibido será semelhante a este:

```python
from roboflow import Roboflow
rf = Roboflow(api_key="SUA_PRIVATE_API_KEY")
project = rf.workspace("SEU_WORKSPACE").project("SEU_PROJETO")
version = project.version(1)
dataset = version.download("yolov8")
```

Extraia e guarde as seguintes informações contidas nesse código:
* **Private API Key**: A sequência de texto após `api_key=`. *Atenção: Não compartilhe esta chave publicamente!*
* **Workspace ID**: O nome do seu workspace (ex: `maycons-workspace-tccno`).
* **Project ID**: O nome do projeto no Roboflow (ex: `find-trakinas`).
* **Version**: O número da versão do dataset (geralmente `1`).

> [!IMPORTANT]
> **Diferença entre Chaves no Roboflow**:
> * **Private API Key (Chave Privada)**: Geralmente é um código alfanumérico obtido em **User Settings -> API Keys** (`https://app.roboflow.com/settings/api`). É esta chave que você deve usar no arquivo `.env` para o SDK Python.
> * **Publishable API Key (Chave Pública)**: Começa com o prefixo `rf_` e serve apenas para bibliotecas client-side de navegador (como `inference.js`). Se você usá-la no Python, receberá um erro de autenticação `401 Unauthorized`.

---

### Passo 5: Executar o Treinamento no seu Computador

O script do projeto automatiza o download e o treinamento local, detectando e usando a aceleração da sua placa de vídeo dedicada **NVIDIA RTX 4060 (CUDA)**.

1. Abra o terminal na pasta raiz do projeto com o ambiente virtual ativo.
2. Execute o assistente de treinamento centralizado do projeto:
   ```bash
   python3 start_train.py
   ```
3. No menu principal, digite **`2`** para selecionar a opção **"Treinamento via Roboflow"**.
4. As credenciais são lidas do arquivo **`.env`** (que é gitignored). Configure-o **antes**
   de rodar, com os dados coletados no Passo 4:
   ```env
   ROBOFLOW_API_KEY=sua_private_api_key
   ROBOFLOW_WORKSPACE=seu-workspace
   ROBOFLOW_PROJECT=seu-projeto
   ```
   O script confirma no console o que encontrou (`obtido do .env/ambiente`) e só pergunta
   o que estiver faltando. A API Key, se perguntada, **não é exibida enquanto você digita** —
   assim ela não fica no scrollback do terminal nem no histórico do shell.

   Depois ele pede apenas a **versão do dataset** (padrão `1`).
5. Configure os parâmetros de treino (ou aperte **Enter** para usar as opções recomendadas):
   - **Épocas**: Padrão `50` (bom equilíbrio entre tempo e precisão).
   - **Tamanho da imagem**: Padrão `640` pixels.
   - **Batch size**: Padrão `-1` (o YOLO testará sua placa de vídeo RTX 4060 e escolherá o melhor lote automaticamente).

O script vai:
- Baixar o dataset rotulado para a pasta `datasets/`.
- Executar o treino do YOLOv8 utilizando aceleração por GPU (CUDA), ou CPU se não houver.
- Copiar o modelo treinado final para **`models/best.pt`**, **preservando antes** a versão
  anterior em `models/backups/best_<data>.pt`. Isso importa: um treino ruim não apaga mais
  os pesos bons da equipe — é só recuperar o backup.

> [!NOTE]
> Requer a biblioteca `roboflow` (`pip install roboflow`, já declarada no `requirements.txt`).
> O script **não** a instala sozinho: alterar o seu ambiente sem você pedir seria efeito
> colateral escondido.

---

### Passo 6: Executar e Testar no Dashboard

1. Inicialize a interface de testes e o servidor web rodando na raiz:
   ```bash
   python3 start_test.py
   ```
2. No painel de controle localizado no lado direito da tela do navegador, altere a opção **"Fonte/Pesos do YOLOv8"** para **"Modelo Personalizado (best.pt)"**.
3. O sistema começará a rodar a detecção em tempo real usando o seu modelo personalizado treinado!

---

### Passo 7: Inferência Direta via Roboflow Workflows (Sem Treinamento Local)

Se você desenhou um pipeline de detecção avançado no Roboflow (como o workflow **`find-trakinas`** no workspace **`maycons-workspace-tccno`**), você não precisa baixar o dataset ou rodar o treinamento no seu computador para usá-lo:

1. **Configurar as Credenciais**:
   * No diretório raiz do projeto, certifique-se de que o arquivo `.env` está configurado corretamente:
     ```env
     ROBOFLOW_API_KEY=sua_private_api_key_real_da_conta
     ROBOFLOW_WORKSPACE=maycons-workspace-tccno
     ROBOFLOW_WORKFLOW=find-trakinas
     ```
2. **Iniciar o Dashboard**:
   ```bash
   python start_test.py
   ```
3. **Alternar para a Nuvem**:
   * No painel de controle (canto superior direito), mude o seletor **Fonte/Pesos do YOLOv8** para **"Roboflow API (Nuvem - find-trakinas)"**.
   * O sistema passará a delegar o processamento dos frames para os servidores do Roboflow através da API do `inference-sdk`, devolvendo as detecções, distâncias e cores com a mesma interface tática do radar 3D.

---

### Passo 8: Uso de Múltiplos Modelos / Projetos no Roboflow

Por padrão, a integração do Roboflow no projeto consome **um único** Workspace e **um único** ID de Workflow por vez. Isso ocorre para otimizar a velocidade (FPS), já que realizar múltiplas requisições HTTP seguidas à nuvem para o mesmo frame geraria latência excessiva no vídeo.

Se você deseja que o robô reconheça classes de modelos diferentes (ex: pacotes de Trakinas e obstáculos adicionais), a melhor abordagem é **combinar múltiplos modelos na própria plataforma do Roboflow**:

1. **Acessar o Workflows**: No painel da sua conta do Roboflow, acesse a aba **Workflows**.
2. **Conectar Blocos de Modelos**: No editor visual do fluxo de trabalho, você pode adicionar blocos de diferentes modelos de detecção e alimentá-los usando a mesma imagem de entrada (`image`).
3. **Consolidar Resultados**: Conecte a saída dos diferentes blocos a um nó que consolide as previsões em uma única resposta.
4. **Atualizar o `.env`**: Configure o seu arquivo `.env` para usar o ID desse Workflow consolidado. 

Dessa forma, o seu código continuará fazendo **apenas uma chamada HTTP**, enquanto a nuvem do Roboflow executa todos os seus modelos integrados de uma vez, retornando todos os objetos e classificações juntos sem perda de performance no dashboard.

---

## 💡 Dicas de Performance e Resolução de Problemas

> [!TIP]
> **Aceleração por Hardware (CUDA)**: O script detecta automaticamente a presença da GPU. O treino usando a placa dedicada RTX 4060 é até 20x mais rápido do que rodando em CPU. Certifique-se de que o driver de vídeo NVIDIA esteja atualizado.

> [!WARNING]
> **Overfitting (Decoreba)**: Se você treinar por muitas épocas (ex: 150+) com poucas fotos (menos de 30), o modelo pode decorar as imagens e falhar ao detectar o objeto na câmera real. Tente manter um dataset balanceado com fotos de fundo e ângulos variados.
