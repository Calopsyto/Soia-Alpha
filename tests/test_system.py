from types import SimpleNamespace

import pytest

from src.actions.system import SystemService
from src.security.consent import ConsentStore, Permission
from src.security.policy import AccessDenied, PolicyEngine


def make_service(tmp_path, allowed=True):
    store = ConsentStore(tmp_path / "config" / "permissions.json")
    store.complete([Permission.SYSTEM_READ] if allowed else [], [])
    return SystemService(PolicyEngine(store))


def test_metricas_exigem_consentimento(tmp_path):
    service = make_service(tmp_path, allowed=False)

    with pytest.raises(AccessDenied):
        service.snapshot()
    with pytest.raises(AccessDenied):
        service.top_processes()


def test_snapshot_consolida_recursos_sem_executar_comandos(tmp_path, monkeypatch):
    service = make_service(tmp_path)
    memory = SimpleNamespace(total=100, used=40, available=60, percent=40.0)
    swap = SimpleNamespace(total=20, used=5, percent=25.0)
    monkeypatch.setattr("src.actions.system.psutil.virtual_memory", lambda: memory)
    monkeypatch.setattr("src.actions.system.psutil.swap_memory", lambda: swap)
    monkeypatch.setattr("src.actions.system.psutil.disk_partitions", lambda all: [])
    monkeypatch.setattr(
        "src.actions.system.psutil.net_io_counters",
        lambda: SimpleNamespace(bytes_sent=10, bytes_recv=20),
    )
    monkeypatch.setattr("src.actions.system.psutil.boot_time", lambda: 1_700_000_000)

    result = service.snapshot()

    assert result.success is True
    assert result.data["memory"]["available"] == 60
    assert result.data["swap"]["percent"] == 25.0
    assert result.data["network"] == {"bytes_sent": 10, "bytes_recv": 20}


def test_processos_nao_expoem_linha_de_comando(tmp_path, monkeypatch):
    service = make_service(tmp_path)
    processes = [
        SimpleNamespace(
            info={
                "pid": 10,
                "name": "editor",
                "memory_percent": 5.0,
                "cpu_percent": 2.0,
                "cmdline": ["editor", "--password=segredo"],
            }
        )
    ]
    monkeypatch.setattr("src.actions.system.psutil.process_iter", lambda attrs: processes)

    result = service.top_processes()

    assert result.data["processes"] == [
        {"pid": 10, "name": "editor", "memory_percent": 5.0, "cpu_percent": 2.0}
    ]
    assert "cmdline" not in result.data["processes"][0]
