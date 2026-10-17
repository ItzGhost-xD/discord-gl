from __future__ import annotations

import random
from typing import Iterator

DEFAULT_ALPHABET = (
    "abcdefghijklmnopqrstuvwxyz"
    "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    "0123456789"
)

GIFT_BASE = "https://discord.com/gifts"      # was https://discord.gift
GIFT_BASE_SHORT = "https://discord.gift"     # keep for alias output


def make_link(code: str, base: str = GIFT_BASE) -> str:
    return f"{base.rstrip('/')}/{code}"


def random_code(length: int, alphabet: str = DEFAULT_ALPHABET,
                rng: random.Random | None = None) -> str:
    rng = rng or random
    return "".join(rng.choices(alphabet, k=length))


def sequential_codes(alphabet: str, length: int, start: int = 0,
                     prefix: str = "") -> Iterator[str]:
    """Enumerate every code of a given length in base-N order.

    Useful for exhaustively sweeping short lengths (62**4 = ~14.7M).
    """
    base = len(alphabet)
    body_len = max(1, length - len(prefix))
    total = base ** body_len
    n = start
    while True:
        x = n % total
        n += 1
        chars = []
        for _ in range(body_len):
            chars.append(alphabet[x % base])
            x //= base
        yield prefix + "".join(reversed(chars))


class CodeSource:
    """Lazily yields codes: from a file, sequential, or random."""

    def __init__(self, cfg):
        self.cfg = cfg
        self._rng = random.Random(cfg.seed)
        self._seen: set[str] = set()

    def __iter__(self) -> Iterator[str]:
        if self.cfg.codes_file:
            yield from self._from_file()
            return
        if self.cfg.sequential:
            yield from self._sequential()
            return
        yield from self._random()

    def _from_file(self) -> Iterator[str]:
        with open(self.cfg.codes_file, "r", encoding="utf-8") as fh:
            for line in fh:
                line = line.split("?")[0].split("#")[0]
                line = "".join(c for c in line if c.isalnum())
                line = line.strip()
                if not line or line.startswith("#"):
                    continue
                if "/" in line:
                    line = line.rstrip("/").rsplit("/", 1)[-1]
                yield line

    def _sequential(self) -> Iterator[str]:
        gen = sequential_codes(self.cfg.alphabet, self.cfg.length,
                               start=self.cfg.start_index, prefix=self.cfg.prefix)
        for code in gen:
            yield code

    def _random(self) -> Iterator[str]:
        body_len = max(1, self.cfg.length - len(self.cfg.prefix))
        produced = 0
        while True:
            code = self.cfg.prefix + random_code(body_len, self.cfg.alphabet, self._rng)
            if self.cfg.dedupe:
                if code in self._seen:
                    continue
                self._seen.add(code)
            produced += 1
            yield code
            if self.cfg.count and produced >= self.cfg.count:
                return