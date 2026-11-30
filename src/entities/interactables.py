"""Objetos do cenário que reagem ao jogador (GDD §2 e §3).

Etapa 2: armadilha de urso (dano físico) e nuvem tóxica (dano químico).
Etapa 3: pontos de coleta contextuais, poça de H2SO4 e grade oxidada.
Etapa 4: porta pesada com fechadura emperrada (minigame térmico).
Minigames: prateleira de frascos sem rótulo (teste de chama) e porta com
trava elétrica (pilha improvisada).

Interface comum (usada pelo mundo, pelo jogo e pelo motor de química):
    update(dt, player, acoustics)   lógica por quadro
    interactive / prompt            se aceita a tecla E e o texto exibido
    edge_distance(point)            distância de um ponto até a borda do objeto
    blocking_rect                   retângulo sólido (ou None)
    movement_factor(point)          multiplicador de velocidade no ponto
"""
import random

import pygame

import config
from src.entities.player import DamageType
from src.systems.lockpick import ThermalLock

ACTIVE = "ativo"
REACTING = "reagindo"
DONE = "concluido"


class Interactable:
    interactive = False
    prompt = ""

    def __init__(self, pos):
        self.pos = pygame.Vector2(pos)

    def update(self, dt: float, player, acoustics) -> None:
        pass

    def edge_distance(self, point) -> float:
        return self.pos.distance_to(point)

    @property
    def blocking_rect(self):
        return None

    def movement_factor(self, point) -> float:
        return 1.0

    # --- save/load (Etapa 7): só o que muda durante o jogo ---------------
    def save_state(self) -> dict:
        return {}

    def load_state(self, data: dict) -> None:
        pass


def find_interaction_target(player, interactables, reach: float = config.INTERACT_RANGE):
    """Objeto interativo mais próximo ao alcance do jogador (ou None)."""
    best, best_distance = None, float("inf")
    for obj in interactables:
        if not obj.interactive:
            continue
        distance = obj.edge_distance(player.pos) - player.radius
        if distance <= reach and distance < best_distance:
            best, best_distance = obj, distance
    return best


# ----------------------------------------------------------------------
# Perigos (Etapa 2)
# ----------------------------------------------------------------------
class BearTrap(Interactable):
    """Armadilha oculta na vegetação: dispara uma vez ao ser pisada.

    Pular por cima não a aciona. O disparo causa dano físico (consome
    armadura antes da vida) e gera um estalo metálico audível.
    """

    def __init__(self, pos):
        super().__init__(pos)
        self.radius = config.BEAR_TRAP_RADIUS
        self.armed = True

    def is_stepped_on(self, player) -> bool:
        if player.airborne:
            return False
        # Considera o "pé" do jogador: metade do raio do corpo.
        return self.pos.distance_to(player.pos) < self.radius + player.radius * 0.5

    def save_state(self) -> dict:
        return {"armed": self.armed}

    def load_state(self, data: dict) -> None:
        self.armed = data.get("armed", True)

    def update(self, dt: float, player, acoustics) -> None:
        if not self.armed or not self.is_stepped_on(player):
            return
        self.armed = False
        player.take_damage(config.BEAR_TRAP_DAMAGE, DamageType.PHYSICAL)
        acoustics.emit(self.pos, config.BEAR_TRAP_SOUND_RADIUS, "armadilha")


class ToxicCloud(Interactable):
    """Nuvem de Cl2: dano químico contínuo que ignora a armadura.

    O ritmo do dano é controlado pelos i-frames do jogador
    (TOXIC_DAMAGE a cada INVULNERABILITY_TIME segundos). Um filtro de gás
    (carvão ativado + NaOH, sintetizado na bancada) protege por um tempo.
    Pode ser analisada de fora (ficha), mas não neutralizada no local.
    """
    kind = "toxic_cloud"
    label = "Nuvem de cloro (Cl2)"
    prompt = "Analisar: Nuvem de cloro (Cl2)"
    interactive = True
    reactive = False

    _next_seed = 0

    def __init__(self, pos, radius: float):
        super().__init__(pos)
        self.radius = max(config.TOXIC_CLOUD_MIN_RADIUS, min(config.TOXIC_CLOUD_MAX_RADIUS, radius))
        self.time = 0.0
        # Semente estável para o formato irregular desenhado pelo AssetManager.
        self.seed = ToxicCloud._next_seed
        ToxicCloud._next_seed += 1

    def contains(self, point) -> bool:
        return self.pos.distance_to(point) < self.radius

    def edge_distance(self, point) -> float:
        distance = self.pos.distance_to(point) - self.radius
        # Dentro da nuvem não se analisa nada (e não "rouba" a coleta de itens nela).
        return float("inf") if distance < 0 else distance

    def update(self, dt: float, player, acoustics) -> None:
        self.time += dt
        if self.contains(player.pos) and not player.has_gas_filter:
            player.take_damage(config.TOXIC_DAMAGE, DamageType.CHEMICAL)


