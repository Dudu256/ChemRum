"""Constantes globais do ChemScape: Post-Collapse.

Todos os números de balanceamento ficam aqui para que possam ser ajustados
sem mexer na lógica do jogo. Os valores seguem o GDD (seções 6 e 7) e o
Roteiro de Implantação (Etapa 1).
"""
from pathlib import Path

import pygame

# ---------------------------------------------------------------------------
# Caminhos
# ---------------------------------------------------------------------------
BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
ITEMS_FILE = DATA_DIR / "items.json"
RECIPES_FILE = DATA_DIR / "recipes.json"
SAVE_DIR = BASE_DIR / "saves"
AUDIO_DIR = BASE_DIR / "assets" / "audio"
MUSIC_DIR = BASE_DIR / "assets" / "music"
MUSIC_FILE = MUSIC_DIR / "theme.wav"   # trilha original (tools/generate_music.py); custom.* tem prioridade
SPRITES_DIR = BASE_DIR / "assets" / "sprites"
FONT_FILE = BASE_DIR / "assets" / "fonts" / "DejaVuSansMono.ttf"
FONT_BOLD_FILE = BASE_DIR / "assets" / "fonts" / "DejaVuSansMono-Bold.ttf"

# ---------------------------------------------------------------------------
# Visual (Etapa 8): sprites .png ou primitivas geométricas da Fase 1
# ---------------------------------------------------------------------------
USE_SPRITES = True

# ---------------------------------------------------------------------------
# Áudio (Etapa 7)
# ---------------------------------------------------------------------------
AUDIO_RATE = 22050
AUDIO_CHANNELS = 24
SOUND_MAX_DISTANCE = 900.0   # px: além disso um som do mundo não é ouvido pelo jogador
SOUND_PAN_DISTANCE = 600.0   # px de deslocamento lateral para o som ir todo para um lado
MUSIC_GAIN = 0.8             # a trilha fica um pouco abaixo dos efeitos (passos e zumbis são informação)
MUSIC_FADE_IN_MS = 4000      # a música entra devagar ao abrir o jogo
# Abaixo de ~0,65x o equilíbrio térmico (T_amb + P·s/k) nem chega aos 180 °C da zona ideal.
TORCH_SENSITIVITY_RANGE = (0.7, 1.5)

# ---------------------------------------------------------------------------
# Janela e resolução lógica (GDD §6 — Resolução Adaptativa)
# ---------------------------------------------------------------------------
WINDOW_TITLE = "ChemScape: Post-Collapse"
VIRTUAL_WIDTH = 1280          # toda a física/colisão roda neste canvas fixo
VIRTUAL_HEIGHT = 720
WINDOW_SCREEN_FRACTION = 0.85  # fração do monitor ocupada pela janela inicial
SMOOTH_SCALING = True          # suaviza a ampliação do canvas para a janela

# ---------------------------------------------------------------------------
# Tempo (GDD §6 — Taxa de Quadros)
# ---------------------------------------------------------------------------
FPS = 60
MAX_DT = 1 / 20  # limita o dt após travadas (evita atravessar paredes)

# ---------------------------------------------------------------------------
# Depuração (Roteiro — Boas Práticas nº 2)
# ---------------------------------------------------------------------------
DEBUG_MODE = True  # habilita a tecla F3 (hitboxes, dados do jogador, FPS)

# ---------------------------------------------------------------------------
# Mundo
# ---------------------------------------------------------------------------
TILE_SIZE = 48  # grid das paredes/ruínas (GDD §6)

# ---------------------------------------------------------------------------
# Jogador (GDD §6 e Roteiro Etapa 1)
# ---------------------------------------------------------------------------
PLAYER_RADIUS = 16
PLAYER_BASE_SPEED = 180.0     # px/s caminhando
PLAYER_ACCELERATION = 14.0    # rapidez (1/s) com que a velocidade atinge o alvo

SPEED_MULT_WALK = 1.0
SPEED_MULT_RUN = 1.6
SPEED_MULT_SNEAK = 0.5

JUMP_DURATION = 0.5    # s no ar (passa sobre obstáculos baixos)
JUMP_HEIGHT = 14       # px — apenas visual (sombra/escala)
JUMP_COOLDOWN = 0.15   # s após aterrissar antes de novo pulo

