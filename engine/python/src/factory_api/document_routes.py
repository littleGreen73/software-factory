from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from .document_index import DocumentIndex
from .document_views import GUIDES, project_document, wiki_group
from .markdown import MAX_MD, MarkdownError, MarkdownStore, content, linked

router = APIRouter()


def store_for(request: Request, project: str) -> MarkdownStore:
    return MarkdownStore(request.app.state.registry.project(project))


@router.get("/api/doc")
def document(request: Request, project: str, doc: str):
    return project_document(store_for(request, project), doc)


@router.get("/api/wiki")
def wiki(request: Request, project: str, grupo: str):
    return wiki_group(store_for(request, project), grupo)


@router.get("/api/guide")
def guide(request: Request, doc: str):
    if doc not in GUIDES:
        raise MarkdownError(404, "Guia desconocida")
    name, title = GUIDES[doc]
    path = request.app.state.engine.parent / name
    if linked(path):
        raise MarkdownError(403, "La guia no puede ser un enlace")
    if path.stat().st_size > MAX_MD * 4:
        raise MarkdownError(413, "Guia demasiado grande")
    try:
        text = path.read_bytes().decode("utf-8-sig")
    except UnicodeError:
        raise MarkdownError(400, "La guia no es UTF-8 valido") from None
    content(text)
    return dict(titulo=title, markdown=text)


@router.get("/api/md")
def read(request: Request, project: str, ruta: str):
    return store_for(request, project).read(ruta)


@router.get("/api/md/lista")
def listing(request: Request, project: str, offset: str = "0", limit: str = "200"):
    with DocumentIndex(store_for(request, project)) as index:
        index.sync()
        return index.list(offset, limit)


@router.get("/api/md/indice")
def reconcile(request: Request, project: str):
    with DocumentIndex(store_for(request, project)) as index:
        return index.sync()


@router.get("/api/md/buscar")
def search(request: Request, project: str, q: str = "", offset: str = "0", limit: str = "200"):
    with DocumentIndex(store_for(request, project)) as index:
        index.sync()
        return index.search(q, offset, limit)


@router.get("/api/md/resolver")
def resolve(request: Request, project: str, nombre: str):
    with DocumentIndex(store_for(request, project)) as index:
        index.sync()
        return index.resolve(nombre)


@router.get("/api/md/backlinks")
def backlinks(request: Request, project: str, ruta: str, offset: str = "0", limit: str = "200"):
    with DocumentIndex(store_for(request, project)) as index:
        index.sync()
        return index.backlinks(ruta, offset, limit)


@router.post("/api/md/guardar")
def save(request: Request):
    body = request.state.body
    store = store_for(request, body.get("project"))
    return store.save(body.get("ruta"), body.get("markdown"), body.get("version"))


@router.post("/api/md/nuevo")
def new(request: Request):
    body = request.state.body
    return JSONResponse(store_for(request, body.get("project")).new(
        body.get("ruta"), body.get("markdown", ""),
    ), status_code=201)


@router.post("/api/md/crear")
def create(request: Request):
    body = request.state.body
    return JSONResponse(store_for(request, body.get("project")).create(
        body.get("nombre"), body.get("markdown"),
    ), status_code=201)


@router.post("/api/md/duplicar")
def duplicate(request: Request):
    body = request.state.body
    return store_for(request, body.get("project")).duplicate(body.get("ruta"))


@router.post("/api/md/renombrar")
def rename(request: Request):
    body = request.state.body
    return store_for(request, body.get("project")).rename(
        body.get("ruta"), body.get("nuevaRuta"), body.get("version"),
    )


@router.post("/api/wiki/resolver-duda")
def resolve_doubt(request: Request):
    body = request.state.body
    return store_for(request, body.get("project")).resolve_doubt(
        body.get("ruta"), body.get("confirmar"),
    )


@router.post("/api/specs/estado")
def spec_state(request: Request):
    body = request.state.body
    return store_for(request, body.get("project")).change_spec_state(
        body.get("ruta"), body.get("estado"), body.get("confirmar"))


@router.post("/api/tareas/campo")
def task_field(request: Request):
    body = request.state.body
    return store_for(request, body.get("project")).change_task_field(
        body.get("ruta"), body.get("campo"), body.get("valor"), body.get("confirmar"))
