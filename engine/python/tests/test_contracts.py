import copy
import json

import pytest

from factory_p0.contracts import ContractError, json_object, validate_observation
from factory_p0.inventory import CONTRACTS, inventory, node_test_names

CONTRACT = json.loads((CONTRACTS / "pipeline.json").read_text(encoding="utf-8"))


def test_all_legacy_suites_are_frozen_and_discoverable():
    baseline = json.loads((CONTRACTS / "legacy-suites.json").read_text(encoding="utf-8"))
    assert inventory() == baseline, "Legacy suite changed: review and regenerate its contract explicitly"
    assert baseline["production"] == "ps"
    assert not baseline["python_engine_implemented"]
    assert len(baseline["stage_names"]) == 15


@pytest.mark.parametrize("text", ["[]", "null", "prefix\n{}", "{} trailing", ""])
def test_malformed_stage_stdout_is_rejected(text):
    with pytest.raises(ContractError):
        json_object(text)


def test_powershell_bom_is_accepted():
    assert json_object("\ufeff{\"none\":true}") == {"none": True}


def test_inventory_discovers_template_literal_node_test_names():
    source = """
        test('fixed name', () => {});
        test("double quoted", () => {});
        test(`${theme}: readable`, () => {});
    """
    assert node_test_names(source) == ["fixed name", "double quoted", "${theme}: readable"]


def test_approval_cannot_stand_in_for_finish():
    invalid = {
        "stage": "finish", "exit_code": 0, "output": {"approved": True},
        "expected_output": {"done": True}, "state_absent": True,
    }
    with pytest.raises(ContractError):
        validate_observation(invalid, CONTRACT)


def test_fixture_type_errors_do_not_become_success():
    fixture = {
        "stage": "block", "exit_code": 0, "output": {"blocked": "true"},
        "expected_output": {"blocked": True}, "state_absent": True,
    }
    with pytest.raises(ContractError):
        validate_observation(fixture, CONTRACT)
    valid = copy.deepcopy(fixture)
    valid["output"]["blocked"] = True
    validate_observation(valid, CONTRACT)