# ---------------------------------------------------------------------------
# Vida e armadura (GDD §3 e Roteiro Etapa 2)
# ---------------------------------------------------------------------------
PLAYER_MAX_LIFE = 5.0       # unidades discretas (corações)
PLAYER_MAX_ARMOR = 3.0      # placas de armadura
PLAYER_START_ARMOR = 0.0    # começa sem armadura (tecla de teste F5 adiciona)
INVULNERABILITY_TIME = 1.0  # s de i-frames após sofrer dano

# ---------------------------------------------------------------------------
# Pisos e acústica (GDD §5 — R_som = R_base · k_piso · k_postura)
# ---------------------------------------------------------------------------
SOUND_BASE_RADIUS = 120.0   # R_base em px virtuais

FLOOR_TYPES = {
    "grass":    {"label": "Grama Alta",     "k": 0.4, "color": (50, 82, 44)},
    "dirt":     {"label": "Terra Batida",   "k": 0.8, "color": (88, 70, 52)},
    "concrete": {"label": "Concreto",       "k": 1.3, "color": (42, 44, 46)},
    "metal":    {"label": "Chapa Metálica", "k": 2.2, "color": (84, 96, 108)},
}
DEFAULT_FLOOR = "concrete"

SOUND_K_SNEAK = 0.4
SOUND_K_WALK = 1.0
SOUND_K_RUN = 1.8
SOUND_K_JUMP = 2.0  # aplicado na aterrissagem do pulo

# Distância percorrida (px) entre dois passos, por postura.
STRIDE_SNEAK = 30.0
STRIDE_WALK = 44.0
STRIDE_RUN = 60.0

SOUND_RING_DURATION = 0.6  # s que o anel leva para expandir e sumir

# ---------------------------------------------------------------------------
# Perigos da sala de testes (GDD §3)
# ---------------------------------------------------------------------------
BEAR_TRAP_RADIUS = 14
BEAR_TRAP_DAMAGE = 1.0            # dano físico: consome armadura primeiro
BEAR_TRAP_SOUND_RADIUS = 260.0    # estalo metálico ao disparar
TOXIC_CLOUD_MIN_RADIUS = 40
TOXIC_CLOUD_MAX_RADIUS = 80
TOXIC_DAMAGE = 0.5                # dano químico leve: ignora armadura

# ---------------------------------------------------------------------------
# Química, coleta e barreiras (GDD §2 e Roteiro Etapa 3)
# ---------------------------------------------------------------------------
REAGENT_RADIUS = 12               # hexágono dos pontos de coleta (GDD §6)
INTERACT_RANGE = 28               # px entre a borda do jogador e a do objeto
ACID_DAMAGE = 1.0                 # piso corrosivo: dano químico por tick de i-frames
ACID_SLOW = 0.5                   # multiplicador de velocidade dentro da poça
EFFERVESCENCE_TIME = 1.5          # s de borbulhamento ao neutralizar
CORROSION_TIME = 3.0              # s até a grade ceder ("após alguns segundos")
THERMITE_BURN_TIME = 2.5          # s de queima até o portão de aço ceder
MESSAGE_DURATION = 4.5            # s que um aviso fica na tela (explicações químicas são longas)
MAX_MESSAGES = 3
GAS_FILTER_MAX_TIME = 60.0        # s máximos acumulados de filtro de gás
PUDDLE_MIN_RADIUS = 30            # raio mínimo de uma poça parcialmente neutralizada
PARTIAL_REACTION_FLASH = 1.0      # s de efervescência numa neutralização parcial

