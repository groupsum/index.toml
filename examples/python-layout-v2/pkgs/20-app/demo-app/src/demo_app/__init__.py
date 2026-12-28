"""App layer that consumes the shared greeting."""

from demo_base import GREETING


def greet() -> str:
    return GREETING
