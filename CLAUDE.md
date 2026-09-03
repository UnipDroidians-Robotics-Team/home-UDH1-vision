# home-UDH1-vision

Modulo de visao computacional do robo de servico domestico **UD-H1** (UnipDroidians
Robotics Team / UNIP). Stack: **ROS 2 Humble + YOLOv8 (Ultralytics) + Intel RealSense**,
com um dashboard **FastAPI** para telemetria visual.

## Regras que valem mais que o resto

### 1. Este repo e publicado em DOIS remotes, e um deles e publico

- `MayconDIS/home-UDH1-vision` — **publico**, e o unico configurado como `origin`.
- `UnipDroidians-Robotics-Team/home-UDH1-vision` — **privado**, repo da equipe.

`git remote -v` mostra **so o origin**, entao o repo da equipe e invisivel para quem olha
so a config do git. Publicar na `main` exige os dois:

```bash
git push origin main
git push https://github.com/UnipDroidians-Robotics-Team/home-UDH1-vision.git main
```

Conferir com `git ls-remote <url> main` nos dois antes de dar a tarefa como concluida.
O fluxo da equipe e commit direto na `main` — nao usam PR.

### 2. Nenhum segredo entra no codigo

Ja houve **vazamento real** de `ROBOFLOW_API_KEY` commitada em codigo, e como o fork
pessoal e publico a chave ficou exposta para qualquer um. A chave continua no historico
do git (commit `4e1de79`).

- Credenciais vem de `.env` (gitignored) ou variavel de ambiente, **sempre com default
  vazio**. Um `os.environ.get("X", "valor_real")` e o bug que causou o vazamento.
- Sem credencial, o componente se **desativa dizendo o que falta** — nao usa fallback.
- Tirar do arquivo nao revoga a chave. Revogar no provedor vem primeiro.
- Rode o agent `secrets-audit` antes de commitar em `scripts/`, `src/` ou docs.

### 3. Linux e o ambiente homologado; Windows so para o dashboard

`check_linux()` (em `src/vision/os_check.py`) aborta fora do Linux. Isso e **politica de
homologacao da equipe** (commit `2f968a2`, Ubuntu 22.04 LTS), nao limitacao tecnica: no
Windows o FastAPI, o OpenCV, o Ultralytics e ate o `pyrealsense2` funcionam. O que
realmente nao existe fora do Linux e o `rclpy`.

Para desenvolver o dashboard localmente sem ROS 2:

```powershell
$env:DROIDIANS_ALLOW_NON_LINUX="1"; python start_test.py   # PowerShell
```

Isso imprime um aviso e segue; o codigo degrada para "modo Standalone puro" quando o
`rclpy` falta. **Nao vale como validacao** — o modo hibrido e qualquer coisa de topico ROS 2
continuam exigindo Linux.

O que era preciso destravar para isso funcionar (ja corrigido):
`facenet-pytorch` era tratado como dependencia essencial e reprovava o ambiente inteiro,
mesmo sendo feature opcional (`enable_face_rec`); `kill_port()` usava `fuser`/`lsof` e
`signal.SIGKILL`, que **nao existem no Windows** (`SIGKILL` levanta `AttributeError`); e o
`load_facenet()` so memorizava sucesso, entao refazia o import a cada frame quando o pacote
faltava. Dependencia obrigatoria de verdade: `pip install python-multipart`.

Cuidado com o smoke test: em Windows **sem** a variavel, o `scripts/smoke_test_app.py` sai
cedo sem testar nada. Quem valida de verdade e o CI (`.github/workflows/ci.yml`, Ubuntu,
Python 3.10 e 3.11). Nao conclua que o app importa so porque o smoke test "passou" no
Windows.

## Armadilhas ja encontradas neste codigo

**QoS.** Imagens usam `qos_profile_sensor_data` (BEST_EFFORT) na publicacao e na
assinatura. Um subscriber RELIABLE (`depth=10` cru) **nao conecta** com o publisher
BEST_EFFORT da RealSense e o topico fica mudo, sem erro nenhum. As deteccoes
(`std_msgs/String`) sao RELIABLE de proposito — nao "uniformize" isso.

**Executor.** O no usa `MultiThreadedExecutor`, com `ReentrantCallbackGroup` para os
sensores e `MutuallyExclusiveCallbackGroup` para o timer de `process_frame`. Com
`SingleThreadedExecutor` a inferencia YOLO trava os callbacks de camera.

**Buffers read-only.** `np.frombuffer(msg.data, ...)` devolve array read-only apoiado no
buffer da mensagem: exige `.copy()` antes de desenhar. Na volta, `tobytes()` sobre array
nao contiguo corrompe a imagem — use `np.ascontiguousarray`.

**Dataset YAML.** `datasets/custom_dataset.yaml` **nao tem** a chave `path:`, de proposito.
Um `path:` relativo **nao** resolve contra o proprio yaml: o Ultralytics resolve contra o
`DATASETS_DIR` global (`~/datasets`). Sem `path:`, a raiz e a pasta do yaml e funciona em
qualquer clone. `scripts/check_dataset.py` trava isso no CI.

**Auto-shutdown do dashboard.** Controlado por `DROIDIANS_AUTOSHUTDOWN` (opt-in).
`start_test.py` (fluxo de dev) usa `setdefault(..., "1")`: fechar o navegador encerra o
servidor. No modo hibrido o `start_robot.py` exporta `"0"` explicito para o processo
filho, senao **fechar a aba do navegador derruba a percepcao ROS 2 do robo**.

**Dependencias que quebram na importacao, nao no uso.** `python-multipart` e exigido pelo
`UploadFile/File` da rota `/upload_video` **no momento em que a rota e definida** — falta
dele derruba o app inteiro no boot, nao so o upload. `jinja2` idem, via
`Jinja2Templates`. Por isso o CI importa o app.

