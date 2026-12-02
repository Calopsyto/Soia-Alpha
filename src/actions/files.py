"""Operações de arquivos limitadas às pastas autorizadas pelo usuário."""

from __future__ import annotations

import difflib
import fnmatch
import hashlib
import os
import shutil
import tempfile
from pathlib import Path
from typing import Any

from src.actions.journal import OperationJournal
from src.actions.types import ActionResult
from src.security.consent import Permission
from src.security.policy import AccessDenied, PolicyEngine


class FileService:
    MAX_CONTENT_BYTES = 1_000_000
    DEFAULT_IGNORED = {
        ".git",
        "__pycache__",
        "node_modules",
        ".venv",
        "$RECYCLE.BIN",
        "System Volume Information",
        ".DS_Store",
        "Trash",
    }
    CATEGORIES = {
        "Documentos": {".txt", ".md", ".pdf", ".doc", ".docx", ".odt", ".rtf"},
        "Imagens": {".jpg", ".jpeg", ".png", ".gif", ".svg", ".webp", ".bmp"},
        "Videos": {".mp4", ".mkv", ".avi", ".mov", ".webm"},
        "Audios": {".mp3", ".wav", ".ogg", ".flac", ".m4a"},
        "Planilhas": {".csv", ".xls", ".xlsx", ".ods"},
        "Compactados": {".zip", ".tar", ".gz", ".bz2", ".xz", ".7z", ".rar"},
        "Codigo": {".py", ".js", ".ts", ".tsx", ".jsx", ".html", ".css", ".json", ".sh"},
    }

    def __init__(
        self,
        policy: PolicyEngine | None = None,
        journal: OperationJournal | None = None,
    ) -> None:
        self.policy = policy or PolicyEngine()
        self.journal = journal or OperationJournal()

    def list_directory(self, path: str = ".", limit: int = 100) -> ActionResult:
        directory = self.policy.resolve_path(path, Permission.FILES_READ, must_exist=True)
        if not directory.is_dir():
            raise NotADirectoryError(f"Não é uma pasta: {directory}")
        limit = max(1, min(int(limit), 500))

        entries = []
        truncated = False
        with os.scandir(directory) as scanner:
            ordered = sorted(scanner, key=lambda item: item.name.lower())
        for entry in ordered:
            item = Path(entry.path)
            if self.policy.is_protected(item):
                continue
            if len(entries) >= limit:
                truncated = True
                break
            if entry.is_symlink():
                kind = "symlink"
                size = None
            elif entry.is_dir(follow_symlinks=False):
                kind = "directory"
                size = None
            elif entry.is_file(follow_symlinks=False):
                kind = "file"
                size = entry.stat(follow_symlinks=False).st_size
            else:
                kind = "other"
                size = None
            entries.append({"name": entry.name, "type": kind, "size": size})

        return ActionResult(
            True,
            f"{len(entries)} item(ns) em {directory}",
            {"path": str(directory), "entries": entries, "truncated": truncated},
        )

    def search_files(
        self,
        query: str,
        path: str = ".",
        max_results: int = 50,
        max_scan: int = 10_000,
    ) -> ActionResult:
        if not query.strip() or len(query) > 200:
            raise ValueError("A busca deve conter entre 1 e 200 caracteres.")
        root = self.policy.resolve_path(path, Permission.FILES_READ, must_exist=True)
        if not root.is_dir():
            raise NotADirectoryError(f"Não é uma pasta: {root}")
        max_results = max(1, min(int(max_results), 200))
        max_scan = max(1, min(int(max_scan), 50_000))
        pattern = query.lower() if any(char in query for char in "*?[") else f"*{query.lower()}*"

        matches: list[dict[str, Any]] = []
        pending = [root]
        scanned = 0
        truncated = False
        while pending and len(matches) < max_results:
            current = pending.pop()
            try:
                with os.scandir(current) as scanner:
                    entries = list(scanner)
            except PermissionError:
                continue

            for entry in entries:
                scanned += 1
                if scanned > max_scan:
                    truncated = True
                    pending.clear()
                    break
                item = Path(entry.path)
                if self.policy.is_protected(item):
                    continue
                try:
                    if entry.is_symlink():
                        continue
                    if entry.is_dir(follow_symlinks=False):
                        if entry.name not in self.DEFAULT_IGNORED:
                            pending.append(item)
                        continue
                    if entry.is_file(follow_symlinks=False) and fnmatch.fnmatch(
                        entry.name.lower(), pattern
                    ):
                        matches.append({"path": str(item), "size": entry.stat().st_size})
                        if len(matches) >= max_results:
                            truncated = True
                            break
                except OSError:
                    continue

        return ActionResult(
            True,
            f"{len(matches)} arquivo(s) encontrado(s)",
            {"root": str(root), "matches": matches, "scanned": scanned, "truncated": truncated},
        )

    def search_content(
        self,
        query: str,
        path: str = ".",
        max_results: int = 50,
        max_file_size: int = 262_144,
        max_scan: int = 5_000,
    ) -> ActionResult:
        if not query.strip() or len(query) > 200:
            raise ValueError("A busca deve conter entre 1 e 200 caracteres.")
        root = self.policy.resolve_path(path, Permission.FILES_READ, must_exist=True)
        if not root.is_dir():
            raise NotADirectoryError(f"Não é uma pasta: {root}")
        max_results = max(1, min(int(max_results), 200))
        max_file_size = max(1, min(int(max_file_size), self.MAX_CONTENT_BYTES))
        max_scan = max(1, min(int(max_scan), 50_000))
        needle = query.casefold()
        matches: list[dict[str, Any]] = []
        scanned = 0
        truncated = False

        def on_walk_error(_: OSError) -> None:
            return

        for current, directories, filenames in os.walk(
            root, followlinks=False, onerror=on_walk_error
        ):
            current_path = Path(current)
            directories[:] = [
                name
                for name in directories
                if name not in self.DEFAULT_IGNORED
                and not (current_path / name).is_symlink()
                and not self.policy.is_protected(current_path / name)
            ]
            for filename in filenames:
                scanned += 1
                if scanned > max_scan:
                    truncated = True
                    break
                item = current_path / filename
                try:
                    if (
                        item.is_symlink()
                        or self.policy.is_protected(item)
                        or not item.is_file()
                        or item.stat().st_size > max_file_size
                    ):
                        continue
                    raw = item.read_bytes()
                    if b"\x00" in raw:
                        continue
                    text = raw.decode("utf-8", errors="replace")
                except OSError:
                    continue
                for line_number, line in enumerate(text.splitlines(), start=1):
                    if needle in line.casefold():
                        matches.append(
                            {
                                "path": str(item),
                                "line_number": line_number,
                                "line": line.strip()[:500],
                            }
                        )
                        if len(matches) >= max_results:
                            truncated = True
                            break
                if len(matches) >= max_results:
                    break
            if truncated:
                break

        return ActionResult(
            True,
            f"{len(matches)} correspondência(s) em {root}",
            {
                "root": str(root),
                "matches": matches,
                "scanned": scanned,
                "truncated": truncated,
            },
        )

    def read_file(self, path: str, max_bytes: int = 65_536) -> ActionResult:
        target = self.policy.resolve_path(path, Permission.FILES_READ, must_exist=True)
        if not target.is_file():
            raise ValueError(f"Não é um arquivo regular: {target}")
        max_bytes = max(1, min(int(max_bytes), self.MAX_CONTENT_BYTES))
        with target.open("rb") as file:
            raw = file.read(max_bytes + 1)
        truncated = len(raw) > max_bytes
        raw = raw[:max_bytes]
        if b"\x00" in raw:
            raise ValueError("A leitura de arquivos binários não é suportada.")
        content = raw.decode("utf-8", errors="replace")
        return ActionResult(
            True,
            f"Arquivo lido: {target}",
            {
                "path": str(target),
                "content": content,
                "bytes_read": len(raw),
                "truncated": truncated,
            },
        )

    def preview_write(self, path: str, content: str, overwrite: bool = False) -> str:
        target = self.policy.resolve_path(path, Permission.FILES_WRITE)
        encoded_size = len(content.encode("utf-8"))
        if not target.exists():
            return f"Criar {target} ({encoded_size} bytes)."
        if not overwrite:
            return f"O arquivo {target} já existe; a substituição não está autorizada nesta operação."
        if (
            self.policy.has(Permission.FILES_READ)
            and target.is_file()
            and target.stat().st_size <= self.MAX_CONTENT_BYTES
        ):
            previous = target.read_text(encoding="utf-8", errors="replace")
            diff = "\n".join(
                difflib.unified_diff(
                    previous.splitlines(),
                    content.splitlines(),
                    fromfile=f"{target} (atual)",
                    tofile=f"{target} (novo)",
                    lineterm="",
                )
            )
            return diff[:20_000] or "O conteúdo permanecerá igual."
        return f"Substituir {target} ({target.stat().st_size} bytes atuais)."

    def write_file(
        self,
        path: str,
        content: str,
        overwrite: bool = False,
        dry_run: bool = False,
    ) -> ActionResult:
        if not isinstance(content, str):
            raise ValueError("O conteúdo do arquivo deve ser texto.")
        encoded = content.encode("utf-8")
        if len(encoded) > self.MAX_CONTENT_BYTES:
            raise ValueError("O conteúdo excede o limite de 1 MB.")
        target = self.policy.resolve_path(path, Permission.FILES_WRITE)
        if not target.parent.exists() or not target.parent.is_dir():
            raise FileNotFoundError(f"A pasta de destino não existe: {target.parent}")
        exists = target.exists()
        if exists and not target.is_file():
            raise ValueError(f"O destino não é um arquivo regular: {target}")
        if exists and not overwrite:
            raise FileExistsError(f"O arquivo já existe: {target}")
        if dry_run:
            return ActionResult(True, self.preview_write(path, content, overwrite), {"dry_run": True})

        temporary_name = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="wb", dir=target.parent, prefix=".soia-", delete=False
            ) as temporary:
                temporary_name = temporary.name
                temporary.write(encoded)
            if exists:
                os.chmod(temporary_name, target.stat().st_mode)
            else:
                os.chmod(temporary_name, 0o600)
            os.replace(temporary_name, target)
        finally:
            if temporary_name and os.path.exists(temporary_name):
                os.unlink(temporary_name)

        if not exists:
            self.journal.add(
                f"Criar {target}",
                [{"type": "created_file", "path": str(target), "sha256": hashlib.sha256(encoded).hexdigest()}],
            )
        action = "atualizado" if exists else "criado"
        return ActionResult(
            True,
            f"Arquivo {action}: {target}",
            {"path": str(target), "bytes_written": len(encoded), "created": not exists},
        )

    def create_directory(self, path: str, dry_run: bool = False) -> ActionResult:
        target = self.policy.resolve_path(path, Permission.FILES_WRITE)
        if target.exists():
            raise FileExistsError(f"O caminho já existe: {target}")
        if not target.parent.exists() or not target.parent.is_dir():
            raise FileNotFoundError(f"A pasta pai não existe: {target.parent}")
        if dry_run:
            return ActionResult(True, f"Criaria a pasta {target}", {"dry_run": True})
        target.mkdir()
        self.journal.add(f"Criar pasta {target}", [{"type": "created_directory", "path": str(target)}])
        return ActionResult(True, f"Pasta criada: {target}", {"path": str(target)})

    def _is_authorized_root(self, path: Path) -> bool:
        state = self.policy.store.load()
        return any(
            path == Path(root).expanduser().resolve(strict=False)
            for root in state["allowed_roots"]
        )

    def move_path(
        self, source: str, destination: str, dry_run: bool = False
    ) -> ActionResult:
        origin = self.policy.resolve_path(source, Permission.FILES_WRITE, must_exist=True)
        target = self.policy.resolve_path(destination, Permission.FILES_WRITE)
        if self._is_authorized_root(origin):
            raise AccessDenied("Uma pasta raiz autorizada não pode ser movida.")
        if target.exists():
            raise FileExistsError(f"O destino já existe: {target}")
        if not target.parent.exists() or not target.parent.is_dir():
            raise FileNotFoundError(f"A pasta de destino não existe: {target.parent}")
        if origin.is_dir() and self.policy._inside(target, origin):
            raise ValueError("Não é possível mover uma pasta para dentro dela mesma.")
        if dry_run:
            return ActionResult(
                True,
                f"Moveria {origin} para {target}",
                {"source": str(origin), "destination": str(target), "dry_run": True},
            )
        shutil.move(str(origin), str(target))
        self.journal.add(
            f"Mover {origin.name}",
            [{"type": "move", "source": str(origin), "destination": str(target)}],
        )
        return ActionResult(
            True,
            f"Movido: {origin} → {target}",
            {"source": str(origin), "destination": str(target)},
        )

    def _organization_plan(self, directory: Path) -> list[tuple[Path, Path]]:
        plan = []
        with os.scandir(directory) as scanner:
            entries = list(scanner)
        for entry in entries:
            source = Path(entry.path)
            if (
                entry.name.startswith(".")
                or entry.is_symlink()
                or not entry.is_file(follow_symlinks=False)
                or self.policy.is_protected(source)
            ):
                continue
            suffix = source.suffix.lower()
            category = next(
                (name for name, extensions in self.CATEGORIES.items() if suffix in extensions),
                "Outros",
            )
            destination = self.policy.resolve_path(
                directory / category / source.name, Permission.FILES_WRITE
            )
            if not destination.exists():
                plan.append((source, destination))
        return plan

    def organize_directory(self, path: str = ".", dry_run: bool = False) -> ActionResult:
        directory = self.policy.resolve_path(path, Permission.FILES_WRITE, must_exist=True)
        if not directory.is_dir():
            raise NotADirectoryError(f"Não é uma pasta: {directory}")
        plan = self._organization_plan(directory)
        moves = [
            {"source": str(source), "destination": str(destination)}
            for source, destination in plan
        ]
        if dry_run or not plan:
            message = f"{len(plan)} movimentação(ões) planejada(s) em {directory}"
            return ActionResult(True, message, {"moves": moves, "dry_run": dry_run})

        completed = []
        for source, destination in plan:
            destination.parent.mkdir(exist_ok=True)
            if destination.exists():
                continue
            shutil.move(str(source), str(destination))
            completed.append({"type": "move", "source": str(source), "destination": str(destination)})
        self.journal.add(f"Organizar {directory}", completed)
        return ActionResult(
            True,
            f"{len(completed)} arquivo(s) organizado(s) em {directory}",
            {"moves": moves[: len(completed)], "count": len(completed)},
        )

    def undo_last(self, dry_run: bool = False) -> ActionResult:
        self.policy.require(Permission.FILES_WRITE)
        entry = self.journal.last()
        if not entry:
            return ActionResult(True, "Não há operações compatíveis para desfazer.", {"undone": 0})
        operations = entry.get("operations", [])
        if not isinstance(operations, list):
            raise ValueError("O histórico de operações está inválido.")

        validated = []
        for operation in reversed(operations):
            kind = operation.get("type")
            if kind in {"created_file", "created_directory"}:
                path = self.policy.resolve_path(operation["path"], Permission.FILES_WRITE)
                if path.exists() and kind == "created_file":
                    digest = hashlib.sha256(path.read_bytes()).hexdigest()
                    if digest != operation.get("sha256"):
                        raise AccessDenied(f"O arquivo foi modificado e não será removido: {path}")
                validated.append(operation)
            elif kind == "move":
                source = self.policy.resolve_path(operation["source"], Permission.FILES_WRITE)
                destination = self.policy.resolve_path(
                    operation["destination"], Permission.FILES_WRITE, must_exist=True
                )
                if source.exists():
                    raise FileExistsError(f"Não é possível desfazer; o caminho original já existe: {source}")
                if not source.parent.exists():
                    raise FileNotFoundError(f"A pasta original não existe mais: {source.parent}")
                validated.append(operation)
            else:
                raise ValueError(f"Operação não suportada: {kind}")

        if dry_run:
            return ActionResult(
                True,
                f"Desfaria: {entry.get('description', 'operação')}",
                {"description": entry.get("description"), "dry_run": True},
            )

        undone = 0
        for operation in validated:
            kind = operation["type"]
            if kind == "created_file":
                path = Path(operation["path"])
                if path.exists():
                    path.unlink()
                    undone += 1
            elif kind == "created_directory":
                path = Path(operation["path"])
                if path.exists():
                    path.rmdir()
                    undone += 1
            elif kind == "move":
                shutil.move(operation["destination"], operation["source"])
                undone += 1
        self.journal.remove(entry["id"])
        return ActionResult(
            True,
            f"Operação desfeita: {entry.get('description', 'operação')}",
            {"undone": undone},
        )
