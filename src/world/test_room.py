"""Sala de testes estática (sandbox) das Etapas 1 a 5.

Na Etapa 6 o jogo passou a usar o mapa infinito por setores
(chunk_gen.py). A sala continua disponível com `python main.py --sandbox`
para testar mecânicas isoladas, e é usada pelos testes automáticos.
Colisão, visão e navegação vêm da base comum GridWorld.

Legenda do mapa:
    #  parede (bloqueia sempre)
    o  obstáculo baixo (bloqueia andando; pode ser pulado com Espaço)
    .  chão livre
    P  posição inicial do jogador

Cadeia de desafios das Etapas 3 e 4 (mini tool-gating):
    escombros (CaCO3), bancada (NaHCO3) ou desentupidor (NaOH)
    -> neutraliza a poça de H2SO4
    -> farmácia com produtos de limpeza (HCl) -> dissolve a grade oxidada
    -> sucata + maçarico -> decapagem com H2SO4 da bateria = +1 armadura
    -> maçarico abre a porta do cofre (fechadura térmica) -> mais sucata
       e outra bateria = segunda placa de armadura
    Paralelo: carvão ativado + NaOH = filtro de gás -> HCl extra dentro da
    nuvem de cloro.
    Minigames: NaOH/NaHCO3 na poça abre a titulação; vinagre (armário de
    cozinha) + NaHCO3 = garrafa de CO2 (G); frascos sem rótulo = teste de
    chama; a salinha de cima (porta elétrica) abre com uma pilha.
"""
import pygame

import config
from src.entities.interactables import (
    AcidPuddle, BearTrap, CollectionPoint, ElectricDoor, LockedDoor, RustedGrate, ToxicCloud, UnlabeledShelf,
)
from src.entities.zombie import Zombie
from src.systems.chemistry import ItemDatabase
from src.world.grid_world import FLOOR, LOW_OBSTACLE, SPAWN, WALL, GridWorld  # noqa: F401 (reexportados)

ROOM_LAYOUT = [
    "########################################",
    "#......................#......#........#",
    "#..P...................#......#........#",
    "#......................#......#........#",
    "#.....####.............#......#........#",
    "#.....####.............###.#######.#####",
    "#......................................#",
    "#......................................#",
    "#.............#........#...............#",
    "#.............#........#.....#.........#",
    "#.............#........#.....#.........#",
    "#.........#####........#.....#.........#",
    "#......................#...............#",
    "#......................#....######.....#",
    "#......................#...............#",
    "#......................................#",
    "#oooooooooooooooooooooooooooooooooooooo#",
    "#......................................#",
    "#...##.....##.....##.....##............#",
    "#......................................#",
    "#..............................#########",
    "#.....#########..........#######.......#",
    "#.....#.......#........................#",
    "#.....####.####..........#######.......#",
    "#..............................#.......#",
    "########################################",
]

# Matriz de pisos (Roteiro Etapa 2): zonas em tiles (piso, coluna, linha,
# largura, altura), aplicadas em ordem sobre o piso padrão (concreto).
FLOOR_ZONES = [
    ("dirt", 1, 1, 11, 7),       # área inicial: terra batida
    ("grass", 12, 1, 11, 7),     # grama alta (com armadilhas escondidas)
    ("metal", 12, 8, 11, 8),     # chapas metálicas
    ("metal", 24, 14, 15, 2),    # faixa de chapas na área da direita
    ("metal", 31, 1, 8, 4),      # depósito trancado pela grade
    ("grass", 1, 17, 38, 8),     # área de baixo: grama alta
    ("dirt", 1, 19, 38, 2),      # trilha de terra cortando a grama
    ("concrete", 25, 21, 14, 4), # corredor da poça e farmácia
    ("concrete", 7, 22, 7, 1),   # cofre trancado pela porta térmica
]

# Perigos (centro em tiles; podem ter frações).
BEAR_TRAPS = [(16.5, 3.5), (20.5, 6.5), (8.5, 17.5), (22.5, 23.5), (30.5, 17.5)]
TOXIC_CLOUDS = [((5.5, 13.5), 55), ((35.5, 11.5), 60)]  # (centro, raio em px)

# Pontos de coleta contextuais (id da fonte em items.json, centro em tiles).
COLLECTION_POINTS = [
    ("escombros", (8.5, 2.5)),
    ("escombros", (4.5, 10.5)),
    ("babosa", (13.5, 5.5)),
    ("babosa", (5.5, 23.5)),
    ("bateria", (20.5, 9.5)),
    ("bancada_farmacia", (36.5, 7.5)),
    ("produtos_limpeza", (34.5, 21.5)),   # dentro da farmácia (atrás da poça)
    ("produtos_limpeza", (36.5, 23.5)),
    ("sucata_metalica", (32.5, 2.5)),     # dentro do depósito (atrás da grade)
    ("caixa_ferramentas", (37.5, 2.5)),
    ("galao_agua", (2.5, 21.5)),          # água para resfriar a fechadura
    ("fogueira_apagada", (2.5, 9.5)),     # carvão ativado (filtro de gás)
    ("desentupidor", (9.5, 13.5)),        # NaOH (filtro de gás ou neutralização)
    ("produtos_limpeza", (35.5, 11.5)),   # no centro da nuvem de cloro: exige filtro
    ("sucata_metalica", (8.5, 22.5)),     # dentro do cofre (atrás da porta térmica)
    ("bateria", (12.5, 22.5)),
    ("armario_cozinha", (6.5, 6.5)),       # vinagre: garrafa de CO2 e eletrólito da pilha
    ("desentupidor", (27.5, 2.5)),        # dentro da salinha da porta elétrica
]

