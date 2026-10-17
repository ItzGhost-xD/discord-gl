from __future__ import annotations

import csv
import json
from pathlib import Path

from .models import GiftResult


class OutputWriter:
    """Streams every result to disk as it lands (crash-safe)."""

    def __init__(self, cfg):
        self.cfg = cfg
        self.fmt = cfg.fmt.lower()
        self.path = Path(cfg.output).with_suffix(
            {"csv": ".csv", "jsonl": ".jsonl", "json": ".jsonl", "none": ".log"}.get(self.fmt, ".csv")
        )
        self.valid_path = self.path.with_name(self.path.stem + "_valid.txt")
        self._fh = None
        self._csv = None
        self._valid_fh = None

    def open(self) -> None:
        if self.fmt != "none":
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self._fh = open(self.path, "w", encoding="utf-8", newline="")
            if self.fmt == "csv":
                self._csv = csv.DictWriter(self._fh, fieldnames=list(GiftResult("x", "x").to_row().keys()))
                self._csv.writeheader()
        self.valid_path.parent.mkdir(parents=True, exist_ok=True)
        self._valid_fh = open(self.valid_path, "a", encoding="utf-8")

    def write(self, result: GiftResult, only_hits: bool = False) -> None:
        if self._fh is not None and (not only_hits or result.is_hit):
            if self.fmt == "csv":
                self._csv.writerow(result.to_row())
            else:
                self._fh.write(json.dumps(result.to_row()) + "\n")
            self._fh.flush()

    def write_valid(self, result: GiftResult) -> None:
        if self._valid_fh is not None:
            label = result.status.upper()
            extra = f" | {result.plan}" if result.plan else ""
            self._valid_fh.write(f"{result.url} | {label}{extra}\n")
            self._valid_fh.flush()

    def close(self) -> None:
        for fh in (self._fh, self._valid_fh):
            try:
                if fh:
                    fh.close()
            except Exception:
                pass