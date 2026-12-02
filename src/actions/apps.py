"""Abertura confirmada de aplicativos, arquivos autorizados e URLs."""

from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path
from urllib.parse import urlsplit

from src.actions.terminal import TerminalService
from src.actions.types import ActionResult
from src.security.consent import Permission
from src.security.policy import AccessDenied, PolicyEngine


class AppService:
    APP_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._+-]{0,99}$")

    def __init__(self, policy: PolicyEngine | None = None) -> None:
        self.policy = policy or PolicyEngine()

    @staticmethod
    def _start(argv: list[str]) -> int:
        process = subprocess.Popen(
            argv,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            close_fds=True,
            start_new_session=True,
        )
        return process.pid

    def _prepare_xdg(self, target: str) -> list[str]:
        self.policy.require(Permission.APPS_OPEN)
        executable = shutil.which("xdg-open")
        if not executable:
            raise FileNotFoundError("O comando 'xdg-open' não foi encontrado neste Linux.")
        return [executable, target]

    def open_url(self, url: str, dry_run: bool = False) -> ActionResult:
        if not isinstance(url, str) or len(url) > 2048 or any(ord(char) < 32 for char in url):
            raise ValueError("URL inválida ou muito longa.")
        parsed = urlsplit(url)
        if parsed.scheme not in {"http", "https"} or not parsed.hostname:
            raise ValueError("Somente URLs HTTP ou HTTPS são permitidas.")
        if parsed.username or parsed.password:
            raise AccessDenied("URLs com usuário ou senha incorporados não são permitidas.")
        command = self._prepare_xdg(url)
        if dry_run:
            return ActionResult(True, f"Abriria a URL: {url}", {"url": url, "dry_run": True})
        pid = self._start(command)
        return ActionResult(True, f"URL aberta no aplicativo padrão: {url}", {"url": url, "pid": pid})

    def open_file(self, path: str, dry_run: bool = False) -> ActionResult:
        self.policy.require(Permission.APPS_OPEN)
        target = self.policy.resolve_path(path, Permission.FILES_READ, must_exist=True)
        command = self._prepare_xdg(str(target))
        if dry_run:
            return ActionResult(
                True, f"Abriria o arquivo: {target}", {"path": str(target), "dry_run": True}
            )
        pid = self._start(command)
        return ActionResult(
            True,
            f"Arquivo aberto no aplicativo padrão: {target}",
            {"path": str(target), "pid": pid},
        )

    def launch(self, application: str, dry_run: bool = False) -> ActionResult:
        self.policy.require(Permission.APPS_OPEN)
        if not isinstance(application, str) or not self.APP_NAME.fullmatch(application):
            raise ValueError("Informe apenas o nome do aplicativo, sem caminho ou argumentos.")
        executable_name = application.lower()
        if executable_name in TerminalService.BLOCKED_EXECUTABLES:
            raise AccessDenied(f"O aplicativo '{application}' está bloqueado pela política da Soia.")
        executable = shutil.which(application)
        if not executable:
            raise FileNotFoundError(f"Aplicativo não encontrado: {application}")
        if dry_run:
            return ActionResult(
                True,
                f"Iniciaria o aplicativo: {application}",
                {"application": application, "dry_run": True},
            )
        pid = self._start([executable])
        return ActionResult(
            True,
            f"Aplicativo iniciado: {application}",
            {"application": application, "pid": pid},
        )
