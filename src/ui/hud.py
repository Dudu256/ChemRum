"""HUD no canto superior esquerdo (GDD §3 e §7).

Linha de armadura (estilo Minecraft) logo acima da linha de corações.
O HUD só decide o layout; os ícones vêm do AssetManager.
"""
import math

HUD_MARGIN_X = 16
ARMOR_ROW_Y = 14
HEART_ROW_Y = 42
ARMOR_SPACING = 26
HEART_SPACING = 30


class HUD:
    BOTTOM = HEART_ROW_Y + 30  # primeira linha livre abaixo do HUD

    def __init__(self, assets):
        self.assets = assets

    def draw(self, surface, player) -> None:
        self._draw_row(surface, "armor", player.armor, player.max_armor, ARMOR_ROW_Y, ARMOR_SPACING)
        self._draw_row(surface, "heart", player.life, player.max_life, HEART_ROW_Y, HEART_SPACING)

    def _draw_row(self, surface, kind: str, value: float, maximum: float, y: int, spacing: int) -> None:
        for i in range(math.ceil(maximum)):
            fill = max(0.0, min(1.0, value - i))  # 1 = cheio, 0.5 = metade, 0 = vazio
            self.assets.draw_meter_icon(surface, kind, (HUD_MARGIN_X + i * spacing, y), fill)
