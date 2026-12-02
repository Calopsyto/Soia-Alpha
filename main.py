from __future__ import annotations

import json
import os
import shutil
import sys
from pathlib import Path
from typing import List, Optional

import typer

from src.actions.registry import ActionRegistry
from src.actions.types import ActionResult
from src.security.audit import AuditLogger
from src.security.consent import Permission
from src.security.policy import AccessDenied, PolicyEngine
from src.ui.action_view import confirm_action, execute_and_render, render_result
from src.ui.prompts import ask_confirmation
from src.utils.config_handler import ensure_config
from src.utils.get_config import get_config


app = typer.Typer(
    help="Soia: assistente pessoal local com acesso ao PC controlado pelo usuário.",
    context_settings={"help_option_names": ["--help", "--ajuda", "-h"]},
)
files_app = typer.Typer(help="Operações de arquivos em pastas autorizadas.")
app.add_typer(files_app, name="files")


def run_process(arguments: list[str], cwd: Optional[Path] = None) -> ActionResult:
    """Mantém comandos antigos sob a mesma política do terminal controlado."""
    from src.ui.consent import ensure_local_consent

    policy = PolicyEngine()
    ensure_local_consent(policy)
    result = ActionRegistry(policy).execute(
        "terminal.run",
        {"argv": arguments, "cwd": str(cwd or Path.cwd())},
        initiator="user",
        confirmer=confirm_action,
    )
    render_result(result, "terminal.run")
    if not result.success:
        raise typer.Exit(code=1)
    return result


def validate_name(value: str, label: str) -> str:
    if not value or value.startswith("-") or any(ord(char) < 32 for char in value):
        print(f"{label} inválido(a).")
        raise typer.Exit(code=2)
    return value


def require_live_system_access() -> None:
    from src.ui.consent import ensure_local_consent

    policy = PolicyEngine()
    ensure_local_consent(policy)
    try:
        policy.require(Permission.SYSTEM_READ)
    except AccessDenied as error:
        print(error)
        raise typer.Exit(code=1) from error
    AuditLogger().record("system.live", "allowed", permission=Permission.SYSTEM_READ)


@app.command()
def config(reset: bool = typer.Option(False, "--reset", "-r", help="Restaurar configurações padrão")):
    """Abrir ou restaurar as configurações do projeto."""
    from src.ui.menu_config import json_config, json_config_reset

    if reset:
        if ask_confirmation("Restaurar as configurações padrão?", default=False):
            json_config_reset()
    else:
        json_config()


@app.command()
def env(
    create: bool = typer.Option(False, "--create", "-c", help="Criar um ambiente virtual"),
    install: bool = typer.Option(False, "--install", "-i", help="Instalar requirements.txt"),
):
    """Criar um ambiente virtual ou instalar dependências do diretório atual."""
    if not create and not install:
        print("Use --create para criar um ambiente ou --install para instalar requirements.txt.")
        return

    name_env = get_config("commands", "env_name")
    if Path(name_env).name != name_env or name_env in {"", ".", ".."}:
        print("Nome de ambiente inválido em commands.env_name.")
        raise typer.Exit(code=2)
    env_path = Path.cwd() / (name_env if name_env.startswith(".") else f".{name_env}")

    if create:
        run_process([sys.executable, "-m", "venv", str(env_path)])
        if os.name == "nt":
            print(f"Ative com: {env_path / 'Scripts' / 'activate.bat'}")
        else:
            print(f"Ative com: source {env_path / 'bin' / 'activate'}")

    if install:
        requirements = Path.cwd() / "requirements.txt"
        if not requirements.is_file():
            print("requirements.txt não encontrado no diretório atual.")
            raise typer.Exit(code=1)
        python = env_path / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
        executable = str(python if python.exists() else Path(sys.executable))
        run_process([executable, "-m", "pip", "install", "-r", str(requirements)])
        print("Dependências instaladas com sucesso.")


