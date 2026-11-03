import re
from typing import Literal

from pydantic import Field

from .models import CoreModel, Risk


class BuildResult(CoreModel):
    ready: bool
    files: list[str] = Field(default_factory=list)


class ReviewResult(CoreModel):
    ok: bool
    risk: Risk
    findings: str = ""


class SpecResult(CoreModel):
    blocked: bool
    path: str | None = None


class VerificationResult(CoreModel):
    findings: dict[str, Literal["CONFIRMADO", "REFUTADO"]] = Field(default_factory=dict)


def parse_result(role: Literal["spec_writer", "builder", "reviewer", "verifier"], text: str):
    if role == "builder":
        results = re.findall(r"(?m)^RESULTADO:\s*(LISTO|BLOQUEADO)\s*$", text)
        if len(results) != 1:
            raise ValueError("Builder sin RESULTADO valido")
        files = re.search(r"(?m)^FICHEROS:\s*([^\r\n]+)", text)
        paths = [item.strip().strip("`") for item in files[1].split(",")] if files else []
        return BuildResult(ready=results[0] == "LISTO", files=paths)
    if role == "verifier":
        if not re.search(r"(?m)^VERIFICACION:\s*HECHA\s*$", text):
            raise ValueError("Verificador sin marcador final")
        pairs = re.findall(r"(?m)^(H\d+):\s*(CONFIRMADO|REFUTADO)\b", text)
        findings = dict(pairs)
        if len(pairs) != len(findings):
            raise ValueError("Verificacion duplicada o contradictoria")
        return VerificationResult(findings=findings)
    if role == "reviewer":
        verdict = re.findall(r"(?m)^VEREDICTO:\s*(OK|FALLOS)\s*$", text)
        risk = re.findall(r"(?m)^RIESGO:\s*(bajo|alto)\s*$", text)
        if len(verdict) != 1 or len(risk) != 1:
            raise ValueError("Revisor sin VEREDICTO/RIESGO validos")
        return ReviewResult(ok=verdict[0] == "OK", risk=risk[0], findings=text)
    paths = re.findall(r"(?m)^SPEC:\s*(\S[^\r\n]*)\s*$", text)
    blocked = re.findall(r"(?m)^RESULTADO:\s*BLOQUEADA\s*$", text)
    if len(paths) == 1 and not blocked:
        return SpecResult(blocked=False, path=paths[0].strip())
    if not paths and len(blocked) == 1:
        return SpecResult(blocked=True)
    raise ValueError("Spec writer sin marcador valido")
