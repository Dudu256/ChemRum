"""Geração procedural dos 15 setores da campanha (GDD §4, Roteiro Etapa 6).

Estrutura de um setor (42 x 24 tiles), ligado ao seguinte pela direita,
sem telas de carregamento:

    cols 0-5   faixa do portão: corredor na linha 6 com o GARGALO do setor
    cols 6-41  grade de 3 x 2 células (12 x 12) conectadas por passagens

Cada célula tem uma "cruz" livre (linha e coluna centrais) que liga suas
passagens e garante a conectividade. Os quadrantes em volta da cruz recebem:
  * desafios secundários (quartinhos trancados — grade, porta térmica ou
    trava elétrica —, gás, armadilhas, zumbi vigia),
    cuja recompensa são os reagentes do PRÓXIMO gargalo (tool-gating);
  * "construções" do bioma (farmácias, casas destruídas, escombros, carros
    batidos, galpões com máquinas, tambores químicos, silos, cercas), onde os
    itens aparecem no lugar que faz sentido (kit de cura na farmácia...).

Orçamento de itens: só é gerado o que tem uso — os reagentes do próximo
gargalo e dos desafios do setor (+ uma dose de folga para um erro) e no
máximo um kit de síntese completo (cura ou armadura). Nada de itens soltos.
Bônus dos minigames: kit da garrafa de CO2 (setores com zumbis) e, depois do
maçarico, uma prateleira de frascos sem rótulo (teste de chama).

Campanha: 15 setores. O Setor 15 termina num portão de aço; atravessá-lo é
a vitória. Todo setor gerado é verificado por BFS (sem becos sem saída).
"""
import math
import random
from collections import deque
from dataclasses import dataclass, field

import pygame

import config
from src.entities.interactables import (
    AcidPuddle, BearTrap, CollectionPoint, ElectricDoor, LockedDoor, RustedGrate, SteelGate, ToxicCloud,
    UnlabeledShelf,
)
from src.entities.zombie import Zombie
from src.world.grid_world import (
    BARREL, CAR, FENCE, FLOOR, LOW_OBSTACLE, MACHINE, RUBBLE, SHELF, SOLID_TILES, TANK, WALL, GridWorld,
)

COLS, ROWS = config.SECTOR_COLS, config.SECTOR_ROWS
STRIP, CELL, MAIN_ROW = config.SECTOR_GATE_STRIP, config.SECTOR_CELL, config.SECTOR_MAIN_ROW
MAX_SECTORS = config.MAX_SECTORS
T = config.TILE_SIZE

FOREST, HIGHWAY, SUBURB, RUINS, INDUSTRIAL, CHEMICAL = (
    "floresta", "rodovia", "suburbio", "escombros", "industrial", "quimico")

# Os 15 setores da campanha: nome exibido e bioma.
SECTORS = {
    1: ("FLORESTA DENSA", FOREST),
    2: ("RODOVIA ABANDONADA", HIGHWAY),
    3: ("RUÍNAS RESIDENCIAIS", SUBURB),
    4: ("FARMÁCIAS DO SUBÚRBIO", SUBURB),
    5: ("PRAÇA COMERCIAL SAQUEADA", SUBURB),
    6: ("CENTRO URBANO EM ESCOMBROS", RUINS),
    7: ("HOSPITAL DESABADO", RUINS),
    8: ("TERMINAL DE ÔNIBUS", RUINS),
    9: ("ZONA INDUSTRIAL PERIFÉRICA", INDUSTRIAL),
    10: ("FUNDIÇÃO ABANDONADA", INDUSTRIAL),
    11: ("FÁBRICA DE BATERIAS", INDUSTRIAL),
    12: ("PÁTIO DE TANQUES", INDUSTRIAL),
    13: ("COMPLEXO QUÍMICO", CHEMICAL),
    14: ("REFINARIA", CHEMICAL),
    15: ("ESTAÇÃO DE TRATAMENTO — SAÍDA DA ZONA", CHEMICAL),
}

GATE_ACID, GATE_GRATE, GATE_DOOR, GATE_STEEL = "acid", "grate", "door", "steel"

# Gargalo na entrada de cada setor (o 16 é o portão de saída no fim do Setor 15).
GATES = {
    2: (GATE_ACID, 2), 3: (GATE_GRATE, 1), 4: (GATE_DOOR, 0), 5: (GATE_ACID, 2),
    6: (GATE_STEEL, 1), 7: (GATE_GRATE, 1.5), 8: (GATE_DOOR, 0), 9: (GATE_ACID, 3),
    10: (GATE_STEEL, 1), 11: (GATE_GRATE, 1.5), 12: (GATE_ACID, 3), 13: (GATE_DOOR, 0),
    14: (GATE_STEEL, 1), 15: (GATE_ACID, 4), 16: (GATE_STEEL, 1),
}

# Base disponível para neutralizar ácido, pelo bioma onde ela é encontrada.
ACID_BASE = {FOREST: "CaCO3", HIGHWAY: "CaCO3", SUBURB: "NaHCO3", RUINS: "CaCO3",
             INDUSTRIAL: "NaOH", CHEMICAL: "NaOH"}

