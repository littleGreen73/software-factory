import hashlib
import json
import logging
import os
from datetime import datetime, timezone
from pathlib import Path

from pydantic import Field

from factory_core.models import CoreModel
from factory_core.mutations import MutationError, ensure_no_mutation
from factory_core.storage import atomic_write, exclusive_write, file_lock, read_json, write_json
from .chat_routes import parse_changes
from .document_index import DocumentIndex, change_time
from .history_index import HistoryIndex
from .markdown import MarkdownError, MarkdownStore, content, linked, local_factory, version

logger = logging.getLogger(__name__)


class ApplyJournal(CoreModel):
    id: str = Field(pattern=r"^[a-z0-9]{6,32}$")
    msg: int = Field(ge=0, le=2**53 - 1)
    i: int = Field(ge=0, le=4)
    expected: str = Field(pattern=r"^(?:[a-f0-9]{16})?$")
    historyVersion: str = Field(default="", pattern=r"^(?:[a-f0-9]{64})?$")
    ruta: str
    markdown: str
    source_size: int = Field(ge=0)
    source_hash: str = Field(pattern=r"^[a-f0-9]{64}$")
    event: str
    complete: bool = False


def load_journal(path: Path) -> ApplyJournal | None:
    if linked(path):
        raise MarkdownError(409, "El journal de chat no puede ser un enlace")
    if not path.exists():
        return None
    if path.stat().st_size > 8_000_000:
        raise MarkdownError(503, "Journal de chat excesivo; conserva para recuperar")
    try:
        return ApplyJournal.model_validate(read_json(path))
    except ValueError:
        raise MarkdownError(503, "Journal de chat no valido; conserva para recuperar") from None


def prefix_digest(path: Path, size: int) -> str:
    digest, remaining = hashlib.sha256(), size
    with path.open("rb") as stream:
        while remaining:
            data = stream.read(min(65536, remaining))
            if not data:
                raise MarkdownError(409, "El historial fue truncado; conserva el journal para recuperar")
            digest.update(data)
            remaining -= len(data)
    return digest.hexdigest()


def stamp(path: Path):
    info = path.stat()
    return info.st_size, info.st_mtime_ns, change_time(path, info)


def history_file(home: Path, identifier: str) -> Path:
    directory = local_factory(home) / "chat"
    path = directory / (identifier + ".jsonl")
    if linked(directory) or linked(path):
        raise MarkdownError(403, "El historial debe permanecer dentro del proyecto sin enlaces")
    if not path.is_file():
        raise MarkdownError(404, "La conversacion no existe")
    return path


def valid_history_version(value) -> bool:
    return isinstance(value, str) and len(value) == 64 and all(
        char in "abcdef0123456789" for char in value
    )


def append_event(path: Path, size: int, expected: bytes, event: bytes):
    with path.open("r+b") as stream:
        stream.seek(size)
        if stream.read(len(event) + 1) != expected:
            raise MarkdownError(409, "El historial cambio durante la aplicacion; se conserva el journal")
        stream.seek(0, os.SEEK_END)
        stream.write(event[len(expected):])
        stream.flush()
        os.fsync(stream.fileno())


def selected_proposal(store: MarkdownStore, identifier: str, message: int, number: int):
    with DocumentIndex(store) as index:
        history = HistoryIndex(index.db, store.home)
        source = history.chat_source(identifier)
        if history.ingest(source)["pendingBytes"]:
            raise MarkdownError(409, "El historial esta incompleto; recupera su fuente antes de aplicar")
        row = index.db.execute("""SELECT body FROM history_events WHERE source=? AND ordinal=?
            AND kind='asistente'""", (source, message)).fetchone()
        if row is None:
            raise MarkdownError(404, "Ese mensaje no existe")
        changes = parse_changes(json.loads(row[0])["texto"])
        if number >= len(changes):
            raise MarkdownError(404, "Ese cambio no existe")
        applied = index.db.execute("""SELECT 1 FROM history_events
            WHERE source=? AND kind='aplicado' AND msg=? AND proposal=? LIMIT 1""",
                                   (source, message, number)).fetchone() is not None
        return changes[number], applied, history.history_version(source)