# ----------------------------------------------------------------------
# Coleta contextual (Etapa 3)
# ----------------------------------------------------------------------
class CollectionPoint(Interactable):
    """Ruína que fornece reagentes (escombros, bateria, bancada de farmácia...)."""

    def __init__(self, pos, source_id: str, source: dict, display_class: str):
        super().__init__(pos)
        self.source_id = source_id
        self.name = source["name"]
        self.context = source["context"]
        self.gives = dict(source["gives"])
        self.display_class = display_class  # classe que define a cor do hexágono
        self.radius = config.REAGENT_RADIUS
        self.collected = False

    @property
    def interactive(self) -> bool:
        return not self.collected

    @property
    def prompt(self) -> str:
        return f"Coletar: {self.name}"

    def edge_distance(self, point) -> float:
        return max(0.0, self.pos.distance_to(point) - self.radius)

    def save_state(self) -> dict:
        return {"collected": self.collected}

    def load_state(self, data: dict) -> None:
        self.collected = data.get("collected", False)

    def collect(self, inventory) -> dict:
        """Transfere o conteúdo para o inventário; devolve o que entrou."""
        gained = {}
        for item_id, amount in self.gives.items():
            added = inventory.add(item_id, amount)
            if added:
                gained[item_id] = added
        self.collected = True
        return gained


# ----------------------------------------------------------------------
# Barreiras químicas (Etapa 3)
# ----------------------------------------------------------------------
class ChemicalBarrier(Interactable):
    """Base para obstáculos resolvidos por uma reação do recipes.json.

    `kind` liga a barreira às receitas e à ficha de análise (campo
    "target"/"targets"); `amount` é a quantidade de mols da substância do
    alvo. Reagente insuficiente gera reação parcial: `amount` diminui e a
    barreira continua ativa até chegar a zero.
    """
    kind = ""
    label = ""
    reaction_time = 1.0

    def __init__(self, pos, amount: float):
        super().__init__(pos)
        self.amount = amount
        self.initial_amount = amount
        self.state = ACTIVE
        self.reaction_timer = 0.0
        self.partial_timer = 0.0   # efervescência curta de uma reação parcial
        self.time = 0.0
        self.applied_recipe = None

    @property
    def integrity(self) -> float:
        """Fração da substância que ainda resta (1 = intacta)."""
        return self.amount / self.initial_amount if self.initial_amount else 0.0

    def consume(self, mols: float, recipe) -> None:
        self.amount = max(0.0, self.amount - mols)
        if self.amount <= 1e-6:
            self.amount = 0.0
            self.react(recipe)
        else:
            self.partial_timer = config.PARTIAL_REACTION_FLASH
            self.applied_recipe = recipe
            self._on_partial()

    def _on_partial(self) -> None:
        pass

    def save_state(self) -> dict:
        return {"amount": self.amount, "done": self.state != ACTIVE}

    def load_state(self, data: dict) -> None:
        self.amount = data.get("amount", self.initial_amount)
        if data.get("done"):
            self.amount = 0.0
            self.state = DONE
        elif self.amount < self.initial_amount:
            self._on_partial()

    @property
    def reactive(self) -> bool:
        return self.state == ACTIVE

    @property
    def interactive(self) -> bool:
        return self.reactive

    @property
    def prompt(self) -> str:
        return f"Analisar: {self.label}"

    @property
    def reaction_progress(self) -> float:
        if self.state == DONE:
            return 1.0
        if self.state == ACTIVE:
            return 0.0
        return 1 - self.reaction_timer / self.reaction_time

    def react(self, recipe) -> None:
        self.state = REACTING
        self.reaction_timer = self.reaction_time
        self.applied_recipe = recipe

    def update(self, dt: float, player, acoustics) -> None:
        self.time += dt
        self.partial_timer = max(0.0, self.partial_timer - dt)
        if self.state == REACTING:
            self.reaction_timer -= dt
            if self.reaction_timer <= 0:
                self.reaction_timer = 0.0
                self.state = DONE


