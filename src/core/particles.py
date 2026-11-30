"""Partículas de feedback visual (Roteiro Etapa 8).

Puramente visuais: nascem dos mesmos SoundEvent da acústica (reação ->
bolhas de CO2 + fumaça, vapor, faíscas da armadilha/fechadura, poeira da
aterrissagem) e nunca afetam a lógica do jogo.
"""
import math
import random
from dataclasses import dataclass

import pygame

MAX_PARTICLES = 700

# kind: (cor, vida mínima, vida máxima, velocidade, tamanho, gravidade, sobe)
KINDS = {
    "bubble": ((235, 250, 240), 0.5, 1.1, 22, 3, 0, 30),
    "smoke":  ((170, 175, 170), 0.9, 1.8, 18, 7, 0, 22),
    "steam":  ((230, 235, 240), 0.6, 1.2, 30, 6, 0, 40),
    "spark":  ((255, 210, 90), 0.25, 0.55, 150, 2, 260, 0),
    "dust":   ((150, 130, 100), 0.3, 0.6, 70, 3, 0, 0),
}

# origem do som -> [(tipo, quantidade, espalhamento em px)]
EVENT_EFFECTS = {
    "reacao": [("bubble", 26, 34), ("smoke", 10, 26)],
    "termita": [("spark", 80, 14), ("smoke", 30, 26)],
    "vapor": [("steam", 18, 14)],
    "armadilha": [("spark", 16, 6)],
    "molas travaram": [("spark", 10, 6)],
    "chave escorregou": [("spark", 6, 4)],
    "porta destrancada": [("dust", 12, 18)],
    "pulo": [("dust", 8, 10)],
    "garrafa estourou": [("steam", 26, 12), ("dust", 14, 10)],
    "garrafa chiou": [("steam", 12, 8)],
    "faisca": [("spark", 30, 6)],
    "fumaca": [("smoke", 30, 20)],
}


@dataclass
class Particle:
    kind: str
    pos: pygame.Vector2
    vel: pygame.Vector2
    life: float
    max_life: float
    size: float


class ParticleSystem:
    def __init__(self, seed: int = 7):
        self.particles = []
        self.rng = random.Random(seed)

    def emit(self, kind: str, pos, count: int, spread: float) -> None:
        color, life_min, life_max, speed, size, gravity, rise = KINDS[kind]
        for _ in range(count):
            if len(self.particles) >= MAX_PARTICLES:
                return
            angle = self.rng.uniform(0, math.tau)
            offset = pygame.Vector2(math.cos(angle), math.sin(angle)) * self.rng.uniform(0, spread)
            vel = pygame.Vector2(math.cos(angle), math.sin(angle)) * self.rng.uniform(0.3, 1.0) * speed
            vel.y -= rise
            life = self.rng.uniform(life_min, life_max)
            self.particles.append(Particle(kind, pygame.Vector2(pos) + offset, vel, life, life,
                                           size * self.rng.uniform(0.7, 1.3)))

    def on_sound_event(self, event) -> None:
        for kind, count, spread in EVENT_EFFECTS.get(event.source, ()):
            self.emit(kind, event.pos, count, spread)

    def update(self, dt: float) -> None:
        alive = []
        for particle in self.particles:
            particle.life -= dt
            if particle.life <= 0:
                continue
            gravity = KINDS[particle.kind][5]
            particle.vel.y += gravity * dt
            particle.vel *= 0.98
            particle.pos += particle.vel * dt
            alive.append(particle)
        self.particles = alive

    def draw(self, overlay: pygame.Surface, camera) -> list:
        """Desenha numa camada translúcida (SRCALPHA); devolve as áreas pintadas."""
        view = camera.view_rect.inflate(40, 40)
        painted = []
        for particle in self.particles:
            if not view.collidepoint(particle.pos):
                continue
            t = particle.life / particle.max_life
            color = KINDS[particle.kind][0]
            size = particle.size * (1.6 - 0.6 * t) if particle.kind in ("smoke", "steam") else particle.size
            alpha = round(200 * t)
            center = camera.world_to_screen(particle.pos)
            width = 1 if particle.kind == "bubble" else 0
            painted.append(pygame.draw.circle(overlay, (*color, alpha), center, max(1, round(size)), width))
        return painted
