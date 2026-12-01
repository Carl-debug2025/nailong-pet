import json
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Optional

if getattr(sys, "frozen", False):
    APP_DIR = Path(sys.executable).resolve().parent
    RESOURCE_DIR = Path(getattr(sys, "_MEIPASS", APP_DIR))
else:
    APP_DIR = Path(__file__).resolve().parent
    RESOURCE_DIR = APP_DIR

CONFIG_PATH = APP_DIR / "config.json"
ASSETS_DIR = RESOURCE_DIR / "assets"


@dataclass
class PetConfig:
    hotkey: str = "Ctrl+Alt+C"
    volume: int = 80
    muted: bool = False
    scale: float = 0.85
    speed: float = 1.0
    pitch: int = 0  # semitones: -12 .. +12
    idle_opacity: int = 100  # percent: 20 .. 100
    hide_when_idle: bool = False
    loop_laugh: bool = False
    auto_start: bool = False
    click_through: bool = False
    lock_position: bool = False
    flip_horizontal: bool = False
    snap_to_edge: bool = True
    interrupt_sfx: bool = True
    random_voice: bool = False
    pos_x: Optional[int] = None
    pos_y: Optional[int] = None

    @classmethod
    def load(cls) -> "PetConfig":
        if not CONFIG_PATH.exists():
            return cls()
        try:
            data = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
            if not isinstance(data, dict):
                return cls()
            cfg = cls()
            if isinstance(data.get("hotkey"), str) and data["hotkey"].strip():
                cfg.hotkey = data["hotkey"].strip()
            if isinstance(data.get("volume"), (int, float)):
                cfg.volume = max(0, min(100, int(data["volume"])))
            if isinstance(data.get("muted"), bool):
                cfg.muted = data["muted"]
            if isinstance(data.get("scale"), (int, float)):
                cfg.scale = max(0.25, min(3.0, round(float(data["scale"]), 2)))
            if isinstance(data.get("speed"), (int, float)):
                cfg.speed = max(0.5, min(2.0, round(float(data["speed"]), 2)))
            if isinstance(data.get("pitch"), (int, float)):
                cfg.pitch = max(-12, min(12, int(round(data["pitch"]))))
            if isinstance(data.get("idle_opacity"), (int, float)):
                cfg.idle_opacity = max(20, min(100, int(data["idle_opacity"])))
            for bool_field in (
                "hide_when_idle",
                "loop_laugh",
                "auto_start",
                "click_through",
                "lock_position",
                "flip_horizontal",
                "snap_to_edge",
                "interrupt_sfx",
                "random_voice",
            ):
                if isinstance(data.get(bool_field), bool):
                    setattr(cfg, bool_field, data[bool_field])
            if isinstance(data.get("pos_x"), int) and isinstance(data.get("pos_y"), int):
                cfg.pos_x = data["pos_x"]
                cfg.pos_y = data["pos_y"]
            return cfg
        except Exception:
            return cls()

    def save(self) -> None:
        CONFIG_PATH.write_text(
            json.dumps(asdict(self), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
