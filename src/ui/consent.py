"""Telas de consentimento e gerenciamento de privacidade."""

from __future__ import annotations

import sys
from pathlib import Path

from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from src.security.audit import AuditLogger
from src.security.consent import PERMISSION_LABELS, Permission
from src.security.policy import PolicyEngine
from src.ui.prompts import ask_confirmation


console = Console()


def show_permissions(policy: PolicyEngine) -> None:
    state = policy.store.load()
    table = Table(title="Permissões da Soia", show_lines=True)
    table.add_column("Recurso", style="cyan")
    table.add_column("Identificador", style="dim")
    table.add_column("Situação")
    for permission in Permission.ALL:
        allowed = state["permissions"][permission]
        table.add_row(
            PERMISSION_LABELS[permission],
            permission,
            "[green]Permitido[/]" if allowed else "[red]Negado[/]",
        )
    console.print(table)
    console.print(f"Configuração inicial concluída: {'sim' if state['onboarding_completed'] else 'não'}")
    if state["allowed_roots"]:
        console.print("Pastas autorizadas:")
        for root in state["allowed_roots"]:
            console.print(f"  • {root}")
    else:
        console.print("Pastas autorizadas: nenhuma")


def ensure_local_consent(policy: PolicyEngine) -> bool:
    """Configura o consentimento antes de uma ação, nunca ao exibir ajuda."""
    if policy.onboarding_completed:
        return True
    return run_onboarding(policy)


def run_onboarding(policy: PolicyEngine, *, force: bool = False) -> bool:
    state = policy.store.load()
    if state["onboarding_completed"] and not force:
        return True
    if not sys.stdin.isatty():
        console.print(
            "[yellow]O consentimento ainda não foi configurado. "
            "Execute 'soia permissions --setup' em um terminal interativo.[/]"
        )
        return False

    console.print(
        Panel(
            "A Soia pode acessar recursos deste computador somente com sua autorização.\n"
            "Cada categoria é independente e negada por padrão. Alterações de arquivos, "
            "comandos e abertura de aplicativos também exigirão confirmação.\n"
            "Você pode revogar tudo depois com 'soia permissions --revoke'.",
            title="Privacidade e acesso ao PC",
            border_style="bright_blue",
        )
    )
    accepted = ask_confirmation(
        "Deseja configurar agora o acesso da Soia a este PC?", default=False
    )
    if not accepted:
        policy.store.complete([], [])
        AuditLogger().record("consent.update", "declined")
        console.print(
            "[yellow]Acesso local negado. O chat continua disponível, mas nenhuma ação no PC será permitida.[/]"
        )
        return False

    selected = []
    for permission in Permission.ALL:
        if ask_confirmation(f"Permitir: {PERMISSION_LABELS[permission]}?", default=False):
            selected.append(permission)

    roots = []
    if {Permission.FILES_READ, Permission.FILES_WRITE, Permission.PROCESS_EXECUTE}.intersection(selected):
        current = Path.cwd().resolve()
        if ask_confirmation(f"Autorizar a pasta atual '{current}'?", default=True):
            try:
                roots.append(str(policy.validate_root(current)))
            except (OSError, PermissionError) as error:
                console.print(f"[red]Pasta atual não autorizada: {error}[/]")
        if not roots:
            console.print(
                "[yellow]Nenhuma pasta autorizada. Use 'soia permissions --allow-root <pasta>' depois.[/]"
            )

    policy.store.complete(selected, roots)
    AuditLogger().record(
        "consent.update",
        "success",
        details={"permissions": selected, "root_count": len(roots)},
    )
    console.print("[green]Preferências de acesso salvas.[/]")
    show_permissions(policy)
    return True
