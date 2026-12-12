"""Structural invariants that a record must satisfy before it is published."""

from __future__ import annotations

from collections import Counter

from .resolve import Issue
from .schema import Product, Variant


def _dupes(items: list[str]) -> list[str]:
    return [k for k, n in Counter(items).items() if n > 1]


def check_variant(product: Product, v: Variant) -> list[Issue]:
    out: list[Issue] = []

    def err(msg: str) -> None:
        out.append(Issue("error", product.id, v.id, msg))

    def review(msg: str) -> None:
        out.append(Issue("review", product.id, v.id, msg))

    slots = {s.label: s for s in v.slots}
    for d in _dupes([s.label for s in v.slots]):
        err(f"duplicate slot label {d!r}")
    for d in _dupes([t.name for t in v.topologies]):
        err(f"duplicate topology name {d!r}")

    for s in v.slots:
        if s.physical_width and s.electrical_lanes_max and s.electrical_lanes_max > s.physical_width:
            err(f"slot {s.label}: electrical x{s.electrical_lanes_max} > physical x{s.physical_width}")
        if s.cpu_index is not None and v.cpu_socket_count and s.cpu_index >= v.cpu_socket_count:
            err(f"slot {s.label}: cpu_index {s.cpu_index} but only {v.cpu_socket_count} socket(s)")

    m = v.memory
    if m.max_active_channels_total and m.dimm_slots and m.max_active_channels_total > m.dimm_slots:
        err("memory: more active channels than DIMM slots")
    if m.max_active_channels_total and m.channels_per_cpu and v.cpu_socket_count:
        if m.max_active_channels_total > m.channels_per_cpu * v.cpu_socket_count:
            err("memory: active channels exceed channels_per_cpu x sockets")

    storage = {x.label for x in v.storage}
    for d in _dupes([x.label for x in v.storage]):
        err(f"duplicate storage label {d!r}")
    for d in _dupes([c.label for c in v.memory.configs]):
        err(f"duplicate memory config label {d!r}")
    for x in v.storage:
        if x.pcie_lanes and "pcie" not in x.protocols:
            err(f"storage {x.label}: pcie_lanes set but protocol 'pcie' not listed")

    used: set[str] = set()
    for t in v.topologies:
        for ts in t.storage:
            if ts.interface not in storage:
                err(f"topology {t.name}: unknown storage interface {ts.interface!r}")
        for d in _dupes([ts.interface for ts in t.storage]):
            err(f"topology {t.name}: storage {d!r} listed twice")
        labels = [ts.slot for ts in t.slots]
        for d in _dupes(labels):
            err(f"topology {t.name}: slot {d!r} listed twice")
        ups = {u.id: u for u in t.uplinks}
        for d in _dupes([u.id for u in t.uplinks]):
            err(f"topology {t.name}: duplicate uplink {d!r}")
        for u in t.uplinks:
            seen, cur = set(), u
            while cur.parent is not None:
                if cur.parent not in ups:
                    err(f"topology {t.name}: uplink {cur.id} has unknown parent {cur.parent!r}")
                    break
                if cur.parent in seen or cur.parent == u.id:
                    err(f"topology {t.name}: uplink cycle at {u.id}")
                    break
                seen.add(cur.parent)
                cur = ups[cur.parent]
        if t.requirements.cpu_count and v.cpu_socket_count and t.requirements.cpu_count > v.cpu_socket_count:
            err(f"topology {t.name}: needs {t.requirements.cpu_count} CPUs, board has {v.cpu_socket_count}")
        for ts in t.slots:
            s = slots.get(ts.slot)
            if s is None:
                err(f"topology {t.name}: unknown slot {ts.slot!r}")
                continue
            used.add(ts.slot)
            if ts.uplink is not None and ts.uplink not in ups:
                err(f"topology {t.name}: slot {ts.slot} uses unknown uplink {ts.uplink!r}")
            if not ts.inherits("lanes") and ts.lanes and s.electrical_lanes_max and ts.lanes > s.electrical_lanes_max:
                err(f"topology {t.name}: slot {ts.slot} x{ts.lanes} exceeds slot max x{s.electrical_lanes_max}")
            if not ts.inherits("generation") and ts.generation and s.generation and ts.generation > s.generation:
                err(f"topology {t.name}: slot {ts.slot} Gen{ts.generation} exceeds slot max Gen{s.generation}")

    if v.slots and not v.topologies:
        review("slots recorded but no topology: simultaneous use is undocumented, strict search cannot match")
    for label in slots.keys() - used:
        review(f"slot {label} appears in no topology")
    return out


def check_product(p: Product) -> list[Issue]:
    out: list[Issue] = []
    for d in _dupes([v.id for v in p.variants]):
        out.append(Issue("error", p.id, None, f"duplicate variant id {d!r}"))
    for d in _dupes([s.id for s in p.sources]):
        out.append(Issue("error", p.id, None, f"duplicate source id {d!r}"))
    for v in p.variants:
        out += check_variant(p, v)
    out += check_configurations(p)
    return out


def check_configurations(p: Product) -> list[Issue]:
    """factory configurations (SKUs): references must exist, part numbers are unique, a quote needs its source"""
    out: list[Issue] = []
    vids, sids = {v.id for v in p.variants}, {s.id for s in p.sources}
    for d in _dupes([c.part_number for c in p.configurations]):
        out.append(Issue("error", p.id, None, f"duplicate configuration part number {d!r}"))
    for c in p.configurations:
        where = f"configurations.{c.part_number}"
        if c.variant is not None and c.variant not in vids:
            out.append(Issue("error", p.id, None, f"configuration {c.part_number!r} names unknown variant {c.variant!r}", where))
        if c.variant is None and len(vids) > 1:
            out.append(Issue("review", p.id, None, f"configuration {c.part_number!r}: model has several variants, "
                                                   "none named", where))
        if c.source is not None and c.source not in sids:
            out.append(Issue("error", p.id, None, f"configuration {c.part_number!r} cites unknown source {c.source!r}", where))
        if (c.quote or c.page) and c.source is None:
            out.append(Issue("error", p.id, None, f"configuration {c.part_number!r}: quote / page without a source", where))
        if c.source is not None and not (c.quote and c.page):
            out.append(Issue("review", p.id, None, f"configuration {c.part_number!r}: no quote and page; unverified", where))
    return out
