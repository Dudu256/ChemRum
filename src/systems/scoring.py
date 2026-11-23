"""Pontuação (GDD §4).

  * cada reagente coletado, reação concluída e setor alcançado soma pontos;
  * multiplicador de eficiência: cada ação limpa (reação certa, síntese,
    fechadura aberta) aumenta o multiplicador; desperdício (reagente errado,
    mistura perigosa, fechadura superaquecida) o zera para 1,0;
  * o recorde (high score) fica guardado aqui e é salvo em disco na Etapa 7.
"""
import config


class ScoreSystem:
    def __init__(self, best: int = 0):
        self.score = 0
        self.best = best
        self.multiplier = 1.0
        self.popups = []   # [texto, tempo restante] — "+100" que aparece ao lado do placar

    def add(self, points: float, label: str = "") -> int:
        """Pontos diretos (sem multiplicador): coleta, setor, descoberta."""
        gained = round(points)
        if gained <= 0:
            return 0
        self.score += gained
        self.best = max(self.best, self.score)
        self.popups.append([f"+{gained} {label}".strip(), 1.6])
        self.popups = self.popups[-4:]
        return gained

    def clean_action(self, base_points: float, label: str = "") -> int:
        """Ação eficiente: pontua com o multiplicador atual e o aumenta."""
        gained = self.add(base_points * self.multiplier, label)
        self.multiplier = min(config.EFFICIENCY_MAX, self.multiplier + config.EFFICIENCY_STEP)
        return gained

    def waste(self) -> None:
        if self.multiplier > 1.0:
            self.popups.append(["eficiência perdida", 1.6])
        self.multiplier = 1.0

    def update(self, dt: float) -> None:
        for popup in self.popups:
            popup[1] -= dt
        self.popups = [p for p in self.popups if p[1] > 0]
