import json

import pytest

from factory_cli.advisors import validate_advice


@pytest.mark.parametrize(("agent", "result"), [
    ("triaje", dict(tier=2, motivo="Cambio de varios componentes",
                    evidencias=["Solicitud: cambia el contrato"], dudas=[])),
    ("documentation", dict(audiencia="ambas", documentos=["Destino: GUIA.md\n# Uso"],
                           dudas=[])),
    ("release_manager", dict(version="1.2.0-rc.1", tipo="rc",
                             notas=["Candidata"], bloqueos=["Falta Windows limpio"])),
    ("knowledge_curator", dict(lecciones=["Hecho comprobado"], propuestas=[], dudas=[])),
])
def test_advisor_responses_follow_the_optional_agent_contract(agent, result):
    assert validate_advice(agent, json.dumps(result)) == result


@pytest.mark.parametrize(("agent", "result"), [
    ("triaje", dict(tier=True, motivo="Motivo", evidencias=["Fuente"], dudas=[])),
    ("triaje", dict(tier=2, motivo="Motivo", evidencias=[], dudas=[])),
    ("documentation", dict(audiencia=[], documentos=["Propuesta"], dudas=[])),
    ("release_manager", dict(version="01.2.0", tipo="estable", notas=["Entrega"], bloqueos=[])),
    ("release_manager", dict(version="1.2.0", tipo="estable", notas=["Entrega"],
                             bloqueos=["Falta evidencia"])),
    ("knowledge_curator", dict(lecciones=[], propuestas=[], dudas=[])),
])
def test_advisor_contract_rejects_malformed_or_unsupported_recommendations(agent, result):
    with pytest.raises(ValueError):
        validate_advice(agent, json.dumps(result))


def test_advisor_contract_rejects_extra_fields_invalid_json_and_unknown_roles():
    with pytest.raises(ValueError):
        validate_advice("triaje", '{"tier": 1, "motivo": "ok", "evidencias": ["x"], "dudas": [], "extra": true}')
    with pytest.raises(ValueError):
        validate_advice("triaje", '{"tier": NaN, "motivo": "ok", "evidencias": ["x"], "dudas": []}')
    with pytest.raises(ValueError):
        validate_advice("builder", "{}")
