# ChemScape: Post-Collapse

Jogo de sobrevivência e furtividade top-down em **Python + Pygame**, em que a química
é a ferramenta para avançar. A floresta retomou cidades, rodovias e fábricas. O
jogador atravessa **15 setores** até a saída da zona de colapso. No caminho, coleta
reagentes em lugares plausíveis (baterias de carros, farmácias, escombros, galpões
industriais), **descobre** as reações certas e as usa para vencer barreiras: poças de
ácido sulfúrico, grades enferrujadas, nuvens de cloro, fechaduras emperradas e portões
de aço que só cedem à termita. Tudo isso enquanto evita zumbis que enxergam e ouvem.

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
| `python main.py` | Lobby → campanha de 15 setores com semente aleatória |
| `python main.py --seed 42` | Campanha reproduzível (a mesma semente gera o mesmo mundo) |
| `python main.py --sandbox` | Direto na sala de testes fixa (sem lobby), útil para experimentar as mecânicas |

O jogo usa uma resolução lógica de 1280×720 escalonada para qualquer monitor,
travada em 60 FPS. Sem placa de som, ele roda em silêncio.

## Controles

O jogo abre no **lobby**: Novo jogo, Continuar (se houver save), Sala de testes,
Configurações, Manual (controles, minigames e dicas de sobrevivência) e Sair. O manual
também fica no menu de pausa, junto com a opção de voltar ao menu principal.

| Tecla | Ação |
|---|---|
| WASD / setas | Mover (o mouse define para onde o personagem olha) |
| Shift | Correr: mais rápido e mais barulhento |
| Ctrl / C | Esgueirar: lento e quase silencioso |
| Espaço | Pular obstáculos baixos (o pouso faz barulho) |
| E / clique esquerdo | Coletar, analisar um obstáculo, examinar uma fechadura |
| Tab / Q | Bancada de química (mistura livre de reagentes) |
| Clique ou 1–9, 0, Shift+1–9 | Colocar/tirar um item da mistura; aplicar um reagente na ficha de análise |
| Enter / Backspace | Misturar / limpar a mistura (ou os botões MISTURAR e LIMPAR) |
| G (segurar e soltar) | Agitar e arremessar uma garrafa de CO₂ na direção do mouse |
| F | Acender uma bomba de fumaça aos seus pés (os zumbis não enxergam através dela) |
| Esc | Menu de pausa (salvar, carregar, configurações) |
| F11 | Tela cheia |

**Fechadura térmica:** segure Espaço (ou clique esquerdo) para aquecer, **segure** E (ou
clique direito) para girar a chave e aperte F para jogar água. A zona ideal muda de
fechadura para fechadura e só aparece no termômetro depois do "clec"; o calor continua
subindo um pouco depois que você solta o maçarico (inércia térmica). Se superaquecer, a
tranca trava: o latão esfria devagar (~25 s), mas uma dose de água resfria na hora.

**Minigames de reações** (Esc sai de qualquer um):

| Minigame | Onde aparece | Como se joga |
|---|---|---|
| Titulação | Aplicar NaOH ou NaHCO₃ numa poça de ácido | Segure Espaço para gotejar (toque = 1 gota) e pare quando o indicador ficar verde (pH 6–8); E conclui. As gotas no ar continuam caindo, e perto do ponto a mancha de cor demora a sumir. Passar do ponto com NaOH deixa a poça cáustica. |
| Garrafa de CO₂ | NaHCO₃ + vinagre na bancada | Segure G para agitar (a pressão sobe) e solte para arremessar. Com pouca pressão a tampa só chia; no verde ela estoura onde cair e atrai os zumbis; na faixa vermelha pode estourar na sua mão. |
| Teste de chama | Frascos sem rótulo (com maçarico) | W/S (ou a roda) regula o ar até a chama ficar azul; clique num frasco, leve a alça à ponta do cone azul e compare a cor com os íons. C liga o vidro de cobalto, que esconde o amarelo do sódio e revela o lilás do potássio. Todo sal tem uso: Na⁺ e Ca²⁺ são bases; Sr(NO₃)₂ + Al vira sinalizador (ignitor da termita); KNO₃ + carvão vira bomba de fumaça; CuSO₄ é o eletrólito da pilha sem perda de tensão. |
| Chama do maçarico | Decapagem na bancada (sucata + 3 H₂SO₄) | Mantenha a chama azul enquanto o banho de ácido esquenta: o gás oscila e cai, então corrija o ar o tempo todo. Chama amarela mal aquece e solta CO; ar demais apaga (Espaço reacende). |
| Pilha improvisada | Portas com trava elétrica | Clique nas placas para escolher os metais de cada copo, encha os copos com um eletrólito da mochila e ligue (E) quando a tensão estiver na faixa da bobina. Tensão alta queima o fusível. |