# Carga de termita: ingredientes da bancada. Fe2O3 e sinalizador são protegidos contra
# gasto por engano (keep_on_wrong); o Al tem 1 de folga (pode ser perdido numa mistura).
THERMITE_REWARDS = [{"Fe2O3": 1}, {"Al": 3}, {"sinalizador": 1}]
HEAL_KIT_CHANCE = 0.3
ARMOR_KIT_CHANCE = 0.2
HEAL_KIT = {"C2H5OH": 1, "H2O2": 1, "extrato_vegetal": 1}
ARMOR_KIT = {"sucata": 1, "H2SO4": 3}
CO2_KIT_CHANCE = 0.45                 # NaHCO3 + vinagre = garrafa de CO2 (distração)
CO2_KIT = {"NaHCO3": 1, "vinagre": 1}
SHELF_CHANCE = 0.5                    # frascos sem rótulo (teste de chama), só com maçarico
SHELF_TAGS = ("pharmacy", "house", "factory")
ELECTRIC_CLOSET_ELECTROLYTE = {"vinagre": 2}   # 1 para encher os copos + 1 de folga

# De onde vem cada item (fonte em items.json) e em que construções ele "mora".
ITEM_SOURCE = {
    "CaCO3": "escombros", "NaHCO3": "bancada_farmacia", "NaOH": "desentupidor", "HCl": "produtos_limpeza",
    "H2SO4": "bateria", "macarico": "caixa_ferramentas", "H2O": "galao_agua", "carvao_ativado": "fogueira_apagada",
    "extrato_vegetal": "babosa", "C2H5OH": "bancada_farmacia", "H2O2": "bancada_farmacia", "sucata": "sucata_metalica",
    "Al": "latas_aluminio", "Fe2O3": "tambor_ferrugem", "sinalizador": "kit_sinalizacao",
    "vinagre": "armario_cozinha",
}
ITEM_CONTEXT = {
    "CaCO3": ("rubble", "house"), "NaHCO3": ("pharmacy", "house"), "NaOH": ("house", "drums", "factory"),
    "HCl": ("pharmacy", "house", "factory"), "H2SO4": ("car", "drums", "factory"), "C2H5OH": ("pharmacy", "house"),
    "H2O2": ("pharmacy", "house"), "extrato_vegetal": ("camp", "yard", "forest"),
    "carvao_ativado": ("camp", "forest", "rubble"), "sucata": ("factory", "car", "rubble"),
    "Al": ("factory", "drums", "car"), "Fe2O3": ("drums", "factory", "tanks"), "sinalizador": ("car",),
    "H2O": ("camp", "house", "tanks"), "macarico": ("factory", "house", "car"),
    "vinagre": ("house", "pharmacy", "camp"),
}

# ----------------------------------------------------------------------
# Construções (prefabs) por bioma. A última linha é a "frente" (virada para
# a cruz da célula). Legenda: # parede, h prateleira, m máquina, k silo,
# f cerca, c carro (aos pares), r escombros, b tambor, o tronco, . chão,
# * lugar de item, T árvore, espaço = não mexe.
# ----------------------------------------------------------------------
PREFABS = {
    FOREST: [
        ("acampamento", ("camp", "forest"), None, ["T..T", ".o*.", "..*.", "T..."]),
        ("arvores caidas", ("forest",), None, ["T.o.", "..oT", ".T..", "...."]),
        ("bosque", ("forest",), None, ["T.T.", ".T.T", "T.*.", "...."]),
        ("cabana", ("house",), "dirt", ["#####", "#*.h#", "#...#", "#*..#", "##.##"]),
    ],
    HIGHWAY: [
        ("engavetamento", ("car",), None, ["cc..", "..cc", ".*..", "rr.."]),
        ("barreira", ("car",), None, ["....", "cc.r", "*..r", "rr.."]),
        ("posto", ("house", "car"), "concrete", ["#####", "#h*h#", "#...#", "##.##", "....."]),
        ("acampamento", ("camp", "forest"), None, ["T..T", ".o*.", "..*.", "T..."]),
    ],
    SUBURB: [
        ("casa", ("house",), "concrete", ["#####", "#*.h#", "#...#", "#h.*#", "##.##"]),
        ("farmacia", ("pharmacy",), "concrete", ["#####", "#hhh#", "#*.*#", "#.*.#", "##.##"]),
        ("casa destruida", ("rubble", "house"), None, ["#r#.", "#.*.", "r..#", ".r.."]),
        ("quintal", ("yard",), "grass", ["ffff", "fT..", ".*.T", "...."]),
        ("carros", ("car",), None, ["cc..", "....", ".*cc", "...."]),
    ],
    RUINS: [
        ("escombros", ("rubble",), "dirt", [".rr.", "r*.r", ".rr.", "...."]),
        ("predio desabado", ("rubble", "house"), "dirt", ["##r##", "#..r#", "r.*..", "#r..#", "#.r.#"]),
        ("onibus", ("car",), None, ["cc..", "cc.r", "..*.", "r..."]),
        ("loja saqueada", ("pharmacy", "house"), "concrete", ["#h###", "#..h#", "r.*.#", "#...r", "##.##"]),
        ("muro caido", ("rubble",), None, ["##.#", "...r", "r.*.", "...."]),
    ],
    INDUSTRIAL: [
        ("galpao", ("factory",), "metal", ["#####", "#m.m#", "#.*.#", "#m.m#", "##.##"]),
        ("tambores", ("drums",), None, ["bb..", "b*.b", "..bb", "...."]),
        ("silos", ("tanks",), None, ["k.k.", "....", "k.k.", ".*.."]),
        ("patio cercado", ("factory", "drums"), "concrete", ["fffff", "fb*bf", "f...f", "fm..f", "ff.ff"]),
        ("caminhoes", ("car",), None, ["cc..", "..*.", "cc..", "...."]),
    ],
    CHEMICAL: [
        ("reator", ("factory",), "metal", ["#####", "#kmk#", "#.*.#", "#b.b#", "##.##"]),
        ("parque de tanques", ("tanks",), None, ["kk.k", "....", "k.kk", ".*.."]),
        ("tubulacoes", ("factory",), "metal", ["mmm.", "....", ".mmm", "*..."]),
        ("tambores", ("drums",), None, ["bb..", "b*.b", "..bb", "...."]),
    ],
}
PREFAB_TILES = {"#": WALL, "h": SHELF, "m": MACHINE, "k": TANK, "f": FENCE, "c": CAR,
                "r": RUBBLE, "b": BARREL, "o": LOW_OBSTACLE}

