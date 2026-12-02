from rich.console import Console
from rich.panel import Panel

from src.utils.project_builder import (
    frontend_base,
    frontend_nextjs,
    frontend_react,
    frontend_typescript,
)

console = Console()


def help_flags_cli():
    flags = """
    --path [bold]Diretório de destino[/bold]
    --type [bold]Tipo de projeto[/bold]
    --tech [bold]Tecnologia do projeto[/bold]
    --reset [bold]Restaurar configurações (JSON)[/bold]
    """
    console.print(
        Panel(
            flags,
            style="dim white",
            title="Flags Commands",
            title_align="left",
            border_style="bold green",
        )
    )


def create_cli(type: str, tech: str, path: str):
    match type:
        case "frontend":
            match tech:
                case "default":
                    frontend_base(path)
                case "react":
                    frontend_react(path)
                case "nextjs":
                    frontend_nextjs(path)
                case "typescript":
                    frontend_typescript(path)
                case _:
                    raise ValueError(f"Tecnologia frontend desconhecida: {tech}")
        case "backend" | "fullstack":
            raise ValueError("Essa estrutura de projeto ainda está em desenvolvimento.")
        case _:
            raise ValueError(f"Tipo de projeto desconhecido: {type}")
