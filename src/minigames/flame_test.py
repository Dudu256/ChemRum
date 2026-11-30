"""Teste de chama: identificar sais de frascos sem rótulo (minigame 3).

Na chama, os elétrons do cátion absorvem energia, sobem de nível e, ao
voltar, emitem luz de cor característica:
    Na⁺ amarelo-alaranjado   K⁺ lilás   Ca²⁺ laranja-tijolo
    Sr²⁺ vermelho-carmim     Cu²⁺ verde-azulado

Como no laboratório de verdade:
  * a cor só aparece numa chama azul (não-luminosa): a chama amarela do
    maçarico mal regulado já brilha sozinha e esconde a emissão;
  * a amostra precisa ficar na região mais quente, logo acima do cone azul;
  * quase todo sal tem traço de sódio, cujo amarelo forte encobre o lilás
    fraco do potássio — o vidro de cobalto (azul) absorve o amarelo e
    revela o K⁺.

Acertar o íon libera o conteúdo do frasco, e todo sal tem uso:
    Na⁺ bicarbonato (base)            Ca²⁺ carbonato de cálcio (base)
    K⁺  salitre → bomba de fumaça     Sr²⁺ nitrato de estrôncio → sinalizador
    Cu²⁺ sulfato de cobre → eletrólito perfeito da pilha
Errar o rótulo faz você descartar o frasco por segurança.
"""
import math

import pygame

import config
from src.entities.player import DamageType
from src.minigames.base import Minigame, blend, glow
from src.minigames.flame import BLOWOUT, IGNITE, IGNITE_FAIL, TorchFlame, draw_air_gauge, flame_status
from src.ui.widgets import draw_key, draw_slot, shade

# cátion: (nome, símbolo, cor de emissão, intensidade, sal no frasco, recompensa (item, qtd) ou None)
CATIONS = {
    "Na": ("Sódio", "Na⁺", (255, 196, 40), 1.0, "NaHCO₃ — bicarbonato de sódio", ("NaHCO3", 2)),
    "K": ("Potássio", "K⁺", (196, 120, 255), 0.45, "KNO₃ — salitre", ("salitre", 1)),
    "Ca": ("Cálcio", "Ca²⁺", (255, 104, 40), 0.85, "CaCO₃ — carbonato de cálcio (giz)", ("CaCO3", 2)),
    "Sr": ("Estrôncio", "Sr²⁺", (235, 28, 64), 0.9, "Sr(NO₃)₂ — nitrato de estrôncio", ("nitrato_estroncio", 1)),
    "Cu": ("Cobre", "Cu²⁺", (50, 225, 150), 0.85, "CuSO₄ — sulfato de cobre", ("sulfato_cobre", 1)),
}
ORDER = ("Na", "K", "Ca", "Sr", "Cu")
SODIUM_TRACE = 0.5        # contaminação de sódio de toda amostra (encobre o K⁺)
BURN_RATE = 0.32          # amostra gasta por segundo na região quente
HOT_RADIUS, WARM_RADIUS = 26.0, 60.0
FLAME_HEIGHT = 140.0
CO_LIMIT = 9.0            # s de chama "suja" até o CO causar tontura


def emission(cation: str, cobalt: bool):
    """(cor vista, intensidade) da amostra numa chama ideal."""
    _, _, color, strength, _, _ = CATIONS[cation]
    na_color, na_strength = CATIONS["Na"][2], (1.0 if cation == "Na" else SODIUM_TRACE)
    if cation == "Na":
        na_strength = 0.0
    if cobalt:   # o vidro azul absorve o amarelo do sódio
        if cation == "Na":
            return (90, 80, 160), 0.15
        return blend(color, (110, 110, 255), 0.25), strength * 0.85
    total = strength + na_strength
    mixed = tuple(round((c * strength + n * na_strength) / total) for c, n in zip(color, na_color))
    return mixed, min(1.0, total)


