"""Aplicação das permissões e dos limites de arquivos autorizados."""

from __future__ import annotations

import os
from pathlib import Path

from src.security.consent import ConsentStore, Permission
from src.security.paths import config_home, state_home


class AccessDenied(PermissionError):
    """Indica que uma ação não foi autorizada pelo usuário."""


class PolicyEngine:
    PROTECTED_DIRECTORIES = {
        ".ssh",
        ".gnupg",
        ".aws",
        ".azure",
        ".kube",
    }
    PROTECTED_FILENAMES = {
        ".env",
        ".git-credentials",
        ".netrc",
        ".npmrc",
        ".pypirc",
        "credentials",
        "id_rsa",
        "id_dsa",
        "id_ecdsa",
        "id_ed25519",
    }
    PROTECTED_SUFFIXES = {".key", ".pem", ".p12", ".pfx"}
    SYSTEM_DIRECTORIES = tuple(
        Path(path)
        for path in ("/boot", "/proc", "/sys", "/dev", "/etc", "/usr", "/bin", "/sbin", "/lib", "/lib64")
    )

    def __init__(self, store: ConsentStore | None = None) -> None:
        self.store = store or ConsentStore()

    @property
    def onboarding_completed(self) -> bool:
        return self.store.load()["onboarding_completed"]

    def has(self, permission: str) -> bool:
        return bool(self.store.load()["permissions"].get(permission, False))

    def require(self, permission: str) -> None:
        if not self.has(permission):
            raise AccessDenied(
                f"Permissão necessária: {permission}. "
                "Use 'soia permissions --setup' para revisar o acesso."
            )

    @classmethod
    def _inside(cls, path: Path, parent: Path) -> bool:
        try:
            path.relative_to(parent)
            return True
        except ValueError:
            return False

    @classmethod
    def is_protected(cls, path: Path) -> bool:
        path = path.expanduser().resolve(strict=False)
        if any(part in cls.PROTECTED_DIRECTORIES for part in path.parts):
            return True
        private_directories = tuple(
            directory.expanduser().resolve(strict=False)
            for directory in (config_home(), state_home())
        )
        if any(
            path == directory or cls._inside(path, directory)
            for directory in private_directories
        ):
            return True
        name = path.name.lower()
        if name in cls.PROTECTED_FILENAMES or name.startswith(".env."):
            return True
        if path.suffix.lower() in cls.PROTECTED_SUFFIXES:
            return True
        return any(
            path == directory or cls._inside(path, directory)
            for directory in cls.SYSTEM_DIRECTORIES
            if directory.exists()
        )

    def validate_root(self, root: str | os.PathLike[str]) -> Path:
        candidate = Path(root).expanduser().resolve(strict=True)
        if not candidate.is_dir():
            raise AccessDenied(f"A pasta autorizada não existe: {candidate}")
        if candidate == Path(candidate.anchor):
            raise AccessDenied("A raiz do sistema não pode ser autorizada como uma pasta de trabalho.")
        if self.is_protected(candidate):
            raise AccessDenied(f"A pasta contém recursos protegidos e não pode ser autorizada: {candidate}")
        return candidate

    def add_root(self, root: str | os.PathLike[str]) -> Path:
        resolved = self.validate_root(root)
        self.store.add_root(resolved)
        return resolved

    def resolve_path(
        self,
        value: str | os.PathLike[str],
        permission: str,
        *,
        base: Path | None = None,
        must_exist: bool = False,
    ) -> Path:
        self.require(permission)
        candidate = Path(value).expanduser()
        if not candidate.is_absolute():
            candidate = (base or Path.cwd()) / candidate
        resolved = candidate.resolve(strict=False)

        if self.is_protected(resolved):
            raise AccessDenied(f"Acesso a recurso protegido negado: {resolved}")

        state = self.store.load()
        roots = []
        for stored_root in state["allowed_roots"]:
            root = Path(stored_root).expanduser().resolve(strict=False)
            if root == Path(root.anchor) or self.is_protected(root):
                continue
            roots.append(root)
        if not any(self._inside(resolved, root) for root in roots):
            raise AccessDenied(
                f"Caminho fora das pastas autorizadas: {resolved}. "
                "Autorize a pasta com 'soia permissions --allow-root <pasta>'."
            )

        if must_exist and not resolved.exists():
            raise FileNotFoundError(f"Caminho não encontrado: {resolved}")
        return resolved

    def path_is_visible(self, path: Path, permission: str = Permission.FILES_READ) -> bool:
        """Versão sem exceção usada para filtrar itens durante varreduras."""
        try:
            self.resolve_path(path, permission, must_exist=False)
            return True
        except (AccessDenied, OSError):
            return False
