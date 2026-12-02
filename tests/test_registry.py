import sys

import pytest

from src.actions.files import FileService
from src.actions.journal import OperationJournal
from src.actions.registry import ActionRegistry
from src.security.audit import AuditLogger
from src.security.consent import ConsentStore, Permission
from src.security.policy import PolicyEngine


@pytest.fixture
def environment(tmp_path):
    root = tmp_path / "trabalho"
    root.mkdir()
    store = ConsentStore(tmp_path / "config" / "permissions.json")
    store.complete(list(Permission.ALL), [str(root.resolve())])
    policy = PolicyEngine(store)
    audit = AuditLogger(tmp_path / "state" / "audit.jsonl")
    files = FileService(policy, OperationJournal(tmp_path / "state" / "operations.json"))
    registry = ActionRegistry(policy=policy, audit=audit, files=files)
    return root, registry, audit


def test_escrita_exige_confirmacao_e_redige_conteudo_na_auditoria(environment):
    root, registry, audit = environment
    target = root / "nota.txt"
    arguments = {"path": str(target), "content": "texto-confidencial"}

    cancelled = registry.execute("files.write", arguments)
    assert cancelled.success is False
    assert cancelled.data["cancelled"] is True
    assert not target.exists()

    previews = []
    confirmed = registry.execute(
        "files.write", arguments, confirmer=lambda preview: previews.append(preview) or True
    )
    assert confirmed.success is True
    assert target.read_text(encoding="utf-8") == "texto-confidencial"
    assert str(target) in previews[0]

    event = audit.recent(1)[0]
    assert event["outcome"] == "success"
    assert event["details"]["arguments"]["content"] == "<redacted>"
    assert "texto-confidencial" not in audit.path.read_text(encoding="utf-8")


def test_dry_run_nao_exige_confirmacao_nem_altera_arquivo(environment):
    root, registry, audit = environment
    target = root / "simulado.txt"

    result = registry.execute(
        "files.write", {"path": str(target), "content": "teste"}, dry_run=True
    )

    assert result.success is True
    assert result.data["dry_run"] is True
    assert not target.exists()
    assert audit.recent(1)[0]["outcome"] == "dry_run"


def test_leitura_autorizada_nao_precisa_de_confirmacao(environment):
    root, registry, _ = environment
    target = root / "nota.txt"
    target.write_text("conteúdo", encoding="utf-8")

    result = registry.execute(
        "files.read", {"path": str(target)}, initiator="assistant"
    )

    assert result.success is True
    assert result.data["content"] == "conteúdo"


def test_argumentos_malformados_nao_executam_acao(environment):
    root, registry, _ = environment

    invalid = registry.execute("files.read", [])
    assert invalid.success is False

    unknown = registry.execute(
        "files.write",
        {"path": str(root / "nao.txt"), "content": "x", "code": "print('não')"},
        confirmer=lambda _: pytest.fail("Não deveria pedir confirmação"),
    )
    assert unknown.success is False
    assert not (root / "nao.txt").exists()


def test_ia_nao_executa_interpretador_nem_acao_exclusiva_do_usuario(environment):
    root, registry, _ = environment
    target = root / "nota.txt"
    target.write_text("original", encoding="utf-8")

    command = registry.execute(
        "terminal.run",
        {"argv": [sys.executable, "-c", "print('não')"], "cwd": str(root)},
        initiator="assistant",
        confirmer=lambda _: pytest.fail("Comando proibido não deve chegar à confirmação"),
    )
    assert command.success is False
    assert command.data["error"] == "access_denied"

    undo = registry.execute("files.undo", {}, initiator="assistant")
    assert undo.success is False
    assert target.read_text(encoding="utf-8") == "original"


def test_permissao_ausente_bloqueia_antes_da_acao(tmp_path):
    root = tmp_path / "trabalho"
    root.mkdir()
    store = ConsentStore(tmp_path / "config" / "permissions.json")
    store.complete([], [str(root.resolve())])
    audit = AuditLogger(tmp_path / "state" / "audit.jsonl")
    registry = ActionRegistry(policy=PolicyEngine(store), audit=audit)

    result = registry.execute("files.list", {"path": str(root)})
    assert result.success is False
    assert result.data["error"] == "access_denied"
    assert audit.recent(1)[0]["outcome"] == "denied"


def test_nomes_e_tipos_invalidos_sao_recusados(environment):
    _, registry, _ = environment

    assert registry.execute("python.exec", {"code": "print(1)"}).success is False
    assert registry.execute(["files.read"], {}).success is False
    assert registry.execute("system.processes", {"limit": True}).success is False
