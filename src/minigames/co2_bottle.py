"""Garrafa de CO₂: distração sonora arremessável (minigame 2, em tempo real no mundo).

    NaHCO₃ + CH₃COOH → CH₃COONa + H₂O + CO₂↑

Na bancada, o bicarbonato vai embrulhado em papel dentro da garrafa com
vinagre: só reage quando é agitado. Segurar G agita (o CO₂ começa a sair e
a pressão sobe); soltar G arremessa na direção do mouse.
  * pressão baixa no impacto: a tampa só afrouxa e o gás escapa chiando;
  * pressão alta: a garrafa estoura onde cair — quanto mais pressão, mais
    longe o estouro é ouvido (os zumbis vão até lá);
  * passar do limite do plástico (sorteado por garrafa, dentro da faixa
    vermelha do manômetro): estoura na sua mão, perto de você.
A pressão segue a cinética da reação: sobe rápido no começo e desacelera
conforme os reagentes acabam (p = p_máx·(1 − e^(−t/τ))).
"""
import math
import random

import pygame

import config
from src.entities.player import DamageType
from src.systems import vision

ITEM_ID = "garrafa_co2"
P_MAX = 1.25           # pressão final se nada estourasse (escala do manômetro: 1 = topo)
TAU = 1.7              # s — constante de tempo da reação
P_IMPACT = 0.5         # abaixo disso, o impacto só afrouxa a tampa
STRENGTH_RANGE = (0.80, 0.95)   # limite do plástico (desconhecido; a faixa vermelha avisa)
RISK_FROM = 0.78
THROW_RANGE = 330.0    # px
FLIGHT_SPEED = 520.0   # px/s
BANG_RADIUS = (210.0, 430.0)    # raio do som entre P_IMPACT e 1,0
HAND_BURST_RADIUS = 380.0
FIZZLE_RADIUS = 70.0


def pressure_at(t: float) -> float:
    return P_MAX * (1 - math.exp(-t / TAU))


def bang_radius(pressure: float) -> float:
    k = max(0.0, min(1.0, (pressure - P_IMPACT) / (1.0 - P_IMPACT)))
    return BANG_RADIUS[0] + (BANG_RADIUS[1] - BANG_RADIUS[0]) * k


class Bottle:
    def __init__(self, start, end, shaken_time: float, strength: float):
        self.start = pygame.Vector2(start)
        self.end = pygame.Vector2(end)
        self.t = shaken_time
        self.strength = strength
        self.distance = max(1.0, self.start.distance_to(self.end))
        self.flight = 0.0
        self.duration = max(0.25, self.distance / FLIGHT_SPEED)

    @property
    def pressure(self) -> float:
        return pressure_at(self.t)

    @property
    def progress(self) -> float:
        return min(1.0, self.flight / self.duration)

    @property
    def pos(self) -> pygame.Vector2:
        return self.start.lerp(self.end, self.progress)

    @property
    def height(self) -> float:
        return math.sin(math.pi * self.progress) * min(70.0, self.distance * 0.3)


