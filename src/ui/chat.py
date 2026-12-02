"""Interface interativa e pontual da conversa com a Soia."""

from __future__ import annotations

from rich.console import Console

from src.core.soia_IA import SoiaAssistant
from src.ui.action_view import confirm_action, render_result


console = Console()


def _ask(assistant: SoiaAssistant, message: str, dry_run: bool) -> None:
    reply = assistant.ask(message, confirmer=confirm_action, dry_run=dry_run)
    if reply.text:
        console.print(f"Soia: {reply.text}", markup=False)
    if reply.action_result:
        action = ""
        # O resultado já passou pelo registro; a renderização nunca executa outra ação.
        if reply.action_result.data.get("argv"):
            action = "terminal.run"
        elif "entries" in reply.action_result.data:
            action = "files.list"
        elif "matches" in reply.action_result.data:
            action = "files.search"
        elif "content" in reply.action_result.data:
            action = "files.read"
        render_result(reply.action_result, action)


def run_chat(
    assistant: SoiaAssistant, initial_message: str | None = None, dry_run: bool = False
) -> None:
    if initial_message:
        _ask(assistant, initial_message, dry_run)
        return

    console.print(
        "[bold green]Chat da Soia[/] · /sair para encerrar · /limpar para apagar o histórico da sessão"
    )
    if dry_run:
        console.print("[yellow]Modo de simulação ativo: ações com efeitos não serão executadas.[/]")
    while True:
        try:
            message = input("Você> ").strip()
        except (EOFError, KeyboardInterrupt):
            console.print()
            break
        if not message:
            continue
        if message.lower() in {"/sair", "/exit", "/quit"}:
            break
        if message.lower() == "/limpar":
            assistant.clear_history()
            console.print("Histórico da sessão apagado.")
            continue
        _ask(assistant, message, dry_run)
