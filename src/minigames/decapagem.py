"""Decapagem a quente: regular a chama para soltar a ferrugem (minigame 4).

    Fe₂O₃ + 3 H₂SO₄ → Fe₂(SO₄)₃ + 3 H₂O     (acelerada pelo calor)

A chapa enferrujada fica num banho de ácido sulfúrico diluído; o maçarico
aquece o banho por baixo. Só a chama azul (combustão completa) entrega
calor suficiente: com falta de ar ela fica amarela, fria, suja a bandeja de
fuligem e solta CO; com ar demais, descola e apaga. A vazão de gás cai e
oscila (o cartucho esfria), então é preciso corrigir o ar o tempo todo.

Os reagentes só são gastos quando a decapagem termina: sair antes não
custa nada.
"""
import math
import random

import pygame

import config
from src.entities.player import DamageType
from src.minigames.base import Minigame, blend, glow
from src.minigames.flame import (
    BLOWOUT, COMBUSTION_COMPLETE, COMBUSTION_INCOMPLETE, IGNITE, IGNITE_FAIL, TorchFlame, draw_air_gauge, flame_status,
)
from src.systems.chemistry import pretty_formula
from src.ui.widgets import shade

WORK = 5.0          # "segundos de chama perfeita" para soltar toda a ferrugem
CO_LIMIT = 9.0
RUST = (150, 70, 35)
STEEL = (175, 185, 196)
ACID_FRESH = (235, 225, 150)
ACID_SPENT = (200, 120, 50)   # Fe₂(SO₄)₃ deixa o banho amarelo-ferrugem


