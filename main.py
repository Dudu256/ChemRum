"""ChemScape: Post-Collapse — ponto de entrada e loop principal (60 FPS).

Etapa 1: janela adaptativa, movimento com posturas, pulo, colisão
deslizante e câmera suave numa sala de testes estática.
Etapa 2: pisos com acústica (anéis sonoros), vida/armadura com HUD,
armadilhas de urso e nuvens tóxicas.
Etapa 3: coleta contextual (E), inventário, painel de síntese (Tab/Q) e
barreiras químicas (poça de H2SO4, grade oxidada).
Etapa 4: porta com fechadura emperrada e minigame de dilatação térmica
(estado LOCKPICK).
Revisão da química (descoberta): ficha de análise com equação lacunada
(estado ANALYZING), bancada de mistura livre e caderno de reações.
Etapa 5: zumbis com FSM (patrulha, suspeita, perseguição, busca), cone de
visão com raycasting 2D e audição dos sons gerados pelo jogador.
Etapa 6: mapa infinito por setores (tool-gating), aviso de setor e pontuação.
Etapa 7: menu de pausa (ESC) com configurações, save/load em JSON e áudio real.
Etapa 8: sprites .png (USE_SPRITES, F9 alterna), partículas e flash de dano;
checkpoint no início de cada setor.
Campanha: 15 setores com vitória, construções por bioma, termita e orçamento de itens.
Minigames de reações (estado MINIGAME): titulação da poça, garrafa de CO2
(G), teste de chama, chama do maçarico na decapagem e pilha improvisada.

Uso:  python main.py              lobby -> campanha de 15 setores (semente aleatória)
      python main.py --seed 42    campanha reproduzível
      python main.py --sandbox    direto na sala de testes (sem lobby)
"""
import copy
import sys

import pygame

