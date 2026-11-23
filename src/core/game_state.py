"""Máquina de estados global do jogo.

Na Etapa 1 só existe o estado PLAYING. Os demais estados previstos no GDD
(PAUSED, CRAFTING, LOCKPICK, GAMEOVER) entram nas etapas em que forem
necessários, conforme o Roteiro de Implantação.
"""
from enum import Enum, auto


class GameState(Enum):
    PLAYING = auto()


class GameStateManager:
    """Guarda o estado atual e o anterior (útil para voltar de menus)."""

    def __init__(self, initial: GameState):
        self.current = initial
        self.previous = None

    def change(self, new_state: GameState) -> None:
        if new_state is self.current:
            return
        self.previous = self.current
        self.current = new_state

    def is_state(self, state: GameState) -> bool:
        return self.current is state
