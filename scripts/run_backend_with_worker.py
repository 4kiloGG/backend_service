"""Run both the FastAPI app and Celery worker in a single process group.

This helper is intended for environments (like Render free tier) where only one
process slot is available. It supervises the API server and the Celery worker,
propagating shutdown signals and exiting if either child stops unexpectedly.
"""

from __future__ import annotations

import os
import signal
import subprocess
import sys
import time
from typing import Dict, List, Tuple

ProcessEntry = Tuple[str, subprocess.Popen]

PROCESSES: List[ProcessEntry] = []
PROCESS_COMMANDS: Dict[str, List[str]] = {}

UVICORN_RELOAD_EXIT_CODE = 3


def _start_process(command: List[str], name: str) -> None:
    """Launch a subprocess and track it for supervision."""

    env = os.environ.copy()
    proc = subprocess.Popen(command, env=env)
    PROCESS_COMMANDS[name] = command
    PROCESSES.append((name, proc))
    print(f"[supervisor] started {name} (pid={proc.pid})", flush=True)


def _restart_process(name: str) -> None:
    """Restart a previously tracked process by name."""

    command = PROCESS_COMMANDS.get(name)
    if not command:
        print(f"[supervisor] no command recorded for {name}; cannot restart", flush=True)
        return
    _start_process(command, name)


def _shutdown(*_: int) -> None:
    """Propagate termination to children and wait for exit."""

    print("[supervisor] shutting down children", flush=True)
    deadline = time.time() + 15

    for name, proc in PROCESSES:
        if proc.poll() is None:
            print(f"[supervisor] sending SIGTERM to {name} (pid={proc.pid})", flush=True)
            proc.terminate()

    while time.time() < deadline:
        if all(proc.poll() is not None for _, proc in PROCESSES):
            break
        time.sleep(0.5)

    for name, proc in PROCESSES:
        if proc.poll() is None:
            print(f"[supervisor] force killing {name} (pid={proc.pid})", flush=True)
            proc.kill()

    exit_codes = [proc.poll() or 0 for _, proc in PROCESSES]
    max_code = max(exit_codes) if exit_codes else 0
    sys.exit(max_code)


def main() -> None:
    host = os.environ.get("HOST", "0.0.0.0")
    port = os.environ.get("PORT", "8000")

    api_cmd = [
        "uvicorn",
        "main:app",
        # "--reload",
        "--host",
        host,
        "--port",
        str(port),
    ]
    worker_cmd = [
        "celery",
        "-A",
        "services.notifications.celery_app",
        "worker",
        "-Q",
        "notifications",
        "--loglevel=info",
    ]

    _start_process(api_cmd, "uvicorn")
    _start_process(worker_cmd, "celery")

    signal.signal(signal.SIGTERM, _shutdown)
    signal.signal(signal.SIGINT, _shutdown)

    try:
        while True:
            restarted = False
            for index, (name, proc) in enumerate(list(PROCESSES)):
                return_code = proc.poll()
                if return_code is None:
                    continue

                if name == "uvicorn" and return_code == UVICORN_RELOAD_EXIT_CODE:
                    proc.wait()
                    PROCESSES.pop(index)
                    print("[supervisor] uvicorn reload detected; restarting", flush=True)
                    _restart_process(name)
                    restarted = True
                    break

                print(
                    f"[supervisor] {name} exited with code {return_code}; shutting down remaining processes",
                    flush=True,
                )
                _shutdown()

            if not restarted:
                time.sleep(1)
    except KeyboardInterrupt:
        _shutdown()


if __name__ == "__main__":
    main()