@app.command()
def git(
    init: bool = typer.Option(False, "--init", "-i", help="Inicializar repositório"),
    add: Optional[str] = typer.Option(None, "--add", "-a", help="Adicionar caminho ou remoto"),
    commit: Optional[str] = typer.Option(None, "--commit", "-c", help="Criar commit"),
    push: bool = typer.Option(False, "--push", "-p", help="Enviar branch para origin"),
    status: bool = typer.Option(False, "--status", "-s", help="Mostrar arquivos modificados"),
    branch: Optional[str] = typer.Option(None, "--branch", "-b", help="Criar ou selecionar branch"),
    clone: Optional[str] = typer.Option(None, "--clone", "-cr", help="Clonar repositório"),
    remote: bool = typer.Option(False, "--remote", "-r", help="Gerenciar remoto"),
    version: bool = typer.Option(False, "--version", "-v", help="Listar remotos"),
):
    """Executar operações Git com confirmação e sem shell."""
    abs_path = Path.cwd().resolve()

    if remote:
        if version:
            run_process(["git", "remote", "-v"], abs_path)
        if add:
            validate_name(add, "URL do remoto")
            run_process(["git", "remote", "add", "origin", add], abs_path)
        return

    if init:
        print(f"Diretório acessado: {abs_path}")
        run_process(["git", "init"], abs_path)
    if add:
        path_file = Path(add).expanduser()
        if not path_file.is_absolute():
            path_file = abs_path / path_file
        resolved = path_file.resolve(strict=False)
        try:
            pathspec = str(resolved.relative_to(abs_path))
        except ValueError:
            print("O caminho para 'git add' deve estar dentro do diretório atual.")
            raise typer.Exit(code=2)
        run_process(["git", "add", "--", pathspec], abs_path)
    if commit:
        validate_name(commit, "Mensagem de commit")
        run_process(["git", "commit", "-m", commit], abs_path)
    if branch:
        validate_name(branch, "Nome do branch")
        run_process(["git", "branch", "--", branch], abs_path)
    if push:
        remote_branch = branch or get_config("git", "default_branch")
        validate_name(remote_branch, "Nome do branch")
        run_process(["git", "push", "origin", remote_branch], abs_path)
    if status:
        run_process(["git", "status"], abs_path)
    if clone:
        validate_name(clone, "URL do repositório")
        run_process(["git", "clone", "--", clone], abs_path)


@app.command()
def path():
    """Mostrar o diretório atual e a raiz da instalação da Soia."""
    from src.utils.directory import load_directory

    print(f"Diretório atual: {Path.cwd().resolve()}")
    print(f"Projeto SOIA:   {load_directory().resolve()}")


@app.command("infosystem")
def infosystem():
    """Exibir o painel ao vivo de informações do sistema."""
    from src.utils.infosystem_cmd import run_infosystem_live

    require_live_system_access()
    run_infosystem_live()


@app.command("system-info")
def system_info_screen():
    """Alias de infosystem."""
    infosystem()


@app.command("system")
def system_command(
    processes: bool = typer.Option(False, "--processes", "-p", help="Listar processos"),
    limit: int = typer.Option(10, "--limit", min=1, max=30),
    json_output: bool = typer.Option(False, "--json", help="Retornar JSON"),
):
    """Consultar métricas do sistema ou processos uma única vez."""
    action = "system.processes" if processes else "system.snapshot"
    arguments = {"limit": limit} if processes else {}
    result = execute_and_render(ActionRegistry(), action, arguments, json_output=json_output)
    if not result.success:
        raise typer.Exit(code=1)


@app.command()
def chat(
    message: Optional[str] = typer.Argument(None, help="Mensagem pontual; omita para conversa interativa"),
    model: Optional[str] = typer.Option(None, "--model", "-m", help="Modelo local do Ollama"),
    dry_run: bool = typer.Option(False, "--dry-run", help="Simular ações com efeitos"),
):
    """Conversar com a IA local usando ferramentas autorizadas."""
    from src.core.soia_IA import OllamaProvider, SoiaAssistant
    from src.ui.chat import run_chat
    from src.ui.consent import ensure_local_consent

    policy = PolicyEngine()
    ensure_local_consent(policy)
    try:
        provider = OllamaProvider(model)
    except ValueError as error:
        print(error)
        raise typer.Exit(code=1) from error
    assistant = SoiaAssistant(ActionRegistry(policy), provider)
    run_chat(assistant, message, dry_run)


