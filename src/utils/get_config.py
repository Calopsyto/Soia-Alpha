"""Acesso tipado e consistente à configuração do projeto."""

from __future__ import annotations

import json
import os
from typing import Any

from src.utils.config_handler import CONFIG_FILE


def _read_config() -> dict[str, Any]:
    with CONFIG_FILE.open("r", encoding="utf-8") as file:
        return json.load(file)


def get_config(section: str, key: str) -> Any:
    """Obtém uma opção da configuração do projeto."""
    data = _read_config()
    try:
        return data[section][key]
    except KeyError as error:
        raise KeyError(f"Opção de configuração ausente: {section}.{key}") from error


def set_config(section: str, key: str, value: Any) -> None:
    """Atualiza uma opção existente de forma atômica."""
    data = _read_config()
    if section not in data or key not in data[section]:
        raise KeyError(f"Opção de configuração ausente: {section}.{key}")

    data[section][key] = value
    temporary = CONFIG_FILE.with_suffix(f"{CONFIG_FILE.suffix}.tmp")
    with temporary.open("w", encoding="utf-8") as file:
        json.dump(data, file, ensure_ascii=False, indent=4)
        file.write("\n")
    os.replace(temporary, CONFIG_FILE)