# Minigames: frascos sem rótulo (teste de chama) e portas com trava elétrica (pilha).
UNLABELED_SHELVES = [(20.5, 12.5)]
ELECTRIC_DOORS = [(26, 5)]

# Barreiras químicas: (centro em tiles, raio px, mols de H2SO4) e (tile, mols de Fe2O3).
ACID_PUDDLES = [((28.5, 22.5), 80, 2)]
RUSTED_GRATES = [((34, 5), 1)]

# Portas com fechadura térmica (tile).
LOCKED_DOORS = [(10, 23)]

# Árvores (centro em tiles, raio do tronco em px): bloqueiam passagem e visão.
TREES = [((14.5, 2.5), 18), ((18.5, 4.5), 20), ((21.5, 2.0), 16), ((16.5, 22.5), 18), ((28.5, 18.5), 17)]

# Zumbis patrulheiros: rota de pontos em tiles (o primeiro ponto é o nascimento).
ZOMBIES = [
    [(13.5, 9.5), (21.5, 9.5), (21.5, 14.5), (13.5, 14.5)],   # área das chapas metálicas
    [(25.5, 7.5), (33.5, 7.5), (33.5, 12.5), (26.5, 12.5)],   # área da direita
    [(3.5, 19.5), (22.5, 19.5), (22.5, 17.5), (3.5, 17.5)],   # trilha de terra, embaixo
]


class TestRoom(GridWorld):
    def __init__(self, layout=ROOM_LAYOUT, floor_zones=FLOOR_ZONES, items: ItemDatabase = None):
        widths = {len(row) for row in layout}
        if len(widths) != 1:
            raise ValueError("Todas as linhas do mapa precisam ter o mesmo tamanho")

        self.rows = len(layout)
        self.cols = widths.pop()
        self.width = self.cols * self.tile_size
        self.height = self.rows * self.tile_size
        self.bounds = pygame.Rect(0, 0, self.width, self.height)

        self.spawn = pygame.Vector2(self.width / 2, self.height / 2)
        self.tiles = []
        for row_index, row in enumerate(layout):
            if SPAWN in row:
                col_index = row.index(SPAWN)
                self.spawn = pygame.Vector2(
                    (col_index + 0.5) * self.tile_size,
                    (row_index + 0.5) * self.tile_size,
                )
                row = row.replace(SPAWN, FLOOR)
            self.tiles.append(row)

        self.floor = [[config.DEFAULT_FLOOR] * self.cols for _ in range(self.rows)]
        for material, col, row, width, height in floor_zones:
            if material not in config.FLOOR_TYPES:
                raise ValueError(f"Piso desconhecido: {material}")
            for r in range(row, min(row + height, self.rows)):
                for c in range(col, min(col + width, self.cols)):
                    self.floor[r][c] = material

        size = self.tile_size
        self.trees = [(pygame.Vector2(x * size, y * size), radius) for (x, y), radius in TREES]
        self.interactables = self._build_interactables(items or ItemDatabase())
        self.zombies = []
        for route in ZOMBIES:
            points = [(x * size, y * size) for x, y in route]
            self.zombies.append(Zombie(points[0], points))  # nasce no primeiro ponto da rota

    def _build_interactables(self, items: ItemDatabase) -> list:
        size = self.tile_size
        objects = []
        for x, y in BEAR_TRAPS:
            objects.append(BearTrap((x * size, y * size)))
        for (x, y), radius in TOXIC_CLOUDS:
            objects.append(ToxicCloud((x * size, y * size), radius))
        for source_id, (x, y) in COLLECTION_POINTS:
            source = items.source(source_id)
            main_item = next(iter(source["gives"]))
            objects.append(CollectionPoint((x * size, y * size), source_id, source, items.item_class(main_item)))
        for (x, y), radius, mols in ACID_PUDDLES:
            objects.append(AcidPuddle((x * size, y * size), radius, mols))
        for (col, row), mols in RUSTED_GRATES:
            objects.append(RustedGrate(self.tile_rect(col, row), mols))
        for col, row in LOCKED_DOORS:
            objects.append(LockedDoor(self.tile_rect(col, row)))
        for x, y in UNLABELED_SHELVES:
            objects.append(UnlabeledShelf((x * size, y * size)))
        for col, row in ELECTRIC_DOORS:
            objects.append(ElectricDoor(self.tile_rect(col, row)))
        return objects

    # ------------------------------------------------------------------
    # Interface do GridWorld
    # ------------------------------------------------------------------
    def tile_at(self, col: int, row: int) -> str:
        if 0 <= col < self.cols and 0 <= row < self.rows:
            return self.tiles[row][col]
        return WALL  # fora do mapa é sempre sólido

    def floor_at(self, pos) -> str:
        col = int(pos[0] // self.tile_size)
        row = int(pos[1] // self.tile_size)
        if 0 <= col < self.cols and 0 <= row < self.rows:
            return self.floor[row][col]
        return config.DEFAULT_FLOOR

    def floor_chunks(self):
        """Um único pedaço de piso: (chave, origem em px, grade de pisos)."""
        return [(("sala", id(self)), (0, 0), self.floor)]

    def sector_name(self, index: int) -> str:
        return "SALA DE TESTES"