class FlameTestGame(Minigame):
    accent = (255, 170, 80)

    def __init__(self, ctx, shelf):
        super().__init__(ctx, shelf.pos)
        self.shelf = shelf
        self.flame = TorchFlame(seed=shelf.seed)
        self.selected = next((i for i, s in enumerate(shelf.states) if s is None), 0)
        self.charge = 0.0
        self.dip_timer = 0.0
        self.cobalt = False
        self.loop = pygame.Vector2(self.flame_base) + (160, -40)
        self.seen = (None, 0.0)     # (cor, intensidade) visível agora
        self.result = None
        self._jar_rects = []
        self._ion_rects = []
        self._glass_rect = None
        self.mouse = (0, 0)

    @property
    def torch_on(self) -> bool:
        return self.flame.lit

    @property
    def flame_base(self):
        return (self.rect.left + 410, self.rect.top + 300)

    # --- entrada ------------------------------------------------------
    def handle_key(self, key) -> None:
        if key == pygame.K_SPACE:
            self.flame.ignite()
        elif key == pygame.K_c:
            self.cobalt = not self.cobalt
            self.ctx.audio.play("ui_click", 0.5)

    def handle_wheel(self, dy: int) -> None:
        self.flame.nudge(dy)

    def handle_click(self, point, button: int) -> None:
        if button != 1 or self.finishing:
            return
        for i, rect in enumerate(self._jar_rects):
            if rect.collidepoint(point) and self.shelf.states[i] is None:
                self.selected = i
                self.charge = 1.0
                self.dip_timer = 0.35
                self.ctx.audio.play("ui_click", 0.4)
                return
        for cation, rect in self._ion_rects:
            if rect.collidepoint(point):
                self.identify(cation)
                return
        if self._glass_rect and self._glass_rect.collidepoint(point):
            self.cobalt = not self.cobalt

    def identify(self, guess: str) -> None:
        index = self.selected
        if self.shelf.states[index] is not None:
            return
        truth = self.shelf.jars[index]
        ctx = self.ctx
        name, symbol, *_ , salt, reward = CATIONS[truth]
        if guess == truth:
            self.shelf.states[index] = "ok"
            if ctx.notebook.discover(f"chama_{truth}"):
                ctx.score.add(config.SCORE_DISCOVERY, "descoberta")
            ctx.score.clean_action(config.SCORE_FLAME_TEST, "teste de chama")
            if reward:
                item, qty = reward
                added = ctx.inventory.add(item, qty)
                ctx.message(f"{symbol} confirmado: {salt} (+{added} {ctx.chemistry.items.formula(item)})", config.COLOR_UI_OK)
            else:
                ctx.message(f"{symbol} confirmado: {salt}", config.COLOR_UI_OK)
            ctx.audio.play("mix_ok", 0.6)
            self.flash_panel(config.COLOR_UI_OK)
        else:
            self.shelf.states[index] = "lost"
            ctx.score.waste()
            ctx.message(f"Não era {CATIONS[guess][1]}: rótulo duvidoso, frasco descartado. (Era {symbol}: {salt})",
                        config.COLOR_UI_BAD)
            ctx.audio.play("mix_bad", 0.6)
            self.flash_panel(config.COLOR_UI_BAD)
            self.shake = 0.4
        self.charge = 0.0
        nxt = next((i for i, s in enumerate(self.shelf.states) if s is None), None)
        if nxt is None:
            self.result = ("PRATELEIRA ANALISADA", config.COLOR_UI_OK, "")
            self.close_after(1.2)
        else:
            self.selected = nxt

    # --- simulação ----------------------------------------------------
    def update(self, dt: float, inp) -> None:
        super().update(dt, inp)
        self.mouse = inp.mouse
        self.flame.update(dt, inp.up, inp.down)
        for event in self.flame.pop_events():
            if event == BLOWOUT:
                self.ctx.audio.play("steam", 0.4)
            elif event in (IGNITE, IGNITE_FAIL):
                self.ctx.audio.play("ui_click", 0.7)
        if self.flame.co_exposure > CO_LIMIT:
            self.flame.co_exposure = 0.0
            self.ctx.player.take_damage(config.CO_DAMAGE, DamageType.CHEMICAL)
            self.ctx.message("Tontura: a chama amarela soltou monóxido de carbono (CO)!", config.COLOR_UI_BAD)
        target = pygame.Vector2(inp.mouse)
        area = self.rect.inflate(-40, -40)
        target.x = max(area.left + 220, min(area.right - 200, target.x))
        target.y = max(area.top + 60, min(area.bottom - 160, target.y))
        self.loop += (target - self.loop) * min(1.0, dt * 14)
        self.dip_timer = max(0.0, self.dip_timer - dt)
        self.seen = (None, 0.0)
        if self.charge > 0 and self.flame.lit and self.dip_timer == 0:
            hot = self.flame.hot_spot(self.flame_base, FLAME_HEIGHT)
            d = hot.distance_to(self.loop)
            if d < WARM_RADIUS:
                heat = 1.0 if d < HOT_RADIUS else 0.35 * (1 - (d - HOT_RADIUS) / (WARM_RADIUS - HOT_RADIUS))
                color, strength = emission(self.shelf.jars[self.selected], self.cobalt)
                visible = strength * heat * min(1.0, self.charge * 3) * (0.2 + 0.8 * self.flame.blue)
                self.seen = (color, visible)
                self.charge = max(0.0, self.charge - BURN_RATE * heat * dt)

    # --- desenho ------------------------------------------------------
    def _status(self):
        if self.result:
            return self.result
        if not self.flame.lit or self.flame.regime == "falta_ar":
            return flame_status(self.flame)
        if self.charge <= 0:
            return "MOLHE A ALÇA", config.COLOR_UI_TEXT, "clique num frasco para pegar uma amostra"
        color, strength = self.seen
        if strength > 0.25:
            return "OBSERVE A COR", color, "compare com a tabela e clique no íon"
        if self.flame.regime != "ideal":
            return flame_status(self.flame)
        return "LEVE À PONTA AZUL", (150, 200, 255), "a amostra brilha logo acima do cone azul"

    def draw(self, surface, assets) -> None:
        title, color, sub = self._status()
        rect = self.draw_frame(surface, assets, title, color, sub, pulse=self.seen[1] > 0.25)
        self._draw_shelf(surface, assets, rect)
        self._draw_torch(surface, assets)
        self._draw_loop(surface)
        if self.cobalt:
            glass = pygame.Rect(self.flame_base[0] - 120, rect.top + 80, 240, 230)
            layer = pygame.Surface(glass.size, pygame.SRCALPHA)
            layer.fill((40, 60, 200, 90))
            surface.blit(layer, glass.topleft)
            pygame.draw.rect(surface, (110, 140, 255), glass, 2, border_radius=6)
        self.draw_particles(surface)
        draw_air_gauge(surface, assets, pygame.Rect(self.flame_base[0] - 130, rect.top + 376, 260, 14), self.flame,
                       self.time)
        self._draw_side(surface, assets, rect)
        self._draw_ions(surface, assets, rect)

    def _draw_shelf(self, surface, assets, rect) -> None:
        self._jar_rects = []
        assets.text(surface, "FRASCOS", (rect.left + 100, rect.top + 84), "tiny", config.COLOR_UI_MUTED, "midtop")
        for i, (cation, state) in enumerate(zip(self.shelf.jars, self.shelf.states)):
            jar = pygame.Rect(rect.left + 50, rect.top + 104 + i * 92, 100, 80)
            self._jar_rects.append(jar)
            draw_slot(surface, jar, selected=(i == self.selected and state is None))
            self._draw_jar(surface, jar.center, state)
            assets.text(surface, "ABC"[i], (jar.left + 8, jar.top + 6), "bold", config.COLOR_UI_MUTED)
            if state == "ok":
                symbol = CATIONS[cation][1]
                assets.text(surface, symbol, (jar.right - 6, jar.bottom - 4), "bold", config.COLOR_UI_OK, "bottomright")
            elif state == "lost":
                pygame.draw.line(surface, config.COLOR_UI_BAD, jar.inflate(-20, -20).topleft, jar.inflate(-20, -20).bottomright, 4)
                pygame.draw.line(surface, config.COLOR_UI_BAD, jar.inflate(-20, -20).topright, jar.inflate(-20, -20).bottomleft, 4)
            elif i == self.selected and self.charge > 0:
                pygame.draw.circle(surface, (255, 230, 160), (jar.right - 12, jar.bottom - 12), 5)

    @staticmethod
    def _draw_jar(surface, center, state) -> None:
        x, y = center
        body = pygame.Rect(x - 18, y - 16, 36, 38)
        glass = (150, 170, 180) if state != "lost" else (80, 84, 88)
        pygame.draw.rect(surface, (235, 235, 230), (body.left + 3, body.top + 14, body.width - 6, body.height - 17), border_radius=4)
        pygame.draw.rect(surface, glass, body, 2, border_radius=6)
        pygame.draw.rect(surface, (90, 70, 50), (x - 12, y - 24, 24, 9), border_radius=2)
        pygame.draw.rect(surface, (200, 190, 160), (body.left + 6, body.top + 18, body.width - 12, 12))
        pygame.draw.line(surface, (120, 110, 90), (body.left + 10, body.top + 24), (body.right - 10, body.top + 24), 2)

    def _draw_torch(self, surface, assets) -> None:
        bx, by = self.flame_base
        # Corpo do maçarico em pé (o bico aponta para cima).
        pygame.draw.rect(surface, (70, 76, 84), (bx - 22, by + 30, 44, 26), border_radius=6)
        pygame.draw.rect(surface, (200, 40, 40), (bx - 16, by + 8, 32, 30), border_radius=5)
        pygame.draw.rect(surface, (180, 186, 194), (bx - 6, by - 4, 12, 16))
        valve = pygame.Rect(bx + 14, by + 14, 16, 10)
        pygame.draw.rect(surface, (60, 140, 220), valve, border_radius=3)
        pygame.draw.line(surface, (60, 140, 220), valve.center, (valve.centerx + 10 * math.cos(self.flame.air * 3),
                                                                 valve.centery - 10 * math.sin(self.flame.air * 3)), 3)
        tint, strength = self.seen
        self.flame.draw(surface, (bx, by - 4), FLAME_HEIGHT, 46, tint, strength)

    def _draw_loop(self, surface) -> None:
        x, y = self.loop
        handle = (x + 120, y + 90)
        pygame.draw.line(surface, (150, 120, 80), (x + 60, y + 45), handle, 7)
        pygame.draw.line(surface, (200, 200, 205), (x + 4, y + 3), (x + 60, y + 45), 2)
        glowing = self.seen[1] > 0.1
        ring_color = blend((200, 200, 205), (255, 120, 60), min(1.0, self.seen[1] + 0.3)) if glowing else (200, 200, 205)
        pygame.draw.circle(surface, ring_color, (round(x), round(y)), 6, 2)
        if self.charge > 0:
            pygame.draw.circle(surface, (240, 236, 220), (round(x), round(y)), max(1, round(4 * self.charge)))
        if glowing:
            glow(surface, (round(x), round(y - 10)), 40, self.seen[0], round(30 * self.seen[1]))

    def _draw_side(self, surface, assets, rect) -> None:
        x = rect.left + 640
        assets.text(surface, "COR VISTA", (x + 90, rect.top + 84), "tiny", config.COLOR_UI_MUTED, "midtop")
        center = (x + 90, rect.top + 150)
        pygame.draw.circle(surface, (16, 18, 22), center, 48)
        color, strength = self.seen
        if color is not None and strength > 0.05:
            pygame.draw.circle(surface, blend((16, 18, 22), color, min(1.0, strength * 1.3)), center, 42)
            glow(surface, center, 60, color, round(26 * strength))
        else:
            assets.text(surface, "?", center, "headline", (70, 76, 82), "center")
        glass = pygame.Rect(x + 10, rect.top + 224, 160, 50)
        self._glass_rect = glass
        fill = (40, 60, 190) if self.cobalt else (34, 40, 46)
        pygame.draw.rect(surface, fill, glass, border_radius=8)
        pygame.draw.rect(surface, (110, 140, 255) if self.cobalt else (64, 72, 80), glass, 2, border_radius=8)
        assets.text(surface, "VIDRO DE", (glass.left + 12, glass.top + 8), "tiny", config.COLOR_UI_TEXT)
        assets.text(surface, "COBALTO", (glass.left + 12, glass.top + 22), "bold", config.COLOR_UI_TEXT)
        draw_key(assets, surface, "C", (glass.right - 32, glass.centery - 9))
        assets.text(surface, "filtra o amarelo do Na⁺", (glass.centerx, glass.bottom + 6), "tiny", config.COLOR_UI_MUTED,
                    "midtop")
        assets.text(surface, "chama", (x + 90, rect.top + 306), "tiny", config.COLOR_UI_MUTED, "midtop")
        for i, (key, text) in enumerate((("W/S", "ar"), ("Espaço", "acender"), ("mouse", "mover a alça"))):
            yy = rect.top + 322 + i * 20
            assets.text(surface, key, (x + 84, yy), "tiny", config.COLOR_UI_TEXT, "topright")
            assets.text(surface, text, (x + 92, yy), "tiny", config.COLOR_UI_MUTED)

    def _draw_ions(self, surface, assets, rect) -> None:
        self._ion_rects = []
        width, gap = 150, 12
        x = rect.centerx - (len(ORDER) * width + (len(ORDER) - 1) * gap) // 2
        y = rect.bottom - 76
        can_pick = self.shelf.states[self.selected] is None and not self.finishing
        mouse = self.mouse
        for cation in ORDER:
            name, symbol, color, *_ = CATIONS[cation]
            tile = pygame.Rect(x, y, width, 60)
            self._ion_rects.append((cation, tile))
            hovered = tile.collidepoint(mouse) and can_pick
            pygame.draw.rect(surface, (44, 52, 58) if hovered else (30, 36, 42), tile, border_radius=8)
            pygame.draw.rect(surface, color if can_pick else (64, 72, 80), tile, 2, border_radius=8)
            self._mini_flame(surface, (tile.left + 26, tile.bottom - 10), color)
            assets.text(surface, symbol, (tile.left + 52, tile.top + 10), "title", color)
            assets.text(surface, name, (tile.left + 52, tile.top + 36), "small", config.COLOR_UI_MUTED)
            x += width + gap

    @staticmethod
    def _mini_flame(surface, base, color) -> None:
        x, y = base
        pygame.draw.polygon(surface, shade(color, 0.7), [(x - 10, y), (x, y - 38), (x + 10, y)])
        pygame.draw.polygon(surface, color, [(x - 6, y), (x + 1, y - 28), (x + 6, y)])
        pygame.draw.polygon(surface, (110, 150, 255), [(x - 4, y), (x, y - 10), (x + 4, y)])
