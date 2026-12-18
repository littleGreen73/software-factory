"""Lint determinista de specs (hueco 1): estructura FR/EA antes de gastar vueltas de builder.

Solo motor Python (PowerShell queda congelado). Las reglas, mensajes y
marcadores viven en engine/rules/spec-lint.json; los casos de paridad en
engine/python/contracts/spec-lint-cases.json. No llama a ningun proveedor.
"""

import json
import re
from pathlib import Path

COMMENT = re.compile(r"<!--[\s\S]*?-->")
TITLE = re.compile(r"^#\s+SPEC-\d+\s*[·:–—-]\s*\S")
FR_LINE = re.compile(r"^\s*[-*]\s+\*\*(FR-\d+)\*\*\s*:?\s*(.*)$")
FR_TITLE = re.compile(r"^(.+?)\s+[—–-]\s+\S")
FR_REF = re.compile(r"(?<![A-Za-z0-9])(FR-\d+)(?!\d)")
EA_LINE = re.compile(r"\*\*(EA-\d+)\*\*")
DEBE = re.compile(r"\bDEBE\b")
DADO = re.compile(r"(?i)\bdado\b")
CUANDO = re.compile(r"(?i)\bcuando\b")
ENTONCES = re.compile(r"(?i)\bentonces\b")
ACLARACION = re.compile(r"(?i)\[NECESITA ACLARACI(?:Ó|O)N")
SEVERITY_RANK = {"blocker": 0, "should-fix": 1, "nit": 2}


def load_rules(engine: Path) -> dict:
    return json.loads((engine / "rules" / "spec-lint.json").read_text(encoding="utf-8-sig"))


def _lines(text: str) -> list[str]:
    text = text.removeprefix("﻿").replace("\r\n", "\n").replace("\r", "\n")
    text = COMMENT.sub(lambda match: "\n" * match.group().count("\n"), text)
    return text.split("\n")


def lint_spec(text: str, rules: dict) -> dict:
    """Devuelve {"ok": bool, "findings": [...]} ordenado por linea, regla y referencia."""
    lines = _lines(text)
    found: list[tuple[str, int, str]] = []

    if not any(TITLE.match(line) for line in lines):
        found.append(("SL01", 1, "SPEC"))

    frs: dict[str, int] = {}
    for number, line in enumerate(lines, 1):
        match = FR_LINE.match(line)
        if not match:
            continue
        fr, body = match.group(1), match.group(2)
        if fr in frs:
            found.append(("SL03", number, fr))
            continue
        frs[fr] = number
        if not FR_TITLE.match(body):
            found.append(("SL04", number, fr))
        if not DEBE.search(body):
            found.append(("SL05", number, fr))
    if not frs:
        found.append(("SL02", 1, "FR"))

    eas: dict[str, int] = {}
    covered: set[str] = set()
    for number, line in enumerate(lines, 1):
        match = EA_LINE.search(line)
        if not match:
            continue
        ea = match.group(1)
        if ea in eas:
            found.append(("SL07", number, ea))
            continue
        eas[ea] = number
        if not (DADO.search(line) and CUANDO.search(line) and ENTONCES.search(line)):
            found.append(("SL08", number, ea))
        for fr in FR_REF.findall(line):
            if fr in frs:
                covered.add(fr)
            else:
                found.append(("SL09", number, f"{ea}>{fr}"))
    if not eas:
        found.append(("SL06", 1, "EA"))
    elif frs:
        for fr, number in frs.items():
            if fr not in covered:
                found.append(("SL10", number, fr))

    markers = rules["marcadores"]
    for number, line in enumerate(lines, 1):
        if ACLARACION.search(line):
            found.append(("SL11", number, "ACLARACION"))
        for marker in markers:
            if marker in line:
                found.append(("SL12", number, marker))
                break

    findings = []
    for rule, number, ref in sorted(set(found), key=lambda item: (item[1], item[0], item[2])):
        meta = rules["reglas"][rule]
        findings.append(dict(regla=rule, severidad=meta["severidad"], linea=number, ref=ref,
                             mensaje=meta["mensaje"], arreglo=meta["arreglo"]))
    blockers = sum(item["severidad"] == "blocker" for item in findings)
    return dict(ok=blockers == 0, blockers=blockers, avisos=len(findings) - blockers, findings=findings)


def feedback(result: dict, spec: str) -> str:
    """Lineas HALLAZGO (mismo formato que el reviewer) para devolver al spec_writer."""
    rows = [f"HALLAZGO: {item['severidad']} | 100 | {spec}:{item['linea']} | "
            f"{item['regla']} {item['mensaje']} ({item['ref']}) | lint del motor | {item['arreglo']}"
            for item in sorted(result["findings"], key=lambda item: (
                SEVERITY_RANK[item["severidad"]], item["linea"], item["regla"], item["ref"]))]
    return "\n".join(rows)


def summary(result: dict, round_number: int) -> dict:
    """Resumen corto para state.json (la lista completa va a <id>-spec-lint.json)."""
    return dict(ok=result["ok"], blockers=result["blockers"], avisos=result["avisos"],
                reglas=sorted({item["regla"] for item in result["findings"]}), ronda=round_number)
