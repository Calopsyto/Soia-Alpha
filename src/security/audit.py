"""Registro local de decisões e ações, sem armazenar conteúdo sensível."""

from __future__ import annotations

import json
import re
from collections import deque
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from src.security.paths import ensure_private_directory, state_home


SENSITIVE_KEY = re.compile(
    r"(password|senha|token|secret|authorization|content|conteudo|conteúdo)", re.IGNORECASE
)


def _sanitize(value: Any, key: str = "") -> Any:
    if key and SENSITIVE_KEY.search(key):
        return "<redacted>"
    if isinstance(value, dict):
        return {str(item_key): _sanitize(item, str(item_key)) for item_key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_sanitize(item) for item in value[:30]]
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, str):
        return value[:500]
    if value is None or isinstance(value, (bool, int, float)):
        return value
    return str(value)[:500]


class AuditLogger:
    def __init__(self, path: Path | None = None) -> None:
        self.path = path or state_home() / "audit.jsonl"

    def record(
        self,
        action: str,
        outcome: str,
        *,
        permission: str | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        event = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "action": action[:100],
            "outcome": outcome[:40],
            "permission": permission,
            "details": _sanitize(details or {}),
        }
        ensure_private_directory(self.path.parent)
        with self.path.open("a", encoding="utf-8") as file:
            file.write(json.dumps(event, ensure_ascii=False) + "\n")
        try:
            self.path.chmod(0o600)
        except OSError:
            pass

    def recent(self, limit: int = 50) -> list[dict[str, Any]]:
        if not self.path.exists() or limit <= 0:
            return []
        try:
            with self.path.open("r", encoding="utf-8") as file:
                lines = deque(file, maxlen=min(limit, 1000))
        except OSError:
            return []

        events = []
        for line in lines:
            try:
                event = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(event, dict):
                events.append(event)
        return events
