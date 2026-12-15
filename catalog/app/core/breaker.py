import time


class CircuitBreaker:
    """Stops calling a friend that keeps failing. After a rest, it lets one call try again."""

    def __init__(self, failures: int = 5, rest_seconds: float = 10):
        self.failures = failures            # how many failures in a row open the breaker
        self.rest_seconds = rest_seconds    # how long it stays open
        self.count = 0                      # failures in a row
        self.opened_at: float | None = None

    @property
    def state(self) -> str:
        if self.opened_at is None:
            return "CLOSED"
        if time.monotonic() - self.opened_at >= self.rest_seconds:
            return "HALF_OPEN"
        return "OPEN"

    def allow(self) -> bool:
        return self.state != "OPEN"

    def success(self) -> None:
        self.count = 0
        self.opened_at = None

    def failure(self) -> None:
        self.count += 1
        if self.count >= self.failures or self.state == "HALF_OPEN":
            self.opened_at = time.monotonic()
