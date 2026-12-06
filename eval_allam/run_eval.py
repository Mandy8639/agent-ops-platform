"""Run the frozen ALLaM eval slice against a served model.

The slice is hash-locked: the runner verifies ``cases.sha256``
before it sends a single prompt, and a mismatch runs nothing. The
model is reached over its OpenAI-compatible chat endpoint (vLLM),
temperature 0, seed 42, so a re-run against the same server build is
comparable. Scoring is the deterministic scorer in ``score.py``.

Exit semantics differ from the platform's stub eval on purpose: the
stub runner exits non-zero unless the deterministic agent agrees
with every frozen expectation, while this runner grades a real
model — it exits 0 when the run completed (every case got a
completion and was scored), whatever the pass rate, and 1 only on a
hash mismatch or a transport failure. The pass rate is the result;
it is reported, not gated.

Usage:
    python eval_allam/run_eval.py --base-url http://127.0.0.1:8000 \
        --model allam-7b-instruct-preview [--out-dir eval_allam]
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import urllib.request
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from score import score_case  # noqa: E402

CASES_PATH = HERE / "cases.json"
HASH_PATH = HERE / "cases.sha256"

GENERATION = {"temperature": 0.0, "seed": 42, "max_tokens": 300}


def load_cases() -> tuple[list[dict], str]:
    """Load the frozen slice, verifying its hash first."""
    raw = CASES_PATH.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    recorded = HASH_PATH.read_text(encoding="utf-8").strip()
    if digest != recorded:
        raise SystemExit(f"cases hash mismatch: computed {digest}, recorded {recorded}")
    return json.loads(raw), digest


def complete(base_url: str, model: str, case: dict, timeout: float = 120.0) -> str:
    """One chat completion for one case, over plain HTTP."""
    messages = []
    if case.get("system"):
        messages.append({"role": "system", "content": case["system"]})
    messages.append({"role": "user", "content": case["prompt"]})
    payload = json.dumps({"model": model, "messages": messages, **GENERATION}).encode("utf-8")
    request = urllib.request.Request(
        f"{base_url.rstrip('/')}/v1/chat/completions",
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        body = json.loads(response.read())
    return body["choices"][0]["message"]["content"] or ""


def run(base_url: str, model: str) -> tuple[dict, dict]:
    """Run the full slice. Returns (report, answers)."""
    cases, digest = load_cases()
    results = []
    answers = []
    per_category: dict[str, Counter] = {}
    per_lang: dict[str, Counter] = {}
    for case in cases:
        completion = complete(base_url, model, case)
        scored = score_case(case, completion)
        scored["completion"] = completion
        results.append(scored)
        answers.append({"case_id": case["id"], "lang": case["lang"], "completion": completion})
        for bucket, key in ((per_category, case["category"]), (per_lang, case["lang"])):
            bucket.setdefault(key, Counter())["total"] += 1
            if scored["passed"]:
                bucket[key]["correct"] += 1
    passed = sum(1 for r in results if r["passed"])
    report = {
        "model": model,
        "endpoint": base_url,
        "cases_sha256": digest,
        "generation": GENERATION,
        "total": len(cases),
        "passed": passed,
        "pass_rate": round(passed / len(cases), 4) if cases else 0.0,
        "by_category": {
            key: {"passed": counts["correct"], "total": counts["total"]}
            for key, counts in sorted(per_category.items())
        },
        "by_lang": {
            key: {"passed": counts["correct"], "total": counts["total"]}
            for key, counts in sorted(per_lang.items())
        },
        "results": results,
    }
    return report, {"model": model, "cases_sha256": digest, "answers": answers}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", required=True)
    parser.add_argument("--model", required=True)
    parser.add_argument("--out-dir", default=str(HERE))
    args = parser.parse_args()
    try:
        report, answers = run(args.base_url, args.model)
    except SystemExit:
        raise
    except Exception as exc:  # transport or protocol failure: the run did not complete
        print(f"run failed: {exc}")
        return 1
    out_dir = Path(args.out_dir)
    (out_dir / "report.json").write_text(
        json.dumps(report, indent=2, sort_keys=True, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    (out_dir / "answers.json").write_text(
        json.dumps(answers, indent=2, sort_keys=True, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    print(
        f"allam slice: {report['passed']}/{report['total']} passed "
        f"({report['pass_rate']:.1%}) — by category "
        + ", ".join(f"{k} {v['passed']}/{v['total']}" for k, v in report["by_category"].items())
        + "; by lang "
        + ", ".join(f"{k} {v['passed']}/{v['total']}" for k, v in report["by_lang"].items())
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
