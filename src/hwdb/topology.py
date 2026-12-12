"""PCIe topology search engine.

The engine counts qualifying slots **inside one documented topology** (a
configuration in which those links work at the same time). It never adds up
maxima from different topologies.

Two independent axes per result:

1. **Bucket** – what the technical values say:
   * ``match``       – enough qualifying slots, no requirements.
   * ``conditional`` – enough slots only with listed requirements
                       (2nd CPU, riser, cable, jumper/BIOS, adapter).
   * ``unknown``     – could match, but some needed values are missing (NULL).
   * ``no``          – cannot match on the recorded values.
2. **Evidence** – how well the counted values are backed:
   ``human_verified`` > ``source_supported`` (quote checked by code) > ``unverified``
   (draft, conflicting or no claim). Results are shown regardless of evidence;
   ``Query.min_evidence`` filters when only checked data is wanted.
"""

from __future__ import annotations

import math

from dataclasses import dataclass, field
from enum import IntEnum, StrEnum

from .paths import topology_slot_source_path
from .resolve import ResolvedVariant
from .schema import ClaimStatus, ConnectorType, Topology, UpstreamType, Uplink

# GT/s per lane and line-code efficiency; GB/s per lane per direction.
_RATE = {1: (2.5, 8 / 10), 2: (5.0, 8 / 10), 3: (8.0, 128 / 130), 4: (16.0, 128 / 130),
         5: (32.0, 128 / 130), 6: (64.0, 242 / 256)}


def lane_bandwidth_gbs(gen: int) -> float:
    gts, eff = _RATE[gen]
    return gts * eff / 8


def link_bandwidth_gbs(gen: int, lanes: int) -> float:
    return lane_bandwidth_gbs(gen) * lanes


class Mode(StrEnum):
    strict = "strict"
    bandwidth = "bandwidth"


class Bucket(StrEnum):
    match = "match"
    conditional = "conditional"
    unknown = "unknown"
    no = "no"


class Evidence(IntEnum):
    unverified = 0
    source_supported = 1
    human_verified = 2


_RANK = {Bucket.match: 3, Bucket.conditional: 2, Bucket.unknown: 1, Bucket.no: 0}


def evidence_of(status: ClaimStatus) -> Evidence:
    if status == ClaimStatus.human_verified:
        return Evidence.human_verified
    if status == ClaimStatus.source_supported:
        return Evidence.source_supported
    return Evidence.unverified


@dataclass(frozen=True)
class Query:
    min_slots: int = 2
    min_lanes: int = 16
    min_gen: int = 4
    mode: Mode = Mode.strict
    direct_cpu_only: bool = False
    min_evidence: Evidence = Evidence.unverified

    @property
    def min_bandwidth_gbs(self) -> float:
        return link_bandwidth_gbs(self.min_gen, self.min_lanes)


@dataclass
class SlotEval:
    label: str
    lanes: int | None
    generation: int | None
    upstream: str
    root_uplink: str | None
    meets: bool | None  # None = unknown
    evidence: Evidence
    requirements: list[str]
    reasons: list[str]
    chain: list[str] = field(default_factory=list)  # uplink ids from the slot up to the root

    @property
    def bandwidth_gbs(self) -> float | None:
        if self.lanes and self.generation:
            return round(link_bandwidth_gbs(self.generation, self.lanes), 2)
        return None


@dataclass
class SharedUplink:
    uplink: str
    link_type: str
    generation: int | None
    lanes: int | None
    slots: list[str]


@dataclass
class TopologyEval:
    name: str
    bucket: Bucket
    evidence: Evidence
    counted: list[str]
    requirements: list[str]
    tradeoffs: list[str]
    shared_uplinks: list[SharedUplink]
    slots: list[SlotEval]
    cpu_note: str | None = None
    storage_off: list[str] = field(default_factory=list)  # interfaces disabled in this topology


@dataclass
class VariantResult:
    product_id: str
    variant_id: str
    bucket: Bucket
    evidence: Evidence
    best_topology: str | None
    topologies: list[TopologyEval] = field(default_factory=list)


def _chain(topo: Topology, uplink_id: str) -> list[Uplink]:
    ups = {u.id: u for u in topo.uplinks}
    chain, cur = [], ups.get(uplink_id)
    while cur is not None and len(chain) <= len(ups):
        chain.append(cur)
        cur = ups.get(cur.parent) if cur.parent else None
    return chain


def _meets(q: Query, gen: int | None, lanes: int | None) -> bool | None:
    if q.mode == Mode.strict:
        checks = [None if lanes is None else lanes >= q.min_lanes, None if gen is None else gen >= q.min_gen]
        if False in checks:
            return False
        return None if None in checks else True
    if gen is None or lanes is None:
        return None
    return link_bandwidth_gbs(gen, lanes) + 1e-9 >= q.min_bandwidth_gbs


