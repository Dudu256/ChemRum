"""Chama do maçarico a butano: proporção ar/combustível (minigame 4).

    combustão completa:    2 C₄H₁₀ + 13 O₂ → 8 CO₂ + 10 H₂O   (chama azul, quente)
    falta de ar:           ... → CO + C (fuligem)             (chama amarela, fria, tóxica)
    ar demais:             a mistura sai mais rápido do que a chama se propaga: apaga

λ = (ar que entra) / (ar estequiométrico). O jogador regula a válvula de ar
(W/S, ↑/↓ ou roda do mouse), mas a vazão de gás oscila e cai aos poucos
(o cartucho esfria enquanto o butano evapora), então o λ escorrega e
precisa de correção constante. Usada pelo teste de chama (a cor só aparece
numa chama azul, não-luminosa) e pela decapagem (só a chama azul esquenta
a ponto de soltar a ferrugem).
"""
import math
import random

import pygame

import config
from src.minigames.base import blend, glow, smoothstep

LAMBDA_MIN, LAMBDA_MAX = 0.3, 1.7   # faixa desenhada no medidor
BLUE_FROM, BLUE_TO = 0.85, 1.2      # chama azul "boa"
RICH_LIMIT = 0.75                   # abaixo: combustão incompleta (CO + fuligem)
BLOWOUT_LAMBDA = 1.45               # acima disso, por um instante, a chama apaga
IGNITE_LIMIT = 1.3                  # com ar demais o acendedor não pega
AIR_SPEED = 0.45                    # abertura da válvula por segundo (W/S)
AIR_STEP = 0.035                    # por "clique" da roda do mouse
AIR_FLOW = 1.6                      # válvula toda aberta = 1,6x o ar estequiométrico (com gás cheio)

BLOWOUT, IGNITE, IGNITE_FAIL = "apagou", "acendeu", "nao_pegou"


