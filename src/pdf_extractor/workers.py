"""Bounded child processes for native Office and optional vision parsers."""

import os
import signal
import subprocess
from pathlib import Path


def local_environment():
    env = os.environ.copy()
    env.update(
        {
            "ORT_DISABLE_TELEMETRY": "1",
            "HF_HUB_DISABLE_TELEMETRY": "1",
            "HF_HUB_DISABLE_XET": "1",
            "PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK": "True",
            "TOKENIZERS_PARALLELISM": "false",
            "OMP_NUM_THREADS": "4",
            "MKL_NUM_THREADS": "4",
            "OPENBLAS_NUM_THREADS": "4",
        }
    )
    return env


def run(command, log: Path, timeout, env=None):
    """Kill this worker's process group on timeout, including its own children."""
    with log.open("wb") as stream:
        process = subprocess.Popen(
            command,
            stdout=stream,
            stderr=subprocess.STDOUT,
            env=env or local_environment(),
            start_new_session=True,
        )
        try:
            code = process.wait(timeout=timeout)
        except BaseException:
            if os.name == "posix":
                os.killpg(process.pid, signal.SIGKILL)
            else:
                process.kill()
            process.wait()
            raise
    if code:
        raise RuntimeError(f"Local parser worker exited with code {code}; inspect {log.name}")


def module_environment():
    env = local_environment()
    source = str(Path(__file__).resolve().parent.parent)
    env["PYTHONPATH"] = source + (os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else "")
    return env