# ---------------------------------------------------------------------------
# Fechadura térmica (GDD §2 "Desafio Detetive" e Roteiro Etapa 4)
# ---------------------------------------------------------------------------
ALPHA_BRASS = 19e-6         # K^-1 — corpo externo de latão
ALPHA_STEEL = 11e-6         # K^-1 — pinos internos de aço endurecido
LOCK_CYLINDER_MM = 12.0     # diâmetro do cilindro (L0) usado no cálculo da folga
LOCK_AMBIENT_TEMP = 25.0    # °C
LOCK_HEAT_RATE = 85.0       # °C/s entregues pelo maçarico
TORCH_SENSITIVITY = 1.0     # multiplicador (vira opção de Configurações na Etapa 7)
LOCK_HEAT_LAG = 2.0         # 1/s — inércia térmica: o calor da chama chega ao latão com atraso (~+40 °C depois de soltar)
LOCK_COOLING_K = 0.06       # 1/s — resfriamento de Newton, lento (latão maciço): dT/dt = -k (T - T_amb)
LOCK_WINDOW_START_RANGE = (170.0, 220.0)  # °C — início da zona ideal, sorteado por fechadura (óxido diferente)
LOCK_WINDOW_WIDTH = 30.0    # °C — largura da zona ideal ("clec" ao entrar nela subindo)
LOCK_OVERHEAT_MARGIN = 25.0 # °C acima da zona: as molas destemperam e a tranca trava
LOCK_UNJAM_TEMP = 80.0      # °C — temperatura para destravar (esperando leva ~30 s; uma dose de água resolve)
LOCK_WATER_COOLING = 240.0  # °C removidos por uma dose de água
LOCK_TURN_TIME = 1.2        # s segurando o torque dentro da zona para a chave girar
LOCK_TORQUE_COOLDOWN = 1.2  # s de espera depois que a chave escorrega
LOCK_OPEN_CELEBRATION = 1.0 # s mostrando a fechadura aberta antes de fechar o minigame
LOCK_CLEC_FLASH = 0.5       # s do pulso visual do "clec"
LOCK_SOUND_CLEC = 90.0      # raios dos sons emitidos pela fechadura (px)
LOCK_SOUND_SLIP = 150.0
LOCK_SOUND_JAM = 200.0
LOCK_SOUND_OPEN = 130.0

# Minigames de reações (src/minigames/)
TITRATION_CAUSTIC_DAMAGE = 0.5   # titulação: passar muito do ponto com NaOH respinga solução cáustica
SCORE_TITRATION_PRECISE = 1.5    # multiplicador por parar com pH entre 6,4 e 7,6
CO2_HAND_BURST_DAMAGE = 0.5      # garrafa de CO2 estourando na mão (estilhaços: dano físico)
CO_DAMAGE = 0.5                  # chama amarela por muito tempo: monóxido de carbono
SCORE_FLAME_TEST = 40            # frasco identificado corretamente no teste de chama
BATTERY_FUSE_SOUND = 220.0       # faísca do fusível queimando (px)
BATTERY_OPEN_SOUND = 110.0       # bobina puxando o ferrolho
SMOKE_SOUND_RADIUS = 80.0        # chiado da bomba de fumaça acendendo

# ---------------------------------------------------------------------------
# Zumbis, visão e furtividade (GDD §5 e Roteiro Etapa 5)
# ---------------------------------------------------------------------------
ZOMBIE_RADIUS = 14              # hitbox circular (triângulo com base de 28 px)
ZOMBIE_FOV_DEG = 80.0           # cone de visão
ZOMBIE_VIEW_RANGE = 320.0       # alcance da visão em px virtuais
ZOMBIE_CONE_RAYS = 41           # raios usados para desenhar o cone (pontos cegos)
ZOMBIE_PROXIMITY_SENSE = 40.0   # encostar por trás também é percebido (px entre centros)
GRASS_SNEAK_VISIBILITY = 0.5    # agachado na grama alta: visto só a metade da distância
ZOMBIE_SPEED_PATROL = 50.0      # px/s
ZOMBIE_SPEED_SUSPICIOUS = 75.0
ZOMBIE_SPEED_SEARCH = 95.0
ZOMBIE_SPEED_CHASE = 160.0      # mais lento que o jogador andando (180): dá para fugir
ZOMBIE_TURN_RATE = 200.0        # graus/s
ZOMBIE_TURN_RATE_CHASE = 420.0
ZOMBIE_REACTION_TIME = 0.6      # s virando para o som antes de ir investigar
ZOMBIE_LOOK_AROUND_TIME = 2.5   # s olhando em volta ao chegar num ponto suspeito
ZOMBIE_PATROL_PAUSE = 1.2       # s parado em cada ponto da rota
ZOMBIE_SEARCH_POINTS = 3        # pontos vasculhados ao redor da última posição vista
ZOMBIE_SEARCH_RADIUS = 3        # em tiles
ZOMBIE_ATTACK_DAMAGE = 1.0      # dano físico (armadura absorve primeiro)
ZOMBIE_ATTACK_REACH = 8.0       # px além do contato
ZOMBIE_STUCK_TIME = 2.0         # s sem progresso antes de recalcular o caminho

TREE_COLOR = (24, 50, 28)       # Verde Escuro (GDD §6), contrasta com a grama alta
TREE_EDGE = (12, 28, 15)
TREE_TRUNK = (70, 52, 36)

