"""Generate the frontend's static snapshot (frontend/src/snapshot.json).

The GitHub Pages demo has no live API, so api.ts falls back to this
bundled snapshot for GETs. It is produced by driving the real FastAPI
app in-process (TestClient) over every GET the dashboard uses —
lists plus the per-item details the UI fetches on click — so the
snapshot can never drift from the API's own response shapes.

Run after any change to the seeded data or the ALLaM cell:

    .venv/bin/python scripts/make_snapshot.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from fastapi.testclient import TestClient  # noqa: E402

from agent_ops.api import app  # noqa: E402

OUT = ROOT / "frontend" / "src" / "snapshot.json"

LIST_PATHS = [
    "/api/clients",
    "/api/agents",
    "/api/monitoring",
    "/api/exceptions",
    "/api/cases",
    "/api/audit",
    "/api/engagements",
    "/api/allam",
    "/api/rl-tasks",
    "/api/sandbox",
    "/api/proto-sprint",
    "/api/ats-execution",
    "/api/referral-intake",
    "/api/deployments",
    "/api/order-to-care",
    "/api/revenue-field",
    "/api/field-deployment",
    "/api/prompt-workbench",
]


def main() -> None:
    client = TestClient(app)
    snapshot: dict[str, object] = {}
    for path in LIST_PATHS:
        response = client.get(path)
        response.raise_for_status()
        snapshot[path] = response.json()
    for agent in snapshot["/api/agents"]:  # type: ignore[union-attr]
        path = f"/api/agents/{agent['agent_id']}"
        snapshot[path] = client.get(path).json()
    for case in snapshot["/api/cases"]:  # type: ignore[union-attr]
        path = f"/api/cases/{case['case_id']}"
        snapshot[path] = client.get(path).json()
    for engagement in snapshot["/api/engagements"]:  # type: ignore[union-attr]
        path = f"/api/engagements/{engagement['engagement_id']}"
        snapshot[path] = client.get(path).json()
    OUT.write_text(json.dumps(snapshot, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    allam = snapshot["/api/allam"]  # type: ignore[index]
    print(
        f"wrote {OUT} ({len(snapshot)} paths; allam status: "
        f"{allam.get('status') if isinstance(allam, dict) else '?'})"
    )


if __name__ == "__main__":
    main()