class BottleThrower:
    """Agitar (segurar G), mirar (mouse) e arremessar (soltar G)."""

    def __init__(self, seed: int = 11):
        self.rng = random.Random(seed)
        self.shaking = False
        self.t = 0.0
        self.strength = 1.0
        self.flying = []
        self.rings = []   # [pos, raio, idade, cor] — anel visual do estouro
        self.aim = pygame.Vector2()

    @property
    def pressure(self) -> float:
        return pressure_at(self.t) if self.shaking else 0.0

    def start(self, inventory, hud) -> bool:
        if self.shaking or inventory.count(ITEM_ID) == 0:
            return False
        inventory.remove(ITEM_ID, 1)
        self.shaking = True
        self.t = 0.0
        self.strength = self.rng.uniform(*STRENGTH_RANGE)
        hud.push_message("Agitando! Mire com o mouse e solte G para arremessar", config.COLOR_UI_HIGHLIGHT)
        return True

    def target_for(self, player, world) -> pygame.Vector2:
        """Ponto de queda: na direção do mouse, até o alcance ou a primeira parede."""
        origin = pygame.Vector2(player.pos)
        delta = self.aim - origin
        dist = min(THROW_RANGE, delta.length())
        if dist < 1:
            return origin
        direction = delta / delta.length()
        hit = vision.raycast(world, origin, direction, dist, circles=world.trees)   # fumaça não segura a garrafa
        return origin + direction * max(0.0, min(dist, hit - 10))

    def update(self, dt: float, held: bool, aim, player, world, acoustics, hud, audio) -> None:
        self.aim = pygame.Vector2(aim)
        if self.shaking:
            self.t += dt
            if self.pressure >= self.strength:
                self.shaking = False
                self._burst(player.pos, HAND_BURST_RADIUS, acoustics)
                player.take_damage(config.CO2_HAND_BURST_DAMAGE, DamageType.PHYSICAL)
                hud.push_message("A garrafa estourou na sua mão! Pressão demais.", config.COLOR_UI_BAD)
            elif not held:
                self.shaking = False
                self.flying.append(Bottle(player.pos, self.target_for(player, world), self.t, self.strength))
                audio.play("ui_click", 0.6)
        for bottle in list(self.flying):
            bottle.flight += dt
            bottle.t += dt
            if bottle.pressure >= bottle.strength:   # estourou ainda no ar
                self.flying.remove(bottle)
                self._burst(bottle.pos, bang_radius(bottle.pressure), acoustics)
            elif bottle.progress >= 1.0:
                self.flying.remove(bottle)
                if bottle.pressure >= P_IMPACT:
                    self._burst(bottle.end, bang_radius(bottle.pressure), acoustics)
                else:
                    acoustics.emit(bottle.end, FIZZLE_RADIUS, "garrafa chiou")
                    hud.push_message("Pouca pressão: a tampa só afrouxou e o gás escapou chiando.", config.COLOR_UI_MUTED)
        for ring in self.rings:
            ring[2] += dt
        self.rings = [r for r in self.rings if r[2] < 0.7]

    def _burst(self, pos, radius, acoustics) -> None:
        """O som (bottle_pop) e as partículas saem do evento acústico, como os demais."""
        acoustics.emit(pos, radius, "garrafa estourou")
        self.rings.append([pygame.Vector2(pos), radius, 0.0, (235, 245, 255)])

    # --- desenho ------------------------------------------------------
    def draw(self, surface, camera, assets, player, world) -> None:
        for pos, radius, age, color in self.rings:
            t = age / 0.7
            r = round(18 + 60 * t)
            pygame.draw.circle(surface, color, camera.world_to_screen(pos), r, max(1, round(5 * (1 - t))))
        for bottle in self.flying:
            screen = pygame.Vector2(camera.world_to_screen(bottle.pos))
            pygame.draw.ellipse(surface, (0, 0, 0), (screen.x - 7, screen.y - 3, 14, 6))
            self._bottle_icon(surface, assets, screen - (0, bottle.height), bottle.flight * 14)
        if not self.shaking:
            return
        p = self.pressure
        origin = pygame.Vector2(camera.world_to_screen(player.pos))
        target = self.target_for(player, world)
        tgt = pygame.Vector2(camera.world_to_screen(target))
        # Trajetória pontilhada e onde vai cair (anel = alcance do estouro com a pressão atual).
        dist = origin.distance_to(tgt)
        for k in range(1, 14):
            s = k / 14
            point = origin.lerp(tgt, s) - (0, math.sin(math.pi * s) * min(70.0, dist * 0.3))
            pygame.draw.circle(surface, (235, 240, 245), point, 2)
        ok = p >= P_IMPACT
        mark = (120, 220, 130) if ok else (150, 156, 162)
        pygame.draw.circle(surface, mark, tgt, 10, 2)
        pygame.draw.line(surface, mark, tgt - (14, 0), tgt + (14, 0), 2)
        pygame.draw.line(surface, mark, tgt - (0, 14), tgt + (0, 14), 2)
        if ok:
            ring = pygame.Surface((int(bang_radius(p) * 2) + 4,) * 2, pygame.SRCALPHA)
            c = ring.get_width() // 2
            pygame.draw.circle(ring, (*mark, 40), (c, c), round(bang_radius(p)))
            pygame.draw.circle(ring, (*mark, 120), (c, c), round(bang_radius(p)), 2)
            surface.blit(ring, (tgt.x - c, tgt.y - c))
        # Garrafa tremendo na mão + manômetro em cima da cabeça.
        jitter = pygame.Vector2(math.sin(self.t * 60) * 3, math.cos(self.t * 47) * 2)
        self._bottle_icon(surface, assets, origin + (18, -6) + jitter, math.sin(self.t * 40) * 0.4)
        self._draw_gauge(surface, assets, origin - (0, 62), p)

    @staticmethod
    def _bottle_icon(surface, assets, center, angle: float) -> None:
        if assets.sprite(f"item_{ITEM_ID}") is not None:
            icon = pygame.transform.rotozoom(assets._scaled(f"item_{ITEM_ID}", (30, 30)), math.degrees(angle), 1.0)
            surface.blit(icon, icon.get_rect(center=(round(center[0]), round(center[1]))))
        else:
            pygame.draw.circle(surface, (150, 210, 230), (round(center[0]), round(center[1])), 6)

    def _draw_gauge(self, surface, assets, center, p) -> None:
        radius = 26
        cx, cy = round(center[0]), round(center[1])
        pygame.draw.circle(surface, (16, 18, 22), (cx, cy), radius + 5)
        box = pygame.Rect(0, 0, radius * 2, radius * 2)
        box.center = (cx, cy)

        def ang(value):   # 0 → esquerda embaixo, 1 → direita embaixo (arco de 270°)
            return math.radians(225 - 270 * min(1.0, value))

        zones = [(0.0, P_IMPACT, (150, 156, 162)), (P_IMPACT, RISK_FROM, (90, 200, 110)), (RISK_FROM, 1.0, (225, 70, 60))]
        for lo, hi, color in zones:
            pygame.draw.arc(surface, color, box, ang(hi), ang(lo), 6)
        a = ang(p)
        tip = (cx + math.cos(a) * (radius - 4), cy - math.sin(a) * (radius - 4))
        pygame.draw.line(surface, config.COLOR_UI_TEXT, (cx, cy), tip, 3)
        pygame.draw.circle(surface, config.COLOR_UI_TEXT, (cx, cy), 3)
        if p >= RISK_FROM and math.sin(self.t * 20) > 0:
            assets.text(surface, "!", (cx, cy + radius + 4), "title", config.COLOR_UI_BAD, "midtop")
        elif p < P_IMPACT:
            assets.text(surface, "agite", (cx, cy + radius + 6), "tiny", config.COLOR_UI_MUTED, "midtop")
        else:
            assets.text(surface, "solte G", (cx, cy + radius + 6), "tiny", (120, 220, 130), "midtop")
