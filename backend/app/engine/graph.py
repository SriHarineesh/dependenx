"""Directed service graph built with NetworkX.

Edges point from provider to consumer, i.e. in the direction a change propagates:
``user-service -> order-service`` means Order Service depends on User Service.
"""
from __future__ import annotations

from typing import Iterable

import networkx as nx

from .facts import Dependency, ServiceInfo

CONF_RANK = {"confirmed": 3, "declared": 2, "inferred": 1}


def build_graph(services: dict[str, ServiceInfo], deps: Iterable[Dependency]) -> nx.DiGraph:
    g = nx.DiGraph()
    for key, svc in services.items():
        g.add_node(key, name=svc.name, criticality=svc.criticality)
    for d in deps:
        if d.provider not in services or d.consumer not in services:
            continue
        if g.has_edge(d.provider, d.consumer):
            data = g.edges[d.provider, d.consumer]
            data["deps"].append(d)
            if CONF_RANK[d.confidence] > CONF_RANK[data["confidence"]]:
                data["confidence"] = d.confidence
            data["types"].add(d.type)
        else:
            g.add_edge(d.provider, d.consumer, deps=[d], confidence=d.confidence, types={d.type})
    return g


def downstream(g: nx.DiGraph, source: str) -> set[str]:
    """All services reachable from ``source`` (cycle-safe)."""
    if source not in g:
        return set()
    return set(nx.descendants(g, source))


def direct_dependents(g: nx.DiGraph, source: str) -> list[str]:
    return sorted(g.successors(source)) if source in g else []


def dependency_paths(g: nx.DiGraph, source: str, target: str, max_len: int = 6, limit: int = 10) -> list[list[str]]:
    """Distinct simple paths (no repeated node, so cycles cannot loop)."""
    if source not in g or target not in g or source == target:
        return []
    seen: set[tuple[str, ...]] = set()
    out: list[list[str]] = []
    for p in nx.all_simple_paths(g, source, target, cutoff=max_len):
        t = tuple(p)
        if t not in seen:
            seen.add(t)
            out.append(p)
        if len(out) >= limit:
            break
    return sorted(out, key=len)


def cycles(g: nx.DiGraph, limit: int = 20) -> list[list[str]]:
    out: list[list[str]] = []
    for c in nx.simple_cycles(g):
        out.append(c)
        if len(out) >= limit:
            break
    return out
