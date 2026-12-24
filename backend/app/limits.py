"""Granice koje štite server: veličina zahteva i broj zahteva jednog klijenta."""

import threading
import time
from collections.abc import Callable

from fastapi import HTTPException, Request
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.config import settings

TOO_LARGE = b'{"detail":"Zahtev je prevelik."}'


class BodyLimit:
    """Odbija zahtev čije je telo veće od dozvoljenog, sa 413.

    Najavljena veličina se proverava pre čitanja. Telo bez najave se broji dok stiže,
    pa prevelik zahtev ne stigne ceo u memoriju.
    """

    def __init__(self, app: ASGIApp, max_bytes: int | None = None):
        self.app = app
        self.max_bytes = max_bytes

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        limit = settings.max_request_bytes if self.max_bytes is None else self.max_bytes
        announced = dict(scope["headers"]).get(b"content-length", b"")
        if announced.isdigit() and int(announced) > limit:
            await self.refuse(send)
            return

        received = 0
        refused = False

        async def counted() -> Message:
            nonlocal received, refused
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > limit:
                    refused = True
                    # Aplikacija dobija prekinutu vezu i ne čita dalje.
                    return {"type": "http.disconnect"}
            return message

        async def guarded(message: Message) -> None:
            # Šta god aplikacija odgovori na prekinuto telo, klijent dobija 413.
            if not refused:
                await send(message)

        try:
            await self.app(scope, counted, guarded)
        except Exception:
            if not refused:
                raise
        if refused:
            await self.refuse(send)

    @staticmethod
    async def refuse(send: Send) -> None:
        headers = [(b"content-type", b"application/json"), (b"content-length", str(len(TOO_LARGE)).encode())]
        await send({"type": "http.response.start", "status": 413, "headers": headers})
        await send({"type": "http.response.body", "body": TOO_LARGE})


class RateLimiter:
    """Brojač zahteva po klijentu u prozoru stalne dužine.

    Stanje je u memoriji jednog procesa. Više procesa ili servera traži zajedničko skladište.
    """

    # Posle ovoliko ključeva istekli prozori se brišu, da mnogo različitih adresa ne napuni memoriju.
    MAX_KEYS = 10_000

    def __init__(self, clock: Callable[[], float] = time.monotonic):
        self.clock = clock
        self.lock = threading.Lock()
        self.windows: dict[tuple[str, str], tuple[float, int]] = {}

    def hit(self, name: str, key: str, limit: int, window: float) -> float | None:
        """Broji zahtev. Vraća koliko sekundi treba čekati ako je granica pređena, inače ništa."""
        now = self.clock()
        with self.lock:
            started, count = self.windows.get((name, key), (now, 0))
            if now - started >= window:
                started, count = now, 0
            if count >= limit:
                return started + window - now
            if len(self.windows) >= self.MAX_KEYS and (name, key) not in self.windows:
                self.windows = {k: v for k, v in self.windows.items() if now - v[0] < window}
            self.windows[(name, key)] = (started, count + 1)
            return None

    def reset(self) -> None:
        with self.lock:
            self.windows.clear()


limiter = RateLimiter()


def rate_limit(name: str, limit: Callable[[], int]):
    """Zavisnost koja ograničava broj zahteva jednog klijenta. Preko granice vraća 429.

    Klijent je adresa sa koje zahtev stiže. Iza posrednika je to adresa posrednika,
    dok produkcioni profil (#58) ne podesi prosleđivanje prave adrese.
    """

    def check(request: Request) -> None:
        client = request.client.host if request.client else "nepoznat"
        wait = limiter.hit(name, client, limit(), settings.rate_limit_window_seconds)
        if wait is not None:
            seconds = max(1, round(wait))
            raise HTTPException(
                status_code=429,
                detail=f"Previše zahteva. Pokušajte ponovo za {seconds} s.",
                headers={"Retry-After": str(seconds)},
            )

    return check
