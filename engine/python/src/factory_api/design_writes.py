import base64
import binascii
import json
import re
from datetime import datetime, timezone
from pathlib import PureWindowsPath

from fastapi import APIRouter, Request

from factory_core.mutations import MutationError, MutationTransaction, ensure_no_mutation
from factory_core.storage import exclusive_write
from .document_index import DocumentIndex
from .document_views import truncate
from .markdown import MarkdownError, MarkdownStore, content, linked
from .records import TASK_DIRECTORY, tec_records
from .task_routes import one_line, slug, task_owner, yaml_string

router = APIRouter()
REQ = "02_Requisitos_y_Consultoria/"
PROPOSALS = "01_Comercial_y_Propuestas/"
EXTENSIONS = {".md", ".txt", ".csv", ".json", ".pdf", ".docx", ".xlsx", ".pptx", ".png", ".jpg", ".jpeg"}
MAX_UPLOAD = 10 * 1024 * 1024


def unique_file(store: MarkdownStore, base: str, extension: str, raw: bytes) -> str:
    for number in range(1, 100):
        relative = base + (f"-{number}" if number > 1 else "") + extension
        # Validate ancestors through the existing Markdown confinement, then the binary leaf.
        placeholder, _ = store.path(relative[:-len(extension)] + ".md")
        target = placeholder.with_suffix(extension)
        if linked(target):
            raise MarkdownError(403, "El destino no puede ser un enlace")
        try:
            exclusive_write(target, raw)
            return "vault/" + relative
        except FileExistsError:
            continue
    raise MarkdownError(409, "Demasiados duplicados en el destino")


def number(names, pattern, width):
    values = [int(match[1]) for name in names if (match := re.match(pattern, name))]
    return str(max(values, default=0) + 1).zfill(width)


def template(store, relative):
    try:
        return store.read(relative)["markdown"]
    except MarkdownError as error:
        if error.status == 404:
            raise MarkdownError(409, "Falta la plantilla requerida en la boveda") from None
        raise


def create_document(store: MarkdownStore, selected, project: str, kind, fields: dict) -> str:
    title = one_line(fields.get("titulo") or fields.get("cliente"))
    if not title:
        raise MarkdownError(400, "Falta el titulo")
    for key in ("fase", "resultado", "rf", "origen", "spec", "riesgo", "criterios", "que"):
        if key in fields and not isinstance(fields[key], str):
            raise MarkdownError(400, "Los campos del documento deben ser texto")
    now = datetime.now().astimezone()
    date = now.strftime("%d/%m/%Y")
    files = store.files()
    phase = fields.get("fase", "")
    if kind == "propuesta":
        identifier = number([path.removeprefix(PROPOSALS) for path in files if path.startswith(PROPOSALS)],
                            r"^PROP-(\d+)", 2)
        text = template(store, PROPOSALS + "PLANTILLA_PROPUESTA_COMERCIAL.md")
        text = text.replace("[Nombre del Cliente]", title, 1).replace("[Fecha]", date, 1)
        base = PROPOSALS + f"PROP-{identifier}-{slug(title)}"
    elif kind == "req":
        if not re.fullmatch(r"F[0-9]+[a-z]?", phase):
            raise MarkdownError(400, "Indica la fase del REQ")
        result = one_line(fields.get("resultado"), 1000)
        if not result:
            raise MarkdownError(400, "Indica el resultado de negocio esperado")
        names = [path.removeprefix(REQ) for path in files
                 if path.startswith(REQ) and "PLANTILLA" not in path.upper()]
        identifier = number(names, rf"^REQ-{phase}-(\d+)", 2)
        text = template(store, REQ + "REQ-F1-01_PLANTILLA_REQUISITOS.md")
        text = text.replace("[REQ-F1-01]", f"[REQ-{phase}-{identifier}]", 1)
        text = text.replace("[Nombre del Requisito]", title, 1)
        text = re.sub(r"\*\*Fase(?::\*\*|\*\*:)\s*[^|\r\n]+", lambda _: f"**Fase:** {phase} ", text, count=1)
        text = re.sub(r"^\*\*Incremento:\*\*.*$", lambda _: f"**Incremento:** {phase} · {title}", text, count=1, flags=re.M)
        text = re.sub(r"^\*\*Resultado de negocio esperado:\*\*.*\r?\n", "", text, count=1, flags=re.M)
        text = re.sub(r"^#### 1\..*$", lambda match: match[0] + "\n\n**Resultado de negocio esperado:** " + result,
                      text, count=1, flags=re.M)
        base = REQ + f"REQ-{phase}-{identifier}-{slug(title)}-Requisitos"
    elif kind == "spec":
        if phase and not re.fullmatch(r"F[0-9]+[a-z]?", phase):
            raise MarkdownError(400, "La fase de la spec no es valida")
        identifier = number([path.removeprefix(REQ + "specs/") for path in files
                             if path.startswith(REQ + "specs/")], r"^SPEC-(\d+)", 3)
        reference = fields.get("rf", "")
        reference = reference if re.fullmatch(r"RF-[0-9]+", reference) else "sin RF"
        text = template(store, REQ + "SPEC-01_PLANTILLA_ESPECIFICACIONES.md")
        text = re.sub(r"<!--[\s\S]*?-->\s*", "", text, count=1)
        text = text.replace("# SPEC-NNN · [Nombre de la función]", f"# SPEC-{identifier} · {title}", 1)
        text = text.replace("**Creada**: DD/MM/AAAA · **Revisada**: DD/MM/AAAA",
                            f"**Creada**: {date} · **Revisada**: {date}", 1)
        for name, value in (("Estado", "Borrador"), ("Fase", phase or "sin fase asignada"),
                            ("Requisito", reference), ("Origen", one_line(fields.get("origen")) or "Panel de Diseño")):
            text = re.sub(r"^\*\*" + name + r"\*\*:.*$", lambda _, n=name, v=value: f"**{n}**: {v}",
                          text, count=1, flags=re.M)
        base = REQ + f"specs/SPEC-{identifier}-{slug(title)}"
    elif kind == "tarea":
        owner = task_owner(selected.config, project)
        with DocumentIndex(store) as index:
            index.sync()
            with index.snapshot():
                docs = {path: index.cached_text(path) for path in index.files()
                        if re.fullmatch(r"03_Arquitectura_y_Codigo/TEC-[^/]*\.md", path)}
        names = [path.rsplit("/", 1)[-1] for path in files if path.startswith(TASK_DIRECTORY)]
        names += [task["id"] + "-" for task in tec_records(docs)]
        identifier = number(names, r"^T-(\d+)", 3)
        reference = fields.get("spec", "")
        reference = f"spec: {reference}\n" if re.fullmatch(r"SPEC-[0-9]+", reference) else ""
        criteria = [line.strip() for line in fields.get("criterios", "").splitlines() if line.strip()][:20]
        criteria = "\n".join("- [ ] " + one_line(line, 300) for line in criteria) or "- [ ] Tests en verde"
        text = (f"---\nid: T-{identifier}\ntitulo: {yaml_string(title)}\n"
                f"riesgo: {'alto' if fields.get('riesgo') == 'alto' else 'bajo'}\n"
                f"proyecto: {owner}\n{reference}estado: pendiente\n---\n## Qué se pide\n"
                f"{truncate(fields.get('que') or title, 4000)}\n\n## Criterio de «hecho»\n{criteria}\n")
        base = TASK_DIRECTORY + f"pending/T-{identifier}-{slug(title)}"
    else:
        raise MarkdownError(400, "Tipo de documento desconocido")
    return unique_file(store, base, ".md", content(text))


