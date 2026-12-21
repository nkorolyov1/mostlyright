"""Deterministic random numbers that do not depend on the Python version.

An edition of questions must come out the same on every machine and in every
future Python release.  The standard ``random`` module does not promise that
for all of its methods, so the generators use this small counter-mode stream
built on SHA-256 instead.  The same key always gives the same numbers.
"""

from __future__ import annotations

import hashlib
from collections.abc import Sequence
from typing import TypeVar

T = TypeVar("T")


class Rng:
    """A reproducible stream of random integers derived from a text key."""

    def __init__(self, *key: object) -> None:
        self._key = "|".join(str(part) for part in key).encode("utf-8")
        self._counter = 0
        self._pool = 0
        self._pool_bits = 0

    def _bits(self, count: int) -> int:
        while self._pool_bits < count:
            block = hashlib.sha256(self._key + b"#" + str(self._counter).encode("ascii")).digest()
            self._counter += 1
            self._pool = (self._pool << 256) | int.from_bytes(block, "big")
            self._pool_bits += 256
        self._pool_bits -= count
        value = self._pool >> self._pool_bits
        self._pool &= (1 << self._pool_bits) - 1
        return value

    def below(self, limit: int) -> int:
        """Return a uniform integer in ``[0, limit)``."""
        if limit <= 0:
            raise ValueError("limit must be positive")
        width = (limit - 1).bit_length()
        if width == 0:
            return 0
        while True:
            value = self._bits(width)
            if value < limit:
                return value

    def randint(self, low: int, high: int) -> int:
        """Return a uniform integer in ``[low, high]``."""
        if high < low:
            raise ValueError("empty range")
        return low + self.below(high - low + 1)

    def nonzero(self, low: int, high: int) -> int:
        """Return a uniform non-zero integer in ``[low, high]``."""
        while True:
            value = self.randint(low, high)
            if value != 0:
                return value

    def choice(self, items: Sequence[T]) -> T:
        """Return one item, each with the same chance."""
        if not items:
            raise ValueError("cannot choose from an empty sequence")
        return items[self.below(len(items))]

    def chance(self, numerator: int, denominator: int) -> bool:
        """Return True with probability ``numerator / denominator``."""
        return self.below(denominator) < numerator

    def shuffled(self, items: Sequence[T]) -> list[T]:
        """Return the items in a random order (Fisher-Yates)."""
        result = list(items)
        for index in range(len(result) - 1, 0, -1):
            other = self.below(index + 1)
            result[index], result[other] = result[other], result[index]
        return result

    def sample(self, items: Sequence[T], count: int) -> list[T]:
        """Return ``count`` different items in a random order."""
        if count > len(items):
            raise ValueError("sample is larger than the population")
        return self.shuffled(items)[:count]
