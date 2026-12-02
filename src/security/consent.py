"""Persistência do consentimento e das permissões concedidas pelo usuário."""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

from src.security.paths import config_home, ensure_private_directory


class Permission:
    SYSTEM_READ = "system.read"
    FILES_READ = "files.read"
    FILES_WRITE = "files.write"
    PROCESS_EXECUTE = "process.execute"
    APPS_OPEN = "apps.open"

    ALL = (SYSTEM_READ, FILES_READ, FILES_WRITE, PROCESS_EXECUTE, APPS_OPEN)


PERMISSION_LABELS = {
    Permission.SYSTEM_READ: "Consultar informações do sistema",
    Permission.FILES_READ: "Listar, pesquisar e ler arquivos",
    Permission.FILES_WRITE: "Criar, editar, mover e organizar arquivos",
    Permission.PROCESS_EXECUTE: "Executar comandos no terminal",
    Permission.APPS_OPEN: "Abrir aplicativos, arquivos e links",
}


def default_consent() -> dict[str, Any]:
    return {
        "version": 1,
        "onboarding_completed": False,
        "permissions": {permission: False for permission in Permission.ALL},
        "allowed_roots": [],
        "updated_at": None,
    }


class ConsentStore:
    """Armazena escolhas de acesso fora do diretório do código-fonte."""

    def __init__(self, path: Path | None = None) -> None:
        self.path = path or config_home() / "permissions.json"

    def load(self) -> dict[str, Any]:
        if not self.path.exists():
            return default_consent()

        try:
            with self.path.open("r", encoding="utf-8") as file:
                stored = json.load(file)
            if not isinstance(stored, dict):
                raise ValueError("Consentimento inválido")
        except (OSError, ValueError, json.JSONDecodeError):
            # Um arquivo ilegível nunca deve resultar em permissão implicitamente ampla.
            return default_consent()

        state = default_consent()
        state["onboarding_completed"] = stored.get("onboarding_completed") is True
        state["updated_at"] = stored.get("updated_at")
        permissions = stored.get("permissions", {})
        if isinstance(permissions, dict):
            for permission in Permission.ALL:
                state["permissions"][permission] = permissions.get(permission) is True

        roots = stored.get("allowed_roots", [])
        if isinstance(roots, list):
            state["allowed_roots"] = [
                str(Path(item).expanduser())
                for item in roots
                if isinstance(item, str) and item.strip()
            ]
        return state

    def save(self, state: dict[str, Any]) -> None:
        ensure_private_directory(self.path.parent)
        state["updated_at"] = datetime.now(timezone.utc).isoformat()
        temporary = self.path.with_suffix(".tmp")
        with temporary.open("w", encoding="utf-8") as file:
            json.dump(state, file, ensure_ascii=False, indent=2)
            file.write("\n")
        try:
            temporary.chmod(0o600)
        except OSError:
            pass
        os.replace(temporary, self.path)

    def complete(self, permissions: Iterable[str], roots: Iterable[str]) -> dict[str, Any]:
        selected = set(permissions)
        unknown = selected.difference(Permission.ALL)
        if unknown:
            raise ValueError(f"Permissões desconhecidas: {', '.join(sorted(unknown))}")

        state = default_consent()
        state["onboarding_completed"] = True
        state["permissions"] = {
            permission: permission in selected for permission in Permission.ALL
        }
        state["allowed_roots"] = sorted(set(roots))
        self.save(state)
        return state

    def set_permission(self, permission: str, allowed: bool) -> dict[str, Any]:
        if permission not in Permission.ALL:
            raise ValueError(f"Permissão desconhecida: {permission}")
        state = self.load()
        state["onboarding_completed"] = True
        state["permissions"][permission] = allowed
        self.save(state)
        return state

    def add_root(self, root: Path) -> dict[str, Any]:
        state = self.load()
        resolved = str(root)
        roots = set(state["allowed_roots"])
        roots.add(resolved)
        state["allowed_roots"] = sorted(roots)
        state["onboarding_completed"] = True
        self.save(state)
        return state

    def remove_root(self, root: Path) -> dict[str, Any]:
        state = self.load()
        resolved = str(root)
        state["allowed_roots"] = [
            item for item in state["allowed_roots"] if item != resolved
        ]
        self.save(state)
        return state

    def revoke_all(self) -> dict[str, Any]:
        state = default_consent()
        state["onboarding_completed"] = True
        self.save(state)
        return state
