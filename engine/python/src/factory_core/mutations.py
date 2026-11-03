import json
import os
import tempfile
import uuid
from contextlib import contextmanager
from pathlib import Path
from threading import local
from typing import Literal

from pydantic import Field

from .models import CoreModel
from .storage import atomic_write, confined, file_lock, read_json, write_json

MARKER = ".factory/native-mutation.json"
MAX_JOURNAL = 20_000_000


class MutationError(RuntimeError):
    pass


def _linked(path: Path) -> bool:
    return path.is_symlink() or path.is_junction()


def ensure_no_mutation(engine: Path):
    marker = engine / MARKER
    if _linked(engine / ".factory") or _linked(marker) or marker.exists():
        raise MutationError("Mutacion de tareas pendiente; recupera la misma accion antes de ejecutar el motor")


class FileEdit(CoreModel):
    path: str = Field(min_length=1, max_length=500)
    before: str | None
    after: str | None


class MutationJournal(CoreModel):
    version: Literal[1] = 1
    transaction: str = Field(pattern=r"^[a-f0-9]{32}$")
    key: str = Field(pattern=r"^[a-f0-9]{64}$")
    op: Literal["descartar", "restaurar", "devolver", "pausar", "reanudar", "cerrar", "handoff"]
    home: str
    vault: str
    edits: list[FileEdit] = Field(max_length=1000)
    result: dict
    complete: bool = False


