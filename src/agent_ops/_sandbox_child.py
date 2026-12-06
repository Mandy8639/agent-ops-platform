"""Child-process runner for the sandbox execution service.

This file is executed as a script by :mod:`agent_ops.sandbox` —
never imported by the parent. It reads one JSON payload from stdin
(``{"code": ..., "limits": {...}}``), then, in order:

1. applies OS resource limits to itself (CPU seconds, address
   space, file size, no core dumps);
2. installs escape guards: an audit hook that raises on
   subprocess / socket-connect / ctypes-dlopen events, plus module
   patches so ``os.system``, ``os.popen``, ``os.exec*``,
   ``socket.create_connection`` and the ``subprocess`` / ``ctypes``
   modules raise ``PermissionError("SANDBOX_ESCAPE: ...")`` instead
   of executing;
3. ``exec``s the submitted code as ``__main__``.

stdout/stderr are inherited from the parent, which redirects them to
files so output survives a kill. Any traceback the submitted code
produces prints normally; the parent classifies the run from the
exit status and the stderr content.
"""

from __future__ import annotations

import json
import resource
import sys

MARKER = "SANDBOX_ESCAPE"


def _blocked(what: str):
    def _raise(*args: object, **kwargs: object) -> None:
        raise PermissionError(f"{MARKER}: {what} is blocked in the sandbox")

    return _raise


def _set_limits(limits: dict) -> None:
    cpu = int(limits["cpu_s"])
    resource.setrlimit(resource.RLIMIT_CPU, (cpu, cpu + 1))
    memory = int(limits["memory_mb"]) * 1024 * 1024
    resource.setrlimit(resource.RLIMIT_AS, (memory, memory))
    file_size = int(limits["file_mb"]) * 1024 * 1024
    resource.setrlimit(resource.RLIMIT_FSIZE, (file_size, file_size))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))


_BLOCKED_EVENTS = {
    "subprocess.Popen": "subprocess execution",
    "socket.connect": "network connect",
    "socket.bind": "network bind",
    "ctypes.dlopen": "ctypes dynamic loading",
    "os.system": "os.system",
}


def _audit_hook(event: str, args: tuple) -> None:
    if event in _BLOCKED_EVENTS:
        raise PermissionError(f"{MARKER}: {_BLOCKED_EVENTS[event]} is blocked in the sandbox")


def _install_guards() -> None:
    import os
    import socket
    import types

    sys.addaudithook(_audit_hook)

    os.system = _blocked("os.system")  # type: ignore[misc]
    os.popen = _blocked("os.popen")  # type: ignore[misc]
    for name in (
        "execv",
        "execve",
        "execvp",
        "execl",
        "execle",
        "execlp",
        "spawnl",
        "spawnle",
        "spawnlp",
        "spawnv",
        "spawnve",
        "spawnvp",
        "posix_spawn",
        "posix_spawnp",
    ):
        if hasattr(os, name):
            setattr(os, name, _blocked(f"os.{name}"))

    socket.create_connection = _blocked("socket.create_connection")  # type: ignore[misc]
    socket.socket.connect = _blocked("socket connect")  # type: ignore[method-assign]
    socket.socket.connect_ex = _blocked("socket connect")  # type: ignore[method-assign]
    socket.socket.bind = _blocked("socket bind")  # type: ignore[method-assign]

    fake_subprocess = types.ModuleType("subprocess")
    fake_subprocess.Popen = _blocked("subprocess.Popen")  # type: ignore[attr-defined]
    fake_subprocess.run = _blocked("subprocess.run")  # type: ignore[attr-defined]
    fake_subprocess.call = _blocked("subprocess.call")  # type: ignore[attr-defined]
    fake_subprocess.check_output = _blocked("subprocess.check_output")  # type: ignore[attr-defined]
    sys.modules["subprocess"] = fake_subprocess

    fake_ctypes = types.ModuleType("ctypes")
    fake_ctypes.CDLL = _blocked("ctypes.CDLL")  # type: ignore[attr-defined]
    fake_ctypes.cdll = types.SimpleNamespace(LoadLibrary=_blocked("ctypes.CDLL"))  # type: ignore[attr-defined]
    sys.modules["ctypes"] = fake_ctypes


def main() -> int:
    payload = json.loads(sys.stdin.read())
    _set_limits(payload["limits"])
    _install_guards()
    code = payload["code"]
    namespace: dict = {"__name__": "__main__", "__file__": "<sandbox>"}
    try:
        exec(compile(code, "<sandbox>", "exec"), namespace)
    except SystemExit as exc:
        return int(exc.code) if isinstance(exc.code, int) else 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