# Objetos pequenos dentro dos quartinhos trancados, por bioma (cantos de trás).
CLOSET_PROP = {SUBURB: SHELF, RUINS: SHELF, INDUSTRIAL: BARREL, CHEMICAL: MACHINE}

CELL_ROWS = [(1, 11, MAIN_ROW), (13, 22, 17)]


def sector_name(index: int) -> str:
    return SECTORS[index][0]


def biome_for(index: int) -> str:
    return SECTORS[index][1]


def cell_bounds(ci: int, cj: int):
    """(c0, r0, c1, r1, coluna central, linha central) do interior de uma célula."""
    c0 = STRIP + CELL * ci + 1
    c1 = min(c0 + CELL - 2, COLS - 2)
    r0, r1, center_row = CELL_ROWS[cj]
    return c0, r0, c1, r1, c0 + 5, center_row


@dataclass
class GatePlan:
    kind: str
    mols: float = 0.0
    solution: dict = field(default_factory=dict)   # o que o jogador precisa ter (ou montar)


@dataclass
class Quadrant:
    cell: tuple
    c0: int
    r0: int
    c1: int
    r1: int
    above: bool   # acima da linha central da célula
    left: bool    # à esquerda da coluna central

    @property
    def w(self):
        return self.c1 - self.c0 + 1

    @property
    def h(self):
        return self.r1 - self.r0 + 1

    @property
    def center_tile(self):
        return self.c0 + self.w // 2, self.r0 + self.h // 2

    def tiles(self):
        return [(c, r) for r in range(self.r0, self.r1 + 1) for c in range(self.c0, self.c1 + 1)]


@dataclass
class Sector:
    index: int
    name: str
    biome: str
    origin_col: int
    tiles: list
    floor: list
    interactables: list
    trees: list
    zombies: list
    spawn: pygame.Vector2 = None
    gate: object = None
    exit_gate: object = None   # só no último setor: o portão final

    @property
    def origin_px(self):
        return self.origin_col * T, 0


class _Retry(Exception):
    """Tentativa de geração descartada (sem espaço para um desafio)."""


def _pickup(items, origin_px, tile, source_id, gives, purpose) -> CollectionPoint:
    source = dict(items.source(source_id))
    source["gives"] = dict(gives)
    main = next(iter(gives))
    pos = ((tile[0] + 0.5) * T + origin_px, (tile[1] + 0.5) * T)
    point = CollectionPoint(pos, source_id, source, items.item_class(main))
    point.purpose = purpose   # "gargalo" | "desafio" | "kit" (usado nos testes de orçamento)
    return point


# ----------------------------------------------------------------------
# Gerador
# ----------------------------------------------------------------------
class SectorGenerator:
    def __init__(self, seed: int, chemistry):
        self.seed = seed
        self.chemistry = chemistry
        self.items = chemistry.items
        self._gates = {}

    def gate_plan(self, index: int):
        """Gargalo na entrada do Setor `index` (16 = portão de saída do Setor 15)."""
        if index not in GATES:
            return None
        if index in self._gates:
            return self._gates[index]
        kind, mols = GATES[index]
        if kind == GATE_ACID:
            base = ACID_BASE[biome_for(index - 1)]
            solution = {base: self._per_mol("acid_puddle", base, mols)}
        elif kind == GATE_GRATE:
            solution = {"HCl": self._per_mol("rusted_grate", "HCl", mols)}
        elif kind == GATE_STEEL:
            solution = dict(self.chemistry.recipe("carga_termita").reagents)
        else:
            solution = {"macarico": 1}
        plan = GatePlan(kind, mols, solution)
        self._gates[index] = plan
        return plan

    def _per_mol(self, target_kind: str, item_id: str, mols: float) -> int:
        recipe = next(r for r in self.chemistry.recipes_for_target(target_kind) if item_id in r.reagents)
        return math.ceil(recipe.reagents[item_id] * mols)

    def torch_owned_by(self, index: int) -> bool:
        """O jogador já passou por alguma porta térmica até este setor (logo, tem maçarico)."""
        return any(GATES[k][0] == GATE_DOOR for k in range(2, index + 1))

    def generate(self, index: int) -> Sector:
        for attempt in range(40):
            rng = random.Random(f"{self.seed}:sector:{index}:{attempt}")
            try:
                sector = _SectorBuilder(self, index, rng).build()
            except _Retry:
                continue
            if validate_sector(sector):
                return sector
        raise RuntimeError(f"Não foi possível gerar um setor válido ({index})")


