import re
from typing import Literal

from pydantic import Field

from .models import CoreModel
from .results import VerificationResult


class Finding(CoreModel):
    severidad: Literal["blocker", "should-fix", "nit"]
    confianza: int = Field(ge=0, le=100)
    ubicacion: str
    defecto: str
    evidencia: str = ""
    arreglo: str = ""
    estado: str = ""
    motivo: str = ""


def parse_findings(text: str) -> tuple[int, list[Finding]]:
    all_findings = []
    rank = {"blocker": 3, "should-fix": 2, "nit": 1}
    for line in re.findall(r"(?m)^\s*HALLAZGO:\s*(.+?)\s*$", text):
        parts = re.split(r"\s*\|\s*", line)
        if len(parts) < 4:
            continue
        severity = parts[0].strip().lower()
        digits = re.sub(r"\D", "", parts[1])
        all_findings.append(Finding(
            severidad=severity if severity in rank else "should-fix",
            confianza=min(100, int(digits)) if digits else 0,
            ubicacion=parts[2].strip(), defecto=parts[3].strip(),
            evidencia=parts[4].strip() if len(parts) > 4 else "",
            arreglo=" | ".join(parts[5:]).strip(),
        ))
    unique = {}
    for finding in all_findings:
        defect = re.sub(r"^\[pregunta\]\s*", "", finding.defecto, flags=re.I)
        key = re.sub(r"\s+", " ", finding.ubicacion + "|" + defect).strip().lower()
        previous = unique.get(key)
        if previous is None or (rank[finding.severidad], finding.confianza) > (
            rank[previous.severidad], previous.confianza
        ):
            unique[key] = finding
    for finding in unique.values():
        if finding.severidad != "blocker":
            finding.estado = "no-bloquea"
        elif finding.confianza < 80 or not finding.evidencia or finding.defecto.lower().startswith("[pregunta]"):
            finding.severidad = "should-fix"
            finding.estado = "sin-evidencia"
        else:
            finding.estado = "candidato"
    return len(all_findings), list(unique.values())


def confirm_findings(findings: list[Finding], verification: VerificationResult | None):
    candidates = [finding for finding in findings if finding.estado == "candidato"]
    for index, finding in enumerate(candidates, 1):
        identifier = f"H{index}"
        refuted = verification is not None and verification.findings.get(identifier) == "REFUTADO"
        finding.estado = "refutado" if refuted else "confirmado"
        if refuted:
            finding.motivo = verification.reasons.get(identifier, "")


def feedback(findings: list[Finding]) -> str:
    return "\n".join(f"[{finding.severidad}] {finding.ubicacion}: {finding.defecto}"
                     f" | evidencia: {finding.evidencia} | arreglo: {finding.arreglo}"
                     for finding in findings if finding.estado == "confirmado"
                     or finding.severidad == "should-fix")
