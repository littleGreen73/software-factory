import json
import os
import subprocess
import time

import pytest

from factory_p0.dpapi import ProtectionError, protect, unprotect
from factory_p0.inventory import ROOT

pytestmark = [pytest.mark.windows, pytest.mark.skipif(os.name != "nt", reason="Windows DPAPI")]


def test_roundtrip_unicode_and_invalid_blob():
    value = "synthetic-only-\u00f1-1234"
    started = time.perf_counter()
    encrypted = protect(value)
    assert value not in json.dumps(encrypted)
    assert encrypted["hint"] == "1234"
    assert protect(value, "OPENAI_BASE_URL")["hint"] == ""
    assert unprotect(encrypted) == value
    print(f"DPAPI native roundtrip_ms={(time.perf_counter() - started) * 1000:.1f}")
    with pytest.raises(ProtectionError):
        unprotect({"protection": "dpapi-current-user-v1", "data": "invalid-base64"})
    with pytest.raises(ProtectionError):
        unprotect({"protection": "machine", "data": encrypted["data"]})
    with pytest.raises(ProtectionError):
        unprotect({"protection": "dpapi-current-user-v1", "data": "YWJj"})


def test_powershell_protect_python_unprotect():
    value = "synthetic-cross-runtime-\u00f1-5678"
    result = subprocess.run(
        ["powershell", "-NoProfile", "-NonInteractive", "-File",
         str(ROOT / "engine" / "scripts" / "protect-provider-values.ps1")],
        input=json.dumps([value]), capture_output=True, text=True, encoding="utf-8",
        timeout=90, check=True,
    )
    encrypted = json.loads(result.stdout.lstrip("\ufeff"))[0]
    assert unprotect({"protection": "dpapi-current-user-v1", "data": encrypted}) == value


def test_python_protect_powershell_unprotect():
    value = "synthetic-python-to-ps-7890"
    blob = protect(value)
    helper = str(ROOT / "engine" / "scripts" / "provider-secrets.ps1").replace("'", "''")
    command = (
        "[Console]::OutputEncoding=[Text.UTF8Encoding]::new($false);"
        f". '{helper}';"
        "$blob=ConvertFrom-Json -InputObject ([Console]::In.ReadToEnd());"
        "[Console]::Write((Unprotect-ProviderValue $blob))"
    )
    result = subprocess.run(
        ["powershell", "-NoProfile", "-NonInteractive", "-Command", command],
        input=json.dumps(blob), capture_output=True, text=True, encoding="utf-8",
        timeout=90, check=True,
    )
    assert result.stdout == value
