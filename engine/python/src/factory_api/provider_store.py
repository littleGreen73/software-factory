import base64
import copy
import re
from pathlib import Path

from factory_core.provider_registry import ENV
from factory_core.providers import ProviderConfig
from factory_core.storage import file_lock, read_json, write_json
from factory_p0.dpapi import PROTECTION, protect, unprotect
from .markdown import MarkdownError, linked, local_factory

INTEGRATED = ["claude", "copilot", "codex"]
ADAPTERS = [*INTEGRATED, "openai-api", "anthropic-api", "gemini-api", "deepseek-api", "ollama"]
NAME = re.compile(r"[a-z][a-z0-9_-]{1,23}")


def protected(value) -> bool:
    if not isinstance(value, dict) or set(value) - {"protection", "data", "hint"}:
        return False
    try:
        return (value.get("protection") == PROTECTION
                and isinstance(value.get("data"), str)
                and bool(base64.b64decode(value["data"], validate=True))
                and isinstance(value.get("hint", ""), str)
                and len(value.get("hint", "")) <= 4)
    except ValueError:
        return False


def validate_entry(entry):
    if not isinstance(entry, dict) or set(entry) - {"adaptador", "modelo", "env"}:
        raise ValueError("Formato de proveedor no valido")
    environment = entry.get("env", {})
    if not isinstance(environment, dict) or len(environment) > 12:
        raise ValueError("Variables de proveedor no validas")
    for value in environment.values():
        if not (isinstance(value, str) and value and not any(c in value for c in "\r\n\0")
                and len(value.encode("utf-16-le")) // 2 <= 4000) and not protected(value):
            raise ValueError("Credencial no valida")
    ProviderConfig(kind=entry.get("adaptador"), model=entry.get("modelo") or "unconfigured",
                   environment={key: {} for key in environment})


class ProviderStore:
    def __init__(self, engine: Path):
        self.engine = engine
        self.path = engine / "providers.json"

    def load(self) -> dict:
        if linked(self.path):
            raise MarkdownError(409, "El registro de proveedores no puede ser un enlace")
        try:
            if not self.path.exists():
                return {}
            if self.path.stat().st_size > 1_000_000:
                raise ValueError("Registro demasiado grande")
            registry = read_json(self.path)
            if not isinstance(registry, dict) or len(registry) > 20:
                raise ValueError("Registro no valido")
            for name, entry in registry.items():
                if not NAME.fullmatch(name) or name in ADAPTERS:
                    raise ValueError("Alias no valido")
                validate_entry(entry)
            return registry
        except (OSError, ValueError, UnicodeError):
            raise MarkdownError(503, "Registro de proveedores no valido; se conserva sin cambios") from None

    def listing(self):
        return [dict(nombre=name, adaptador=entry["adaptador"], modelo=entry.get("modelo", ""),
                     env=[dict(nombre=key, puesta=True, valor="", protegida=protected(value),
                               fin=(value.get("hint", "") if protected(value) else value[-4:])
                               if not re.search("URL|HOST|ENDPOINT", key) else "")
                          for key, value in entry.get("env", {}).items()])
                for name, entry in self.load().items()]

    def write(self, registry, expected: bytes | None):
        secured = copy.deepcopy(registry)
        for entry in secured.values():
            for key, value in entry.get("env", {}).items():
                if isinstance(value, str):
                    entry["env"][key] = protect(value, key)
        # A plaintext legacy registry must not be copied to a .previous backup.
        if linked(self.path):
            raise MarkdownError(409, "El registro de proveedores no puede ser un enlace")
        current = self.path.read_bytes() if self.path.exists() else None
        if current != expected:
            raise MarkdownError(409, "El registro de proveedores cambio durante el guardado; revisalo de nuevo")
        write_json(self.path, secured)

    def mutate(self, operation: str, body: dict):
        lock = local_factory(self.engine) / "providers.lock"
        if linked(lock):
            raise MarkdownError(409, "El bloqueo de proveedores no puede ser un enlace")
        with file_lock(lock):
            if linked(self.path):
                raise MarkdownError(409, "El registro de proveedores no puede ser un enlace")
            if self.path.exists() and self.path.stat().st_size > 1_000_000:
                raise MarkdownError(503, "Registro de proveedores demasiado grande; se conserva sin cambios")
            before = self.path.read_bytes() if self.path.exists() else None
            registry = self.load()
            if operation == "guardar":
                name = body.get("nombre")
                if not isinstance(name, str) or not NAME.fullmatch(name.strip().lower()):
                    raise MarkdownError(400, "Nombre de proveedor no valido (2-24 caracteres)")
                name = name.strip().lower()
                if name in ADAPTERS or body.get("adaptador") not in ADAPTERS:
                    raise MarkdownError(400, "Alias reservado o adaptador no valido")
                if name not in registry and len(registry) >= 20:
                    raise MarkdownError(400, "Demasiados proveedores")
                model, variables = body.get("modelo", ""), body.get("env", [])
                if not isinstance(model, str) or len(model) > 120 or not isinstance(variables, list) or len(variables) > 12:
                    raise MarkdownError(400, "Modelo o variables no validos")
                previous = registry.get(name, {}).get("env", {})
                environment = {}
                for variable in variables:
                    if not isinstance(variable, dict) or set(variable) != {"nombre", "valor"}:
                        raise MarkdownError(400, "Variable no valida")
                    key, value = variable["nombre"], variable["valor"]
                    if not isinstance(key, str) or not isinstance(value, str):
                        raise MarkdownError(400, "Variable no valida")
                    key = key.strip()
                    if key in environment:
                        raise MarkdownError(400, "Variable duplicada")
                    environment[key] = value or previous.get(key)
                entry = dict(adaptador=body["adaptador"], modelo=model.strip(), env=environment)
                try:
                    validate_entry(entry)
                    key, endpoint = ENV.get(entry["adaptador"], ("", ""))
                    if entry["adaptador"] != "ollama" and key and not environment.get(key):
                        raise ValueError("Falta credencial requerida")
                    value = environment.get(endpoint)
                    if value:
                        value = unprotect(value) if protected(value) else value
                        ProviderConfig(kind=entry["adaptador"], model=entry["modelo"] or "unconfigured",
                                       endpoint=value)
                except (ValueError, UnicodeError):
                    raise MarkdownError(400, "Modelo, credenciales o endpoint de proveedor no validos") from None
                registry[name] = entry
                result = dict(nombre=name)
            elif operation == "borrar":
                name = body.get("nombre")
                if not isinstance(name, str) or name not in registry:
                    raise MarkdownError(400, "No existe ese proveedor")
                del registry[name]
                result = dict(ok=True)
            elif operation == "proteger":
                result = dict(ok=True, proveedores=len(registry))
            else:
                raise MarkdownError(400, "Operacion de proveedor no valida")
            self.write(registry, before)
            return result
