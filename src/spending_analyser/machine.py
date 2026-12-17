"""What is specific to this computer, so it is never backed up or synced."""

import json
import os
from dataclasses import asdict, dataclass
from pathlib import Path

from .store import default_folder


def config_path() -> Path:
    base = os.environ.get("SPENDING_CONFIG") or Path.home() / ".config" / "auto-spending-analyser"
    return Path(base) / "computer.json"


@dataclass
class Machine:
    data_folder: str = ""
    #: Folder checked for new statements; empty means off.
    watch_folder: str = ""
    set_up: bool = False

    @classmethod
    def load(cls) -> "Machine":
        path = config_path()
        machine = cls(**json.loads(path.read_text("utf-8"))) if path.exists() else cls()
        machine.data_folder = machine.data_folder or str(default_folder())
        return machine

    def save(self) -> None:
        path = config_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(asdict(self), indent=2), "utf-8")