class TorchFlame:
    def __init__(self, seed: int = 0, air: float = 0.32):
        rng = random.Random(seed)
        self.air = air                     # válvula de ar, 0..1 (começa fechada: chama amarela)
        self.lit = True
        self.time = 0.0
        self.lean_timer = 0.0
        self.spark_timer = 0.0
        self.co_exposure = 0.0             # s acumulados de chama "suja" (vira dano se passar do limite)
        self.events = []
        self._phases = (rng.uniform(0, math.tau), rng.uniform(0, math.tau), rng.uniform(0, math.tau))
        self.drop = rng.uniform(0.18, 0.26)   # quanto a vazão cai com o cartucho esfriando

    # --- modelo -----------------------------------------------------
    @property
    def gas(self) -> float:
        """Vazão relativa de butano: cai aos poucos e oscila (o jogador precisa corrigir o ar)."""
        p0, p1, p2 = self._phases
        cooling = 1.0 - self.drop * (1 - math.exp(-self.time / 14.0))
        wobble = 0.07 * math.sin(self.time * 0.8 + p0) + 0.045 * math.sin(self.time * 2.1 + p1) \
            + 0.02 * math.sin(self.time * 5.3 + p2)
        return max(0.3, cooling + wobble)

    @property
    def lam(self) -> float:
        return self.air * AIR_FLOW / self.gas

    @property
    def blue(self) -> float:
        """0 = chama amarela luminosa, 1 = chama azul (não-luminosa)."""
        return smoothstep(0.62, 0.92, self.lam) if self.lit else 0.0

    @property
    def heat(self) -> float:
        """Calor útil entregue (0..1): máximo perto da estequiometria."""
        if not self.lit:
            return 0.0
        lam = self.lam
        width = 0.2 if lam < 1.0 else 0.28
        return 0.25 + 0.75 * math.exp(-((lam - 1.02) / width) ** 2)

    @property
    def rich(self) -> bool:
        return self.lit and self.lam < RICH_LIMIT

    @property
    def good(self) -> bool:
        return self.lit and BLUE_FROM <= self.lam <= BLUE_TO

    @property
    def regime(self) -> str:
        if not self.lit:
            return "apagada"
        if self.lam < RICH_LIMIT:
            return "falta_ar"
        if self.lam <= BLUE_TO:
            return "ideal" if self.lam >= BLUE_FROM else "quase"
        return "ar_demais"

    def update(self, dt: float, more_air: bool = False, less_air: bool = False) -> None:
        self.time += dt
        self.spark_timer = max(0.0, self.spark_timer - dt)
        self.air = max(0.0, min(1.0, self.air + (more_air - less_air) * AIR_SPEED * dt))
        if not self.lit:
            self.lean_timer = 0.0
            self.co_exposure = max(0.0, self.co_exposure - dt * 0.5)
            return
        if self.lam > BLOWOUT_LAMBDA:
            self.lean_timer += dt
            if self.lean_timer > 0.3:
                self.lit = False
                self.events.append(BLOWOUT)
        else:
            self.lean_timer = 0.0
        if self.rich:
            self.co_exposure += dt * (1.0 + (RICH_LIMIT - self.lam) * 2)
        else:
            self.co_exposure = max(0.0, self.co_exposure - dt * 0.5)

    def nudge(self, steps: int) -> None:
        self.air = max(0.0, min(1.0, self.air + steps * AIR_STEP))

    def ignite(self) -> None:
        if self.lit:
            return
        self.spark_timer = 0.15
        if self.lam > IGNITE_LIMIT:
            self.events.append(IGNITE_FAIL)
        else:
            self.lit = True
            self.events.append(IGNITE)

    def pop_events(self) -> list:
        events, self.events = self.events, []
        return events

    # --- desenho ----------------------------------------------------
    def inner_height(self, height: float) -> float:
        """Altura do cone interno azul (encurta e afia com mais ar)."""
        return height * (0.42 - 0.18 * smoothstep(0.85, 1.4, self.lam))

    def flame_height(self, height: float) -> float:
        b = self.blue
        return height * (1.35 - 0.45 * b - 0.15 * smoothstep(1.1, 1.45, self.lam))

    def hot_spot(self, base, height: float):
        """Região mais quente: logo acima da ponta do cone interno (onde se põe a amostra)."""
        lift = self.lift(height)
        return pygame.Vector2(base[0], base[1] - lift - self.inner_height(height) - height * 0.12)

    def lift(self, height: float) -> float:
        """Com ar demais a chama "descola" do bico antes de apagar."""
        return height * 0.35 * smoothstep(1.2, BLOWOUT_LAMBDA, self.lam) if self.lit else 0.0

    def draw(self, surface, base, height: float = 130.0, width: float = 30.0, tint=None, tint_strength=0.0) -> None:
        """Chama vertical saindo de `base`. `tint` = cor de emissão de uma amostra (teste de chama)."""
        x, y = base
        if not self.lit:
            if self.spark_timer > 0:
                for k in range(5):
                    a = random.uniform(-2.6, -0.5)
                    pygame.draw.line(surface, (255, 240, 180), (x, y - 6),
                                     (x + math.cos(a) * random.uniform(6, 16), y - 6 + math.sin(a) * random.uniform(6, 16)), 2)
            return
        t = self.time
        b = self.blue
        lam = self.lam
        lift = self.lift(height)
        total = self.flame_height(height)
        sway = 3 + 6 * (1 - b) + 7 * smoothstep(1.15, 1.45, lam)
        roar = 0.04 + 0.12 * smoothstep(1.1, 1.45, lam)

        layer = pygame.Surface(surface.get_size(), pygame.SRCALPHA)
        # Envoltório externo: amarelo luminoso (fuligem incandescente) ou azul-violeta translúcido.
        luminous = blend((255, 196, 70), (255, 235, 150), 0.3)
        outer = blend(luminous, (120, 120, 255), b)
        alpha = round(235 - 130 * b)
        if tint is not None and tint_strength > 0:
            outer = blend(outer, tint, min(1.0, tint_strength))
            alpha = round(alpha + (235 - alpha) * min(1.0, tint_strength))
        h = total * (1 + roar * math.sin(t * 31) + 0.5 * roar * math.sin(t * 57))
        pygame.draw.polygon(layer, (*outer, alpha), self._shape(x, y - lift, width * (1.15 - 0.2 * b), h, sway, t, 1.0))
        if b < 0.9:  # miolo laranja da chama amarela
            core = blend((255, 150, 40), (255, 210, 120), b)
            pygame.draw.polygon(layer, (*core, round(200 * (1 - b))), self._shape(x, y - lift, width * 0.6, h * 0.6, sway * 0.7, t + 1, 0.8))
        if b > 0.05:  # cone interno azul
            inner_h = self.inner_height(height)
            inner = blend((90, 140, 255), (150, 230, 255), smoothstep(0.9, 1.2, lam))
            pygame.draw.polygon(layer, (*inner, round(240 * b)),
                                self._shape(x, y - lift, width * 0.5, inner_h, 0.8, t, 0.3))
        surface.blit(layer, (0, 0))
        glow(surface, (round(x), round(y - lift - h * 0.35)), round(width * 2.2),
             blend((255, 170, 60), tint or (120, 150, 255), b if tint is None else 0.6), 18 + round(10 * (1 - b)))

    @staticmethod
    def _shape(x, y, width, height, sway, t, wave):
        """Contorno de uma língua de fogo: larga embaixo, ponta que balança."""
        left, right = [], []
        steps = 12
        for i in range(steps + 1):
            s = i / steps
            half = width * 0.5 * (math.sin(math.pi * (0.18 + 0.82 * s)) ** 0.8) * (1 - s) ** 0.35
            off = math.sin(t * 9 + s * 4) * sway * s * wave + math.sin(t * 17 + s * 7) * sway * 0.3 * s * wave
            yy = y - height * s
            left.append((x + off - half, yy))
            right.append((x + off + half, yy))
        return left + right[::-1]