def _eval_slot(rv: ResolvedVariant, topo: Topology, ts, q: Query, gen_cap: int | None = None) -> SlotEval:
    v = rv.variant
    slot = next(s for s in v.slots if s.label == ts.slot)
    reasons: list[str] = []
    reqs: list[str] = []

    lanes = slot.electrical_lanes_max if ts.inherits("lanes") else ts.lanes
    gen = slot.generation if ts.inherits("generation") else ts.generation
    if gen_cap == UNKNOWN_CAP:
        pass  # handled after _meets: an unknown CPU can only lower the link, never raise it
    elif gen is not None and gen_cap is not None and gen_cap < gen:
        reasons.append(f"Gen{gen} slot runs at Gen{gen_cap} with this CPU family")
        gen = gen_cap
    ev = min(evidence_of(rv.status(topology_slot_source_path(topo, ts, "lanes"))),
             evidence_of(rv.status(topology_slot_source_path(topo, ts, "generation"))))
    if lanes is None:
        reasons.append("electrical lanes unknown")
    if gen is None:
        reasons.append("generation unknown")
    meets = _meets(q, gen, lanes)
    if gen_cap == UNKNOWN_CAP and meets is True:
        meets = None
        reasons.append("CPU family PCIe generation unknown")

    # Upstream: explicit uplink chain in this topology, else the slot's own upstream_type.
    if ts.uplink:
        chain = _chain(topo, ts.uplink)
        types = {u.link_type for u in chain}
        if UpstreamType.unknown in types:
            upstream = UpstreamType.unknown
        elif types == {UpstreamType.direct_cpu}:
            upstream = UpstreamType.direct_cpu
        else:
            upstream = UpstreamType.switch if UpstreamType.switch in types else UpstreamType.chipset
        root = chain[-1].id if chain else None
        chain_ids = [u.id for u in chain]
        up_ev = min((evidence_of(rv.status(f"topologies.{topo.name}.uplinks.{u.id}.link_type")) for u in chain),
                    default=Evidence.unverified)
    else:
        upstream, root, chain_ids = slot.upstream_type, None, []
        up_ev = evidence_of(rv.status(f"slots.{slot.label}.upstream_type"))
    if q.direct_cpu_only:
        ev = min(ev, up_ev)
        if upstream in (UpstreamType.switch, UpstreamType.chipset):
            meets = False
            reasons.append(f"upstream is {upstream.value}")
        elif upstream == UpstreamType.unknown:
            meets = False if meets is False else None
            reasons.append("upstream unknown")

    # CPU attachment: a slot wired to CPU n needs n+1 CPUs installed.
    sockets = v.cpu_socket_count
    if slot.cpu_index is not None:
        if slot.cpu_index >= 1 and (topo.requirements.cpu_count or 1) < slot.cpu_index + 1:
            reqs.append(f"{slot.cpu_index + 1} CPU")
        if sockets != 1:
            ev = min(ev, evidence_of(rv.status(f"slots.{slot.label}.cpu_index")))
    elif sockets != 1:
        meets = False if meets is False else None
        reasons.append("CPU attachment unknown on a multi-socket (or unknown-socket) board")

    if slot.gpu_usable is False:
        meets = False
        reasons.append("documented as not GPU-usable")
    if slot.connector_type != ConnectorType.cem:
        reqs.append(f"{slot.label}: {slot.connector_type.value} adapter/riser")
    elif slot.riser_required:
        reqs.append(f"{slot.label}: riser {slot.riser_part_no or '(part no. unknown)'}")

    return SlotEval(ts.slot, lanes, gen, upstream.value, root, meets, ev, reqs, reasons, chain_ids)


def _uplink_capacity(topo: Topology, q: Query, uid: str) -> int | None:
    """how many slots behind this root uplink can get the asked bandwidth at once (None: uplink width unknown)"""
    u = next((x for x in topo.uplinks if x.id == uid), None)
    if u is None or not u.generation or not u.lanes:
        return None
    return math.floor((link_bandwidth_gbs(u.generation, u.lanes) + 1e-9) / q.min_bandwidth_gbs)  # = engine.js


