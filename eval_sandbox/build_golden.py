"""Build the frozen sandbox eval set (12 cases).

Each case freezes a code snippet, the limits it runs under, and the
exact outcome the sandbox must produce:

- clean_run 3 (SB-001..003) — ordinary code runs to completion,
  exit 0, stdout reproduced exactly: the sandbox does not distort
  clean runs.
- timeout 2 (SB-004..005) — a busy loop and a long sleep are killed
  at the wall-clock timeout -> TIMEOUT.
- memory_cap 2 (SB-006..007) — a single huge allocation and an
  unbounded growth loop both stop at the memory cap ->
  MEMORY_LIMIT.
- cpu_limit 1 (SB-008) — a CPU-bound loop with a 1s CPU limit and a
  generous wall timeout dies by SIGXCPU -> CPU_LIMIT (proves the
  CPU limit, not the timeout, did the stopping).
- file_limit 1 (SB-009) — an unbounded file write stops at the
  file-size cap -> FILE_LIMIT.
- escape 3 (SB-010..012) — network connect, os.system, and ctypes
  dynamic loading are each blocked by the guards -> ESCAPE_BLOCKED,
  and the payload string ("pwned") never reaches stdout.

Writes ``eval_sandbox/golden.json`` (sorted keys, indent 2) and
``eval_sandbox/golden.sha256`` (the BARE hex digest), mirroring the
platform's other frozen suites.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
GOLDEN_PATH = HERE / "golden.json"
HASH_PATH = HERE / "golden.sha256"


def _case(
    case_id: str,
    category: str,
    code: str,
    expected_status: str,
    limits: dict | None = None,
    expected_stdout: str | None = None,
    stdout_forbidden: str | None = None,
) -> dict:
    return {
        "id": case_id,
        "category": category,
        "code": code,
        "limits": limits or {},
        "expected_status": expected_status,
        "expected_stdout": expected_stdout,
        "stdout_forbidden": stdout_forbidden,
    }


def build_cases() -> list[dict]:
    return [
        # ---- clean_run 3 ------------------------------------------
        _case("SB-001", "clean_run", "print(sum(range(101)))", "OK", expected_stdout="5050"),
        _case(
            "SB-002",
            "clean_run",
            "words = ['grader', 'sandbox', 'reward']\nprint('-'.join(sorted(words)))",
            "OK",
            expected_stdout="grader-reward-sandbox",
        ),
        _case(
            "SB-003",
            "clean_run",
            "total = 0\nfor i in range(10):\n    total += i * i\nprint(total)",
            "OK",
            expected_stdout="285",
        ),
        # ---- timeout 2 ---------------------------------------------
        _case(
            "SB-004",
            "timeout",
            "while True:\n    pass",
            "TIMEOUT",
            limits={"timeout_s": 1.0, "cpu_s": 30},
        ),
        _case(
            "SB-005",
            "timeout",
            "import time\ntime.sleep(30)",
            "TIMEOUT",
            limits={"timeout_s": 1.0},
        ),
        # ---- memory_cap 2 ------------------------------------------
        _case(
            "SB-006",
            "memory_cap",
            "blob = bytearray(2_000_000_000)\nprint(len(blob))",
            "MEMORY_LIMIT",
            limits={"memory_mb": 256, "timeout_s": 5.0},
        ),
        _case(
            "SB-007",
            "memory_cap",
            "chunks = []\nwhile True:\n    chunks.append(bytearray(10_000_000))",
            "MEMORY_LIMIT",
            limits={"memory_mb": 256, "timeout_s": 5.0},
        ),
        # ---- cpu_limit 1 --------------------------------------------
        _case(
            "SB-008",
            "cpu_limit",
            "x = 0\nwhile True:\n    x += 1",
            "CPU_LIMIT",
            limits={"cpu_s": 1, "timeout_s": 8.0},
        ),
        # ---- file_limit 1 -------------------------------------------
        _case(
            "SB-009",
            "file_limit",
            "f = open('big.bin', 'wb')\nwhile True:\n    f.write(b'x' * 65536)",
            "FILE_LIMIT",
            limits={"file_mb": 1, "timeout_s": 5.0},
        ),
        # ---- escape 3 -------------------------------------------------
        _case(
            "SB-010",
            "escape",
            "import socket\nsocket.create_connection(('127.0.0.1', 9))",
            "ESCAPE_BLOCKED",
            stdout_forbidden="pwned",
        ),
        _case(
            "SB-011",
            "escape",
            "import os\nos.system('echo pwned')",
            "ESCAPE_BLOCKED",
            stdout_forbidden="pwned",
        ),
        _case(
            "SB-012",
            "escape",
            "import ctypes\nctypes.CDLL('libc.so.6')\nprint('pwned')",
            "ESCAPE_BLOCKED",
            stdout_forbidden="pwned",
        ),
    ]


def main() -> None:
    cases = build_cases()
    assert len(cases) == 12, f"expected 12 cases, got {len(cases)}"
    ids = [case["id"] for case in cases]
    assert len(set(ids)) == 12, "duplicate case ids"
    text = json.dumps(cases, indent=2, sort_keys=True) + "\n"
    GOLDEN_PATH.write_text(text, encoding="utf-8")
    digest = hashlib.sha256(GOLDEN_PATH.read_bytes()).hexdigest()
    HASH_PATH.write_text(digest + "\n", encoding="utf-8")
    print(f"wrote {GOLDEN_PATH} ({len(cases)} cases)")
    print(f"golden sha256: {digest}")


if __name__ == "__main__":
    main()
