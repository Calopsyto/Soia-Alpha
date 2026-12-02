"""Execução confirmada de processos, sem interpretação automática de shell."""

from __future__ import annotations

import os
import shlex
import shutil
import subprocess
from pathlib import Path
from typing import Sequence

from src.actions.types import ActionResult
from src.security.consent import Permission
from src.security.policy import AccessDenied, PolicyEngine


class TerminalService:
    BLOCKED_EXECUTABLES = {
        "sudo",
        "su",
        "doas",
        "pkexec",
        "rm",
        "rmdir",
        "shred",
        "dd",
        "mkfs",
        "fdisk",
        "mount",
        "umount",
        "shutdown",
        "reboot",
        "poweroff",
        "halt",
        "systemctl",
        "useradd",
        "userdel",
        "groupadd",
        "groupdel",
        "passwd",
        "chown",
        "chmod",
        "curl",
        "wget",
        "ssh",
        "scp",
        "sftp",
        "nc",
        "netcat",
        "telnet",
        "ftp",
        "sh",
        "bash",
        "dash",
        "zsh",
        "fish",
    }
    # Leitura de arquivos e processos usa ferramentas próprias, com escopo e filtros.
    ASSISTANT_ALLOWED = {"pwd", "git", "df", "uname", "which"}
    ASSISTANT_GIT_COMMANDS = {"status", "diff", "log", "show", "branch", "rev-parse"}
    ASSISTANT_GIT_BRANCH_ARGS = {
        "-a", "-r", "-v", "-vv", "-l", "--list", "--show-current", "--merged", "--no-merged",
    }
    ASSISTANT_GIT_BLOCKED_PREFIXES = (
        "--output",
        "--ext-diff",
        "--textconv",
        "--no-index",
        "--exec",
    )

    def __init__(self, policy: PolicyEngine | None = None) -> None:
        self.policy = policy or PolicyEngine()

    @staticmethod
    def _output_text(value: str | bytes | None) -> str:
        if isinstance(value, bytes):
            return value.decode("utf-8", errors="replace")
        return value or ""

    def _validate(
        self, argv: Sequence[str], cwd: str, initiator: str
    ) -> tuple[list[str], Path]:
        if not isinstance(argv, (list, tuple)) or not argv or len(argv) > 32:
            raise ValueError("Informe um comando com entre 1 e 32 argumentos.")
        if any(not isinstance(argument, str) or not argument for argument in argv):
            raise ValueError("Todos os argumentos do comando devem ser textos não vazios.")
        if any(len(argument) > 4096 for argument in argv):
            raise ValueError("Um dos argumentos excede o limite de 4096 caracteres.")
        if any(any(ord(character) < 32 for character in argument) for argument in argv):
            raise ValueError("Caracteres de controle não são permitidos no comando.")

        arguments = list(argv)
        executable = Path(arguments[0]).name.lower()
        if executable in self.BLOCKED_EXECUTABLES or executable.startswith("mkfs."):
            raise AccessDenied(f"O executável '{executable}' está bloqueado pela política da Soia.")
        if shutil.which(arguments[0]) is None:
            raise FileNotFoundError(f"Executável não encontrado: {arguments[0]}")

        if initiator == "assistant":
            if executable not in self.ASSISTANT_ALLOWED:
                raise AccessDenied(
                    f"A IA pode propor apenas comandos da lista restrita; '{executable}' não é permitido."
                )
            if executable == "git":
                if len(arguments) < 2 or arguments[1].startswith("-"):
                    raise AccessDenied("Opções globais do Git não são permitidas para a IA.")
                subcommand = arguments[1]
                if subcommand not in self.ASSISTANT_GIT_COMMANDS:
                    raise AccessDenied(
                        "A IA só pode solicitar subcomandos Git de leitura, sem push ou alterações."
                    )
                git_arguments = arguments[2:]
                if any(
                    argument.startswith(self.ASSISTANT_GIT_BLOCKED_PREFIXES)
                    for argument in git_arguments
                ):
                    raise AccessDenied("Esse argumento Git pode gravar arquivos ou executar programas externos.")
                if subcommand == "branch" and any(
                    argument not in self.ASSISTANT_GIT_BRANCH_ARGS
                    and not argument.startswith("--merged=")
                    and not argument.startswith("--no-merged=")
                    and not argument.startswith("--sort=")
                    for argument in git_arguments
                ):
                    raise AccessDenied("A IA só pode listar branches, sem criar, renomear ou apagar.")
        elif initiator != "user":
            raise ValueError("Origem da solicitação de comando inválida.")

        directory = self.policy.resolve_path(
            cwd, Permission.PROCESS_EXECUTE, must_exist=True
        )
        if not directory.is_dir():
            raise NotADirectoryError(f"O diretório de execução não é uma pasta: {directory}")
        return arguments, directory

    def preview(self, argv: Sequence[str], cwd: str = ".", initiator: str = "user") -> str:
        arguments, directory = self._validate(argv, cwd, initiator)
        origin = "proposto pela IA" if initiator == "assistant" else "solicitado pelo usuário"
        return (
            f"Comando {origin}: {shlex.join(arguments)}\n"
            f"Diretório: {directory}\n"
            "Execução sem shell, sem sudo e com tempo limite."
        )

    def run(
        self,
        argv: Sequence[str],
        cwd: str = ".",
        timeout: float = 30,
        max_output: int = 65_536,
        dry_run: bool = False,
        initiator: str = "user",
    ) -> ActionResult:
        arguments, directory = self._validate(argv, cwd, initiator)
        timeout = max(0.1, min(float(timeout), 300.0))
        max_output = max(100, min(int(max_output), 65_536))
        command_text = shlex.join(arguments)
        if dry_run:
            return ActionResult(
                True,
                f"Comando validado, mas não executado: {command_text}",
                {"argv": arguments, "cwd": str(directory), "dry_run": True},
            )

        environment = os.environ.copy()
        environment["PYTHONUNBUFFERED"] = "1"
        try:
            completed = subprocess.run(
                arguments,
                cwd=directory,
                shell=False,
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                errors="replace",
                timeout=timeout,
                env=environment,
                check=False,
            )
        except subprocess.TimeoutExpired as error:
            return ActionResult(
                False,
                f"Comando interrompido após {timeout:g}s: {command_text}",
                {
                    "argv": arguments,
                    "cwd": str(directory),
                    "timeout": True,
                    "stdout": self._output_text(error.stdout)[-max_output:],
                    "stderr": self._output_text(error.stderr)[-max_output:],
                },
            )

        stdout = completed.stdout[-max_output:]
        stderr = completed.stderr[-max_output:]
        success = completed.returncode == 0
        return ActionResult(
            success,
            (
                f"Comando concluído com código {completed.returncode}: {command_text}"
                if success
                else f"Comando falhou com código {completed.returncode}: {command_text}"
            ),
            {
                "argv": arguments,
                "cwd": str(directory),
                "returncode": completed.returncode,
                "stdout": stdout,
                "stderr": stderr,
                "stdout_truncated": len(completed.stdout) > max_output,
                "stderr_truncated": len(completed.stderr) > max_output,
            },
        )
