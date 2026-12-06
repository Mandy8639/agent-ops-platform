#!/usr/bin/env python3
"""ALLaM cell driver: serve ALLaM-7B-Instruct-preview on Modal with
vLLM and grade it on the frozen bilingual slice in this directory.

Mirrors the tune-and-serve Phase 1 pattern (the repo next door):

  1. ``download_weights`` (CPU function): snapshot-download
     ``humain-ai/ALLaM-7B-Instruct-preview`` into the Modal Volume
     ``agent-ops-allam-hf-cache``.
  2. ``cell`` (L4 GPU function): start ``vllm serve`` as a subprocess
     inside the container, wait for /health, run the FULL frozen
     32-case slice against the live endpoint over HTTP on localhost,
     and kill the server. Co-locating the client keeps the run free
     of proxy/network distortion; the endpoint is the real vLLM
     OpenAI-compatible API either way.
  3. The local entrypoint pulls the artifacts back through the
     volume as JSON (never through Modal's pickle return path),
     computes GPU-seconds and a spend ESTIMATE from Modal's published
     L4 per-second rate, and writes report.json, answers.json and
     run_manifest.json into this directory.

Spend discipline: the GPU function is capped at 1800s, so the worst
case GPU spend is 1800 x $0.000206 = $0.37 — under the cell's $5 stop
by construction. The estimate is labelled an estimate, never a
billing figure.

Run (from the repo root, with the tune-and-serve venv's modal CLI):
    ../builds/tune-and-serve/.venv/bin/modal run eval_allam/modal_allam.py
Stop everything afterwards:
    ../builds/tune-and-serve/.venv/bin/modal app stop agent-ops-allam-cell
"""

from __future__ import annotations

import json
import time
from pathlib import Path

import modal

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent

APP_NAME = "agent-ops-allam-cell"
VOLUME_NAME = "agent-ops-allam-hf-cache"
HF_CACHE = "/hf-cache"
MODEL_ID = "humain-ai/ALLaM-7B-Instruct-preview"
SERVED_MODEL_NAME = "allam-7b-instruct-preview"
# Modal's published L4 rate (tune-and-serve plan §8, checked Dec 4, 2026).
MODAL_L4_USD_PER_SEC = 0.000206
GPU_TIMEOUT_S = 1800

volume = modal.Volume.from_name(VOLUME_NAME, create_if_missing=True)

download_image = modal.Image.debian_slim(python_version="3.12").pip_install(
    "huggingface-hub~=0.36.0"
)

gpu_image = (
    modal.Image.debian_slim(python_version="3.12")
    .pip_install("vllm==0.34.0")
    .add_local_dir(str(HERE), "/repo/eval_allam")
)

app = modal.App(APP_NAME)


@app.function(image=download_image, volumes={HF_CACHE: volume}, timeout=1800)
def download_weights() -> dict:
    """Snapshot-download the model into the shared HF cache volume."""
    import os

    os.environ["HF_HOME"] = HF_CACHE
    from huggingface_hub import snapshot_download

    started = time.time()
    path = snapshot_download(repo_id=MODEL_ID)
    volume.commit()
    return {"path": path, "seconds": round(time.time() - started, 1)}


@app.function(image=gpu_image, gpu="L4", volumes={HF_CACHE: volume}, timeout=GPU_TIMEOUT_S)
def cell() -> str:
    """Serve ALLaM with vLLM; run the frozen slice; artifacts to the
    volume as JSON. Only a plain status string crosses the wire."""
    import traceback

    try:
        payload = _cell_body()
        out_dir = Path(HF_CACHE) / "cell_out"
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / "result.json").write_text(json.dumps(payload))
        volume.commit()
        return "ok"
    except Exception:
        try:
            out_dir = Path(HF_CACHE) / "cell_out"
            out_dir.mkdir(parents=True, exist_ok=True)
            (out_dir / "error.json").write_text(json.dumps({"traceback": traceback.format_exc()}))
            volume.commit()
        except Exception:
            pass
        return "error: " + traceback.format_exc(limit=3)