def _fit_uplinks(topo: Topology, q: Query, evs: list[SlotEval], *, known_only: bool) -> list[SlotEval]:
    """Bandwidth mode: keep (in order) only slots for which EVERY uplink on the way to the CPU still has room
    for the asked bandwidth (an uplink carries floor(its bandwidth / asked) slots at once).
    Unknown uplink width: no slot behind it is definite (known_only=False), any number stays possible (known_only=True)."""
    used: dict[str, int] = {}
    out = []
    for e in evs:
        full = None
        for uid in e.chain:
            cap = _uplink_capacity(topo, q, uid)
            if cap is None and known_only:
                continue
            unknown = cap is None
            cap = 0 if unknown else cap  # unknown width: no slot behind it is a definite match
            if used.get(uid, 0) >= cap:
                full = (uid, cap, unknown)
                break
        if full:
            note = (f"uplink {full[0]}: width / generation unknown, bandwidth not guaranteed" if full[2]
                    else f"shares uplink {full[0]}: bandwidth for {full[1]} slot(s) at once")
            if note not in e.reasons:
                e.reasons.append(note)
            continue
        for uid in e.chain:
            used[uid] = used.get(uid, 0) + 1
        out.append(e)
    return out


def evaluate_topology(rv: ResolvedVariant, topo: Topology, q: Query, gen_cap: int | None = None,
                      ev_cap: "Evidence | None" = None) -> TopologyEval:
    """ev_cap: evidence ceiling from the CPU family the result depends on (its support + PCIe generation)."""
    topo_ev = evidence_of(rv.status(f"topologies.{topo.name}"))
    evals = [_eval_slot(rv, topo, ts, q, gen_cap) for ts in topo.slots if ts.enabled]
    # only slots backed well enough for the query count as definite: a weaker unconditional slot
    # must not hide a better-backed (e.g. riser-dependent) alternative under an evidence filter
    definite = sorted((e for e in evals if e.meets is True and e.evidence >= q.min_evidence), key=lambda e: -e.evidence)
    plain = [e for e in definite if not e.requirements]
    possible = [e for e in evals if e.meets is not False]
    if q.mode == Mode.bandwidth:  # slots behind one uplink share its bandwidth (same rule in site/engine.js)
        extra_all = [e for e in definite if e.requirements]
        plain = _fit_uplinks(topo, q, plain, known_only=False)
        definite = sorted(_fit_uplinks(topo, q, plain + extra_all, known_only=False), key=lambda e: -e.evidence)
        possible = _fit_uplinks(topo, q, possible, known_only=True)
    topo_reqs = topo.requirements.as_list()

    counted: list[SlotEval] = []
    reqs: list[str] = []
    if len(plain) >= q.min_slots and not topo_reqs:
        bucket, counted = Bucket.match, plain
        basis = plain[: q.min_slots]
    elif len(definite) >= q.min_slots:
        bucket = Bucket.conditional
        extra = [e for e in definite if e.requirements]
        counted = plain + extra[: max(0, q.min_slots - len(plain))]
        basis = counted[: q.min_slots]
        reqs = topo_reqs + list(dict.fromkeys(r for e in counted for r in e.requirements))
    elif len(possible) >= q.min_slots:
        bucket, counted = Bucket.unknown, possible
        basis = counted
        reqs = topo_reqs + list(dict.fromkeys(r for e in possible for r in e.requirements))
    else:
        bucket, basis = Bucket.no, []

    evidence = min([topo_ev] + [e.evidence for e in basis] + ([ev_cap] if ev_cap is not None else []))

    groups: dict[str, list[str]] = {}
    for e in counted:
        if e.root_uplink:
            groups.setdefault(e.root_uplink, []).append(e.label)
    ups = {u.id: u for u in topo.uplinks}
    shared = [SharedUplink(uid, ups[uid].link_type.value, ups[uid].generation, ups[uid].lanes, labels)
              for uid, labels in groups.items() if len(labels) > 1]

    storage_off = [x.interface for x in topo.storage if not x.enabled]
    return TopologyEval(topo.name, bucket, evidence, [e.label for e in counted], reqs,
                        list(topo.tradeoffs), shared, evals, None, storage_off)


def pcie_gen_depends_on_cpu(rv: ResolvedVariant) -> bool:
    gens = {c.pcie_gen for c in rv.variant.cpu_support if c.pcie_gen is not None}
    return len(gens) > 1


def _best(evals: list[TopologyEval], q: Query) -> TopologyEval | None:
    eligible = [e for e in evals if e.evidence >= q.min_evidence]
    return max(eligible, key=lambda e: (_RANK[e.bucket], e.evidence, len(e.counted)), default=None)


UNKNOWN_CAP = -1  # a supported CPU family whose PCIe generation is not known


def family_evidence(rv: ResolvedVariant) -> dict[str, Evidence]:
    return {c.family: min(evidence_of(rv.status(f"cpu_support.{c.family}")),
                          evidence_of(rv.status(f"cpu_support.{c.family}.pcie_gen")))
            for c in rv.variant.cpu_support}


