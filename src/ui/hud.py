"""HUD (GDD §3 e §7).

  * canto superior esquerdo: armadura (estilo Minecraft) logo acima dos corações;
  * canto superior direito: inventário rápido de reagentes;
  * rodapé: aviso de interação ([E] ...) e mensagens curtas;
  * painel rápido de síntese (Tab/Q), desenhado com o jogo rodando ao fundo.

O HUD só decide layout e textos; ícones e fontes vêm do AssetManager.
"""
import math

import pygame

import config
from src.systems.chemistry import pretty_formula

HUD_MARGIN_X = 16
ARMOR_ROW_Y = 14
HEART_ROW_Y = 42
ARMOR_SPACING = 26
HEART_SPACING = 30

INVENTORY_WIDTH = 250
PANEL_RECT = pygame.Rect(HUD_MARGIN_X, 80, 600, 0)  # altura calculada a cada quadro
PANEL_ROW_HEIGHT = 86
PROMPT_Y = config.VIRTUAL_HEIGHT - 34


class HUD:
    BOTTOM = HEART_ROW_Y + 30  # primeira linha livre abaixo do HUD

    def __init__(self, assets):
        self.assets = assets
        self.messages = []        # [texto, cor, tempo restante]
        self._panel_hitboxes = []  # [(rect, receita)] das receitas prontas

    # ------------------------------------------------------------------
    # Mensagens
    # ------------------------------------------------------------------
    def push_message(self, text: str, color=config.COLOR_UI_TEXT) -> None:
        self.messages.append([text, color, config.MESSAGE_DURATION])
        self.messages = self.messages[-config.MAX_MESSAGES:]

    def update(self, dt: float) -> None:
        for message in self.messages:
            message[2] -= dt
        self.messages = [m for m in self.messages if m[2] > 0]

    # ------------------------------------------------------------------
    # Desenho
    # ------------------------------------------------------------------
    def draw(self, surface, player, inventory, chemistry, target, crafting: bool) -> None:
        self._draw_row(surface, "armor", player.armor, player.max_armor, ARMOR_ROW_Y, ARMOR_SPACING)
        self._draw_row(surface, "heart", player.life, player.max_life, HEART_ROW_Y, HEART_SPACING)
        self._draw_inventory(surface, inventory, chemistry.items)
        self._panel_hitboxes = []
        if crafting:
            self._draw_crafting_panel(surface, player, inventory, chemistry, target)
        # Com o painel aberto, avisos e mensagens vão para a metade livre da tela.
        center_x = (PANEL_RECT.right + config.VIRTUAL_WIDTH) // 2 if crafting else config.VIRTUAL_WIDTH // 2
        self._draw_prompt(surface, player, inventory, chemistry, target, center_x)
        self._draw_messages(surface, center_x)

    def _draw_row(self, surface, kind: str, value: float, maximum: float, y: int, spacing: int) -> None:
        for i in range(math.ceil(maximum)):
            fill = max(0.0, min(1.0, value - i))  # 1 = cheio, 0.5 = metade, 0 = vazio
            self.assets.draw_meter_icon(surface, kind, (HUD_MARGIN_X + i * spacing, y), fill)

    def _draw_inventory(self, surface, inventory, items) -> None:
        entries = inventory.entries()
        height = 34 + max(1, len(entries)) * 22
        rect = pygame.Rect(config.VIRTUAL_WIDTH - INVENTORY_WIDTH - HUD_MARGIN_X, 12, INVENTORY_WIDTH, height)
        self.assets.panel(surface, rect)
        self.assets.text(surface, "INVENTÁRIO", (rect.left + 10, rect.top + 7), "bold", config.COLOR_UI_BORDER)
        if not entries:
            self.assets.text(surface, "(vazio)", (rect.left + 12, rect.top + 32), "normal", config.COLOR_UI_MUTED)
            return
        y = rect.top + 32
        for item_id, count in entries:
            self.assets.draw_hexagon(surface, (rect.left + 20, y + 9), 7, items.item_class(item_id))
            self.assets.text(surface, items.formula(item_id), (rect.left + 34, y), "bold")
            self.assets.text(surface, f"x{count}", (rect.right - 10, y), "bold", config.COLOR_UI_HIGHLIGHT, "topright")
            y += 22

    def _draw_prompt(self, surface, player, inventory, chemistry, target, center_x: int) -> None:
        if target is None:
            return
        lines = [(f"[E] {target.prompt}", config.COLOR_UI_TEXT)]
        if hasattr(target, "kind"):  # barreira química: mostra o que será usado
            recipe, need = chemistry.best_recipe_for(target, player, inventory)
            if recipe is not None:
                reqs = chemistry.requirements(recipe, target)
                used = " + ".join(f"{q}x {chemistry.items.formula(i)}" for i, q in reqs.items())
                lines.append((f"{recipe.name}: {used}", config.COLOR_UI_OK))
            else:
                lines.append((need, config.COLOR_UI_BAD))
        width = max(self.assets.text_width(text, "bold") for text, _ in lines) + 24
        rect = pygame.Rect(0, 0, width, 12 + 22 * len(lines))
        rect.midbottom = (center_x, PROMPT_Y + 26)
        self.assets.panel(surface, rect, config.COLOR_UI_HIGHLIGHT)
        for i, (text, color) in enumerate(lines):
            self.assets.text(surface, text, (center_x, rect.top + 7 + 22 * i), "bold", color, "midtop")

    def _draw_messages(self, surface, center_x: int) -> None:
        y = PROMPT_Y - 64
        for text, color, remaining in reversed(self.messages):
            alpha = round(255 * min(1.0, remaining / 0.5))  # some suavemente no fim
            width = self.assets.text_width(text, "bold") + 16
            backdrop = pygame.Surface((width, 22), pygame.SRCALPHA)
            backdrop.fill((0, 0, 0, round(150 * alpha / 255)))
            surface.blit(backdrop, backdrop.get_rect(midbottom=(center_x, y + 2)))
            self.assets.text(surface, text, (center_x, y), "bold", color, "midbottom", alpha)
            y -= 26

    # ------------------------------------------------------------------
    # Painel rápido de síntese (Tab / Q)
    # ------------------------------------------------------------------
    @staticmethod
    def crafting_lists(chemistry, player, inventory, target):
        """Separa as receitas em (prontas, faltando).

        Cada item é (receita, checagem, alvo): o alvo só é usado quando a
        receita é de aplicação e o jogador está ao lado do obstáculo certo.
        """
        ready, blocked = [], []
        for recipe in chemistry.recipes:
            check_target = target if recipe.is_application and getattr(target, "kind", None) == recipe.target else None
            result = chemistry.check(recipe, player, inventory, check_target)
            (ready if result.ok else blocked).append((recipe, result, check_target))
        return ready, blocked

    def recipe_at(self, point):
        """Receita pronta sob o cursor (para clique), ou None."""
        for rect, recipe in self._panel_hitboxes:
            if rect.collidepoint(point):
                return recipe
        return None

    def _draw_crafting_panel(self, surface, player, inventory, chemistry, target) -> None:
        ready, blocked = self.crafting_lists(chemistry, player, inventory, target)
        rows = len(ready) + len(blocked)
        rect = PANEL_RECT.copy()
        rect.height = 94 + rows * PANEL_ROW_HEIGHT + (26 if ready and blocked else 0)
        self.assets.panel(surface, rect)
        self.assets.text(surface, "BANCADA PORTÁTIL DE SÍNTESE", (rect.left + 14, rect.top + 10), "title", config.COLOR_UI_BORDER)
        self.assets.text(surface, "1-9 ou clique: reagir  |  Tab/Q/Esc: fechar", (rect.centerx, rect.bottom - 10),
                         "small", config.COLOR_UI_MUTED, "midbottom")

        y = rect.top + 42
        if not ready:
            self.assets.text(surface, "Nenhuma reação possível com os reagentes atuais.", (rect.left + 14, y), "normal", config.COLOR_UI_MUTED)
            y += 26
        for index, (recipe, result, check_target) in enumerate(ready, start=1):
            row = pygame.Rect(rect.left + 6, y - 4, rect.width - 12, PANEL_ROW_HEIGHT - 4)
            pygame.draw.rect(surface, (40, 60, 50), row, border_radius=4)
            self._panel_hitboxes.append((row, recipe))
            self._draw_recipe_row(surface, rect, y, recipe, result, chemistry, inventory, check_target, f"[{index}]")
            y += PANEL_ROW_HEIGHT
        if ready and blocked:
            self.assets.text(surface, "Faltando reagentes ou alvo:", (rect.left + 14, y), "small", config.COLOR_UI_MUTED)
            y += 26
        for recipe, result, check_target in blocked:
            self._draw_recipe_row(surface, rect, y, recipe, result, chemistry, inventory, check_target, " - ")
            y += PANEL_ROW_HEIGHT

    def _draw_recipe_row(self, surface, panel, y, recipe, result, chemistry, inventory, target, key: str) -> None:
        a = self.assets
        x = panel.left + 14
        title_color = config.COLOR_UI_HIGHLIGHT if result.ok else config.COLOR_UI_MUTED
        a.text(surface, f"{key} {recipe.name}", (x, y), "bold", title_color)
        status_color = config.COLOR_UI_OK if result.ok else config.COLOR_UI_BAD
        a.text(surface, result.reason, (panel.right - 14, y + 1), "small", status_color, "topright")
        a.text(surface, recipe.pretty_equation, (x + 8, y + 20), "normal", config.COLOR_UI_TEXT if result.ok else config.COLOR_UI_MUTED)

        # Reagentes: tem/precisa, verde quando suficiente.
        per_mol = recipe.is_application and target is None
        cx = x + 8
        requirements = chemistry.requirements(recipe, target)
        chips = [(item, qty, False) for item, qty in requirements.items()] + [(tool, 1, True) for tool in recipe.tools]
        for item_id, qty, is_tool in chips:
            have = inventory.count(item_id)
            enough = have >= qty
            if is_tool:
                label = f"{chemistry.items.formula(item_id)} {'ok' if enough else 'falta'}"
            elif per_mol:
                label = f"{chemistry.items.formula(item_id)} {have} ({qty}/mol)"
            else:
                label = f"{chemistry.items.formula(item_id)} {have}/{qty}"
            a.draw_hexagon(surface, (cx + 6, y + 47), 6, chemistry.items.item_class(item_id))
            width = a.text(surface, label, (cx + 16, y + 39), "normal", config.COLOR_UI_OK if enough else config.COLOR_UI_BAD).width
            cx += width + 30
        if recipe.is_application:
            target_label = f"alvo: {pretty_formula(recipe.target_name)}"
            a.text(surface, target_label, (panel.right - 14, y + 40), "small", config.COLOR_UI_MUTED, "topright")
        a.text(surface, pretty_formula(recipe.principle), (x + 8, y + 60), "small", config.COLOR_UI_MUTED)
