# ChemScape: Post-Collapse

Jogo de sobrevivência e furtividade top-down em **Python + Pygame**, em que a química
é a ferramenta para avançar. A floresta retomou cidades, rodovias e fábricas. O
jogador coleta reagentes em lugares plausíveis (baterias de carros, farmácias,
escombros de concreto), **descobre** as reações certas e as usa para vencer barreiras:
poças de ácido sulfúrico, grades enferrujadas, nuvens de cloro e fechaduras
emperradas. Tudo isso enquanto evita zumbis que enxergam e ouvem.

Projeto da disciplina de Introdução à Programação (5º semestre).

## Como rodar

Requisitos: **Python 3.10+**.

```bash
git clone https://github.com/Dudu256/ChemRum.git
cd ChemRum
pip install -r requirements.txt
python main.py
```

| Comando | O que faz |
|---|---|
| `python main.py` | Mapa infinito com semente aleatória |
| `python main.py --seed 42` | Mapa infinito reproduzível (a mesma semente gera o mesmo mundo) |
| `python main.py --sandbox` | Sala de testes fixa, útil para experimentar as mecânicas |

O jogo usa uma resolução lógica de 1280×720 escalonada para qualquer monitor,
travada em 60 FPS. Sem placa de som, ele roda em silêncio.

## Controles

| Tecla | Ação |
|---|---|
| WASD / setas | Mover (o mouse define para onde o personagem olha) |
| Shift | Correr: mais rápido e mais barulhento |
| Ctrl / C | Esgueirar: lento e quase silencioso |
| Espaço | Pular obstáculos baixos (o pouso faz barulho) |
| E / clique esquerdo | Coletar, analisar um obstáculo, examinar uma fechadura |
| Tab / Q | Bancada portátil (mistura livre de reagentes) |
| 1–9, Enter | Escolher reagentes; misturar na bancada |
| Esc | Menu de pausa (salvar, carregar, configurações) |
| F11 | Tela cheia |

**Fechadura térmica:** segure Espaço ou o clique esquerdo para aquecer, aperte E ou o
clique direito para aplicar torque e F para jogar água. **Game Over:** R volta ao
checkpoint (início do setor) e N começa um jogo novo.

Teclas de teste (`DEBUG_MODE`): F3 depuração, F5 +armadura, F6 +vida,
F7 maçarico + água, F8 liga/desliga zumbis, F9 alterna sprites/primitivas.

## Como se joga

- **Explorar com cuidado.** Cada passo gera um som de raio
  `R = R_base · k_piso · k_postura`. Grama abafa (0,4), chapa metálica ecoa (2,2), e
  correr multiplica por 1,8. Zumbis investigam o que ouvem.
- **Ficar fora do cone de visão.** Zumbis enxergam num cone de 80° e 320 px, que é
  bloqueado por paredes, árvores e portas. Ao perder você de vista, vão até a última
  posição em que te viram e vasculham a área.
- **Descobrir as reações.** Ao analisar um obstáculo, aparece a equação com uma lacuna,
  por exemplo `H₂SO₄ + [ ? ] → CaSO₄ + H₂O + CO₂↑`. Os produtos são a pista. A
  estequiometria é real: reagente insuficiente gera reação parcial. O reagente errado
  é gasto e produz a consequência química de verdade (água no ácido respinga!).
- **Avançar pelos setores.** O mapa é infinito: floresta → rodovia → subúrbio →
  zona industrial. A entrada de cada setor tem um gargalo, e os reagentes para
  vencê-lo estão nos desafios secundários do setor anterior. Zumbis aparecem a partir
  do Setor 3.
- **Pontuar com eficiência.** Ações limpas aumentam um multiplicador (até ×3), e
  desperdício o zera. O recorde fica salvo.

<details>
<summary><b>Spoiler: reações do jogo</b></summary>

| Obstáculo / síntese | Reação |
|---|---|
| Poça de ácido sulfúrico | H₂SO₄ + CaCO₃ → CaSO₄ + H₂O + CO₂↑ (ou 2NaHCO₃, ou 2NaOH) |
| Grade de ferro oxidada | Fe₂O₃ + 6HCl → 2FeCl₃ + 3H₂O |
| Filtro de gás (atravessar Cl₂) | carvão ativado + NaOH (Cl₂ + 2NaOH → NaCl + NaClO + H₂O) |
| Antisséptico (+1 coração) | etanol + H₂O₂ + extrato vegetal |
| Decapagem de sucata (+1 armadura) | Fe₂O₃ + 3H₂SO₄ → Fe₂(SO₄)₃ + 3H₂O, com maçarico |
| Fechadura emperrada | Dilatação diferencial ΔL = L₀·(α_latão − α_aço)·ΔT: torque entre 180 e 240 °C |

As equações, as consequências de cada erro e as pistas ficam em
[`data/recipes.json`](data/recipes.json), e dá para editar o balanceamento sem mexer no código.
</details>

## Estrutura do projeto

```
main.py                 loop principal (60 FPS), estados, entrada, save/load, áudio
config.py               constantes de física, química, cores, controles
data/                   items.json e recipes.json (itens, receitas, fichas de análise)
src/core/               asset_manager (desenho), audio, particles, save_manager, game_state
src/entities/           player, zombie (FSM + A*), interactables (coletas, barreiras, portas)
src/systems/            chemistry, lockpick, acoustics, vision (raycasting), scoring
src/world/              chunk_gen (setores infinitos), grid_world, test_room, camera, collision
src/ui/                 hud, pause_menu
assets/                 audio/ (.wav), sprites/ (.png), fonts/ (DejaVu Sans Mono)
tools/                  generate_sounds.py e generate_sprites.py (criam os assets)
```

A lógica é separada do desenho: alternar `USE_SPRITES` no `config.py` (ou F9) troca
os sprites pelas primitivas geométricas sem alterar nenhuma colisão.

## Desenvolvimento

O jogo foi construído em 8 etapas incrementais, cada uma com uma tag no Git:

| Tag | Etapa |
|---|---|
| `v0.1-movimento` | Janela adaptativa, posturas, pulo, colisão deslizante, câmera |
| `v0.2-acustica` | Pisos com acústica, vida e armadura, armadilhas e gás |
| `v0.3-quimica` | Coleta, inventário, motor de química, barreiras |
| `v0.4-fechadura` | Fechadura por dilatação térmica |
| `v0.4.1-descoberta` | Química por descoberta (equação com lacuna, mistura livre) |
| `v0.5-zumbis` | Zumbis com FSM, visão por raycasting, furtividade |
| `v0.6-setores` | Mapa infinito por setores, tool-gating, pontuação |
| `v0.7-menu-save-audio` | Menu de pausa, configurações, save/load, áudio |
| `v0.8-sprites` | Sprites, partículas, flash de dano, checkpoints |

## Créditos e licenças

- Código, sons e sprites: originais deste projeto. Os sons e sprites são gerados pelos
  scripts em `tools/`.
- Fonte **DejaVu Sans Mono**: licença livre Bitstream Vera/DejaVu, em
  [`assets/fonts/LICENSE_DEJAVU`](assets/fonts/LICENSE_DEJAVU).
- Feito com [pygame-ce](https://pyga.me/).
