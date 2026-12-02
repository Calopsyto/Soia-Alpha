"""Apresentação rápida da inicialização, sem leituras ou atrasos artificiais."""

from pathlib import Path

from rich.console import Console
from rich.panel import Panel


console = Console()


def load_project(directory: str | Path) -> None:
    """Informa a instalação ativa sem enumerar arquivos do usuário."""
    console.print(
        Panel.fit(
            f"[bold green]SOIA PRONTA[/]\n"
            f"[dim]Instalação: {Path(directory).resolve()}[/]\n"
            "Ações locais seguem as permissões configuradas.",
            border_style="bright_blue",
        ),
        justify="center",
    )
