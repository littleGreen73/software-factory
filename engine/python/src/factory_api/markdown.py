import hashlib
import os
import re
import unicodedata
import uuid
from pathlib import Path

from factory_core.configuration import Project
from factory_core.storage import atomic_write, file_lock, write_json

MAX_MD = 400_000
SKIP = {".obsidian", ".git", ".factory", "node_modules", ".trash"}
WIKILINK = re.compile(r"\[\[([^\]|#\n]+)(?:#[^\]\n]*)?(?:\|[^\]\n]*)?\]\]")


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

    def save(self, ruta: str, markdown: str, expected: str) -> dict:
        raw = content(markdown)
        with file_lock(local_factory(self.home) / "markdown.lock"):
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