class AcidPuddle(ChemicalBarrier):
    """Poça de H2SO4 vazada: piso corrosivo que fere (ignora armadura) e atola.

    Comprida demais para ser pulada. Neutralizada por uma base, borbulha e
    vira um resíduo inofensivo de sal. Neutralizações parciais encolhem a
    poça (a área acompanha a quantidade de ácido restante).
    """
    kind = "acid_puddle"
    label = "Poça de ácido sulfúrico"
    reaction_time = config.EFFERVESCENCE_TIME

    def __init__(self, pos, radius: float, amount: float):
        super().__init__(pos, amount)
        self.base_radius = max(config.TOXIC_CLOUD_MIN_RADIUS, min(config.TOXIC_CLOUD_MAX_RADIUS, radius))
        self.radius = self.base_radius
        self.seed = 1000 + int(pos[0]) * 31 + int(pos[1])
        self.open_bottle = {}   # titulação: fração que sobrou do frasco de base aberto

    def save_state(self) -> dict:
        data = super().save_state()
        data["open_bottle"] = dict(self.open_bottle)
        return data

    def load_state(self, data: dict) -> None:
        super().load_state(data)
        self.open_bottle = dict(data.get("open_bottle", {}))

    def _on_partial(self) -> None:
        # Área proporcional ao volume de ácido: raio ∝ √(quantidade restante).
        self.radius = max(config.PUDDLE_MIN_RADIUS, self.base_radius * self.integrity ** 0.5)

    def contains(self, point) -> bool:
        return self.pos.distance_to(point) < self.radius

    def edge_distance(self, point) -> float:
        return max(0.0, self.pos.distance_to(point) - self.radius)

    def movement_factor(self, point) -> float:
        return config.ACID_SLOW if self.reactive and self.contains(point) else 1.0

    def update(self, dt: float, player, acoustics) -> None:
        super().update(dt, player, acoustics)
        if self.reactive and not player.airborne and self.contains(player.pos):
            player.take_damage(config.ACID_DAMAGE, DamageType.CHEMICAL)


class RustedGrate(ChemicalBarrier):
    """Grade de ferro oxidada que tranca uma passagem (sólida até ceder).

    O HCl dissolve o Fe2O3; após CORROSION_TIME segundos a grade cai.
    Com ácido insuficiente ela só enfraquece (barras mais finas).
    """
    kind = "rusted_grate"
    label = "Grade de ferro oxidada"
    reaction_time = config.CORROSION_TIME

    def __init__(self, rect: pygame.Rect, amount: float):
        super().__init__(rect.center, amount)
        self.rect = pygame.Rect(rect)

    @property
    def blocking_rect(self):
        return None if self.state == DONE else self.rect

    def edge_distance(self, point) -> float:
        return rect_edge_distance(self.rect, point)


class SteelGate(ChemicalBarrier):
    """Portão de aço reforçado dos setores avançados (GDD §2: reação de termita).

    Ácidos diluídos não o atacam; só a carga de termita (Fe2O3 + 2Al, acesa
    pelo sinalizador) funde a tranca — com luz intensa e muito barulho.
    """
    kind = "steel_gate"
    label = "Portão de aço reforçado"
    reaction_time = config.THERMITE_BURN_TIME
    blocks_vision = True

    def __init__(self, rect: pygame.Rect, amount: float = 1):
        super().__init__(rect.center, amount)
        self.rect = pygame.Rect(rect)

    @property
    def blocking_rect(self):
        return None if self.state == DONE else self.rect

    def edge_distance(self, point) -> float:
        return rect_edge_distance(self.rect, point)


def rect_edge_distance(rect: pygame.Rect, point) -> float:
    closest_x = min(max(point[0], rect.left), rect.right)
    closest_y = min(max(point[1], rect.top), rect.bottom)
    return pygame.Vector2(point).distance_to((closest_x, closest_y))


