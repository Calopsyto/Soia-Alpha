import pytest

from src.actions.apps import AppService
from src.security.consent import ConsentStore, Permission
from src.security.policy import AccessDenied, PolicyEngine


@pytest.fixture
def apps(tmp_path, monkeypatch):
    root = tmp_path / "trabalho"
    root.mkdir()
    store = ConsentStore(tmp_path / "config" / "permissions.json")
    store.complete(
        [Permission.APPS_OPEN, Permission.FILES_READ], [str(root.resolve())]
    )
    monkeypatch.setattr("src.actions.apps.shutil.which", lambda name: f"/usr/bin/{name}")
    return root, AppService(PolicyEngine(store))


def test_url_valida_esquema_e_credenciais(apps):
    _, service = apps

    for url in ("file:///etc/passwd", "https://user:senha@example.com", "javascript:alert(1)"):
        with pytest.raises((ValueError, AccessDenied)):
            service.open_url(url)


def test_dry_run_nao_abre_url(apps, monkeypatch):
    _, service = apps
    started = []
    monkeypatch.setattr(service, "_start", lambda argv: started.append(argv))

    result = service.open_url("https://example.com", dry_run=True)

    assert result.data["dry_run"] is True
    assert started == []


def test_abre_url_com_xdg_open_sem_shell(apps, monkeypatch):
    _, service = apps
    started = []
    monkeypatch.setattr(service, "_start", lambda argv: started.append(argv) or 123)

    result = service.open_url("https://example.com")

    assert result.data["pid"] == 123
    assert started == [["/usr/bin/xdg-open", "https://example.com"]]


def test_arquivo_precisa_estar_em_pasta_autorizada(apps, tmp_path):
    root, service = apps
    allowed = root / "nota.txt"
    allowed.write_text("nota", encoding="utf-8")
    outside = tmp_path / "fora.txt"
    outside.write_text("fora", encoding="utf-8")

    assert service.open_file(str(allowed), dry_run=True).success is True
    with pytest.raises(AccessDenied):
        service.open_file(str(outside), dry_run=True)


def test_aplicativo_nao_aceita_caminho_ou_argumentos(apps):
    _, service = apps

    for application in ("/usr/bin/firefox", "firefox --private", "sudo"):
        with pytest.raises((ValueError, AccessDenied)):
            service.launch(application)
