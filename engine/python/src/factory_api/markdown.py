import hashlib
import json
import os
import re
import unicodedata
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

from factory_core.configuration import Project
from factory_core.models import CoreModel
from factory_core.storage import atomic_write, file_lock, read_json, write_json

MAX_MD = 400_000
SKIP = {".obsidian", ".git", ".factory", "node_modules", ".trash"}
WIKILINK = re.compile(r"\[\[([^\]|#\n]+)(?:#[^\]\n]*)?(?:\|[^\]\n]*)?\]\]")
LINK_PARTS = re.compile(r"\[\[([^\]|#\n]+)((?:#[^\]\n]*)?(?:\|[^\]\n]*)?)\]\]")


class LinkChange(CoreModel):
    ruta: str
    before: str
    after: str


class RenameJournal(CoreModel):
    source: str
    destination: str
    original: str
    renamed: str
    changes: list[LinkChange]
    complete: bool = False


class MarkdownError(ValueError):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status


class DocumentExists(MarkdownError):
    def __init__(self):
        super().__init__(409, "Ya existe un documento con ese nombre")


def linked(path: Path) -> bool:
    return path.is_symlink() or path.is_junction()


def local_factory(home: Path) -> Path:
    directory = home / ".factory"
    if str(home).startswith("\\\\") or linked(directory):
        raise MarkdownError(409, "Los datos derivados requieren una carpeta local no enlazada")
    directory.mkdir(exist_ok=True)
    return directory


def content(text: str) -> bytes:
    if not isinstance(text, str):
        raise MarkdownError(400, "Falta el contenido Markdown")
    try:
        raw = text.encode("utf-8")
        units = len(text.encode("utf-16-le")) // 2
    except UnicodeError:
        raise MarkdownError(400, "Contenido Unicode no valido") from None
    if units > MAX_MD:
        raise MarkdownError(413, "El documento es demasiado grande")
    return raw


def version(text: str) -> str:
    return hashlib.sha1(text.encode("utf-8")).hexdigest()[:16]