# ----------------------------------------------------------------------
# Fechadura térmica (Etapa 4)
# ----------------------------------------------------------------------
class LockedDoor(Interactable):
    """Porta pesada com fechadura oxidada. Exige maçarico para o minigame.

    A fechadura continua esfriando mesmo com o jogador longe: sair do
    minigame não "congela" a temperatura.
    """
    label = "Porta com fechadura emperrada"
    blocks_vision = True  # porta de madeira maciça (grades deixam ver entre as barras)

    def __init__(self, rect: pygame.Rect):
        super().__init__(rect.center)
        self.rect = pygame.Rect(rect)
        # Zona ideal sorteada pela posição: a mesma porta tem a mesma fechadura ao recarregar.
        self.lock = ThermalLock(seed=self.rect.x * 73856093 ^ self.rect.y * 19349663)

    @property
    def is_open(self) -> bool:
        return self.lock.unlocked

    @property
    def interactive(self) -> bool:
        return not self.is_open

    @property
    def prompt(self) -> str:
        return f"Examinar fechadura: {self.label}"

    @property
    def blocking_rect(self):
        return None if self.is_open else self.rect

    def edge_distance(self, point) -> float:
        return rect_edge_distance(self.rect, point)

    def save_state(self) -> dict:
        return {"unlocked": self.lock.unlocked, "overheated": self.lock.overheated_once}

    def load_state(self, data: dict) -> None:
        self.lock.unlocked = data.get("unlocked", False)
        self.lock.overheated_once = data.get("overheated", False)

    def update(self, dt: float, player, acoustics) -> None:
        self.lock.update(dt)


# ----------------------------------------------------------------------
# Minigames: teste de chama e pilha improvisada
# ----------------------------------------------------------------------
FLAME_TEST_POOL = ("Na", "K", "Ca", "Sr", "Cu")
USEFUL_CATIONS = ("Na", "Ca")   # frascos que rendem bicarbonato / carbonato de cálcio


class UnlabeledShelf(Interactable):
    """Prateleira com três frascos de pó branco sem rótulo (teste de chama, exige maçarico).

    O conteúdo é sorteado pela posição (o mesmo ao recarregar) e sempre há
    pelo menos um frasco útil.
    """
    label = "Frascos sem rótulo"

    def __init__(self, pos):
        super().__init__(pos)
        self.radius = config.REAGENT_RADIUS
        self.seed = int(pos[0]) * 92821 + int(pos[1]) * 68917
        rng = random.Random(self.seed)
        jars = rng.sample(FLAME_TEST_POOL, 3)
        if not any(j in USEFUL_CATIONS for j in jars):
            jars[rng.randrange(3)] = rng.choice(USEFUL_CATIONS)
        self.jars = jars
        self.states = [None, None, None]   # None (desconhecido) | "ok" | "lost"

    @property
    def interactive(self) -> bool:
        return any(state is None for state in self.states)

    @property
    def prompt(self) -> str:
        return f"Analisar: {self.label} (teste de chama)"

    def edge_distance(self, point) -> float:
        return max(0.0, self.pos.distance_to(point) - self.radius)

    def save_state(self) -> dict:
        return {"states": list(self.states)}

    def load_state(self, data: dict) -> None:
        self.states = list(data.get("states", self.states))


class ElectricDoor(Interactable):
    """Porta com trava eletromagnética sem energia: liga com uma pilha improvisada.

    As placas de metal disponíveis e a faixa de tensão da bobina são
    sorteadas pela posição (sempre com solução usando vinagre).
    """
    label = "Porta com trava elétrica"
    blocks_vision = True

    def __init__(self, rect: pygame.Rect):
        from src.minigames.battery import CELLS, generate_lock
        super().__init__(rect.center)
        self.rect = pygame.Rect(rect)
        rng = random.Random(self.rect.x * 49157 ^ self.rect.y * 24593)
        self.plates, self.window = generate_lock(rng)
        self.cells = [(None, None)] * CELLS
        self.electrolyte = None
        self.fuses_blown = 0
        self.unlocked = False

    @property
    def is_open(self) -> bool:
        return self.unlocked

    @property
    def interactive(self) -> bool:
        return not self.unlocked

    @property
    def prompt(self) -> str:
        return f"Montar pilha: {self.label}"

    @property
    def blocking_rect(self):
        return None if self.unlocked else self.rect

    def edge_distance(self, point) -> float:
        return rect_edge_distance(self.rect, point)

    def save_state(self) -> dict:
        return {"unlocked": self.unlocked, "cells": [list(c) for c in self.cells], "electrolyte": self.electrolyte,
                "fuses": self.fuses_blown}

    def load_state(self, data: dict) -> None:
        self.unlocked = data.get("unlocked", False)
        self.cells = [tuple(c) for c in data.get("cells", self.cells)]
        self.electrolyte = data.get("electrolyte")
        self.fuses_blown = data.get("fuses", 0)
