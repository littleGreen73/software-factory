import re
from dataclasses import dataclass, field
from pathlib import Path

from .document_views import clean_markdown, truncate

TASK_DIRECTORY = "03_Arquitectura_y_Codigo/tasks/"
SPEC_DIRECTORY = "02_Requisitos_y_Consultoria/specs/"
TASK_STATES = ("pending", "done", "blocked", "discarded", "waiting")


@dataclass(frozen=True)
class ProjectSource:
    documents: dict[str, str]
    tasks: list[dict]
    specs: list[dict]
    excluded_task_ids: frozenset[str]
    task_times: dict[str, float] = field(default_factory=dict)


def record_kind(relative: str) -> str | None:
    if re.fullmatch(r"02_Requisitos_y_Consultoria/specs/SPEC-[0-9]+[^/]*\.md", relative):
        return "spec"
    if re.fullmatch(r"03_Arquitectura_y_Codigo/tasks/(pending|done|blocked|discarded|waiting)/T-[0-9]+[^/]*\.md",
                    relative):
        return "task"
    return None


def capture(pattern: str, text: str, default="", flags=re.M):
    match = re.search(pattern, text, flags)
    return match[1] if match else default


def unique(values) -> list:
    return list(dict.fromkeys(values))


def norm_phase(value: str) -> str | None:
    match = re.search(r"\bF(?:ase)?\s*([0-9]+)\s*([a-z])?\b", value, re.I | re.ASCII)
    return f"F{match[1]}{(match[2] or '').lower()}" if match else None


def spec_metadata(filename: str, text: str) -> dict:
    text = text.removeprefix("\ufeff")
    identifier = capture(r"^(SPEC-[0-9]+)", filename)
    phase = capture(r"^\*\*Fase\*\*:\s*(.+)$", text)
    state = capture(r"^\*\*Estado\*\*:\s*([A-Za-z0-9_]+)", text, "Borrador")
    return dict(id=identifier,
                titulo=capture(r"^#\s+SPEC-[0-9]+\s*·\s*(.+)$", text, filename).strip(),
                estado=state, aprobada=state in ("Aprobada", "Implementada"),
                factory=bool(re.search(r"\[\[T-[0-9]+", capture(r"^\*\*Origen\*\*:\s*(.+)$", text))),
                rf=unique(re.findall(r"RF-[0-9]+", capture(r"^\*\*Requisito\*\*:\s*(.+)$", text))),
                fase=norm_phase(phase), faseRaw=phase.strip(),
                frs=unique(re.findall(r"^- \*\*(FR-[0-9]+)\*\*", text, re.M)))


def task_metadata(filename: str, text: str, state: str) -> dict | None:
    text = text.removeprefix("\ufeff")
    identifier = capture(r"^(T-[0-9]+)", filename)
    if not identifier:
        return None
    def field(name):
        return capture(r'^' + name + r':\s*"?(.*?)"?\s*$', text).strip()
    phase = capture(r"^origen:.*?\bF([0-9]+)", text, None)
    dependencies = unique(re.findall(r"T-[0-9]+", capture(r"Depende de:\s*([^\r\n]*)", text,
                                                         flags=re.I)))
    return dict(id=identifier, k=state, archivo=filename, titulo=field("titulo") or identifier,
                motivo=field("motivo"), fecha=field("descartada"), origen=field("origen"),
                stub=bool(re.search(r"^stub:\s*true", text, re.M)),
                espera=bool(re.search(r"^en_espera:\s*(true|si|sí)\b", text, re.M | re.I | re.ASCII)),
                motivoEspera=field("en_espera_motivo"),
                riesgo="alto" if re.search(r"^riesgo:\s*alto", text, re.M) else "bajo",
                proyecto=capture(r'^proyecto:\s*"?([A-Za-z0-9_-]+)', text),
                faseN=int(phase) if phase is not None else None,
                depende=[item for item in dependencies if item != identifier],
                urgente=bool(re.search(r'^prioridad:\s*"?urgente\b|^tipo:\s*"?hotfix\b', text,
                                      re.M | re.I | re.ASCII)),
                prioridadUrgente=bool(re.search(r'^prioridad:\s*"?urgente\b', text, re.M | re.I | re.ASCII)),
                hotfix=bool(re.search(r'^tipo:\s*"?hotfix\b', text, re.M | re.I | re.ASCII)),
                spec=capture(r"^spec:\s*(SPEC-[0-9]+)", text, None))


def metadata(relative: str, text: str) -> dict | None:
    kind = record_kind(relative)
    if kind == "spec":
        return spec_metadata(Path(relative).name, text)
    if kind == "task":
        return task_metadata(Path(relative).name, text, relative.split("/")[2])
    return None


def rf_title(rest: str) -> str:
    rest = clean_markdown(re.sub(r"^[\s:·|\-–—.)*#]+", "", rest))
    return truncate(re.split(r"\s\|\s|\s{2,}", rest)[0], 90)


def fr_detail(text: str) -> list[dict]:
    result, seen = [], set()
    for line, value in enumerate(text.split("\n"), 1):
        match = re.match(r"^- \*\*(FR-[0-9]+)\*\*:?\s*(.*)$", value)
        if match and match[1] not in seen:
            result.append(dict(id=match[1], titulo=re.split(r"\s[—–]\s", rf_title(match[2]))[0].strip(),
                               linea=line))
            seen.add(match[1])
    return result


def rf_definitions(text: str) -> list[dict]:
    result, seen = [], set()
    for line, value in enumerate(text.split("\n"), 1):
        match = re.match(r"^\s*(?:#{1,6}\s*|[-*]\s*|\|\s*)?\**\s*(RF-[0-9]+)\b\**(.*)$", value, re.ASCII)
        if match and match[1] not in seen:
            result.append(dict(id=match[1], titulo=rf_title(match[2]), linea=line))
            seen.add(match[1])
    return result


def tec_records(documents: dict[str, str]) -> list[dict]:
    result = []
    for relative, text in documents.items():
        if not re.fullmatch(r"03_Arquitectura_y_Codigo/TEC-[^/]*\.md", relative):
            continue
        phase = ""
        for line in text.removeprefix("\ufeff").splitlines():
            heading = re.match(r"^###\s+(F[0-9]+[A-Za-z0-9_]?)\s*·\s*(.+?)\s*(\(|$)", line)
            if heading:
                phase = heading[1] + " · " + heading[2]
                continue
            if not re.match(r"^\|\s*T-[0-9]+\s*\|", line):
                continue
            cells = [cell.strip() for cell in line.split("|")[1:-1]]
            if len(cells) != 8:
                continue
            result.append(dict(zip(("id", "titulo", "labels", "horas", "depende", "rf", "entorno", "hecho"), cells),
                               fase=phase, tec=Path(relative).name,
                               spec=capture(r"(SPEC-[0-9]+)", cells[5], None)))
    return result
