from pathlib import Path

import pytest

from src.actions.files import FileService
from src.actions.journal import OperationJournal
from src.security.consent import ConsentStore, Permission
from src.security.policy import AccessDenied, PolicyEngine


@pytest.fixture
def workspace(tmp_path):
    root = tmp_path / "trabalho"
    root.mkdir()
    private = tmp_path / "privado"
    store = ConsentStore(private / "permissions.json")
    store.complete(
        [Permission.FILES_READ, Permission.FILES_WRITE], [str(root.resolve())]
    )
    policy = PolicyEngine(store)
    journal = OperationJournal(private / "operations.json")
    return root, FileService(policy, journal)


def test_listagem_e_leitura_respeitam_arquivos_protegidos(workspace):
    root, service = workspace
    (root / "nota.txt").write_text("conteúdo público", encoding="utf-8")
    (root / ".env").write_text("segredo", encoding="utf-8")
    (root / "pasta").mkdir()

    listing = service.list_directory(str(root))
    names = {entry["name"] for entry in listing.data["entries"]}
    assert names == {"nota.txt", "pasta"}

    result = service.read_file(str(root / "nota.txt"), max_bytes=8)
    assert result.data["content"] == "conteúd"
    assert result.data["truncated"] is True
    with pytest.raises(AccessDenied):
        service.read_file(str(root / ".env"))


def test_leitura_rejeita_binarios(workspace):
    root, service = workspace
    binary = root / "dados.bin"
    binary.write_bytes(b"abc\x00def")

    with pytest.raises(ValueError, match="binários"):
        service.read_file(str(binary))


def test_busca_limita_resultados_e_nao_segue_symlinks(workspace, tmp_path):
    root, service = workspace
    (root / "relatorio-final.txt").write_text("a", encoding="utf-8")
    (root / "relatorio-rascunho.txt").write_text("b", encoding="utf-8")
    (root / ".env.relatorio").write_text("segredo", encoding="utf-8")
    outside = tmp_path / "externo"
    outside.mkdir()
    (outside / "relatorio-externo.txt").write_text("c", encoding="utf-8")
    (root / "atalho").symlink_to(outside, target_is_directory=True)

    result = service.search_files("relatorio", str(root), max_results=1)
    assert len(result.data["matches"]) == 1
    assert result.data["truncated"] is True

    all_results = service.search_files("relatorio", str(root))
    paths = {Path(item["path"]).name for item in all_results.data["matches"]}
    assert paths == {"relatorio-final.txt", "relatorio-rascunho.txt"}


def test_busca_de_conteudo_retorna_apenas_linhas_correspondentes(workspace, tmp_path):
    root, service = workspace
    (root / "texto.txt").write_text(
        "não mostrar esta linha\nPrimeiro TERMO aqui\noutro termo no fim\n",
        encoding="utf-8",
    )
    (root / ".env").write_text("TERMO=segredo", encoding="utf-8")
    (root / "binario.bin").write_bytes(b"TERMO\x00segredo")
    (root / "grande.txt").write_text("TERMO\n" + "x" * 1000, encoding="utf-8")
    outside = tmp_path / "externo"
    outside.mkdir()
    (outside / "fora.txt").write_text("TERMO fora", encoding="utf-8")
    (root / "atalho").symlink_to(outside, target_is_directory=True)

    result = service.search_content(
        "termo", str(root), max_file_size=100, max_results=10
    )

    assert result.data["matches"] == [
        {
            "path": str(root / "texto.txt"),
            "line_number": 2,
            "line": "Primeiro TERMO aqui",
        },
        {
            "path": str(root / "texto.txt"),
            "line_number": 3,
            "line": "outro termo no fim",
        },
    ]
    assert "não mostrar" not in repr(result.data)


def test_busca_de_conteudo_limita_quantidade_de_resultados(workspace):
    root, service = workspace
    (root / "texto.txt").write_text("termo 1\ntermo 2\n", encoding="utf-8")

    result = service.search_content("termo", str(root), max_results=1)

    assert len(result.data["matches"]) == 1
    assert result.data["truncated"] is True


def test_escrita_tem_dry_run_previne_sobrescrita_e_pode_desfazer_criacao(workspace):
    root, service = workspace
    target = root / "novo.txt"

    planned = service.write_file(str(target), "texto", dry_run=True)
    assert planned.data["dry_run"] is True
    assert not target.exists()

    created = service.write_file(str(target), "texto")
    assert created.data["created"] is True
    assert target.read_text(encoding="utf-8") == "texto"
    with pytest.raises(FileExistsError):
        service.write_file(str(target), "outro")

    undone = service.undo_last()
    assert undone.data["undone"] == 1
    assert not target.exists()


def test_diff_de_escrita_e_protecao_de_arquivo_modificado(workspace):
    root, service = workspace
    target = root / "nota.txt"
    target.write_text("antes\n", encoding="utf-8")

    preview = service.preview_write(str(target), "depois\n", overwrite=True)
    assert "-antes" in preview
    assert "+depois" in preview

    service.write_file(str(target), "original", overwrite=True)
    service.write_file(str(root / "criado.txt"), "conteúdo")
    (root / "criado.txt").write_text("modificado pelo usuário", encoding="utf-8")
    with pytest.raises(AccessDenied, match="modificado"):
        service.undo_last()
    assert (root / "criado.txt").exists()


def test_criar_pasta_mover_e_desfazer(workspace):
    root, service = workspace
    directory = root / "documentos"
    service.create_directory(str(directory))
    source = root / "nota.txt"
    source.write_text("nota", encoding="utf-8")
    destination = directory / "nota.txt"

    service.move_path(str(source), str(destination))
    assert not source.exists()
    assert destination.read_text(encoding="utf-8") == "nota"

    service.undo_last()
    assert source.exists()
    assert not destination.exists()
    service.undo_last()
    assert not directory.exists()


def test_organizacao_apresenta_plano_e_desfaz_movimentos(workspace):
    root, service = workspace
    (root / "foto.png").write_bytes(b"png")
    (root / "nota.txt").write_text("nota", encoding="utf-8")
    (root / "sem-extensao").write_text("outro", encoding="utf-8")

    plan = service.organize_directory(str(root), dry_run=True)
    assert len(plan.data["moves"]) == 3
    assert (root / "foto.png").exists()

    result = service.organize_directory(str(root))
    assert result.data["count"] == 3
    assert (root / "Imagens" / "foto.png").exists()
    assert (root / "Documentos" / "nota.txt").exists()
    assert (root / "Outros" / "sem-extensao").exists()

    service.undo_last()
    assert (root / "foto.png").exists()
    assert (root / "nota.txt").exists()
    assert (root / "sem-extensao").exists()


def test_operacoes_fora_da_pasta_autorizada_sao_negadas(workspace, tmp_path):
    _, service = workspace
    outside = tmp_path / "fora.txt"
    outside.write_text("fora", encoding="utf-8")

    with pytest.raises(AccessDenied):
        service.write_file(str(outside), "não")
    with pytest.raises(AccessDenied):
        service.move_path(str(outside), str(outside.with_name("outro.txt")))
