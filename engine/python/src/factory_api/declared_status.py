import math
import re
import unicodedata
from datetime import datetime, timedelta, timezone

from .document_views import clean_markdown
from .markdown import MarkdownError
from .records import capture, norm_phase


def normalize(value: str) -> str:
    return re.sub(r"[\u0300-\u036f]", "", unicodedata.normalize("NFD", value)).lower()


def number(value: str) -> float:
    match = re.match(r"\s*([+-]?(?:[0-9]+\.?[0-9]*|\.[0-9]+)(?:e[+-]?[0-9]+)?)",
                     str(value).replace(",", ".", 1), re.I)
    result = float(match[1]) if match else 0
    return result if math.isfinite(result) else 0


def parse_date(value: str) -> datetime | None:
    match = re.search(r"([0-9]{4})-([0-9]{2})-([0-9]{2})", value)
    if match:
        year, month, day = map(int, match.groups())
    else:
        match = re.search(r"([0-9]{1,2})/([0-9]{1,2})/([0-9]{4})", value)
        if not match:
            return None
        day, month, year = map(int, match.groups())
    if year < 100:
        year += 1900
    try:
        return datetime(year + (month - 1) // 12, (month - 1) % 12 + 1, 1,
                        tzinfo=timezone.utc) + timedelta(days=day - 1)
    except (ValueError, OverflowError):
        raise MarkdownError(409, "Fecha del STATUS fuera del rango admitido") from None


def _cells(line: str) -> list[str]:
    line = line.strip().replace("\\|", "\x01")
    line = line.removeprefix("|").removesuffix("|")
    return [clean_markdown(cell.replace("\x01", "|")) for cell in line.split("|")]


def _tables(lines: list[str]) -> list[dict]:
    result, heading, index = [], "", 0
    separator = r"^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$"
    while index < len(lines):
        line = lines[index]
        if re.match(r"^#{1,6}\s", line):
            heading = re.sub(r"^#+\s*", "", line)
        if (line.strip().startswith("|") and index + 1 < len(lines)
                and re.match(separator, lines[index + 1]) and "-" in lines[index + 1]):
            table = dict(heading=heading, header=_cells(line), rows=[])
            index += 2
            while index < len(lines) and lines[index].strip().startswith("|"):
                table["rows"].append(_cells(lines[index]))
                index += 1
            result.append(table)
        else:
            index += 1
    return result


def _column(table: dict, pattern: str) -> int:
    return next((index for index, cell in enumerate(table["header"])
                 if re.search(pattern, normalize(cell))), -1)


def _value(row: list[str], index: int) -> str:
    return row[index] if 0 <= index < len(row) else ""


def _without_symbols(value: str, *, digits: bool = True) -> str:
    start = next((index for index, char in enumerate(value)
                  if char.isalpha() or digits and char in "0123456789"), len(value))
    return value[start:]


def parse_status(text: str) -> dict:
    lines = text.replace("\r", "").split("\n")
    header = {}
    for line in lines[:20]:
        for match in re.finditer(r"\*\*([^*]+?)\*\*\s*(.*?)(?=\s*(?:·|\|)?\s*\*\*[^*]+?\*\*|$)", line):
            key = re.sub(r"[^a-z\s]", "", normalize(match[1])).strip()
            if key:
                header[key] = re.sub(r"[·|\s]+$", "", clean_markdown(match[2])).strip()
    title = next((line for line in lines if re.match(r"^#\s", line)), "")
    title = _without_symbols(re.sub(r"^#\s*", "", title), digits=False).strip()
    tables = _tables(lines)
    phases_table = next((table for table in tables if _column(table, r"^fase|modulo") >= 0
                         and _column(table, r"progreso") >= 0), None)
    phases, total = [], None
    if phases_table:
        for row in phases_table["rows"]:
            name = _without_symbols(row[0]).strip()
            percent = capture(r"\(([0-9]+)\s*%\)", _value(row, _column(phases_table, r"progreso")), None)
            hours = re.search(r"([0-9]+(?:[.,][0-9]+)?)\s*h\s*/\s*([0-9]+(?:[.,][0-9]+)?|\?)",
                              _value(row, _column(phases_table, r"horas")))
            state = _value(row, _column(phases_table, r"^estado"))
            item = dict(nombre=name, codigo=norm_phase(name),
                        responsable=_value(row, _column(phases_table, r"respons")),
                        pct=int(percent) if percent is not None else None,
                        horasHechas=number(hours[1]) if hours else None,
                        horasTotal=number(hours[2]) if hours and hours[2] != "?" else None,
                        deadline=_value(row, _column(phases_table, r"deadline|fecha")),
                        estado="done" if "✅" in state or percent is not None and int(percent) == 100 else "active"
                        if "🔄" in state else "paused" if "⏸" in state else "pending")
            if re.search(r"proyecto completo|🏁", row[0], re.I):
                total = item
            else:
                phases.append(item)
    specs_table = next((table for table in tables if _column(table, r"^spec") >= 0
                        and _column(table, r"^estado") >= 0), None)
    specs = [dict(spec=_value(row, _column(specs_table, r"^spec")),
                  rf=_value(row, _column(specs_table, r"^rf")),
                  fase=_value(row, _column(specs_table, r"^fase")),
                  estado=_value(row, _column(specs_table, r"^estado")))
             for row in specs_table["rows"]] if specs_table else []
    audit = next((table for table in tables if "auditor" in normalize(table["heading"])
                  and len(table["header"]) >= 3), None)
    audit = dict(fecha=capture(r"\(([^)]+)\)", audit["heading"]),
                 filas=[dict(fuente=_value(row, 0), comprobado=_value(row, 1),
                             resultado=_value(row, 2)) for row in audit["rows"]]) if audit else dict(fecha="", filas=[])
    sections = dict(bloqueos=[], pendientes=[], riesgos=[], objetivos=[])
    current = None
    for line in lines:
        if re.match(r"^#{1,6}\s", line):
            current = next((key for key in sections if key in normalize(line)), None)
            continue
        match = re.match(r"^\s*(?:[-*]|[0-9]+\.)\s+(?:\[( |x|X)\]\s*)?(.*)$", line) if current else None
        if match and match[2].strip() and not re.match(r"^_?ninguno", match[2].strip(), re.I):
            sections[current].append(dict(texto=clean_markdown(match[2]),
                                           hecho=match[1] != " " if match[1] else None))
    updated = parse_date(header.get("ultima actualizacion", ""))
    return dict(plantilla="<Proyecto>" in text, titulo=title, tipo=header.get("tipo", ""),
                ultimaActualizacion=updated.date().isoformat() if updated else "",
                deadlineFinal=header.get("deadline final", ""),
                faseActiva=_without_symbols(header.get("fase activa actual", "")),
                fases=phases, total=total, specs=specs, auditoria=audit, **sections)
