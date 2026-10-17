from __future__ import annotations

import argparse
from dataclasses import dataclass, field

from .codes import DEFAULT_ALPHABET

DEFAULT_BASE_URL = "https://discord.com/api/v10"
DEFAULT_UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
              "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36")


@dataclass(slots=True)
class Config:
    count: int = 100
    length: int = 16
    alphabet: str = DEFAULT_ALPHABET
    concurrency: int = 6
    timeout: float = 12.0
    retries: int = 6
    min_delay: float = 0.0
    max_delay: float = 5.0
    proxies: list[str] = field(default_factory=list)
    tokens: list[str] = field(default_factory=list)
    user_agent: str = DEFAULT_UA
    output: str = "results"
    fmt: str = "csv"
    only_hits: bool = False
    seed: int | None = None
    prefix: str = ""
    sequential: bool = False
    start_index: int = 0
    max_found: int = 0
    webhook: str | None = None
    codes_file: str | None = None
    dedupe: bool = True
    base_url: str = DEFAULT_BASE_URL
    quiet: bool = False
    verbose: bool = False


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="discord-gift-tool",
        description="Generate Discord gift links and test whether they resolve.",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    p.add_argument("-n", "--count", type=int, default=100,
                   help="How many codes to generate (0 = unlimited)")
    p.add_argument("-l", "--length", type=int, default=24,
                   help="Total code length (Discord uses 16 or 24)")
    p.add_argument("--prefix", default="", help="Fixed prefix for every generated code")
    p.add_argument("--alphabet", default=DEFAULT_ALPHABET, help="Character set to sample from")
    p.add_argument("-c", "--concurrency", type=int, default=6, help="Parallel in-flight requests")
    p.add_argument("-t", "--timeout", type=float, default=12.0, help="Per-request timeout (s)")
    p.add_argument("--retries", type=int, default=6, help="Retries per code on 429/5xx")
    p.add_argument("--min-delay", type=float, default=0.0, help="Floor for the adaptive delay")
    p.add_argument("--max-delay", type=float, default=5.0, help="Ceiling for the adaptive delay")
    p.add_argument("--token", action="append", default=[], help="Auth token (repeatable)")
    p.add_argument("--token-file", help="File with one token per line")
    p.add_argument("--proxy", action="append", default=[], help="Proxy URL (repeatable)")
    p.add_argument("--proxy-file", help="File with one proxy URL per line")
    p.add_argument("--ua", default=DEFAULT_UA, help="User-Agent header")
    p.add_argument("-o", "--output", default="results", help="Output file base name")
    p.add_argument("--format", dest="fmt", default="csv",
                   choices=["csv", "jsonl", "none"], help="Output format")
    p.add_argument("--only-hits", action="store_true",
                   help="Write only 200-response codes to the main file")
    p.add_argument("--seed", type=int, help="Seed for reproducible random codes")
    p.add_argument("-l", "--length", type=int, default=24,
                help="Total code length (24 = current, 16 = legacy)")
    p.add_argument("--link-base", default="https://discord.com/gifts")
    p.add_argument("--sequential", action="store_true",
                   help="Enumerate codes in base-N order instead of randomly")
    p.add_argument("--start-index", type=int, default=0,
                   help="Starting counter for --sequential")
    p.add_argument("--max-found", type=int, default=0,
                   help="Stop after N recognised codes (0 = never stop early)")
    p.add_argument("--webhook", help="Discord webhook URL for hits")
    p.add_argument("--codes-file", help="Check codes from a file instead of generating")
    p.add_argument("--no-dedupe", action="store_true", help="Allow duplicate random codes")
    p.add_argument("--base-url", default=DEFAULT_BASE_URL, help="Discord API base URL")
    p.add_argument("-q", "--quiet", action="store_true", help="No progress bar")
    p.add_argument("-v", "--verbose", action="store_true", help="Log every checked code")
    p.add_argument("--version", action="version", version="discord-gift-tool 1.1.0")
    return p


def _read_lines(path: str | None) -> list[str]:
    if not path:
        return []
    with open(path, "r", encoding="utf-8") as fh:
        return [ln.strip() for ln in fh if ln.strip() and not ln.startswith("#")]


def parse_args(argv: list[str] | None = None) -> Config:
    args = build_parser().parse_args(argv)

    tokens = list(args.token) + _read_lines(args.token_file)
    proxies = list(args.proxy) + _read_lines(args.proxy_file)

    if args.length < 2:
        raise SystemExit("error: --length must be at least 2")
    if args.prefix and len(args.prefix) >= args.length:
        raise SystemExit("error: --prefix must be shorter than --length")
    if args.concurrency < 1:
        raise SystemExit("error: --concurrency must be >= 1")

    return Config(
        count=args.count,
        length=args.length,
        alphabet=args.alphabet,
        concurrency=args.concurrency,
        timeout=args.timeout,
        retries=args.retries,
        min_delay=args.min_delay,
        max_delay=args.max_delay,
        proxies=proxies,
        tokens=tokens,
        user_agent=args.ua,
        output=args.output,
        fmt=args.fmt,
        only_hits=args.only_hits,
        seed=args.seed,
        prefix=args.prefix,
        sequential=args.sequential,
        start_index=args.start_index,
        max_found=args.max_found,
        webhook=args.webhook,
        codes_file=args.codes_file,
        dedupe=not args.no_dedupe,
        base_url=args.base_url,
        quiet=args.quiet,
        verbose=args.verbose,
    )