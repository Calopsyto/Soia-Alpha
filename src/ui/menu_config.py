"""Visualização e restauração explícita da configuração do projeto."""

from __future__ import annotations

import json
from pathlib import Path

from InquirerPy import prompt
from rich.console import Console
from rich.syntax import Syntax


console = Console()
questions = [
    {
        "type": "list",
        "message": "Selecione uma opção:",
        "choices": ["Visualizar configuração", "Voltar"],
    }
]


def json_config() -> None:
    path_config_json = Path(__file__).resolve().parents[2] / "config.json"
    console.print(f"Arquivo: {path_config_json}")
    content = path_config_json.read_text(encoding="utf-8")
    console.print(Syntax(content, "json", word_wrap=True))


def json_config_reset() -> None:
    path_config_json = Path(__file__).resolve().parents[2] / "config.json"
    path_default_config_json = Path(__file__).resolve().parents[2] / "default_config.json"
    with path_default_config_json.open("r", encoding="utf-8") as origin:
        data = json.load(origin)
    temporary = path_config_json.with_suffix(".tmp")
    with temporary.open("w", encoding="utf-8") as destination:
        json.dump(data, destination, ensure_ascii=False, indent=4)
        destination.write("\n")
    temporary.replace(path_config_json)
    console.print("Configurações padrão restauradas.", style="green")


def menu_config_func() -> None:
    option = prompt(questions)
    if option[0] == "Visualizar configuração":
        json_config()