## Integracao com o udh1_navigation

O repo de navegacao (`UnipDroidians-Robotics-Team/home-UDH1-navigation`) e um pacote
Nav2 com AMCL, arvore `map -> odom -> base_footprint`, e a cadeia de seguranca
`teleop -> /cmd_vel -> safe_stop -> /cmd_vel_safe -> base_driver`.

**O que a visao publica** (tudo com `header.stamp` e `header.frame_id`):

| Topico | Tipo | Para que serve |
| :--- | :--- | :--- |
| `/droidians/vision/points` | `PointCloud2` | Segunda `observation_source` do costmap |
| `/droidians/vision/depth` | `Image` 16UC1 (mm) | Profundidade metrica de verdade |
| `/droidians/vision/depth_colormap` | `Image` BGR | So visualizacao |
| `/droidians/vision/camera_info` | `CameraInfo` | Intrinsecos para reprojecao |
| `/droidians/vision/detections` | `std_msgs/String` (JSON) | Dashboard (nao tem header) |
| `/droidians/vision/image_raw` | `Image` BGR | Imagem anotada |

`depth_raw` foi renomeado: publicava o **colormap** apesar do nome, o que e inutil para
navegacao. Agora `depth` e metrico e `depth_colormap` e a visualizacao.

**O bloqueio que nao e de codigo:** nada no robo publica o frame da camera. O
`udh1_navigation` so publica `odom -> base_footprint`. Sem uma TF estatica ligando
`base_footprint -> camera_link`, o costmap recebe a nuvem, o tf2 falha e ela e
descartada **em silencio**. O `launch/vision_navigation.launch.py` ja monta essa TF, mas
os valores sao **placeholders**: precisam ser medidos no robo. Erro de 5 cm ali = obstaculo
5 cm fora do lugar.

Do lado da navegacao falta adicionar a fonte no `nav2_params.yaml`:
```yaml
observation_sources: scan pointcloud
pointcloud:
  topic: /droidians/vision/points
  data_type: PointCloud2
  marking: true
  clearing: true
```

`pointcloud_stride` medido: 4 -> 21.7k pontos, 0.3 ms/frame, 254 KB/msg. Com 1 seriam
346k pontos e 4 MB por mensagem, saturando a rede a 30 Hz sem ganho num costmap de 5 cm.

A matematica da reprojecao fica em `src/vision/pointcloud.py`, em numpy puro **sem ROS**,
justamente para o CI poder testa-la (`scripts/test_pointcloud.py`). E a unica parte do
caminho de integracao que o CI consegue proteger.

## Treinamento

Dois caminhos, ambos pelo menu `python start_train.py`:

- **Local** (`scripts/train_local.py`): usa `datasets/custom_dataset/` + `custom_dataset.yaml`.
  Verificado rodando de verdade (2 epocas, CPU, Windows): mAP50 subiu 0.35 -> 0.73.
- **Roboflow** (`scripts/train_custom.py`): baixa o dataset da nuvem e treina local. Exige
  `pip install roboflow`. Credenciais vem do `.env` (`ROBOFLOW_API_KEY`, `_WORKSPACE`,
  `_PROJECT`); a chave, se perguntada, usa `getpass` e nao ecoa.

`models/best.pt` **nunca e sobrescrito sem backup**: `scripts/train_utils.py` copia a versao
anterior para `models/backups/best_<data>.pt` antes. Sem isso, um treino ruim apagava pesos
da equipe que nao tem download.

## Agents deste projeto (`.claude/agents/`)

- **`ros2-reviewer`** — QoS, executor/callback groups, buffers, encodings, ciclo de vida.
- **`vision-perf`** — latencia e FPS do pipeline captura -> inferencia -> overlay -> WS.
- **`secrets-audit`** — credenciais, `.pyc`, historico do git, caminhos absolutos.

Skills versionados em `.claude/skills/` (`arpitg1304/robotics-agent-skills`,
Apache-2.0): `ros2` e `robot-perception`. Sao arquivos reais no repo, entao vem junto no
clone — nao precisa rodar instalador. O skill `ros2` cobre bem QoS e DDS mas **nao** cobre
executors/callback groups; esse buraco e do agent `ros2-reviewer`.

Ao adicionar um skill novo: `npx skills add <owner/repo@skill> --project` instala em
`.agents/` e cria symlink com **caminho absoluto** da sua maquina, que quebra em qualquer
outro clone. Mova o conteudo para `.claude/skills/<nome>/` como arquivo real e apague
`.agents/`.

## Verificacao antes de commitar

```bash
python -m compileall -q src scripts start_test.py start_robot.py
python scripts/check_dataset.py
python scripts/smoke_test_app.py   # so tem valor em Linux
```

## Divida tecnica conhecida (nao mexer sem combinar com a equipe)

- Os pesos base `yolov8n/s/m.pt` **nao sao mais versionados** (eram 78 MB). O Ultralytics
  os baixa direto para `models/` na primeira execucao — verificado. Ja o `models/best.pt`
  (6 MB) e treinado pela equipe, nao tem download, e continua versionado de proposito.
  O historico do git ainda carrega os 78 MB; limpar isso exigiria reescrever historico.
- A chave vazada continua no historico (commit `4e1de79`). Decisao tomada: **nao** reescrever
  historico por ora — reescrever nao revoga a chave, e uma chave revogada no historico e
  inofensiva. O que resolve e a revogacao no Roboflow. Se um dia for limpar, `git filter-repo`
  + force-push nos dois remotes obriga a equipe inteira a re-clonar: combine antes.
- `models/best.pt` e o unico artefato binario versionado. Se ele crescer muito, o caminho e
  Git LFS ou um release do GitHub, nao mais peso no historico.