import config
from src.core.asset_manager import AssetManager
from src.core.audio import AudioManager
from src.core.save_manager import SaveManager
from src.core.game_state import FROZEN_PLAYER_STATES, SIMULATED_STATES, GameState, GameStateManager
from src.entities.interactables import (
    AcidPuddle, ChemicalBarrier, CollectionPoint, ElectricDoor, LockedDoor, ToxicCloud, UnlabeledShelf,
    find_interaction_target,
)
from src.entities.player import Player, PlayerControls
from src.minigames.base import MinigameContext, MinigameInput
from src.minigames.battery import BatteryGame
from src.minigames.co2_bottle import BottleThrower
from src.minigames.decapagem import DecapagemGame
from src.minigames.flame_test import FlameTestGame
from src.minigames.smoke_bomb import SmokeBombs
from src.minigames.titration import TITRATION_ITEMS, TitrationGame
from src.systems import lockpick
from src.systems.acoustics import AcousticsSystem
from src.systems.chemistry import ChemistryEngine, Inventory, Notebook
from src.systems.scoring import ScoreSystem
from src.ui.hud import (
    ACTION_APPLY_ITEM, ACTION_CLEAR, ACTION_MIX, ACTION_PREPARE_RECIPE, ACTION_TOGGLE_ITEM, HUD, MIX_SLOTS,
    item_index_for_key,
)
from src.ui.main_menu import MainMenu
from src.ui.manual import ManualScreen
from src.ui.pause_menu import PauseMenu
from src.world.camera import Camera
from src.world.chunk_gen import MAX_SECTORS, SectorWorld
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
        self.set_fullscreen(not self.fullscreen)

    def set_fullscreen(self, fullscreen: bool) -> None:
        if fullscreen != self.fullscreen:
            self.fullscreen = fullscreen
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
    def __init__(self, sandbox: bool = False, seed: int = None, save_dir=None, lobby: bool = False):
        """sandbox=True usa a sala de testes fixa; save_dir troca a pasta de saves (testes);
        lobby=True começa na tela inicial."""
        enable_windows_dpi_awareness()
        pygame.mixer.pre_init(config.AUDIO_RATE, -16, 2, 512)  # latência baixa para os passos
        pygame.init()
        self.saves = SaveManager(save_dir) if save_dir is not None else SaveManager()
        self.settings = self.saves.load_settings()
        self.display = Display()
        self.display.set_fullscreen(self.settings.fullscreen)
        self.clock = pygame.time.Clock()
        self.assets = AssetManager()
        self.audio = AudioManager(self.settings)
        self.audio.start_music()   # toca do lobby ao fim, sem reiniciar entre partidas
        self.hud = HUD(self.assets)
        self.pause_menu = PauseMenu(self.assets, self.settings)
        self.main_menu = MainMenu(self.assets, self.settings)
        self.manual = ManualScreen(self.assets)
        self.chemistry = ChemistryEngine()  # carrega e valida items.json/recipes.json

        self.sandbox = sandbox
        self.seed = seed if seed is not None else config.WORLD_SEED
        self.initial_seed = self.seed      # "novo jogo" volta a usar a semente pedida (ou sorteia)
        self.best_score = self.settings.high_score
        self.running = True
        self.show_debug = False
        self.zombies_enabled = True   # F8 (teste) desliga os zumbis
        self.jump_pressed = False
        self.reset_run()
        if lobby:
            self.open_lobby()

    def reset_run(self) -> None:
        """(Re)cria tudo o que pertence a uma partida."""
        self.state = GameStateManager(GameState.PLAYING)
        if self.sandbox:
            self.world = TestRoom(items=self.chemistry.items)
        else:
            self.world = SectorWorld(self.chemistry, self.seed)
        self.score = ScoreSystem(best=self.best_score)
        self.player = Player(self.world.spawn)
        self.inventory = Inventory(self.chemistry.items)
        self.acoustics = AcousticsSystem()
        self.camera = Camera(config.VIRTUAL_WIDTH, config.VIRTUAL_HEIGHT, self.world.bounds)
        self.camera.snap_to(self.player.pos)
        self.interaction_target = None
        self.notebook = Notebook()       # reações descobertas nesta partida
        self.bench_selection = []        # itens marcados na bancada (estado CRAFTING)
        self.analysis_target = None      # obstáculo na ficha de análise (estado ANALYZING)
        self.lock_door = None            # porta aberta no minigame (estado LOCKPICK)
        self.lock_closing = 0.0          # s até fechar o minigame depois de abrir a porta
        self.minigame = None             # minigame de reação aberto (estado MINIGAME)
        self.bottles = BottleThrower()   # garrafa de CO2 (agitar com G, arremessar ao soltar)
        self.smoke = SmokeBombs()        # bombas de fumaça (F): bloqueiam a visão dos zumbis
        self.world.smoke = self.smoke
        self.time = 0.0
        self.last_sound_uid = 0          # sons da acústica já tocados no áudio real
        self.paused_from = GameState.PLAYING
        self.hud.messages.clear()
        self.hud.show_banner(self.sector_title(1))
        self.checkpoint = None
        self.make_checkpoint()           # início da partida = primeiro checkpoint

    def sector_title(self, index: int) -> str:
        if self.sandbox:
            return "SALA DE TESTES"
        return f"SETOR {index:02d}/{MAX_SECTORS} — {self.world.sector_name(index)}"

    @property
    def current_sector(self) -> int:
        return self.world.sector_index_at(self.player.pos)

    # ------------------------------------------------------------------
    # Loop principal
    # ------------------------------------------------------------------
    def run(self) -> None:
        while self.running:
            self.frame(min(self.clock.tick(config.FPS) / 1000.0, config.MAX_DT))
        self.shutdown()

    def frame(self, dt: float) -> None:
        """Um quadro: entrada, simulação (só se não estiver pausado) e desenho."""
        self.handle_events()
        if self.state.current in SIMULATED_STATES:
            self.update(dt)
        elif self.state.is_state(GameState.MENU):
            self.main_menu.update(dt)
        self.hud.set_mouse(self.display.window_to_virtual(pygame.mouse.get_pos()))
        self.hud.tick(dt, self.inventory, self.bench_selection,
                      self.lock_door.lock if self.state.is_state(GameState.LOCKPICK) else None)
        self.draw()
        self.display.present()

    def shutdown(self) -> None:
        self.remember_high_score()
        pygame.quit()

    def handle_events(self) -> None:
        self.jump_pressed = False
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                self.running = False
            elif self.manual.active:
                if event.type == pygame.KEYDOWN:
                    if event.key == config.KEY_FULLSCREEN:
                        self.display.toggle_fullscreen()
                    else:
                        self.manual.handle_key(event.key)
                elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                    self.manual.handle_click(self.display.window_to_virtual(event.pos))
            elif self.state.is_state(GameState.MENU):
                self.handle_lobby_event(event)
            elif event.type == pygame.KEYDOWN:
                self.handle_key(event.key, getattr(event, "mod", 0))  # eventos sintéticos podem não ter "mod"
            elif event.type == pygame.MOUSEMOTION and self.state.is_state(GameState.PAUSED):
                self.pause_menu.handle_motion(self.display.window_to_virtual(event.pos))
            elif event.type == pygame.MOUSEBUTTONDOWN:
                if self.state.is_state(GameState.PAUSED):
                    if event.button == 1:
                        self.run_menu_action(self.pause_menu.handle_click(self.display.window_to_virtual(event.pos)))
                elif self.state.is_state(GameState.LOCKPICK):
                    pass  # aquecer (esquerdo) e girar (direito) são lidos por quadro: é preciso segurar
                elif self.state.is_state(GameState.MINIGAME):
                    if event.button in (1, 3):
                        self.minigame.handle_click(self.display.window_to_virtual(event.pos), event.button)
                elif event.button == 1:
                    self.handle_click(self.display.window_to_virtual(event.pos))
            elif event.type == pygame.MOUSEWHEEL and self.state.is_state(GameState.MINIGAME):
                self.minigame.handle_wheel(event.y)

    def handle_key(self, key, mod: int = 0) -> None:
        crafting = self.state.is_state(GameState.CRAFTING)
        if self.state.is_state(GameState.PAUSED):
            self.run_menu_action(self.pause_menu.handle_key(key))
        elif self.state.is_state(GameState.LOCKPICK):
            self.handle_lockpick_key(key)
        elif self.state.is_state(GameState.MINIGAME):
            self.handle_minigame_key(key)
        elif self.state.is_state(GameState.ANALYZING):
            self.handle_analysis_key(key, mod)
        elif key == config.KEY_PAUSE:
            if crafting:
                self.close_bench()  # Esc fecha o painel primeiro
            else:
                self.open_pause()
        elif key == config.KEY_FULLSCREEN:
            self.display.toggle_fullscreen()
        elif self.state.is_state(GameState.GAMEOVER):
            if key == config.KEY_RESTART:
                self.restart_from_checkpoint()
            elif key == config.KEY_NEW_GAME:
                self.new_game()
        elif self.state.is_state(GameState.VICTORY):
            if key == config.KEY_NEW_GAME:
                self.new_game()
        elif key == config.KEY_JUMP:
            self.jump_pressed = True
        elif key in config.KEYS_INTERACT:
            self.interact()
        elif key == config.KEY_THROW and self.state.is_state(GameState.PLAYING):
            if not self.bottles.start(self.inventory, self.hud) and not self.bottles.shaking:
                self.hud.push_message("Sem garrafa de CO₂ (NaHCO₃ + vinagre na bancada)", config.COLOR_UI_MUTED)
        elif key == config.KEY_SMOKE and self.state.is_state(GameState.PLAYING):
            if not self.smoke.drop(self.player.pos, self.inventory, self.hud):
                self.hud.push_message("Sem bomba de fumaça (salitre + carvão na bancada)", config.COLOR_UI_MUTED)
        elif key in config.KEYS_CRAFT_PANEL:
            if crafting:
                self.close_bench()
            else:
                self.state.change(GameState.CRAFTING)
        elif crafting and item_index_for_key(key, bool(mod & pygame.KMOD_SHIFT)) is not None:
            items = self.hud.bench_items(self.inventory)
            index = item_index_for_key(key, bool(mod & pygame.KMOD_SHIFT))
            if index < len(items):
                self.toggle_bench_item(items[index])
        elif crafting and key in config.KEYS_BENCH_MIX:
            self.mix_bench()
        elif crafting and key == config.KEY_BENCH_CLEAR:
            self.bench_selection.clear()
        elif config.DEBUG_MODE:
            self.handle_debug_key(key)

    def handle_click(self, point) -> None:
        action = self.hud.hit_at(point)
        if self.state.is_state(GameState.CRAFTING) and action is not None:
            kind, value = action
            if kind == ACTION_TOGGLE_ITEM:
                self.toggle_bench_item(value)
            elif kind == ACTION_PREPARE_RECIPE:
                recipe = self.chemistry.recipe(value)
                self.bench_selection = [i for i in self.hud.bench_items(self.inventory) if i in recipe.components]
            elif kind == ACTION_MIX:
                self.mix_bench()
            elif kind == ACTION_CLEAR:
                self.bench_selection.clear()
            return
        if self.state.is_state(GameState.ANALYZING):
            if action is not None and action[0] == ACTION_APPLY_ITEM:
                self.apply_to_analysis_target(action[1])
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
        elif key == config.KEY_DEBUG_LOCK_KIT:
            self.inventory.add("macarico", 1)
            self.inventory.add("H2O", 2)
            self.hud.push_message("Kit de teste: maçarico + 2 H₂O", config.COLOR_UI_MUTED)
        elif key == config.KEY_DEBUG_MINIGAME_KIT:
            for item, qty in (("macarico", 1), ("NaOH", 4), ("NaHCO3", 3), ("vinagre", 3), ("garrafa_co2", 2),
                              ("sucata", 1), ("H2SO4", 3), ("H2O", 1), ("bomba_fumaca", 1), ("sulfato_cobre", 1)):
                self.inventory.add(item, qty)
            self.hud.push_message("Kit de teste dos minigames", config.COLOR_UI_MUTED)
        elif key == config.KEY_DEBUG_SPRITES:
            self.assets.set_use_sprites(not self.assets.use_sprites)
            self.hud.push_message(f"Modo visual: {'sprites' if self.assets.use_sprites else 'primitivas'} (teste)",
                                  config.COLOR_UI_MUTED)
        elif key == config.KEY_DEBUG_ZOMBIES:
            self.zombies_enabled = not self.zombies_enabled
            self.hud.push_message(f"Zumbis {'ligados' if self.zombies_enabled else 'desligados'} (teste)",
                                  config.COLOR_UI_MUTED)

    # ------------------------------------------------------------------
    # Lobby (tela inicial) e manual
    # ------------------------------------------------------------------
    def open_lobby(self) -> None:
        self.remember_high_score()
        self.main_menu.open(can_load=self.saves.has_save())
        self.state.change(GameState.MENU)
        self.audio.set_torch(False)

    def handle_lobby_event(self, event) -> None:
        if event.type == pygame.KEYDOWN:
            if event.key == config.KEY_FULLSCREEN:
                self.display.toggle_fullscreen()
            else:
                self.run_lobby_action(self.main_menu.handle_key(event.key))
        elif event.type == pygame.MOUSEMOTION:
            self.main_menu.handle_motion(self.display.window_to_virtual(event.pos))
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            self.run_lobby_action(self.main_menu.handle_click(self.display.window_to_virtual(event.pos)))

    def run_lobby_action(self, action) -> None:
        if action is None:
            return
        self.audio.play("ui_click", 0.6)
        if action == "new":
            self.sandbox = False
            self.new_game()
        elif action == "continue":
            if self.load_game():
                self.audio.pause_loops(False)
            else:
                self.main_menu.status = "Save inexistente ou inválido."
        elif action == "sandbox":
            self.sandbox = True
            self.reset_run()
        elif action == "manual":
            self.manual.open()
        elif action == "quit":
            self.running = False
        elif isinstance(action, tuple) and action[0] == "setting":
            self.apply_setting(action[1])

    # ------------------------------------------------------------------
    # Menu de pausa, configurações e save/load (Etapa 7)
    # ------------------------------------------------------------------
    def open_pause(self) -> None:
        self.paused_from = self.state.current
        finished = self.state.current in (GameState.GAMEOVER, GameState.VICTORY)
        self.pause_menu.open(can_save=not finished, can_load=self.saves.has_save())
        self.state.change(GameState.PAUSED)
        self.audio.set_torch(False)
        self.audio.pause_loops(True)
        self.audio.play("ui_click")

    def close_pause(self) -> None:
        self.state.change(self.paused_from)
        self.audio.pause_loops(False)

    def run_menu_action(self, action) -> None:
        if action is None:
            return
        self.audio.play("ui_click", 0.6)
        if action == "resume":
            self.close_pause()
        elif action == "save":
            self.save_game()
            self.pause_menu.status = f"Jogo salvo em saves/{self.saves.slot_path.name}"
            self.pause_menu.can_load = True
        elif action == "load":
            if self.load_game():
                self.audio.pause_loops(False)
            else:
                self.pause_menu.status = "Save inexistente ou inválido."
        elif action == "manual":
            self.manual.open()
        elif action == "lobby":
            self.audio.pause_loops(False)
            self.open_lobby()
        elif action == "quit":
            self.running = False
        elif isinstance(action, tuple) and action[0] == "setting":
            self.apply_setting(action[1])

    def apply_setting(self, name: str) -> None:
        if name in ("master_volume", "sfx_volume", "ambient_volume"):
            self.audio.apply_volumes()
            self.audio.play("pickup", 0.8)  # amostra do volume novo
        elif name == "fullscreen":
            self.display.set_fullscreen(self.settings.fullscreen)
        self.saves.save_settings(self.settings)

    def remember_high_score(self) -> None:
        self.best_score = max(self.best_score, self.score.best)
        if self.best_score > self.settings.high_score:
            self.settings.high_score = self.best_score
            self.saves.save_settings(self.settings)

    def build_save(self) -> dict:
        p = self.player
        return {
            "mode": "sandbox" if self.sandbox else "sectors",
            "world": self.world.export_state(),
            "player": {"pos": [p.pos.x, p.pos.y], "life": p.life, "armor": p.armor, "gas_filter": p.gas_filter_timer},
            "inventory": dict(self.inventory.counts),
            "notebook": sorted(self.notebook.discovered),
            "score": {"score": self.score.score, "multiplier": self.score.multiplier, "best": self.score.best},
            "checkpoint": self.checkpoint,
        }

    def save_game(self) -> None:
        self.remember_high_score()
        self.saves.save_game(self.build_save())

    def load_game(self) -> bool:
        data = self.saves.load_game()
        if data is None:
            return False
        self.apply_save(data)
        return True

    def apply_save(self, data: dict, message: str = "Jogo carregado.") -> None:
        """Recria a partida a partir do save: mesmo mundo (semente), setor, inventário e pontos."""
        self.sandbox = data.get("mode") == "sandbox"
        if not self.sandbox:
            self.seed = data["world"]["seed"]
        self.reset_run()
        self.world.import_state(data["world"])
        player = data["player"]
        self.player.pos.update(*player["pos"])
        self.player.life = player["life"]
        self.player.armor = player["armor"]
        self.player.gas_filter_timer = player.get("gas_filter", 0.0)
        self.inventory.counts = {k: v for k, v in data["inventory"].items() if k in self.chemistry.items.items}
        self.notebook.discovered = set(data.get("notebook", []))
        score = data.get("score", {})
        self.score.score = score.get("score", 0)
        self.score.multiplier = score.get("multiplier", 1.0)
        self.score.best = max(self.score.best, score.get("best", 0))
        self.camera.world_bounds = self.world.bounds
        self.camera.snap_to(self.player.pos)
        self.hud.show_banner(self.sector_title(self.current_sector))
        self.hud.push_message(message, config.COLOR_UI_OK)
        # O save carrega junto o checkpoint do setor; um checkpoint restaurado vira o próprio checkpoint.
        self.checkpoint = data.get("checkpoint") or {k: v for k, v in data.items() if k != "checkpoint"}

    # ------------------------------------------------------------------
    # Checkpoints (início de cada setor)
    # ------------------------------------------------------------------
    def make_checkpoint(self, position=None) -> None:
        """Foto da partida agora; `position` troca a posição (ex.: entrada do setor)."""
        data = self.build_save()
        data.pop("checkpoint", None)
        if position is not None:
            data["player"]["pos"] = [position[0], position[1]]
        self.checkpoint = copy.deepcopy(data)

    @property
    def checkpoint_sector(self) -> int:
        if not self.checkpoint:
            return 1
        return self.world.sector_index_at(self.checkpoint["player"]["pos"])

    def restart_from_checkpoint(self) -> None:
        """Volta ao início do setor com a vida cheia (inventário e pontos daquele momento)."""
        if not self.checkpoint:
            self.new_game()
            return
        data = copy.deepcopy(self.checkpoint)
        data["player"]["life"] = config.PLAYER_MAX_LIFE
        sector = self.checkpoint_sector
        self.apply_save(data, f"De volta ao checkpoint do Setor {sector:02d}.")

    def new_game(self) -> None:
        self.seed = self.initial_seed
        self.reset_run()

    # ------------------------------------------------------------------
    # Áudio
    # ------------------------------------------------------------------
    def update_audio(self) -> None:
        listener = self.player.pos
        for event in self.acoustics.events:
            if event.uid > self.last_sound_uid:
                self.audio.play_event(event, listener)
                self.assets.particles.on_sound_event(event)   # feedback visual do mesmo evento
        if self.acoustics.events:
            self.last_sound_uid = max(self.last_sound_uid, max(e.uid for e in self.acoustics.events))
        for zombie in self.world.zombies:
            for event in zombie.events:
                self.audio.play_at("zombie_alert" if event == "alert" else "zombie_groan", zombie.pos, listener)
            zombie.events.clear()
        lock = self.lock_door.lock if self.state.is_state(GameState.LOCKPICK) else None
        torch = getattr(self.minigame, "torch_on", False) if self.state.is_state(GameState.MINIGAME) else False
        self.audio.set_torch(torch or (lock is not None and lock.heating and not lock.jammed))

    # ------------------------------------------------------------------
    # Fechadura térmica (LOCKPICK)
    # ------------------------------------------------------------------
    def start_lockpick(self, door: LockedDoor) -> None:
        if self.inventory.count("macarico") == 0:
            self.hud.push_message("Fechadura de latão emperrada pela oxidação. Precisa de: Maçarico", config.COLOR_UI_BAD)
            return
        self.lock_door = door
        self.lock_closing = 0.0
        door.lock.sensitivity = self.settings.torch_sensitivity
        door.lock.release_torque()  # o E que abriu o minigame não conta como torque
        self.state.change(GameState.LOCKPICK)

    def stop_lockpick(self) -> None:
        if self.lock_door is not None:
            self.lock_door.lock.heating = False
            self.lock_door.lock.torquing = False
        self.lock_door = None
        if self.state.is_state(GameState.LOCKPICK):
            self.state.change(GameState.PLAYING)

    def handle_lockpick_key(self, key) -> None:
        lock = self.lock_door.lock
        if key == config.KEY_FULLSCREEN:
            self.display.toggle_fullscreen()
        elif key in config.KEYS_LOCK_EXIT:
            self.stop_lockpick()
        elif key == config.KEY_LOCK_WATER and not lock.unlocked:
            if self.inventory.count("H2O") == 0:
                self.hud.push_message("Sem água (H₂O) na mochila — só resta esperar esfriar", config.COLOR_UI_BAD)
            else:
                self.inventory.remove("H2O", 1)
                lock.quench()

    def lockpick_heating_held(self) -> bool:
        keys = pygame.key.get_pressed()
        return keys[config.KEY_LOCK_HEAT] or pygame.mouse.get_pressed()[0]

    def lockpick_torque_held(self) -> bool:
        keys = pygame.key.get_pressed()
        return any(keys[k] for k in config.KEYS_LOCK_TORQUE) or pygame.mouse.get_pressed()[2]

    def process_lock_events(self) -> None:
        """Converte eventos das fechaduras em sons (acústica) e pontos; o painel mostra o resto."""
        for door in self.world.interactables:
            if not isinstance(door, LockedDoor):
                continue
            active = door is self.lock_door
            for event in door.lock.pop_events():
                if active:
                    self.hud.lock_event(event)  # faíscas, vapor, tremidas no painel
                if event == lockpick.CLEC:
                    self.acoustics.emit(door.pos, config.LOCK_SOUND_CLEC, "clec")
                elif event == lockpick.SLIP:
                    self.acoustics.emit(door.pos, config.LOCK_SOUND_SLIP, "chave escorregou")
                elif event == lockpick.JAM:
                    self.acoustics.emit(door.pos, config.LOCK_SOUND_JAM, "molas travaram")
                    self.score.waste()
                elif event == lockpick.QUENCH:
                    self.acoustics.emit(door.pos, 100, "vapor")
                elif event == lockpick.OPEN:
                    self.acoustics.emit(door.pos, config.LOCK_SOUND_OPEN, "porta destrancada")
                    self.hud.push_message("Porta destrancada!", config.COLOR_UI_HIGHLIGHT)
                    bonus = 1.0 if door.lock.overheated_once else config.SCORE_UNLOCK_NO_OVERHEAT
                    self.score.clean_action(config.SCORE_UNLOCK * bonus, "fechadura" if bonus == 1 else "sem superaquecer")
                    if active:
                        self.lock_closing = config.LOCK_OPEN_CELEBRATION  # mostra a fechadura girando antes de sair

    # ------------------------------------------------------------------
    # Minigames de reações (MINIGAME)
    # ------------------------------------------------------------------
    def minigame_context(self) -> MinigameContext:
        return MinigameContext(self.inventory, self.player, self.acoustics, self.score, self.notebook,
                               self.chemistry, self.hud, self.audio)

    def start_minigame(self, minigame) -> None:
        self.minigame = minigame
        self.state.change(GameState.MINIGAME)

    def stop_minigame(self) -> None:
        minigame, self.minigame = self.minigame, None
        if minigame is not None:
            minigame.close()
        if self.state.is_state(GameState.MINIGAME):
            to_bench = minigame is not None and minigame.return_state == "bench"
            self.state.change(GameState.CRAFTING if to_bench else GameState.PLAYING)

    def handle_minigame_key(self, key) -> None:
        if key == config.KEY_FULLSCREEN:
            self.display.toggle_fullscreen()
        elif key in config.KEYS_LOCK_EXIT:
            self.stop_minigame()
        else:
            self.minigame.handle_key(key)

    def minigame_input(self) -> MinigameInput:
        keys = pygame.key.get_pressed()
        mouse = pygame.mouse.get_pressed()
        return MinigameInput(
            primary=keys[pygame.K_SPACE] or mouse[0],
            secondary=any(keys[k] for k in config.KEYS_INTERACT) or mouse[2],
            up=any(keys[k] for k in config.KEYS_UP),
            down=any(keys[k] for k in config.KEYS_DOWN),
            mouse=tuple(self.display.window_to_virtual(pygame.mouse.get_pos())),
        )

    def start_flame_test(self, shelf: UnlabeledShelf) -> None:
        if self.inventory.count("macarico") == 0:
            self.hud.push_message("Teste de chama: precisa de uma chama azul. Precisa de: Maçarico", config.COLOR_UI_BAD)
            return
        self.start_minigame(FlameTestGame(self.minigame_context(), shelf))

    def start_titration(self, puddle: AcidPuddle, item_id: str) -> bool:
        recipe = next((r for r in self.chemistry.recipes_for_target(puddle.kind) if item_id in r.reagents), None)
        if recipe is None or (self.inventory.count(item_id) == 0 and puddle.open_bottle.get(item_id, 0) <= 0):
            return False
        self.analysis_target = None
        self.start_minigame(TitrationGame(self.minigame_context(), puddle, item_id, recipe))
        return True

    def start_decapagem(self, recipe) -> None:
        def perform():
            outcome = self.chemistry.perform_synthesis(recipe, self.player, self.inventory, self.acoustics, self.notebook)
            self.show_outcome(outcome)
            self.score_outcome(outcome, config.SCORE_SYNTHESIS)
            self.bench_selection.clear()
            return outcome

        self.start_minigame(DecapagemGame(self.minigame_context(), recipe, perform))

    # ------------------------------------------------------------------
    # Interação, coleta e síntese
    # ------------------------------------------------------------------
    def interact(self) -> None:
        target = find_interaction_target(self.player, self.world.interactables)
        if isinstance(target, CollectionPoint):
            self.collect(target)
        elif isinstance(target, LockedDoor):
            self.start_lockpick(target)
        elif isinstance(target, UnlabeledShelf):
            self.start_flame_test(target)
        elif isinstance(target, ElectricDoor):
            self.start_minigame(BatteryGame(self.minigame_context(), target))
        elif isinstance(target, (ChemicalBarrier, ToxicCloud)):
            self.analysis_target = target
            self.state.change(GameState.ANALYZING)

    def collect(self, point: CollectionPoint) -> None:
        gained = point.collect(self.inventory)
        if not gained:
            self.hud.push_message(f"{point.name}: nada de novo para levar", config.COLOR_UI_MUTED)
            return
        items = self.chemistry.items
        listed = ", ".join(f"+{qty} {items.formula(i)}" for i, qty in gained.items())
        self.hud.push_message(f"{point.name}: {listed}", config.COLOR_UI_OK)
        self.score.add(config.SCORE_PER_REAGENT * sum(gained.values()))
        self.audio.play("pickup")

    def score_outcome(self, outcome, base_points: float) -> None:
        if outcome.success:
            self.score.clean_action(base_points)
        elif outcome.wasted:
            self.score.waste()
        if outcome.discovered:
            self.score.add(config.SCORE_DISCOVERY, "descoberta")

    def show_outcome(self, outcome) -> None:
        """Explicação do que aconteceu + a equação da reação ocorrida."""
        color = config.COLOR_UI_OK if outcome.success else config.COLOR_UI_BAD
        self.hud.push_message(outcome.message, color)
        if outcome.success:
            self.audio.play("mix_ok", 0.7)
        elif outcome.wasted:
            self.audio.play("mix_bad", 0.7)
        if outcome.equation:
            self.hud.push_message(outcome.equation, config.COLOR_UI_HIGHLIGHT)

    # --- Ficha de análise (obstáculos) --------------------------------
    def handle_analysis_key(self, key, mod: int = 0) -> None:
        index = item_index_for_key(key, bool(mod & pygame.KMOD_SHIFT))
        if key == config.KEY_FULLSCREEN:
            self.display.toggle_fullscreen()
        elif key in config.KEYS_LOCK_EXIT or key in config.KEYS_INTERACT:
            self.close_analysis()
        elif index is not None:
            items = self.hud.analysis_items(self.inventory)
            if index < len(items):
                self.apply_to_analysis_target(items[index])

    def apply_to_analysis_target(self, item_id: str) -> None:
        target = self.analysis_target
        if target is None or not getattr(target, "reactive", False):
            return
        if isinstance(target, AcidPuddle) and item_id in TITRATION_ITEMS and self.start_titration(target, item_id):
            return   # bases solúveis vão pela bureta (titulação)
        outcome = self.chemistry.apply_reagent(target, item_id, self.player, self.inventory, self.acoustics, self.notebook)
        if outcome.discovered:
            self.hud.push_message(f"Nova reação no caderno: {outcome.recipe.name}", config.COLOR_UI_HIGHLIGHT)
        self.show_outcome(outcome)
        base = config.SCORE_REACTION_COMPLETE if outcome.completed else config.SCORE_REACTION_PARTIAL
        self.score_outcome(outcome, base)
        if outcome.completed:
            self.close_analysis()

    def close_analysis(self) -> None:
        self.analysis_target = None
        if self.state.is_state(GameState.ANALYZING):
            self.state.change(GameState.PLAYING)

    # --- Bancada portátil (mistura livre) ------------------------------
    def toggle_bench_item(self, item_id: str) -> None:
        if item_id in self.bench_selection:
            self.bench_selection.remove(item_id)
        elif len(self.bench_selection) >= MIX_SLOTS:
            self.hud.push_message(f"A mistura comporta até {MIX_SLOTS} itens", config.COLOR_UI_MUTED)
        else:
            self.bench_selection.append(item_id)

    def mix_bench(self) -> None:
        recipe = self.chemistry.find_synthesis(self.bench_selection)
        if recipe is not None and recipe.minigame == "decapagem":
            check = self.chemistry.check_synthesis(recipe, self.player, self.inventory)
            if check.ok:
                self.start_decapagem(recipe)
                return
        outcome = self.chemistry.mix(self.bench_selection, self.player, self.inventory, self.acoustics, self.notebook)
        self.hud.bench_feedback(outcome)
        self.show_outcome(outcome)
        self.score_outcome(outcome, config.SCORE_SYNTHESIS)
        # Remove da seleção o que acabou no inventário.
        self.bench_selection = [i for i in self.bench_selection if self.inventory.count(i) > 0]
        if outcome.success:
            self.bench_selection.clear()

    def close_bench(self) -> None:
        self.bench_selection.clear()
        self.state.change(GameState.PLAYING)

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
        self.time += dt
        if self.state.is_state(GameState.LOCKPICK):
            lock = self.lock_door.lock
            lock.heating = self.lockpick_heating_held() and not lock.unlocked
            lock.torquing = self.lockpick_torque_held()
            if lock.unlocked:
                self.lock_closing -= dt
                if self.lock_closing <= 0:
                    self.stop_lockpick()
        if self.state.is_state(GameState.MINIGAME):
            self.minigame.update(dt, self.minigame_input())
            if self.minigame.done:
                self.stop_minigame()
        if self.state.current in FROZEN_PLAYER_STATES:
            controls = PlayerControls()  # mãos ocupadas: o jogador fica parado, o mundo segue
        else:
            controls = self.read_controls()
        vitality = self.player.life + self.player.armor
        self.player.update(dt, controls, self.world)
        for obj in self.world.interactables:
            obj.update(dt, self.player, self.acoustics)
        self.process_lock_events()
        throw_held = self.state.is_state(GameState.PLAYING) and pygame.key.get_pressed()[config.KEY_THROW]
        aim = self.camera.screen_to_world(self.display.window_to_virtual(pygame.mouse.get_pos()))
        self.bottles.update(dt, throw_held, aim, self.player, self.world, self.acoustics, self.hud, self.audio)
        self.smoke.update(dt, self.acoustics)
        self.acoustics.track_player(self.player, self.world)
        if self.zombies_enabled:
            for zombie in self.world.zombies:
                zombie.update(dt, self.player, self.world, self.acoustics)
        self.acoustics.update(dt)
        if self.player.life + self.player.armor < vitality:
            self.on_player_hurt()
        self.update_audio()
        self.hud.update(dt)
        self.score.update(dt)
        self.assets.update_effects(dt)
        self.update_sector_progress()
        self.check_victory()
        self.camera.world_bounds = self.world.bounds   # o mundo cresce à medida que se avança
        self.camera.update(dt, self.player.pos)
        self.interaction_target = find_interaction_target(self.player, self.world.interactables)
        if self.player.is_dead and not self.state.is_state(GameState.GAMEOVER):
            self.state.change(GameState.GAMEOVER)
            self.audio.set_torch(False)
            self.remember_high_score()

    def update_sector_progress(self) -> None:
        """Ao cruzar a fronteira de um setor novo: aviso discreto + pontos (sem pausar)."""
        if not hasattr(self.world, "update_progress"):
            return  # sala de testes
        reached = self.world.update_progress(self.player.pos)
        if reached is not None:
            self.hud.show_banner(self.sector_title(reached))
            self.score.add(config.SCORE_PER_SECTOR * reached, f"setor {reached:02d}")
            self.make_checkpoint(self.world.entry_position(reached))
            self.hud.push_message(f"Checkpoint salvo: início do Setor {reached:02d}", config.COLOR_UI_MUTED)

    def check_victory(self) -> None:
        reached_exit = getattr(self.world, "reached_exit", None)
        if reached_exit and reached_exit(self.player.pos) and not self.state.is_state(GameState.VICTORY):
            self.score.add(config.SCORE_VICTORY, "vitória")
            self.state.change(GameState.VICTORY)
            self.audio.set_torch(False)
            self.remember_high_score()

    def on_player_hurt(self) -> None:
        """Levar dano tira as mãos da fechadura/da ficha: o jogador precisa poder fugir."""
        self.audio.play("hurt")
        self.assets.flash_damage()
        if self.state.is_state(GameState.LOCKPICK):
            self.stop_lockpick()
        elif self.state.is_state(GameState.ANALYZING):
            self.close_analysis()
        elif self.state.is_state(GameState.MINIGAME):
            self.stop_minigame()

    def draw(self) -> None:
        canvas = self.display.canvas
        if self.state.is_state(GameState.MENU):
            self.main_menu.draw(canvas)
            if self.manual.active:
                self.manual.draw(canvas)
            return
        zombies = self.world.zombies if self.zombies_enabled else []
        self.assets.draw_floor(canvas, self.camera, self.world)
        self.assets.draw_interactables(canvas, self.camera, self.world, self.show_debug)
        self.assets.draw_vision_cones(canvas, self.camera, self.world, zombies)
        self.assets.draw_world(canvas, self.camera, self.world)
        self.assets.draw_structures(canvas, self.camera, self.world)
        if self.settings.show_sound_rings:
            self.assets.draw_sound_events(canvas, self.camera, self.acoustics.events)
        self.assets.draw_zombies(canvas, self.camera, zombies, self.show_debug)
        self.assets.draw_player(canvas, self.camera, self.player)
        self.bottles.draw(canvas, self.camera, self.assets, self.player, self.world)
        self.assets.draw_particles(canvas, self.camera)
        self.smoke.draw(canvas, self.camera, self.time)
        self.assets.draw_toxic_clouds(canvas, self.camera, self.world)
        self.assets.draw_damage_flash(canvas)

        paused = self.state.is_state(GameState.PAUSED)
        # Pausado, o jogo mostra por baixo do menu a tela de onde veio.
        shown = self.paused_from if paused else self.state.current
        crafting = shown is GameState.CRAFTING
        lockpicking = shown is GameState.LOCKPICK
        analyzing = shown is GameState.ANALYZING
        minigaming = shown is GameState.MINIGAME and self.minigame is not None
        target = None if lockpicking or analyzing or minigaming else self.interaction_target
        sector_label = "SALA DE TESTES" if self.sandbox else f"SETOR {self.current_sector:02d}/{MAX_SECTORS}"
        self.hud.draw(canvas, self.player, self.inventory, self.chemistry, self.notebook, target,
                      self.bench_selection if crafting else None, self.score, sector_label, analyzing or minigaming)
        if analyzing:
            self.hud.draw_analysis(canvas, self.analysis_target, self.chemistry, self.inventory, self.notebook)
        if lockpicking:
            self.hud.draw_lockpick(canvas, self.lock_door, self.inventory.count("H2O"), self.time)
        if minigaming:
            self.minigame.draw(canvas, self.assets)
        if not paused:
            self.hud.draw_overlay(canvas)  # +N/−N dos itens e tooltip sob o mouse
        if self.show_debug and not (crafting or lockpicking or analyzing or minigaming):
            self.assets.draw_debug(canvas, self.camera, self.world, self.player, self.debug_lines(), top=HUD.BOTTOM)
        if shown is GameState.VICTORY:
            summary = f"Pontos: {self.score.score}   |   Recorde: {self.score.best}"
            self.assets.draw_victory(canvas, summary, "N: novo jogo    Esc: menu")
        if shown is GameState.GAMEOVER:
            summary = f"Pontos: {self.score.score}   |   Setor alcançado: {getattr(self.world, 'max_reached', 1):02d}"
            hint = f"R: voltar ao checkpoint (Setor {self.checkpoint_sector:02d})    N: novo jogo"
            self.assets.draw_game_over(canvas, summary, hint)
        if paused:
            self.pause_menu.draw(canvas)
        if self.manual.active:
            self.manual.draw(canvas)

    def debug_lines(self) -> list:
        p = self.player
        floor = config.FLOOR_TYPES[self.world.floor_at(p.pos)]
        lines = [
            f"FPS {self.clock.get_fps():5.1f}   {self.display.window_info}",
            f"pos ({p.pos.x:7.1f}, {p.pos.y:7.1f})   vel {p.speed:6.1f} px/s",
            f"postura {p.posture.value}   no ar: {'sim' if p.airborne else 'nao'}",
            f"piso {floor['label']} (k={floor['k']})",
            f"vida {p.life:.1f}/{p.max_life:.0f}   armadura {p.armor:.1f}/{p.max_armor:.0f}   i-frames {p.invulnerable_timer:.2f}s",
            f"setor {self.current_sector}   semente {getattr(self.world, 'seed', '-')}   zumbis ativos {len(self.world.zombies)}",
        ]
        last = self.acoustics.last_event
        if last is not None:
            origin = f" em {config.FLOOR_TYPES[last.floor]['label']}" if last.floor else ""
            lines.append(f"ultimo som: {last.source}{origin}  R = {last.radius:.0f} px")
        lines += [
            "WASD/setas mover | Shift correr | Ctrl/C esgueirar | Espaco pular",
            "E/clique interagir | Tab/Q sintese | G garrafa de CO2 | F fumaça | F11 tela cheia",
            "teste: F4 kit minigames | F5 +armadura | F6 +vida | F7 maçarico + 2 H2O | F8 zumbis | F9 sprites",
        ]
        return lines


def parse_args(argv):
    """python main.py [--sandbox] [--seed N]"""
    sandbox = "--sandbox" in argv
    seed = None
    if "--seed" in argv:
        seed = int(argv[argv.index("--seed") + 1])
    return sandbox, seed


if __name__ == "__main__":
    sandbox_mode, world_seed = parse_args(sys.argv[1:])
    Game(sandbox=sandbox_mode, seed=world_seed, lobby=not sandbox_mode).run()
