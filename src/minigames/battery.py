"""Pilha improvisada: células galvânicas em série para uma trava elétrica (minigame 5).

Cada copo é uma célula: duas placas de metais diferentes num eletrólito.
A tensão de uma célula é a diferença dos potenciais de redução:

    E(célula) = E°(placa do +) − E°(placa do −)
    Zn −0,76 V   Fe −0,44 V   Al ≈ −0,5 V (ver abaixo)   Cu +0,34 V

  * dois metais iguais = 0 V; placa invertida = tensão negativa (subtrai);
  * células em série somam: V = E₁ + E₂ + E₃ (copo vazio = fio direto);
  * o eletrólito precisa conduzir íons: ácidos (H₂SO₄, HCl, vinagre)
    funcionam, mas o H₂ que borbulha na placa de cobre "polariza" a célula e
    a tensão cai um pouco sob carga; com sulfato de cobre (pilha de Daniell)
    o cobre se deposita em vez de soltar H₂ e a tensão fica cheia;
    água pura quase não conduz e a tensão desaba.

O alumínio tem E° = −1,66 V, mas a camada de Al₂O₃ que o recobre faz a
pilha render bem menos: aqui ele vale ≈ −0,5 V (como numa pilha caseira).

A bobina da trava só puxa o ferrolho dentro de uma faixa de tensão:
abaixo ela só zumbe; acima, o fusível queima com faísca (e barulho).
"""
import itertools
import math
import random

import pygame

import config
from src.minigames.base import Minigame, blend, glow
from src.ui.widgets import draw_slot

METALS = {"Zn": -0.76, "Fe": -0.44, "Al": -0.50, "Cu": 0.34}
METAL_ORDER = ("Zn", "Fe", "Al", "Cu")
METAL_COLORS = {"Zn": (150, 160, 175), "Fe": (110, 90, 80), "Al": (205, 210, 215), "Cu": (205, 110, 60)}
# eletrólito: fator da tensão sob carga (resistência interna) e cor
ELECTROLYTES = {"sulfato_cobre": (1.0, (70, 140, 230)), "H2SO4": (0.92, (235, 225, 150)),
                "HCl": (0.9, (220, 235, 200)), "vinagre": (0.85, (235, 215, 170)), "H2O": (0.25, (170, 200, 240))}
CELLS = 3
V_SCALE = 4.0


def cell_emf(cell) -> float:
    neg, pos = cell
    if neg is None or pos is None:
        return 0.0
    return METALS[pos] - METALS[neg]


def generate_lock(rng: random.Random):
    """Sorteia placas disponíveis e uma faixa de tensão que tenha solução com vinagre."""
    for _ in range(200):
        plates = {"Zn": rng.randint(1, 3), "Fe": rng.randint(1, 2), "Al": rng.randint(0, 2), "Cu": rng.randint(2, 3)}
        target = rng.choice((1.6, 2.0, 2.4, 2.8))
        low, high = round(target - 0.2, 2), round(target + 0.35, 2)
        factor = ELECTROLYTES["vinagre"][0]
        if any(low <= v * factor <= high for v in achievable(plates)):
            # e que não seja trivial: a soma "máxima" possível precisa passar do limite
            if max(achievable(plates)) * factor > high:
                return plates, (low, high)
    return {"Zn": 3, "Fe": 2, "Al": 1, "Cu": 3}, (2.2, 2.75)


def achievable(plates) -> set:
    options = [None] + list(itertools.permutations(METAL_ORDER, 2))
    results = set()
    for combo in itertools.product(options, repeat=CELLS):
        used = {}
        for cell in combo:
            if cell:
                for metal in cell:
                    used[metal] = used.get(metal, 0) + 1
        if all(used.get(m, 0) <= plates.get(m, 0) for m in used):
            results.add(round(sum(cell_emf(c) if c else 0.0 for c in combo), 2))
    return results