class _SectorBuilder:
    """Monta um setor: layout, portões, desafios, construções, itens e zumbis."""

    def __init__(self, generator: SectorGenerator, index: int, rng: random.Random):
        self.gen = generator
        self.items = generator.items
        self.index = index
        self.rng = rng
        self.biome = biome_for(index)
        self.origin_col = (index - 1) * COLS
        self.ox = self.origin_col * T
        self.tiles = []
        self.floor = []
        self.objects = []
        self.trees = []
        self.zombies = []
        self.used = set()          # tiles ocupados por objetos/construções
        self.free_quadrants = []
        self.slots = []            # [(tile, tags)] lugares de item nas construções
        self.pending = []          # [(gives, purpose)] itens à vista a distribuir

    # --- utilidades ---------------------------------------------------
    def px(self, col: float, row: float) -> pygame.Vector2:
        return pygame.Vector2((col + 0.5) * T + self.ox, (row + 0.5) * T)

    def rect(self, col: int, row: int) -> pygame.Rect:
        return pygame.Rect((self.origin_col + col) * T, row * T, T, T)

    def add_pickup(self, tile, gives: dict, purpose: str) -> None:
        source_id = ITEM_SOURCE[next(iter(gives))]
        self.objects.append(_pickup(self.items, self.ox, tile, source_id, gives, purpose))
        self.used.add(tile)

    def take_quadrant(self, min_size: int = 4, avoid_entry: bool = False):
        for quad in list(self.free_quadrants):
            if quad.w >= min_size and quad.h >= min_size and not (avoid_entry and quad.cell == (0, 0)):
                self.free_quadrants.remove(quad)
                return quad
        return None

    def random_free_tile(self, quad: Quadrant):
        options = [t for t in quad.tiles() if t not in self.used and self.tiles[t[1]][t[0]] == FLOOR]
        return self.rng.choice(options) if options else None

    # --- etapas -------------------------------------------------------
    def build(self) -> Sector:
        self._base_layout()
        self._base_floor()
        self._make_quadrants()
        gate = self._place_entry_gate()
        exit_gate = self._place_exit_gate()
        self._place_challenges()
        self._place_buildings()
        self._choose_bonus()
        self._distribute_pending_items()
        if self.index >= config.ZOMBIES_FROM_SECTOR:
            self._place_roaming_zombies()
        spawn = self.px(8, MAIN_ROW) if self.index == 1 else None
        return Sector(self.index, sector_name(self.index), self.biome, self.origin_col, self.tiles, self.floor,
                      self.objects, self.trees, self.zombies, spawn, gate, exit_gate)

    def _base_layout(self) -> None:
        tiles = [[WALL] * COLS for _ in range(ROWS)]
        for ci in range(3):
            for cj in range(2):
                c0, r0, c1, r1, center_col, _ = cell_bounds(ci, cj)
                for r in range(r0, r1 + 1):
                    for c in range(c0, c1 + 1):
                        tiles[r][c] = FLOOR
                if cj == 0:  # passagem vertical (célula de cima <-> de baixo)
                    for c in (center_col - 1, center_col, center_col + 1):
                        tiles[12][c] = FLOOR
        for wall_col in (STRIP + CELL, STRIP + 2 * CELL):  # passagens horizontais entre células
            for r in (5, 6, 7, 16, 17, 18):
                tiles[r][wall_col] = FLOOR
        first = 0 if self.index > 1 else 1  # o Setor 1 não tem entrada pelo oeste
        for c in range(first, STRIP + 1):
            tiles[MAIN_ROW][c] = FLOOR
        tiles[MAIN_ROW][COLS - 1] = FLOOR  # saída para o próximo setor
        self.tiles = tiles

    def _base_floor(self) -> None:
        base, path = {
            FOREST: ("grass", "dirt"), HIGHWAY: ("grass", "dirt"), SUBURB: ("concrete", "concrete"),
            RUINS: ("concrete", "dirt"), INDUSTRIAL: ("concrete", "concrete"), CHEMICAL: ("concrete", "metal"),
        }[self.biome]
        floor = [[base] * COLS for _ in range(ROWS)]
        for ci in range(3):
            for cj in range(2):
                c0, r0, c1, r1, center_col, center_row = cell_bounds(ci, cj)
                for c in range(c0, c1 + 1):
                    floor[center_row][c] = path
                for r in range(r0, r1 + 1):
                    floor[r][center_col] = path
        if self.biome == HIGHWAY:  # a rodovia: asfalto largo atravessando o setor
            for r in (5, 6, 7):
                for c in range(COLS):
                    floor[r][c] = "concrete"
        for c in range(STRIP + 1):
            floor[MAIN_ROW][c] = "dirt" if self.biome == FOREST else "concrete"
        self.floor = floor

    def _make_quadrants(self) -> None:
        quads = []
        for ci in range(3):
            for cj in range(2):
                c0, r0, c1, r1, cc, cr = cell_bounds(ci, cj)
                for above in (True, False):
                    for left in (True, False):
                        qc0, qc1 = (c0, cc - 1) if left else (cc + 1, c1)
                        qr0, qr1 = (r0, cr - 1) if above else (cr + 1, r1)
                        quads.append(Quadrant((ci, cj), qc0, qr0, qc1, qr1, above, left))
        self.rng.shuffle(quads)
        self.free_quadrants = quads

    # --- gargalos -----------------------------------------------------
    def _gate_object(self, plan: GatePlan, col: int):
        if plan.kind == GATE_ACID:
            return AcidPuddle(pygame.Vector2(self.ox + (col + 0.0) * T, (MAIN_ROW + 0.5) * T), 80, plan.mols)
        if plan.kind == GATE_GRATE:
            return RustedGrate(self.rect(col, MAIN_ROW), plan.mols)
        if plan.kind == GATE_STEEL:
            return SteelGate(self.rect(col, MAIN_ROW), plan.mols)
        return LockedDoor(self.rect(col, MAIN_ROW))

    def _place_entry_gate(self):
        plan = self.gen.gate_plan(self.index)
        if plan is None:
            return None
        gate = self._gate_object(plan, 3)
        self.objects.append(gate)
        return gate

    def _place_exit_gate(self):
        """Último setor: o portão de saída da zona fica na própria parede leste."""
        if self.index != MAX_SECTORS:
            return None
        gate = self._gate_object(self.gen.gate_plan(MAX_SECTORS + 1), COLS - 1)
        self.objects.append(gate)
        return gate

    # --- desafios secundários (recompensa = reagentes do próximo gargalo)
    def _reward_slots(self) -> list:
        plan = self.gen.gate_plan(self.index + 1)
        if plan.kind == GATE_DOOR:
            return [{"macarico": 1}, {"H2O": 1}]   # a água só é necessária se a fechadura travar
        if plan.kind == GATE_STEEL:
            return [dict(r) for r in THERMITE_REWARDS]
        item, qty = next(iter(plan.solution.items()))
        total = qty + 1  # folga para um erro
        first = math.ceil(total / 2)
        return [{item: first}, {item: total - first}]

    def _challenge_options(self):
        """(categorias com pesos, tipos químicos permitidos) para este setor.

        Um desafio secundário nunca usa o mesmo reagente do próximo gargalo:
        assim, gastar o reagente "errado" no lugar errado não cria beco sem saída.
        """
        next_items = set(self.gen.gate_plan(self.index + 1).solution)
        chemical = []
        if "HCl" not in next_items:
            chemical.append("closet_grate")
        if self.gen.torch_owned_by(self.index):
            chemical.append("closet_door")
        if "NaOH" not in next_items:
            chemical.append("gas")
        if self.index >= 2:
            chemical.append("closet_electric")
        options = {"traps": config.CHALLENGE_WEIGHTS["traps"]}
        if chemical:
            options["chemical"] = config.CHALLENGE_WEIGHTS["chemical"]
        if self.index >= config.ZOMBIES_FROM_SECTOR:
            options["zombie"] = config.CHALLENGE_WEIGHTS["zombie"]
        return options, chemical

    def _place_challenges(self) -> None:
        options, chemical = self._challenge_options()
        for reward in self._reward_slots():
            category = self.rng.choices(list(options), weights=list(options.values()))[0]
            kind = self.rng.choice(chemical) if category == "chemical" else category
            if kind == "gas" and "gas" in chemical:
                chemical.remove("gas")            # no máximo uma nuvem-desafio por setor
                if not chemical:
                    options.pop("chemical")
            if kind.startswith("closet"):
                quad = self.take_quadrant(min_size=5)
                if quad is None:
                    kind, quad = "traps", self.take_quadrant()
            else:
                quad = self.take_quadrant(avoid_entry=(kind == "zombie"))
            if quad is None:
                raise _Retry()
            getattr(self, f"_challenge_{kind}")(quad, reward)
        self._choose_kit()

    def _choose_kit(self) -> None:
        """No máximo um kit de síntese completo por setor (a partir do Setor 2), às vezes nenhum."""
        if self.index < 2:
            return
        roll = self.rng.random()
        if self.gen.torch_owned_by(self.index) and roll < ARMOR_KIT_CHANCE:
            kit = ARMOR_KIT
        elif roll < ARMOR_KIT_CHANCE + HEAL_KIT_CHANCE:
            kit = HEAL_KIT
        else:
            return
        for item, qty in kit.items():
            self.pending.append(({item: qty}, "kit"))

    def _choose_bonus(self) -> None:
        """Extras dos minigames (sorteados à parte, depois de todo o resto)."""
        if self.index >= config.ZOMBIES_FROM_SECTOR and self.rng.random() < CO2_KIT_CHANCE:
            for item, qty in CO2_KIT.items():
                self.pending.append(({item: qty}, "kit"))
        self.wants_shelf = self.gen.torch_owned_by(self.index) and self.rng.random() < SHELF_CHANCE

    def _challenge_closet_grate(self, quad, reward) -> None:
        entrance = self._closet(quad, reward)
        self.objects.append(RustedGrate(self.rect(*entrance), 0.5))   # 0,5 mol de Fe2O3 = 3 HCl
        self.pending.append(({"HCl": 4}, "desafio"))                  # 3 + 1 de folga

    def _challenge_closet_door(self, quad, reward) -> None:
        entrance = self._closet(quad, reward)
        self.objects.append(LockedDoor(self.rect(*entrance)))   # o maçarico já está com o jogador

    def _challenge_closet_electric(self, quad, reward) -> None:
        entrance = self._closet(quad, reward)
        self.objects.append(ElectricDoor(self.rect(*entrance)))   # placas no local; eletrólito à vista
        self.pending.append((dict(ELECTRIC_CLOSET_ELECTROLYTE), "desafio"))

    def _closet(self, quad, reward):
        """Quartinho 5x5 (interior 3x3) com a entrada virada para a cruz da célula."""
        cols = range(quad.c1 - 4, quad.c1 + 1) if quad.left else range(quad.c0, quad.c0 + 5)
        rows = range(quad.r1 - 4, quad.r1 + 1) if quad.above else range(quad.r0, quad.r0 + 5)
        for r in rows:
            for c in cols:
                ring = r in (rows[0], rows[-1]) or c in (cols[0], cols[-1])
                self.tiles[r][c] = WALL if ring else FLOOR
                self.used.add((c, r))
        mid_col, mid_row = cols[2], rows[2]
        entrance = (mid_col, rows[-1] if quad.above else rows[0])
        self.tiles[entrance[1]][entrance[0]] = FLOOR
        prop = CLOSET_PROP.get(self.biome)
        if prop:  # prateleiras/tambores nos cantos do fundo
            back = rows[1] if quad.above else rows[3]
            for c in (cols[1], cols[3]):
                self.tiles[back][c] = prop
        for offset, (item, qty) in zip((0, -1, 1), reward.items()):
            self.add_pickup((mid_col + offset, mid_row), {item: qty}, "gargalo")
        return entrance

    def _challenge_traps(self, quad, reward) -> None:
        """Recompensa cercada por armadilhas escondidas na grama alta (pular ou desviar)."""
        center = quad.center_tile
        for c, r in quad.tiles():
            self.floor[r][c] = "grass"
            self.used.add((c, r))
        pos = self.px(*center)
        for k in range(6):
            angle = math.tau * k / 6 + self.rng.uniform(-0.2, 0.2)
            self.objects.append(BearTrap(pos + pygame.Vector2(math.cos(angle), math.sin(angle)) * 62))
        self._reward_pile(center, reward)

    def _challenge_gas(self, quad, reward) -> None:
        """Recompensa no meio de uma nuvem de cloro: exige o filtro (carvão + NaOH)."""
        center = quad.center_tile
        for tile in quad.tiles():
            self.used.add(tile)
        self.objects.append(ToxicCloud(self.px(*center), 60))
        self._reward_pile(center, reward)
        self.pending += [({"carvao_ativado": 1}, "desafio"), ({"NaOH": 1}, "desafio")]

    def _challenge_zombie(self, quad, reward) -> None:
        """Recompensa vigiada por um zumbi que circula o quadrante."""
        center = quad.center_tile
        for tile in quad.tiles():
            self.used.add(tile)
        route = [self.px(quad.c0, quad.r0), self.px(quad.c1, quad.r0), self.px(quad.c1, quad.r1), self.px(quad.c0, quad.r1)]
        self.zombies.append(Zombie(route[0], route))
        self._reward_pile(center, reward)

    def _reward_pile(self, center, reward) -> None:
        for offset, (item, qty) in zip((0, 1, -1), reward.items()):
            self.add_pickup((center[0] + offset, center[1]), {item: qty}, "gargalo")

    # --- construções do bioma -----------------------------------------
    def _place_buildings(self) -> None:
        """Cada quadrante livre recebe uma construção característica do bioma."""
        if self.biome in (INDUSTRIAL, CHEMICAL):
            # Vazamentos: tambores furados em volta de uma nuvem tóxica (perigo sem recompensa).
            for _ in range(1 if self.biome == INDUSTRIAL else 2):
                quad = self.take_quadrant(avoid_entry=True)
                if quad is None:
                    break
                self._stamp(quad, ("vazamento", (), "concrete", ["b..b", "....", "....", "b..b"]))
                self.objects.append(ToxicCloud(self.px(*quad.center_tile), 44))
        for quad in list(self.free_quadrants):
            options = [p for p in PREFABS[self.biome] if len(p[3]) <= quad.h and len(p[3][0]) <= quad.w]
            if options:
                self._stamp(quad, self.rng.choice(options))
        self._place_biome_hazards()

    def _stamp(self, quad: Quadrant, prefab) -> None:
        _, tags, floor_material, rows = prefab
        rows = list(rows) if quad.above else list(reversed(rows))   # frente sempre virada para a cruz
        if not quad.left:
            rows = [row[::-1] for row in rows]                          # espelha à direita
        height, width = len(rows), len(rows[0])
        top = quad.r1 - height + 1 if quad.above else quad.r0
        left = quad.c1 - width + 1 if quad.left else quad.c0
        for dr, row in enumerate(rows):
            for dc, char in enumerate(row):
                if char == " ":
                    continue
                c, r = left + dc, top + dr
                if (c, r) in self.used:
                    continue
                self.used.add((c, r))
                if floor_material:
                    self.floor[r][c] = floor_material
                self.tiles[r][c] = PREFAB_TILES.get(char, FLOOR)
                if char == "*":
                    self.slots.append(((c, r), tags))
                elif char == "T":
                    jitter = pygame.Vector2(self.rng.uniform(-5, 5), self.rng.uniform(-5, 5))
                    self.trees.append((self.px(c, r) + jitter, self.rng.randint(15, 21)))

    def _place_biome_hazards(self) -> None:
        """Armadilhas escondidas no mato dos biomas com vegetação (perigo sem recompensa)."""
        if self.biome in (FOREST, HIGHWAY, SUBURB):
            for _ in range(self.rng.randint(1, 3)):
                quad = self.rng.choice(self.free_quadrants) if self.free_quadrants else None
                tile = self.random_free_tile(quad) if quad else None
                if tile and self.floor[tile[1]][tile[0]] == "grass":
                    self.objects.append(BearTrap(self.px(*tile)))
                    self.used.add(tile)

    def _distribute_pending_items(self) -> None:
        """Coloca cada item à vista na construção que combina com ele (contexto)."""
        free_slots = list(self.slots)
        self.rng.shuffle(free_slots)
        gas_zones = [o for o in self.objects if isinstance(o, ToxicCloud)]
        for gives, purpose in self.pending:
            item = next(iter(gives))
            wanted = ITEM_CONTEXT.get(item, ())
            slot = next((s for s in free_slots if set(s[1]) & set(wanted)), None)
            slot = slot or (free_slots[0] if free_slots else None)
            if slot is not None:
                free_slots.remove(slot)
                tile = slot[0]
            else:
                tile = self._any_open_tile()
            if any(cloud.contains(self.px(*tile)) for cloud in gas_zones):
                tile = self._any_open_tile()          # item necessário nunca dentro de um vazamento
            self.add_pickup(tile, gives, purpose)
        if getattr(self, "wants_shelf", False):
            slot = next((sl for sl in free_slots if set(sl[1]) & set(SHELF_TAGS)), None)
            if slot is not None:
                free_slots.remove(slot)
                self.objects.append(UnlabeledShelf(self.px(*slot[0])))
        for tile, _ in free_slots:                    # lugares de item que sobraram viram chão
            self.used.discard(tile)

    def _any_open_tile(self):
        for quad in self.rng.sample(self.free_quadrants, len(self.free_quadrants)) if self.free_quadrants else []:
            tile = self.random_free_tile(quad)
            if tile:
                return tile
        # Sem quadrante livre: um ponto da cruz (sempre transitável) fora da entrada.
        c0, r0, c1, r1, cc, cr = cell_bounds(self.rng.randrange(1, 3), self.rng.randrange(2))
        return (cc, r0 + 1)

    # --- zumbis -------------------------------------------------------
    def _place_roaming_zombies(self) -> None:
        count = min(self.index - config.ZOMBIES_FROM_SECTOR + 1, config.MAX_ROAMING_ZOMBIES)
        cells = [(ci, cj) for ci in range(3) for cj in range(2) if (ci, cj) != (0, 0)]
        self.rng.shuffle(cells)
        for ci, cj in cells[:count]:
            c0, r0, c1, r1, cc, cr = cell_bounds(ci, cj)
            route = [self.px(c0 + 1, cr), self.px(cc, r0 + 1), self.px(c1 - 1, cr), self.px(cc, r1 - 1)]
            self.zombies.append(Zombie(route[0], route))


