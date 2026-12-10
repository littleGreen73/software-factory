import asyncio
import logging
import re
import secrets
import sqlite3
import sys
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import HTMLResponse, JSONResponse, Response
from starlette.exceptions import HTTPException

from factory_core.configuration import ConfigurationError, ProjectRegistry
from factory_core.storage import read_json
from .security import LocalSecurity
from .document_routes import router as document_routes
from .object_routes import router as object_routes
from .activity import router as activity_routes
from .state_routes import router as state_routes
from .development import router as development_routes
from .detail_routes import router as detail_routes
from .design_routes import router as design_routes
from .task_routes import router as task_routes
from .design_writes import router as design_writes
from .progress_parts import router as progress_parts
from .console_jobs import ConsoleJobs
from .console_routes import router as console_routes
from .provider_routes import router as provider_routes
from .chat_routes import router as chat_routes
from .diagnostics import router as diagnostics_routes
from .project_creation import router as project_creation_routes
from .tutorial_demo import router as tutorial_routes, TutorialDemo
from .markdown import MarkdownError
from .motor_routes import router as motor_routes

STATIC = {
    name: ("text/css" if name.endswith(".css") else "text/javascript")
    for name in (
        "factory.css", "app.js", "stages.js", "nav.js", "documentos.js", "chat-ui.js",
        "assembly.js", "design.js", "guide.js", "md.js", "ui.js", "estado.js", "nuevo.js",
        "live.js", "objetos.js", "ficha.js", "plegables.js", "consola.js", "salida.js",
        "proveedores.js", "provconfig.js", "editor.js", "ia.js", "tutorial.js", "tutorial-model.js",
        "motor-ui.js", "quitar.js", "poll.js",
    )
}
logger = logging.getLogger(__name__)


def create_app(engine: Path, registry_file: Path | None = None, *, port: int = 5680,
               token: str | None = None, max_body: int = 16_000_000,
               projects_root: Path | None = None) -> FastAPI:
    if type(port) is not int or not 1 <= port <= 65535:
        raise ValueError("Puerto no valido")
    token = secrets.token_hex(32) if token is None else token
    if not re.fullmatch(r"[a-f0-9]{32,128}", token):
        raise ValueError("Token de inicio no valido")
    engine = engine.resolve(strict=True)
    version = (engine / "VERSION").read_text(encoding="utf-8-sig").strip()
    if not re.fullmatch(r"\d+\.\d+\.\d+(?:-[A-Za-z0-9.-]+)?", version) or (
        read_json(engine / "package.json").get("version") != version
    ):
        raise ConfigurationError("Version de motor inconsistente")
    @asynccontextmanager
    async def lifespan(app):
        try:
            yield
        finally:
            await asyncio.to_thread(app.state.console.close)

    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)
    app.state.token = token
    app.state.registry = ProjectRegistry(registry_file or engine / "projects.json")
    app.state.engine, app.state.version = engine, version
    app.state.projects_root = projects_root or engine.parent.parent / "factory-projects"
    app.state.tutorial = TutorialDemo(engine, app.state.registry, app.state.projects_root)
    app.state.console = ConsoleJobs()
    app.add_middleware(LocalSecurity, token=token, port=port, max_body=max_body)

    @app.exception_handler(HTTPException)
    async def http_error(request: Request, error: HTTPException):
        return JSONResponse({"error": str(error.detail)}, status_code=error.status_code)

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, error: RequestValidationError):
        return JSONResponse({"error": "Parametros no validos"}, status_code=400)

    @app.exception_handler(ConfigurationError)
    async def config_error(request: Request, error: ConfigurationError):
        return JSONResponse({"error": str(error)}, status_code=409)

    @app.exception_handler(MarkdownError)
    async def markdown_error(request: Request, error: MarkdownError):
        return JSONResponse({"error": str(error)}, status_code=error.status)

    @app.exception_handler(FileNotFoundError)
    async def missing(request: Request, error: FileNotFoundError):
        return JSONResponse({"error": "No existe el recurso solicitado"}, status_code=404)

    @app.exception_handler(sqlite3.DatabaseError)
    async def database_error(request: Request, error: sqlite3.DatabaseError):
        logger.error("Indice local no disponible (%s)", type(error).__name__)
        return JSONResponse({"error": "Indice no disponible; conserva la base para diagnostico"},
                            status_code=503)

    @app.exception_handler(Exception)
    async def internal_error(request: Request, error: Exception):
        logger.error("Fallo interno API (%s); no se incluyen datos de la solicitud", type(error).__name__)
        return JSONResponse({"error": "No se pudo completar la operacion; revisa el diagnostico"},
                            status_code=500)

    @app.get("/api/health")
    def health():
        return dict(application="software-factory-local", version=version,
                    python=sys.version.split()[0], engine="py-experimental")

    @app.get("/api/projects")
    def projects():
        return list(app.state.registry.entries())

    @app.get("/")
    @app.get("/index.html")
    def index():
        text = (engine / "dashboard" / "index.html").read_text(encoding="utf-8")
        return HTMLResponse(text.replace("__TOKEN__", token).replace("<html", '<html data-factory-engine="py"', 1))

    app.include_router(document_routes)
    app.include_router(object_routes)
    app.include_router(activity_routes)
    app.include_router(state_routes)
    app.include_router(development_routes)
    app.include_router(detail_routes)
    app.include_router(design_routes)
    app.include_router(task_routes)
    app.include_router(design_writes)
    app.include_router(progress_parts)
    app.include_router(console_routes)
    app.include_router(diagnostics_routes)
    app.include_router(project_creation_routes)
    app.include_router(motor_routes)
    app.include_router(tutorial_routes)
    app.include_router(provider_routes)
    app.include_router(chat_routes)

    @app.get("/{resource:path}")
    @app.post("/{resource:path}")
    def static(resource: str, request: Request):
        if request.method != "GET" or resource not in STATIC:
            raise HTTPException(404, "No encontrado")
        return Response((engine / "dashboard" / resource).read_bytes(),
                        media_type=STATIC[resource])

    return app