class BatteryGame(Minigame):
    accent = (120, 200, 255)

    def __init__(self, ctx, door):
        super().__init__(ctx, door.pos)
        self.door = door
        self.result = None
        self.spin = 0.0
        self._slot_rects = []
        self._electro_rects = []
        self._power_rect = None
        self.mouse = (0, 0)

    @property
    def cells(self):
        return self.door.cells

    @property
    def emf(self) -> float:
        return sum(cell_emf(c) for c in self.cells)

    @property
    def factor(self) -> float:
        return ELECTROLYTES[self.door.electrolyte][0] if self.door.electrolyte else 0.0

    @property
    def voltage(self) -> float:
        return self.emf * self.factor

    def stock_left(self, metal: str) -> int:
        used = sum(cell.count(metal) for cell in self.cells)
        return self.door.plates.get(metal, 0) - used

    # --- entrada ------------------------------------------------------
    def handle_key(self, key) -> None:
        if key in config.KEYS_INTERACT or key in config.KEYS_BENCH_MIX:
            self.power()

    def handle_click(self, point, button: int) -> None:
        if self.finishing:
            return
        for (i, side), rect in self._slot_rects:
            if rect.collidepoint(point):
                self.cycle_plate(i, side, -1 if button == 3 else 1)
                return
        for item_id, rect in self._electro_rects:
            if rect.collidepoint(point) and button == 1:
                self.fill(item_id)
                return
        if button == 1 and self._power_rect and self._power_rect.collidepoint(point):
            self.power()

    def cycle_plate(self, i: int, side: int, step: int) -> None:
        cell = list(self.cells[i])
        current = cell[side]
        options = [None] + list(METAL_ORDER)
        index = options.index(current)
        for _ in range(len(options)):
            index = (index + step) % len(options)
            metal = options[index]
            if metal is None or metal == current or self.stock_left(metal) > 0:
                break
        cell[side] = metal
        self.door.cells[i] = tuple(cell)
        self.ctx.audio.play("ui_click", 0.4)

    def fill(self, item_id: str) -> None:
        if self.door.electrolyte == item_id:
            return
        if self.ctx.inventory.count(item_id) == 0:
            return
        self.ctx.inventory.remove(item_id, 1)
        self.door.electrolyte = item_id
        self.ctx.audio.play("fizz", 0.3)
        name = self.ctx.chemistry.items.formula(item_id)
        if item_id == "H2O":
            self.ctx.message(f"Copos cheios de {name}: água pura quase não conduz íons...", config.COLOR_UI_MUTED)
        elif item_id == "sulfato_cobre":
            self.ctx.message("Copos cheios de CuSO₄: pilha de Daniell, sem bolhas de H₂ — tensão cheia",
                             config.COLOR_UI_OK)
        else:
            self.ctx.message(f"Copos cheios de {name}: o eletrólito conduz os íons entre as placas", config.COLOR_UI_OK)

    def power(self) -> None:
        if self.finishing:
            return
        low, high = self.door.window
        v = self.voltage
        ctx = self.ctx
        meter = self._meter_center()
        if self.door.electrolyte is None:
            ctx.message("Sem eletrólito nos copos: a corrente não tem por onde passar", config.COLOR_UI_BAD)
            self.shake = 0.3
            return
        if v > high:
            self.door.fuses_blown += 1
            self.emit(config.BATTERY_FUSE_SOUND, "faisca")
            ctx.score.waste()
            self.shake = 0.6
            self.flash_panel(config.COLOR_UI_BAD)
            self.burst(meter[0], meter[1] - 120, 40, (255, 230, 120), 360)
            self.result = ("FUSÍVEL QUEIMOU!", config.COLOR_UI_BAD, "tensão alta demais — troquei pelo reserva")
            self._result_timer = 1.6
            ctx.message(f"{v:.2f} V queimou o fusível: tire uma célula ou inverta uma placa".replace(".", ","),
                        config.COLOR_UI_BAD)
        elif v < low:
            self.emit(60, "zumbido")
            ctx.audio.play("mix_bad", 0.5)
            self.shake = 0.25
            self.result = ("FRACA DEMAIS", (240, 170, 70), "a bobina só zumbiu: some mais células")
            self._result_timer = 1.4
        else:
            self.door.unlocked = True
            self.emit(config.BATTERY_OPEN_SOUND, "porta destrancada")
            if ctx.notebook.discover("pilha_galvanica"):
                ctx.score.add(config.SCORE_DISCOVERY, "descoberta")
            clean = self.door.fuses_blown == 0
            ctx.score.clean_action(config.SCORE_UNLOCK * (config.SCORE_UNLOCK_NO_OVERHEAT if clean else 1.0),
                                   "pilha de primeira" if clean else "pilha")
            ctx.message(f"Trava elétrica aberta com {v:.2f} V!".replace(".", ","), config.COLOR_UI_HIGHLIGHT)
            self.flash_panel(config.COLOR_UI_OK)
            self.burst(meter[0], meter[1], 40, config.COLOR_UI_HIGHLIGHT, 380)
            self.result = ("ABERTA!", config.COLOR_UI_OK, "a bobina puxou o ferrolho")
            self._result_timer = None
            self.close_after(1.3)

    def update(self, dt: float, inp) -> None:
        super().update(dt, inp)
        self.mouse = inp.mouse
        timer = getattr(self, "_result_timer", None)
        if timer is not None:
            self._result_timer = timer - dt
            if self._result_timer <= 0:
                self.result, self._result_timer = None, None
        if self.door.unlocked:
            self.spin += dt * 12

    # --- desenho ------------------------------------------------------
    def _meter_center(self):
        return (self.rect.right - 150, self.rect.top + 236)

    def _status(self):
        if self.result:
            return self.result
        low, high = self.door.window
        v = self.voltage
        if self.door.electrolyte is None:
            return "ENCHA OS COPOS", config.COLOR_UI_TEXT, "clique num eletrólito da mochila"
        if v > high:
            return "TENSÃO ALTA DEMAIS", (240, 120, 90), "vai queimar o fusível: tire ou inverta uma célula"
        if v < low:
            if any(cell_emf(c) < 0 for c in self.cells):
                return "CÉLULA INVERTIDA", (240, 170, 70), "uma placa está ao contrário: ela subtrai"
            return "MONTE AS CÉLULAS", config.COLOR_UI_TEXT, "metal mais nobre (Cu) no +, mais reativo (Zn) no −"
        return "NA FAIXA!", config.COLOR_UI_OK, "ligue (E)"

    def draw(self, surface, assets) -> None:
        title, color, sub = self._status()
        low, high = self.door.window
        rect = self.draw_frame(surface, assets, title, color, sub, pulse=low <= self.voltage <= high or self.door.unlocked)
        dx = rect.left - self.rect.left
        self._slot_rects = []
        cup_tops = []
        liquid = ELECTROLYTES[self.door.electrolyte][1] if self.door.electrolyte else None
        for i, cell in enumerate(self.cells):
            cup = pygame.Rect(rect.left + 50 + i * 170, rect.top + 160, 140, 110)
            cup_tops.append(cup)
            pygame.draw.rect(surface, (180, 200, 210), cup, 3, border_bottom_left_radius=16, border_bottom_right_radius=16)
            if liquid:
                pygame.draw.rect(surface, liquid, cup.inflate(-6, -30).move(0, 12),
                                 border_bottom_left_radius=14, border_bottom_right_radius=14)
            for side in (0, 1):
                slot = pygame.Rect(cup.left + 22 + side * 64, cup.top - 34, 32, 130)
                self._slot_rects.append(((i, side), slot))
                metal = cell[side]
                hovered = slot.collidepoint(self.mouse) and not self.finishing
                if metal:
                    pygame.draw.rect(surface, METAL_COLORS[metal], slot, border_radius=3)
                    pygame.draw.line(surface, blend(METAL_COLORS[metal], (255, 255, 255), 0.4),
                                     (slot.left + 5, slot.top + 6), (slot.left + 5, slot.bottom - 10), 2)
                    assets.text(surface, metal, (slot.centerx, slot.top + 14), "bold", (20, 22, 26), "midtop")
                else:
                    pygame.draw.rect(surface, (60, 66, 72), slot, 2, border_radius=3)
                    assets.text(surface, "+", (slot.centerx, slot.centery - 20), "title", (90, 98, 106), "center")
                if hovered:
                    pygame.draw.rect(surface, config.COLOR_UI_HIGHLIGHT, slot.inflate(4, 4), 2, border_radius=4)
                sign = "−" if side == 0 else "+"
                assets.text(surface, sign, (slot.centerx, slot.top - 6), "title",
                            (110, 170, 255) if side == 0 else (240, 110, 90), "midbottom")
            emf = cell_emf(cell)
            ec = config.COLOR_UI_OK if emf > 0 else config.COLOR_UI_BAD if emf < 0 else config.COLOR_UI_MUTED
            text = "fio direto" if cell == (None, None) else f"{emf:+.2f} V".replace(".", ",")
            assets.text(surface, text, (cup.centerx, cup.bottom + 8), "bold", ec, "midtop")
        self._draw_wires(surface, cup_tops)
        self._draw_meter(surface, assets)
        self._draw_supplies(surface, assets, rect)
        self.draw_particles(surface)

    def _draw_wires(self, surface, cups) -> None:
        wire_y = cups[0].top - 52
        mx, my = self._meter_center()
        color = (230, 190, 70) if self.factor and self.voltage > 0 else (150, 120, 60)
        # − do medidor até o − do primeiro copo
        first_neg = (cups[0].left + 38, cups[0].top - 34)
        pygame.draw.lines(surface, (70, 120, 220), False, [first_neg, (first_neg[0], wire_y - 14), (mx - 30, wire_y - 14),
                                                           (mx - 30, my - 70)], 3)
        for a, b in zip(cups, cups[1:]):   # + de um copo no − do próximo (série)
            p1 = (a.left + 102, a.top - 34)
            p2 = (b.left + 38, b.top - 34)
            pygame.draw.lines(surface, color, False, [p1, (p1[0], wire_y), (p2[0], wire_y), p2], 3)
        last_pos = (cups[-1].left + 102, cups[-1].top - 34)
        pygame.draw.lines(surface, (220, 80, 70), False, [last_pos, (last_pos[0], wire_y + 6), (mx + 30, wire_y + 6),
                                                          (mx + 30, my - 70)], 3)

    def _draw_meter(self, surface, assets) -> None:
        cx, cy = self._meter_center()
        radius = 92
        pygame.draw.circle(surface, (16, 18, 22), (cx, cy), radius + 8)
        pygame.draw.circle(surface, (226, 222, 205), (cx, cy), radius)
        low, high = self.door.window

        def ang(v):
            return math.radians(210 - 240 * max(0.0, min(1.0, v / V_SCALE)))

        box = pygame.Rect(0, 0, (radius - 12) * 2, (radius - 12) * 2)
        box.center = (cx, cy)
        pygame.draw.arc(surface, (70, 170, 80), box, ang(high), ang(low), 12)
        pygame.draw.arc(surface, (210, 70, 60), box, ang(V_SCALE), ang(high), 12)
        for v in range(0, int(V_SCALE) + 1):
            a = ang(v)
            p1 = (cx + math.cos(a) * (radius - 4), cy - math.sin(a) * (radius - 4))
            p2 = (cx + math.cos(a) * (radius - 22), cy - math.sin(a) * (radius - 22))
            pygame.draw.line(surface, (40, 40, 40), p1, p2, 2)
            assets.text(surface, str(v), (cx + math.cos(a) * (radius - 34), cy - math.sin(a) * (radius - 34)), "tiny",
                        (40, 40, 40), "center")
        v = self.voltage + (math.sin(self.time * 23) * 0.02 if self.voltage > 0 else 0.0)
        a = ang(v)
        pygame.draw.line(surface, (200, 40, 30), (cx, cy), (cx + math.cos(a) * (radius - 14), cy - math.sin(a) * (radius - 14)), 3)
        pygame.draw.circle(surface, (40, 40, 40), (cx, cy), 6)
        readout = pygame.Rect(cx - 54, cy + 30, 108, 30)
        pygame.draw.rect(surface, (20, 30, 24), readout, border_radius=4)
        ok = low <= self.voltage <= high
        assets.text(surface, f"{self.voltage:.2f} V".replace(".", ","), readout.center, "title",
                    (120, 255, 140) if ok else (200, 230, 200), "center")
        assets.text(surface, f"bobina: {low:.1f}–{high:.1f} V".replace(".", ","), (cx, cy + radius + 14), "small",
                    config.COLOR_UI_MUTED, "midtop")
        if self.door.unlocked:
            glow(surface, (cx, cy), 110, config.COLOR_UI_OK, 22)

    def _draw_supplies(self, surface, assets, rect) -> None:
        y = rect.top + 326
        assets.text(surface, "PLACAS (E°)", (rect.left + 40, y - 18), "tiny", config.COLOR_UI_MUTED)
        x = rect.left + 40
        for metal in METAL_ORDER:
            chip = pygame.Rect(x, y, 96, 44)
            draw_slot(surface, chip)
            pygame.draw.rect(surface, METAL_COLORS[metal], (chip.left + 8, chip.top + 8, 14, 28), border_radius=2)
            left = self.stock_left(metal)
            assets.text(surface, metal, (chip.left + 30, chip.top + 6), "bold",
                        config.COLOR_UI_TEXT if left > 0 else config.COLOR_UI_MUTED)
            assets.text(surface, f"{METALS[metal]:+.2f}".replace(".", ","), (chip.left + 30, chip.top + 25), "tiny",
                        config.COLOR_UI_MUTED)
            assets.text(surface, f"x{left}", (chip.right - 6, chip.bottom - 4), "bold",
                        config.COLOR_UI_OK if left > 0 else config.COLOR_UI_BAD, "bottomright")
            x += 104
        assets.text(surface, "Al: E° = −1,66 V, mas o óxido derruba a tensão", (rect.left + 40, y + 50), "tiny",
                    config.COLOR_UI_MUTED)

        ex = rect.left + 40
        y = rect.top + 412
        assets.text(surface, "ELETRÓLITO", (ex, y - 18), "tiny", config.COLOR_UI_MUTED)
        self._electro_rects = []
        for item_id in ELECTROLYTES:
            have = self.ctx.inventory.count(item_id)
            chip = pygame.Rect(ex, y, 58, 58)
            current = self.door.electrolyte == item_id
            draw_slot(surface, chip, hovered=chip.collidepoint(self.mouse) and have > 0, selected=current)
            assets.draw_item_icon(surface, item_id, self.ctx.chemistry.items.item_class(item_id), chip.center, 42,
                                  255 if have or current else 70)
            assets.text(surface, f"x{have}", (chip.right - 3, chip.bottom - 1), "tiny",
                        config.COLOR_UI_TEXT if have else config.COLOR_UI_MUTED, "bottomright")
            self._electro_rects.append((item_id, chip))
            ex += 66

        power = pygame.Rect(rect.right - 250, rect.bottom - 80, 210, 62)
        self._power_rect = power
        low, high = self.door.window

        def bolt(center, enabled):
            c = config.COLOR_UI_HIGHLIGHT if enabled else (90, 96, 102)
            x0, y0 = center
            pygame.draw.polygon(surface, c, [(x0 + 4, y0 - 16), (x0 - 8, y0 + 2), (x0, y0 + 2), (x0 - 4, y0 + 16),
                                             (x0 + 8, y0 - 2), (x0, y0 - 2)])

        self.draw_action_tile(surface, assets, power, "LIGAR", "E", "testar a trava", config.COLOR_UI_HIGHLIGHT, bolt,
                              enabled=not self.finishing and self.door.electrolyte is not None,
                              suggested=low <= self.voltage <= high)
        assets.text(surface, "clique na placa: troca o metal", (rect.left + 400, rect.bottom - 36),
                    "tiny", config.COLOR_UI_MUTED)
