"""ChemScape: Post-Collapse — ponto de entrada e loop principal (60 FPS).

Etapa 1: janela adaptativa, movimento com posturas, pulo, colisão
deslizante e câmera suave numa sala de testes estática.
Etapa 2: pisos com acústica (anéis sonoros), vida/armadura com HUD,
armadilhas de urso e nuvens tóxicas.
Etapa 3: coleta contextual (E), inventário, painel de síntese (Tab/Q) e
barreiras químicas (poça de H2SO4, grade oxidada).
"""
import sys

import pygame

import config
from src.core.asset_manager import AssetManager
from src.core.game_state import SIMULATED_STATES, GameState, GameStateManager
from src.entities.interactables import ChemicalBarrier, CollectionPoint, find_interaction_target
from src.entities.player import Player, PlayerControls
from src.systems.acoustics import AcousticsSystem
from src.systems.chemistry import ChemistryEngine, Inventory
from src.ui.hud import HUD
from src.world.camera import Camera
from src.world.test_room import TestRoom

NUMBER_KEYS = [pygame.K_1, pygame.K_2, pygame.K_3, pygame.K_4, pygame.K_5,
               pygame.K_6, pygame.K_7, pygame.K_8, pygame.K_9]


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
        self.hud = HUD(self.assets)
        self.chemistry = ChemistryEngine()  # carrega e valida items.json/recipes.json

        self.running = True
        self.show_debug = False
        self.jump_pressed = False
        self.reset_run()

    def reset_run(self) -> None:
        """(Re)cria tudo o que pertence a uma partida."""
        self.state = GameStateManager(GameState.PLAYING)
        self.world = TestRoom(items=self.chemistry.items)
        self.player = Player(self.world.spawn)
        self.inventory = Inventory(self.chemistry.items)
        self.acoustics = AcousticsSystem()
        self.camera = Camera(config.VIRTUAL_WIDTH, config.VIRTUAL_HEIGHT, self.world.bounds)
        self.camera.snap_to(self.player.pos)
        self.interaction_target = None
        self.hud.messages.clear()

    # ------------------------------------------------------------------
    # Loop principal
    # ------------------------------------------------------------------
    def run(self) -> None:
        while self.running:
            dt = min(self.clock.tick(config.FPS) / 1000.0, config.MAX_DT)
            self.handle_events()
            if self.state.current in SIMULATED_STATES:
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
                self.handle_key(event.key)
            elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                self.handle_click(self.display.window_to_virtual(event.pos))

    def handle_key(self, key) -> None:
        crafting = self.state.is_state(GameState.CRAFTING)
        if key == config.KEY_QUIT:
            if crafting:
                self.state.change(GameState.PLAYING)  # Esc fecha o painel primeiro
            else:
                self.running = False
        elif key == config.KEY_FULLSCREEN:
            self.display.toggle_fullscreen()
        elif self.state.is_state(GameState.GAMEOVER):
            if key == config.KEY_RESTART:
                self.reset_run()
        elif key == config.KEY_JUMP:
            self.jump_pressed = True
        elif key in config.KEYS_INTERACT:
            self.interact()
        elif key in config.KEYS_CRAFT_PANEL:
            self.state.change(GameState.PLAYING if crafting else GameState.CRAFTING)
        elif crafting and key in NUMBER_KEYS:
            self.craft_ready_recipe(NUMBER_KEYS.index(key))
        elif config.DEBUG_MODE:
            self.handle_debug_key(key)

    def handle_click(self, point) -> None:
        if self.state.is_state(GameState.CRAFTING):
            recipe = self.hud.recipe_at(point)
            if recipe is not None:
                self.perform_recipe(recipe)
                return
        if self.state.current in SIMULATED_STATES:
            self.interact()

    def handle_debug_key(self, key) -> None:
        if key == config.KEY_DEBUG:
            self.show_debug = not self.show_debug
        elif key == config.KEY_DEBUG_ADD_ARMOR:
            self.player.add_armor(1)
        elif key == config.KEY_DEBUG_HEAL:
            self.player.heal(1)

    # ------------------------------------------------------------------
    # Interação, coleta e síntese
    # ------------------------------------------------------------------
    def interact(self) -> None:
        target = find_interaction_target(self.player, self.world.interactables)
        if isinstance(target, CollectionPoint):
            self.collect(target)
        elif isinstance(target, ChemicalBarrier):
            recipe, need = self.chemistry.best_recipe_for(target, self.player, self.inventory)
            if recipe is None:
                self.hud.push_message(need, config.COLOR_UI_BAD)
            else:
                self.perform_recipe(recipe, target)

    def collect(self, point: CollectionPoint) -> None:
        gained = point.collect(self.inventory)
        if not gained:
            self.hud.push_message(f"{point.name}: nada de novo para levar", config.COLOR_UI_MUTED)
            return
        items = self.chemistry.items
        listed = ", ".join(f"+{qty} {items.formula(i)}" for i, qty in gained.items())
        self.hud.push_message(f"{point.name}: {listed}", config.COLOR_UI_OK)

    def craft_ready_recipe(self, index: int) -> None:
        ready, _ = self.hud.crafting_lists(self.chemistry, self.player, self.inventory, self.interaction_target)
        if index < len(ready):
            recipe, _, target = ready[index]
            self.perform_recipe(recipe, target)

    def perform_recipe(self, recipe, target=None) -> None:
        if recipe.is_application and target is None:
            target = self.interaction_target
        check = self.chemistry.check(recipe, self.player, self.inventory, target)
        if not check.ok:
            self.hud.push_message(check.reason, config.COLOR_UI_BAD)
            return
        message = self.chemistry.perform(recipe, self.player, self.inventory, self.acoustics, target)
        self.hud.push_message(message, config.COLOR_UI_HIGHLIGHT)

    # ------------------------------------------------------------------
    # Atualização e desenho
    # ------------------------------------------------------------------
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
        for obj in self.world.interactables:
            obj.update(dt, self.player, self.acoustics)
        self.acoustics.track_player(self.player, self.world)
        self.acoustics.update(dt)
        self.hud.update(dt)
        self.camera.update(dt, self.player.pos)
        self.interaction_target = find_interaction_target(self.player, self.world.interactables)
        if self.player.is_dead:
            self.state.change(GameState.GAMEOVER)

    def draw(self) -> None:
        canvas = self.display.canvas
        self.assets.draw_floor(canvas, self.camera, self.world)
        self.assets.draw_interactables(canvas, self.camera, self.world, self.show_debug)
        self.assets.draw_world(canvas, self.camera, self.world)
        self.assets.draw_structures(canvas, self.camera, self.world)
        self.assets.draw_sound_events(canvas, self.camera, self.acoustics.events)
        self.assets.draw_player(canvas, self.camera, self.player)
        self.assets.draw_toxic_clouds(canvas, self.camera, self.world)

        crafting = self.state.is_state(GameState.CRAFTING)
        self.hud.draw(canvas, self.player, self.inventory, self.chemistry, self.interaction_target, crafting)
        if self.show_debug and not crafting:
            self.assets.draw_debug(canvas, self.camera, self.world, self.player, self.debug_lines(), top=HUD.BOTTOM)
        if self.state.is_state(GameState.GAMEOVER):
            self.assets.draw_game_over(canvas)

    def debug_lines(self) -> list:
        p = self.player
        floor = config.FLOOR_TYPES[self.world.floor_at(p.pos)]
        lines = [
            f"FPS {self.clock.get_fps():5.1f}   {self.display.window_info}",
            f"pos ({p.pos.x:7.1f}, {p.pos.y:7.1f})   vel {p.speed:6.1f} px/s",
            f"postura {p.posture.value}   no ar: {'sim' if p.airborne else 'nao'}",
            f"piso {floor['label']} (k={floor['k']})",
            f"vida {p.life:.1f}/{p.max_life:.0f}   armadura {p.armor:.1f}/{p.max_armor:.0f}   i-frames {p.invulnerable_timer:.2f}s",
        ]
        last = self.acoustics.last_event
        if last is not None:
            origin = f" em {config.FLOOR_TYPES[last.floor]['label']}" if last.floor else ""
            lines.append(f"ultimo som: {last.source}{origin}  R = {last.radius:.0f} px")
        lines += [
            "WASD/setas mover | Shift correr | Ctrl/C esgueirar | Espaco pular",
            "E/clique interagir | Tab/Q sintese | F5 +armadura | F6 +vida | F11 tela cheia",
        ]
        return lines


if __name__ == "__main__":
    Game().run()
