# ChemScape: Post-Collapse — Documentação de implantação

O [README](../README.md) é o resumo: o que é o jogo, como rodar e como jogar. Este documento
explica **como o jogo foi construído**: o que cada versão `v0.x` entregou, que arquivos e
sistemas foram criados em cada uma, como eles funcionam por dentro e como colocar o projeto
para rodar.

## Sumário

1. [Como o projeto foi conduzido](#1-como-o-projeto-foi-conduzido)
2. [Implantação: instalar, rodar e distribuir](#2-implantação-instalar-rodar-e-distribuir)
3. [Linha do tempo das versões](#3-linha-do-tempo-das-versões)
4. [O que é cada versão v0.x](#4-o-que-é-cada-versão-v0x)
5. [Arquitetura atual](#5-arquitetura-atual)
6. [Modelos físico-químicos usados no jogo](#6-modelos-físico-químicos-usados-no-jogo)
7. [Desvios do GDD e do Roteiro](#7-desvios-do-gdd-e-do-roteiro)
8. [Como estender o jogo](#8-como-estender-o-jogo)
9. [Pendências conhecidas](#9-pendências-conhecidas)

---

## 1. Como o projeto foi conduzido

O desenvolvimento seguiu dois documentos de referência, que ficam na pasta acima do
repositório:

| Documento | Papel |
|---|---|
| *Game Design Document — ChemScape Post-Collapse* (GDD) | **O quê**: mecânicas, química, controles, estética, pontuação. |
| *Roteiro de Implantação — ChemScape Post-Collapse* | **Como e quando**: 8 etapas incrementais, cada uma com arquivos, escopo e critério de validação. |

Regras do Roteiro que guiaram todo o trabalho:

- **Cada etapa termina jogável e testável.** Nada de "metade de um sistema" esperando a
  próxima etapa.
- **Sandbox primeiro.** As mecânicas são construídas e validadas numa sala de testes fixa
  (`src/world/test_room.py`). Geração procedural, menus e gráficos finais vêm por último.
- **Lógica separada do desenho.** Toda a física roda sobre hitboxes e coordenadas lógicas;
  o desenho fica isolado no `AssetManager`. Isso permitiu trocar as formas geométricas por
  sprites na Etapa 8 sem tocar em colisão.

Ciclo de cada etapa:

1. Implementar só o escopo da etapa (o que o Roteiro manda "não fazer ainda" fica de fora).
2. Entregar uma lista de verificação de playtest baseada no *critério de validação* do Roteiro.
3. Após a aprovação no playtest: **commit + tag** no Git.
4. Só então começar a etapa seguinte.

**Convenção das tags:**

| Padrão | Significado |
|---|---|
| `v0.N-nome` | Etapa N do Roteiro concluída (ex.: `v0.5-zumbis` = Etapa 5). |
| `v0.N.1-nome` | Revisão fora do Roteiro, pedida durante o desenvolvimento (`v0.4.1-descoberta`). |
| `v0.9-campanha` | Extensão depois que as 8 etapas do Roteiro terminaram. |

**Critério de correção científica:** quando um detalhe do GDD ou do Roteiro está
quimicamente errado, o jogo usa a química correta e o desvio fica registrado (ver
[seção 7](#7-desvios-do-gdd-e-do-roteiro)).

---

## 2. Implantação: instalar, rodar e distribuir

### 2.1 Requisitos

| Item | Versão | Observação |
|---|---|---|
| Python | 3.10 ou superior | O código usa `dataclasses`, `enum`, tipagem moderna. |
| pygame-ce | 2.5 ou superior | Único pacote externo (`requirements.txt`). É o **pygame Community Edition**: não instale junto com o `pygame` clássico, pois os dois fornecem o mesmo módulo `pygame` e entram em conflito. |
| Placa de som | opcional | Sem dispositivo de áudio o jogo roda mudo, sem erro. |
| numpy | qualquer recente | **Só para regerar a trilha sonora** (`tools/generate_music.py`). Não é necessário para jogar. |

### 2.2 Instalação passo a passo

Windows (PowerShell):

```powershell
git clone https://github.com/Dudu256/ChemRum.git
cd ChemRum
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python main.py
```

Linux / macOS:

```bash
git clone https://github.com/Dudu256/ChemRum.git
cd ChemRum
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python main.py
```

O ambiente virtual (`.venv`) é opcional, mas evita conflito com outras instalações de pygame.

### 2.3 Modos de execução

| Comando | Abre em | Uso |
|---|---|---|
| `python main.py` | Lobby → campanha | Jogo normal, semente aleatória a cada partida. |
| `python main.py --seed 42` | Lobby → campanha | Mundo reproduzível: a mesma semente gera os mesmos 15 setores. |
| `python main.py --sandbox` | Sala de testes | Pula o lobby. Arena fixa com todas as mecânicas, para testar. |

### 2.4 Arquivos criados ao jogar

A pasta `saves/` é criada automaticamente e está no `.gitignore`:

| Arquivo | Quando é gravado | Conteúdo |
|---|---|---|
| `saves/settings.json` | Ao mudar uma configuração ou bater o recorde | Volumes, tela cheia, sensibilidade do maçarico, anel de som, recorde. |
| `saves/save_slot1.json` | Em "Salvar Jogo" no menu de pausa | Partida completa (ver [5.7](#57-formato-do-save)). |

As gravações são **atômicas**: o jogo escreve num arquivo temporário e só depois o troca
pelo definitivo. Se o jogo fechar no meio da gravação, o save anterior continua intacto.
Para zerar tudo (recorde inclusive), basta apagar a pasta `saves/`.

### 2.5 Assets: versionados e regeneráveis

Todos os sons, sprites e a música são **originais e gerados por código**. Eles já estão
versionados em `assets/`, então não é preciso gerá-los para jogar. Os geradores só precisam
rodar se forem alterados:

```bash
python tools/generate_sounds.py    # recria assets/audio/*.wav (síntese em Python puro)
python tools/generate_sprites.py   # recria assets/sprites/*.png (desenhados com pygame)
python tools/generate_music.py     # recria assets/music/theme.wav (precisa de numpy)
```

Qualquer arquivo dessas pastas pode ser trocado por arte ou gravação própria **com o mesmo
nome**, sem mexer no código. A fonte DejaVu Sans Mono fica embutida em `assets/fonts/`
(licença inclusa), então o texto sai igual em qualquer sistema.

**Música própria:** um arquivo `assets/music/custom.ogg` (ou `.mp3`, `.wav`, `.flac`,
`.opus`) toca no lugar da trilha gerada. Esse nome está no `.gitignore`, então uma faixa de
terceiros usada só na sua máquina nunca vai parar no GitHub. Para voltar à trilha original,
basta apagar o arquivo.

### 2.6 Janela, resolução e desempenho

- O jogo desenha sempre num canvas lógico de **1280×720** e o amplia para a janela, com
  faixas pretas (letterbox) quando a proporção não bate. Toda a física roda nesse canvas,
  então o comportamento é o mesmo em qualquer monitor.
- A janela inicial ocupa 85% da tela; ela é redimensionável e **F11** alterna a tela cheia.
- No Windows, o jogo ativa o *DPI awareness* para enxergar a resolução real do monitor
  (sem isso, o Windows ampliaria a janela e o texto ficaria borrado).
- O loop é travado em **60 FPS**, com o `dt` limitado a 1/20 s depois de travadas (evita
  atravessar paredes num quadro longo). O pior caso medido na Etapa 8 foi ~11 ms por quadro
  a 1080p.

### 2.7 Preparar uma versão para entregar a jogadores

1. Em `config.py`, troque `DEBUG_MODE = True` por `False`. Isso desliga o painel F3 e as
   teclas de trapaça F4–F9.
2. Confira se `USE_SPRITES = True`.
3. Rode uma partida curta para conferir som, save e lobby.
4. Faça o commit e a tag da versão.

### 2.8 Teclas de teste (somente com `DEBUG_MODE = True`)

| Tecla | Efeito | Criada em |
|---|---|---|
| F3 | Painel de depuração: hitboxes, FPS, posição, piso, último som, semente | v0.1 |
| F4 | Kit com os itens de todos os minigames | v0.9 |
| F5 / F6 | +1 armadura / +1 vida | v0.2 |
| F7 | Maçarico + 2 doses de água | v0.4 |
| F8 | Liga/desliga os zumbis | v0.5 |
| F9 | Alterna sprites ↔ primitivas geométricas | v0.8 |

---

## 3. Linha do tempo das versões

Todas as tags foram criadas em 23/11/2026, na ordem abaixo.

| Versão | Commit | Etapa do Roteiro | Em uma frase |
|---|---|---|---|
| [`v0.1-movimento`](#v01-movimento--etapa-1-fundação-e-movimento) | `bc14143` | Etapa 1 | Janela adaptativa, loop a 60 FPS, jogador andando/correndo/esgueirando e colidindo. |
| [`v0.2-acustica`](#v02-acustica--etapa-2-pisos-som-e-vida) | `71585f3` | Etapa 2 | Pisos com acústica (anel de som), vida e armadura, armadilhas e gás. |
| [`v0.3-quimica`](#v03-quimica--etapa-3-coleta-inventário-e-motor-de-química) | `a5a5ecc` | Etapa 3 | Coleta de reagentes, inventário, motor de química e as primeiras barreiras. |
| [`v0.4-fechadura`](#v04-fechadura--etapa-4-fechadura-por-dilatação-térmica) | `2222028` | Etapa 4 | Minigame da fechadura por dilatação térmica diferencial. |
| [`v0.4.1-descoberta`](#v041-descoberta--revisão-química-por-descoberta) | `ff18682` | Revisão extra | A química deixa de dar a resposta: equação com lacuna, mistura livre e caderno. |
| [`v0.5-zumbis`](#v05-zumbis--etapa-5-zumbis-visão-e-furtividade) | `5e83d10` | Etapa 5 | Zumbis com máquina de estados, visão por raycasting e audição. |
| [`v0.6-setores`](#v06-setores--etapa-6-mapa-por-setores-e-pontuação) | `da9e705` | Etapa 6 | Sala de testes substituída por setores procedurais com tool-gating e pontuação. |
| [`v0.7-menu-save-audio`](#v07-menu-save-audio--etapa-7-pausa-save-e-áudio) | `1839e73` | Etapa 7 | Menu de pausa, configurações, save/load em JSON e áudio real. |
| [`v0.8-sprites`](#v08-sprites--etapa-8-sprites-partículas-e-checkpoints) | `8cca049` | Etapa 8 | Sprites no lugar das primitivas, partículas, flash de dano e checkpoints. |
| — | `eea48b6` | — | README do projeto. |
| — | `663c7ff` | Correção | Itens além do 9º sumiam da bancada e da ficha de análise. |
| [`v0.9-campanha`](#v09-campanha--campanha-completa-e-minigames-em-andamento) | *sem commit* | Extensão | Campanha de 15 setores com vitória, 6 biomas, termita, 6 minigames, lobby e manual. |

Para voltar a qualquer versão e jogá-la como ela era:

```bash
git checkout v0.5-zumbis   # por exemplo
python main.py             # nas versões v0.1–v0.5 o jogo abre direto na sala de testes
git checkout main          # volta para a versão atual
```

> Antes de fazer `git checkout` de uma tag, faça commit (ou `git stash`) do trabalho em
> andamento. Hoje a v0.9 está toda fora do Git (ver [seção 9](#9-pendências-conhecidas)).

---

## 4. O que é cada versão v0.x

Cada versão abaixo segue o mesmo formato: o que o Roteiro pedia, o que foi criado, como
funciona e como foi validada.

### v0.1-movimento — Etapa 1: fundação e movimento

**Objetivo do Roteiro:** um "esqueleto" estável em qualquer monitor, com controle
responsivo. Sem menus, inventário, sons ou geração procedural.

**Arquivos criados:**

| Arquivo | Papel |
|---|---|
| `main.py` | Ponto de entrada, classe `Display` (janela + canvas virtual) e classe `Game` (loop). |
| `config.py` | Todas as constantes de balanceamento, cores e teclas. |
| `src/core/game_state.py` | Enum `GameState` e `GameStateManager` (estado atual e anterior). |
| `src/core/asset_manager.py` | Camada de desenho: nesta versão, só primitivas geométricas. |
| `src/entities/player.py` | Lógica do jogador: posturas, aceleração, pulo, colisão. |
| `src/world/camera.py` | Câmera suave que segue o jogador e respeita os limites do mundo. |
| `src/world/collision.py` | Geometria pura: empurrão círculo × retângulo e círculo × círculo. |
| `src/world/test_room.py` | Sala de testes estática, desenhada como texto (`#` parede, `o` obstáculo baixo, `.` chão, `P` início). |

**Como funciona:**

- **Canvas virtual:** tudo é desenhado num `Surface` de 1280×720, depois escalonado para a
  janela com letterbox. O mouse é convertido de volta para coordenadas do canvas
  (`Display.window_to_virtual`).
- **Loop:** `clock.tick(60)` devolve o tempo do quadro; o `dt` é limitado a 0,05 s e
  repassado a todas as atualizações. Velocidades estão em px/s, então o jogo roda igual a
  qualquer taxa de quadros.
- **Posturas** (multiplicadores da velocidade base de 180 px/s): andar 1,0×,
  correr (Shift) 1,6×, esgueirar (Ctrl/C) 0,5×. A velocidade se aproxima do alvo com
  aceleração exponencial (`PLAYER_ACCELERATION = 14`/s), o que dá sensação de peso sem
  atraso perceptível.
- **Pulo** (Espaço): 0,5 s no ar, durante os quais obstáculos baixos (`o`) não colidem. A
  altura (14 px) é só visual: sombra e escala.
- **Colisão deslizante:** o jogador é um círculo (raio 16). A cada quadro, ele é empurrado
  para fora de cada retângulo que invade pelo vetor mínimo; como só a componente que
  invade é removida, ele "escorrega" ao longo da parede em vez de grudar.
- **Depuração (F3):** hitboxes, FPS, posição, velocidade e postura.

**Validação:** o personagem se move sem atravessar paredes, a câmera acompanha sem
trepidar e redimensionar a janela mantém a proporção.

---

### v0.2-acustica — Etapa 2: pisos, som e vida

**Objetivo do Roteiro:** o chão passa a ter consequência (barulho) e o jogador passa a
poder se ferir.

**Arquivos criados/alterados:**

| Arquivo | Papel |
|---|---|
| `src/systems/acoustics.py` *(novo)* | Cálculo do raio sonoro e lista de `SoundEvent`. |
| `src/ui/hud.py` *(novo)* | Corações e placas de armadura no canto superior esquerdo. |
| `src/entities/interactables.py` *(novo)* | `BearTrap` (armadilha de urso) e `ToxicCloud` (nuvem tóxica). |
| `player.py`, `asset_manager.py`, `test_room.py` | Vida/armadura, desenho dos pisos e dos perigos, matriz de pisos na sala. |

**Como funciona:**

- **Matriz de pisos** (`config.FLOOR_TYPES`): grama alta k = 0,4, terra k = 0,8,
  concreto k = 1,3, chapa metálica k = 2,2. O piso é pré-renderizado numa superfície única
  para não ser redesenhado tile a tile.
- **Raio sonoro** a cada passo: `R_som = R_base · k_piso · k_postura`, com
  `R_base = 120 px` e `k_postura` = 0,4 (esgueirar), 1,0 (andar), 1,8 (correr). A
  aterrissagem do pulo usa k = 2,0. O passo acontece a cada 30/44/60 px percorridos,
  conforme a postura.
- **`SoundEvent`:** cada som é um evento com centro, raio, origem e um `uid` crescente.
  Nesta versão os eventos viram anéis translúcidos que se expandem (0,6 s). Essa mesma
  lista é, mais tarde, ouvida pelos zumbis (v0.5), tocada pelo áudio (v0.7) e transformada
  em partículas (v0.8).
- **Vida e armadura:** 5 corações e 3 placas (começa com 0 placas; F5 adiciona). O dano
  aceita frações (o HUD mostra meio coração/meia placa). Depois de levar dano, o jogador
  fica 1 s invulnerável (*i-frames*).
- **Dois tipos de dano:**
  - físico (armadilha de urso, 1,0): consome a armadura primeiro;
  - químico (nuvem tóxica, 0,5 por tick): ignora a armadura.
- **Game Over:** novo estado `GAMEOVER` quando a vida chega a 0; R reinicia.

**Validação:** correr sobre metal gera um anel enorme; esgueirar na grama quase não gera
anel; a armadilha tira armadura antes da vida; o gás tira vida direto.

---

### v0.3-quimica — Etapa 3: coleta, inventário e motor de química

**Objetivo do Roteiro:** o núcleo temático. Coletar reagentes, sintetizar compostos e usar
reações para abrir caminhos.

**Arquivos criados/alterados:**

| Arquivo | Papel |
|---|---|
| `data/items.json` *(novo)* | Itens (nome, fórmula, classe química, descrição) e **fontes** (o que cada ruína fornece). |
| `data/recipes.json` *(novo)* | Receitas de aplicação (em obstáculos) e de síntese (na bancada). |
| `src/systems/chemistry.py` *(novo)* | `ItemDatabase`, `Inventory`, `Recipe` e `ChemistryEngine`. |
| `src/entities/interactables.py` | `CollectionPoint`, `ChemicalBarrier`, `AcidPuddle`, `RustedGrate`. |
| `src/ui/hud.py` | Inventário rápido e painel de síntese. |

**Como funciona:**

- **Dados fora do código:** os dois JSON são carregados e **validados na inicialização**
  (item inexistente numa receita, por exemplo, gera erro claro na hora). Balancear uma
  reação não exige mexer em Python.
- **Coleta contextual:** cada `CollectionPoint` é uma ruína plausível que entrega
  reagentes: escombros → CaCO₃, bancada de farmácia → C₂H₅OH, H₂O₂ e NaHCO₃, bateria de
  carro → H₂SO₄, produtos de limpeza → HCl, babosa → extrato vegetal, sucata metálica →
  sucata. Coleta com E ou clique.
- **Estado `CRAFTING`** (Tab/Q): painel de síntese aberto **com o mundo rodando ao fundo**.
- **Estequiometria:** receitas de aplicação são definidas **por mol do alvo** e escalam
  com o tamanho do obstáculo. Uma poça de 2 mol de H₂SO₄ pede 2 CaCO₃ (1:1) ou 4 NaHCO₃ (1:2).
- **Barreiras:**
  - **Poça de H₂SO₄:** fere (dano químico, ignora armadura) e atola (velocidade × 0,5).
    Neutralizada, efervesce por 1,5 s e emite um pulso sonoro.
  - **Grade oxidada:** sólida até ceder; `Fe₂O₃ + 6HCl → 2FeCl₃ + 3H₂O`, cede depois de 3 s.
- **Sínteses:** antisséptico (etanol + H₂O₂ + extrato → +1 coração) e decapagem de sucata
  (sucata + H₂SO₄, exige maçarico → +1 placa de armadura).

**Desvio registrado:** o Roteiro dizia que baterias fornecem HCl. Bateria de carro é de
chumbo-ácido e contém **H₂SO₄**; o HCl passou a vir de produtos de limpeza.

**Validação:** coletar reagentes pela arena, combinar na bancada e destruir uma barreira
que bloqueava a passagem.

---

### v0.4-fechadura — Etapa 4: fechadura por dilatação térmica

**Objetivo do Roteiro:** o "Desafio Detetive", um minigame de físico-química para portas
trancadas.

**Arquivos criados/alterados:**

| Arquivo | Papel |
|---|---|
| `src/systems/lockpick.py` *(novo)* | `ThermalLock`: modelo térmico puro (não desenha nem toca som). |
| `src/core/game_state.py` | Novo estado `LOCKPICK`. |
| `interactables.py` | `LockedDoor` (porta pesada com fechadura oxidada). |
| `hud.py` | Interface do cilindro de latão/aço, termômetro e botões. |
| `items.json` | Água (H₂O) como item; galão de água no mapa. |

**Como funciona (modelo desta versão):**

- Interagir com a porta **com maçarico na mochila** abre o estado `LOCKPICK`. O jogador fica
  parado, mas o mundo continua: um zumbi pode chegar.
- **Temperatura:** `dT/dt = P − k·(T − T_amb)`. Segurar Espaço liga o maçarico (P); soltar
  deixa a fechadura esfriar pela lei de Newton.
- **Folga:** `ΔL = L₀·(α_latão − α_aço)·ΔT`, exibida em µm. O latão (α ≈ 19×10⁻⁶ K⁻¹)
  dilata mais que os pinos de aço (α ≈ 11×10⁻⁶ K⁻¹).
- **Zona ideal 180–240 °C:** ao entrar nela, toca o "clec" (pulso visual + sonoro). O torque
  (E) só gira a chave dentro dessa janela.
- **Superaquecimento > 260 °C:** as molas destemperam e a tranca trava. Para destravar,
  jogar água (F) ou esperar esfriar abaixo de 50 °C.
- `ThermalLock` publica eventos (`clec`, `slip`, `jam`, `unjam`, `quench`, `open`) que o jogo
  converte em sons, mensagens e pontos. Esse padrão (lógica publica eventos, o jogo reage)
  se repete nos minigames da v0.9.

> Esse modelo foi revisado na v0.9 (inércia térmica e zona sorteada por fechadura). Ver
> [v0.9](#v09-campanha--campanha-completa-e-minigames-em-andamento).

**Validação:** o minigame responde ao controle térmico; aquecer demais trava; acertar o
"clec" destranca a porta.

---

### v0.4.1-descoberta — Revisão: química por descoberta

**Não estava no Roteiro.** Foi uma revisão pedida depois da Etapa 4: na v0.3 o painel
listava as reações possíveis, ou seja, entregava a resposta. Nesta versão o jogador
precisa **descobrir** a química.

**O que mudou:**

- **Ficha de análise** (novo estado `ANALYZING`): interagir com um obstáculo mostra suas
  propriedades e a equação com uma lacuna, por exemplo
  `H₂SO₄ + [ ? ] → CaSO₄ + H₂O + CO₂↑`. Os produtos são a pista. O jogador escolhe o
  reagente da mochila.
- **Erro tem consequência química real:** o reagente errado gasta uma dose e produz o que
  aconteceria de verdade, descrito em `recipes.json` → `targets.<alvo>.wrong`. Exemplo: água
  na poça de ácido ferve e respinga (dano), extrato vegetal é carbonizado pelo H₂SO₄.
- **Reação parcial:** reagente insuficiente neutraliza ou dissolve só a parte
  correspondente (a poça encolhe até um raio mínimo).
- **Bancada de mistura livre:** o jogador marca qualquer combinação e mistura.
  - Síntese certa → entra no **caderno de reações** (`Notebook`) e dá pontos de descoberta.
  - Antes de descobertas, as sínteses aparecem no caderno só como "???" + objetivo + pista.
  - **Misturas** (`recipes.json` → `mixtures`): combinações que reagem de verdade mas não
    produzem nada útil. Algumas são perigosas: `2HCl + H₂O₂ → Cl₂↑ + 2H₂O` libera cloro
    e fere.
- **Filtro de gás** (do GDD): carvão ativado + NaOH = 25 s de proteção contra a nuvem de Cl₂
  (acumulável até 60 s), com ficha de análise da nuvem.
- **NaOH** (do desentupidor) como terceira base para a poça.

---

### v0.5-zumbis — Etapa 5: zumbis, visão e furtividade

**Objetivo do Roteiro:** inimigos que reagem a tudo o que já existe: pisos barulhentos,
paredes, árvores e portas.

**Arquivos criados:**

| Arquivo | Papel |
|---|---|
| `src/systems/vision.py` | Raycasting 2D, linha de visão, cone e polígono de visibilidade. |
| `src/entities/zombie.py` | Máquina de estados do zumbi, percepção e busca de caminho (A*). |

**Como funciona:**

- **Visão:** cone de 80° com alcance de 320 px. Para saber se um raio é bloqueado:
  - paredes do grid → **travessia DDA** (Amanatides & Woo): o raio visita só os tiles que
    atravessa, do mais próximo ao mais distante;
  - troncos de árvore (círculos) → interseção raio × círculo;
  - portas fechadas (retângulos) → método das *slabs*.
  Grades e entulho baixo **não** bloqueiam a visão. O cone é desenhado translúcido com 41
  raios, o que mostra os pontos cegos.
- **Máquina de estados (FSM):**

  | Estado | Gatilho | Comportamento | Velocidade |
  |---|---|---|---|
  | `PATROL` | padrão | anda entre pontos da rota, para e olha em volta | 50 px/s |
  | `SUSPICIOUS` | ouviu um som | vira para a origem (0,6 s), vai até lá e vasculha | 75 px/s |
  | `CHASE` | viu o jogador | persegue | 160 px/s |
  | `SEARCH` | perdeu a linha de visão | vai até a última posição vista (`last_known_pos`), vasculha 3 pontos ao redor, volta a patrulhar | 95 px/s |

  A velocidade de perseguição (160) é **menor** que a do jogador andando (180): sempre dá
  para fugir, o que reforça a furtividade em vez do combate.
- **Audição:** o zumbi lê a lista de `SoundEvent` da acústica. Se estiver dentro do raio de
  um som, ouve a origem. O `uid` garante que cada zumbi processe cada som uma vez só.
- **Furtividade:** esgueirando na grama alta, o jogador só é visto a **metade** da
  distância. Encostar por trás (40 px) também é percebido.
- **Navegação:** A* no grid com suavização "puxa-fio" (*string pulling*): pontos
  intermediários desnecessários são removidos quando há linha reta transitável. Sem
  progresso por 2 s, o caminho é recalculado.
- **Ataque:** dano físico 1,0 (armadura primeiro). Levar dano **fecha** a ficha de análise e
  a fechadura, para o jogador poder fugir.

**Validação:** provocar um zumbi, correr para trás de um muro e se esgueirar na grama faz
ele investigar o lugar errado.

---

### v0.6-setores — Etapa 6: mapa por setores e pontuação

**Objetivo do Roteiro:** trocar a arena de testes por setores contínuos com *tool-gating* e
pontuação.

**Arquivos criados/alterados:**

| Arquivo | Papel |
|---|---|
| `src/world/chunk_gen.py` *(novo)* | Gerador de setores, validação por BFS e `SectorWorld`. |
| `src/world/grid_world.py` *(novo)* | Base comum de mundos em grade: colisão, visão, navegação. |
| `src/systems/scoring.py` *(novo)* | Pontos e multiplicador de eficiência. |
| `test_room.py` | Passa a herdar de `GridWorld`; fica acessível com `--sandbox`. |

**Como funciona:**

- **Geometria de um setor (42 × 24 tiles):**

  ```
  cols 0-5    faixa do portão: corredor na linha 6 com o GARGALO do setor
  cols 6-41   grade de 3 × 2 células de 12 × 12, ligadas por passagens

  ######|###########|###########|##########
  ......G  célula    =  célula   =  célula  ->  próximo setor
  ######|###########|###########|##########
  ```

  Cada célula tem uma "cruz" livre (linha e coluna centrais) que liga suas passagens e
  garante a conectividade. Os quatro quadrantes em volta da cruz recebem desafios, coletas
  e decoração.
- **Tool-gating:** o gargalo na entrada do Setor N+1 (poça, grade ou porta trancada) só pode
  ser vencido com reagentes que o gerador coloca como **recompensa dos desafios
  secundários do Setor N**. Assim nunca existe um beco sem saída "matemático".
- **Desafios secundários** sorteados com os pesos do GDD: 60% químicos (quartinhos
  trancados), 25% armadilhas, 15% zumbi vigia.
- **Validação por BFS:** cada setor gerado é percorrido "a pé" (obstáculos baixos são
  puláveis, barreiras químicas contam como solucionáveis). Se algo ficar inalcançável, o
  setor é descartado e gerado de novo.
- **Simulação local:** os setores são gerados à frente, mas só N−1, N e N+1 são simulados.
- **Biomas desta versão:** floresta (1) → rodovia (2) → subúrbio (3–4) → industrial (5+),
  **infinito**. Zumbis só a partir do Setor 3.
- **Aviso discreto:** ao cruzar a fronteira, um banner no canto (`SETOR 02 — RODOVIA
  ABANDONADA`) aparece sem pausar.
- **Pontuação:** coleta, reações, sínteses, descobertas, fechaduras e avanço de setor.
  Ações limpas sobem o multiplicador; desperdício o zera (valores em
  [5.8](#58-pontuação)).

**Validação:** jogar 4 ou 5 setores seguidos encontrando sempre os insumos do obstáculo
seguinte.

---

### v0.7-menu-save-audio — Etapa 7: pausa, save e áudio

**Objetivo do Roteiro:** controle de aplicação (pausa, configurações, persistência) e som
de verdade.

**Arquivos criados:**

| Arquivo | Papel |
|---|---|
| `src/ui/pause_menu.py` | Menu ESC e tela de configurações (teclado e mouse). |
| `src/core/save_manager.py` | `Settings` + leitura/escrita atômica de JSON. |
| `src/core/audio.py` | `AudioManager` sobre `pygame.mixer`. |
| `tools/generate_sounds.py` | Sintetizador dos efeitos sonoros (Python puro). |
| `assets/audio/*.wav` | 21 efeitos gerados. |

**Como funciona:**

- **Estado `PAUSED`:** o `dt` deixa de ser aplicado, então a simulação congela de fato.
  Opções: Continuar, Salvar, Carregar, Configurações e Sair.
- **Configurações persistentes** (`saves/settings.json`): volumes Geral, Efeitos e Ambiente;
  tela cheia; sensibilidade do maçarico (0,7–1,5×; abaixo de ~0,65× a fechadura nem chega à
  zona ideal); anel visual de som; recorde.
- **Save:** semente do mundo, posição, vida, armadura, filtro de gás, inventário, caderno,
  pontuação e **o estado dos objetos já mexidos** (itens coletados, portões abertos, poças
  neutralizadas). O mundo não é salvo tile a tile: ele é **regenerado pela semente** e só as
  diferenças são reaplicadas (`SectorWorld.export_state` / `import_state`).
- **Áudio:**
  - os mesmos `SoundEvent` da acústica viram sons reais. Passos variam com o piso;
  - sons do mundo têm atenuação pela distância (inaudíveis além de 900 px) e balanço
    esquerda/direita (600 px para o som ir todo para um lado);
  - dois canais reservados tocam em loop: o **ambiente por bioma** e o **maçarico**;
  - volume final = Geral × Efeitos (ou Geral × Ambiente);
  - *(na v0.9, os loops de ambiente, vento e zumbido, foram trocados por uma trilha musical;
    o slider "Ambiente" virou "Música")*;
  - sem dispositivo de áudio, o gerenciador fica mudo e o jogo segue normalmente.
- **Sons originais:** `generate_sounds.py` cria cada efeito por síntese (ruído, tons,
  filtros passa-baixa/alta, envelopes) e grava WAV 16 bits mono a 22 050 Hz. Nenhum som de
  terceiros, nenhum problema de licença.

**Validação:** fechar, reabrir e carregar restaura o mesmo setor, inventário e pontuação;
os passos soam diferentes na grama e no metal.

---

### v0.8-sprites — Etapa 8: sprites, partículas e checkpoints

**Objetivo do Roteiro:** trocar as primitivas por sprites `.png` **sem alterar a física**.

**Arquivos criados/alterados:**

| Arquivo | Papel |
|---|---|
| `tools/generate_sprites.py` *(novo)* | Desenha todos os sprites com o próprio pygame. |
| `assets/sprites/*.png` *(novo)* | 41 sprites. |
| `src/core/particles.py` *(novo)* | Partículas puramente visuais. |
| `assets/fonts/` *(novo)* | DejaVu Sans Mono (regular e negrito) + licença. |
| `asset_manager.py` | Modo sprite, flash de dano, fonte embutida. |
| `vision.py`, `main.py` | Otimização da visão; checkpoints. |

**Como funciona:**

- **`USE_SPRITES`** em `config.py` (F9 alterna em jogo): troca entre sprites e primitivas.
  Os sprites têm **exatamente o tamanho das primitivas**, e a lógica nunca desenha nada
  diretamente; por isso as hitboxes não mudam.
- **Sprites gerados:** desenhados em 4× e reduzidos com suavização (antialiasing). Sobrevivente
  e zumbi giram conforme o ângulo; pisos têm 3 variações cada; carros ocupam 2 tiles;
  além de paredes, árvores, troncos, armadilhas, ícones das fontes de coleta e vidrarias por
  classe química. Convenção: personagens desenhados olhando para a direita (ângulo 0).
- **Partículas:** nascem dos mesmos `SoundEvent` (reação → bolhas de CO₂ + fumaça; vapor;
  faíscas da armadilha/fechadura; poeira da aterrissagem) e nunca afetam a lógica.
- **Flash vermelho** breve ao levar dano.
- **Checkpoint por setor** (pedido extra): ao entrar num setor novo, uma "foto" da partida é
  guardada. No Game Over, **R** volta a esse checkpoint com a vida cheia e **N** começa do
  zero. O checkpoint também vai para o save.
- **Desempenho:** os obstáculos de visão são filtrados pelo cone antes do raycasting, e as
  camadas translúcidas só são redesenhadas na área que mudou. Pior caso: ~11 ms por quadro a
  1080p, com simulação idêntica nos dois modos.

**Validação:** alternar `USE_SPRITES` mantém a mesma jogabilidade, colisões e 60 FPS.

---

### Depois da v0.8 (commits sem tag)

| Commit | O que fez |
|---|---|
| `eea48b6` | README com instalação, controles, mecânicas e estrutura. |
| `663c7ff` | **Correção:** a bancada e a ficha de análise mostravam só 9 itens. Agora mostram o inventário inteiro, com atalhos 1–9, 0 e Shift+1–9 (o rótulo da tecla e o mapeamento tecla → item saem de uma única função). |

---

### v0.9-campanha — Campanha completa e minigames (em andamento)

**Fora do Roteiro.** As 8 etapas já estavam concluídas; esta versão transforma o protótipo
num jogo com começo, meio e fim. **Ainda não foi commitada nem marcada com tag**: está toda
na cópia de trabalho (22 arquivos alterados, cerca de +2 800/−600 linhas, além de
`src/minigames/`, três telas de interface novas e dezenas de assets).

#### Campanha de 15 setores com vitória

O mapa deixou de ser infinito. São 15 setores fixos em 6 biomas, e o Setor 15 termina num
portão de aço: atravessá-lo leva ao novo estado `VICTORY` (+5 000 pontos).

| Setor | Nome | Bioma | Gargalo na entrada |
|---|---|---|---|
| 1 | Floresta Densa | floresta | — (início) |
| 2 | Rodovia Abandonada | rodovia | poça de ácido (2 mol) |
| 3 | Ruínas Residenciais | subúrbio | grade oxidada |
| 4 | Farmácias do Subúrbio | subúrbio | porta com fechadura térmica |
| 5 | Praça Comercial Saqueada | subúrbio | poça de ácido (2 mol) |
| 6 | Centro Urbano em Escombros | escombros | **portão de aço (termita)** |
| 7 | Hospital Desabado | escombros | grade oxidada (1,5×) |
| 8 | Terminal de Ônibus | escombros | fechadura térmica |
| 9 | Zona Industrial Periférica | industrial | poça de ácido (3 mol) |
| 10 | Fundição Abandonada | industrial | portão de aço |
| 11 | Fábrica de Baterias | industrial | grade oxidada (1,5×) |
| 12 | Pátio de Tanques | industrial | poça de ácido (3 mol) |
| 13 | Complexo Químico | químico | fechadura térmica |
| 14 | Refinaria | químico | portão de aço |
| 15 | Estação de Tratamento — Saída da Zona | químico | poça de ácido (4 mol) |
| fim | — | — | portão de aço de saída → **vitória** |

A base disponível para a poça muda com o bioma, seguindo onde ela seria encontrada:
CaCO₃ (floresta, rodovia, escombros), NaHCO₃ (subúrbio), NaOH (industrial, químico).

#### Construções por bioma e itens no lugar certo

- **Prefabs:** cada bioma tem construções desenhadas como texto em `chunk_gen.PREFABS`
  (acampamento, cabana, posto, casa, farmácia, prédio desabado, ônibus, galpão, silos,
  reator, parque de tanques...). Elas são carimbadas nos quadrantes livres das células.
- **Tiles novos** em `grid_world.py`, cada um com uma regra física própria:

  | Tile | Sólido | Bloqueia visão | Pulável |
  |---|---|---|---|
  | prateleira (`h`), máquina (`m`), silo (`k`) | sim | sim | não |
  | cerca (`f`) | sim | **não** (vê-se através) | não |
  | escombros (`r`), tambor (`b`) | baixo | não | sim |

- **Contexto dos itens** (`ITEM_CONTEXT`): cada reagente só aparece em construções onde faria
  sentido. Kit de cura na farmácia, H₂SO₄ no carro ou nos tambores, pó de alumínio na
  fábrica, vinagre no armário de cozinha.
- **Orçamento de itens:** o gerador só cria o que tem uso. São os reagentes do próximo
  gargalo e dos desafios do setor, **mais uma dose de folga para um erro**, e no máximo um
  kit de síntese (cura 30%, armadura 20%). Nada de itens soltos sem propósito.

#### Portão de aço e termita

- Novo obstáculo `SteelGate`: ácidos diluídos não o atacam; ele bloqueia a visão.
- Cadeia: Fe₂O₃ (tambor de ferrugem) + pó de Al (latas de alumínio) + sinalizador de
  estrada (ignitor) → **carga de termita** na bancada → aplicada no portão:
  `Fe₂O₃ + 2Al → 2Fe + Al₂O₃` (ΔH ≈ −852 kJ/mol), com muita luz e barulho (2,5 s de queima).
- **Itens protegidos** (`keep_on_wrong` em `items.json`): Fe₂O₃, sinalizador, termita e os
  sais raros do teste de chama (nitrato de estrôncio, sulfato de cobre, salitre) não são
  gastos se aplicados por engano; o jogador percebe o erro e guarda o item. O Al tem uma
  dose de folga.

#### Fechadura térmica revisada

O modelo da v0.4 era previsível demais (a zona era sempre a mesma e a temperatura parava na
hora). A revisão:

- **Inércia térmica:** a chama aquece primeiro a superfície; o calor "a caminho" (Q) continua
  entrando depois que o maçarico é desligado (~+40 °C). É preciso soltar **antes** de chegar
  na temperatura desejada.
  ```
  dQ/dt = P·s − r·Q
  dT/dt = r·Q − k·(T − T_amb)      r = 2,0/s   k = 0,06/s (latão maciço, esfria devagar)
  ```
- **Zona ideal sorteada por fechadura:** início entre 170 e 220 °C, largura 30 °C, escondida
  no termômetro até o "clec". A semente vem da posição da porta, então a mesma porta tem a
  mesma fechadura ao recarregar.
- Superaquecimento a 25 °C acima da zona; destrava abaixo de 80 °C (esperando leva ~30 s) ou
  com uma dose de água (−240 °C).
- Girar a chave exige **segurar** o torque por 1,2 s dentro da zona; sair dela no meio faz a
  chave escorregar.

#### Seis minigames de reações (`src/minigames/`)

Todos rodam no novo estado `MINIGAME` (jogador parado, mundo seguindo), exceto a garrafa e a
fumaça, que acontecem no próprio mundo. Cada minigame recebe um `MinigameContext` e um
`MinigameInput` por quadro, aplica seus próprios resultados e sinaliza `done`.

| Minigame | Arquivo | Onde aparece | Química |
|---|---|---|---|
| Titulação | `titration.py` | NaOH ou NaHCO₃ aplicado na poça | Gotejar a base até o indicador universal ficar verde (pH 6–8). Gotas no ar continuam caindo; perto da equivalência a mancha demora a sumir. Passar do ponto com NaOH deixa a poça cáustica (dano). Parar entre pH 6,4 e 7,6 multiplica os pontos por 1,5. |
| Garrafa de CO₂ | `co2_bottle.py` | NaHCO₃ + vinagre na bancada; G no mundo | `NaHCO₃ + CH₃COOH → CH₃COONa + H₂O + CO₂↑`. Segurar G agita, e a pressão segue `p = p_máx·(1 − e^(−t/τ))`. Pressão boa: estoura onde cair e atrai os zumbis. Passar do limite (sorteado por garrafa): estoura na mão. |
| Teste de chama | `flame_test.py` | Prateleira de frascos sem rótulo (exige maçarico) | Na⁺ amarelo, K⁺ lilás, Ca²⁺ laranja, Sr²⁺ carmim, Cu²⁺ verde. A cor só aparece numa chama azul, com a amostra acima do cone; o vidro de cobalto (C) esconde o amarelo do sódio e revela o potássio. |
| Chama do maçarico | `flame.py` | Usado pelo teste de chama e pela decapagem | `2C₄H₁₀ + 13O₂ → 8CO₂ + 10H₂O`. Proporção ar/gás λ: falta de ar = chama amarela, fria, com CO (dano); ar demais = apaga. A vazão oscila e cai (o cartucho esfria), exigindo correção constante. |
| Decapagem | `decapagem.py` | Sucata + 3 H₂SO₄ na bancada | `Fe₂O₃ + 3H₂SO₄ → Fe₂(SO₄)₃ + 3H₂O` a quente: manter a chama azul até a ferrugem soltar. Os reagentes só são gastos ao concluir. |
| Pilha improvisada | `battery.py` | Porta com trava elétrica | Células em série: `E = E°(+) − E°(−)` por copo, somadas. Zn −0,76 V, Fe −0,44 V, Al ≈ −0,5 V (camada de óxido), Cu +0,34 V. Ácidos polarizam (H₂ na placa) e perdem tensão; CuSO₄ (pilha de Daniell) não. Tensão baixa: a bobina só zumbe; alta: queima o fusível. |
| Bomba de fumaça | `smoke_bomb.py` | Salitre + carvão na bancada; F no mundo | `4KNO₃ + 5C → 2K₂CO₃ + 3CO₂ + 2N₂`. A nuvem entra na visão dos zumbis como um obstáculo opaco. |

Todo sal do teste de chama tem uso: Na⁺ → NaHCO₃ e Ca²⁺ → CaCO₃ (bases); K⁺ → salitre
(bomba de fumaça); Sr²⁺ → nitrato de estrôncio (sinalizador:
`3Sr(NO₃)₂ + 10Al → 3SrO + 5Al₂O₃ + 3N₂`); Cu²⁺ → sulfato de cobre (eletrólito sem perda).

#### Novos itens, fontes e receitas

- **10 itens novos:** Al, Fe₂O₃, sinalizador, termita, vinagre, garrafa de CO₂, nitrato de
  estrôncio, sulfato de cobre, salitre e bomba de fumaça (22 no total).
- **4 fontes novas:** latas de alumínio, tambor de ferrugem, kit de sinalização, armário de
  cozinha (14 no total).
- **5 receitas novas:** fusão por termita, carga de termita, garrafa de CO₂, sinalizador
  improvisado e bomba de fumaça (12 no total).
- **Misturas:** 15 combinações da bancada com reação real e sem produto útil (ex.: Al + HCl
  solta H₂; vinagre + CaCO₃ efervesce). Misturas fracas com `"keep": true` só ensinam e não
  gastam nada.

#### Interface

- **Lobby** (`src/ui/main_menu.py`, novo estado `MENU`): Novo jogo, Continuar, Sala de
  testes, Configurações, Manual e Sair. Fundo animado com reagentes flutuando como bolhas
  num béquer.
- **Manual** (`src/ui/manual.py`): três abas (controles, minigames, sobrevivência), acessível
  pelo lobby e pela pausa.
- **Menu de pausa** ganhou Manual e "Menu principal".
- **HUD redesenhado** (`hud.py` reescrito, `widgets.py` novo): o inventário virou uma grade de
  slots com o ícone do objeto real e a quantidade no canto; um cantinho colorido indica a
  classe química; nome, fórmula e descrição ficam no tooltip. `ItemFX` anima o item que
  entra (+N subindo) e o slot que perde uma dose (treme em vermelho). Teclas aparecem como
  keycaps desenhadas. Na ficha de análise, passar o mouse num reagente o encaixa na lacuna
  como prévia.

#### Assets

- **73 sprites** (32 novos): ícones de todos os itens, novas fontes de coleta, tiles de
  prateleira, máquina, silo, cerca, escombros e tambor.
- **22 efeitos sonoros**: 3 novos (`bottle_pop`, `spark_zap`, `thermite`) e 2 removidos
  (`ambient_wind`, `ambient_hum`; o "vento" era ruído com volume ondulando e soava como
  ondas do mar).

#### Trilha sonora: "Cinzas"

O fundo de ruído deu lugar a uma peça musical original, composta e sintetizada por
`tools/generate_music.py` no espírito das trilhas de violão melancólicas de jogos
pós-apocalípticos: pouco som, muito espaço.

- **Instrumentos:** um ronroco/violão de nylon e um violoncelo grave, ambos sintetizados (sem
  amostras externas).
  - Corda pinçada por síntese aditiva: harmônicos agudos morrem antes dos graves, leve
    inarmonicidade, ruído do dedo no ataque.
  - Cada nota soa num **par de cordas levemente desafinado**, tocadas a 4 ms uma da outra,
    como as ordens duplas do ronroco. As cordas graves ganham uma corda oitavada.
  - A melodia tem **deslizes**: a nota nasce um tom abaixo e escorrega.
  - O violoncelo entra devagar, com vibrato lento, só nas partes B e A'.
  - Reverb de convolução estéreo com resposta ao impulso sintética de ~3 s ("sala de pedra
    vazia").
- **Forma:** 63 BPM, Mi menor modal, 32 compassos (~2 min): Intro (4) · A (8) · B (8) · A' (8)
  · Coda (4). O dedilhado é "humanizado" (pequenos desvios de tempo e de força, contratempos
  levemente atrasados).
- **Loop sem emenda:** o gerador renderiza 8 s além do fim e soma essa cauda (notas e reverb
  ainda soando) ao início. A volta do loop não tem corte nem silêncio artificial.
- **Reprodução:** `pygame.mixer.music` (streaming, sem carregar 10 MB na memória). Começa no
  lobby com fade-in de 4 s e segue sem reiniciar entre partidas, inclusive no menu de pausa.
  O volume é Geral × Música × 0,8, um pouco abaixo dos efeitos, porque passos e grunhidos
  são informação de jogo.
- **Faixa própria:** `assets/music/custom.*` tem prioridade (ver [2.5](#25-assets-versionados-e-regeneráveis)).

#### Para fechar a v0.9

1. Playtest da campanha completa (do Setor 1 à vitória), dos 6 minigames, do lobby e do
   save/load no meio de um minigame. Ouvir a trilha no volume padrão, junto com os efeitos.
2. Commit e tag `v0.9-campanha` (o README já lista essa tag).

---

## 5. Arquitetura atual

### 5.1 Mapa dos módulos

```
main.py                    Display (janela/canvas), Game (loop, estados, entrada, save, checkpoints)
config.py                  constantes de física, química, cores, teclas e balanceamento

src/core/
  game_state.py            enum GameState + quais estados simulam e quais travam o jogador
  asset_manager.py         TODO o desenho do mundo: primitivas ou sprites, fonte, flash
  audio.py                 AudioManager (mixer): sons posicionais, maçarico, trilha sonora
  particles.py             partículas visuais disparadas por SoundEvent
  save_manager.py          Settings, save/load atômico em JSON

src/entities/
  player.py                movimento, posturas, pulo, vida/armadura, filtro de gás
  zombie.py                FSM, percepção, A* com puxa-fio
  interactables.py         armadilha, gás, coletas, poça, grade, portão de aço,
                           porta térmica, prateleira de frascos, porta elétrica

src/systems/
  acoustics.py             R_som e a lista de SoundEvent (o "barramento" de eventos)
  vision.py                raycasting (DDA, círculos, slabs) e cone de visão
  chemistry.py             itens, inventário, caderno, receitas, misturas, estequiometria
  lockpick.py              ThermalLock (modelo térmico puro)
  scoring.py               pontos, multiplicador, recorde

src/minigames/
  base.py                  contrato dos minigames + peças visuais comuns
  titration.py  co2_bottle.py  flame.py  flame_test.py  decapagem.py  battery.py  smoke_bomb.py

src/world/
  grid_world.py            base de todo mundo em grade (colisão, visão, navegação)
  test_room.py             sala de testes (--sandbox)
  chunk_gen.py             15 setores procedurais, prefabs, orçamento, BFS, SectorWorld
  camera.py  collision.py

src/ui/
  hud.py                   layout do HUD, bancada, ficha de análise, fechadura
  widgets.py               slots, tooltip, keycaps, animações de item
  pause_menu.py  main_menu.py  manual.py

data/items.json            itens e fontes de coleta
data/recipes.json          alvos (fichas de análise), receitas e misturas
assets/music/theme.wav     trilha sonora (custom.* tem prioridade, fora do Git)
tools/                     geradores de sons, sprites e música
```

### 5.2 Princípios de projeto

1. **Lógica não desenha.** `Player`, `Zombie`, `ThermalLock`, os interagíveis e o mundo só
   guardam estado e regras. O `AssetManager` e o HUD leem esse estado para desenhar. É por
   isso que F9 troca todo o visual sem mudar uma hitbox.
2. **Números em `config.py`, química em JSON.** Balancear o jogo raramente exige mexer em
   lógica.
3. **Um barramento de eventos sonoros.** Todo barulho do jogo (passo, reação, armadilha,
   fechadura, garrafa) vira um `SoundEvent`. Quatro sistemas leem a mesma lista sem se
   conhecer:

   ```mermaid
   flowchart LR
     P[Passos / reações / armadilhas / fechadura / garrafa] --> A[AcousticsSystem<br/>SoundEvent com uid]
     A --> Z[Zumbis: audição]
     A --> S[AudioManager: som real]
     A --> PA[Partículas]
     A --> R[Anel visual de som]
   ```

4. **Sistemas publicam eventos, o jogo reage.** `ThermalLock.events` e os minigames informam
   o que aconteceu; o `Game` converte isso em som, mensagem e pontos.
5. **Mundos intercambiáveis.** A sala de testes e os setores herdam de `GridWorld`; colisão,
   visão e A* funcionam igual nos dois.

### 5.3 Um quadro do jogo

`Game.frame(dt)` faz, nesta ordem:

1. **Entrada** (`handle_events`): teclas e cliques são despachados conforme o estado atual.
2. **Simulação** (`update`), só nos estados simulados:
   1. fechadura (aquecendo/torque) ou minigame aberto;
   2. controles do jogador (vazios se as mãos estão ocupadas) → `player.update`;
   3. cada interagível do mundo (armadilhas, poças reagindo, portões queimando...);
   4. eventos da fechadura → sons e pontos;
   5. garrafa de CO₂ e bombas de fumaça;
   6. passos do jogador → `SoundEvent`;
   7. zumbis (visão + audição + FSM);
   8. sons novos → áudio real; HUD; pontuação; partículas;
   9. progresso de setor (banner, pontos, checkpoint) e vitória;
   10. câmera e alvo de interação mais próximo; morte → `GAMEOVER`.
3. **Desenho** (`draw`), em camadas: piso → interagíveis → cones de visão → paredes e
   construções → anéis de som → zumbis → jogador → garrafa → partículas → fumaça → nuvens
   tóxicas → flash de dano → HUD → painéis (bancada, ficha, fechadura, minigame) → telas de
   fim → pausa → manual.
4. **Apresentação:** o canvas 1280×720 é escalonado para a janela.

### 5.4 Máquina de estados

```mermaid
stateDiagram-v2
    [*] --> MENU: python main.py
    [*] --> PLAYING: --sandbox
    MENU --> PLAYING: Novo jogo / Continuar / Sala de testes
    PLAYING --> CRAFTING: Tab / Q
    CRAFTING --> PLAYING: Tab / Q / Esc
    CRAFTING --> MINIGAME: decapagem
    PLAYING --> ANALYZING: E num obstáculo
    ANALYZING --> PLAYING: aplicou / Esc / dano
    ANALYZING --> MINIGAME: base na poça (titulação)
    PLAYING --> LOCKPICK: E na porta (com maçarico)
    LOCKPICK --> PLAYING: abriu / Esc / dano
    PLAYING --> MINIGAME: frascos sem rótulo / porta elétrica
    MINIGAME --> PLAYING: concluiu / Esc / dano
    MINIGAME --> CRAFTING: fim da decapagem
    PLAYING --> PAUSED: Esc
    PAUSED --> PLAYING: Continuar
    PAUSED --> MENU: Menu principal
    PLAYING --> GAMEOVER: vida = 0
    GAMEOVER --> PLAYING: R (checkpoint) / N (novo jogo)
    PLAYING --> VICTORY: portão de saída
    VICTORY --> PLAYING: N (novo jogo)
```

| Conjunto (em `game_state.py`) | Estados | Efeito |
|---|---|---|
| `SIMULATED_STATES` | PLAYING, CRAFTING, ANALYZING, LOCKPICK, MINIGAME | O mundo avança a cada quadro (zumbis continuam andando com um painel aberto). |
| `FROZEN_PLAYER_STATES` | ANALYZING, LOCKPICK, MINIGAME | Mãos ocupadas: o jogador não anda. |
| demais | MENU, PAUSED, GAMEOVER, VICTORY | A simulação para. |

Levar dano em ANALYZING, LOCKPICK ou MINIGAME fecha o painel na hora, para o jogador poder
fugir.

### 5.5 Contratos entre módulos

**Mundo (`GridWorld`):** as subclasses implementam `tile_at(col, row)`, `floor_at(pos)`,
`interactables`, `trees`, `zombies`, `bounds` e `floor_chunks()`. Em troca recebem colisão
deslizante, `is_opaque` para o raycasting e navegação para o A*.

**Interagível (`Interactable`):**

| Membro | Função |
|---|---|
| `update(dt, player, acoustics)` | Lógica por quadro. |
| `interactive` / `prompt` | Se aceita E e o texto exibido (`[E] Analisar poça`). |
| `edge_distance(point)` | Distância até a borda (decide o alcance de interação). |
| `blocking_rect` | Retângulo sólido, ou `None` (ex.: grade dissolvida). |
| `movement_factor(point)` | Multiplicador de velocidade (a poça atola). |
| `save_state()` / `load_state()` | O que precisa voltar ao carregar um save. |

**Minigame (`src/minigames/base.py`):** recebe um `MinigameContext` (inventário, jogador,
acústica, pontuação, caderno, química, HUD, áudio) e, a cada quadro, um `MinigameInput`
(o que está sendo segurado). Ele mesmo consome itens, emite sons e dá pontos, e marca
`done = True` ao terminar. O jogo chama `close()` exatamente uma vez ao sair (concluído, Esc
ou dano) para ele finalizar o que estiver pela metade.

### 5.6 Formato dos dados

**`data/items.json`**

```json
{
  "items": {
    "H2SO4": { "name": "Ácido sulfúrico diluído", "formula": "H2SO4",
               "class": "acido", "description": "Eletrólito drenado de baterias automotivas." }
  },
  "sources": {
    "bateria": { "name": "Bateria automotiva", "context": "carro", "gives": { "H2SO4": 3 } }
  }
}
```

Classes químicas: `acido`, `base`, `oxidante`, `organico`, `material`, `utensilio`,
`neutro`. Elas definem a cor do cantinho do slot e o ícone de vidraria. Itens preciosos
podem ter `"keep_on_wrong": true`.

**`data/recipes.json`** tem quatro seções (o próprio arquivo traz um bloco `_formato`
explicando cada uma):

| Seção | Conteúdo |
|---|---|
| `targets` | Ficha de análise de cada obstáculo: propriedades, equação com lacuna (`[?]`), mensagem padrão e o que acontece com cada reagente **errado** (`message`, `equation`, `damage`, `sound`). |
| `recipes` | `type: "application"` = aplicada num obstáculo, com `reagents` **por mol do alvo**; `type: "synthesis"` = feita na bancada, com quantidades fixas, `goal`/`hint` para o caderno e `effect` (`heal`, `armor`, `gas_filter` em segundos, ou `item`). |
| `mixtures` | Combinações da bancada que reagem sem produzir nada útil (gastam uma dose de cada; `keep: true` não gasta). |

Exemplo de receita de aplicação:

```json
{
  "id": "neutralizacao_calcario", "type": "application", "target": "acid_puddle",
  "equation": "H2SO4 + CaCO3 → CaSO4 + H2O + CO2↑",
  "reagents": { "CaCO3": 1 }, "sound_radius": 300
}
```

### 5.7 Formato do save

`saves/save_slot1.json` (montado em `Game.build_save`):

| Chave | Conteúdo |
|---|---|
| `mode` | `"sectors"` (campanha) ou `"sandbox"`. |
| `world` | Semente + estado dos objetos já alterados (coletados, abertos, neutralizados, frasco de titulação aberto...). |
| `player` | `pos`, `life`, `armor`, `gas_filter`. |
| `inventory` | `{id do item: quantidade}`. |
| `notebook` | Lista das reações descobertas. |
| `score` | `score`, `multiplier`, `best`. |
| `checkpoint` | A mesma estrutura acima (sem `checkpoint`), tirada no início do setor atual. |

Ao carregar, o jogo regenera o mundo pela semente, reaplica o estado dos objetos e
restaura o resto. Itens que não existem mais em `items.json` são descartados em silêncio,
então saves antigos não quebram.

### 5.8 Pontuação

| Ação | Pontos |
|---|---|
| Reagente coletado | 10 por unidade |
| Obstáculo resolvido por completo / parcialmente | 100 / 30 |
| Síntese | 60 |
| Primeira descoberta de uma reação | 50 |
| Fechadura aberta | 120 (×2 sem superaquecer) |
| Frasco identificado no teste de chama | 40 |
| Titulação precisa (pH 6,4–7,6) | ×1,5 |
| Chegar ao Setor N | 250 × N |
| Vitória | 5 000 |

**Multiplicador de eficiência:** cada ação limpa soma +0,25 (até ×3,0). Desperdício
(reagente errado, mistura perigosa, fechadura travada) volta a ×1,0. O recorde fica em
`settings.json`.

---

## 6. Modelos físico-químicos usados no jogo

| Fenômeno | Modelo | Onde |
|---|---|---|
| Propagação do som | `R = R_base · k_piso · k_postura` | `acoustics.py` |
| Neutralização | `H₂SO₄ + CaCO₃ → CaSO₄ + H₂O + CO₂↑` (1:1); `H₂SO₄ + 2NaHCO₃ → Na₂SO₄ + 2H₂O + 2CO₂↑` (1:2); `H₂SO₄ + 2NaOH → Na₂SO₄ + 2H₂O` (1:2) | `recipes.json`, `titration.py` |
| Curva de pH | pH em função da fração neutralizada; NaHCO₃ quase não passa de pH 8,3 | `titration.py` (`ph_of`) |
| Corrosão da grade | `Fe₂O₃ + 6HCl → 2FeCl₃ + 3H₂O` | `recipes.json` |
| Filtro de gás | `Cl₂ + 2NaOH → NaCl + NaClO + H₂O` (+ adsorção no carvão) | `recipes.json` |
| Dilatação diferencial | `ΔL = L₀·(α_latão − α_aço)·ΔT` | `lockpick.py` |
| Aquecimento com inércia | `dQ/dt = P·s − r·Q`; `dT/dt = r·Q − k·(T − T_amb)` | `lockpick.py` |
| Pressão na garrafa | `p = p_máx·(1 − e^(−t/τ))` | `co2_bottle.py` |
| Combustão do butano | `2C₄H₁₀ + 13O₂ → 8CO₂ + 10H₂O`; λ = ar / ar estequiométrico | `flame.py` |
| Teste de chama | Emissão característica do cátion; vidro de cobalto filtra o Na⁺ | `flame_test.py` |
| Pilha | `E = E°(+) − E°(−)`; células em série somam; polarização por H₂ | `battery.py` |
| Termita | `Fe₂O₃ + 2Al → 2Fe + Al₂O₃`, ΔH ≈ −852 kJ/mol | `recipes.json` |
| Sinalizador | `3Sr(NO₃)₂ + 10Al → 3SrO + 5Al₂O₃ + 3N₂` | `recipes.json` |
| Fumaça | `4KNO₃ + 5C → 2K₂CO₃ + 3CO₂ + 2N₂` | `smoke_bomb.py` |
| Visão | Travessia DDA no grid, raio × círculo, raio × retângulo (slabs) | `vision.py` |

---

## 7. Desvios do GDD e do Roteiro

| Onde | A especificação dizia | O jogo faz | Por quê |
|---|---|---|---|
| Etapa 3 | Baterias fornecem HCl | Baterias fornecem **H₂SO₄**; HCl vem de produtos de limpeza | Bateria automotiva é de chumbo-ácido (H₂SO₄). |
| Etapa 3 | Painel lista as reações possíveis | Equação com lacuna, mistura livre e caderno (v0.4.1) | Pedido durante o desenvolvimento: o jogador deve descobrir a química. |
| Etapa 4 | Zona ideal fixa em 180–240 °C, trava acima de 260 °C | Zona de 30 °C sorteada a partir de 170–220 °C, trava 25 °C acima dela, com inércia térmica (v0.9) | Com a zona fixa e sem inércia, o minigame era decorado depois da primeira vez. |
| Etapa 5 | Zumbi entra "em velocidade alta" | Perseguição a 160 px/s, mais lenta que o jogador andando (180) | Sempre dá para fugir: o foco é furtividade, não combate. |
| Etapa 6 | Mapa infinito, 4 biomas | Infinito na v0.6; campanha de **15 setores com vitória** e **6 biomas** na v0.9 | Dar ao jogo um fim e uma progressão de ambientes. |
| Etapa 7 | Menu ESC: Continuar, Salvar, Configurações, Sair | + Carregar, Manual, Menu principal; lobby (estado `MENU`) | Necessários para carregar o save e para o manual. |
| Etapa 7 | High Score no save | Recorde em `settings.json` (global) e também no save | O recorde não deve sumir ao começar outro jogo. |
| Etapa 8 | — | Checkpoint no início de cada setor | Pedido durante o desenvolvimento. |

---

## 8. Como estender o jogo

| Quero... | Onde mexer |
|---|---|
| **Novo reagente** | `data/items.json` → `items` (nome, fórmula, classe, descrição). Ícone: função `item_icons` em `tools/generate_sprites.py` ou um PNG `assets/sprites/item_<id>.png`. |
| **Nova fonte de coleta** | `items.json` → `sources`; em `chunk_gen.py`, `ITEM_SOURCE` (qual fonte dá o item) e `ITEM_CONTEXT` (em que construções ele aparece). |
| **Nova síntese** | `recipes.json` → `recipes` com `type: "synthesis"`, `reagents`, `effect`, `goal`, `hint`. Nenhum código, se o efeito for `heal`, `armor`, `gas_filter` ou `item`. |
| **Novo erro instrutivo** | `recipes.json` → `targets.<alvo>.wrong.<item>` (mensagem, equação, dano, som). |
| **Nova mistura perigosa** | `recipes.json` → `mixtures`. |
| **Novo obstáculo químico** | Subclasse de `ChemicalBarrier` em `interactables.py` + entrada em `targets` + receitas `application` + desenho no `AssetManager` + uso em `chunk_gen.py` (`_gate_object` ou um desafio). |
| **Nova construção** | `chunk_gen.PREFABS[<bioma>]`: desenho em texto (`#` parede, `h` prateleira, `*` lugar de item...) e as tags de contexto. |
| **Mudar a ordem dos setores** | `chunk_gen.SECTORS` (nome e bioma) e `chunk_gen.GATES` (gargalo e quantidade). |
| **Novo minigame** | Subclasse de `Minigame` em `src/minigames/`, disparada no `Game` com `start_minigame(...)`. |
| **Balanceamento** | `config.py` (física, dano, velocidades, pontos) e as quantidades em `recipes.json`. |
| **Trocar arte ou som** | Substituir o arquivo em `assets/` mantendo o nome. |
| **Trocar a música** | Colocar `assets/music/custom.ogg` (ou .mp3/.wav/.flac), ou mudar a partitura em `tools/generate_music.py` (`CHORDS`, `MELODY_*`, `SECTIONS`) e regerar. |

Depois de alterar os JSON, rode o jogo: a validação na carga aponta referências quebradas
na hora.

---

## 9. Pendências conhecidas

- **A v0.9 não está no Git.** Todo o trabalho da campanha, dos minigames, do lobby e do novo
  HUD está só na cópia de trabalho. Enquanto isso, o README já cita a tag `v0.9-campanha`,
  que ainda não existe. Fechar com playtest → commit → tag.
- **`DEBUG_MODE = True`** no `config.py`: deixa as teclas F3–F9 ativas. Desligar antes de
  distribuir.
- **Sem testes automatizados versionados.** A validação foi feita por playtest a cada etapa.
  O `Game` aceita `save_dir` para testes usarem uma pasta de saves separada, caso uma suíte
  seja criada.
