import stat

import pytest

from src.security.audit import AuditLogger
from src.security.consent import ConsentStore, Permission
from src.security.policy import AccessDenied, PolicyEngine


@pytest.fixture
def consent_store(tmp_path):
    return ConsentStore(tmp_path / "config" / "permissions.json")


def test_permissoes_comecam_negadas(consent_store):
    state = consent_store.load()

    assert state["onboarding_completed"] is False
    assert all(not allowed for allowed in state["permissions"].values())
    assert state["allowed_roots"] == []


def test_consentimento_e_revogacao_sao_persistidos(consent_store, tmp_path):
    root = tmp_path / "trabalho"
    root.mkdir()
    consent_store.complete(
        [Permission.FILES_READ, Permission.FILES_WRITE], [str(root)]
    )

    loaded = consent_store.load()
    assert loaded["permissions"][Permission.FILES_READ] is True
    assert loaded["permissions"][Permission.PROCESS_EXECUTE] is False
    assert loaded["allowed_roots"] == [str(root)]
    assert stat.S_IMODE(consent_store.path.stat().st_mode) == 0o600

    revoked = consent_store.revoke_all()
    assert revoked["onboarding_completed"] is True
    assert revoked["allowed_roots"] == []
    assert all(not allowed for allowed in revoked["permissions"].values())


def test_arquivo_corrompido_nao_concede_acesso(consent_store):
    consent_store.path.parent.mkdir(parents=True)
    consent_store.path.write_text("json inválido", encoding="utf-8")

    state = consent_store.load()
    assert all(not allowed for allowed in state["permissions"].values())


def test_policy_bloqueia_sem_permissao_e_fora_das_raizes(consent_store, tmp_path):
    root = tmp_path / "trabalho"
    root.mkdir()
    allowed_file = root / "nota.txt"
    allowed_file.write_text("ok", encoding="utf-8")
    outside_file = tmp_path / "fora.txt"
    outside_file.write_text("fora", encoding="utf-8")
    policy = PolicyEngine(consent_store)

    with pytest.raises(AccessDenied, match="Permissão necessária"):
        policy.resolve_path(allowed_file, Permission.FILES_READ)

    consent_store.complete([Permission.FILES_READ], [str(root)])
    assert policy.resolve_path(allowed_file, Permission.FILES_READ) == allowed_file

    with pytest.raises(AccessDenied, match="fora das pastas autorizadas"):
        policy.resolve_path(outside_file, Permission.FILES_READ)


def test_policy_bloqueia_arquivos_sensiveis_e_raiz_do_sistema(consent_store, tmp_path):
    root = tmp_path / "trabalho"
    root.mkdir()
    secret = root / ".env"
    secret.write_text("nao-ler", encoding="utf-8")
    consent_store.complete([Permission.FILES_READ], [str(root)])
    policy = PolicyEngine(consent_store)

    with pytest.raises(AccessDenied, match="protegido"):
        policy.resolve_path(secret, Permission.FILES_READ)
    with pytest.raises(AccessDenied, match="raiz do sistema"):
        policy.add_root("/")


def test_policy_impede_escape_por_symlink(consent_store, tmp_path):
    root = tmp_path / "trabalho"
    root.mkdir()
    outside = tmp_path / "privado"
    outside.mkdir()
    secret = outside / "segredo.txt"
    secret.write_text("segredo", encoding="utf-8")
    (root / "atalho").symlink_to(outside, target_is_directory=True)
    consent_store.complete([Permission.FILES_READ], [str(root)])
    policy = PolicyEngine(consent_store)

    with pytest.raises(AccessDenied, match="fora das pastas autorizadas"):
        policy.resolve_path(root / "atalho" / "segredo.txt", Permission.FILES_READ)


def test_policy_permite_novo_arquivo_em_pasta_autorizada(consent_store, tmp_path):
    root = tmp_path / "trabalho"
    root.mkdir()
    consent_store.complete([Permission.FILES_WRITE], [str(root)])
    policy = PolicyEngine(consent_store)

    new_file = policy.resolve_path(
        root / "novo" / "arquivo.txt", Permission.FILES_WRITE
    )
    assert new_file == root / "novo" / "arquivo.txt"


def test_auditoria_redige_conteudo_e_limita_historico(tmp_path):
    path = tmp_path / "state" / "audit.jsonl"
    logger = AuditLogger(path)
    logger.record(
        "files.write",
        "success",
        permission=Permission.FILES_WRITE,
        details={"path": "/tmp/nota.txt", "content": "valor-secreto", "token": "abc"},
    )
    logger.record("files.read", "denied")

    events = logger.recent(1)
    assert len(events) == 1
    all_events = logger.recent(10)
    assert all_events[0]["details"]["content"] == "<redacted>"
    assert all_events[0]["details"]["token"] == "<redacted>"
    assert "valor-secreto" not in path.read_text(encoding="utf-8")
    assert all_events[1]["outcome"] == "denied"
