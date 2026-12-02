import json

import pytest
from typer.testing import CliRunner

from main import app
from src.security.consent import ConsentStore, Permission


runner = CliRunner()


@pytest.fixture
def cli_environment(tmp_path, monkeypatch):
    root = tmp_path / "trabalho"
    root.mkdir()
    monkeypatch.setenv("SOIA_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("SOIA_STATE_HOME", str(tmp_path / "state"))
    ConsentStore().complete(list(Permission.ALL), [str(root.resolve())])
    return root


def test_ajuda_apresenta_novos_recursos():
    result = runner.invoke(app, ["--help"])

    assert result.exit_code == 0
    for command in ("chat", "files", "permissions", "history", "run"):
        assert command in result.stdout


def test_ajuda_de_subcomando_nao_solicita_acesso_ao_pc(monkeypatch):
    monkeypatch.setattr(
        "src.ui.consent.run_onboarding",
        lambda *args, **kwargs: pytest.fail("Ajuda não deve iniciar o onboarding"),
    )

    result = runner.invoke(app, ["files", "--help"])

    assert result.exit_code == 0
    assert "search-content" in result.stdout


def test_files_list_em_json(cli_environment):
    root = cli_environment
    (root / "nota.txt").write_text("nota", encoding="utf-8")

    result = runner.invoke(app, ["files", "list", str(root), "--json"])

    assert result.exit_code == 0, result.stdout
    payload = json.loads(result.stdout)
    assert payload["success"] is True
    assert payload["data"]["entries"][0]["name"] == "nota.txt"


def test_files_write_respeita_dry_run_e_confirmacao(cli_environment):
    root = cli_environment
    target = root / "novo.txt"

    simulated = runner.invoke(
        app,
        ["files", "write", str(target), "--content", "texto", "--dry-run"],
    )
    assert simulated.exit_code == 0, simulated.stdout
    assert not target.exists()

    cancelled = runner.invoke(
        app, ["files", "write", str(target), "--content", "texto"], input="n\n"
    )
    assert cancelled.exit_code == 1
    assert not target.exists()

    confirmed = runner.invoke(
        app, ["files", "write", str(target), "--content", "texto"], input="s\n"
    )
    assert confirmed.exit_code == 0, confirmed.stdout
    assert target.read_text(encoding="utf-8") == "texto"


def test_files_search_content_em_json(cli_environment):
    root = cli_environment
    (root / "nota.txt").write_text("linha inicial\ntermo localizado\n", encoding="utf-8")

    result = runner.invoke(
        app,
        ["files", "search-content", "termo", "--path", str(root), "--json"],
    )

    assert result.exit_code == 0, result.stdout
    payload = json.loads(result.stdout)
    assert payload["data"]["matches"][0]["line_number"] == 2
    assert payload["data"]["matches"][0]["line"] == "termo localizado"


def test_arquivo_protegido_nao_pode_ser_lido_pela_cli(cli_environment):
    root = cli_environment
    secret = root / ".env"
    secret.write_text("segredo", encoding="utf-8")

    result = runner.invoke(app, ["files", "read", str(secret)])

    assert result.exit_code == 1
    assert "protegido" in result.stdout
    assert "segredo" not in result.stdout


def test_run_dry_run_nao_executa_comando(cli_environment):
    root = cli_environment

    result = runner.invoke(
        app,
        ["run", "--cwd", str(root), "--dry-run", "--", "git", "status", "--short"],
    )

    assert result.exit_code == 0, result.stdout
    assert "não executado" in result.stdout


def test_comando_e_negado_quando_nao_ha_consentimento(tmp_path, monkeypatch):
    root = tmp_path / "trabalho"
    root.mkdir()
    monkeypatch.setenv("SOIA_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("SOIA_STATE_HOME", str(tmp_path / "state"))
    ConsentStore().complete([], [str(root.resolve())])

    result = runner.invoke(app, ["files", "list", str(root)])

    assert result.exit_code == 1
    assert "Permissão necessária" in result.stdout


def test_permissions_permite_adicionar_e_revogar_acesso(cli_environment, tmp_path):
    extra = tmp_path / "extra"
    extra.mkdir()

    added = runner.invoke(app, ["permissions", "--allow-root", str(extra)])
    assert added.exit_code == 0, added.stdout
    assert str(extra.resolve()) in ConsentStore().load()["allowed_roots"]

    revoked = runner.invoke(app, ["permissions", "--revoke"], input="s\n")
    assert revoked.exit_code == 0, revoked.stdout
    state = ConsentStore().load()
    assert state["allowed_roots"] == []
    assert all(not allowed for allowed in state["permissions"].values())


def test_history_exibe_acoes_auditadas(cli_environment):
    root = cli_environment
    runner.invoke(app, ["files", "list", str(root)])

    result = runner.invoke(app, ["history", "--json"])

    assert result.exit_code == 0
    events = json.loads(result.stdout)
    assert any(event["action"] == "files.list" for event in events)


def test_chat_pontual_usa_resposta_estruturada(cli_environment, monkeypatch):
    monkeypatch.setattr(
        "src.core.soia_IA.OllamaProvider.chat",
        lambda self, messages: json.dumps({"response": "Resposta local", "action": None}),
    )

    result = runner.invoke(app, ["chat", "Olá"])

    assert result.exit_code == 0, result.stdout
    assert "Resposta local" in result.stdout
