"""Localização da instalação sem varrer diretórios do computador."""

from pathlib import Path


def load_directory() -> Path:
    """Retorna o diretório raiz do projeto."""
    return Path(__file__).resolve().parents[2]
