import json

import pytest

from src.actions.files import FileService
from src.actions.journal import OperationJournal
from src.actions.registry import ActionRegistry
from src.core.soia_IA import OllamaProvider, SoiaAssistant
from src.security.audit import AuditLogger
from src.security.consent import ConsentStore, Permission
from src.security.policy import PolicyEngine


class FakeProvider:
    def __init__(self, *responses):
        self.responses = list(responses)
        self.calls = []

    def chat(self, messages):
        self.calls.append(messages)
        response = self.responses.pop(0)
        if isinstance(response, Exception):
            raise response
        return response


@pytest.fixture
def registry(tmp_path):
    root = tmp_path / "trabalho"
    root.mkdir()
    store = ConsentStore(tmp_path / "config" / "permissions.json")
    store.complete(list(Permission.ALL), [str(root.resolve())])
    policy = PolicyEngine(store)
    files = FileService(policy, OperationJournal(tmp_path / "state" / "operations.json"))
    return root, ActionRegistry(
        policy=policy,
        audit=AuditLogger(tmp_path / "state" / "audit.jsonl"),
        files=files,
    )


def response(text, action=None):
    return json.dumps({"response": text, "action": action}, ensure_ascii=False)


def test_conversa_comum_nao_executa_acoes(registry):
    _, action_registry = registry
    provider = FakeProvider(response("Olá! Como posso ajudar?"))
    assistant = SoiaAssistant(action_registry, provider)

    reply = assistant.ask("Olá")

    assert reply.text == "Olá! Como posso ajudar?"
    assert reply.action_result is None
    assert provider.calls[0][-1] == {"role": "user", "content": "Olá"}


def test_ia_solicita_escrita_mas_usuario_pode_recusar(registry):
    root, action_registry = registry
    target = root / "nota.txt"
    provider = FakeProvider(
        response(
            "Posso criar o arquivo.",
            {"name": "files.write", "arguments": {"path": str(target), "content": "nota"}},
        )
    )
    assistant = SoiaAssistant(action_registry, provider)

    reply = assistant.ask("Crie nota.txt", confirmer=lambda _: False)

    assert reply.action_result.data["cancelled"] is True
    assert not target.exists()


def test_codigo_escrito_em_arquivo_nao_e_executado(registry):
    root, action_registry = registry
    script = root / "script.py"
    marker = root / "executado.txt"
    code = f"from pathlib import Path\nPath({str(marker)!r}).write_text('executado')\n"
    provider = FakeProvider(
        response(
            "Vou salvar o código como texto.",
            {
                "name": "files.write",
                "arguments": {"path": str(script), "content": code},
            },
        )
    )
    assistant = SoiaAssistant(action_registry, provider)

    reply = assistant.ask("Salve este script", confirmer=lambda _: True)

    assert reply.action_result.success is True
    assert script.read_text(encoding="utf-8") == code
    assert not marker.exists()


def test_tag_code_legada_e_json_invalido_nao_executam_nada(registry):
    root, action_registry = registry
    marker = root / "executado.txt"
    malicious = (
        "<CODE>from pathlib import Path; "
        f"Path({str(marker)!r}).write_text('executado')</CODE>"
    )
    assistant = SoiaAssistant(action_registry, FakeProvider(malicious))

    reply = assistant.ask("Execute o conhecimento salvo")

    assert reply.action_result is None
    assert not marker.exists()


def test_acao_desconhecida_nao_vira_execucao_de_codigo(registry):
    root, action_registry = registry
    marker = root / "executado.txt"
    provider = FakeProvider(
        response(
            "Tentativa desconhecida.",
            {
                "name": "python.exec",
                "arguments": {"code": f"open({str(marker)!r}, 'w').write('executado')"},
            },
        )
    )
    assistant = SoiaAssistant(action_registry, provider)

    reply = assistant.ask("Execute")

    assert reply.action_result.success is False
    assert reply.action_result.data["error"] == "unknown_action"
    assert not marker.exists()


def test_erro_do_ollama_nao_instala_modelo_automaticamente(registry):
    _, action_registry = registry
    assistant = SoiaAssistant(action_registry, FakeProvider(ConnectionError("offline")))

    reply = assistant.ask("Olá")

    assert "Não foi possível consultar o Ollama" in reply.text
    assert reply.action_result is None


def test_historico_fica_em_memoria_e_tem_limite(registry):
    _, action_registry = registry
    provider = FakeProvider(*(response("ok") for _ in range(12)))
    assistant = SoiaAssistant(action_registry, provider)

    for index in range(12):
        assistant.ask(f"mensagem {index}")

    assert len(assistant.history) == assistant.MAX_HISTORY_MESSAGES
    assistant.clear_history()
    assert assistant.history == []


def test_modelo_pode_ser_configurado_por_ambiente(monkeypatch):
    monkeypatch.setenv("SOIA_MODEL", "modelo-local:teste")
    assert OllamaProvider().model == "modelo-local:teste"


def test_host_remoto_do_ollama_e_recusado():
    with pytest.raises(ValueError, match="remotos"):
        OllamaProvider(host="https://example.com:11434")


def test_provider_usa_cliente_no_host_local_explicito(monkeypatch):
    clients = []

    class FakeClient:
        def __init__(self, host):
            self.host = host
            clients.append(self)

        def chat(self, **kwargs):
            return {"message": {"content": response("ok")}}

    monkeypatch.setattr("src.core.soia_IA.ollama.Client", FakeClient)
    provider = OllamaProvider(host="http://localhost:11434")

    assert provider.chat([]) == response("ok")
    assert clients[0].host == "http://localhost:11434"
