"""Jogador: movimento omnidirecional, posturas, pulo, colisão deslizante,
vida discreta e armadura.

Apenas lógica — o desenho fica no AssetManager (GDD §6: física desacoplada
da renderização). O ruído dos passos é calculado pelo sistema de acústica,
que lê `distance_moved` e `just_landed` a cada quadro.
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


class DamageType(Enum):
    PHYSICAL = "fisico"    # armadilhas, zumbis, estilhaços: armadura absorve primeiro
    CHEMICAL = "quimico"   # gases tóxicos: ignora armadura (GDD §3)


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

        # Informações do último quadro, lidas pela acústica.
        self.distance_moved = 0.0
        self.just_landed = False

        # Sobrevivência (GDD §3)
        self.max_life = config.PLAYER_MAX_LIFE
        self.life = config.PLAYER_MAX_LIFE
        self.max_armor = config.PLAYER_MAX_ARMOR
        self.armor = config.PLAYER_START_ARMOR
        self.invulnerable_timer = 0.0
        self.gas_filter_timer = 0.0   # > 0: filtro improvisado protege contra gás

    # ------------------------------------------------------------------
    # Vida e armadura
    # ------------------------------------------------------------------
    @property
    def is_dead(self) -> bool:
        return self.life <= 0

    @property
    def invulnerable(self) -> bool:
        return self.invulnerable_timer > 0

    def take_damage(self, amount: float, damage_type: DamageType) -> bool:
        """Aplica dano respeitando i-frames. Devolve True se o dano foi aplicado.

        Dano físico é descontado primeiro da armadura; dano químico vai
        direto para a vida.
        """
        if self.invulnerable or self.is_dead or amount <= 0:
            return False
        if damage_type is DamageType.PHYSICAL:
            absorbed = min(self.armor, amount)
            self.armor -= absorbed
            amount -= absorbed
        self.life = max(0.0, self.life - amount)
        self.invulnerable_timer = config.INVULNERABILITY_TIME
        return True

    def heal(self, amount: float) -> None:
        self.life = min(self.max_life, self.life + amount)

    def add_armor(self, amount: float) -> None:
        self.armor = min(self.max_armor, self.armor + amount)

    @property
    def has_gas_filter(self) -> bool:
        return self.gas_filter_timer > 0

    def equip_gas_filter(self, seconds: float) -> None:
        """Filtros se somam até o limite configurado."""
        self.gas_filter_timer = min(config.GAS_FILTER_MAX_TIME, self.gas_filter_timer + seconds)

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
        start = pygame.Vector2(self.pos)
        self.just_landed = False
        self.invulnerable_timer = max(0.0, self.invulnerable_timer - dt)
        self.gas_filter_timer = max(0.0, self.gas_filter_timer - dt)

        self._update_facing(controls)
        self._update_posture(controls)
        self._update_jump_start(dt, controls, world)
        self._update_velocity(dt, controls, world)
        self._move(self.vel * dt, world)
        self._update_jump_end(dt, world)

        self.distance_moved = self.pos.distance_to(start)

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

    def _target_velocity(self, controls: PlayerControls, world) -> pygame.Vector2:
        direction = pygame.Vector2(controls.move)
        if direction.length_squared() > 0:
            direction = direction.normalize()  # diagonal não fica mais rápida
        terrain = world.movement_factor_at(self.pos)  # ex.: poça de ácido atola
        return direction * config.PLAYER_BASE_SPEED * SPEED_MULTIPLIER[self.posture] * terrain

    def _update_jump_start(self, dt: float, controls: PlayerControls, world) -> None:
        self.jump_cooldown = max(0.0, self.jump_cooldown - dt)
        if controls.jump and not self.airborne and self.jump_cooldown == 0:
            self.jump_timer = config.JUMP_DURATION
            self.takeoff_pos = pygame.Vector2(self.pos)
            # Impulso de decolagem na direção pressionada: permite pular um
            # obstáculo mesmo estando encostado nele (velocidade zerada pela colisão).
            if controls.move.length_squared() > 0:
                self.vel = self._target_velocity(controls, world)

    def _update_velocity(self, dt: float, controls: PlayerControls, world) -> None:
        if self.airborne:
            return  # no ar mantém o embalo do salto

        target = self._target_velocity(controls, world)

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
            self.just_landed = True
            # Pulo curto demais (ex.: esgueirando) aterrissa em cima do entulho:
            # o jogador não passa e volta ao ponto de decolagem.
            if world.circle_collides(self.pos, self.radius, include_low=True):
                self.pos = pygame.Vector2(self.takeoff_pos)
                self.vel.update(0, 0)