class MarkdownStore:
    def __init__(self, project: Project):
        self.home, self.vault = project.home, project.vault

    def path(self, raw: str) -> tuple[Path, str]:
        if not isinstance(raw, str) or not raw or "\0" in raw or not raw.lower().endswith(".md"):
            raise MarkdownError(400, "Solo se admiten documentos Markdown")
        requested = Path(raw.replace("\\", "/"))
        if requested.is_absolute():
            for root in (self.vault, self.home / "vault"):
                if requested.is_relative_to(root):
                    requested = requested.relative_to(root)
                    break
            else:
                raise MarkdownError(403, "Ruta fuera de la boveda")
        if ":" in str(requested) or ".." in requested.parts or not requested.parts:
            raise MarkdownError(403, "Ruta fuera de la boveda")
        if any(part.casefold() in SKIP for part in requested.parts):
            raise MarkdownError(403, "Carpeta no editable")
        target = self.vault
        for part in requested.parts:
            target /= part
            if linked(target):
                raise MarkdownError(403, "Enlaces internos no permitidos")
        if not target.resolve().is_relative_to(self.vault):
            raise MarkdownError(403, "Ruta fuera de la boveda")
        return target, requested.as_posix()

    def read(self, ruta: str) -> dict:
        path, relative = self.path(ruta)
        if not path.is_file():
            raise MarkdownError(404, "El documento no existe")
        if path.stat().st_size > MAX_MD * 4:
            raise MarkdownError(413, "El documento es demasiado grande")
        try:
            text = path.read_bytes().decode("utf-8")
        except UnicodeError:
            raise MarkdownError(400, "El documento no es UTF-8 valido") from None
        content(text)
        return dict(ruta=relative, markdown=text, version=version(text))

    def files(self) -> list[str]:
        def failed(error: OSError):
            raise error
        result = []
        for directory, folders, names in os.walk(self.vault, followlinks=False, onerror=failed):
            folders[:] = [name for name in folders if name.casefold() not in SKIP
                          and not linked(Path(directory) / name)]
            for name in names:
                path = Path(directory) / name
                if path.suffix.casefold() == ".md" and not linked(path):
                    result.append(path.relative_to(self.vault).as_posix())
        return sorted(result)

    def _backup(self, relative: str, text: str):
        directory = local_factory(self.home) / "md-backups"
        if linked(directory):
            raise MarkdownError(403, "La carpeta de copias no puede ser un enlace")
        directory.mkdir(exist_ok=True)
        identifier = uuid.uuid4().hex
        atomic_write(directory / (identifier + ".md"), text.encode("utf-8"))
        write_json(directory / (identifier + ".json"),
                   dict(ruta=relative, version=version(text), copia=identifier + ".md"))

    def _journal(self) -> tuple[Path, RenameJournal | None]:
        path = local_factory(self.home) / "markdown-rename.json"
        if linked(path):
            raise MarkdownError(409, "El journal de renombrado no puede ser un enlace")
        if not path.exists():
            return path, None
        if path.stat().st_size > 20_000_000:
            raise MarkdownError(409, "Journal de renombrado demasiado grande; conserva para recuperar")
        try:
            return path, RenameJournal.model_validate(read_json(path))
        except ValueError:
            raise MarkdownError(409, "Journal de renombrado no valido; conserva para recuperar") from None

    def _ready(self):
        journal = local_factory(self.home) / "vault-prompt.json"
        if journal.exists() or linked(journal):
            from .vault_runtime import load
            pending = load(self.home)
            if pending and not pending.complete:
                raise MarkdownError(409, "Encargo documental pendiente; repite la misma accion para recuperarlo")
        _, record = self._journal()
        if record is not None and not record.complete:
            raise MarkdownError(409, "Renombrado pendiente; repite la misma operacion para recuperarlo")

    def save(self, ruta: str, markdown: str, expected: str) -> dict:
        raw = content(markdown)
        with file_lock(local_factory(self.home) / "markdown.lock"):
            self._ready()
            before = self.read(ruta)
            if before["version"] != expected:
                raise MarkdownError(409, "El documento cambio fuera del panel; recarga antes de guardar")
            if before["markdown"] == markdown:
                return dict(ruta=before["ruta"], version=expected, sinCambios=True)
            path, relative = self.path(ruta)
            self._backup(relative, before["markdown"])
            if self.read(relative)["version"] != expected:
                raise MarkdownError(409, "El documento cambio durante el guardado; no se sobrescribe")
            atomic_write(path, raw)
            return dict(ruta=relative, version=version(markdown))

    def new(self, ruta: str, markdown: str = "") -> dict:
        raw = content(markdown)
        with file_lock(local_factory(self.home) / "markdown.lock"):
            self._ready()
            path, relative = self.path(ruta)
            path.parent.mkdir(parents=True, exist_ok=True)
            try:
                with path.open("xb") as stream:
                    stream.write(raw)
                    stream.flush()
                    os.fsync(stream.fileno())
            except FileExistsError:
                raise DocumentExists from None
        return dict(ruta=relative, version=version(markdown))

    def create(self, nombre: str, markdown: str) -> dict:
        if not isinstance(markdown, str) or not markdown.strip():
            raise MarkdownError(400, "El documento esta vacio")
        name = unicodedata.normalize("NFD", re.sub(r"\.md$", "", str(nombre or ""), flags=re.I))
        name = re.sub(r"[\u0300-\u036f]", "", name).lower()
        name = re.sub(r"[^a-z0-9]+", "-", name).strip("-")[:60] or "documento"
        return self._unique("documentos-ia/" + name, markdown)

    def _unique(self, base: str, markdown: str) -> dict:
        for number in range(1, 100):
            relative = base + (f"-{number}" if number > 1 else "") + ".md"
            try:
                return self.new(relative, markdown)
            except DocumentExists:
                continue
        raise MarkdownError(409, "Demasiados documentos con ese nombre")

    def duplicate(self, ruta: str) -> dict:
        document = self.read(ruta)
        return self._unique(document["ruta"][:-3] + "-copia", document["markdown"])

    def rename(self, ruta: str, nueva_ruta: str, expected: str | None = None,
               *, transform: Callable[[str], str] | None = None) -> dict:
        with file_lock(local_factory(self.home) / "markdown.lock"):
            source, old = self.path(ruta)
            target, new = self.path(nueva_ruta)
            journal, record = self._journal()
            if record is not None and not record.complete:
                if (old, new) != (record.source, record.destination):
                    raise MarkdownError(409, "Otro renombrado pendiente; repite aquella operacion")
            else:
                original = self.read(old)["markdown"]
                if expected is not None and version(original) != expected:
                    raise MarkdownError(409, "El documento cambio; recarga antes de renombrar")
                if target.exists():
                    raise DocumentExists
                files = self.files()
                old_stem, new_stem = Path(old).stem.lower(), Path(new).stem.lower()
                ambiguous = sum(Path(file).stem.lower() == old_stem for file in files) > 1
                destination_ambiguous = any(file != old and Path(file).stem.lower() == new_stem
                                            for file in files)

                def rewrite(text: str) -> str:
                    def replace(match):
                        name, suffix = match[1].strip(), match[2]
                        ext = ".md" if name.lower().endswith(".md") else ""
                        reference = name[:-3] if ext else name
                        if reference.lower() == old[:-3].lower():
                            replacement = new[:-3]
                        elif reference.lower() == old_stem:
                            if ambiguous:
                                raise MarkdownError(409, "Enlaces ambiguos; usa rutas completas antes de renombrar")
                            replacement = new[:-3] if destination_ambiguous else Path(new).stem
                        else:
                            return match[0]
                        return "[[" + replacement + ext + suffix + "]]"
                    return LINK_PARTS.sub(replace, text)

                changes = []
                for file in files:
                    if file == old:
                        continue
                    before = self.read(file)["markdown"]
                    after = rewrite(before)
                    if after != before:
                        changes.append(LinkChange(ruta=file, before=before, after=after))
                record = RenameJournal(source=old, destination=new, original=original,
                                       renamed=rewrite(transform(original) if transform else original),
                                       changes=changes)
                content(record.renamed)
                for change in changes:
                    content(change.after)
                if len(json.dumps(record.model_dump(), ensure_ascii=False).encode("utf-8")) > 20_000_000:
                    raise MarkdownError(413, "Renombrado demasiado grande; divide los enlaces primero")
                self._backup(old, original)
                for change in changes:
                    self._backup(change.ruta, change.before)
                write_json(journal, record.model_dump())
            try:
                return self._apply_rename(journal, record)
            except OSError:
                raise MarkdownError(503, "Renombrado interrumpido; repite la misma operacion. "
                                    "Se conservan journal y copias previas") from None

    def _apply_rename(self, journal: Path, record: RenameJournal) -> dict:
        source, _ = self.path(record.source)
        target, _ = self.path(record.destination)
        if source.exists() and self.read(record.source)["markdown"] != record.original:
            raise MarkdownError(409, "El origen cambio durante el renombrado; no se sobrescribe")
        if target.exists():
            if self.read(record.destination)["markdown"] != record.renamed:
                raise MarkdownError(409, "El destino cambio durante el renombrado; se conserva")
        else:
            if not source.exists():
                raise MarkdownError(409, "Faltan origen y destino; conserva journal para recuperar")
            target.parent.mkdir(parents=True, exist_ok=True)
            with target.open("xb") as stream:
                stream.write(content(record.renamed))
                stream.flush()
                os.fsync(stream.fileno())
        for change in record.changes:
            before = self.read(change.ruta)["markdown"]
            if before == change.after:
                continue
            if before != change.before:
                raise MarkdownError(409, "Un enlace cambio fuera del panel; no se sobrescribe")
            path, _ = self.path(change.ruta)
            atomic_write(path, content(change.after))
        if source.exists():
            if self.read(record.source)["markdown"] != record.original:
                raise MarkdownError(409, "El origen cambio antes de completar; se conserva")
            if self.read(record.destination)["markdown"] != record.renamed:
                raise MarkdownError(409, "El destino cambio antes de completar; se conserva")
            source.unlink()
        record.complete = True
        write_json(journal, record.model_dump())
        return dict(ruta=record.destination, enlacesActualizados=[change.ruta for change in record.changes])

    def _rewrite(self, relative: str, transform):
        """Cambia un documento existente con copia previa; devuelve (antes, despues) o None si no cambia."""
        with file_lock(local_factory(self.home) / "markdown.lock"):
            self._ready()
            before = self.read(relative)
            after = transform(before["markdown"])
            if after == before["markdown"]:
                return None
            path, relative = self.path(relative)
            self._backup(relative, before["markdown"])
            if self.read(relative)["version"] != before["version"]:
                raise MarkdownError(409, "El documento cambio durante el guardado; no se sobrescribe")
            atomic_write(path, content(after))
            return after

    def change_spec_state(self, ruta: str, estado: str, confirmed: bool) -> dict:
        """Cambia solo «**Estado**:» de una SPEC-nnn entre Borrador y Aprobada."""
        if confirmed is not True:
            raise MarkdownError(400, "Falta la confirmacion expresa")
        if estado not in ("Borrador", "Aprobada"):
            raise MarkdownError(400, "El estado debe ser Borrador o Aprobada")
        _, relative = self.path(ruta)
        if not re.search(r"(^|/)SPEC-\d+[^/]*\.md$", relative, re.I):
            raise MarkdownError(403, "Solo se puede cambiar el estado de specs SPEC-nnn")
        current = self.read(relative)["markdown"]
        found = re.search(r"(?m)^(\*\*Estado\*\*:[ \t]*)([^\r\n]*)", current)
        if not found:
            raise MarkdownError(409, "La spec no tiene linea «**Estado**:»; editala a mano")
        actual = (re.search(r"\w+", found[2], re.ASCII) or [""])[0]
        if actual not in ("Borrador", "Aprobada"):
            raise MarkdownError(409, f"La spec esta «{actual}»: ese estado lo gestiona la factory")
        if actual == estado:
            return dict(ruta=relative, estado=estado, sinCambios=True)
        new = "Aprobada (" + datetime.now(timezone.utc).date().isoformat() + ")" if estado == "Aprobada" else "Borrador"
        after = self._rewrite(relative, lambda text: text.replace(found[0], found[1] + new, 1))
        return dict(ruta=relative, estado=estado, version=version(after))

    TASK_FIELDS = {"prioridad": ("urgente",), "tipo": ("hotfix",), "riesgo": ("alto", "bajo")}

    def change_task_field(self, ruta: str, campo: str, valor: str, confirmed: bool) -> dict:
        """Pone o quita prioridad: urgente / tipo: hotfix y fija el riesgo en una tarea pendiente."""
        if confirmed is not True:
            raise MarkdownError(400, "Falta la confirmacion expresa")
        if not isinstance(campo, str) or campo not in self.TASK_FIELDS:
            raise MarkdownError(400, "Solo se pueden cambiar «prioridad», «tipo» y «riesgo»")
        allowed = self.TASK_FIELDS[campo]
        if not isinstance(valor, str) or (valor not in allowed if campo == "riesgo" else valor not in ("", allowed[0])):
            raise MarkdownError(400, f"El valor de «{campo}» debe ser «{'» o «'.join(allowed)}»"
                                + ("" if campo == "riesgo" else " o vacio"))
        _, relative = self.path(ruta)
        if not re.search(r"(^|/)tasks/pending/T-\d+[^/]*\.md$", relative, re.I):
            raise MarkdownError(403, "Solo se pueden editar tareas pendientes (tasks/pending/T-nnn)")
        current = self.read(relative)["markdown"]
        front = re.match(r"^(\ufeff?)---\r?\n([\s\S]*?)\r?\n---", current)
        if not front:
            raise MarkdownError(409, "La tarea no tiene frontmatter; editala a mano")
        body = re.sub(rf"(?mi)^{campo}:.*(?:\r?\n|$)", "", front[2], count=1).rstrip()
        if valor:
            body += f"\n{campo}: {valor}"
        out = f"{front[1]}---\n{body}\n---{current[front.end():]}"
        if out == current:
            return dict(ruta=relative, campo=campo, valor=valor, sinCambios=True)
        after = self._rewrite(relative, lambda text: out)
        return dict(ruta=relative, campo=campo, valor=valor, version=version(after))

    def resolve_doubt(self, ruta: str, confirmed: bool) -> dict:
        if confirmed is not True:
            raise MarkdownError(400, "Falta la confirmacion expresa")
        _, relative = self.path(ruta)
        if (not re.fullmatch(r"revisar/[^/]+\.md", relative, flags=re.I)
                or relative.lower().endswith("-bloqueada.md")):
            raise MarkdownError(403, "Solo se pueden resolver dudas directas de revisar")
        _, pending = self._journal()
        if pending is not None and not pending.complete:
            if pending.source != relative or not pending.destination.startswith("revisar/resueltas/"):
                raise MarkdownError(409, "Otro renombrado esta pendiente de recuperacion")
            return {"ruta": self.rename(relative, pending.destination)["ruta"]}
        day = datetime.now(timezone.utc).date().isoformat()
        def resolved(text: str) -> str:
            match = re.match(r"^(\ufeff?)---\r?\n([\s\S]*?)\r?\n---", text)
            metadata = f"estado: resuelta\nresuelta: {day}\n"
            if match:
                body = re.sub(r"^(?:estado|resuelta):.*(?:\r?\n)?", "", match[2],
                              flags=re.M | re.I).rstrip()
                return match[1] + "---\n" + body + "\n" + metadata + "---" + text[match.end():]
            return "---\n" + metadata + "---\n" + text
        for number in range(1, 100):
            name = Path(relative).stem + (f"-{number}" if number > 1 else "") + ".md"
            destination = "revisar/resueltas/" + name
            path, _ = self.path(destination)
            if path.exists():
                continue
            return {"ruta": self.rename(relative, destination, transform=resolved)["ruta"]}
        raise MarkdownError(409, "Demasiadas dudas resueltas con ese nombre")
