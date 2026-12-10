"""Rutas de Configuracion del motor (prompts, skills, plantilla) y de quitar un proyecto del registro."""
import json
from pathlib import Path
import shutil
import time

from fastapi import APIRouter, Request

from factory_core.storage import atomic_write
from . import motor_config
from .markdown import MarkdownError

router = APIRouter()


def repository_root(request: Request):
    return request.app.state.engine.parent


@router.get("/api/motor/lista")
def motor_list(request: Request):
    return motor_config.listing(repository_root(request))


@router.get("/api/motor/leer")
def motor_read(request: Request, tipo: str = "", rel: str = ""):
    return motor_config.read(repository_root(request), tipo, rel)


@router.get("/api/motor/replica")
def motor_replica(request: Request):
    registry = request.app.state.registry
    root = repository_root(request)
    return [dict(proyecto=name, ficheros=motor_config.replica_state(root, Path(home)))
            for name, home in registry.entries().items() if Path(home).exists()]


@router.post("/api/motor/guardar")
def motor_save(request: Request):
    return motor_config.save(repository_root(request), request.state.body)


@router.post("/api/motor/replicar")
def motor_replicate(request: Request):
    body = request.state.body
    project = request.app.state.registry.project(body.get("project"))
    return motor_config.replicate(repository_root(request), project.home, body)


@router.post("/api/projects/quitar")
def remove_project(request: Request):
    body = request.state.body
    registry = request.app.state.registry
    name = str(body.get("name") or "")
    entries = registry.entries()
    if name not in entries:
        raise MarkdownError(404, "Proyecto no registrado")
    if body.get("confirmar") is not True:
        raise MarkdownError(400, "Falta la confirmacion")
    state_file = registry.project(name).home / ".factory" / "state.json"
    if state_file.exists():
        try:
            state = json.loads(state_file.read_bytes().decode("utf-8-sig") or "null")
        except ValueError:
            raise MarkdownError(503, "state.json no valido: no se puede comprobar si el motor trabaja en este proyecto") from None
        if (isinstance(state, dict) and state.get("status")
                and state["status"] not in ("pausada", "interrumpida")):
            raise MarkdownError(409, "El motor esta trabajando en este proyecto: espera o pausalo antes de quitarlo")
    copy = f"{registry.path}.bak-{int(time.time() * 1000)}"
    shutil.copyfile(registry.path, copy)
    folder = entries[name]
    remaining = {key: value for key, value in entries.items() if key != name}
    atomic_write(registry.path, json.dumps(remaining, indent=2, ensure_ascii=False).encode("utf-8"))
    return dict(ok=True, nombre=name, carpeta=folder, copiaRegistro=copy)
