from types import SimpleNamespace

from src.security.consent import ConsentStore, Permission
from src.security.policy import PolicyEngine
from src.ui.consent import run_onboarding


def isolated_policy(tmp_path, monkeypatch):
    monkeypatch.setenv("SOIA_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("SOIA_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.chdir(tmp_path)
    return PolicyEngine(ConsentStore())


def test_primeiro_acesso_pode_ser_totalmente_recusado(tmp_path, monkeypatch):
    policy = isolated_policy(tmp_path, monkeypatch)
    monkeypatch.setattr(
        "src.ui.consent.sys.stdin", SimpleNamespace(isatty=lambda: True)
    )
    monkeypatch.setattr("src.ui.consent.ask_confirmation", lambda *args, **kwargs: False)

    accepted = run_onboarding(policy)

    assert accepted is False
    state = policy.store.load()
    assert state["onboarding_completed"] is True
    assert state["allowed_roots"] == []
    assert all(not allowed for allowed in state["permissions"].values())


def test_onboarding_permite_escolher_categorias_e_pasta(tmp_path, monkeypatch):
    policy = isolated_policy(tmp_path, monkeypatch)
    monkeypatch.setattr(
        "src.ui.consent.sys.stdin", SimpleNamespace(isatty=lambda: True)
    )
    answers = iter([True, True, True, False, False, False, True])
    monkeypatch.setattr(
        "src.ui.consent.ask_confirmation", lambda *args, **kwargs: next(answers)
    )
    monkeypatch.setattr("src.ui.consent.show_permissions", lambda policy: None)

    accepted = run_onboarding(policy)

    assert accepted is True
    state = policy.store.load()
    assert state["permissions"][Permission.SYSTEM_READ] is True
    assert state["permissions"][Permission.FILES_READ] is True
    assert state["permissions"][Permission.FILES_WRITE] is False
    assert state["permissions"][Permission.PROCESS_EXECUTE] is False
    assert state["allowed_roots"] == [str(tmp_path.resolve())]


def test_sem_terminal_interativo_nao_concede_acesso(tmp_path, monkeypatch):
    policy = isolated_policy(tmp_path, monkeypatch)
    monkeypatch.setattr(
        "src.ui.consent.sys.stdin", SimpleNamespace(isatty=lambda: False)
    )

    accepted = run_onboarding(policy)

    assert accepted is False
    assert policy.store.load()["onboarding_completed"] is False
    assert all(not allowed for allowed in policy.store.load()["permissions"].values())