# ---------------------------------------------------------------------------
# Mapa infinito por setores (GDD §4 e Roteiro Etapa 6)
# ---------------------------------------------------------------------------
WORLD_SEED = None          # None = semente aleatória a cada partida (salva na Etapa 7)
SECTOR_COLS = 42           # 6 da faixa do portão + 3 células de 12
SECTOR_ROWS = 24           # 2 células de 12
SECTOR_GATE_STRIP = 6      # colunas da faixa de entrada (onde fica o gargalo)
SECTOR_CELL = 12
SECTOR_MAIN_ROW = 6        # linha do corredor que liga um setor ao próximo
MAX_SECTORS = 15           # campanha: o Setor 15 termina no portão de saída (vitória)
ZOMBIES_FROM_SECTOR = 3    # zumbis só a partir do Setor 3
MAX_ROAMING_ZOMBIES = 4
SECTOR_BANNER_TIME = 4.5   # s do aviso discreto de setor

# Distribuição dos desafios secundários (GDD §4: 60% química, 25% armadilhas, 15% zumbis)
CHALLENGE_WEIGHTS = {"chemical": 60, "traps": 25, "zombie": 15}

# ---------------------------------------------------------------------------
# Pontuação (GDD §4)
# ---------------------------------------------------------------------------
SCORE_PER_REAGENT = 10          # por unidade coletada
SCORE_REACTION_COMPLETE = 100   # obstáculo neutralizado/dissolvido por completo
SCORE_REACTION_PARTIAL = 30
SCORE_SYNTHESIS = 60
SCORE_DISCOVERY = 50            # primeira vez que uma reação entra no caderno
SCORE_UNLOCK = 120              # fechadura térmica aberta
SCORE_UNLOCK_NO_OVERHEAT = 2.0  # multiplicador por abrir sem superaquecer
SCORE_PER_SECTOR = 250          # x número do setor alcançado
SCORE_VICTORY = 5000            # escapar da zona (fim do Setor 15)
EFFICIENCY_STEP = 0.25          # +0,25 no multiplicador a cada ação limpa
EFFICIENCY_MAX = 3.0            # desperdício (reagente errado, mistura perigosa, trava) zera para 1,0

# ---------------------------------------------------------------------------
# Câmera
# ---------------------------------------------------------------------------
CAMERA_SMOOTHING = 8.0  # quanto maior, mais rápido a câmera alcança o jogador

# ---------------------------------------------------------------------------
# Cores das primitivas (GDD §6 — Fase 1)
# ---------------------------------------------------------------------------
COLOR_LETTERBOX = (0, 0, 0)
COLOR_FLOOR = (38, 42, 40)
COLOR_FLOOR_GRID = (46, 51, 49)
COLOR_PLAYER = (45, 130, 220)          # Azul Cobalto
COLOR_PLAYER_DIRECTION = (230, 240, 255)
COLOR_WALL = (70, 75, 80)              # Cinza Ardósia
COLOR_WALL_EDGE = (105, 110, 116)      # luz no topo do bloco
COLOR_WALL_OUTLINE = (28, 30, 33)
COLOR_CAR = (96, 62, 48)               # carcaça de carro enferrujado (sólido, opaco)
COLOR_CAR_GLASS = (60, 72, 80)
COLOR_LOW_OBSTACLE = (92, 84, 70)      # entulho/troncos baixos (puláveis)
COLOR_LOW_OBSTACLE_EDGE = (120, 110, 92)
COLOR_SHADOW = (0, 0, 0, 90)
COLOR_TOXIC = (120, 255, 60)           # Verde Neon (zona tóxica)
COLOR_BEAR_TRAP = (150, 150, 145)
COLOR_BEAR_TRAP_SPRUNG = (110, 60, 55)
COLOR_SOUND_RING = (220, 230, 255)
COLOR_HEART = (220, 50, 60)
COLOR_HEART_EMPTY = (60, 30, 34)
COLOR_ARMOR = (175, 185, 200)
COLOR_ARMOR_EMPTY = (50, 55, 62)
COLOR_ICON_OUTLINE = (15, 15, 18)
COLOR_GAMEOVER_TEXT = (230, 70, 70)
# Hexágonos de reagentes por classe (GDD §6: Ciano / Âmbar)
REAGENT_CLASS_COLORS = {
    "acido": (255, 176, 40),       # âmbar
    "oxidante": (255, 176, 40),
    "base": (60, 220, 230),        # ciano
    "organico": (60, 220, 230),
    "material": (165, 160, 150),
    "utensilio": (235, 235, 235),
    "neutro": (110, 170, 255),     # água
}
COLOR_ZOMBIE = (85, 140, 70)          # Verde Musgo (GDD §6)
COLOR_ZOMBIE_EDGE = (40, 70, 34)
COLOR_CONE_PATROL = (235, 235, 190)
COLOR_CONE_SUSPICIOUS = (255, 170, 60)
COLOR_CONE_CHASE = (255, 60, 50)
COLOR_BRASS = (200, 160, 60)
COLOR_STEEL = (150, 155, 165)
COLOR_HOT = (255, 90, 30)
COLOR_DOOR = (95, 80, 62)
COLOR_DOOR_EDGE = (60, 50, 40)
COLOR_TEMP_COLD = (70, 130, 220)
COLOR_TEMP_IDEAL = (90, 210, 110)
COLOR_TEMP_WARN = (240, 170, 50)
COLOR_TEMP_DANGER = (230, 60, 50)
COLOR_ACID_NEUTRALIZED = (205, 205, 195)   # resíduo de CaSO4
COLOR_RUST = (150, 82, 44)
COLOR_RUST_DARK = (90, 50, 30)
COLOR_FECL3 = (200, 170, 60)               # escorrido amarelado de FeCl3
COLOR_UI_PANEL = (18, 22, 26, 225)
COLOR_UI_BORDER = (80, 140, 150)
COLOR_UI_TEXT = (225, 230, 235)
COLOR_UI_MUTED = (130, 138, 145)
COLOR_UI_OK = (110, 220, 120)
COLOR_UI_BAD = (235, 100, 90)
COLOR_UI_HIGHLIGHT = (255, 210, 90)
COLOR_DEBUG = (255, 70, 70)
COLOR_DEBUG_NEAR = (255, 200, 60)
COLOR_DEBUG_TEXT = (230, 230, 230)

