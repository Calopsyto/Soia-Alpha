"""Menu interativo da área autenticada."""

from __future__ import annotations

import os
import shlex
from time import sleep

from InquirerPy import prompt
from rich.console import Console
from rich.table import Table

from src.actions.registry import ActionRegistry
from src.core.soia_IA import SoiaAssistant
from src.security.audit import AuditLogger
from src.security.consent import Permission
from src.security.policy import AccessDenied, PolicyEngine
from src.ui.action_view import confirm_action, execute_and_render
from src.ui.chat import run_chat
from src.ui.consent import run_onboarding, show_permissions
from src.ui.display import animation_creating
from src.ui.menu_config import menu_config_func
from src.ui.prompts import ask_confirmation
from src.ui.terminal import clear_lines
from src.utils.project_builder import (
    frontend_base,
    frontend_nextjs,
    frontend_react,
    frontend_typescript,
)


console = Console()


def system_info() -> None:
    execute_and_render(ActionRegistry(), "system.snapshot", {})


def project_builer_menu() -> None:
    questions = [
        {
            "type": "list",
            "message": "Selecione sua estrutura de projeto",
            "choices": ["Front-End", "Back-End", "Full-Stack"],
        }
    ]
    questions_frontend = [
        {
            "type": "list",
            "message": "Selecione a tecnologia",
            "choices": ["Base", "React", "TypeScript", "NextJs"],
        }
    ]
    option = prompt(questions)
    if option[0] != "Front-End":
        console.print("Essa estrutura ainda está em desenvolvimento.")
        return
    technology = prompt(questions_frontend)[0]
    path = input("Diretório [.]: ").strip() or os.getcwd()
    try:
        destination = PolicyEngine().resolve_path(path, Permission.FILES_WRITE)
    except (AccessDenied, OSError) as error:
        console.print(str(error), style="red")
        return
    if not confirm_action(f"Criar estrutura Front-End/{technology} em {destination}?"):
        return

    builders = {
        "Base": frontend_base,
        "React": frontend_react,
        "TypeScript": frontend_typescript,
        "NextJs": frontend_nextjs,
    }
    try:
        builders[technology](str(destination))
    except OSError as error:
        console.print(f"Não foi possível criar o projeto: {error}", style="red")
        return
    AuditLogger().record(
        "project.create",
        "success",
        permission=Permission.FILES_WRITE,
        details={"path": str(destination), "type": "frontend", "tech": technology.lower()},
    )
    animation_creating()
    clear_lines(5)


def files_menu() -> None:
    registry = ActionRegistry()
    while True:
        option = prompt(
            [
                {
                    "type": "list",
                    "message": "Arquivos e pastas",
                    "choices": [
                        "Listar",
                        "Pesquisar",
                        "Pesquisar conteúdo",
                        "Ler arquivo",
                        "Criar arquivo",
                        "Criar pasta",
                        "Mover",
                        "Organizar",
                        "Desfazer última operação",
                        "Voltar",
                    ],
                }
            ]
        )[0]
        if option == "Voltar":
            return
        if option == "Listar":
            path = input("Pasta [.]: ").strip() or "."
            execute_and_render(registry, "files.list", {"path": path})
        elif option == "Pesquisar":
            query = input("Nome ou padrão: ").strip()
            path = input("Pasta [.]: ").strip() or "."
            execute_and_render(registry, "files.search", {"query": query, "path": path})
        elif option == "Pesquisar conteúdo":
            query = input("Texto: ").strip()
            path = input("Pasta [.]: ").strip() or "."
            execute_and_render(registry, "files.search_content", {"query": query, "path": path})
        elif option == "Ler arquivo":
            execute_and_render(registry, "files.read", {"path": input("Arquivo: ").strip()})
        elif option == "Criar arquivo":
            path = input("Arquivo: ").strip()
            content = input("Conteúdo em uma linha: ")
            execute_and_render(registry, "files.write", {"path": path, "content": content})
        elif option == "Criar pasta":
            execute_and_render(registry, "files.mkdir", {"path": input("Pasta: ").strip()})
        elif option == "Mover":
            execute_and_render(
                registry,
                "files.move",
                {
                    "source": input("Origem: ").strip(),
                    "destination": input("Destino: ").strip(),
                },
            )
        elif option == "Organizar":
            path = input("Pasta [.]: ").strip() or "."
            execute_and_render(registry, "files.organize", {"path": path})
        elif option == "Desfazer última operação":
            execute_and_render(registry, "files.undo", {})


def terminal_menu() -> None:
    command = input("Comando (sem operadores de shell): ").strip()
    try:
        arguments = shlex.split(command)
    except ValueError as error:
        console.print(f"Comando inválido: {error}", style="red")
        return
    if not arguments:
        return
    execute_and_render(
        ActionRegistry(),
        "terminal.run",
        {"argv": arguments, "cwd": os.getcwd()},
    )


def history_menu() -> None:
    events = AuditLogger().recent(30)
    table = Table(title="Histórico recente")
    table.add_column("Data (UTC)", style="dim")
    table.add_column("Ação", style="cyan")
    table.add_column("Resultado")
    for event in events:
        table.add_row(
            event.get("timestamp", "—"),
            event.get("action", "—"),
            event.get("outcome", "—"),
        )
    console.print(table)


def permissions_menu() -> None:
    policy = PolicyEngine()
    show_permissions(policy)
    option = prompt(
        [
            {
                "type": "list",
                "message": "Privacidade",
                "choices": ["Reconfigurar permissões", "Revogar tudo", "Voltar"],
            }
        ]
    )[0]
    if option == "Reconfigurar permissões":
        run_onboarding(policy, force=True)
    elif option == "Revogar tudo" and ask_confirmation(
        "Revogar todas as permissões e pastas autorizadas?", default=False
    ):
        policy.store.revoke_all()
        AuditLogger().record("consent.revoke", "success")
        console.print("Todas as permissões foram revogadas.", style="green")


def menu_area() -> bool:
    """Exibe uma opção da área logada e retorna se o menu deve continuar."""
    option = prompt(
        [
            {
                "type": "list",
                "message": "Área do Usuário - Selecione uma opção:",
                "choices": [
                    "Assistente IA",
                    "Arquivos e pastas",
                    "Terminal controlado",
                    "Machine Perfil",
                    "Project Builder",
                    "Permissões e privacidade",
                    "Histórico",
                    "Configurações",
                    "Sair",
                ],
            }
        ]
    )[0]

    if option == "Assistente IA":
        try:
            assistant = SoiaAssistant()
        except ValueError as error:
            console.print(str(error), style="red")
            return True
        run_chat(assistant)
    elif option == "Arquivos e pastas":
        files_menu()
    elif option == "Terminal controlado":
        terminal_menu()
    elif option == "Machine Perfil":
        system_info()
    elif option == "Project Builder":
        project_builer_menu()
    elif option == "Permissões e privacidade":
        permissions_menu()
    elif option == "Histórico":
        history_menu()
    elif option == "Configurações":
        clear_lines(1)
        menu_config_func()
    elif option == "Sair":
        for count in range(4):
            print("\rSaindo" + "." * count, end="", flush=True)
            sleep(0.15)
        clear_lines(1)
        return False
    return True
