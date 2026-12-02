"""Diretórios locais usados para preferências, histórico e estado da Soia."""

from __future__ import annotations

import os
from pathlib import Path


def config_home() -> Path:
    override = os.environ.get("SOIA_CONFIG_HOME")
    if override:
        return Path(override).expanduser()
    base = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
    return base / "soia"


def state_home() -> Path:
    override = os.environ.get("SOIA_STATE_HOME")
    if override:
        return Path(override).expanduser()
    base = Path(os.environ.get("XDG_STATE_HOME", Path.home() / ".local" / "state"))
    return base / "soia"


def ensure_private_directory(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True, mode=0o700)
    try:
        path.chmod(0o700)
    except OSError:
        # O sistema de arquivos pode não oferecer suporte a permissões POSIX.
        pass
