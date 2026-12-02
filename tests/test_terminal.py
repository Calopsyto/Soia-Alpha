import sys

import pytest

from src.actions.terminal import TerminalService
from src.security.consent import ConsentStore, Permission
from src.security.policy import AccessDenied, PolicyEngine


@pytest.fixture
def terminal(tmp_path):
    root = tmp_path / "trabalho"
    root.mkdir()
    store = ConsentStore(tmp_path / "config" / "permissions.json")
    store.complete([Permission.PROCESS_EXECUTE], [str(root.resolve())])
    return root, TerminalService(PolicyEngine(store))


def test_dry_run_valida_sem_executar(terminal):
    root, service = terminal
    target = root / "nao-deve-existir.txt"

    result = service.run(
        [sys.executable, "-c", f"from pathlib import Path; Path('{target}').touch()"],
        cwd=str(root),
        dry_run=True,
    )

    assert result.data["dry_run"] is True
    assert not target.exists()


def test_comando_do_usuario_nao_usa_shell(terminal):
    root, service = terminal
    target = root / "injetado.txt"

    result = service.run(
        [sys.executable, "-c", "import sys; print(sys.argv[1])", f"ok; touch {target}"],
        cwd=str(root),
    )

    assert result.success is True
    assert result.data["stdout"].strip() == f"ok; touch {target}"
    assert not target.exists()


def test_comando_proposto_pela_ia_usa_lista_restrita(terminal):
    root, service = terminal

    with pytest.raises(AccessDenied, match="lista restrita"):
        service.run(
            [sys.executable, "-c", "print('não')"],
            cwd=str(root),
            initiator="assistant",
        )

    allowed = service.run(
        ["git", "status", "--short"],
        cwd=str(root),
        dry_run=True,
        initiator="assistant",
    )
    assert allowed.success is True


def test_ia_nao_pode_solicitar_git_push(terminal):
    root, service = terminal

    with pytest.raises(AccessDenied, match="subcomandos Git"):
        service.run(
            ["git", "push", "origin", "main"],
            cwd=str(root),
            initiator="assistant",
        )


@pytest.mark.parametrize(
    "arguments",
    [
        ["ls", "/etc"],
        ["cat", "/etc/passwd"],
        ["ps", "aux"],
        ["git", "branch", "-D", "main"],
        ["git", "remote", "remove", "origin"],
        ["git", "-C", "/tmp", "status"],
        ["git", "log", "--output=/tmp/log.txt"],
        ["git", "diff", "--ext-diff"],
    ],
)
def test_ia_nao_contorna_escopo_com_argumentos(terminal, arguments):
    root, service = terminal

    with pytest.raises(AccessDenied):
        service.run(arguments, cwd=str(root), initiator="assistant", dry_run=True)


def test_ia_pode_listar_branch_atual(terminal):
    root, service = terminal

    result = service.run(
        ["git", "branch", "--show-current"],
        cwd=str(root),
        initiator="assistant",
        dry_run=True,
    )

    assert result.success is True


def test_comandos_privilegiados_e_destrutivos_sao_bloqueados(terminal):
    root, service = terminal

    for executable in ("sudo", "rm", "curl", "bash"):
        with pytest.raises(AccessDenied):
            service.run([executable], cwd=str(root), dry_run=True)


def test_diretorio_de_execucao_precisa_estar_autorizado(terminal, tmp_path):
    _, service = terminal
    outside = tmp_path / "fora"
    outside.mkdir()

    with pytest.raises(AccessDenied, match="fora das pastas"):
        service.run(["pwd"], cwd=str(outside), dry_run=True)


def test_timeout_interrompe_processo(terminal):
    root, service = terminal

    result = service.run(
        [sys.executable, "-c", "import time; time.sleep(2)"],
        cwd=str(root),
        timeout=0.1,
    )

    assert result.success is False
    assert result.data["timeout"] is True


def test_saida_e_limitada(terminal):
    root, service = terminal

    result = service.run(
        [sys.executable, "-c", "print('x' * 1000)"],
        cwd=str(root),
        max_output=100,
    )

    assert len(result.data["stdout"]) == 100
    assert result.data["stdout_truncated"] is True
