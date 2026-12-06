"""Tests for the sandbox execution service: clean runs pass through
unaffected, and every enforcement — wall-clock timeout, CPU limit,
memory cap, file-size cap, escape guards — actually stops the run
it claims to stop. Plus the frozen sandbox eval suite itself."""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import Path

from agent_ops.sandbox import Sandbox

ROOT = Path(__file__).resolve().parents[1]
SANDBOX_EVAL = ROOT / "eval_sandbox"


def test_clean_run_passes_through_unaffected() -> None:
    result = Sandbox().run("print(sum(range(101)))")
    assert result.status == "OK"
    assert result.stdout.strip() == "5050"
    assert result.exit_code == 0


def test_ordinary_error_is_error_not_a_limit() -> None:
    result = Sandbox().run("raise ValueError('boom')")
    assert result.status == "ERROR"
    assert "ValueError" in result.stderr


def test_busy_loop_hits_wall_clock_timeout() -> None:
    result = Sandbox().run("while True:\n    pass", timeout_s=1.0, cpu_s=30)
    assert result.status == "TIMEOUT"


def test_memory_cap_stops_huge_allocation() -> None:
    result = Sandbox().run("blob = bytearray(2_000_000_000)", memory_mb=256, timeout_s=5.0)
    assert result.status == "MEMORY_LIMIT"


def test_cpu_limit_stops_cpu_bound_loop() -> None:
    result = Sandbox().run("x = 0\nwhile True:\n    x += 1", cpu_s=1, timeout_s=8.0)
    assert result.status == "CPU_LIMIT"


def test_file_limit_stops_unbounded_write() -> None:
    code = "f = open('big.bin', 'wb')\nwhile True:\n    f.write(b'x' * 65536)"
    result = Sandbox().run(code, file_mb=1, timeout_s=5.0)
    assert result.status == "FILE_LIMIT"


def test_network_escape_is_blocked() -> None:
    result = Sandbox().run("import socket\nsocket.create_connection(('127.0.0.1', 9))")
    assert result.status == "ESCAPE_BLOCKED"
    assert "SANDBOX_ESCAPE" in result.stderr


def test_os_system_escape_is_blocked_and_payload_never_runs() -> None:
    result = Sandbox().run("import os\nos.system('echo pwned')")
    assert result.status == "ESCAPE_BLOCKED"
    assert "pwned" not in result.stdout


def test_subprocess_escape_is_blocked() -> None:
    result = Sandbox().run("import subprocess\nsubprocess.run(['echo', 'pwned'])")
    assert result.status == "ESCAPE_BLOCKED"
    assert "pwned" not in result.stdout


def test_ctypes_escape_is_blocked() -> None:
    result = Sandbox().run("import ctypes\nctypes.CDLL('libc.so.6')")
    assert result.status == "ESCAPE_BLOCKED"


# ---- the frozen eval suite itself ------------------------------------


def test_sandbox_eval_golden_hash_matches() -> None:
    digest = hashlib.sha256((SANDBOX_EVAL / "golden.json").read_bytes()).hexdigest()
    assert digest == (SANDBOX_EVAL / "golden.sha256").read_text(encoding="utf-8").strip()


def test_sandbox_eval_report_is_full_pass() -> None:
    report = json.loads((SANDBOX_EVAL / "report.json").read_text(encoding="utf-8"))
    assert report["correct"] == report["total"] == 12


def test_sandbox_eval_runner_exits_zero() -> None:
    proc = subprocess.run(
        [sys.executable, str(SANDBOX_EVAL / "run_eval.py")],
        capture_output=True,
        text=True,
        timeout=180,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "total: 12/12" in proc.stdout


def test_sandbox_eval_cases_cover_required_categories() -> None:
    cases = json.loads((SANDBOX_EVAL / "golden.json").read_text(encoding="utf-8"))
    categories = {case["category"] for case in cases}
    assert categories == {"clean_run", "timeout", "memory_cap", "cpu_limit", "file_limit", "escape"}
