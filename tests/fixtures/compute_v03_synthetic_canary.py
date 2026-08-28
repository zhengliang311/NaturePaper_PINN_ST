"""Pure file-I/O canary for v0.3 tests; no SUMO step or PINN training."""

from __future__ import annotations

import json
import os
from pathlib import Path


def main() -> None:
    output_root = Path(os.environ["COMPUTE_V03_OUTPUT_ROOT"])
    destination = output_root / "metrics/result.json"
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(
        json.dumps({"canary": "urban-traffic-reproducibility", "value": 1}, sort_keys=True) + "\n",
        encoding="utf-8",
        newline="\n",
    )


if __name__ == "__main__":
    main()