def draw_air_gauge(surface, assets, rect: pygame.Rect, flame: TorchFlame, time: float) -> None:
    """Medidor horizontal da proporção ar/gás: FALTA AR | IDEAL | APAGA."""
    def x_of(lam):
        return rect.left + rect.width * (min(max(lam, LAMBDA_MIN), LAMBDA_MAX) - LAMBDA_MIN) / (LAMBDA_MAX - LAMBDA_MIN)

    pygame.draw.rect(surface, (14, 16, 18), rect.inflate(8, 8), border_radius=8)
    zones = [(LAMBDA_MIN, RICH_LIMIT, (190, 140, 40)), (RICH_LIMIT, BLUE_FROM, (150, 150, 90)),
             (BLUE_FROM, BLUE_TO, (60, 120, 230)), (BLUE_TO, BLOWOUT_LAMBDA, (120, 130, 145)),
             (BLOWOUT_LAMBDA, LAMBDA_MAX, (60, 62, 68))]
    for lo, hi, color in zones:
        zone = pygame.Rect(round(x_of(lo)), rect.top, round(x_of(hi) - x_of(lo)) + 1, rect.height)
        pygame.draw.rect(surface, color, zone)
    pygame.draw.rect(surface, (8, 10, 12), rect, 2, border_radius=4)
    labels = [((LAMBDA_MIN + RICH_LIMIT) / 2, "FALTA AR", (255, 220, 140)),
              ((BLUE_FROM + BLUE_TO) / 2, "IDEAL", (200, 225, 255)),
              ((BLOWOUT_LAMBDA + LAMBDA_MAX) / 2, "APAGA", (170, 176, 184))]
    for lam, text, color in labels:
        assets.text(surface, text, (x_of(lam), rect.bottom + 4), "tiny", color, "midtop")
    if flame.good:
        pygame.draw.rect(surface, (160, 210, 255), pygame.Rect(round(x_of(BLUE_FROM)), rect.top - 3,
                                                                round(x_of(BLUE_TO) - x_of(BLUE_FROM)), rect.height + 6),
                         2 + round(math.sin(time * 8) > 0), border_radius=3)
    px = x_of(flame.lam) if flame.lit else x_of(LAMBDA_MAX)
    pygame.draw.polygon(surface, config.COLOR_UI_TEXT, [(px, rect.top - 2), (px - 8, rect.top - 14), (px + 8, rect.top - 14)])
    pygame.draw.line(surface, config.COLOR_UI_TEXT, (px, rect.top), (px, rect.bottom), 2)
    assets.text(surface, "AR", (rect.left - 12, rect.centery), "bold", config.COLOR_UI_MUTED, "midright")


def flame_status(flame: TorchFlame):
    """(título, cor, subtítulo) a partir do regime da chama."""
    regime = flame.regime
    if regime == "apagada":
        return "APAGOU!", config.COLOR_UI_BAD, "feche um pouco o ar (S) e acenda (Espaço)"
    if regime == "falta_ar":
        return "FALTA AR", (255, 200, 80), "chama amarela: fuligem e CO — abra o ar (W)"
    if regime == "ar_demais":
        return "AR DEMAIS", (190, 200, 215), "a chama vai descolar e apagar — feche o ar (S)"
    if regime == "quase":
        return "QUASE AZUL", (170, 200, 255), "abra mais um pouco o ar (W)"
    return "CHAMA AZUL!", (140, 190, 255), "combustão completa: mantenha assim"


COMBUSTION_COMPLETE = "2C4H10 + 13O2 → 8CO2 + 10H2O"
COMBUSTION_INCOMPLETE = "falta O2: C4H10 + O2 → CO + C (fuligem) + H2O"