class MutationTransaction:
    def __init__(self, engine: Path, home: Path, vault: Path):
        self.engine, self.home, self.vault = engine.resolve(), home.resolve(), vault.resolve()
        for root in (self.engine, self.home):
            if _linked(root / ".factory"):
                raise MutationError("La carpeta de control no puede ser un enlace")
        self.journal = self.home / ".factory" / "task-mutation.json"
        self.marker = self.engine / MARKER
        self._ownership = local()

    @contextmanager
    def locked(self):
        if getattr(self._ownership, "held", False):
            yield self
            return
        for root, name in ((self.engine, "global-run.lock"), (self.home, "state.lock"),
                           (self.home, "markdown.lock")):
            if _linked(root / ".factory") or _linked(root / ".factory" / name):
                raise MutationError("Los bloqueos de mutacion no pueden ser enlaces")
        with file_lock(confined(self.engine, ".factory/global-run.lock")):
            with file_lock(confined(self.home, ".factory/state.lock")):
                with file_lock(confined(self.home, ".factory/markdown.lock")):
                    self._ownership.held = True
                    try:
                        yield self
                    finally:
                        self._ownership.held = False

    def _require_lock(self):
        if not getattr(self._ownership, "held", False):
            raise MutationError("La mutacion requiere los bloqueos del motor, estado y Markdown")

    def _target(self, relative: str) -> Path:
        if "\\" in relative or not relative.endswith(".md") or not (
            relative.startswith("03_Arquitectura_y_Codigo/tasks/") or relative.startswith("archivo/")
        ):
            raise MutationError("Ruta no admitida en la mutacion de tareas")
        try:
            target = confined(self.vault, relative)
        except ValueError:
            raise MutationError("Ruta fuera de la boveda de la mutacion") from None
        requested = Path(relative)
        path = self.vault
        for part in requested.parts:
            path /= part
            if _linked(path):
                raise MutationError("La mutacion de tareas no admite enlaces internos")
        return target

    def _current(self, relative: str) -> str | None:
        path = self._target(relative)
        try:
            if path.stat().st_size > 1_600_000 or not path.is_file():
                raise MutationError("Nota de tarea no valida o demasiado grande")
            return path.read_bytes().decode("utf-8")
        except FileNotFoundError:
            return None
        except UnicodeError:
            raise MutationError("La nota de tarea no es UTF-8 valido; se conserva sin modificar") from None

    def load(self) -> MutationJournal | None:
        if _linked(self.home / ".factory") or _linked(self.journal):
            raise MutationError("El journal de tareas no puede ser un enlace")
        try:
            if self.journal.stat().st_size > MAX_JOURNAL:
                raise MutationError("Journal de tareas demasiado grande; conserva para recuperar")
            record = MutationJournal.model_validate(read_json(self.journal))
        except FileNotFoundError:
            return None
        except ValueError:
            raise MutationError("Journal de tareas no valido; conserva para recuperar") from None
        if (record.home, record.vault) != (str(self.home), str(self.vault)):
            raise MutationError("El journal pertenece a otro proyecto o boveda")
        for edit in record.edits:
            self._target(edit.path)
        if len({edit.path for edit in record.edits}) != len(record.edits):
            raise MutationError("El journal contiene rutas duplicadas")
        return record

    def owns_marker(self, record: MutationJournal) -> bool:
        if _linked(self.engine / ".factory") or _linked(self.marker):
            raise MutationError("La marca global no puede ser un enlace")
        try:
            if self.marker.stat().st_size > 4096:
                raise MutationError("Marca global no valida; conserva para recuperar")
            marker = read_json(self.marker)
        except FileNotFoundError:
            return False
        except ValueError:
            raise MutationError("Marca global no valida; conserva para recuperar") from None
        if (not isinstance(marker, dict) or set(marker) != {"transaction", "home"}
                or not isinstance(marker["home"], str) or not isinstance(marker["transaction"], str)):
            raise MutationError("Marca global no valida; conserva para recuperar")
        return marker == dict(transaction=record.transaction, home=record.home)

    def _marker_owned(self, record: MutationJournal):
        if not self.owns_marker(record):
            raise MutationError("Otra mutacion requiere recuperacion antes de continuar")

    def start(self, op: str, key: str, edits: list[FileEdit], result: dict) -> MutationJournal:
        self._require_lock()
        record = self.load()
        if record is not None and not record.complete:
            if (record.op, record.key) != (op, key):
                raise MutationError("Repite la misma accion pendiente; no se sustituira su journal")
        else:
            if self.marker.exists() or _linked(self.marker):
                if record is None or not record.complete:
                    raise MutationError("Otra mutacion requiere recuperacion antes de continuar")
                self._marker_owned(record)
                self.marker.unlink()
            record = MutationJournal(transaction=uuid.uuid4().hex, key=key, op=op, home=str(self.home),
                                     vault=str(self.vault), edits=edits, result=result)
            if len({edit.path for edit in edits}) != len(edits):
                raise MutationError("El plan contiene rutas duplicadas")
            for edit in edits:
                self._target(edit.path)
                if self._current(edit.path) != edit.before:
                    raise MutationError("Una nota cambio antes de preparar la accion; revisa el plan")
                for value in (edit.before, edit.after):
                    if value is not None and len(value.encode("utf-8")) > 1_600_000:
                        raise MutationError("Nota de tarea demasiado grande")
            raw = json.dumps(record.model_dump(), ensure_ascii=False, allow_nan=False).encode("utf-8")
            if len(raw) > MAX_JOURNAL:
                raise MutationError("Accion demasiado grande; divide el lote de tareas")
            atomic_write(self.journal, raw)
        if self.marker.exists() or _linked(self.marker):
            self._marker_owned(record)
        else:
            write_json(self.marker, dict(transaction=record.transaction, home=record.home))
        return record

    @staticmethod
    def _create(path: Path, raw: bytes):
        path.parent.mkdir(parents=True, exist_ok=True)
        descriptor, name = tempfile.mkstemp(prefix="_mutation-", suffix=".tmp", dir=path.parent)
        temp = Path(name)
        try:
            with os.fdopen(descriptor, "wb") as stream:
                stream.write(raw)
                stream.flush()
                os.fsync(stream.fileno())
            if os.name == "nt":
                os.rename(temp, path)  # Windows rename refuses an existing destination.
            else:
                os.link(temp, path)
        finally:
            temp.unlink(missing_ok=True)

    def apply(self, record: MutationJournal) -> dict:
        self._require_lock()
        self._marker_owned(record)
        saved = self.load()
        if saved != record:
            raise MutationError("El journal cambio; no se aplicara otro contenido")
        for edit in record.edits:
            if self._current(edit.path) not in (edit.before, edit.after):
                raise MutationError("Una nota cambio durante la accion; se conservan journal y contenido externo")
        backup = self.home / ".factory" / "task-mutation-backups"
        if _linked(backup):
            raise MutationError("La carpeta de copias no puede ser un enlace")
        backup.mkdir(exist_ok=True)
        archive = backup / f"{record.transaction}.json"
        if _linked(archive):
            raise MutationError("La copia de mutacion no puede ser un enlace")
        if not archive.exists():
            self._create(archive, self.journal.read_bytes())
        else:
            try:
                if archive.stat().st_size > MAX_JOURNAL or MutationJournal.model_validate(
                    read_json(archive)
                ) != record.model_copy(update={"complete": False}):
                    raise ValueError
            except ValueError:
                raise MutationError("La copia de mutacion cambio; se conserva para diagnostico") from None
        try:
            for edit in sorted(record.edits, key=lambda edit: edit.after is None):
                current = self._current(edit.path)
                if current == edit.after:
                    continue
                if current != edit.before:
                    raise MutationError("Una nota cambio al aplicar la accion; se conserva sin sobrescribir")
                path = self._target(edit.path)
                if edit.after is None:
                    path.unlink()
                elif edit.before is None:
                    self._create(path, edit.after.encode("utf-8"))
                else:
                    atomic_write(path, edit.after.encode("utf-8"))
            record.complete = True
            write_json(self.journal, record.model_dump())
            self._marker_owned(record)
            self.marker.unlink()
        except OSError:
            raise MutationError("Accion interrumpida; repite la misma accion. Se conservan journal y copias") from None
        return record.result
