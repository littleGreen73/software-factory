"""Validate recorded legacy observations, not execute a replacement pipeline."""

import json


class ContractError(ValueError):
    pass


def json_object(text: str) -> dict:
    try:
        value = json.loads(text.lstrip("\ufeff"))
    except json.JSONDecodeError as error:
        raise ContractError("Expected one complete JSON object") from error
    if not isinstance(value, dict):
        raise ContractError("Expected a JSON object")
    return value


def validate_observation(observation: dict, contract: dict) -> None:
    stage = observation["stage"]
    if stage == "run":
        if observation["exit_code"] != 2 or "PAUSADA" not in observation["stdout"]:
            raise ContractError("run.ps1 must propagate the structured pause as exit 2")
        for name, expected in observation["expected_state"].items():
            if observation["state"].get(name) != expected:
                raise ContractError(f"Runner changed resumable state.{name}")
        return
    output = observation["output"]
    if observation["exit_code"] != 0:
        raise ContractError("Direct stage observation failed")
    variant = "paused" if output.get("paused") else stage
    if stage == "next":
        variant = "next_empty" if output.get("empty") else "next_selected"
    elif stage == "status":
        variant = "status_none" if output.get("none") else "status_active"
    required = contract["output_variants"][variant]
    for name, kind in required.items():
        value = output.get(name)
        types = {"bool": bool, "int": int, "str": str, "dict": dict, "list": list}
        if name not in output or type(value) is not types[kind]:
            raise ContractError(f"{variant}.{name} must be {kind}")
    for name, expected in observation["expected_output"].items():
        if output.get(name) != expected:
            raise ContractError(f"{stage}.{name}: {output.get(name)!r} != {expected!r}")
    state = observation.get("state")
    if observation.get("state_absent"):
        if state is not None:
            raise ContractError("Terminal stage must remove state.json")
    else:
        for name, expected in observation.get("expected_state", {}).items():
            if not state or state.get(name) != expected:
                raise ContractError(f"state.{name} did not match the recorded transition")
