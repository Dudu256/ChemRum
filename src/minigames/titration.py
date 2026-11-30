"""Titulação: neutralizar a poça de ácido gota a gota (minigame 1).

    H₂SO₄ + 2 NaOH → Na₂SO₄ + 2 H₂O            (base forte)
    H₂SO₄ + 2 NaHCO₃ → Na₂SO₄ + 2 H₂O + 2 CO₂↑  (base fraca: efervesce)

A bureta pinga a base sobre a poça; um indicador universal colore o
líquido pelo pH (vermelho = ácido, verde = neutro, azul/violeta = básico).
O objetivo é parar no verde (pH 6–8):
  * as gotas que já estão caindo continuam caindo depois que você solta;
  * o agitador demora um instante para homogeneizar a cor;
  * perto do ponto de equivalência, a mancha de cor de cada gota demora
    mais para sumir (é a dica que os químicos usam de verdade).

Parar antes deixa a poça menor, mas ainda ácida (dá para voltar depois).
Passar do ponto desperdiça base; com NaOH o pH dispara (cáustico) e
respinga. Com NaHCO₃ (base fraca) o pH quase não passa de 8,3: errar é
mais difícil, mas ele borbulha CO₂.

Carbonato de cálcio (pedras) continua sendo aplicado direto: é sólido e
para de reagir sozinho quando o ácido acaba, então não precisa de bureta.
"""
import math
import random

import pygame

import config
from src.entities.player import DamageType
from src.minigames.base import Minigame, blend, glow, gradient_color, smoothstep
from src.systems.chemistry import pretty_formula
from src.ui.widgets import shade

TITRATION_ITEMS = ("NaOH", "NaHCO3")   # bases líquidas/solúveis: vão pela bureta
DROPS_PER_PUDDLE = 50                  # gotas para neutralizar a poça inteira
FALL_TIME = 0.32                       # s da ponta da bureta até a poça
MIX_RATE = 2.6                         # 1/s — homogeneização pelo agitador
GREEN_LOW, GREEN_HIGH = 6.0, 8.0
CAUSTIC_PH = 10.0

# Indicador universal: cor por pH.
INDICATOR = [
    (0.0, (200, 30, 40)), (2.5, (225, 50, 40)), (4.0, (240, 120, 40)), (5.0, (245, 175, 40)),
    (6.0, (225, 215, 60)), (7.0, (70, 180, 70)), (8.0, (40, 150, 140)), (9.0, (50, 100, 200)),
    (10.0, (70, 60, 175)), (11.5, (110, 40, 150)), (14.0, (90, 20, 110)),
]


def indicator_color(ph: float):
    return gradient_color(INDICATOR, ph)


def ph_of(f: float, weak: bool) -> float:
    """pH da poça em função da fração neutralizada f (1 = ponto de equivalência).

    Curva simplificada (raiz em vez de log) para o salto ocupar algumas gotas.
    Base fraca: depois da equivalência o excesso de bicarbonato tampona perto de 8,3.
    """
    if f < 1:
        return 7.0 - 6.0 * math.sqrt(1 - f)
    if weak:
        return 7.0 + 1.3 * (1 - math.exp(-(f - 1) / 0.04))
    return 7.0 + 6.0 * math.sqrt(min(1.0, f - 1))