# ---------------------------------------------------------------------------
# Controles (GDD §7)
# ---------------------------------------------------------------------------
KEYS_UP = (pygame.K_w, pygame.K_UP)
KEYS_DOWN = (pygame.K_s, pygame.K_DOWN)
KEYS_LEFT = (pygame.K_a, pygame.K_LEFT)
KEYS_RIGHT = (pygame.K_d, pygame.K_RIGHT)
KEYS_RUN = (pygame.K_LSHIFT, pygame.K_RSHIFT)
KEYS_SNEAK = (pygame.K_LCTRL, pygame.K_RCTRL, pygame.K_c)
KEY_JUMP = pygame.K_SPACE
KEY_DEBUG = pygame.K_F3
KEY_FULLSCREEN = pygame.K_F11
KEY_PAUSE = pygame.K_ESCAPE  # menu de pausa (fecha painéis abertos primeiro)
KEY_RESTART = pygame.K_r    # Game Over: volta ao checkpoint (início do setor)
KEY_NEW_GAME = pygame.K_n   # Game Over: novo jogo do zero
KEYS_INTERACT = (pygame.K_e,)                  # + clique esquerdo
KEYS_CRAFT_PANEL = (pygame.K_TAB, pygame.K_q)  # bancada portátil (mistura livre)
KEYS_BENCH_MIX = (pygame.K_RETURN, pygame.K_KP_ENTER)
KEY_BENCH_CLEAR = pygame.K_BACKSPACE

# Minigame da fechadura: segurar Espaço/clique esquerdo aquece,
# E/clique direito aplica torque, F joga água, Esc/Tab/Q sai.
KEY_LOCK_HEAT = pygame.K_SPACE
KEYS_LOCK_TORQUE = (pygame.K_e,)
KEY_LOCK_WATER = pygame.K_f
KEY_THROW = pygame.K_g           # garrafa de CO2: segurar agita, soltar arremessa
KEY_SMOKE = pygame.K_f           # bomba de fumaça: acende e larga aos pés
KEYS_LOCK_EXIT = (pygame.K_ESCAPE, pygame.K_TAB, pygame.K_q)

# Teclas de teste (somente com DEBUG_MODE = True)
KEY_DEBUG_ADD_ARMOR = pygame.K_F5
KEY_DEBUG_HEAL = pygame.K_F6
KEY_DEBUG_LOCK_KIT = pygame.K_F7   # maçarico + 2 doses de água
KEY_DEBUG_MINIGAME_KIT = pygame.K_F4   # itens para testar os minigames de reações
KEY_DEBUG_ZOMBIES = pygame.K_F8    # liga/desliga os zumbis (testar o resto em paz)
KEY_DEBUG_SPRITES = pygame.K_F9    # alterna sprites <-> primitivas (validação da Etapa 8)