@app.command()
def prompt(r: Optional[str] = typer.Option(None, "-r", help="Mensagem para a IA")):
    """Alias de compatibilidade para o chat."""
    chat(message=r, model=None, dry_run=False)


@app.command()
def create(
    type: str = typer.Option("default", "--type"),
    tech: str = typer.Option("default", "--tech"),
    path: str = typer.Option(".", "--path"),
):
    """Criar uma estrutura de projeto em uma pasta autorizada."""
    from src.ui.consent import ensure_local_consent
    from src.utils.cli_commands import create_cli

    policy = PolicyEngine()
    ensure_local_consent(policy)
    try:
        destination = policy.resolve_path(path, Permission.FILES_WRITE)
    except (AccessDenied, OSError) as error:
        print(error)
        raise typer.Exit(code=1) from error
    if not confirm_action(f"Criar estrutura {type}/{tech} em {destination}?"):
        print("Criação cancelada.")
        return
    try:
        create_cli(type, tech, str(destination))
    except (OSError, ValueError) as error:
        print(f"Não foi possível criar o projeto: {error}")
        raise typer.Exit(code=1) from error
    AuditLogger().record(
        "project.create", "success", permission=Permission.FILES_WRITE,
        details={"path": str(destination), "type": type, "tech": tech},
    )


@app.command()
def install(
    ollama: bool = typer.Option(False, "--ollama", "-o", help="Baixar modelo local do Ollama"),
    webui: bool = typer.Option(False, "--webui", "-w", help="Iniciar Open WebUI no Docker"),
):
    """Instalar recursos opcionais somente após confirmação."""
    if not ollama and not webui:
        print("Escolha --ollama para baixar o modelo local ou --webui para iniciar o Open WebUI.")
        return

    from src.ui.consent import ensure_local_consent

    ensure_local_consent(PolicyEngine())
    if ollama:
        if not shutil.which("ollama"):
            print("Ollama não encontrado. Instale manualmente seguindo https://ollama.com/download")
            print("Nenhum script remoto foi executado.")
            raise typer.Exit(code=1)
        run_process(["ollama", "pull", "llama3.1:8b"])
    if webui:
        if not shutil.which("docker"):
            print("Docker não encontrado. Instale e configure o Docker antes de continuar.")
            raise typer.Exit(code=1)
        print("Aviso: o Open WebUI usará a rede do host e um volume Docker persistente.")
        command = [
            "docker", "run", "-d", "--network=host",
            "-v", "open-webui:/app/backend/data",
            "-e", "OLLAMA_BASE_URL=http://127.0.0.1:11434",
            "--name", "open-webui", "--restart", "always",
            "ghcr.io/open-webui/open-webui:main",
        ]
        run_process(command)


@app.command("permissions")
def permissions_command(
    setup: bool = typer.Option(False, "--setup", help="Configurar consentimento e permissões"),
    revoke: bool = typer.Option(False, "--revoke", help="Revogar todos os acessos"),
    allow_root: Optional[List[str]] = typer.Option(None, "--allow-root", help="Autorizar pasta"),
    remove_root: Optional[List[str]] = typer.Option(None, "--remove-root", help="Remover pasta autorizada"),
):
    """Exibir, configurar ou revogar permissões locais."""
    from src.ui.consent import run_onboarding, show_permissions

    policy = PolicyEngine()
    if revoke:
        if ask_confirmation("Revogar todas as permissões e pastas autorizadas?", default=False):
            policy.store.revoke_all()
            AuditLogger().record("consent.revoke", "success")
            print("Todas as permissões foram revogadas.")
        else:
            print("Revogação cancelada.")
    elif setup:
        run_onboarding(policy, force=True)

    failed = False
    for root in allow_root or []:
        try:
            resolved = policy.add_root(root)
            AuditLogger().record("consent.root.add", "success", details={"path": str(resolved)})
            print(f"Pasta autorizada: {resolved}")
        except (AccessDenied, OSError) as error:
            print(f"Não foi possível autorizar '{root}': {error}")
            failed = True
    for root in remove_root or []:
        resolved = Path(root).expanduser().resolve(strict=False)
        policy.store.remove_root(resolved)
        AuditLogger().record("consent.root.remove", "success", details={"path": str(resolved)})
        print(f"Pasta removida: {resolved}")

    show_permissions(policy)
    if failed:
        raise typer.Exit(code=1)