class DecapagemGame(Minigame):
    accent = (255, 170, 80)
    return_state = "bench"

    def __init__(self, ctx, recipe, perform):
        super().__init__(ctx)
        self.recipe = recipe
        self.perform = perform           # callback: executa a síntese de verdade (consome e dá a armadura)
        self.flame = TorchFlame(seed=random.randrange(10 ** 6))
        self.progress = 0.0
        self.temperature = 25.0
        self.soot = 0.0
        self.completed = False

    @property
    def torch_on(self) -> bool:
        return self.flame.lit

    @property
    def flame_base(self):
        return (self.rect.left + 330, self.rect.top + 372)

    def handle_key(self, key) -> None:
        if key == pygame.K_SPACE:
            self.flame.ignite()

    def handle_wheel(self, dy: int) -> None:
        self.flame.nudge(dy)

    def update(self, dt: float, inp) -> None:
        super().update(dt, inp)
        flame = self.flame
        if not self.completed:
            flame.update(dt, inp.up, inp.down)
        for event in flame.pop_events():
            if event == BLOWOUT:
                self.ctx.audio.play("steam", 0.4)
                self.puff(*self.flame_base, 6, (200, 200, 200), (6, 12))
            elif event in (IGNITE, IGNITE_FAIL):
                self.ctx.audio.play("ui_click", 0.7)
        if flame.co_exposure > CO_LIMIT:
            flame.co_exposure = 0.0
            self.ctx.player.take_damage(config.CO_DAMAGE, DamageType.CHEMICAL)
            self.ctx.message("Tontura: a chama amarela soltou monóxido de carbono (CO)!", config.COLOR_UI_BAD)
            self.flash_panel(config.COLOR_UI_BAD)
        target_temp = 25 + 70 * flame.heat
        self.temperature += (target_temp - self.temperature) * (1 - math.exp(-dt * 0.9))
        if flame.rich:
            self.soot = min(1.0, self.soot + dt * 0.12)
            if random.random() < 0.3:
                self.puff(self.flame_base[0] + random.uniform(-10, 10), self.flame_base[1] - 120, 1, (40, 40, 40),
                          (5, 10), (-60, -30), (0.8, 1.4))
        if self.completed:
            return
        hot = max(0.0, (self.temperature - 45) / 50)   # a reação só engrena com o banho quente
        self.progress = min(1.0, self.progress + dt * hot ** 1.5 / WORK * 1.6)
        if hot > 0.4 and random.random() < hot * 0.6:
            tray = self._tray_rect()
            self.puff(random.uniform(tray.left + 30, tray.right - 30), tray.top + 14, 1, (250, 245, 220), (2, 4),
                      (-50, -20), (0.3, 0.6))
        if self.progress >= 1.0:
            self.completed = True
            self.flame.lit = False
            outcome = self.perform()
            self.flash_panel(config.COLOR_UI_OK)
            tray = self._tray_rect()
            self.burst(tray.centerx, tray.top, 36, config.COLOR_UI_HIGHLIGHT, 320)
            self.burst(tray.centerx, tray.top, 18, config.COLOR_UI_OK, 240)
            self.close_after(1.4)
            self.outcome = outcome

    def on_close(self) -> None:
        if not self.completed:
            self.ctx.message("Decapagem interrompida: nenhum reagente foi gasto.", config.COLOR_UI_MUTED)

    # --- desenho ------------------------------------------------------
    def _tray_rect(self) -> pygame.Rect:
        bx, by = self.flame_base
        return pygame.Rect(bx - 150, by - 230, 300, 70)

    def _status(self):
        if self.completed:
            return "CHAPA LIMPA!", config.COLOR_UI_OK, "+1 placa de armadura"
        title, color, sub = flame_status(self.flame)
        if self.flame.regime == "ideal":
            if self.temperature < 60:
                return "AQUECENDO O ÁCIDO", (255, 190, 90), "mantenha a chama azul"
            return "SOLTANDO A FERRUGEM", config.COLOR_UI_OK, "não deixe a chama amarelar"
        return title, color, sub

    def draw(self, surface, assets) -> None:
        title, color, sub = self._status()
        rect = self.draw_frame(surface, assets, title, color, sub, pulse=self.completed or self.flame.regime == "apagada")
        tray = self._tray_rect().move(rect.left - self.rect.left, 0)
        bx, by = self.flame_base
        bx += rect.left - self.rect.left
        # Suporte e maçarico em pé por baixo da bandeja.
        for leg in (tray.left + 20, tray.right - 20):
            pygame.draw.line(surface, (90, 96, 104), (leg, tray.bottom), (leg + (-30 if leg < bx else 30), by + 50), 5)
        pygame.draw.rect(surface, (70, 76, 84), (bx - 22, by + 30, 44, 26), border_radius=6)
        pygame.draw.rect(surface, (200, 40, 40), (bx - 16, by + 8, 32, 30), border_radius=5)
        pygame.draw.rect(surface, (180, 186, 194), (bx - 6, by - 4, 12, 16))
        self.flame.draw(surface, (bx, by - 4), 120, 30)
        # Bandeja com o banho de ácido e a chapa.
        acid = blend(ACID_FRESH, ACID_SPENT, self.progress)
        pygame.draw.rect(surface, (120, 126, 134), tray.inflate(10, 6), border_bottom_left_radius=14, border_bottom_right_radius=14)
        pygame.draw.rect(surface, acid, (tray.left, tray.top + 18, tray.width, tray.height - 18),
                         border_bottom_left_radius=10, border_bottom_right_radius=10)
        if self.soot > 0:
            layer = pygame.Surface((tray.width + 10, 16), pygame.SRCALPHA)
            layer.fill((20, 20, 20, round(200 * self.soot)))
            surface.blit(layer, (tray.left - 5, tray.bottom - 10))
        plate = pygame.Rect(tray.left + 50, tray.top - 4, tray.width - 100, 46)
        pygame.draw.rect(surface, blend(RUST, STEEL, self.progress), plate, border_radius=4)
        rng = random.Random(7)
        for _ in range(26):   # manchas de ferrugem que somem com o progresso
            if rng.random() > self.progress:
                spot = (rng.randint(plate.left + 6, plate.right - 6), rng.randint(plate.top + 4, plate.bottom - 4))
                pygame.draw.circle(surface, shade(RUST, rng.uniform(0.7, 1.1)), spot, rng.randint(3, 7))
        if self.progress > 0.6:
            pygame.draw.line(surface, (240, 245, 250), (plate.left + 12, plate.top + 8), (plate.left + 60, plate.top + 8), 2)
        pygame.draw.rect(surface, (60, 40, 30), plate, 2, border_radius=4)
        # Termômetro do banho
        therm = pygame.Rect(tray.right + 40, tray.top - 30, 14, 110)
        pygame.draw.rect(surface, (20, 22, 26), therm.inflate(6, 6), border_radius=7)
        level = therm.bottom - round(therm.height * min(1.0, (self.temperature - 20) / 80))
        pygame.draw.rect(surface, (230, 90, 60), (therm.left + 3, level, therm.width - 6, therm.bottom - level), border_radius=4)
        ideal = therm.bottom - round(therm.height * (60 - 20) / 80)
        pygame.draw.line(surface, config.COLOR_UI_OK, (therm.left - 6, ideal), (therm.right + 6, ideal), 2)
        assets.text(surface, f"{self.temperature:.0f} °C", (therm.centerx, therm.top - 10), "bold", config.COLOR_UI_TEXT, "midbottom")
        self.draw_particles(surface)
        self._draw_progress(surface, assets, rect)
        draw_air_gauge(surface, assets, pygame.Rect(bx - 140, rect.bottom - 56, 280, 14), self.flame, self.time)
        eq = COMBUSTION_INCOMPLETE if self.flame.rich else COMBUSTION_COMPLETE
        assets.text(surface, pretty_formula(eq), (bx, rect.bottom - 22), "tiny",
                    (230, 190, 100) if self.flame.rich else config.COLOR_UI_MUTED, "midtop")

    def _draw_progress(self, surface, assets, rect) -> None:
        center = (rect.right - 170, rect.top + 200)
        radius = 70
        pygame.draw.circle(surface, (30, 36, 42), center, radius + 6)
        pygame.draw.circle(surface, (50, 58, 64), center, radius, 10)
        if self.progress > 0:
            box = pygame.Rect(0, 0, radius * 2, radius * 2)
            box.center = center
            pygame.draw.arc(surface, config.COLOR_UI_OK, box, math.pi / 2 - self.progress * math.tau, math.pi / 2, 10)
        assets.draw_effect_icon(surface, "armor", center, 64)
        if not self.completed:
            veil = pygame.Surface((80, 80), pygame.SRCALPHA)
            veil.fill((30, 36, 42, round(170 * (1 - self.progress))))
            surface.blit(veil, (center[0] - 40, center[1] - 40))
        else:
            glow(surface, center, 90, config.COLOR_UI_OK, 26)
        assets.text(surface, f"{round(self.progress * 100)}%", (center[0], center[1] + radius + 16), "title",
                    config.COLOR_UI_TEXT, "midtop")
        assets.text(surface, pretty_formula(self.recipe.equation), (center[0], center[1] + radius + 46), "tiny",
                    config.COLOR_UI_MUTED, "midtop")
        hints = (("W/S", "mais / menos ar"), ("roda", "ajuste fino"), ("Espaço", "acender"))
        for i, (key, text) in enumerate(hints):
            y = rect.bottom - 96 + i * 20
            assets.text(surface, key, (rect.right - 190, y), "tiny", config.COLOR_UI_TEXT, "topright")
            assets.text(surface, text, (rect.right - 182, y), "tiny", config.COLOR_UI_MUTED)
