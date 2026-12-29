"""Koliko pretraga još sme da traje: vreme, broj koraka i zahtev za prekid."""

import time
from collections.abc import Callable

from app.generator.contract import ShouldStop, SolveSettings


class Budget:
    def __init__(self, settings: SolveSettings, should_stop: ShouldStop, clock: Callable[[], float] = time.monotonic):
        self._clock = clock
        self._started = clock()
        self._limit = settings.time_limit_seconds
        self._max_steps = settings.max_steps
        self._should_stop = should_stop
        self.steps = 0
        self.stopped = False

    def asked_to_stop(self) -> bool:
        """Da li je tražen prekid. Početni raspored ne broji korake i ne gleda vreme, samo ovo."""
        if not self.stopped and self._should_stop():
            self.stopped = True
        return self.stopped

    def spent(self, share: float = 1.0) -> bool:
        """Da li je potrošen dati deo vremena i koraka, ili je tražen prekid."""
        if self.stopped or self._should_stop():
            self.stopped = True
            return True
        if self._max_steps is not None and self.steps >= self._max_steps * share:
            return True
        return self._clock() - self._started >= self._limit * share

    def progress(self) -> float:
        """Koliki je deo vremena ili koraka prošao, od 0 do 1. Gleda se ono čega je prošlo više."""
        by_time = (self._clock() - self._started) / self._limit if self._limit > 0 else 1.0
        by_steps = 0.0 if not self._max_steps else self.steps / self._max_steps
        return min(1.0, max(by_time, by_steps))
