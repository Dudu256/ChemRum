"""Bomba de fumaça de salitre: corta a visão dos zumbis (recompensa do teste de chama).

    4 KNO₃ + 5 C → 2 K₂CO₃ + 3 CO₂ + 2 N₂

O salitre (oxidante) queima o carvão devagar quando compactado; as
partículas de carbonato de potássio formam uma fumaça branca densa. Com F
o jogador acende o pavio e larga a bomba aos pés: depois de um instante a
nuvem cresce, fica parada por alguns segundos e se dissipa. Enquanto
existe, ela entra na visão dos zumbis como um obstáculo opaco (igual a um
tronco de árvore): quem está dentro ou atrás dela não é visto. O chiado é
baixo, mas audível de perto.
"""
import math
import random

import pygame

import config

ITEM_ID = "bomba_fumaca"
FUSE = 0.7          # s até começar a soltar fumaça
GROW = 1.4          # s até o raio máximo
LIFE = 10.0         # s de fumaça (contando o crescimento)
FADE = 2.0          # s finais em que ela se desfaz
MAX_RADIUS = 115.0
BLOCK_FROM = 0.45   # fração do raio máximo a partir da qual já bloqueia a visão


class SmokeCloud:
    def __init__(self, pos, seed: int):
        self.pos = pygame.Vector2(pos)
        self.age = -FUSE
        rng = random.Random(seed)
        self.puffs = [(rng.uniform(0, math.tau), rng.uniform(0.15, 0.85), rng.uniform(0.35, 0.6), rng.uniform(0.3, 1.0),
                       rng.uniform(0, math.tau)) for _ in range(22)]

    @property
    def alive(self) -> bool:
        return self.age < LIFE

    @property
    def radius(self) -> float:
        if self.age <= 0:
            return 0.0
        grow = min(1.0, self.age / GROW)
        fade = min(1.0, max(0.0, (LIFE - self.age) / FADE))
        return MAX_RADIUS * (1 - (1 - grow) ** 2) * (0.75 + 0.25 * fade)

    @property
    def opacity(self) -> float:
        return min(1.0, max(0.0, (LIFE - self.age) / FADE))

    @property
    def blocking(self) -> bool:
        return self.radius > MAX_RADIUS * BLOCK_FROM and self.opacity > 0.35


class SmokeBombs:
    def __init__(self):
        self.clouds = []
        self._count = 0

    def drop(self, pos, inventory, hud) -> bool:
        if inventory.count(ITEM_ID) == 0:
            return False
        inventory.remove(ITEM_ID, 1)
        self._count += 1
        self.clouds.append(SmokeCloud(pos, self._count))
        hud.push_message("Pavio aceso: em instantes a fumaça esconde você dos zumbis", config.COLOR_UI_HIGHLIGHT)
        return True

    def update(self, dt: float, acoustics) -> None:
        for cloud in self.clouds:
            before = cloud.age
            cloud.age += dt
            if before < 0 <= cloud.age:
                acoustics.emit(cloud.pos, config.SMOKE_SOUND_RADIUS, "fumaca")
        self.clouds = [c for c in self.clouds if c.alive]

    def circles(self) -> list:
        """Obstáculos de visão (centro, raio) das nuvens densas o bastante."""
        return [(cloud.pos, cloud.radius) for cloud in self.clouds if cloud.blocking]

    def draw(self, surface, camera, time: float) -> None:
        for cloud in self.clouds:
            center = pygame.Vector2(camera.world_to_screen(cloud.pos))
            if cloud.age < 0:   # pavio chiando
                spark = center + (math.sin(time * 40) * 3, -8)
                pygame.draw.circle(surface, (90, 90, 90), center, 7)
                pygame.draw.circle(surface, (255, 200, 80), spark, 3)
                continue
            r = cloud.radius
            size = int(r * 2.6) + 8
            layer = pygame.Surface((size, size), pygame.SRCALPHA)
            c = size // 2
            alpha = cloud.opacity
            for angle, dist, scale, shade, phase in cloud.puffs:
                swirl = angle + time * 0.25 * (1 if phase > math.pi else -1)
                px = c + math.cos(swirl) * dist * r
                py = c + math.sin(swirl) * dist * r * 0.85 - (cloud.age * 4) % 6
                pr = max(2, round(r * scale * (0.9 + 0.1 * math.sin(time * 1.5 + phase))))
                tone = round(200 + 40 * shade)
                pygame.draw.circle(layer, (tone, tone, tone + 4, round(150 * alpha)), (px, py), pr)
            surface.blit(layer, (center.x - c, center.y - c))
