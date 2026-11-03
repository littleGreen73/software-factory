import json
import logging

from fastapi import APIRouter, Request

from factory_p0.dpapi import ProtectionError
from .markdown import MarkdownError
from .provider_store import ADAPTERS, INTEGRATED, ProviderStore

router = APIRouter()
logger = logging.getLogger(__name__)
LIMITS = ("MaxCallsPerTask", "MaxCallsPerProject", "MaxCostUSDPerTask", "MaxCostUSDPerProject", "MaxRounds")


@router.get("/api/proveedores/config")
def configuration(request: Request, project: str):
    selected = request.app.state.registry.project(project)
    config = selected.config
    return dict(proveedor=config.Provider, porRol=config.Providers, respaldo=config.ProviderFallback,
                modelosRespaldo=config.ProviderModels, modelos=config.Models,
                propios=ProviderStore(request.app.state.engine).listing(),
                adaptadores=list(ADAPTERS), integrados=list(INTEGRATED),
                limites={key: getattr(config, key) for key in LIMITS})


def mutate(request, operation, body):
    allowed = {"guardar": {"nombre", "adaptador", "modelo", "env"},
               "borrar": {"nombre"}, "proteger": set()}[operation]
    if set(body) - allowed:
        raise MarkdownError(400, "Parametros de proveedor desconocidos")
    if len(json.dumps(body, ensure_ascii=False).encode("utf-8")) > 16 * 1024:
        raise MarkdownError(413, "Solicitud de proveedor demasiado grande")
    try:
        return ProviderStore(request.app.state.engine).mutate(operation, body)
    except ProtectionError:
        logger.error("DPAPI no disponible; no se guardaron cambios de proveedores")
        raise MarkdownError(503, "Windows no pudo proteger las credenciales; no se guardaron cambios") from None
    except (OSError, TimeoutError) as error:
        logger.error("Registro de proveedores no disponible (%s)", type(error).__name__)
        raise MarkdownError(503, "Registro de proveedores no disponible; revisa permisos y bloqueos") from None


@router.post("/api/proveedores/guardar")
def save(request: Request, body: dict):
    return mutate(request, "guardar", body)


@router.post("/api/proveedores/borrar")
def delete(request: Request, body: dict):
    return mutate(request, "borrar", body)


@router.post("/api/proveedores/proteger")
def secure(request: Request, body: dict):
    return mutate(request, "proteger", body)