class TitrationGame(Minigame):
    accent = (90, 200, 120)

    def __init__(self, ctx, puddle, item_id: str, recipe):
        super().__init__(ctx, puddle.pos)
        self.puddle = puddle
        self.item_id = item_id
        self.recipe = recipe
        self.weak = item_id == "NaHCO3"
        self.per_mol = recipe.reagents[item_id]
        self.total_doses = self.per_mol * puddle.initial_amount
        self.drop = self.total_doses / DROPS_PER_PUDDLE
        self.f0 = 1 - puddle.amount / puddle.initial_amount
        self.added = 0.0               # doses que já caíram na poça nesta sessão
        self.mixed_f = self.f0
        self.open_bottle = puddle.open_bottle.get(item_id, 0.0)   # frasco aberto de antes
        self.in_flight = []            # [tempo restante, deslocamento x]
        self.blobs = []                # [x, idade, vida, cor]
        self.hold = 0.0
        self.drop_debt = 0.0
        self.was_held = False
        self.result = None             # (título, cor, subtítulo) depois de concluir
        self.lingering = 0.0           # quanto a última mancha demorou: dica de "quase lá"

    # --- química ------------------------------------------------------
    @property
    def f(self) -> float:
        return self.f0 + self.added / self.total_doses

    @property
    def ph(self) -> float:
        return ph_of(self.f, self.weak)

    @property
    def mixed_ph(self) -> float:
        return ph_of(self.mixed_f, self.weak)

    @property
    def doses_left(self) -> float:
        return self.ctx.inventory.count(self.item_id) + self.open_bottle

    def _take_drop(self) -> bool:
        """Tira uma gota do frasco aberto (abre outro do inventário se precisar)."""
        if self.open_bottle < self.drop - 1e-9:
            if self.ctx.inventory.count(self.item_id) == 0:
                return False
            self.ctx.inventory.remove(self.item_id, 1)
            self.open_bottle += 1.0
        self.open_bottle -= self.drop
        return True

    def _release_drop(self) -> None:
        if self.finishing:
            return
        if not self._take_drop():
            return
        self.in_flight.append([FALL_TIME, random.uniform(-6, 6)])
        self.ctx.audio.play("ui_click", 0.25)

    def _land(self, offset: float) -> None:
        self.added += self.drop
        local_ph = 8.6 if self.weak else 12.5
        f = self.f
        life = 0.35 + 2.6 * smoothstep(0.82, 1.0, f) if f < 1 else 3.0
        self.blobs.append([offset, 0.0, life, indicator_color(local_ph)])
        self.lingering = life
        if self.weak and f < 1.02:   # CO₂
            self.puff(self.drop_x + offset, self.surface_y - 4, 3, (240, 250, 245), (3, 6), (-70, -30), (0.4, 0.8))

    # --- entrada ------------------------------------------------------
    def handle_key(self, key) -> None:
        if key in config.KEYS_INTERACT or key in config.KEYS_BENCH_MIX:
            self.conclude()

    def handle_click(self, point, button: int) -> None:
        if button == 1 and getattr(self, "_conclude_rect", None) and self._conclude_rect.collidepoint(point):
            self.conclude()

    def conclude(self) -> None:
        if self.finishing:
            return
        for drop in self.in_flight:   # o que já estava caindo cai
            self._land(drop[1])
        self.in_flight.clear()
        self.mixed_f = self.f
        self.result = self._result_banner()
        self.close_after(1.0)

    def update(self, dt: float, inp) -> None:
        super().update(dt, inp)
        held = inp.primary and not self.finishing and not self._on_conclude(inp)
        if held:
            if not self.was_held:
                self._release_drop()     # toque = uma gota
                self.drop_debt = -0.25   # pausa antes do jorro contínuo
            self.hold += dt
            rate = min(11.0, 2.5 + 9.0 * max(0.0, self.hold - 0.25))
            self.drop_debt += dt * rate
            while self.drop_debt >= 1:
                self.drop_debt -= 1
                self._release_drop()
        else:
            self.hold = 0.0
            self.drop_debt = 0.0
        self.was_held = held
        landed = []
        for drop in self.in_flight:
            drop[0] -= dt
            if drop[0] <= 0:
                landed.append(drop)
        for drop in landed:
            self.in_flight.remove(drop)
            self._land(drop[1])
        self.mixed_f += (self.f - self.mixed_f) * (1 - math.exp(-MIX_RATE * dt))
        for blob in self.blobs:
            blob[1] += dt
        self.blobs = [b for b in self.blobs if b[1] < b[2]][-40:]
        if self.f - self.mixed_f > 0.002 and random.random() < 0.5:   # neutralização em andamento: bolhinhas
            self.puff(self.drop_x + random.uniform(-150, 150), self.surface_y + 4, 1, (245, 245, 240), (2, 4),
                      (-40, -15), (0.3, 0.6))

    def _on_conclude(self, inp) -> bool:
        rect = getattr(self, "_conclude_rect", None)
        return rect is not None and rect.collidepoint(inp.mouse)

    # --- resultado ----------------------------------------------------
    def _result_banner(self):
        ph = self.ph
        if self.added <= 0:
            return "NADA PINGADO", config.COLOR_UI_MUTED, ""
        if ph < GREEN_LOW:
            return "AINDA ÁCIDA", (240, 140, 60), "a poça encolheu: volte com mais base"
        if ph <= GREEN_HIGH:
            return "NEUTRALIZADA!", config.COLOR_UI_OK, f"pH {ph:.1f}".replace(".", ",")
        return "PASSOU DO PONTO", (120, 120, 230), "base em excesso desperdiçada"

    def on_close(self) -> None:
        for drop in self.in_flight:
            self._land(drop[1])
        self.in_flight.clear()
        puddle, ctx = self.puddle, self.ctx
        puddle.open_bottle[self.item_id] = self.open_bottle
        if self.added <= 0:
            return
        formula = ctx.chemistry.items.formula(self.item_id)
        ph = self.ph
        discovered = ctx.notebook.discover(self.recipe.id)
        if discovered:
            ctx.message(f"Nova reação no caderno: {self.recipe.name}", config.COLOR_UI_HIGHLIGHT)
            ctx.score.add(config.SCORE_DISCOVERY, "descoberta")
        if ph >= GREEN_LOW:   # acabou o ácido
            puddle.consume(puddle.amount, self.recipe)
            ctx.acoustics.emit(puddle.pos, self.recipe.sound_radius, self.recipe.sound_source)
            if ph <= GREEN_HIGH:
                precise = abs(ph - 7.0) <= 0.6
                ctx.score.clean_action(config.SCORE_REACTION_COMPLETE * (config.SCORE_TITRATION_PRECISE if precise else 1.0),
                                       "titulação precisa" if precise else "titulação")
                ctx.message(f"Poça neutralizada no ponto certo (pH {ph:.1f})".replace(".", ","), config.COLOR_UI_OK)
                ctx.audio.play("mix_ok", 0.7)
            else:
                ctx.score.waste()
                ctx.message(f"Passou do ponto: pH {ph:.1f} — {formula} em excesso desperdiçado".replace(".", ","),
                            config.COLOR_UI_BAD)
                if ph > CAUSTIC_PH:
                    ctx.player.take_damage(config.TITRATION_CAUSTIC_DAMAGE, DamageType.CHEMICAL)
                    ctx.message("A solução ficou cáustica e respingou!", config.COLOR_UI_BAD)
            ctx.message(self.recipe.pretty_equation, config.COLOR_UI_HIGHLIGHT)
        else:
            mols = min(puddle.amount, self.added / self.per_mol)
            puddle.consume(mols, self.recipe)
            ctx.acoustics.emit(puddle.pos, self.recipe.sound_radius * 0.5, self.recipe.sound_source)
            ctx.score.clean_action(config.SCORE_REACTION_PARTIAL)
            ctx.message(f"Ainda ácida (pH {ph:.1f}): a poça encolheu. Falta pouca base.".replace(".", ","),
                        (240, 160, 70))

    # --- desenho ------------------------------------------------------
    @property
    def drop_x(self):
        return self.rect.left + 250

    @property
    def surface_y(self):
        return self.rect.top + 300

    def _status(self):
        if self.result is not None:
            return self.result
        ph = self.mixed_ph
        if ph < GREEN_LOW and self.doses_left < self.drop - 1e-9 and not self.in_flight:
            return "ACABOU A BASE", config.COLOR_UI_BAD, "conclua (E) para guardar o progresso"
        if ph > GREEN_HIGH:
            if self.weak:
                return "UM POUCO BÁSICA", (60, 160, 170), "base fraca: o pH quase não passa de 8 — conclua (E)"
            return "PASSOU DO PONTO", (120, 120, 230), "excesso de base: conclua (E)"
        if ph >= GREEN_LOW:
            return "NEUTRA!", config.COLOR_UI_OK, "pare e conclua (E)"
        if ph >= 4.6 or self.lingering > 1.2:
            return "QUASE LÁ", (245, 190, 60), "gota a gota: toque Espaço e espere a cor assentar"
        return "ÁCIDA", (230, 80, 60), "segure Espaço para gotejar a base"

    def draw(self, surface, assets) -> None:
        title, color, sub = self._status()
        ph = self.mixed_ph
        rect = self.draw_frame(surface, assets, title, color, sub,
                               pulse=GREEN_LOW <= ph <= GREEN_HIGH or self.result is not None)
        dx = rect.left - self.rect.left
        self._draw_burette(surface, assets, dx)
        self._draw_puddle(surface, assets, dx)
        self._draw_scale(surface, assets, pygame.Rect(rect.left + 610, rect.top + 112, 30, 290))
        self.draw_particles(surface)
        eq = pretty_formula(self.recipe.equation)
        assets.text(surface, eq, (rect.left + 250, rect.top + 392), "small", config.COLOR_UI_MUTED, "midtop")
        self._draw_actions(surface, assets, rect)

    def _draw_burette(self, surface, assets, dx) -> None:
        x = self.drop_x + dx
        top, bottom = self.rect.top + 84, self.rect.top + 216
        tube = pygame.Rect(x - 13, top, 26, bottom - top)
        pygame.draw.rect(surface, (210, 220, 228), tube.inflate(6, 6), 2, border_radius=6)
        level = self.open_bottle if self.open_bottle > 1e-6 else (1.0 if self.ctx.inventory.count(self.item_id) else 0.0)
        liquid_top = bottom - round(tube.height * min(1.0, level))
        base_color = (200, 225, 245) if self.item_id == "NaOH" else (230, 235, 240)
        pygame.draw.rect(surface, base_color, (tube.left + 2, liquid_top, tube.width - 4, bottom - liquid_top))
        for k in range(1, 10):   # graduação
            gy = top + k * tube.height // 10
            pygame.draw.line(surface, (120, 130, 140), (tube.left - 3, gy), (tube.left + (10 if k % 5 == 0 else 6), gy), 1)
        # Torneira: horizontal = fechada, gira para vertical quando aberta.
        valve_y = bottom + 16
        pygame.draw.rect(surface, (210, 220, 228), (x - 5, bottom, 10, 34))
        open_angle = (math.pi / 2) * min(1.0, self.hold * 4) if self.hold > 0 else 0.0
        hx, hy = math.cos(open_angle) * 20, math.sin(open_angle) * 20
        pygame.draw.line(surface, (60, 140, 220), (x - hx, valve_y - hy), (x + hx, valve_y + hy), 7)
        pygame.draw.circle(surface, (30, 70, 120), (x, valve_y), 6)
        tip_y = bottom + 40
        pygame.draw.polygon(surface, (210, 220, 228), [(x - 4, bottom + 34), (x + 4, bottom + 34), (x, tip_y + 4)])
        # Frascos restantes
        assets.draw_item_icon(surface, self.item_id, self.ctx.chemistry.items.item_class(self.item_id),
                              (x - 70, top + 30), 48)
        assets.text(surface, f"x{self.ctx.inventory.count(self.item_id)}", (x - 46, top + 50), "bold",
                    config.COLOR_UI_TEXT, "midleft")
        # Gotas caindo
        for remaining, offset in self.in_flight:
            t = 1 - remaining / FALL_TIME
            yy = tip_y + (self.surface_y - tip_y) * t * t
            pygame.draw.ellipse(surface, base_color, (x + offset * t - 3, yy - 5, 7, 10))

    def _draw_puddle(self, surface, assets, dx) -> None:
        cx, y = self.drop_x + dx, self.surface_y
        ground = pygame.Rect(cx - 210, y - 6, 420, 82)
        pygame.draw.rect(surface, (70, 60, 50), ground, border_radius=10)
        basin = pygame.Rect(cx - 180, y - 2, 360, 66)
        color = indicator_color(self.mixed_ph)
        pygame.draw.ellipse(surface, shade(color, 0.55), basin.inflate(8, 8))
        pygame.draw.ellipse(surface, color, basin)
        pygame.draw.ellipse(surface, shade(color, 1.25), (basin.left + 30, basin.top + 6, basin.width - 60, 14))
        for offset, age, life, blob_color in self.blobs:   # mancha local de cada gota
            t = age / life
            radius = round(10 + 40 * t)
            layer = pygame.Surface((radius * 2, radius), pygame.SRCALPHA)
            pygame.draw.ellipse(layer, (*blob_color, round(220 * (1 - t) ** 0.7)), layer.get_rect())
            surface.blit(layer, (cx + offset - radius, y + 8 - radius // 2))
        # Agitador magnético girando no fundo
        a = self.time * 14
        bx, by = cx + 60, y + 44
        pygame.draw.line(surface, (235, 235, 235), (bx - math.cos(a) * 14, by - math.sin(a) * 4),
                         (bx + math.cos(a) * 14, by + math.sin(a) * 4), 5)

    def _draw_scale(self, surface, assets, bar: pygame.Rect) -> None:
        pygame.draw.rect(surface, (14, 16, 18), bar.inflate(10, 10), border_radius=8)
        for i in range(bar.height):
            ph = 14 * (1 - i / bar.height)
            pygame.draw.line(surface, indicator_color(ph), (bar.left, bar.top + i), (bar.right - 1, bar.top + i))

        def y_of(ph):
            return bar.bottom - round(bar.height * ph / 14)

        band = pygame.Rect(bar.left - 8, y_of(GREEN_HIGH), bar.width + 16, y_of(GREEN_LOW) - y_of(GREEN_HIGH))
        pygame.draw.rect(surface, config.COLOR_UI_TEXT, band, 2 + round(math.sin(self.time * 6) > 0), border_radius=4)
        assets.text(surface, "NEUTRO", (bar.right + 14, band.centery), "tiny", config.COLOR_UI_OK, "midleft")
        assets.text(surface, "ÁCIDO", (bar.right + 14, y_of(2)), "tiny", (230, 90, 70), "midleft")
        assets.text(surface, "BÁSICO", (bar.right + 14, y_of(12)), "tiny", (150, 110, 230), "midleft")
        for ph in range(0, 15, 2):
            assets.text(surface, str(ph), (bar.left - 12, y_of(ph)), "tiny", config.COLOR_UI_MUTED, "midright")
        py = y_of(self.mixed_ph)
        pygame.draw.polygon(surface, config.COLOR_UI_TEXT, [(bar.left - 4, py), (bar.left - 16, py - 8), (bar.left - 16, py + 8)])
        pygame.draw.line(surface, config.COLOR_UI_TEXT, (bar.left, py), (bar.right, py), 2)
        label = f"pH {self.mixed_ph:.1f}".replace(".", ",")
        assets.text(surface, label, (bar.centerx, bar.top - 14), "title", indicator_color(self.mixed_ph), "midbottom")
        glow(surface, (bar.centerx, py), 26, indicator_color(self.mixed_ph), 22)

    def _draw_actions(self, surface, assets, rect) -> None:
        ph = self.mixed_ph
        y = rect.bottom - 80
        drip = pygame.Rect(rect.left + 40, y, 230, 62)
        done = pygame.Rect(rect.left + 290, y, 230, 62)
        self._conclude_rect = done
        has_base = self.doses_left >= self.drop - 1e-9

        def drop_icon(center, enabled):
            c = (200, 225, 245) if enabled else (90, 96, 102)
            pygame.draw.circle(surface, c, (center[0], center[1] + 5), 10)
            pygame.draw.polygon(surface, c, [(center[0] - 9, center[1] + 1), (center[0] + 9, center[1] + 1), (center[0], center[1] - 15)])

        def check_icon(center, enabled):
            c = config.COLOR_UI_OK if enabled else (90, 96, 102)
            pygame.draw.lines(surface, c, False, [(center[0] - 12, center[1]), (center[0] - 3, center[1] + 9),
                                                  (center[0] + 13, center[1] - 10)], 5)

        self.draw_action_tile(surface, assets, drip, "GOTEJAR", "Espaço", "toque = 1 gota", (120, 190, 240),
                              drop_icon, active=self.hold > 0, enabled=has_base and not self.finishing,
                              suggested=ph < GREEN_LOW and has_base)
        self.draw_action_tile(surface, assets, done, "CONCLUIR", "E", "parar aqui", config.COLOR_UI_OK, check_icon,
                              enabled=not self.finishing, suggested=ph >= GREEN_LOW or not has_base)
