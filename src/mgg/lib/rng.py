"""Keyed randomness: every random draw is a function of named keys, never of call order, so every design sees the
same videos, the same noise and the same teacher mistakes."""
from __future__ import annotations

import hashlib
import random


def u(*keys: object) -> float:
    """A uniform number in [0, 1) fixed by the keys."""
    h = hashlib.blake2b(repr(keys).encode(), digest_size=8).digest()
    return int.from_bytes(h, "big") / 2**64


def rng(*keys: object) -> random.Random:
    """A generator seeded by the keys, for structural generation."""
    return random.Random(int(u(*keys) * 2**53))
