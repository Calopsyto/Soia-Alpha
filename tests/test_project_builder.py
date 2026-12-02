import pytest

from src.utils.project_builder import (
    frontend_base,
    frontend_nextjs,
    frontend_react,
    frontend_typescript,
)


@pytest.mark.parametrize(
    "builder,expected_file",
    [
        (frontend_base, "index.html"),
        (frontend_react, "src/App.jsx"),
        (frontend_typescript, "src/App.tsx"),
        (frontend_nextjs, "src/app/page.tsx"),
    ],
)
def test_builders_criam_estruturas_completas(tmp_path, builder, expected_file):
    destination = tmp_path / builder.__name__

    builder(str(destination))

    assert (destination / expected_file).is_file()


def test_conflito_interrompe_base_antes_de_criar_outras_pastas(tmp_path):
    destination = tmp_path / "site"
    destination.mkdir()
    original = destination / "index.html"
    original.write_text("trabalho do usuário", encoding="utf-8")

    with pytest.raises(FileExistsError, match="não substituir"):
        frontend_base(str(destination))

    assert original.read_text(encoding="utf-8") == "trabalho do usuário"
    assert not (destination / "css").exists()
    assert not (destination / "js").exists()


def test_conflito_em_react_preserva_arquivo_e_nao_cria_src(tmp_path):
    destination = tmp_path / "react"
    destination.mkdir()
    package = destination / "package.json"
    package.write_text('{"name": "meu-projeto"}', encoding="utf-8")

    with pytest.raises(FileExistsError):
        frontend_react(str(destination))

    assert package.read_text(encoding="utf-8") == '{"name": "meu-projeto"}'
    assert not (destination / "src").exists()
