from __future__ import annotations

import asyncio
import sys
import time

import aiohttp

from .checker import GiftChecker
from .codes import CodeSource
from .config import Config
from .models import GiftResult, Stats
from .output import OutputWriter
from .ratelimit import AdaptiveLimiter, TokenPool

RESET = "\033[0m"
DIM = "\033[2m"
GREEN = "\033[92m"
YELLOW = "\033[93m"
RED = "\033[91m"
CYAN = "\033[96m"


class Runner:
    def __init__(self, cfg: Config):
        self.cfg = cfg
        self.stats = Stats()
        self.writer = OutputWriter(cfg)
        self.limiter = AdaptiveLimiter(
            initial=cfg.min_delay,
            minimum=cfg.min_delay,
            maximum=cfg.max_delay,
        )
        self.tokens = TokenPool(cfg.tokens)
        self._stop = asyncio.Event()
        self._hits: list[GiftResult] = []
        self._proxy_cycle = None
        if cfg.proxies:
            import itertools
            self._proxy_cycle = itertools.cycle(cfg.proxies)

    # ---------------------------------------------------------------- helpers

    def _next_proxy(self) -> str | None:
        if self._proxy_cycle is None:
            return None
        return next(self._proxy_cycle)

    def _print(self, text: str) -> None:
        if self.cfg.quiet:
            return
        sys.stdout.write("\r" + text + " " * 10)
        sys.stdout.flush()

    def _log(self, text: str) -> None:
        if self.cfg.quiet:
            print(text)
        else:
            sys.stdout.write("\r" + text + " " * 20 + "\n")
            sys.stdout.flush()

    # ------------------------------------------------------------------ tasks

    async def _produce(self, queue: asyncio.Queue) -> None:
        for code in CodeSource(self.cfg):
            if self._stop.is_set():
                break
            if self.cfg.max_found and len(self._hits) >= self.cfg.max_found:
                break
            await queue.put(code)

    async def _work(self, queue: asyncio.Queue, checker: GiftChecker) -> None:
        while True:
            try:
                code = queue.get_nowait()
            except asyncio.QueueEmpty:
                if self._stop.is_set():
                    return
                code = await queue.get()
            try:
                result = await checker.check(code)
                self.stats.record(result)
                self.writer.write(result, only_hits=self.cfg.only_hits)

                if result.is_hit:
                    self.writer.write_valid(result)
                    self._hits.append(result)
                    self._on_hit(result)
                elif self.cfg.verbose:
                    self._log(f"{DIM}{result.code}{RESET} -> {result.status}")

                if self.cfg.max_found and len(self._hits) >= self.cfg.max_found:
                    self._stop.set()
            finally:
                queue.task_done()

    def _on_hit(self, result: GiftResult) -> None:
        colour = GREEN if result.status == "valid" else YELLOW
        self._log(
            f"{colour}[{result.status.upper()}]{RESET} {CYAN}{result.url}{RESET}"
            f"{' | ' + result.plan if result.plan else ''}"
            f"{' | trial' if result.trial else ''}"
        )
        if self.cfg.webhook:
            asyncio.create_task(self._post_webhook(result))

    async def _post_webhook(self, result: GiftResult) -> None:
        payload = {
            "content": None,
            "embeds": [{
                "title": f"Gift code {result.status}",
                "url": result.url,
                "color": 0x57F287 if result.status == "valid" else 0xFEE75C,
                "fields": [
                    {"name": "Code", "value": f"`{result.code}`", "inline": True},
                    {"name": "Status", "value": result.status, "inline": True},
                    {"name": "Plan", "value": result.plan or "unknown", "inline": True},
                ],
            }],
        }
        try:
            async with aiohttp.ClientSession() as s:
                await s.post(self.cfg.webhook, json=payload, timeout=aiohttp.ClientTimeout(total=10))
        except Exception:
            pass

    async def _report(self) -> None:
        while True:
            await asyncio.sleep(0.5)
            s = self.stats
            self._print(
                f"{CYAN}checked{RESET} {s.checked} | "
                f"{GREEN}valid{RESET} {s.valid} | "
                f"{YELLOW}redeemed{RESET} {s.redeemed} | "
                f"{RED}429{RESET} {s.rate_limited} | "
                f"err {s.errors} | "
                f"{s.speed:.1f}/s | delay {self.limiter.delay:.2f}s"
            )

    # ------------------------------------------------------------------- main

    async def run(self) -> Stats:
        self.writer.open()
        connector = aiohttp.TCPConnector(
            limit=self.cfg.concurrency * 2,
            ttl_dns_cache=600,
            enable_cleanup_closed=True,
        )
        timeout = aiohttp.ClientTimeout(total=self.cfg.timeout)

        try:
            async with aiohttp.ClientSession(connector=connector, timeout=timeout) as session:
                checker = GiftChecker(session, self.cfg, self.limiter,
                                      self.tokens, self.stats)
                queue: asyncio.Queue[str] = asyncio.Queue(maxsize=max(8, self.cfg.concurrency * 8))
                producer = asyncio.create_task(self._produce(queue))
                workers = [
                    asyncio.create_task(self._work(queue, checker))
                    for _ in range(self.cfg.concurrency)
                ]
                reporter = asyncio.create_task(self._report())

                try:
                    await producer
                    await queue.join()
                except asyncio.CancelledError:
                    self._stop.set()
                    raise
                finally:
                    self._stop.set()
                    for w in workers:
                        w.cancel()
                    reporter.cancel()
                    await asyncio.gather(*workers, reporter, return_exceptions=True)
                    if not self.cfg.quiet:
                        sys.stdout.write("\n")
        finally:
            self.writer.close()

        return self.stats