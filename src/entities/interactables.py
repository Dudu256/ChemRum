"""Objetos do cenário que reagem ao jogador (GDD §3).

Etapa 2: armadilha de urso (dano físico) e nuvem tóxica (dano químico).
Portas trancadas, bancadas e barreiras químicas entram nas Etapas 3 e 4.
"""
import pygame

import config
from src.entities.player import DamageType


class Interactable:
    def __init__(self, pos):
        self.pos = pygame.Vector2(pos)

    def update(self, dt: float, player, acoustics) -> None:
        pass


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

    def update(self, dt: float, player, acoustics) -> None:
        if not self.armed or not self.is_stepped_on(player):
            return
        self.armed = False
        player.take_damage(config.BEAR_TRAP_DAMAGE, DamageType.PHYSICAL)
        acoustics.emit(self.pos, config.BEAR_TRAP_SOUND_RADIUS, "armadilha")


class ToxicCloud(Interactable):
    """Nuvem de gás (Cl2/H2S): dano químico contínuo que ignora a armadura.

    O ritmo do dano é controlado pelos i-frames do jogador
    (TOXIC_DAMAGE a cada INVULNERABILITY_TIME segundos).
    """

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

    def update(self, dt: float, player, acoustics) -> None:
        self.time += dt
        if self.contains(player.pos):
            player.take_damage(config.TOXIC_DAMAGE, DamageType.CHEMICAL)