def apply(request, body: dict):
    if set(body) - {"project", "id", "msg", "i", "version", "historyVersion"}:
        raise MarkdownError(400, "Parametros de propuesta desconocidos")
    identifier, message, number, expected, history_version = (
        body.get(key) for key in ("id", "msg", "i", "version", "historyVersion"))
    HistoryIndex.chat_source(identifier)
    if type(message) is not int or not 0 <= message <= 2**53 - 1 or type(number) is not int or not 0 <= number < 5:
        raise MarkdownError(400, "Referencia de propuesta no valida")
    if not isinstance(expected, str) or expected and (
        len(expected) != 16 or any(char not in "abcdef0123456789" for char in expected)
    ):
        raise MarkdownError(400, "Version de documento no valida")
    store = MarkdownStore(request.app.state.registry.project(body.get("project")))
    home, engine = store.home, request.app.state.engine
    directory = local_factory(home)
    paths = [local_factory(engine) / "global-run.lock",
             *[directory / name for name in ("state.lock", "chat.lock", "markdown.lock")]]
    journal = directory / "chat-apply.json"
    if any(linked(path) for path in [*paths, journal]):
        raise MarkdownError(409, "Los bloqueos y el journal de chat no pueden ser enlaces")
    with file_lock(paths[0]), file_lock(paths[1]), file_lock(paths[2]), file_lock(paths[3]):
        ensure_no_mutation(engine)
        store._ready()
        record = load_journal(journal)
        recovering = record is not None and not record.complete
        if recovering and (
            not valid_history_version(history_version)
            or (identifier, message, number, expected) != (record.id, record.msg, record.i, record.expected)
            or record.historyVersion and history_version != record.historyVersion
        ):
            raise MarkdownError(409, "Hay una propuesta pendiente; repite su misma aplicacion para recuperarla")
        source = history_file(home, identifier)
        if recovering:
            # Validate the immutable source prefix even after an interrupted event append.
            if prefix_digest(source, record.source_size) != record.source_hash:
                raise MarkdownError(409, "El historial cambio; conserva journal y documentos para recuperar")
            event = record.event.encode("utf-8")
            try:
                saved_event = HistoryIndex._decode(event)
                if saved_event.get("rol") != "aplicado" or (
                    saved_event.get("msg"), saved_event.get("i"), saved_event.get("ruta")
                ) != (message, number, record.ruta) or not isinstance(saved_event.get("ts"), str):
                    raise ValueError("Evento no valido")
            except (ValueError, UnicodeError, AttributeError):
                raise MarkdownError(503, "Journal de chat no valido; conserva para recuperar") from None
            with source.open("rb") as stream:
                stream.seek(record.source_size)
                suffix = stream.read(len(event) + 1)
            if not event.startswith(suffix):
                raise MarkdownError(409, "El historial cambio despues de aplicar; no se sobrescribe")
            relative = store.path(record.ruta)[1]
        else:
            before_stamp = stamp(source)
            proposal, applied, current_history_version = selected_proposal(store, identifier, message, number)
            if applied:
                raise MarkdownError(409, "Ese cambio ya se aplico")
            content(proposal["markdown"])
            path, relative = store.path(proposal["ruta"])
            if not valid_history_version(history_version) or history_version != current_history_version:
                raise MarkdownError(409, "El historial cambio desde el diff revisado; recarga antes de confirmar")
            current = store.read(relative) if path.exists() else None
            if expected != (current["version"] if current else ""):
                raise MarkdownError(409, "El documento cambio desde el diff revisado; recarga antes de confirmar")
            size = before_stamp[0]
            digest = prefix_digest(source, size)
            if stamp(source) != before_stamp:
                raise MarkdownError(409, "El historial cambio; recarga antes de confirmar")
            with source.open("rb") as stream:
                stream.seek(max(0, size - 1))
                separator = "" if size == 0 or stream.read(1) == b"\n" else "\n"
            event_record = dict(rol="aplicado", msg=message, i=number, ruta=relative,
                                ts=datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z"))
            event = (separator + json.dumps(event_record, ensure_ascii=False, separators=(",", ":")) + "\n").encode()
            record = ApplyJournal(id=identifier, msg=message, i=number, expected=expected,
                                  historyVersion=history_version, ruta=relative,
                                  markdown=proposal["markdown"], source_size=size,
                                  source_hash=digest, event=event.decode())
            write_json(journal, record.model_dump())
            suffix = b""
        path, relative = store.path(record.ruta)
        raw = content(record.markdown)
        after = version(record.markdown)
        current = store.read(relative) if path.exists() else None
        if suffix and (current is None or current["version"] != after):
            raise MarkdownError(409, "Documento editado despues de aplicar; se conserva el conflicto")
        if current and current["version"] == after:
            pass
        elif record.expected and current and current["version"] == record.expected:
            store._backup(relative, current["markdown"])
            if store.read(relative)["version"] != record.expected:
                raise MarkdownError(409, "El documento cambio durante la aplicacion; se conserva")
            atomic_write(path, raw)
        elif not record.expected and current is None:
            exclusive_write(path, raw)
        else:
            raise MarkdownError(409, "Documento en conflicto; se conserva el journal para recuperar")
        if prefix_digest(source, record.source_size) != record.source_hash:
            raise MarkdownError(409, "El historial cambio durante la aplicacion; se conserva el journal")
        append_event(source, record.source_size, suffix, event)
        record.complete = True
        write_json(journal, record.model_dump())
        return dict(ruta=relative)


def apply_response(request, body):
    try:
        return apply(request, body)
    except MutationError as error:
        raise MarkdownError(503, str(error)) from None
    except TimeoutError:
        raise MarkdownError(409, "El motor o los documentos estan ocupados; espera antes de aplicar") from None
    except OSError as error:
        logger.error("Fallo al aplicar propuesta (%s); se conservan journal y copias", type(error).__name__)
        raise MarkdownError(503, "No se completo la propuesta; repite la misma aplicacion para recuperar") from None
