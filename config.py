"""Constantes globais do ChemScape: Post-Collapse.

Todos os números de balanceamento ficam aqui para que possam ser ajustados
sem mexer na lógica do jogo. Os valores seguem o GDD (seções 6 e 7) e o
Roteiro de Implantação (Etapa 1).
"""
import pygame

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
COLOR_WALL_EDGE = (95, 100, 106)
COLOR_LOW_OBSTACLE = (92, 84, 70)      # entulho/troncos baixos (puláveis)
COLOR_LOW_OBSTACLE_EDGE = (120, 110, 92)
COLOR_SHADOW = (0, 0, 0, 90)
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
KEY_QUIT = pygame.K_ESCAPE  # provisório: vira o Menu de Pausa na Etapa 7
