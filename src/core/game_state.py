"""Máquina de estados global do jogo.

Os estados previstos no GDD entram nas etapas em que são necessários:
PLAYING (Etapa 1), GAMEOVER (Etapa 2, quando a vida chega a 0),
CRAFTING (Etapa 3), LOCKPICK (Etapa 4) e PAUSED (Etapa 7).
"""
from enum import Enum, auto


class GameState(Enum):
    MENU = auto()       # lobby (tela inicial): novo jogo, continuar, configurações, manual
    PLAYING = auto()
    CRAFTING = auto()   # bancada (mistura livre) aberta; a simulação continua rodando
    ANALYZING = auto()  # ficha de análise de um obstáculo; jogador parado, mundo segue
    LOCKPICK = auto()   # minigame da fechadura; o jogador fica parado, o mundo segue
    MINIGAME = auto()   # minigames de reações (titulação, chama, pilha...); idem
    PAUSED = auto()     # menu ESC: a simulação congela (o dt não é aplicado)
    GAMEOVER = auto()
    VICTORY = auto()    # atravessou o portão final do Setor 15


# Estados em que a simulação do mundo avança a cada quadro.
SIMULATED_STATES = {GameState.PLAYING, GameState.CRAFTING, GameState.ANALYZING, GameState.LOCKPICK,
                    GameState.MINIGAME}

# Estados em que as mãos do jogador estão ocupadas (não anda).
FROZEN_PLAYER_STATES = {GameState.ANALYZING, GameState.LOCKPICK, GameState.MINIGAME}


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
