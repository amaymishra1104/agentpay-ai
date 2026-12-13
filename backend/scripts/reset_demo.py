"""
Reset demo inventory to the baseline seed state.

Copies ``data/products.seed.json`` over ``data/products.json``.

Run from ``backend``:
    python scripts/reset_demo.py
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path


def reset_products_from_seed() -> Path:
    """Restore data/products.json from data/products.seed.json."""
    repo_root = Path(__file__).resolve().parents[2]
    data_dir = repo_root / "data"
    seed_file = data_dir / "products.seed.json"
    target_file = data_dir / "products.json"

    if not seed_file.exists():
        raise FileNotFoundError(f"Seed inventory file not found: {seed_file}")

    # Validate seed JSON before overwriting products.json
    with seed_file.open("r", encoding="utf-8") as handle:
        payload = json.load(handle)
    if not isinstance(payload, list):
        raise TypeError(f"Expected a JSON list in {seed_file}")

    shutil.copyfile(seed_file, target_file)
    return target_file


def main() -> int:
    target = reset_products_from_seed()
    print(f"Restored demo inventory: {target}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
