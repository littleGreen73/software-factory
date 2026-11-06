import ast
import json

from factory_p0.inventory import CONTRACTS, ROOT, digest, inventory


MANIFEST = json.loads((CONTRACTS / "python-parity.json").read_text(encoding="utf-8"))


def test_parity_manifest_matches_legacy_suite_and_python_test_sources():
    assert MANIFEST["schema"] == 1
    legacy_suites = {suite["path"]: suite for suite in inventory()["suites"]}

    for parity in MANIFEST["suites"]:
        suite = legacy_suites[parity["path"]]
        assert parity["status"] in {"verified", "partial"}
        assert parity["sha256"] == suite["sha256"]
        assert [case["legacy_assertion"] for case in parity["cases"]] == suite["assertions"]

        for case in parity["cases"]:
            if "python_test" not in case:
                assert parity["status"] == "partial"
                assert case["unmapped_reason"]
                continue
            test_path, test_name = case["python_test"].split("::", 1)
            source = ROOT / "engine" / "python" / "tests" / test_path
            assert source.is_file()
            tree = ast.parse(source.read_text(encoding="utf-8"))
            assert any(
                isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
                and node.name == test_name
                for node in ast.walk(tree)
            )

        assert digest(ROOT / parity["path"]) == parity["sha256"]
