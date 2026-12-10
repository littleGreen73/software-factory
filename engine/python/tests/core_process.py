import os
import subprocess
from uuid import uuid4


def run_local(args, directory, env=None, timeout=30):
    """File-backed output avoids inherited PS pipe handles blocking communicate."""
    prefix = uuid4().hex
    stdout_path = directory / f"{prefix}.stdout"
    stderr_path = directory / f"{prefix}.stderr"
    with stdout_path.open("wb") as stdout, stderr_path.open("wb") as stderr:
        with subprocess.Popen(args, env=env, stdout=stdout, stderr=stderr) as process:
            try:
                code = process.wait(timeout=timeout)
            except subprocess.TimeoutExpired:
                if os.name == "nt":
                    stopped = subprocess.run(
                        ["taskkill", "/PID", str(process.pid), "/T", "/F"],
                        stdout=stdout, stderr=stderr, timeout=10, check=False,
                    )
                    if stopped.returncode != 0 and process.poll() is None:
                        process.kill()
                else:
                    process.kill()
                process.wait(timeout=10)
                raise
    return subprocess.CompletedProcess(args, code, stdout_path.read_bytes(), stderr_path.read_bytes())
