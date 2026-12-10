import re
from pathlib import Path

from .markdown import MAX_MD, MarkdownError, MarkdownStore

DOCS = {
    "bitacora": ("03_Arquitectura_y_Codigo/BITACORA.md", "Bitácora"),
    "log": ("log.md", "Registro de compilaciones del wiki"),
    "status": ("00_STATUS_CLIENTE.md", "Panel de estado (STATUS)"),
}
WIKI = {
    "indice": ("Índice", "index.md", True),
    "glosario": ("Glosario", "wiki/glosario.md", True),
    "temas": ("Temas", "wiki/temas", False),
    "contexto": ("Contexto", "wiki/contexto", False),
    "lecciones": ("Lecciones", "wiki/lecciones", False),
    "reuniones": ("Reuniones", "wiki/reuniones", False),
    "dudas": ("Dudas", "revisar", False),
}
GUIDES = {
    "uso": ("GUIA_DE_USO.md", "Guía de uso"),
    "configuracion": ("GUIA_CONFIGURACION.md", "Guía de configuración"),
}
FRONTMATTER = re.compile(r"^---\r?\n([\s\S]*?)\r?\n---")


def truncate(text: str, units: int) -> str:
    raw = text.encode("utf-16-le")[:units * 2]
    if raw and 0xD800 <= int.from_bytes(raw[-2:], "little") <= 0xDBFF:
        raw = raw[:-2]
    return raw.decode("utf-16-le")


def doc_title(text: str, name: str) -> str:
    text = text.removeprefix("\ufeff")
    fm = FRONTMATTER.match(text)
    title = re.search(r'^(?:titulo|title):\s*"?(.+?)"?\s*$', fm[1], re.M | re.I) if fm else None
    heading = re.search(r"^#\s+(.+?)\s*#*\s*$", text, re.M)
    result = (title[1].strip() if title and title[1].strip() else heading[1].strip()
              if heading else re.sub(r"\.md$", "", name, flags=re.I))
    return truncate(result, 140)


def clean_markdown(text: str) -> str:
    text = re.sub(r"\[\[[^\]|]*\\?\|([^\]]+)\]\]", r"\1", text)
    text = re.sub(r"\[\[([^\]]+)\]\]", r"\1", text)
    text = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", text)
    return text.replace("**", "").replace("`", "").strip()


def doubt_info(text: str, name: str) -> dict:
    text = text.removeprefix("\ufeff")
    fm = FRONTMATTER.match(text)
    body = text[fm.end():] if fm else text
    description = next((line.strip() for line in body.splitlines() if line.strip()
                        and not line.strip().startswith("#")
                        and not re.fullmatch(r"[-*_]{3,}", line.strip())), "")
    origin = re.search(r"^(?:origen|fuentes?|source):\s*(.+)$", fm[1], re.M | re.I) if fm else None
    origin = re.sub(r'^["[\s]+|["\]\s]+$', "", origin[1]) if origin else ""
    return dict(titulo=doc_title(text, name), descripcion=truncate(clean_markdown(description), 220),
                origen=truncate(clean_markdown(origin), 160))


def page(text: str, relative: str, *, doubt: bool = False) -> dict:
    text = text.removeprefix("\ufeff")
    fm = re.match(r"^---\r?\n([\s\S]*?)\r?\n---\r?\n?", text)
    fields = re.findall(r"^([A-Za-z_áéíóúñ-]+):\s*(.*)$", fm[1], re.M) if fm else []
    result = dict(rel=relative, nombre=Path(relative).stem, titulo=doc_title(text, Path(relative).name),
                  fm=[[key, value.strip()] for key, value in fields],
                  markdown=truncate(text[fm.end():] if fm else text, 200_000))
    if doubt:
        result.update(doubt_info(text, Path(relative).name))
    return result


def project_document(store: MarkdownStore, name: str) -> dict:
    if name not in DOCS:
        raise MarkdownError(404, "Documento desconocido")
    relative, title = DOCS[name]
    return dict(titulo=title, markdown=store.read(relative)["markdown"].removeprefix("\ufeff"))


def wiki_group(store: MarkdownStore, group: str) -> dict:
    if group not in WIKI:
        raise MarkdownError(404, "Grupo del wiki desconocido")
    label, relative, single = WIKI[group]
    if single:
        text = store.read(relative)["markdown"].removeprefix("\ufeff")
        return dict(titulo=label, total=1, markdown=text, paginas=[page(text, relative)])
    directory = store.path(relative + "/placeholder.md")[0].parent
    try:
        paths = sorted(path for path in directory.iterdir() if path.is_file()
                       and path.name.endswith(".md") and not path.name.startswith("_")
                       and (group != "dudas" or not path.name.endswith("-bloqueada.md")))
    except FileNotFoundError:
        paths = []
    pages, fragments, used = [], [], 0
    for number, path in enumerate(paths):
        if number >= 200 and used >= MAX_MD:
            break
        route = relative + "/" + path.name
        text = store.read(route)["markdown"].removeprefix("\ufeff")
        if number < 200:
            pages.append(page(text, route, doubt=group == "dudas"))
        if used < MAX_MD:
            fragment = re.sub(r"^#{1,2}\s", "### ", text, flags=re.M).strip()
            fragment = "## " + path.stem + "\n\n" + fragment
            fragment = truncate(("\n\n---\n\n" if fragments else "") + fragment, MAX_MD - used)
            used += len(fragment.encode("utf-16-le")) // 2
            fragments.append(fragment)
    return dict(titulo=f"{label} ({len(paths)})", total=len(paths), markdown="".join(fragments),
                carpeta=relative, paginas=pages)
