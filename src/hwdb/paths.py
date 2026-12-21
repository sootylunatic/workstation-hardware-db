"""Field paths used by claims.

Grammar (segments separated by dots; slot/topology/uplink labels cannot contain dots)::

    <variant field>                         socket, cpu_socket_count, chipset, form_factor, ...
    memory.<field>                          memory.channels_per_cpu
    gpu.<field> | power.<field> | npu.<field>
    <option list>.<LABEL>                   cpu_options, gpu_options, psu_options, network, management, raid,
    <option list>.<LABEL>.<field>           bays, other_hardware, ports (presence: value true)
    cpu_support.<FAMILY>.pcie_gen | cpu_support.<FAMILY>            (presence: value true)
    memory.configs.<LABEL>.<field>
    storage.<LABEL>.<field>
    topologies.<NAME>.storage.<LABEL>.<enabled|pcie_lanes>
    slots.<LABEL>.<field>                   slots.PCIE1.electrical_lanes_max
    topologies.<NAME>                       value = topology fingerprint ("sha256:<16 hex>"):
                                            approval of exactly this concurrent configuration
    topologies.<NAME>.slots.<LABEL>.<field> lanes | generation | enabled | uplink (effective value)
    topologies.<NAME>.uplinks.<ID>.<field>
"""

from __future__ import annotations

import hashlib
import json
from typing import Any

from .schema import OPTION_LISTS, Slot, Topology, TopologySlot, Variant

_MISSING = object()


class PathError(KeyError):
    pass


def _enum_plain(v: Any) -> Any:
    return getattr(v, "value", v)


def effective_topology_slot(ts: TopologySlot, slot: Slot, field: str) -> Any:
    if field == "lanes":
        return slot.electrical_lanes_max if ts.inherits("lanes") else ts.lanes
    if field == "generation":
        return slot.generation if ts.inherits("generation") else ts.generation
    return getattr(ts, field)


def topology_slot_source_path(topo: Topology, ts: TopologySlot, field: str) -> str:
    """Path whose claims back an effective topology-slot value."""
    if field in ("lanes", "generation") and ts.inherits(field):
        slot_field = "electrical_lanes_max" if field == "lanes" else "generation"
        return f"slots.{ts.slot}.{slot_field}"
    return f"topologies.{topo.name}.slots.{ts.slot}.{field}"


FINGERPRINT_RE = r"^sha256:[0-9a-f]{16}$"


def topology_fingerprint(variant: Variant, topo: Topology) -> str:
    """Digest of everything a topology approval vouches for.

    Changing any of it (enabling a slot, lanes, generation, connector, riser, CPU
    attachment, uplinks, requirements, tradeoffs, socket count) changes the digest,
    so an earlier approval no longer matches and the field becomes 'conflicting'.
    """
    slots = {s.label: s for s in variant.slots}
    body = {
        "cpu_socket_count": variant.cpu_socket_count,
        "requirements": topo.requirements.model_dump(mode="json"),
        "tradeoffs": sorted(topo.tradeoffs),
        "storage": sorted((x.model_dump(mode="json") for x in topo.storage), key=lambda x: x["interface"]),
        "uplinks": sorted((u.model_dump(mode="json", exclude={"notes"}) for u in topo.uplinks),
                          key=lambda u: u["id"]),
        "slots": [],
    }
    for ts in sorted(topo.slots, key=lambda t: t.slot):
        s = slots.get(ts.slot)
        entry = {"slot": ts.slot, "enabled": ts.enabled, "uplink": ts.uplink}
        if s is not None:
            entry |= {
                "lanes": effective_topology_slot(ts, s, "lanes"),
                "generation": effective_topology_slot(ts, s, "generation"),
                **s.model_dump(mode="json", exclude={"label", "notes", "electrical_lanes_max", "generation",
                                                      "bifurcation"}),
            }
        body["slots"].append(entry)
    digest = hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()
    return f"sha256:{digest[:16]}"


def states_absence(variant: Variant, path: str, value: Any) -> bool:
    """a claim with the value null on a field the record marks as officially absent (field_states: none): also
    whole lists ("slots"), which have no claimable value of their own"""
    return value is None and variant.field_states.get(path) == "none"


def get_value(variant: Variant, path: str) -> Any:
    parts = path.split(".")
    head = parts[0]
    try:
        if head == "memory" and len(parts) == 4 and parts[1] == "configs":
            mc = next(c for c in variant.memory.configs if c.label == parts[2])
            if parts[3] not in type(mc).model_fields or parts[3] == "label":
                raise PathError(path)
            return _enum_plain(getattr(mc, parts[3]))
        if head == "storage" and len(parts) >= 3:  # storage labels may contain dots
            label, fld = ".".join(parts[1:-1]), parts[-1]
            st = next(x for x in variant.storage if x.label == label)
            if fld not in type(st).model_fields or fld == "label":
                raise PathError(path)
            return _enum_plain(getattr(st, fld))
        if head in OPTION_LISTS and len(parts) in (2, 3):
            opt = next(o for o in getattr(variant, head) if o.label == parts[1])
            if len(parts) == 2:
                return True
            if parts[2] not in type(opt).model_fields or parts[2] == "label":
                raise PathError(path)
            return _enum_plain(getattr(opt, parts[2]))
        if head in ("memory", "gpu", "power", "npu") and len(parts) == 2:
            obj = getattr(variant, head)
            if parts[1] not in type(obj).model_fields:
                raise PathError(path)
            return _enum_plain(getattr(obj, parts[1]))
        if head == "cpu_support" and len(parts) in (2, 3):
            cs = next(c for c in variant.cpu_support if c.family == parts[1])
            if len(parts) == 2:
                return True
            if parts[2] not in ("pcie_gen", "min_bios", "max_bios", "latest_bios_supported"):
                raise PathError(path)
            return getattr(cs, parts[2])
        if head == "slots" and len(parts) == 3:
            slot = next(s for s in variant.slots if s.label == parts[1])
            if parts[2] not in Slot.model_fields or parts[2] == "label":
                raise PathError(path)
            return _enum_plain(getattr(slot, parts[2]))
        if head == "topologies" and len(parts) >= 2:
            topo = next(t for t in variant.topologies if t.name == parts[1])
            if len(parts) == 2:
                return topology_fingerprint(variant, topo)
            if len(parts) == 5 and parts[2] == "slots":
                ts = next(s for s in topo.slots if s.slot == parts[3])
                slot = next(s for s in variant.slots if s.label == parts[3])
                if parts[4] not in ("lanes", "generation", "enabled", "uplink"):
                    raise PathError(path)
                return effective_topology_slot(ts, slot, parts[4])
            if len(parts) >= 5 and parts[2] == "storage":
                label, fld = ".".join(parts[3:-1]), parts[-1]
                ts = next(x for x in topo.storage if x.interface == label)
                if fld not in ("enabled", "pcie_lanes"):
                    raise PathError(path)
                return getattr(ts, fld)
            if len(parts) == 5 and parts[2] == "uplinks":
                up = next(u for u in topo.uplinks if u.id == parts[3])
                if parts[4] not in ("link_type", "generation", "lanes", "parent"):
                    raise PathError(path)
                return _enum_plain(getattr(up, parts[4]))
            raise PathError(path)
        if len(parts) == 1 and head in Variant.model_fields and head not in (
            "memory", "slots", "topologies", "gpu", "power", "aliases", "claims", "id", "cpu_support", "storage",
            "npu", *OPTION_LISTS,
        ):
            return _enum_plain(getattr(variant, head))
    except StopIteration:
        raise PathError(path) from None
    raise PathError(path)