def evaluate_variant(rv: ResolvedVariant, q: Query) -> VariantResult:
    """Evaluate every topology once per supported CPU-family PCIe generation.

    Real link generation = min(slot generation, CPU family generation). A family with
    unknown generation is its own option whose link generation is unknown (bucket at
    best ``unknown``). If the best result holds only for some families, exactly those
    become a requirement ("CPU: ...") and the result is conditional; families that
    fall short or are unknown are named in the note. No supported families recorded:
    the board's own slot values are used.
    """
    fams = rv.variant.cpu_support
    cap_of = {c.family: (c.pcie_gen if c.pcie_gen is not None else UNKNOWN_CAP) for c in fams}
    caps = sorted(set(cap_of.values())) or [None]
    # a result that holds with a CPU family is only as well backed as "supports family" + "family's PCIe gen"
    fam_ev = family_evidence(rv)
    ev_cap = {cap: max(fam_ev[c.family] for c in fams if cap_of[c.family] == cap) for cap in caps if cap is not None}
    per_cap = {cap: [evaluate_topology(rv, t, q, cap, ev_cap.get(cap)) for t in rv.variant.topologies] for cap in caps}
    ranked = [(cap, b) for cap in caps if (b := _best(per_cap[cap], q)) is not None]
    if not ranked:
        return VariantResult(rv.product.id, rv.variant.id, Bucket.no, Evidence.unverified, None, per_cap[caps[-1]])
    cap, best = max(ranked, key=lambda cb: (_RANK[cb[1].bucket], cb[1].evidence, len(cb[1].counted)))
    if best.bucket == Bucket.no:
        return VariantResult(rv.product.id, rv.variant.id, Bucket.no, Evidence.unverified, None, per_cap[cap])

    ok_caps = {c for c, b in ranked if _RANK[b.bucket] >= _RANK[best.bucket]}
    # families below the evidence filter never appear as a condition, even with the same PCIe generation
    ok = [c for c in fams if cap_of[c.family] in ok_caps and (c.pcie_gen is None or fam_ev[c.family] >= q.min_evidence)]
    notes: list[str] = []
    weak = [c.family for c in fams if cap_of[c.family] in ok_caps and c not in ok]
    if fams and len(ok) != len(fams):
        if best.bucket in (Bucket.match, Bucket.conditional):
            best.requirements = [f"CPU: {', '.join(c.family for c in ok)}"] + best.requirements
            if best.bucket == Bucket.match:
                best.bucket = Bucket.conditional
        else:  # unknown bucket: say which families could still make it
            notes.append(f"possible only with {', '.join(c.family for c in ok)}")
        low = [f"{c.family} (Gen{c.pcie_gen})" for c in fams
               if cap_of[c.family] not in ok_caps and c.pcie_gen is not None]
        if low:
            notes.append(f"not with {', '.join(low)}")
        if weak:
            notes.append(f"below the evidence filter: {', '.join(weak)}")

    def bios(c) -> list[str]:
        out = []
        if c.latest_bios_supported is False or c.max_bios:
            out.append(f"{c.family}: BIOS {c.max_bios or 'older than latest'}")
        if c.min_bios:
            out.append(f"{c.family}: BIOS >= {c.min_bios}")
        return out
    bios_by_fam = {c.family: bios(c) for c in ok}
    if ok and all(bios_by_fam.values()) and best.bucket in (Bucket.match, Bucket.conditional):
        best.requirements += [x for v in bios_by_fam.values() for x in v]
        best.bucket = Bucket.conditional
    elif any(bios_by_fam.values()):
        notes.append("; ".join(x for v in bios_by_fam.values() for x in v))
    unknown = [c.family for c in fams if c.pcie_gen is None]
    if unknown:
        notes.append(f"PCIe generation unknown for {', '.join(unknown)}")
    best.cpu_note = "; ".join(notes) or None
    return VariantResult(rv.product.id, rv.variant.id, best.bucket, best.evidence, best.name, per_cap[cap])


def search(variants: list[ResolvedVariant], q: Query, *, include_conditional: bool = True,
           include_unknown: bool = False) -> dict[Bucket, list[VariantResult]]:
    """Single entry point used by list, facets and export alike."""
    allowed = {Bucket.match}
    if include_conditional:
        allowed.add(Bucket.conditional)
    if include_unknown:
        allowed.add(Bucket.unknown)
    out: dict[Bucket, list[VariantResult]] = {b: [] for b in (Bucket.match, Bucket.conditional, Bucket.unknown)}
    for rv in variants:
        r = evaluate_variant(rv, q)
        if r.bucket in allowed:
            out[r.bucket].append(r)
    for rows in out.values():
        rows.sort(key=lambda r: (-r.evidence, r.product_id, r.variant_id))
    return out