@app.command("history")
def history_command(
    limit: int = typer.Option(20, "--limit", min=1, max=100),
    json_output: bool = typer.Option(False, "--json"),
):
    """Mostrar decisões e ações recentes, sem conteúdos sensíveis."""
    from rich.console import Console
    from rich.table import Table

    events = AuditLogger().recent(limit)
    if json_output:
        print(json.dumps(events, ensure_ascii=False, indent=2))
        return
    table = Table(title="Histórico da Soia")
    table.add_column("Data (UTC)", style="dim")
    table.add_column("Ação", style="cyan")
    table.add_column("Resultado")
    for event in events:
        table.add_row(event.get("timestamp", "—"), event.get("action", "—"), event.get("outcome", "—"))
    Console().print(table)


@files_app.command("list")
def files_list(
    path: str = typer.Argument("."),
    limit: int = typer.Option(100, "--limit", min=1, max=500),
    json_output: bool = typer.Option(False, "--json"),
):
    """Listar o conteúdo de uma pasta."""
    result = execute_and_render(ActionRegistry(), "files.list", {"path": path, "limit": limit}, json_output=json_output)
    if not result.success:
        raise typer.Exit(code=1)


@files_app.command("search")
def files_search(
    query: str = typer.Argument(...),
    path: str = typer.Option(".", "--path"),
    max_results: int = typer.Option(50, "--max-results", min=1, max=200),
    max_scan: int = typer.Option(10_000, "--max-scan", min=1, max=50_000),
    json_output: bool = typer.Option(False, "--json"),
):
    """Pesquisar arquivos por nome."""
    result = execute_and_render(
        ActionRegistry(), "files.search",
        {"query": query, "path": path, "max_results": max_results, "max_scan": max_scan},
        json_output=json_output,
    )
    if not result.success:
        raise typer.Exit(code=1)


@files_app.command("search-content")
def files_search_content(
    query: str = typer.Argument(...),
    path: str = typer.Option(".", "--path"),
    max_results: int = typer.Option(50, "--max-results", min=1, max=200),
    max_file_size: int = typer.Option(262_144, "--max-file-size", min=1, max=1_000_000),
    max_scan: int = typer.Option(5_000, "--max-scan", min=1, max=50_000),
    json_output: bool = typer.Option(False, "--json"),
):
    """Pesquisar texto e mostrar apenas as linhas correspondentes."""
    result = execute_and_render(
        ActionRegistry(), "files.search_content",
        {
            "query": query, "path": path, "max_results": max_results,
            "max_file_size": max_file_size, "max_scan": max_scan,
        },
        json_output=json_output,
    )
    if not result.success:
        raise typer.Exit(code=1)


@files_app.command("read")
def files_read(
    path: str = typer.Argument(...),
    max_bytes: int = typer.Option(65_536, "--max-bytes", min=1, max=1_000_000),
    json_output: bool = typer.Option(False, "--json"),
):
    """Ler um arquivo de texto autorizado."""
    result = execute_and_render(ActionRegistry(), "files.read", {"path": path, "max_bytes": max_bytes}, json_output=json_output)
    if not result.success:
        raise typer.Exit(code=1)


@files_app.command("write")
def files_write(
    path: str = typer.Argument(...),
    content: str = typer.Option(..., "--content", "-c"),
    overwrite: bool = typer.Option(False, "--overwrite"),
    dry_run: bool = typer.Option(False, "--dry-run"),
):
    """Criar ou substituir um arquivo de texto."""
    result = execute_and_render(
        ActionRegistry(), "files.write",
        {"path": path, "content": content, "overwrite": overwrite}, dry_run=dry_run,
    )
    if not result.success:
        raise typer.Exit(code=1)


