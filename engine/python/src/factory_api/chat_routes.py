import re

from fastapi import APIRouter, Request

from .document_index import DocumentIndex
from .history_index import HistoryIndex
from .markdown import MarkdownError, MarkdownStore, local_factory

router = APIRouter()
CHANGES = re.compile(r"<<<CAMBIO\s+([^>\n]+?)\s*>>>\r?\n([\s\S]*?)\r?\n?<<<FIN>>>")
BLOCKS = re.compile(r"<<<CAMBIO\s+[^>\n]+?\s*>>>[\s\S]*?<<<FIN>>>")


def parse_changes(text: str) -> list[dict]:
    result = []
    for match in CHANGES.finditer(text):
        result.append(dict(ruta=match[1].strip(), markdown=re.sub(r"^\r?\n", "", match[2], count=1)))
        if len(result) == 5:
            break
    return result


def messages(store: MarkdownStore, page: dict) -> dict:
    from .chat_apply import load_journal
    pending = load_journal(local_factory(store.home) / "chat-apply.json")
    if pending and (pending.complete or pending.id != page["id"]):
        pending = None
    result, size, applied = [], 0, set(page["applied"])
    for item in page["records"]:
        record, ordinal = item["record"], item["idx"]
        if not isinstance(record.get("texto"), str):
            raise MarkdownError(503, "Mensaje de historial no valido; conserva su fuente")
        message = dict(idx=ordinal, rol=record["rol"], texto=record["texto"])
        if "ts" in record:
            message["ts"] = record["ts"]
        if record["rol"] == "asistente":
            message["texto"] = BLOCKS.sub("", record["texto"]).strip() or "(propuesta de cambios)"
            message["cambios"] = []
            history_version = page["historyVersion"]
            for number, change in enumerate(parse_changes(record["texto"])):
                current, version, error = None, "", ""
                try:
                    document = store.read(change["ruta"])
                    current, version = document["markdown"], document["version"]
                except MarkdownError as failure:
                    if failure.status != 404:
                        error = str(failure)
                message["cambios"].append(dict(
                    i=number, ruta=change["ruta"], nuevo=change["markdown"], actual=current,
                    version=version, historyVersion=history_version,
                    existe=current is not None, error=error,
                    aplicado=f"{ordinal}:{number}" in applied))
                if pending and (pending.msg, pending.i) == (ordinal, number):
                    message["cambios"][-1].update(
                        version=pending.expected,
                        historyVersion=pending.historyVersion or history_version,
                        aplicado=False, recuperable=True)
        texts = [message["texto"], *[text for change in message.get("cambios", [])
                                    for text in (change["nuevo"], change["actual"] or "")]]
        size += sum(len(text.encode("utf-16-le")) // 2 for text in texts)
        if size > 4_000_000:
            raise MarkdownError(413, "Pagina de chat demasiado grande; solicita menos mensajes")
        result.append(message)
    response = dict(id=page["id"], mensajes=result, before=page["before"],
                    historyVersion=page["historyVersion"])
    if page.get("pendingBytes"):
        response["pendingBytes"] = page["pendingBytes"]
    return response


@router.get("/api/chat/lista")
def conversations(request: Request, project: str, offset: str = "0", limit: str = "30"):
    store = MarkdownStore(request.app.state.registry.project(project))
    with DocumentIndex(store) as index:
        return HistoryIndex(index.db, store.home).conversations(offset, limit)


@router.get("/api/chat")
def conversation(request: Request, project: str, id: str, before: str | None = None, limit: str = "40"):
    store = MarkdownStore(request.app.state.registry.project(project))
    with DocumentIndex(store) as index:
        page = HistoryIndex(index.db, store.home).conversation(id, before, limit)
    return messages(store, page)


@router.post("/api/chat/aplicar")
def apply(request: Request, body: dict):
    from .chat_apply import apply_response
    return apply_response(request, body)
