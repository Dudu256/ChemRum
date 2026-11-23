"""Propagação sonora por tipo de piso (GDD §5).

    R_som = R_base · k_piso · k_postura

Cada passo do jogador (e cada evento ruidoso do cenário, como o disparo de
uma armadilha) vira um SoundEvent com centro e raio. Enquanto não há áudio
real (Etapa 7), os eventos são desenhados como anéis translúcidos. Os
zumbis (Etapa 5) consultam esta mesma lista para "ouvir": quem estiver
dentro do raio de um som ouve a origem dele. Cada evento tem um `uid`
crescente, para que cada zumbi processe cada som uma única vez.
"""
import itertools
from dataclasses import dataclass, field

import pygame

import config
from src.entities.player import Posture

POSTURE_SOUND_FACTOR = {
    Posture.SNEAK: config.SOUND_K_SNEAK,
    Posture.WALK: config.SOUND_K_WALK,
    Posture.RUN: config.SOUND_K_RUN,
}

POSTURE_STRIDE = {
    Posture.SNEAK: config.STRIDE_SNEAK,
    Posture.WALK: config.STRIDE_WALK,
    Posture.RUN: config.STRIDE_RUN,
}


def sound_radius(floor_k: float, posture_k: float, base: float = config.SOUND_BASE_RADIUS) -> float:
    """R_som = R_base · k_piso · k_postura"""
    return base * floor_k * posture_k


_event_ids = itertools.count(1)


@dataclass
class SoundEvent:
    pos: pygame.Vector2
    radius: float
    source: str           # descrição curta: "passo", "pulo", "armadilha"...
    floor: str = None     # chave do piso, quando o som vem de um passo
    age: float = 0.0
    uid: int = field(default_factory=lambda: next(_event_ids))

    def audible_at(self, point) -> bool:
        return self.pos.distance_to(point) <= self.radius

    @property
    def progress(self) -> float:
        """0 quando nasce, 1 quando o anel termina de expandir."""
        return min(1.0, self.age / config.SOUND_RING_DURATION)

    @property
    def alive(self) -> bool:
        return self.age < config.SOUND_RING_DURATION


class AcousticsSystem:
    def __init__(self):
        self.events = []
        self.last_event = None
        self._stride_progress = 0.0

    def emit(self, pos, radius: float, source: str, floor: str = None) -> SoundEvent:
        event = SoundEvent(pygame.Vector2(pos), radius, source, floor)
        self.events.append(event)
        self.last_event = event
        return event

    def track_player(self, player, world) -> None:
        """Gera os sons de passos e de aterrissagem a partir do estado do jogador."""
        if player.just_landed:
            floor = world.floor_at(player.pos)
            radius = sound_radius(world.floor_coefficient_at(player.pos), config.SOUND_K_JUMP)
            self.emit(player.pos, radius, "pulo", floor)
            self._stride_progress = 0.0
            return

        if player.airborne:
            return  # no ar não há passos

        stride = POSTURE_STRIDE[player.posture]
        if player.distance_moved <= 0:
            # Parado: o próximo passo sai logo no início do movimento.
            self._stride_progress = stride * 0.5
            return

        self._stride_progress += player.distance_moved
        if self._stride_progress >= stride:
            self._stride_progress %= stride
            floor = world.floor_at(player.pos)
            radius = sound_radius(
                world.floor_coefficient_at(player.pos),
                POSTURE_SOUND_FACTOR[player.posture],
            )
            self.emit(player.pos, radius, "passo", floor)

    def update(self, dt: float) -> None:
        for event in self.events:
            event.age += dt
        self.events = [event for event in self.events if event.alive]
