"""Offline fixture only. Never dispatch requests or write historical results."""

import json
from pathlib import Path


def run_pilot():
    config = json.loads(Path(__file__).with_name("protocol.json").read_text())
    out = Path("results/phase04_5/mock/pilot-01")
    out.mkdir(parents=True, exist_ok=True)
    with (out / "mock_events.jsonl").open("x", encoding="utf-8") as handle:
        for model in config["models"]:
            event = {
                "mode": "mock", "run_id": "mock-pilot-01",
                "model_label": model["version"], "arm": "S1",
                "synthetic_score": 1, "status": "fixture", "live_requests": 0,
            }
            handle.write(json.dumps(event) + "\n")
    print("MOCK ONLY: 0 live requests. Excluded from scientific gates.")


if __name__ == "__main__":
    run_pilot()
