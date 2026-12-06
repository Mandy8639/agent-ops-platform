"""Sandbox execution service: run submitted code in an isolated
child process with enforced timeouts and resource limits.

Built for the Applied Compute forward-deployed role, whose named
duties include *sandboxing services*. The service runs an arbitrary
Python snippet (an agent trajectory's code step, a grader candidate,
a tool implementation under test) in a child process and reports
exactly what happened:

- **Wall-clock timeout** — the parent kills the whole process group
  when the run exceeds ``timeout_s`` (status ``TIMEOUT``).
- **CPU limit** — ``RLIMIT_CPU`` in the child; the kernel's SIGXCPU
  kill is reported as ``CPU_LIMIT``.
- **Memory cap** — ``RLIMIT_AS`` in the child; allocations past the
  cap raise ``MemoryError`` (``MEMORY_LIMIT``).
- **File-size cap** — ``RLIMIT_FSIZE``; writes past the cap are
  stopped by the kernel (``FILE_LIMIT``).
- **Escape guards** — an audit hook plus module patches in the
  child block subprocess execution, network connects/binds,
  ``os.system``/``exec``/``spawn``, and ctypes dynamic loading
  (``ESCAPE_BLOCKED``). Blocked attempts raise with the
  ``SANDBOX_ESCAPE`` marker, so a blocked escape is distinguishable
  from an ordinary error.
- **Clean runs pass through unaffected** — exit 0, stdout captured
  verbatim (status ``OK``).

Honest scope: this is a local subprocess sandbox — separate process,
scrubbed environment, OS rlimits, audit hooks. It is NOT a
production isolation boundary: there is no VM or microVM
(Firecracker/gVisor), no seccomp profile, and no network namespace.
The README and the frozen eval (``eval_sandbox/``) claim only the
enforcements listed above, each proven by a frozen case.
"""

from __future__ import annotations

import json
import os
import signal
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path

CHILD = Path(__file__).resolve().parent / "_sandbox_child.py"
MARKER = "SANDBOX_ESCAPE"
MAX_OUTPUT_CHARS = 4000

DEFAULT_LIMITS = {"timeout_s": 2.0, "cpu_s": 2, "memory_mb": 512, "file_mb": 4}


@dataclass
class SandboxResult:
    status: str  # OK | TIMEOUT | CPU_LIMIT | MEMORY_LIMIT | FILE_LIMIT | ESCAPE_BLOCKED | ERROR
    stdout: str
    stderr: str
    exit_code: int | None
    duration_ms: int
    limits: dict
    detail: str

    def view(self) -> dict:
        return {
            "status": self.status,
            "stdout": self.stdout,
            "stderr": self.stderr,
            "exit_code": self.exit_code,
            "duration_ms": self.duration_ms,
            "limits": self.limits,
            "detail": self.detail,
        }


def _truncate(text: str) -> str:
    if len(text) <= MAX_OUTPUT_CHARS:
        return text
    return text[:MAX_OUTPUT_CHARS] + f"\n... [truncated, {len(text)} chars total]"


class Sandbox:
    """Runs code snippets in isolated, resource-limited children."""

    def run(
        self,
        code: str,
        *,
        timeout_s: float | None = None,
        cpu_s: int | None = None,
        memory_mb: int | None = None,
        file_mb: int | None = None,
    ) -> SandboxResult:
        limits = {
            "timeout_s": float(timeout_s if timeout_s is not None else DEFAULT_LIMITS["timeout_s"]),
            "cpu_s": int(cpu_s if cpu_s is not None else DEFAULT_LIMITS["cpu_s"]),
            "memory_mb": int(memory_mb if memory_mb is not None else DEFAULT_LIMITS["memory_mb"]),
            "file_mb": int(file_mb if file_mb is not None else DEFAULT_LIMITS["file_mb"]),
        }
        payload = json.dumps({"code": code, "limits": limits})
        started = time.monotonic()
        timed_out = False
        exit_code: int | None
        with tempfile.TemporaryDirectory(prefix="agent-ops-sandbox-") as td:
            workdir = Path(td) / "work"
            workdir.mkdir()
            out_path = Path(td) / "stdout.txt"
            err_path = Path(td) / "stderr.txt"
            with out_path.open("wb") as out_f, err_path.open("wb") as err_f:
                proc = subprocess.Popen(
                    [sys.executable, "-I", str(CHILD)],
                    stdin=subprocess.PIPE,
                    stdout=out_f,
                    stderr=err_f,
                    cwd=workdir,
                    env={"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "LANG": "C.UTF-8"},
                    start_new_session=True,
                )
                try:
                    proc.communicate(payload.encode("utf-8"), timeout=limits["timeout_s"] + 1.0)
                except subprocess.TimeoutExpired:
                    timed_out = True
                    try:
                        os.killpg(proc.pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
                    proc.wait()
            exit_code = proc.returncode
            stdout = _truncate(out_path.read_text(encoding="utf-8", errors="replace"))
            stderr = _truncate(err_path.read_text(encoding="utf-8", errors="replace"))
        duration_ms = int((time.monotonic() - started) * 1000)
        status, detail = self._classify(timed_out, exit_code, stderr)
        return SandboxResult(
            status=status,
            stdout=stdout,
            stderr=stderr,
            exit_code=exit_code,
            duration_ms=duration_ms,
            limits=limits,
            detail=detail,
        )

    @staticmethod
    def _classify(timed_out: bool, exit_code: int | None, stderr: str) -> tuple[str, str]:
        if timed_out:
            return "TIMEOUT", "wall-clock timeout exceeded; process group killed"
        if MARKER in stderr:
            return "ESCAPE_BLOCKED", "an escape attempt was blocked by the sandbox guards"
        if exit_code == -signal.SIGXCPU:
            return "CPU_LIMIT", "CPU-seconds limit reached (SIGXCPU)"
        if exit_code == -signal.SIGXFSZ or "File too large" in stderr:
            return "FILE_LIMIT", "file-size limit reached"
        if "MemoryError" in stderr:
            return "MEMORY_LIMIT", "memory cap reached (MemoryError)"
        if exit_code == -signal.SIGKILL:
            return "MEMORY_LIMIT", "process killed (SIGKILL) under the memory cap"
        if exit_code == 0:
            return "OK", "ran to completion"
        return "ERROR", f"exited with code {exit_code}"
