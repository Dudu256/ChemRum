"""ChemScape: Post-Collapse — ponto de entrada e loop principal (60 FPS).

Etapa 1 do Roteiro: janela adaptativa, movimento com posturas, pulo,
colisão deslizante e câmera suave numa sala de testes estática.
"""
import sys

import pygame

import config
from src.core.asset_manager import AssetManager
from src.core.game_state import GameState, GameStateManager
from src.entities.player import Player, PlayerControls
from src.world.camera import Camera
from src.world.test_room import TestRoom


def enable_windows_dpi_awareness() -> None:
    """No Windows, faz o pygame enxergar a resolução nativa real do monitor."""
    if sys.platform != "win32":
        return
    try:
        import ctypes
        ctypes.windll.user32.SetProcessDPIAware()
    except (AttributeError, OSError):
        pass


class Display:
    """Janela real + canvas virtual fixo (1280×720) escalonado com letterbox."""

    def __init__(self):
        self.canvas = pygame.Surface((config.VIRTUAL_WIDTH, config.VIRTUAL_HEIGHT))
        self.desktop_size = pygame.display.get_desktop_sizes()[0]
        self.fullscreen = False
        self._scaled = None
        self._scale = 1.0
        self._offset = (0, 0)
        self._open_window()

    def _windowed_size(self) -> tuple:
        max_w = self.desktop_size[0] * config.WINDOW_SCREEN_FRACTION
        max_h = self.desktop_size[1] * config.WINDOW_SCREEN_FRACTION
        scale = min(max_w / config.VIRTUAL_WIDTH, max_h / config.VIRTUAL_HEIGHT)
        return int(config.VIRTUAL_WIDTH * scale), int(config.VIRTUAL_HEIGHT * scale)

    def _open_window(self) -> None:
        if self.fullscreen:
            pygame.display.set_mode(self.desktop_size, pygame.FULLSCREEN)
        else:
            pygame.display.set_mode(self._windowed_size(), pygame.RESIZABLE)
        pygame.display.set_caption(config.WINDOW_TITLE)

    def toggle_fullscreen(self) -> None:
        self.fullscreen = not self.fullscreen
        self._open_window()

    def present(self) -> None:
        window = pygame.display.get_surface()
        win_w, win_h = window.get_size()
        self._scale = min(win_w / config.VIRTUAL_WIDTH, win_h / config.VIRTUAL_HEIGHT)
        out_w = max(1, int(config.VIRTUAL_WIDTH * self._scale))
        out_h = max(1, int(config.VIRTUAL_HEIGHT * self._scale))
        self._offset = ((win_w - out_w) // 2, (win_h - out_h) // 2)

        window.fill(config.COLOR_LETTERBOX)
        if (out_w, out_h) == self.canvas.get_size():
            window.blit(self.canvas, self._offset)
        else:
            if self._scaled is None or self._scaled.get_size() != (out_w, out_h):
                self._scaled = pygame.Surface((out_w, out_h))
            if config.SMOOTH_SCALING:
                pygame.transform.smoothscale(self.canvas, (out_w, out_h), self._scaled)
            else:
                pygame.transform.scale(self.canvas, (out_w, out_h), self._scaled)
            window.blit(self._scaled, self._offset)
        pygame.display.flip()

    def window_to_virtual(self, point) -> pygame.Vector2:
        return pygame.Vector2(
            (point[0] - self._offset[0]) / self._scale,
            (point[1] - self._offset[1]) / self._scale,
        )

    @property
    def window_info(self) -> str:
        w, h = pygame.display.get_surface().get_size()
        return f"janela {w}x{h}  escala {self._scale:.2f}"


class Game:
    def __init__(self):
        enable_windows_dpi_awareness()
        pygame.init()
        self.display = Display()
        self.clock = pygame.time.Clock()
        self.assets = AssetManager()
        self.state = GameStateManager(GameState.PLAYING)

        self.world = TestRoom()
        self.player = Player(self.world.spawn)
        self.camera = Camera(config.VIRTUAL_WIDTH, config.VIRTUAL_HEIGHT, self.world.bounds)
        self.camera.snap_to(self.player.pos)

        self.running = True
        self.show_debug = False
        self.jump_pressed = False

    # ------------------------------------------------------------------
    # Loop principal
    # ------------------------------------------------------------------
    def run(self) -> None:
        while self.running:
            dt = min(self.clock.tick(config.FPS) / 1000.0, config.MAX_DT)
            self.handle_events()
            if self.state.is_state(GameState.PLAYING):
                self.update(dt)
            self.draw()
            self.display.present()
        pygame.quit()

    def handle_events(self) -> None:
        self.jump_pressed = False
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                self.running = False
            elif event.type == pygame.KEYDOWN:
                if event.key == config.KEY_QUIT:
                    self.running = False
                elif event.key == config.KEY_JUMP:
                    self.jump_pressed = True
                elif event.key == config.KEY_FULLSCREEN:
                    self.display.toggle_fullscreen()
                elif event.key == config.KEY_DEBUG and config.DEBUG_MODE:
                    self.show_debug = not self.show_debug

    def read_controls(self) -> PlayerControls:
        keys = pygame.key.get_pressed()

        def held(key_group):
            return any(keys[k] for k in key_group)

        move = pygame.Vector2(
            held(config.KEYS_RIGHT) - held(config.KEYS_LEFT),
            held(config.KEYS_DOWN) - held(config.KEYS_UP),
        )
        mouse_virtual = self.display.window_to_virtual(pygame.mouse.get_pos())
        return PlayerControls(
            move=move,
            run=held(config.KEYS_RUN),
            sneak=held(config.KEYS_SNEAK),
            jump=self.jump_pressed,
            aim=self.camera.screen_to_world(mouse_virtual),
        )

    def update(self, dt: float) -> None:
        self.player.update(dt, self.read_controls(), self.world)
        self.camera.update(dt, self.player.pos)

    def draw(self) -> None:
        canvas = self.display.canvas
        self.assets.draw_floor(canvas, self.camera)
        self.assets.draw_world(canvas, self.camera, self.world)
        self.assets.draw_player(canvas, self.camera, self.player)
        if self.show_debug:
            self.assets.draw_debug(canvas, self.camera, self.world, self.player, self.debug_lines())

    def debug_lines(self) -> list:
        p = self.player
        return [
            f"FPS {self.clock.get_fps():5.1f}   {self.display.window_info}",
            f"pos ({p.pos.x:7.1f}, {p.pos.y:7.1f})   vel {p.speed:6.1f} px/s",
            f"postura {p.posture.value}   no ar: {'sim' if p.airborne else 'nao'}",
            "WASD/setas mover | Shift correr | Ctrl/C esgueirar | Espaco pular",
            "F3 depuracao | F11 tela cheia | Esc sair",
        ]


if __name__ == "__main__":
    Game().run()
