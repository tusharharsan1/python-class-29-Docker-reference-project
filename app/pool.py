"""The copies of one service: all of them, the ready ones, and whose turn it is."""
import asyncio
import itertools

import httpx

from app.core.observe import log


class Pool:
    def __init__(self, name: str, addresses: list[str]):
        self.name = name
        self.addresses = addresses  # every copy we were told about
        self.ready: list[str] = []  # the copies that answered the last health check
        self.turns = itertools.cycle(self.ready)  # nobody is ready yet, so nobody gets a turn

    def pick(self) -> str | None:
        """Round robin: the next ready copy, or None when no copy is ready."""
        return next(self.turns, None)

    def set_ready(self, ready: list[str]) -> None:
        if ready != self.ready:
            log.info("%s ready copies: %s", self.name, ", ".join(ready) or "none")
            self.ready = ready
            self.turns = itertools.cycle(ready)

    def mark_down(self, address: str) -> None:
        self.set_ready([copy for copy in self.ready if copy != address])

    async def check(self, http: httpx.AsyncClient) -> None:
        """Asks every copy, also the ones that were down, so a copy that comes back joins again."""
        answers = await asyncio.gather(*(is_up(http, copy) for copy in self.addresses))
        self.set_ready([copy for copy, up in zip(self.addresses, answers) if up])


async def is_up(http: httpx.AsyncClient, address: str) -> bool:
    try:
        return (await http.get(f"{address}/health", timeout=1.0)).status_code == 200
    except httpx.HTTPError:
        return False
