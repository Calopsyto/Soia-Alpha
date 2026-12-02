"""Apresentação consistente de prévias e resultados das ações."""

from __future__ import annotations

import json
from typing import Any

from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from src.actions.registry import ActionRegistry
from src.actions.types import ActionResult
from src.ui.prompts import ask_confirmation


console = Console()


def confirm_action(preview: str) -> bool:
    console.print(Panel(preview, title="Prévia da ação", border_style="yellow"))
    return ask_confirmation("Confirmar esta ação?", default=False)


def _print_entries(entries: list[dict[str, Any]]) -> None:
    table = Table(show_lines=False)
    table.add_column("Nome", style="cyan")
    table.add_column("Tipo")
    table.add_column("Tamanho", justify="right")
    for entry in entries:
        size = "—" if entry.get("size") is None else str(entry["size"])
        table.add_row(str(entry.get("name", "—")), str(entry.get("type", "—")), size)
    console.print(table)


def _print_snapshot(data: dict[str, Any]) -> None:
    table = Table(title="Sistema")
    table.add_column("Recurso", style="cyan")
    table.add_column("Valor")
    memory = data.get("memory", {})
    cpu = data.get("cpu", {})
    table.add_row("Sistema", f"{data.get('os', '—')} {data.get('release', '')}")
    table.add_row("Hostname", str(data.get("hostname", "—")))
    table.add_row("CPU", f"{cpu.get('percent', '—')}% · {cpu.get('logical_cores', '—')} núcleos lógicos")
    table.add_row(
        "Memória",
        f"{memory.get('percent', '—')}% · {memory.get('available', '—')} bytes disponíveis",
    )
    table.add_row("Discos", str(len(data.get("disks", []))))
    console.print(table)


def _print_processes(processes: list[dict[str, Any]]) -> None:
    table = Table(title="Processos por memória")
    table.add_column("PID", justify="right")
    table.add_column("Nome", style="cyan")
    table.add_column("CPU", justify="right")
    table.add_column("Memória", justify="right")
    for process in processes:
        table.add_row(
            str(process["pid"]),
            str(process["name"]),
            f"{process['cpu_percent']:.1f}%",
            f"{process['memory_percent']:.2f}%",
        )
    console.print(table)


def render_result(
    result: ActionResult, action: str = "", *, json_output: bool = False
) -> None:
    if json_output:
        console.print_json(json.dumps(result.as_dict(), ensure_ascii=False, default=str))
        return

    style = "green" if result.success else "red"
    console.print(result.message, style=style, markup=False)
    data = result.data
    if action == "files.list" and data.get("entries") is not None:
        _print_entries(data["entries"])
    elif action == "files.search" and data.get("matches") is not None:
        for match in data["matches"]:
            console.print(match["path"], markup=False)
        if data.get("truncated"):
            console.print("[yellow]Busca limitada; refine o termo ou aumente os limites.[/]")
    elif action == "files.search_content" and data.get("matches") is not None:
        for match in data["matches"]:
            console.print(
                f"{match['path']}:{match['line_number']}: {match['line']}",
                markup=False,
            )
        if data.get("truncated"):
            console.print("[yellow]Busca limitada; refine o termo ou aumente os limites.[/]")
    elif action == "files.read" and "content" in data:
        console.print(Panel(data["content"], title=data.get("path", "Arquivo"), border_style="dim"))
        if data.get("truncated"):
            console.print("[yellow]Conteúdo truncado pelo limite de leitura.[/]")
    elif action == "system.snapshot":
        _print_snapshot(data)
    elif action == "system.processes":
        _print_processes(data.get("processes", []))
    elif action == "terminal.run":
        if data.get("stdout"):
            console.print(Panel(data["stdout"], title="Saída", border_style="dim"))
        if data.get("stderr"):
            console.print(Panel(data["stderr"], title="Erros", border_style="red"))
    elif action == "files.organize" and data.get("moves"):
        for move in data["moves"]:
            console.print(f"{move['source']} → {move['destination']}")


def execute_and_render(
    registry: ActionRegistry,
    action: str,
    arguments: dict[str, Any] | None = None,
    *,
    dry_run: bool = False,
    json_output: bool = False,
) -> ActionResult:
    from src.ui.consent import ensure_local_consent

    ensure_local_consent(registry.policy)
    result = registry.execute(
        action,
        arguments,
        initiator="user",
        dry_run=dry_run,
        confirmer=confirm_action,
    )
    render_result(result, action, json_output=json_output)
    return result
