"""Criação e manutenção dos arquivos de configuração da Soia."""

from __future__ import annotations

import json
import os
import platform
from pathlib import Path
from typing import Any


PROJECT_ROOT = Path(__file__).resolve().parents[2]
CONFIG_FILE = PROJECT_ROOT / "config.json"
DEFAULT_CONFIG_FILE = PROJECT_ROOT / "default_config.json"

IGNORE_DIRS = [
    ".git",
    "__pycache__",
    "node_modules",
    ".venv",
    "$RECYCLE.BIN",
    "System Volume Information",
    ".DS_Store",
    "Trash",
]


def build_default_config() -> dict[str, Any]:
    """Retorna uma configuração nova, sem executar programas ou instaladores."""
    return {
        "settings": {
            "system": platform.system(),
            "language": "pt-br",
            "ignore_dirs": list(IGNORE_DIRS),
        },
        "commands": {
            "env_name": "venv",
            "initial_directory": ".",
        },
        "git": {
            "default_branch": "main",
            "auto_add_all": False,
        },
    }


def _read_json(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as file:
        data = json.load(file)
    if not isinstance(data, dict):
        raise ValueError(f"A configuração em {path} deve conter um objeto JSON.")
    return data


def _write_json(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(f"{path.suffix}.tmp")
    with temporary.open("w", encoding="utf-8") as file:
        json.dump(data, file, ensure_ascii=False, indent=4)
        file.write("\n")
    os.replace(temporary, path)


def _merge_missing(defaults: dict[str, Any], current: dict[str, Any]) -> dict[str, Any]:
    """Preserva escolhas do usuário e adiciona apenas opções ausentes."""
    merged = dict(defaults)
    for key, value in current.items():
        if (
            key in defaults
            and isinstance(defaults[key], dict)
            and isinstance(value, dict)
        ):
            merged[key] = _merge_missing(defaults[key], value)
        else:
            merged[key] = value
    return merged


def ensure_config() -> None:
    """Garante arquivos válidos sem alterar preferências já existentes."""
    if DEFAULT_CONFIG_FILE.exists():
        defaults = _read_json(DEFAULT_CONFIG_FILE)
    else:
        defaults = build_default_config()
        _write_json(DEFAULT_CONFIG_FILE, defaults)

    if not CONFIG_FILE.exists():
        _write_json(CONFIG_FILE, defaults)
        return

    current = _read_json(CONFIG_FILE)
    merged = _merge_missing(defaults, current)
    if merged != current:
        _write_json(CONFIG_FILE, merged)
