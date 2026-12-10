from pathlib import Path

from factory_p0.dpapi import unprotect
from .models import Configuration
from .providers import ProviderConfig, ProviderRouter
from .storage import read_json
from .tools import READ_ROLES

KINDS = {"claude", "codex", "copilot", "openai-api", "anthropic-api",
         "gemini-api", "deepseek-api", "ollama"}
ENV = {
    "openai-api": ("OPENAI_API_KEY", "OPENAI_BASE_URL"),
    "anthropic-api": ("ANTHROPIC_API_KEY", "ANTHROPIC_BASE_URL"),
    "gemini-api": ("GEMINI_API_KEY", "GEMINI_BASE_URL"),
    "deepseek-api": ("DEEPSEEK_API_KEY", "DEEPSEEK_BASE_URL"),
    "ollama": ("OLLAMA_API_KEY", "OLLAMA_BASE_URL"),
}


def load_router(config: Configuration, role: str, registry_file: Path | None = None,
                *, enabled: bool = False) -> ProviderRouter:
    if role not in READ_ROLES:
        raise ValueError("Rol desconocido")
    settings = config.model_dump()
    custom = read_json(registry_file) if registry_file is not None and registry_file.exists() else {}
    if not isinstance(custom, dict):
        raise ValueError("Registro de proveedores no valido")
    primary = settings.get("Providers", {}).get(role, settings.get("Provider", "claude"))
    chain = [primary, *settings.get("ProviderFallback", [])]
    providers = []
    for alias in dict.fromkeys(chain):
        entry = custom.get(alias, {})
        if not isinstance(entry, dict):
            raise ValueError("Proveedor personalizado no valido")
        kind = entry.get("adaptador", alias)
        if kind not in KINDS:
            raise ValueError(f"Proveedor desconocido: {alias}")
        model = (entry.get("modelo") or settings.get("ProviderModels", {}).get(alias)
                 or settings.get("Models", {}).get(role) or settings.get("Model"))
        if not model:
            raise ValueError(f"Falta modelo explicito para {alias}/{role}")
        environment = entry.get("env", {})
        if not isinstance(environment, dict):
            raise ValueError("Variables de proveedor no validas")
        if any(not isinstance(value, dict) for value in environment.values()):
            raise ValueError("Credenciales heredadas sin DPAPI; guardalas de nuevo antes de usar Python")
        key, base = ENV.get(kind, ("", ""))
        endpoint = unprotect(environment[base]) if base in environment else None
        providers.append(ProviderConfig(
            kind=kind, model=model, alias=alias, credential=environment.get(key),
            endpoint=endpoint, environment=environment,
            timeout=settings.get("AgentTimeoutSec", 900),
        ))
    return ProviderRouter(providers, enabled=enabled)