**Game Over:** R volta ao checkpoint (início do setor, com a vida cheia) e N começa um jogo novo.

**Inventário:** cada item tem o ícone do objeto real (frasco marrom de água oxigenada,
pó prateado de alumínio, sinalizador vermelho...) e o cantinho colorido do slot indica a
classe química. Passe o mouse sobre qualquer slot para ver nome, fórmula e descrição. Na
ficha de análise, passar o mouse num reagente o encaixa na lacuna da equação como prévia.

Teclas de teste (`DEBUG_MODE`): F3 depuração, F4 kit dos minigames, F5 +armadura, F6 +vida,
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
- **Atravessar os 15 setores.** O mapa é gerado proceduralmente, sem telas de
  carregamento, e passa por seis ambientes:

  | Setores | Ambiente | O que se encontra |
  |---|---|---|
  | 1–2 | Floresta e rodovia | Acampamentos, árvores caídas, engavetamentos, posto abandonado |
  | 3–5 | Subúrbio | Casas, farmácias com prateleiras, quintais cercados |
  | 6–8 | Centro urbano em escombros | Prédios desabados, ônibus, lojas saqueadas |
  | 9–12 | Zona industrial | Galpões com máquinas, silos, tambores químicos, vazamentos |
  | 13–15 | Complexo químico | Passarelas de chapa (barulhentas), reatores, parques de tanques |

  A entrada de cada setor tem um gargalo (poça de ácido, grade, fechadura ou portão de
  aço). Os reagentes para vencê-lo estão nos desafios secundários do setor anterior, e
  os itens aparecem onde fazem sentido: kit de cura na farmácia, ácido na bateria do
  carro, pó de alumínio na fábrica. O gerador só cria o que tem uso: o necessário,
  mais uma dose de folga para um erro. Zumbis aparecem a partir do Setor 3. Ao entrar
  num setor novo, um checkpoint é salvo. O portão de aço no fim do Setor 15 é a saída:
  atravessá-lo é a vitória.
- **Pontuar com eficiência.** Ações limpas aumentam um multiplicador (até ×3), e
  desperdício o zera. O recorde fica salvo.

<details>
<summary><b>Spoiler: reações do jogo</b></summary>

