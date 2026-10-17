#!/usr/bin/env python3
from __future__ import annotations

import asyncio
import sys

from giftcheck.config import parse_args
from giftcheck.runner import Runner


def main(argv: list[str] | None = None) -> int:
    cfg = parse_args(argv)
    runner = Runner(cfg)

    try:
        stats = asyncio.run(runner.run())
    except KeyboardInterrupt:
        print("\ninterrupted by user")
        return 130

    print(
        f"\ndone in {stats.elapsed:.1f}s | "
        f"checked {stats.checked} | valid {stats.valid} | "
        f"redeemed {stats.redeemed} | invalid {stats.invalid} | errors {stats.errors}"
    )
    print(f"results -> {runner.writer.path}")
    print(f"hits    -> {runner.writer.valid_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())