def _cell_body() -> dict:
    import os
    import shutil
    import signal
    import subprocess
    import sys
    import urllib.request

    os.environ["HF_HOME"] = HF_CACHE
    sys.path.insert(0, "/repo/eval_allam")

    import run_eval

    t_start = time.time()
    timings = {}

    def sh(cmd):
        return subprocess.run(cmd, capture_output=True, text=True).stdout.strip()

    manifest = {
        "gpu": sh(
            [
                "nvidia-smi",
                "--query-gpu=name,driver_version,memory.total",
                "--format=csv,noheader",
            ]
        ),
    }
    import vllm

    manifest.update(
        {
            "vllm_version": vllm.__version__,
            "model": MODEL_ID,
            "served_model_name": SERVED_MODEL_NAME,
            "provider": "Modal",
            "gpu_requested": "L4",
        }
    )

    cmd = [
        shutil.which("vllm") or "vllm",
        "serve",
        MODEL_ID,
        "--served-model-name",
        SERVED_MODEL_NAME,
        "--host",
        "127.0.0.1",
        "--port",
        "8000",
        "--dtype",
        "bfloat16",
        "--max-model-len",
        "4096",
        "--gpu-memory-utilization",
        "0.90",
        "--seed",
        "42",
    ]
    manifest["serve_command"] = " ".join(cmd)
    manifest["generation"] = run_eval.GENERATION
    env = dict(os.environ, HF_HOME=HF_CACHE, VLLM_LOGGING_LEVEL="INFO")
    log_path = "/tmp/vllm_server.log"
    log_file = open(log_path, "wb")
    proc = subprocess.Popen(
        cmd, stdout=log_file, stderr=subprocess.STDOUT, env=env, preexec_fn=os.setsid
    )
    try:
        deadline = time.time() + 900
        while True:
            if proc.poll() is not None:
                log_file.flush()
                tail = Path(log_path).read_text(errors="replace")[-4000:]
                raise RuntimeError(f"vLLM exited early ({proc.returncode}):\n{tail}")
            try:
                with urllib.request.urlopen("http://127.0.0.1:8000/health", timeout=5) as resp:
                    if resp.status == 200:
                        break
            except Exception:
                if time.time() > deadline:
                    raise RuntimeError("vLLM did not become healthy in 900s")
                time.sleep(5)
        timings["server_start_s"] = round(time.time() - t_start, 1)

        t_eval = time.time()
        report, answers = run_eval.run("http://127.0.0.1:8000", SERVED_MODEL_NAME)
        timings["eval_s"] = round(time.time() - t_eval, 1)
    finally:
        try:
            os.killpg(os.getpgid(proc.pid), signal.SIGTERM)
            proc.wait(timeout=30)
        except Exception:
            try:
                os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
            except Exception:
                pass
        log_file.flush()
        manifest["server_log_tail"] = Path(log_path).read_text(errors="replace")[-2000:]

    timings["total_container_s"] = round(time.time() - t_start, 1)
    return {"manifest": manifest, "timings": timings, "report": report, "answers": answers}


@app.local_entrypoint()
def main():
    import subprocess
    import sys
    import tempfile

    wall_start = time.time()
    print("downloading weights into the Modal volume (CPU function)…")
    dl = download_weights.remote()
    print(f"weights ready at {dl['path']} in {dl['seconds']}s")

    print("running the ALLaM cell (serve + frozen slice)…")
    status = cell.remote()
    wall_s = round(time.time() - wall_start, 1)
    if status != "ok":
        with tempfile.TemporaryDirectory() as tmp:
            subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "modal",
                    "volume",
                    "get",
                    VOLUME_NAME,
                    "cell_out/error.json",
                    str(Path(tmp) / "error.json"),
                ],
                check=False,
                capture_output=True,
            )
            err_path = Path(tmp) / "error.json"
            detail = (
                json.loads(err_path.read_text())["traceback"]
                if err_path.exists()
                else "(no error.json found)"
            )
        raise SystemExit(f"ALLaM cell GPU function failed.\n{status}\n{detail}")

    with tempfile.TemporaryDirectory() as tmp:
        out_file = Path(tmp) / "result.json"
        subprocess.run(
            [
                sys.executable,
                "-m",
                "modal",
                "volume",
                "get",
                VOLUME_NAME,
                "cell_out/result.json",
                str(out_file),
            ],
            check=True,
            capture_output=True,
        )
        result = json.loads(out_file.read_text())

    gpu_s = result["timings"]["total_container_s"]
    estimate = gpu_s * MODAL_L4_USD_PER_SEC
    run_manifest = {
        "cell": "allam-7b-instruct-preview",
        "date": "2026-12-05",
        "environment": result["manifest"],
        "timings": result["timings"],
        "local_wall_clock_s": wall_s,
        "weights_download_s_cpu_function": dl["seconds"],
        "gpu_seconds_billed_basis": gpu_s,
        "spend_estimate_usd": round(estimate, 2),
        "spend_basis": (
            f"GPU-seconds x Modal's published L4 rate ${MODAL_L4_USD_PER_SEC}/s "
            "(tune-and-serve plan §8, checked Dec 4, 2026). ESTIMATE — not a "
            "Modal billing figure. The CPU weights-download function and image "
            "builds are billed separately by Modal at CPU rates and are not in "
            "this number."
        ),
    }
    (HERE / "report.json").write_text(
        json.dumps(result["report"], indent=2, sort_keys=True, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    (HERE / "answers.json").write_text(
        json.dumps(result["answers"], indent=2, sort_keys=True, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    (HERE / "run_manifest.json").write_text(
        json.dumps(run_manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    report = result["report"]
    print(f"allam slice: {report['passed']}/{report['total']} passed ({report['pass_rate']:.1%})")
    print(f"GPU time {gpu_s}s, spend estimate ${estimate:.2f}, local wall clock {wall_s}s")
    print(
        "artifacts written: eval_allam/report.json, eval_allam/answers.json, "
        "eval_allam/run_manifest.json"
    )
