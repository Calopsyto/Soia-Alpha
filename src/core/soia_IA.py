"""Assistente local que propõe ações estruturadas, sem executar código gerado."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from typing import Any, Callable
from urllib.parse import urlsplit

import ollama

from src.actions.registry import ActionRegistry
from src.actions.types import ActionResult


@dataclass
class AssistantReply:
    text: str
    action_result: ActionResult | None = None


class OllamaProvider:
    def __init__(self, model: str | None = None, host: str | None = None) -> None:
        self.model = model or os.environ.get("SOIA_MODEL", "llama3.1:8b")
        self.host = host or os.environ.get("SOIA_OLLAMA_HOST", "http://127.0.0.1:11434")
        parsed = urlsplit(self.host)
        if (
            parsed.scheme not in {"http", "https"}
            or parsed.hostname not in {"127.0.0.1", "localhost", "::1"}
            or parsed.username
            or parsed.password
        ):
            raise ValueError(
                "SOIA_OLLAMA_HOST deve usar http://127.0.0.1:11434, localhost ou [::1]. "
                "Servidores remotos são bloqueados para proteger o conteúdo das conversas."
            )
        self.client = ollama.Client(host=self.host)

    def chat(self, messages: list[dict[str, str]]) -> str:
        response = self.client.chat(
            model=self.model,
            messages=messages,
            format="json",
            options={"temperature": 0.2},
        )
        if isinstance(response, dict):
            message = response.get("message", {})
            content = message.get("content", "") if isinstance(message, dict) else ""
        else:
            message = getattr(response, "message", None)
            content = getattr(message, "content", "") if message else ""
        if not isinstance(content, str) or not content.strip():
            raise ValueError("O Ollama retornou uma resposta vazia.")
        return content


class SoiaAssistant:
    MAX_HISTORY_MESSAGES = 20

    def __init__(
        self,
        registry: ActionRegistry | None = None,
        provider: Any | None = None,
    ) -> None:
        self.registry = registry or ActionRegistry()
        self.provider = provider or OllamaProvider()
        self.history: list[dict[str, str]] = []

    def _system_prompt(self) -> str:
        state = self.registry.policy.store.load()
        permissions = [
            permission
            for permission, allowed in state["permissions"].items()
            if allowed
        ]
        roots = state["allowed_roots"]
        return f"""
Você é Soia, uma assistente pessoal técnica em português, executada localmente no Linux.
Responda de forma objetiva e útil. Você não executa código e não possui acesso direto ao computador.

RETORNE SOMENTE UM OBJETO JSON VÁLIDO, sem Markdown, usando um destes formatos:
{{"response": "texto para o usuário", "action": null}}
{{"response": "explicação curta", "action": {{"name": "nome.da.acao", "arguments": {{}}}}}}

Regras obrigatórias:
- Escolha no máximo uma ação por resposta e somente da lista abaixo.
- Nunca invente ações, argumentos, caminhos ou resultados.
- Não produza tags <CODE>, comandos Python autoexecutáveis ou instruções para contornar permissões.
- Não afirme que uma ação foi concluída; o programa informará o resultado real.
- Se faltar informação ou houver risco, faça uma pergunta e use action=null.
- Toda escrita, movimentação, abertura e comando será confirmada pelo usuário fora do modelo.
- Permissões atualmente concedidas: {json.dumps(permissions, ensure_ascii=False)}.
- Pastas autorizadas: {json.dumps(roots, ensure_ascii=False)}.
- Aplicações e Ollama são locais; não solicite envio de dados a serviços externos.

Ações disponíveis e seus schemas:
{self.registry.assistant_prompt()}
""".strip()

    @staticmethod
    def _parse_content(content: str) -> tuple[str, dict[str, Any] | None, bool]:
        try:
            payload = json.loads(content)
        except (json.JSONDecodeError, TypeError):
            return content.strip(), None, False
        if not isinstance(payload, dict) or not isinstance(payload.get("response"), str):
            return content.strip(), None, False
        action = payload.get("action")
        if action is None:
            return payload["response"].strip(), None, True
        if (
            not isinstance(action, dict)
            or not isinstance(action.get("name"), str)
            or not isinstance(action.get("arguments", {}), dict)
        ):
            return payload["response"].strip(), None, False
        return (
            payload["response"].strip(),
            {"name": action["name"], "arguments": action.get("arguments", {})},
            True,
        )

    def _remember(self, role: str, content: str) -> None:
        self.history.append({"role": role, "content": content})
        self.history = self.history[-self.MAX_HISTORY_MESSAGES :]

    def clear_history(self) -> None:
        self.history.clear()

    def ask(
        self,
        prompt: str,
        *,
        confirmer: Callable[[str], bool] | None = None,
        dry_run: bool = False,
    ) -> AssistantReply:
        if not isinstance(prompt, str) or not prompt.strip():
            return AssistantReply("Digite uma pergunta ou solicitação.")
        if len(prompt) > 32_000:
            return AssistantReply("A mensagem excede o limite de 32.000 caracteres.")

        user_prompt = prompt.strip()
        messages = [
            {"role": "system", "content": self._system_prompt()},
            *self.history,
            {"role": "user", "content": user_prompt},
        ]
        try:
            content = self.provider.chat(messages)
        except Exception as error:
            return AssistantReply(
                "Não foi possível consultar o Ollama. Verifique se ele está instalado, "
                f"se 'ollama serve' está ativo e se o modelo configurado existe. Detalhe: {error}"
            )

        text, action, valid = self._parse_content(content)
        self._remember("user", user_prompt)
        self._remember("assistant", content)
        if not valid:
            return AssistantReply(
                text or "O modelo retornou um formato inválido; nenhuma ação foi executada."
            )
        if not action:
            return AssistantReply(text)

        result = self.registry.execute(
            action["name"],
            action["arguments"],
            initiator="assistant",
            dry_run=dry_run,
            confirmer=confirmer,
        )
        return AssistantReply(text or result.message, result)


def _terminal_confirmation(preview: str) -> bool:
    print(f"\n--- PRÉVIA DA AÇÃO ---\n{preview}\n----------------------")
    answer = input("Confirmar esta ação? [s/N]: ").strip().lower()
    return answer in {"s", "sim"}


def soia_prompt(prompt: str) -> AssistantReply:
    """Compatibilidade com a entrada antiga, agora sem execução dinâmica."""
    try:
        assistant = SoiaAssistant()
    except ValueError as error:
        reply = AssistantReply(str(error))
        print(f"Soia: {reply.text}")
        return reply
    reply = assistant.ask(prompt, confirmer=_terminal_confirmation)
    print(f"Soia: {reply.text}")
    if reply.action_result:
        result = reply.action_result
        print(f"{result.message}")
        if result.data.get("stdout"):
            print(result.data["stdout"])
        if result.data.get("stderr"):
            print(result.data["stderr"])
    return reply
