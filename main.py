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

Uso:  python main.py              mapa infinito (semente aleatória)
      python main.py --seed 42    mapa infinito reproduzível
      python main.py --sandbox    sala de testes das Etapas 1-5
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
    ChemicalBarrier, CollectionPoint, LockedDoor, ToxicCloud, find_interaction_target,
)
from src.entities.player import Player, PlayerControls
from src.systems import lockpick
from src.systems.acoustics import AcousticsSystem
from src.systems.chemistry import ChemistryEngine, Inventory, Notebook
from src.systems.scoring import ScoreSystem
from src.ui.hud import ACTION_APPLY_ITEM, ACTION_PREPARE_RECIPE, ACTION_TOGGLE_ITEM, HUD, item_index_for_key
from src.ui.pause_menu import PauseMenu
from src.world.camera import Camera
from src.world.chunk_gen import SectorWorld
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
    def __init__(self, sandbox: bool = False, seed: int = None, save_dir=None):
        """sandbox=True usa a sala de testes fixa; save_dir troca a pasta de saves (testes)."""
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
        self.hud = HUD(self.assets)
        self.pause_menu = PauseMenu(self.assets, self.settings)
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
        return f"SETOR {index:02d} — {self.world.sector_name(index)}"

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
            elif event.type == pygame.KEYDOWN:
                self.handle_key(event.key, getattr(event, "mod", 0))  # eventos sintéticos podem não ter "mod"
            elif event.type == pygame.MOUSEMOTION and self.state.is_state(GameState.PAUSED):
                self.pause_menu.handle_motion(self.display.window_to_virtual(event.pos))
            elif event.type == pygame.MOUSEBUTTONDOWN:
                if self.state.is_state(GameState.PAUSED):
                    if event.button == 1:
                        self.run_menu_action(self.pause_menu.handle_click(self.display.window_to_virtual(event.pos)))
                elif self.state.is_state(GameState.LOCKPICK):
                    if event.button == 3:  # clique direito: torque (o esquerdo aquece, lido por quadro)
                        self.lock_door.lock.apply_torque()
                elif event.button == 1:
                    self.handle_click(self.display.window_to_virtual(event.pos))

    def handle_key(self, key, mod: int = 0) -> None:
        crafting = self.state.is_state(GameState.CRAFTING)
        if self.state.is_state(GameState.PAUSED):
            self.run_menu_action(self.pause_menu.handle_key(key))
        elif self.state.is_state(GameState.LOCKPICK):
            self.handle_lockpick_key(key)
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
        elif key == config.KEY_JUMP:
            self.jump_pressed = True
        elif key in config.KEYS_INTERACT:
            self.interact()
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
        elif key == config.KEY_DEBUG_SPRITES:
            self.assets.set_use_sprites(not self.assets.use_sprites)
            self.hud.push_message(f"Modo visual: {'sprites' if self.assets.use_sprites else 'primitivas'} (teste)",
                                  config.COLOR_UI_MUTED)
        elif key == config.KEY_DEBUG_ZOMBIES:
            self.zombies_enabled = not self.zombies_enabled
            self.hud.push_message(f"Zumbis {'ligados' if self.zombies_enabled else 'desligados'} (teste)",
                                  config.COLOR_UI_MUTED)

    # ------------------------------------------------------------------
    # Menu de pausa, configurações e save/load (Etapa 7)
    # ------------------------------------------------------------------
    def open_pause(self) -> None:
        self.paused_from = self.state.current
        self.pause_menu.open(can_save=not self.state.is_state(GameState.GAMEOVER), can_load=self.saves.has_save())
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
    def current_biome(self) -> str:
        sectors = getattr(self.world, "sectors", None)
        if not sectors:
            return ""
        return sectors[self.world.current].biome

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
        self.audio.set_torch(lock is not None and lock.heating and not lock.jammed)
        self.audio.set_ambient("ambient_hum" if self.current_biome() == "industrial" else "ambient_wind")

    # ------------------------------------------------------------------
    # Fechadura térmica (LOCKPICK)
    # ------------------------------------------------------------------
    def start_lockpick(self, door: LockedDoor) -> None:
        if self.inventory.count("macarico") == 0:
            self.hud.push_message("Fechadura de latão emperrada pela oxidação. Precisa de: Maçarico", config.COLOR_UI_BAD)
            return
        self.lock_door = door
        door.lock.sensitivity = self.settings.torch_sensitivity
        self.state.change(GameState.LOCKPICK)

    def stop_lockpick(self) -> None:
        if self.lock_door is not None:
            self.lock_door.lock.heating = False
        self.lock_door = None
        if self.state.is_state(GameState.LOCKPICK):
            self.state.change(GameState.PLAYING)

    def handle_lockpick_key(self, key) -> None:
        lock = self.lock_door.lock
        if key == config.KEY_FULLSCREEN:
            self.display.toggle_fullscreen()
        elif key in config.KEYS_LOCK_EXIT:
            self.stop_lockpick()
        elif key in config.KEYS_LOCK_TORQUE:
            lock.apply_torque()
        elif key == config.KEY_LOCK_WATER:
            if self.inventory.count("H2O") == 0:
                self.hud.push_message("Sem água (H₂O) no inventário — aguarde esfriar", config.COLOR_UI_BAD)
            else:
                self.inventory.remove("H2O", 1)
                lock.quench()

    def lockpick_heating_held(self) -> bool:
        keys = pygame.key.get_pressed()
        return keys[config.KEY_LOCK_HEAT] or pygame.mouse.get_pressed()[0]

    def process_lock_events(self) -> None:
        """Converte eventos das fechaduras em sons (acústica) e mensagens."""
        for door in self.world.interactables:
            if not isinstance(door, LockedDoor):
                continue
            active = door is self.lock_door
            for event in door.lock.pop_events():
                if event == lockpick.CLEC:
                    self.acoustics.emit(door.pos, config.LOCK_SOUND_CLEC, "clec")
                elif event == lockpick.SLIP:
                    self.acoustics.emit(door.pos, config.LOCK_SOUND_SLIP, "chave escorregou")
                    self.hud.push_message("A chave escorregou — fora da zona ideal (180–240 °C)", config.COLOR_UI_BAD)
                elif event == lockpick.JAM:
                    self.acoustics.emit(door.pos, config.LOCK_SOUND_JAM, "molas travaram")
                    self.hud.push_message("Superaquecida! As molas destemperaram e a tranca travou.", config.COLOR_UI_BAD)
                    self.score.waste()
                elif event == lockpick.QUENCH:
                    self.acoustics.emit(door.pos, 100, "vapor")
                    self.hud.push_message(f"Ssss... a água resfria o latão (−{config.LOCK_WATER_COOLING:.0f} °C)", config.COLOR_UI_TEXT)
                elif event == lockpick.UNJAM and active:
                    self.hud.push_message("Fechadura resfriada — pode tentar de novo.", config.COLOR_UI_OK)
                elif event == lockpick.OPEN:
                    self.acoustics.emit(door.pos, config.LOCK_SOUND_OPEN, "porta destrancada")
                    self.hud.push_message("Porta destrancada!", config.COLOR_UI_HIGHLIGHT)
                    bonus = 1.0 if door.lock.overheated_once else config.SCORE_UNLOCK_NO_OVERHEAT
                    self.score.clean_action(config.SCORE_UNLOCK * bonus, "fechadura" if bonus == 1 else "sem superaquecer")
                    if active:
                        self.stop_lockpick()

    # ------------------------------------------------------------------
    # Interação, coleta e síntese
    # ------------------------------------------------------------------
    def interact(self) -> None:
        target = find_interaction_target(self.player, self.world.interactables)
        if isinstance(target, CollectionPoint):
            self.collect(target)
        elif isinstance(target, LockedDoor):
            self.start_lockpick(target)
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
        else:
            self.bench_selection.append(item_id)

    def mix_bench(self) -> None:
        outcome = self.chemistry.mix(self.bench_selection, self.player, self.inventory, self.acoustics, self.notebook)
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
            self.lock_door.lock.heating = self.lockpick_heating_held()
        if self.state.current in FROZEN_PLAYER_STATES:
            controls = PlayerControls()  # mãos ocupadas: o jogador fica parado, o mundo segue
        else:
            controls = self.read_controls()
        vitality = self.player.life + self.player.armor
        self.player.update(dt, controls, self.world)
        for obj in self.world.interactables:
            obj.update(dt, self.player, self.acoustics)
        self.process_lock_events()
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

    def on_player_hurt(self) -> None:
        """Levar dano tira as mãos da fechadura/da ficha: o jogador precisa poder fugir."""
        self.audio.play("hurt")
        self.assets.flash_damage()
        if self.state.is_state(GameState.LOCKPICK):
            self.stop_lockpick()
        elif self.state.is_state(GameState.ANALYZING):
            self.close_analysis()

    def draw(self) -> None:
        canvas = self.display.canvas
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
        self.assets.draw_particles(canvas, self.camera)
        self.assets.draw_toxic_clouds(canvas, self.camera, self.world)
        self.assets.draw_damage_flash(canvas)

        paused = self.state.is_state(GameState.PAUSED)
        # Pausado, o jogo mostra por baixo do menu a tela de onde veio.
        shown = self.paused_from if paused else self.state.current
        crafting = shown is GameState.CRAFTING
        lockpicking = shown is GameState.LOCKPICK
        analyzing = shown is GameState.ANALYZING
        target = None if lockpicking or analyzing else self.interaction_target
        sector_label = "SALA DE TESTES" if self.sandbox else f"SETOR {self.current_sector:02d}"
        self.hud.draw(canvas, self.player, self.inventory, self.chemistry, self.notebook, target,
                      self.bench_selection if crafting else None, self.score, sector_label)
        if analyzing:
            self.hud.draw_analysis(canvas, self.analysis_target, self.chemistry, self.inventory, self.notebook)
        if lockpicking:
            self.hud.draw_lockpick(canvas, self.lock_door, self.inventory.count("H2O"), self.time)
        if self.show_debug and not (crafting or lockpicking or analyzing):
            self.assets.draw_debug(canvas, self.camera, self.world, self.player, self.debug_lines(), top=HUD.BOTTOM)
        if shown is GameState.GAMEOVER:
            summary = f"Pontos: {self.score.score}   |   Setor alcançado: {getattr(self.world, 'max_reached', 1):02d}"
            hint = f"R: voltar ao checkpoint (Setor {self.checkpoint_sector:02d})    N: novo jogo"
            self.assets.draw_game_over(canvas, summary, hint)
        if paused:
            self.pause_menu.draw(canvas)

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
            "E/clique interagir | Tab/Q sintese | F11 tela cheia",
            "teste: F5 +armadura | F6 +vida | F7 maçarico + 2 H2O | F8 zumbis | F9 sprites",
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
    Game(sandbox=sandbox_mode, seed=world_seed).run()
