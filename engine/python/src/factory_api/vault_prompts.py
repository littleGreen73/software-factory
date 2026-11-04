import logging
import re
import stat
from pathlib import Path

from factory_core.tools import MAX_FILE
from .markdown import MarkdownError, linked
from .queries import text

logger = logging.getLogger(__name__)
NAME = re.compile(r"[A-Za-z0-9_-]+\.md")


def directory(vault: Path):
    folder = vault / "prompts"
    if linked(folder):
        raise MarkdownError(409, "La carpeta de prompts no puede ser un enlace")
    return folder


def catalog(vault: Path) -> list[str]:
    folder = directory(vault)
    names = []
    try:
        for count, path in enumerate(folder.iterdir(), 1):
            if count > 10_000:
                raise MarkdownError(409, "Demasiadas entradas en prompts; reduce el catalogo antes de ejecutar")
            if not NAME.fullmatch(path.name):
                continue
            if linked(path):
                raise MarkdownError(409, "Los prompts ejecutables no pueden ser enlaces")
            if path.is_file():
                names.append(path.name)
                if len(names) > 1000:
                    raise MarkdownError(409, "Hay mas de 1000 prompts; reduce el catalogo antes de ejecutar")
    except FileNotFoundError:
        return []
    except OSError as error:
        logger.error("No se pudo listar prompts (%s)", type(error).__name__)
        raise MarkdownError(503, "No se pudo consultar la carpeta de prompts") from None
    return sorted(names)


def arguments(args: dict) -> dict:
    if not isinstance(args, dict) or set(args) - {"prompt", "nota"}:
        raise MarkdownError(400, "Parametros de prompt no admitidos")
    name = args.get("prompt")
    if not isinstance(name, str) or len(name) > 255 or not NAME.fullmatch(name):
        raise MarkdownError(400, "Nombre de prompt no valido")
    return dict(prompt=name, nota=text(args.get("nota", ""), 300, required=False))


def read(vault: Path, name: str) -> str:
    arguments(dict(prompt=name))
    path = directory(vault) / name
    if linked(path):
        raise MarkdownError(409, "El prompt no puede ser un enlace")
    try:
        info = path.stat()
        if not stat.S_ISREG(info.st_mode) or info.st_size > MAX_FILE:
            raise MarkdownError(409, "El prompt debe ser un fichero regular de hasta 200 KB")
        raw = path.read_bytes()
        if len(raw) > MAX_FILE:
            raise MarkdownError(409, "El prompt cambio de tamano; vuelve a revisarlo")
        value = raw.decode("utf-8-sig")
    except FileNotFoundError:
        raise MarkdownError(404, "El prompt no existe en la boveda del proyecto") from None
    except UnicodeError:
        raise MarkdownError(409, "El prompt debe usar UTF-8 valido") from None
    except OSError as error:
        logger.error("No se pudo leer prompt (%s)", type(error).__name__)
        raise MarkdownError(503, "No se pudo leer el prompt de la boveda") from None
    if not value.strip() or "\0" in value:
        raise MarkdownError(409, "El prompt esta vacio o contiene NUL")
    return value
