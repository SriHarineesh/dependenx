"""Tiny event-bus helpers shared by ShopLite services (in-process stand-in for a broker)."""
from typing import Callable

_SUBSCRIBERS: dict[str, list[Callable[[dict], None]]] = {}


def publish_event(name: str, payload: dict) -> None:
    for handler in _SUBSCRIBERS.get(name, []):
        handler(payload)


def subscribe(name: str):
    def register(fn: Callable[[dict], None]):
        _SUBSCRIBERS.setdefault(name, []).append(fn)
        return fn
    return register
