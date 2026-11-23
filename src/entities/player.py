"""Jogador: movimento omnidirecional, posturas, pulo e colisão deslizante.

Apenas lógica — o desenho fica no AssetManager (GDD §6: física desacoplada
da renderização). Vida, armadura e ruído dos passos entram na Etapa 2.
"""
import math
from dataclasses import dataclass, field
from enum import Enum

import pygame

import config


class Posture(Enum):
    SNEAK = "esgueirar"
    WALK = "caminhar"
    RUN = "correr"


SPEED_MULTIPLIER = {
    Posture.SNEAK: config.SPEED_MULT_SNEAK,
    Posture.WALK: config.SPEED_MULT_WALK,
    Posture.RUN: config.SPEED_MULT_RUN,
}


@dataclass
class PlayerControls:
    """Intenções do jogador num quadro, já traduzidas do teclado/mouse."""
    move: pygame.Vector2 = field(default_factory=pygame.Vector2)
    run: bool = False
    sneak: bool = False
    jump: bool = False          # verdadeiro só no quadro em que Espaço foi apertado
    aim: pygame.Vector2 = None  # ponto do mundo para onde o jogador olha (mouse)


class Player:
    def __init__(self, position: pygame.Vector2):
        self.pos = pygame.Vector2(position)
        self.vel = pygame.Vector2()
        self.radius = config.PLAYER_RADIUS
        self.facing = pygame.Vector2(1, 0)
        self.posture = Posture.WALK
        self.jump_timer = 0.0      # > 0 enquanto está no ar
        self.jump_cooldown = 0.0
        self.takeoff_pos = pygame.Vector2(self.pos)

    # ------------------------------------------------------------------
    # Estado derivado
    # ------------------------------------------------------------------
    @property
    def airborne(self) -> bool:
        return self.jump_timer > 0

    @property
    def jump_offset(self) -> float:
        """Altura visual do pulo (0 no chão, JUMP_HEIGHT no ápice)."""
        if not self.airborne:
            return 0.0
        progress = 1 - self.jump_timer / config.JUMP_DURATION
        return math.sin(progress * math.pi) * config.JUMP_HEIGHT

    @property
    def speed(self) -> float:
        return self.vel.length()

    # ------------------------------------------------------------------
    # Atualização
    # ------------------------------------------------------------------
    def update(self, dt: float, controls: PlayerControls, world) -> None:
        self._update_facing(controls)
        self._update_posture(controls)
        self._update_jump_start(dt, controls)
        self._update_velocity(dt, controls)
        self._move(self.vel * dt, world)
        self._update_jump_end(dt, world)

    def _update_facing(self, controls: PlayerControls) -> None:
        if controls.aim is not None:
            to_aim = controls.aim - self.pos
            if to_aim.length_squared() > 1:
                self.facing = to_aim.normalize()
                return
        if self.vel.length_squared() > 1:
            self.facing = self.vel.normalize()

    def _update_posture(self, controls: PlayerControls) -> None:
        if self.airborne:
            return  # a postura não muda no meio do pulo
        if controls.sneak:
            self.posture = Posture.SNEAK
        elif controls.run:
            self.posture = Posture.RUN
        else:
            self.posture = Posture.WALK

    def _target_velocity(self, controls: PlayerControls) -> pygame.Vector2:
        direction = pygame.Vector2(controls.move)
        if direction.length_squared() > 0:
            direction = direction.normalize()  # diagonal não fica mais rápida
        return direction * config.PLAYER_BASE_SPEED * SPEED_MULTIPLIER[self.posture]

    def _update_jump_start(self, dt: float, controls: PlayerControls) -> None:
        self.jump_cooldown = max(0.0, self.jump_cooldown - dt)
        if controls.jump and not self.airborne and self.jump_cooldown == 0:
            self.jump_timer = config.JUMP_DURATION
            self.takeoff_pos = pygame.Vector2(self.pos)
            # Impulso de decolagem na direção pressionada: permite pular um
            # obstáculo mesmo estando encostado nele (velocidade zerada pela colisão).
            if controls.move.length_squared() > 0:
                self.vel = self._target_velocity(controls)

    def _update_velocity(self, dt: float, controls: PlayerControls) -> None:
        if self.airborne:
            return  # no ar mantém o embalo do salto

        target = self._target_velocity(controls)

        # Aproximação exponencial: responsiva e independente do FPS.
        blend = 1 - math.exp(-config.PLAYER_ACCELERATION * dt)
        self.vel += (target - self.vel) * blend
        if target.length_squared() == 0 and self.vel.length_squared() < 1:
            self.vel.update(0, 0)

    def _move(self, displacement: pygame.Vector2, world) -> None:
        # Sub-passos garantem que nunca andamos mais que meio raio por vez.
        distance = displacement.length()
        steps = max(1, math.ceil(distance / (self.radius * 0.5)))
        step = displacement / steps
        include_low = not self.airborne
        for _ in range(steps):
            self.pos += step
            normals = world.resolve_circle(self.pos, self.radius, include_low)
            for normal in normals:
                into_wall = self.vel.dot(normal)
                if into_wall < 0:
                    self.vel -= normal * into_wall  # sobra só a parte que desliza

    def _update_jump_end(self, dt: float, world) -> None:
        if not self.airborne:
            return
        self.jump_timer -= dt
        if self.jump_timer <= 0:
            self.jump_timer = 0.0
            self.jump_cooldown = config.JUMP_COOLDOWN
            # Pulo curto demais (ex.: esgueirando) aterrissa em cima do entulho:
            # o jogador não passa e volta ao ponto de decolagem.
            if world.circle_collides(self.pos, self.radius, include_low=True):
                self.pos = pygame.Vector2(self.takeoff_pos)
                self.vel.update(0, 0)
