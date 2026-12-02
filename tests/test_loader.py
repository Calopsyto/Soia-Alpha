import os
from pathlib import Path

import pytest

from src.core.loader import load_project
from src.utils.directory import load_directory


def test_inicializacao_nao_enumera_arquivos_nem_aguarda(tmp_path, monkeypatch):
    monkeypatch.setattr(
        os, "scandir", lambda *args: pytest.fail("Inicialização não deve varrer arquivos")
    )
    monkeypatch.setattr(
        os, "listdir", lambda *args: pytest.fail("Inicialização não deve listar arquivos")
    )

    load_project(tmp_path)


def test_diretorio_da_instalacao_e_a_raiz_do_projeto():
    directory = load_directory()

    assert directory == Path(__file__).resolve().parents[1]
    assert (directory / "main.py").is_file()