@files_app.command("mkdir")
def files_mkdir(path: str = typer.Argument(...), dry_run: bool = typer.Option(False, "--dry-run")):
    """Criar uma pasta."""
    result = execute_and_render(ActionRegistry(), "files.mkdir", {"path": path}, dry_run=dry_run)
    if not result.success:
        raise typer.Exit(code=1)


@files_app.command("move")
def files_move(
    source: str = typer.Argument(...),
    destination: str = typer.Argument(...),
    dry_run: bool = typer.Option(False, "--dry-run"),
):
    """Mover um arquivo ou pasta sem substituir o destino."""
    result = execute_and_render(
        ActionRegistry(), "files.move", {"source": source, "destination": destination}, dry_run=dry_run
    )
    if not result.success:
        raise typer.Exit(code=1)


@files_app.command("organize")
def files_organize(path: str = typer.Argument("."), dry_run: bool = typer.Option(False, "--dry-run")):
    """Organizar arquivos por categoria, com suporte a simulação."""
    result = execute_and_render(ActionRegistry(), "files.organize", {"path": path}, dry_run=dry_run)
    if not result.success:
        raise typer.Exit(code=1)


@files_app.command("undo")
def files_undo(dry_run: bool = typer.Option(False, "--dry-run")):
    """Desfazer a última operação compatível."""
    result = execute_and_render(ActionRegistry(), "files.undo", {}, dry_run=dry_run)
    if not result.success:
        raise typer.Exit(code=1)


@app.command("run")
def run_command(
    arguments: Optional[List[str]] = typer.Argument(None, help="Comando e argumentos; use após --"),
    cwd: str = typer.Option(".", "--cwd"),
    timeout: float = typer.Option(30, "--timeout", min=0.1, max=300),
    dry_run: bool = typer.Option(False, "--dry-run"),
    json_output: bool = typer.Option(False, "--json"),
):
    """Executar um comando confirmado, sem shell."""
    if not arguments:
        print("Informe um comando, por exemplo: soia run -- git status")
        raise typer.Exit(code=2)
    result = execute_and_render(
        ActionRegistry(), "terminal.run",
        {"argv": arguments, "cwd": cwd, "timeout": timeout},
        dry_run=dry_run, json_output=json_output,
    )
    if not result.success:
        raise typer.Exit(code=1)


@app.command("open")
def open_resource(resource: str = typer.Argument(...), dry_run: bool = typer.Option(False, "--dry-run")):
    """Abrir uma URL ou arquivo autorizado no aplicativo padrão."""
    action = "apps.open_url" if resource.startswith(("http://", "https://")) else "apps.open_file"
    arguments = {"url": resource} if action == "apps.open_url" else {"path": resource}
    result = execute_and_render(ActionRegistry(), action, arguments, dry_run=dry_run)
    if not result.success:
        raise typer.Exit(code=1)


@app.command("launch")
def launch_application(application: str = typer.Argument(...), dry_run: bool = typer.Option(False, "--dry-run")):
    """Iniciar um aplicativo pelo nome, sem argumentos."""
    result = execute_and_render(ActionRegistry(), "apps.launch", {"application": application}, dry_run=dry_run)
    if not result.success:
        raise typer.Exit(code=1)


@app.callback(invoke_without_command=True)
def main(ctx: typer.Context):
    ensure_config()
    if ctx.invoked_subcommand is not None:
        return

    from rich.console import Console

    from src.core.constants import SOIA_LOGO
    from src.core.loader import load_project
    from src.ui.consent import run_onboarding
    from src.ui.display import center_txt
    from src.ui.menu import menu
    from src.ui.menu_area import menu_area
    from src.utils.directory import load_directory

    policy = PolicyEngine()
    if not policy.onboarding_completed:
        run_onboarding(policy)
    Console().clear()
    center_txt(SOIA_LOGO)
    load_project(load_directory())
    print(f"Executando de: {sys.executable}")
    print("----------------------------------")
    if menu():
        while menu_area():
            pass
    print("Sessão encerrada.")


if __name__ == "__main__":
    app()