@router.post("/api/design/new", status_code=201)
@router.post("/api/design/upload", status_code=201)
def create_design(request: Request, body: dict):
    upload = request.url.path.endswith("/upload")
    if not upload and len(json.dumps(body, ensure_ascii=True)) > 65536:
        raise MarkdownError(413, "Solicitud de documento demasiado grande")
    selected = request.app.state.registry.project(body.get("project"))
    store = MarkdownStore(selected)
    transaction = MutationTransaction(request.app.state.engine, selected.home, selected.vault)
    try:
        with transaction.locked():
            ensure_no_mutation(transaction.engine)
            store._ready()
            if not upload:
                fields = body.get("fields", {})
                if not isinstance(fields, dict):
                    raise MarkdownError(400, "Los campos del documento deben ser un objeto")
                return dict(creado=create_document(store, selected, body["project"], body.get("kind"), fields))
            filename, encoded = body.get("filename"), body.get("contentBase64")
            if not isinstance(filename, str) or not isinstance(encoded, str):
                raise MarkdownError(400, "Indica nombre y contenido base64 del fichero")
            name = PureWindowsPath(filename)
            extension = name.suffix.lower()
            if extension not in EXTENSIONS:
                raise MarkdownError(400, "Extension no permitida")
            if len(encoded) > ((MAX_UPLOAD + 2) // 3) * 4:
                raise MarkdownError(413, "Maximo 10 MB")
            try:
                raw = base64.b64decode(encoded, validate=True)
            except (ValueError, binascii.Error):
                raise MarkdownError(400, "Contenido base64 no valido") from None
            if not raw:
                raise MarkdownError(400, "Fichero vacio")
            if len(raw) > MAX_UPLOAD:
                raise MarkdownError(413, "Maximo 10 MB")
            today = datetime.now(timezone.utc).date().isoformat()
            return dict(creado=unique_file(store, REQ + "inputs_cliente/" + today + "_" + slug(name.stem),
                                          extension, raw))
    except (MutationError, TimeoutError) as error:
        raise MarkdownError(503, str(error)) from None
