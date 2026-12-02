"""Registro fechado de ações que podem ser solicitadas pela CLI ou pela IA."""

from __future__ import annotations

import copy
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable
from urllib.parse import urlsplit

from src.actions.apps import AppService
from src.actions.files import FileService
from src.actions.system import SystemService
from src.actions.terminal import TerminalService
from src.actions.types import ActionResult
from src.security.audit import AuditLogger
from src.security.consent import Permission
from src.security.policy import AccessDenied, PolicyEngine


Handler = Callable[[dict[str, Any], str, bool], ActionResult]
Preview = Callable[[dict[str, Any], str], str]
Confirmer = Callable[[str], bool]


@dataclass(frozen=True)
class ActionDefinition:
    name: str
    description: str
    permissions: tuple[str, ...]
    parameters: dict[str, Any]
    handler: Handler
    preview: Preview | None = None
    mutating: bool = False
    supports_dry_run: bool = False
    assistant_allowed: bool = True


class ActionRegistry:
    def __init__(
        self,
        policy: PolicyEngine | None = None,
        audit: AuditLogger | None = None,
        files: FileService | None = None,
        terminal: TerminalService | None = None,
        system: SystemService | None = None,
        apps: AppService | None = None,
    ) -> None:
        self.policy = policy or PolicyEngine()
        self.audit = audit or AuditLogger()
        self.files = files or FileService(self.policy)
        self.terminal = terminal or TerminalService(self.policy)
        self.system = system or SystemService(self.policy)
        self.apps = apps or AppService(self.policy)
        self._actions: dict[str, ActionDefinition] = {}
        self._register_defaults()

    @staticmethod
    def _object(
        properties: dict[str, Any], required: list[str] | None = None
    ) -> dict[str, Any]:
        return {
            "type": "object",
            "properties": properties,
            "required": required or [],
            "additionalProperties": False,
        }

    def _add(self, definition: ActionDefinition) -> None:
        if definition.name in self._actions:
            raise ValueError(f"Ação duplicada: {definition.name}")
        self._actions[definition.name] = definition

    def _register_defaults(self) -> None:
        string = {"type": "string"}
        self._add(
            ActionDefinition(
                "system.snapshot",
                "Consultar CPU, memória, discos, rede e informações básicas do sistema.",
                (Permission.SYSTEM_READ,),
                self._object({}),
                lambda a, i, d: self.system.snapshot(),
            )
        )
        self._add(
            ActionDefinition(
                "system.processes",
                "Listar os processos com maior uso de memória, sem argumentos de linha de comando.",
                (Permission.SYSTEM_READ,),
                self._object({"limit": {"type": "integer", "minimum": 1, "maximum": 30}}),
                lambda a, i, d: self.system.top_processes(**a),
            )
        )
        self._add(
            ActionDefinition(
                "files.list",
                "Listar arquivos e pastas de um diretório autorizado.",
                (Permission.FILES_READ,),
                self._object({"path": string, "limit": {"type": "integer", "minimum": 1, "maximum": 500}}),
                lambda a, i, d: self.files.list_directory(**a),
            )
        )
        self._add(
            ActionDefinition(
                "files.search",
                "Pesquisar arquivos por nome ou padrão dentro de uma pasta autorizada.",
                (Permission.FILES_READ,),
                self._object(
                    {
                        "query": {"type": "string", "minLength": 1, "maxLength": 200},
                        "path": string,
                        "max_results": {"type": "integer", "minimum": 1, "maximum": 200},
                        "max_scan": {"type": "integer", "minimum": 1, "maximum": 50_000},
                    },
                    ["query"],
                ),
                lambda a, i, d: self.files.search_files(**a),
            )
        )
        self._add(
            ActionDefinition(
                "files.search_content",
                "Pesquisar texto em arquivos legíveis e retornar apenas as linhas correspondentes.",
                (Permission.FILES_READ,),
                self._object(
                    {
                        "query": {"type": "string", "minLength": 1, "maxLength": 200},
                        "path": string,
                        "max_results": {"type": "integer", "minimum": 1, "maximum": 200},
                        "max_file_size": {"type": "integer", "minimum": 1, "maximum": 1_000_000},
                        "max_scan": {"type": "integer", "minimum": 1, "maximum": 50_000},
                    },
                    ["query"],
                ),
                lambda a, i, d: self.files.search_content(**a),
            )
        )
        self._add(
            ActionDefinition(
                "files.read",
                "Ler um arquivo de texto autorizado com limite de tamanho.",
                (Permission.FILES_READ,),
                self._object(
                    {
                        "path": {"type": "string", "minLength": 1},
                        "max_bytes": {"type": "integer", "minimum": 1, "maximum": 1_000_000},
                    },
                    ["path"],
                ),
                lambda a, i, d: self.files.read_file(**a),
            )
        )
        self._add(
            ActionDefinition(
                "files.write",
                "Criar ou substituir um arquivo de texto após mostrar uma prévia e obter confirmação.",
                (Permission.FILES_WRITE,),
                self._object(
                    {
                        "path": {"type": "string", "minLength": 1},
                        "content": {"type": "string", "maxLength": 1_000_000},
                        "overwrite": {"type": "boolean"},
                    },
                    ["path", "content"],
                ),
                lambda a, i, d: self.files.write_file(**a, dry_run=d),
                lambda a, i: self.files.preview_write(**a),
                mutating=True,
                supports_dry_run=True,
            )
        )
        self._add(
            ActionDefinition(
                "files.mkdir",
                "Criar uma pasta dentro de um diretório autorizado.",
                (Permission.FILES_WRITE,),
                self._object({"path": {"type": "string", "minLength": 1}}, ["path"]),
                lambda a, i, d: self.files.create_directory(**a, dry_run=d),
                lambda a, i: self.files.create_directory(**a, dry_run=True).message,
                mutating=True,
                supports_dry_run=True,
            )
        )
        self._add(
            ActionDefinition(
                "files.move",
                "Mover um arquivo ou pasta para outro caminho autorizado, sem substituir destinos.",
                (Permission.FILES_WRITE,),
                self._object(
                    {
                        "source": {"type": "string", "minLength": 1},
                        "destination": {"type": "string", "minLength": 1},
                    },
                    ["source", "destination"],
                ),
                lambda a, i, d: self.files.move_path(**a, dry_run=d),
                lambda a, i: self.files.move_path(**a, dry_run=True).message,
                mutating=True,
                supports_dry_run=True,
            )
        )
        self._add(
            ActionDefinition(
                "files.organize",
                "Organizar os arquivos do primeiro nível de uma pasta em categorias por extensão.",
                (Permission.FILES_WRITE,),
                self._object({"path": string}),
                lambda a, i, d: self.files.organize_directory(**a, dry_run=d),
                lambda a, i: self._organization_preview(a),
                mutating=True,
                supports_dry_run=True,
            )
        )
        self._add(
            ActionDefinition(
                "terminal.run",
                "Solicitar um comando sem shell. Comandos propostos pela IA têm lista restrita.",
                (Permission.PROCESS_EXECUTE,),
                self._object(
                    {
                        "argv": {
                            "type": "array",
                            "items": {"type": "string"},
                            "minItems": 1,
                            "maxItems": 32,
                        },
                        "cwd": string,
                        "timeout": {"type": "number", "minimum": 0.1, "maximum": 300},
                    },
                    ["argv"],
                ),
                lambda a, i, d: self.terminal.run(**a, dry_run=d, initiator=i),
                lambda a, i: self.terminal.preview(**a, initiator=i),
                mutating=True,
                supports_dry_run=True,
            )
        )
        self._add(
            ActionDefinition(
                "apps.open_url",
                "Abrir uma URL HTTP ou HTTPS no navegador padrão após confirmação.",
                (Permission.APPS_OPEN,),
                self._object({"url": {"type": "string", "minLength": 1, "maxLength": 2048}}, ["url"]),
                lambda a, i, d: self.apps.open_url(**a, dry_run=d),
                lambda a, i: self.apps.open_url(**a, dry_run=True).message,
                mutating=True,
                supports_dry_run=True,
            )
        )
        self._add(
            ActionDefinition(
                "apps.open_file",
                "Abrir um arquivo autorizado no aplicativo padrão após confirmação.",
                (Permission.APPS_OPEN, Permission.FILES_READ),
                self._object({"path": {"type": "string", "minLength": 1}}, ["path"]),
                lambda a, i, d: self.apps.open_file(**a, dry_run=d),
                lambda a, i: self.apps.open_file(**a, dry_run=True).message,
                mutating=True,
                supports_dry_run=True,
            )
        )
        self._add(
            ActionDefinition(
                "apps.launch",
                "Iniciar um aplicativo pelo nome, sem argumentos, após confirmação.",
                (Permission.APPS_OPEN,),
                self._object({"application": {"type": "string", "minLength": 1, "maxLength": 100}}, ["application"]),
                lambda a, i, d: self.apps.launch(**a, dry_run=d),
                lambda a, i: self.apps.launch(**a, dry_run=True).message,
                mutating=True,
                supports_dry_run=True,
            )
        )
        self._add(
            ActionDefinition(
                "files.undo",
                "Desfazer a última operação de arquivos compatível.",
                (Permission.FILES_WRITE,),
                self._object({}),
                lambda a, i, d: self.files.undo_last(dry_run=d),
                lambda a, i: self.files.undo_last(dry_run=True).message,
                mutating=True,
                supports_dry_run=True,
                assistant_allowed=False,
            )
        )

    def _organization_preview(self, arguments: dict[str, Any]) -> str:
        result = self.files.organize_directory(**arguments, dry_run=True)
        moves = result.data.get("moves", [])
        lines = [result.message]
        lines.extend(f"{item['source']} → {item['destination']}" for item in moves[:30])
        if len(moves) > 30:
            lines.append(f"... e mais {len(moves) - 30} movimentação(ões).")
        return "\n".join(lines)

    @staticmethod
    def _matches_type(value: Any, expected: str) -> bool:
        if expected == "string":
            return isinstance(value, str)
        if expected == "integer":
            return isinstance(value, int) and not isinstance(value, bool)
        if expected == "number":
            return isinstance(value, (int, float)) and not isinstance(value, bool)
        if expected == "boolean":
            return isinstance(value, bool)
        if expected == "array":
            return isinstance(value, list)
        return False

    def _validate_arguments(
        self, definition: ActionDefinition, arguments: dict[str, Any]
    ) -> dict[str, Any]:
        if not isinstance(arguments, dict):
            raise ValueError("Os argumentos da ação devem ser um objeto JSON.")
        schema = definition.parameters
        properties = schema["properties"]
        unknown = set(arguments).difference(properties)
        if unknown:
            raise ValueError(f"Argumentos desconhecidos: {', '.join(sorted(unknown))}")
        missing = [key for key in schema["required"] if key not in arguments]
        if missing:
            raise ValueError(f"Argumentos obrigatórios ausentes: {', '.join(missing)}")

        for key, value in arguments.items():
            rules = properties[key]
            if not self._matches_type(value, rules["type"]):
                raise ValueError(f"O argumento '{key}' deve ser do tipo {rules['type']}.")
            if isinstance(value, str):
                if len(value) < rules.get("minLength", 0) or len(value) > rules.get("maxLength", 10_000):
                    raise ValueError(f"O tamanho do argumento '{key}' está fora do limite.")
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                if value < rules.get("minimum", value) or value > rules.get("maximum", value):
                    raise ValueError(f"O valor de '{key}' está fora do limite.")
            if isinstance(value, list):
                if len(value) < rules.get("minItems", 0) or len(value) > rules.get("maxItems", 1000):
                    raise ValueError(f"A quantidade de itens em '{key}' está fora do limite.")
                item_rules = rules.get("items")
                if item_rules and any(
                    not self._matches_type(item, item_rules["type"]) for item in value
                ):
                    raise ValueError(f"Os itens de '{key}' têm um tipo inválido.")
        return dict(arguments)

    def assistant_schema(self) -> list[dict[str, Any]]:
        return copy.deepcopy(
            [
                {
                    "name": action.name,
                    "description": action.description,
                    "parameters": action.parameters,
                    "requires_confirmation": action.mutating,
                }
                for action in self._actions.values()
                if action.assistant_allowed
            ]
        )

    def assistant_prompt(self) -> str:
        return json.dumps(self.assistant_schema(), ensure_ascii=False)

    def _audit_arguments(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        safe = dict(arguments)
        if name == "terminal.run" and isinstance(safe.get("argv"), list):
            argv = safe["argv"]
            safe["argv"] = [Path(argv[0]).name] if argv else []
            safe["argument_count"] = len(argv)
        elif name == "apps.open_url" and isinstance(safe.get("url"), str):
            parsed = urlsplit(safe["url"])
            safe["url"] = f"{parsed.scheme}://{parsed.hostname or ''}"
        return safe

    def execute(
        self,
        name: str,
        arguments: dict[str, Any] | None = None,
        *,
        initiator: str = "user",
        dry_run: bool = False,
        confirmer: Confirmer | None = None,
    ) -> ActionResult:
        arguments = {} if arguments is None else arguments
        if not isinstance(name, str):
            return ActionResult(False, "O nome da ação deve ser um texto.", {"error": "invalid_action"})
        action = self._actions.get(name)
        if not action:
            self.audit.record(name[:100], "denied", details={"reason": "unknown_action"})
            return ActionResult(False, f"Ação desconhecida: {name}", {"error": "unknown_action"})
        if initiator not in {"user", "assistant"}:
            return ActionResult(False, "Origem da ação inválida.", {"error": "invalid_initiator"})
        if initiator == "assistant" and not action.assistant_allowed:
            self.audit.record(name, "denied", permission=action.permissions[0])
            return ActionResult(False, "Essa ação só pode ser iniciada diretamente pelo usuário.")

        audit_details = {
            "arguments": self._audit_arguments(name, arguments),
            "initiator": initiator,
            "dry_run": dry_run,
        }
        try:
            for permission in action.permissions:
                self.policy.require(permission)
            validated = self._validate_arguments(action, arguments)
            if dry_run and action.supports_dry_run:
                result = action.handler(validated, initiator, True)
                self.audit.record(name, "dry_run", permission=action.permissions[0], details=audit_details)
                return result
            if action.mutating:
                preview = action.preview(validated, initiator) if action.preview else name
                if not confirmer or confirmer(preview) is not True:
                    self.audit.record(name, "cancelled", permission=action.permissions[0], details=audit_details)
                    return ActionResult(
                        False,
                        "Ação cancelada; nenhuma alteração foi executada.",
                        {"cancelled": True, "preview": preview},
                    )
            result = action.handler(validated, initiator, dry_run)
            outcome = "success" if result.success else "failed"
            self.audit.record(name, outcome, permission=action.permissions[0], details=audit_details)
            return result
        except AccessDenied as error:
            self.audit.record(name, "denied", permission=action.permissions[0], details=audit_details)
            return ActionResult(False, str(error), {"error": "access_denied"})
        except (OSError, ValueError, TypeError, KeyError) as error:
            self.audit.record(name, "error", permission=action.permissions[0], details=audit_details)
            return ActionResult(False, str(error), {"error": type(error).__name__})
