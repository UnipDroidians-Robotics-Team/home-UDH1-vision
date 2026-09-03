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

### 3. Rode `python src/main.py` so em Linux

`src/main.py` tem um `check_linux()` que aborta em outros sistemas. Em Windows o
`scripts/smoke_test_app.py` sai cedo sem testar nada — **quem valida de verdade e o CI**
(`.github/workflows/ci.yml`, Ubuntu, Python 3.10 e 3.11). Nao conclua que o app importa
so porque o smoke test "passou" localmente no Windows.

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

- ~81 MB de `models/yolov8*.pt` rastreados no git. `git rm --cached` obriga todo mundo a
  re-clonar — precisa ser combinado antes.
- Reescrever o historico para remover a chave vazada (`git filter-repo`) tem o mesmo custo.
- `draw_overlay` esta duplicado (~120 linhas) entre `YoloEngine` e `RoboflowEngine` em
  `src/vision/engines.py`.
- `skills-lock.json` esta commitado com ~90 skills globais sem relacao com o projeto.
- O `skills-lock.json` registra um skill local `roboflow` (`roboflow/SKILL.md`, desde
  o commit `fe673c7`) cujo conteudo nao existe no repo nem no disco — entrada orfa.
