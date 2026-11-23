"""Leitura e gravação em JSON: progresso (save) e configurações (GDD §7 e §8).

Arquivos (pasta saves/, fora do Git):
    saves/save_slot1.json   semente do mundo, setor, posição, vida, armadura,
                            inventário, pontuação, caderno e o estado dos
                            objetos já mexidos (itens coletados, portões abertos...)
    saves/settings.json     volumes, tela cheia, sensibilidade do maçarico,
                            anel de som e o recorde (high score)

As gravações são atômicas: escreve num arquivo temporário e só então troca,
para um save nunca ficar corrompido se o jogo fechar no meio.
"""
import json
import os
from dataclasses import asdict, dataclass, fields

import config

SAVE_VERSION = 1


@dataclass
class Settings:
    master_volume: float = 0.8
    sfx_volume: float = 0.8
    ambient_volume: float = 0.5
    fullscreen: bool = False
    torch_sensitivity: float = config.TORCH_SENSITIVITY
    show_sound_rings: bool = True
    high_score: int = 0

    @classmethod
    def from_dict(cls, data: dict) -> "Settings":
        known = {f.name for f in fields(cls)}
        settings = cls(**{k: v for k, v in data.items() if k in known})
        settings.clamp()
        return settings

    def clamp(self) -> None:
        for name in ("master_volume", "sfx_volume", "ambient_volume"):
            setattr(self, name, round(max(0.0, min(1.0, float(getattr(self, name)))), 2))
        low, high = config.TORCH_SENSITIVITY_RANGE
        self.torch_sensitivity = round(max(low, min(high, float(self.torch_sensitivity))), 2)
        self.high_score = max(0, int(self.high_score))


def _write_json(path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    with open(tmp, "w", encoding="utf-8") as file:
        json.dump(data, file, ensure_ascii=False, indent=2)
    os.replace(tmp, path)


def _read_json(path):
    try:
        with open(path, encoding="utf-8") as file:
            return json.load(file)
    except (OSError, json.JSONDecodeError):
        return None


class SaveManager:
    def __init__(self, save_dir=config.SAVE_DIR):
        self.save_dir = save_dir
        self.slot_path = save_dir / "save_slot1.json"
        self.settings_path = save_dir / "settings.json"

    # --- configurações --------------------------------------------------
    def load_settings(self) -> Settings:
        data = _read_json(self.settings_path)
        return Settings.from_dict(data) if isinstance(data, dict) else Settings()

    def save_settings(self, settings: Settings) -> None:
        settings.clamp()
        _write_json(self.settings_path, asdict(settings))

    # --- progresso ------------------------------------------------------
    def has_save(self) -> bool:
        return self.slot_path.exists()

    def save_game(self, data: dict) -> None:
        _write_json(self.slot_path, {"version": SAVE_VERSION, **data})

    def load_game(self):
        """Dicionário do save, ou None se não existir / estiver inválido."""
        data = _read_json(self.slot_path)
        if not isinstance(data, dict) or data.get("version") != SAVE_VERSION:
            return None
        return data