| Obstáculo / síntese | Reação |
|---|---|
| Poça de ácido sulfúrico | H₂SO₄ + CaCO₃ → CaSO₄ + H₂O + CO₂↑ (ou 2NaHCO₃, ou 2NaOH por titulação) |
| Grade de ferro oxidada | Fe₂O₃ + 6HCl → 2FeCl₃ + 3H₂O |
| Filtro de gás (atravessar Cl₂) | carvão ativado + NaOH (Cl₂ + 2NaOH → NaCl + NaClO + H₂O) |
| Antisséptico (+1 coração) | etanol + H₂O₂ + extrato vegetal |
| Decapagem de sucata (+1 armadura) | Fe₂O₃ + 3H₂SO₄ → Fe₂(SO₄)₃ + 3H₂O, a quente (chama azul: 2C₄H₁₀ + 13O₂ → 8CO₂ + 10H₂O) |
| Garrafa de CO₂ (distração) | NaHCO₃ + CH₃COOH → CH₃COONa + H₂O + CO₂↑ |
| Frascos sem rótulo | Teste de chama: Na⁺ amarelo, K⁺ lilás, Ca²⁺ laranja, Sr²⁺ carmim, Cu²⁺ verde |
| Sinalizador improvisado | 3Sr(NO₃)₂ + 10Al → 3SrO + 5Al₂O₃ + 3N₂ |
| Bomba de fumaça | 4KNO₃ + 5C → 2K₂CO₃ + 3CO₂ + 2N₂ |
| Trava elétrica | Pilha: E = E°(+) − E°(−); Zn −0,76 V, Fe −0,44 V, Cu +0,34 V; células em série somam |
| Carga de termita (bancada) | Fe₂O₃ + 2 Al em pó + sinalizador de estrada (ignitor) |
| Portão de aço reforçado | Fe₂O₃ + 2Al → 2Fe + Al₂O₃ (ΔH ≈ −852 kJ/mol): muita luz e barulho |
| Fechadura emperrada | Dilatação diferencial ΔL = L₀·(α_latão − α_aço)·ΔT: torque na zona do "clec" (sorteada entre 170 e 250 °C) |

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
src/minigames/          titulação, garrafa de CO₂, teste de chama, chama do maçarico, decapagem, pilha
src/world/              chunk_gen (15 setores procedurais), grid_world, test_room, camera, collision
src/ui/                 hud, widgets (slots, tooltip, animações), pause_menu, main_menu (lobby), manual
assets/                 audio/ (.wav), music/ (trilha), sprites/ (.png), fonts/ (DejaVu Sans Mono)
tools/                  generate_sounds.py, generate_sprites.py e generate_music.py (criam os assets)
```

A lógica é separada do desenho: alternar `USE_SPRITES` no `config.py` (ou F9) troca
os sprites pelas primitivas geométricas sem alterar nenhuma colisão.

## Desenvolvimento

O jogo foi construído em 8 etapas incrementais, cada uma com uma tag no Git. A
documentação completa de cada versão, da arquitetura e da implantação está em
[`docs/DOCUMENTACAO.md`](docs/DOCUMENTACAO.md).

| Tag | Etapa |
|---|---|
| `v0.1-movimento` | Janela adaptativa, posturas, pulo, colisão deslizante, câmera |
| `v0.2-acustica` | Pisos com acústica, vida e armadura, armadilhas e gás |
| `v0.3-quimica` | Coleta, inventário, motor de química, barreiras |
| `v0.4-fechadura` | Fechadura por dilatação térmica |
| `v0.4.1-descoberta` | Química por descoberta (equação com lacuna, mistura livre) |
| `v0.5-zumbis` | Zumbis com FSM, visão por raycasting, furtividade |
| `v0.6-setores` | Mapa por setores (infinito nesta versão), tool-gating, pontuação |
| `v0.7-menu-save-audio` | Menu de pausa, configurações, save/load, áudio |
| `v0.8-sprites` | Sprites, partículas, flash de dano, checkpoints |
| `v0.9-campanha` | Campanha de 15 setores com vitória, construções por bioma, termita, orçamento de itens |

## Créditos e licenças

- Código, sons, sprites e trilha sonora: originais deste projeto, gerados pelos scripts em
  `tools/`. A trilha ("Cinzas", ronroco e violoncelo) sai de `tools/generate_music.py`. Para
  ouvir outra música na sua máquina, coloque-a em `assets/music/custom.ogg` (ou .mp3/.wav);
  esse arquivo fica fora do Git.
- Fonte **DejaVu Sans Mono**: licença livre Bitstream Vera/DejaVu, em
  [`assets/fonts/LICENSE_DEJAVU`](assets/fonts/LICENSE_DEJAVU).
- Feito com [pygame-ce](https://pyga.me/).