# ----------------------------------------------------------------------
# Validação: nada pode ficar inalcançável
# ----------------------------------------------------------------------
def validate_sector(sector: Sector) -> bool:
    """BFS a pé (obstáculos baixos são puláveis; barreiras químicas, solucionáveis)."""
    blocked = set()
    for center, radius in sector.trees:
        blocked.add((int(center.x // T) - sector.origin_col, int(center.y // T)))

    def passable(c, r):
        return 0 <= c < COLS and 0 <= r < ROWS and sector.tiles[r][c] not in SOLID_TILES and (c, r) not in blocked

    if sector.spawn is not None:
        start = (int(sector.spawn.x // T) - sector.origin_col, int(sector.spawn.y // T))
    else:
        start = (0, MAIN_ROW)
    seen = {start}
    queue = deque([start])
    while queue:
        c, r = queue.popleft()
        for dc, dr in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            nxt = (c + dc, r + dr)
            if nxt not in seen and passable(*nxt):
                seen.add(nxt)
                queue.append(nxt)

    targets = [(COLS - 1, MAIN_ROW)]
    for obj in sector.interactables:
        if isinstance(obj, (CollectionPoint, RustedGrate, LockedDoor, SteelGate, ElectricDoor, UnlabeledShelf)):
            targets.append((int(obj.pos.x // T) - sector.origin_col, int(obj.pos.y // T)))
    for zombie in sector.zombies:
        targets += [(int(p.x // T) - sector.origin_col, int(p.y // T)) for p in zombie.route]
    return all(t in seen for t in targets)


# ----------------------------------------------------------------------
# Mundo dos setores
# ----------------------------------------------------------------------
class SectorWorld(GridWorld):
    """Mantém os setores gerados e simula só os vizinhos do jogador (N-1, N, N+1)."""

    def __init__(self, chemistry, seed: int = None):
        self.seed = seed if seed is not None else random.randrange(1, 10 ** 9)
        self.generator = SectorGenerator(self.seed, chemistry)
        self.sectors = {}
        self.current = 1
        self.max_reached = 1
        self._ensure(1)
        self._ensure(2)
        self.spawn = pygame.Vector2(self.sectors[1].spawn)
        self._refresh_active()

    def _ensure(self, index: int) -> None:
        if 1 <= index <= MAX_SECTORS and index not in self.sectors:
            self.sectors[index] = self.generator.generate(index)

    def _active_indices(self):
        return [i for i in (self.current - 1, self.current, self.current + 1) if i in self.sectors]

    def _refresh_active(self) -> None:
        active = [self.sectors[i] for i in self._active_indices()]
        self.interactables = [obj for s in active for obj in s.interactables]
        self.trees = [tree for s in active for tree in s.trees]
        self.zombies = [z for s in active for z in s.zombies]

    # --- save/load (Etapa 7) --------------------------------------------
    def export_state(self) -> dict:
        """Semente + estado dos objetos de cada setor gerado (a geometria é refeita)."""
        return {
            "seed": self.seed,
            "current": self.current,
            "max_reached": self.max_reached,
            "sectors": {str(i): [obj.save_state() for obj in s.interactables] for i, s in self.sectors.items()},
        }

    def import_state(self, data: dict) -> None:
        for key, states in data.get("sectors", {}).items():
            index = int(key)
            self._ensure(index)
            for obj, state in zip(self.sectors[index].interactables, states):
                obj.load_state(state)
        self.current = data.get("current", 1)
        self.max_reached = data.get("max_reached", self.current)
        self._ensure(self.current + 1)
        self._refresh_active()

    def update_progress(self, pos):
        """Atualiza o setor atual; devolve o índice se for um setor nunca alcançado."""
        index = self.sector_index_at(pos)
        if index == self.current:
            return None
        self.current = index
        self._ensure(index + 1)   # o próximo setor já existe antes de o jogador chegar
        self._refresh_active()
        if index > self.max_reached:
            self.max_reached = index
            return index
        return None

    def reached_exit(self, pos) -> bool:
        """Atravessou o portão final do último setor (vitória)."""
        last = self.sectors.get(MAX_SECTORS)
        if last is None or last.exit_gate is None or last.exit_gate.blocking_rect is not None:
            return False
        col, row = int(pos[0] // T), int(pos[1] // T)
        return col >= MAX_SECTORS * COLS - 1 and row == MAIN_ROW

    # --- interface do GridWorld ---------------------------------------
    @property
    def width(self):
        return max(self.sectors) * COLS * T

    @property
    def height(self):
        return ROWS * T

    @property
    def bounds(self) -> pygame.Rect:
        return pygame.Rect(0, 0, self.width, self.height)

    def sector_index_at(self, pos) -> int:
        return max(1, min(MAX_SECTORS, int(pos[0] // (COLS * T)) + 1))

    def sector_name(self, index: int) -> str:
        return sector_name(index)

    def entry_position(self, index: int) -> pygame.Vector2:
        """Começo do corredor de entrada do setor (antes do gargalo): o checkpoint."""
        return pygame.Vector2(((index - 1) * COLS + 0.5) * T, (MAIN_ROW + 0.5) * T)

    def tile_at(self, col: int, row: int) -> str:
        if row < 0 or row >= ROWS or col < 0:
            return WALL
        sector = self.sectors.get(col // COLS + 1)
        if sector is None:
            return WALL
        return sector.tiles[row][col - sector.origin_col]

    def floor_at(self, pos) -> str:
        col, row = int(pos[0] // T), int(pos[1] // T)
        sector = self.sectors.get(col // COLS + 1) if col >= 0 else None
        if sector is None or not 0 <= row < ROWS:
            return config.DEFAULT_FLOOR
        return sector.floor[row][col - sector.origin_col]

    def floor_chunks(self):
        return [(("setor", self.seed, i), self.sectors[i].origin_px, self.sectors[i].floor)
                for i in self._active_indices()]
