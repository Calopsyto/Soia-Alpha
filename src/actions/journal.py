"""Histórico de operações de arquivos que podem ser desfeitas com segurança."""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

from src.security.paths import ensure_private_directory, state_home


class OperationJournal:
    def __init__(self, path: Path | None = None) -> None:
        self.path = path or state_home() / "operations.json"

    def _load(self) -> list[dict[str, Any]]:
        if not self.path.exists():
            return []
        try:
            with self.path.open("r", encoding="utf-8") as file:
                entries = json.load(file)
        except (OSError, ValueError, json.JSONDecodeError):
            return []
        return entries if isinstance(entries, list) else []

    def _save(self, entries: list[dict[str, Any]]) -> None:
        ensure_private_directory(self.path.parent)
        temporary = self.path.with_suffix(".tmp")
        with temporary.open("w", encoding="utf-8") as file:
            json.dump(entries[-20:], file, ensure_ascii=False, indent=2)
            file.write("\n")
        try:
            temporary.chmod(0o600)
        except OSError:
            pass
        os.replace(temporary, self.path)

    def add(self, description: str, operations: list[dict[str, Any]]) -> None:
        if not operations:
            return
        entries = self._load()
        entries.append(
            {
                "id": uuid4().hex,
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "description": description[:300],
                "operations": operations,
            }
        )
        self._save(entries)

    def last(self) -> dict[str, Any] | None:
        entries = self._load()
        return entries[-1] if entries else None

    def remove(self, entry_id: str) -> None:
        entries = self._load()
        self._save([entry for entry in entries if entry.get("id") != entry_id])
