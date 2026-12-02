import sys
import typer
import subprocess
import shutil
import os


from pathlib import Path
from typing import Optional
from dotenv import load_dotenv


from src.utils.get_config import get_config
from src.utils.config_handler import ensure_config
from src.core.constants import SOIA_LOGO
from src.core.loader import load_project
from src.utils.directory import load_directory
from src.ui.display import center_txt
from src.ui.menu import menu
from src.ui.menu_area import menu_area
from src.ui.menu_config import json_config, json_config_reset
from src.utils.cli_commands import create_cli, help_flags_cli
from src.utils.infosystem_cmd import run_infosystem_live
from src.core.soia_IA import soia_prompt


app = typer.Typer()
load_dotenv()


def run_process(arguments: list[str], cwd: Optional[Path] = None) -> subprocess.CompletedProcess:
    """Executa um processo sem shell e interrompe o comando CLI em caso de falha."""
    try:
        result = subprocess.run(
            arguments,
            cwd=str(cwd or Path.cwd()),
            shell=False,
            check=False,
        )
    except OSError as error:
        print(f"Erro ao executar {arguments[0]}: {error}")
        raise typer.Exit(code=1) from error
    if result.returncode != 0:
        raise typer.Exit(code=result.returncode)
    return result


def validate_name(value: str, label: str) -> str:
    if not value or value.startswith("-") or any(ord(char) < 32 for char in value):
        print(f"{label} inválido(a).")
        raise typer.Exit(code=2)
    return value


@app.command()
def config(reset: bool = typer.Option(False, "--reset", "-r", help="Reset your configs")):
    
    '''
        Open the user settings (JSON) 
    '''
    
    if reset:
        json_config_reset()
    else:
        json_config()

@app.command()
def env(
    create: Optional[bool] = typer.Option(False, "--create", "-c", help="Create a virtual eviroment"),
    install: Optional[bool] = typer.Option(False, "--install", "-i", help="Install all project dependeces")
):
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
    init: bool = typer.Option(None, "--init", "-i", help= "Initialize de git repository"),
    add: Optional[str] = typer.Option(None, "--add", "-a", help= "Add files on commit or a remote repository"),
    commit: Optional[str] = typer.Option(None, "--commit", "-c", help= "Commit"),
    push: bool = typer.Option(None, "--push", "-p", help="Push files to repository"),
    status: bool = typer.Option(None, "--status", "-s", help= "Show the files modified"),
    branch: Optional[str] = typer.Option(None, "--branch", "-b", help= "Select your branch for commit"),
    clone: Optional[str] = typer.Option(None, "--clone", "-cr", help="Clone a GitHub repository"),
    remote: Optional[bool] = typer.Option(None, "--remote", "-r", help="Remote github repository"),
    version: Optional[bool] = typer.Option(None, "--version", "-v", help="Get a version")
):
    '''
        Git commands (init, add, commit, push, branch)
    '''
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
        if typer.confirm(f"Enviar o branch '{remote_branch}' para origin?", default=False):
            run_process(["git", "push", "origin", remote_branch], abs_path)
    if status:
        run_process(["git", "status"], abs_path)
    if clone:
        validate_name(clone, "URL do repositório")
        if typer.confirm(f"Clonar '{clone}' no diretório atual?", default=False):
            run_process(["git", "clone", "--", clone], abs_path)
    

@app.command()
def path():
    '''
        Mostra o diretório de trabalho atual (cwd) e a pasta raiz do SOIA.
    '''
    cwd = Path.cwd().resolve()
    root = load_directory().resolve()
    print(f"Diretório atual: {cwd}")
    print(f"Projeto SOIA:   {root}")


@app.command("infosystem")
def infosystem():
    '''
        Painel animado com todas as informações do sistema (atualiza a cada 0,5 s; Enter para sair).
    '''
    run_infosystem_live()


@app.command("system-info")
def system_info_screen():
    '''
        Alias de infosystem: mesmo painel ao vivo com métricas do sistema.
    '''
    run_infosystem_live()


@app.command()
def prompt(
    r: str = typer.Option("default", "-r")
):
    '''
        The IA prompt
    '''

    soia_prompt(r)

@app.command()
def create(
    type: str = typer.Option("default", "--type"),
    tech: str = typer.Option("default", "--tech"),
    path: str = typer.Option(os.getcwd(), "--path")
):
    
    """
        Create a structure project
    """
    
    create_cli(type, tech, path)

@app.command()
def install(
    ollama: Optional[bool] = typer.Option(False, "--ollama", "-o", help="Install the Ollama Local AI"),
    webui: Optional[bool] = typer.Option(False, "--webuai", "-w", help="Install the WebUAI")
):
    
    """
        Install the AI dependeces
    """

    if not ollama and not webui:
        print("Escolha --ollama para baixar o modelo local ou --webui para iniciar o Open WebUI.")
        return

    if ollama:
        if not shutil.which("ollama"):
            print("Ollama não encontrado. Instale manualmente seguindo https://ollama.com/download")
            print("Nenhum script remoto foi executado.")
            raise typer.Exit(code=1)
        if typer.confirm("Baixar o modelo llama3.1:8b pelo Ollama?", default=False):
            run_process(["ollama", "pull", "llama3.1:8b"])
    if webui:
        if not shutil.which("docker"):
            print("Docker não encontrado. Instale e configure o Docker antes de continuar.")
            raise typer.Exit(code=1)
        command = [
            "docker", "run", "-d", "--network=host",
            "-v", "open-webui:/app/backend/data",
            "-e", "OLLAMA_BASE_URL=http://127.0.0.1:11434",
            "--name", "open-webui", "--restart", "always",
            "ghcr.io/open-webui/open-webui:main",
        ]
        if typer.confirm("Baixar e iniciar o contêiner Open WebUI com acesso à rede do host?", default=False):
            run_process(command)

            

@app.callback(invoke_without_command=True)
def main(
    ctx: typer.Context,
):
    ensure_config()

    if ctx.invoked_subcommand is not None:
        return
    os.system('cls' if os.name == 'nt' else 'clear')
    
    
    center_txt(SOIA_LOGO)
    load_project(load_directory())

    print(f"Executando de: {sys.executable}")
    print("----------------------------------")
    while True:
        if menu():
            while True:
                if not menu_area():
                    break

    input("\nPressione ENTER para encerrar...")
    

if __name__ == "__main__":
    app()