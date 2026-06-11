# Guia de Treinamento de Rede Neural Personalizada (YOLOv8 + Roboflow)

Este guia orienta no treinamento de um modelo de visão computacional personalizado para o **Droidians RealSense CV Stack**, permitindo que o sistema aprenda a reconhecer novos objetos específicos utilizando a plataforma **Roboflow**.

---

## 📋 Pré-requisitos

Certifique-se de que possui as dependências atualizadas no seu ambiente virtual (`.venv`):
```bash
pip install ultralytics roboflow
```

---

## 1. Preparando seu Dataset no Roboflow

### Passo 1.1: Criar Conta e Novo Projeto

1. Acesse o **[Roboflow](https://roboflow.com/)** e faça login (ou crie uma conta gratuita).
2. No seu painel principal, clique em **Create New Project**.
3. Preencha as informações:
   - **Project Type**: Object Detection (Bounding Box).
   - **What are you detecting?**: Nome geral dos objetos (ex: `componentes-roboticos`, `pecas-fischer`, etc.).
   - **Project Name**: Nome do projeto (ex: `detect-droidians-parts`).
4. Clique em **Create Project**.

### Passo 1.2: Enviar e Rotular Imagens

1. Arraste e solte fotos dos objetos que deseja detectar (tire fotos sob diferentes ângulos, distâncias e iluminações).
2. Na aba **Annotate**, selecione as imagens enviadas e use a ferramenta de retângulo (tecla `B`) para desenhar caixas delimitadoras ao redor de cada objeto, associando-o ao nome da respectiva classe.
3. Quando terminar todas as marcações, clique em **Add to Dataset** (geralmente dividindo em 70% Train, 20% Valid, 10% Test).

### Passo 1.3: Gerar a Versão do Dataset

1. Vá para a aba **Generate** na lateral esquerda.
2. (Opcional) Adicione etapas de pré-processamento ou aumento de dados (como rotações, blur, ruído, etc.) para tornar o modelo mais robusto.
3. Clique em **Generate** no topo direito da tela. O Roboflow criará a Versão 1 (ex: `v1`) do seu dataset.

---

## 2. Obtendo Credenciais de Integração

Para baixar o dataset automaticamente usando o script do projeto, você precisará de três informações:

1. **Private API Key**:
   - Clique em **Settings** no canto inferior esquerdo do Roboflow.
   - Vá em **Workspaces** -> escolha o seu Workspace -> clique em **API Keys**.
   - Clique em **Copy** na chave privada (**Private API Key**). *Nunca compartilhe esta chave publicamente!*
2. **Workspace ID**: É o nome do seu workspace que aparece na URL (ex: `https://app.roboflow.com/meu-workspace/...` -> o ID é `meu-workspace`).
3. **Project ID**: É o nome do seu projeto que aparece na URL (ex: `https://app.roboflow.com/meu-workspace/meu-projeto/...` -> o ID é `meu-projeto`).

---

## 3. Executando o Treinamento

Temos um script interativo no projeto que automatiza todo o download do dataset e executa o treinamento do YOLOv8 localmente.

1. Abra o terminal na pasta raiz do projeto.
2. Certifique-se de que o seu ambiente virtual está ativado:

   ```powershell
   .venv\Scripts\Activate.ps1
   ```

3. Execute o script de treinamento:

   ```bash
   python scripts/train_custom.py
   ```

4. O script solicitará suas informações em tempo de execução:
   - Digite sua **Private API Key**.
   - Digite o **Workspace ID**.
   - Digite o **Project ID**.
   - Digite o número da versão (se for a primeira, digite `1` ou aperte Enter).
   - Insira o número de épocas (ex: `50` para um treinamento básico ou `100` para melhor acurácia).

O script irá:

- Baixar as fotos rotuladas no formato YOLOv8 correto.
- Iniciar o treino usando a rede pré-treinada leve do YOLOv8 Nano (`yolov8n.pt`).
- Exportar e **copiar automaticamente** o melhor modelo gerado (`best.pt`) para o diretório `models/` do projeto.

> 💡 **Dica de Performance**: Caso você possua uma placa de vídeo dedicada da NVIDIA com CUDA instalado, você pode editar a linha 128 do arquivo `scripts/train_custom.py` alterando `device="cpu"` para `device=0` para acelerar o treinamento em até 10x!

---

## 4. Testando o Modelo Customizado no Dashboard

O **PerceptionEngine** foi otimizado para detectar automaticamente quando há um modelo personalizado no diretório `models/`.

1. Inicie o sistema normalmente:

   ```bash
   python start_test.py
   ```

2. Observe a saída do terminal. Você deverá ver uma mensagem parecida com:

   `[YOLO] Modelo personalizado detectado e priorizado: 'models\best.pt'`

3. Abra a interface web do dashboard. O sistema passará a detectar e traçar bounding boxes nos objetos customizados que você treinou!
