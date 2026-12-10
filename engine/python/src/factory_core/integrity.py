import hashlib
import os
import shutil
import stat
import tempfile
from pathlib import Path
from typing import Callable


class IntegrityViolation(RuntimeError):
    pass


class RestoreFailure(RuntimeError):
    pass


def _linked(path: Path) -> bool:
    return path.is_symlink() or (hasattr(path, "is_junction") and path.is_junction())


def _files(root: Path):
    if _linked(root):
        raise IntegrityViolation("Raiz enlazada; no se permite tomar ni restaurar la fotografia")
    for directory, folders, files in os.walk(root, followlinks=False):
        for name in folders + files:
            path = Path(directory) / name
            if _linked(path):
                raise IntegrityViolation("Enlace en repositorio; requiere revision manual")
        for name in files:
            path = Path(directory) / name
            mode = path.stat().st_mode
            if not stat.S_ISREG(mode):
                raise IntegrityViolation("Entrada no regular en repositorio")
            yield path


def _signature(path: Path) -> tuple[str, int]:
    with path.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    return digest, stat.S_IMODE(path.stat().st_mode)


class Snapshot:
    """Private backup of explicit managed roots, including Git refs/index/objects."""

    def __init__(self, roots: list[Path], *, max_bytes: int = 512_000_000,
                 allow_file: Callable[[Path], bool] | None = None):
        unique = sorted({path.resolve(strict=True) for path in roots}, key=lambda path: len(path.parts))
        self.roots = [path for path in unique if not any(path != other and path.is_relative_to(other)
                                                       for other in unique)]
        self.backup = Path(tempfile.mkdtemp(prefix="factory-py-integrity-"))
        self.entries = []
        self.allow_file = allow_file
        size = 0
        try:
            for index, root in enumerate(self.roots):
                entries = {}
                for path in _files(root):
                    size += path.stat().st_size
                    if size > max_bytes:
                        raise IntegrityViolation("Repositorio demasiado grande para una fotografia segura")
                    relative = path.relative_to(root)
                    target = self.backup / str(index) / relative
                    target.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(path, target)
                    entries[relative] = _signature(target)
                self.entries.append(entries)
        except BaseException:
            self.close()
            raise

    def changed(self) -> bool:
        try:
            return any({path.relative_to(root): _signature(path) for path in _files(root)
                        if self.allow_file is None or not self.allow_file(path)}
                       != {relative: signature for relative, signature in entries.items()
                           if self.allow_file is None or not self.allow_file(root / relative)}
                       for root, entries in zip(self.roots, self.entries))
        except (IntegrityViolation, FileNotFoundError):
            return True

    def restore(self):
        try:
            for index, (root, entries) in enumerate(zip(self.roots, self.entries)):
                # Never traverse or recursively remove a link inserted by an agent.
                if _linked(root):
                    raise IntegrityViolation("La raiz fue sustituida por un enlace")
                for directory, folders, files in os.walk(root, topdown=True, followlinks=False):
                    for name in list(folders):
                        path = Path(directory) / name
                        if _linked(path):
                            if path.is_symlink():
                                path.unlink()
                            else:
                                path.rmdir()
                            folders.remove(name)
                    for name in files:
                        path = Path(directory) / name
                        if _linked(path) or path.relative_to(root) not in entries:
                            if not _linked(path):
                                path.chmod(path.stat().st_mode | stat.S_IWRITE)
                            path.unlink()
                for directory, _, _ in os.walk(root, topdown=False, followlinks=False):
                    path = Path(directory)
                    if path != root and not any(path.iterdir()):
                        path.rmdir()
                for relative, (_, mode) in entries.items():
                    target = root / relative
                    target.parent.mkdir(parents=True, exist_ok=True)
                    if target.exists():
                        target.chmod(target.stat().st_mode | stat.S_IWRITE)
                    shutil.copy2(self.backup / str(index) / relative, target)
                    target.chmod(mode)
                for directory, _, _ in os.walk(root, topdown=False, followlinks=False):
                    path = Path(directory)
                    if path != root and not any(path.iterdir()):
                        path.rmdir()
            allowed = self.allow_file
            self.allow_file = None
            changed = self.changed()
            self.allow_file = allowed
            if changed:
                raise IntegrityViolation("La fotografia restaurada no coincide")
        except (OSError, IntegrityViolation) as error:
            raise RestoreFailure(f"Restauracion incompleta; conservar copia en {self.backup}") from error

    def close(self):
        # Only this freshly created, private temporary backup is recursive cleanup.
        def writable_retry(function, name, error):
            if not isinstance(error, PermissionError):
                raise error
            Path(name).chmod(Path(name).stat().st_mode | stat.S_IWRITE)
            function(name)

        shutil.rmtree(self.backup, onexc=writable_retry)

    def __enter__(self):
        return self

    def __exit__(self, kind, value, traceback):
        if self.changed() or kind is not None and issubclass(kind, IntegrityViolation):
            self.restore()
            self.close()
            raise IntegrityViolation("El agente modifico archivos o metadatos Git; fotografia restaurada") from value
        self.close()
