import json
import subprocess

import pytest

from factory_api.declared_status import parse_date, parse_status
from factory_p0.inventory import ROOT

STATUS = """# 🧭 Example project
**Tipo:** web · **Última actualización:** 03/11/2026
**Fase activa actual:** 🔄 F2 · Delivery · **Deadline final:** 2026-12-01

## Fases
| Fase | Responsable | Estado | Progreso | Horas | Deadline |
| :--- | :--- | :--- | :--- | :--- | :--- |
| ✅ F1 · Foundations | Owner | ✅ | ready (100%) | 2,5h / 5 | 2026-10-01 |
| 🔄 F2 · Delivery | Team | 🔄 | started (25%) | 1h / ? | 2026-12-01 |
| ⏸ F3 · Later | Person | ⏸ | not started | ? | — |
| 🏁 Proyecto completo | Team | | total (50%) | 3,5h / 10 | 2026-12-01 |

## Specs
| Spec | RF | Fase | Estado |
| --- | --- | --- | --- |
| [[SPEC-001\\|Spec title]] | RF-01 | F1 | Aprobada |

## Auditoría (2026-11-03)
| Fuente | Comprobado | Resultado |
| --- | --- | --- |
| Git | branch | clean |

## Bloqueos
- [ ] **Need access**
- _Ninguno_
## Pendientes
1. [x] [[note|Readable note]]
- Pending item
## Riesgos
- [X] Investigated
## Objetivos
* [ ] Deliver
"""


@pytest.mark.parametrize("text", [
    "", STATUS, "# <Proyecto>\n**Tipo:** template\n## Bloqueos\n- Ninguno",
    "# Example\n| Fase | Progreso |\n| --- | --- |\n| F1 | (0100%) |\n| F2 | unknown |\n",
    "# Example\n**Última actualización:** 2024-02-31\n",
])
def test_declared_status_matches_existing_node_parser(text):
    module = (ROOT / "engine" / "dashboard" / "status-lib.js").as_uri()
    script = f"""
        const {{parseStatus}} = await import({json.dumps(module)});
        console.log(JSON.stringify(parseStatus({json.dumps(text)})));
    """
    result = subprocess.run(["node", "--input-type=module", "-e", script],
                            check=True, capture_output=True, timeout=30)
    assert parse_status(text) == json.loads(result.stdout)


def test_phase_status_fields_optional_hours_unknowns_and_markdown_cells():
    result = parse_status(STATUS)
    assert result["ultimaActualizacion"] == "2026-11-03"
    assert [phase["codigo"] for phase in result["fases"]] == ["F1", "F2", "F3"]
    assert [phase["estado"] for phase in result["fases"]] == ["done", "active", "paused"]
    assert result["fases"][0]["horasHechas"] == 2.5
    assert result["fases"][1]["horasTotal"] is None
    assert result["total"]["pct"] == 50
    assert result["specs"][0]["spec"] == "Spec title"
    assert result["pendientes"] == [dict(texto="Readable note", hecho=True),
                                    dict(texto="Pending item", hecho=None)]
    assert result["bloqueos"] == [dict(texto="Need access", hecho=False)]


@pytest.mark.parametrize("text,expected", [
    ("2026-11-03", "2026-11-03"), ("3/11/2026", "2026-11-03"),
    ("2024-02-31", "2024-03-02"), ("unknown", None),
])
def test_date_contract_uses_utc_and_preserves_legacy_normalization(text, expected):
    result = parse_date(text)
    assert (result.date().isoformat() if result else None) == expected
