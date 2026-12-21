"""Versioned public catalog export (catalog.json) for the static web UI / third parties.

Contract
--------
* Refuses to export when the catalog has any error.
* ``products``: lossless records (round-trip: JSON -> Product -> same search results).
* ``derived``: per variant, what a browser needs to filter without re-implementing
  evidence resolution: effective slot links per topology, evidence levels, requirements,
  lost storage, CPU-family generation caps.
* ``presets``: results of the Python engine for standard queries. The web UI must
  reproduce them (parity test), so browser filtering cannot silently drift.
* Source links point at the vendor document with ``#page=N``.
"""

from __future__ import annotations

import subprocess
from datetime import UTC, datetime
from pathlib import Path

from .catalog import Catalog
from .evidence import QuoteResult
from .paths import topology_slot_source_path
from .resolve import ResolvedVariant
from .schema import Product
from .schema import UpstreamType
from .topology import Bucket, Evidence, Mode, Query, _chain, evidence_of, search

EXPORT_SCHEMA_VERSION = 1

PRESETS: dict[str, Query] = {
    "ai-2x-gen4-x16": Query(min_slots=2, min_lanes=16, min_gen=4),
    "ai-3x-gen4-x16": Query(min_slots=3, min_lanes=16, min_gen=4),
    "ai-4x-gen4-x16": Query(min_slots=4, min_lanes=16, min_gen=4),
    "2x-gen5-x16": Query(min_slots=2, min_lanes=16, min_gen=5),
    "2x-gen4-x16-bandwidth": Query(min_slots=2, min_lanes=16, min_gen=4, mode=Mode.bandwidth),
    "2x-gen4-x16-direct-cpu": Query(min_slots=2, min_lanes=16, min_gen=4, direct_cpu_only=True),
}


class ExportError(RuntimeError):
    pass


# Public claim fields. Internal drafting notes are never published; reviewer names are redacted.
PUBLIC_CLAIM_FIELDS = ("field", "value", "status", "method", "source", "page", "printed_page", "section", "quote")
MIN_PRODUCTS = 1


def _public_record(p: Product) -> dict:
    rec = p.model_dump(mode="json")
    for v in rec["variants"]:
        cleaned = []
        for c in v["claims"]:
            pc = {k: c[k] for k in PUBLIC_CLAIM_FIELDS
                  # a null value is a statement of its own: the editor decided "none" / "not stated"
                  if c.get(k) is not None or k == "value"}
            if c.get("reviewed_by"):
                pc["reviewed_by"] = "redacted"
            cleaned.append(pc)
        v["claims"] = cleaned
    return rec


def preflight(cat: Catalog, archive=None, *, allow_pending: bool = False) -> None:
    """Refuse to publish an empty, erroneous or unverifiable catalog.

    allow_pending (stamp mode, public CI): claims whose quote has no verification stamp yet are
    published as 'unverified' (pending) instead of blocking the export."""
    if cat.errors:
        raise ExportError(f"{len(cat.errors)} error(s), first: {cat.errors[0].message}")
    if len(cat.variants) < MIN_PRODUCTS:
        raise ExportError("catalog is empty")
    missing = sorted({(rv.product.id, rc.claim.source) for rv in cat.variants for rc in rv.claims
                      if rc.quote_check == QuoteResult.document_missing and rc.claim.status.value == "source_supported"})
    if missing and not allow_pending:
        raise ExportError(f"archive incomplete: quotes cannot be checked for {missing[:5]}"
                          f"{' ...' if len(missing) > 5 else ''} (run with --archive pointing at the full archive)")
    if archive is not None:  # every cited source must exist as the original document, not just extracted text
        used = {(rv.product.id, s.id, s.sha256) for rv in cat.variants for s in rv.product.sources
                if any(rc.claim.source == s.id and rc.claim.status.value == "source_supported" for rc in rv.claims)}
        no_orig = sorted((pid, sid) for pid, sid, sha in used if not archive.has_original(sha))
        if no_orig:
            raise ExportError(f"archive incomplete: original document missing or not matching its sha256 for {no_orig[:5]}")


def _git_commit(root: Path) -> str | None:
    try:
        out = subprocess.run(["git", "-C", str(root), "rev-parse", "--short", "HEAD"],
                             capture_output=True, text=True, timeout=5)
        return out.stdout.strip() or None
    except (OSError, subprocess.SubprocessError):
        return None


def _upstream(rv: ResolvedVariant, t, ts, s) -> dict:
    """Effective upstream of a topology slot (uplink chain or the slot's own type) + its evidence."""
    if ts.uplink:
        chain = _chain(t, ts.uplink)
        types = {u.link_type for u in chain}
        if UpstreamType.unknown in types:
            up = UpstreamType.unknown
        elif types == {UpstreamType.direct_cpu}:
            up = UpstreamType.direct_cpu
        else:
            up = UpstreamType.switch if UpstreamType.switch in types else UpstreamType.chipset
        ev = min((evidence_of(rv.status(f"topologies.{t.name}.uplinks.{u.id}.link_type")) for u in chain),
                 default=Evidence.unverified)
        return {"upstream_effective": up.value, "root_uplink": chain[-1].id if chain else None,
                "uplink_chain": [u.id for u in chain], "upstream_evidence": int(ev)}
    return {"upstream_effective": s.upstream_type.value, "root_uplink": None, "uplink_chain": [],
            "upstream_evidence": int(evidence_of(rv.status(f"slots.{s.label}.upstream_type")))}


def _derived(rv: ResolvedVariant) -> dict:
    from .topology import family_evidence
    v = rv.variant
    fam_ev = family_evidence(rv)
    topologies = []
    for t in v.topologies:
        slots = []
        for ts in t.slots:
            s = next(x for x in v.slots if x.label == ts.slot)
            slots.append({
                "label": ts.slot,
                "enabled": ts.enabled,
                "lanes": s.electrical_lanes_max if ts.inherits("lanes") else ts.lanes,
                "generation": s.generation if ts.inherits("generation") else ts.generation,
                "physical_width": s.physical_width,
                "connector_type": s.connector_type.value,
                "riser_required": s.riser_required,
                "cpu_index": s.cpu_index,
                "gpu_usable": s.gpu_usable,
                "upstream_type": s.upstream_type.value,
                "uplink": ts.uplink,
                "evidence": int(min(evidence_of(rv.status(topology_slot_source_path(t, ts, "lanes"))),
                                    evidence_of(rv.status(topology_slot_source_path(t, ts, "generation"))))),
                # query-independent inputs of the browser engine (site/engine.js), same rules as topology.py
                **_upstream(rv, t, ts, s),
                "cpu_index_evidence": int(evidence_of(rv.status(f"slots.{s.label}.cpu_index"))),
                "riser_part_no": s.riser_part_no,
                "power_w": s.power_w, "max_card_width": s.max_card_width, "card_length": s.card_length,
            })
        topologies.append({
            "name": t.name,
            "evidence": int(evidence_of(rv.status(f"topologies.{t.name}"))),
            "status": rv.status(f"topologies.{t.name}").value,
            "requirements": t.requirements.as_list(),
            "cpu_count": t.requirements.cpu_count,
            "tradeoffs": list(t.tradeoffs),
            "storage_off": [x.interface for x in t.storage if not x.enabled],
            "uplinks": [u.model_dump(mode="json") for u in t.uplinks],
            "slots": slots,
        })
    from .applicability import not_applicable
    from .coverage import group_states
    return {
        # field groups of the coverage report (src/hwdb/coverage.py): which are filled in this variant; groups the
        # product cannot have are left out, the fields and reasons are in not_applicable
        "coverage": {g: s for g, s in group_states(rv).items() if s is not None},
        "not_applicable": not_applicable(rv),
        "cpu_socket_count": v.cpu_socket_count,
        # evidence = min(support claim, PCIe generation claim): ceiling for results that need the family
        "cpu_families": [{**c.model_dump(mode="json"), "evidence": int(fam_ev[c.family])} for c in v.cpu_support],
        "topologies": topologies,
    }


def _source_links(p: Product) -> dict[str, str]:
    return {s.id: s.url for s in p.sources}


def export_catalog(cat: Catalog, *, repo_root: Path | None = None, archive=None,
                   allow_pending: bool = False, draft_ids: set[str] | frozenset = frozenset()) -> dict:
    preflight(cat, archive, allow_pending=allow_pending)
    pending = sum(1 for rv in cat.variants for rc in rv.claims
                  if rc.quote_check == QuoteResult.document_missing and rc.claim.status.value == "source_supported")
    now = datetime.now(UTC)
    commit = _git_commit(repo_root) if repo_root else None
    by_product: dict[str, list[ResolvedVariant]] = {}
    for rv in cat.variants:
        by_product.setdefault(rv.product.id, []).append(rv)

    products = []
    for p in cat.products:
        rvs = by_product.get(p.id, [])
        if not rvs:
            continue
        links = _source_links(p)
        evidence = {}
        for rv in rvs:
            evidence[rv.variant.id] = [
                {"field": rc.claim.field, "value": rc.claim.value, "status": rc.effective.value,
                 "source": rc.claim.source, "page": rc.claim.page, "quote": rc.claim.quote,
                 "link": (f"{links[rc.claim.source]}#page={rc.claim.page}"
                          if rc.claim.source in links and rc.claim.page else None)}
                for rc in rv.claims
            ]
        rec = _public_record(p)
        for c in rec.get("configurations") or []:  # same words as claims: source_supported / rejected / unverified
            qr = cat.config_checks.get((p.id, c["part_number"]))
            c["status"] = {QuoteResult.ok: "source_supported", QuoteResult.not_found: "rejected"}.get(qr, "unverified")
            if c.get("source") in links and c.get("page"):
                c["link"] = f"{links[c['source']]}#page={c['page']}"
        products.append({
            "draft": p.id in draft_ids,  # automatic draft from the collector, not reviewed
            "record": rec,
            "evidence": evidence,
            "derived": {rv.variant.id: _derived(rv) for rv in rvs},
        })

    presets = {}
    for name, q in PRESETS.items():
        res = search(cat.variants, q, include_conditional=True, include_unknown=False)
        presets[name] = {
            "query": {"min_slots": q.min_slots, "min_lanes": q.min_lanes, "min_gen": q.min_gen,
                      "mode": q.mode.value, "direct_cpu_only": q.direct_cpu_only},
            "results": [
                {"product": r.product_id, "variant": r.variant_id, "bucket": b.value,
                 "evidence": Evidence(r.evidence).name, "topology": r.best_topology,
                 **_best_detail(r)}
                for b in (Bucket.match, Bucket.conditional) for r in res[b]
            ],
        }

    return {
        "export_schema_version": EXPORT_SCHEMA_VERSION,
        "catalog_version": now.strftime("%Y.%m.%d.%H%M") + (f"-{commit}" if commit else ""),
        "generated_at": now.isoformat(timespec="seconds"),
        "git_commit": commit,
        "counts": {"products": len(products), "variants": len(cat.variants),
                   "drafts": sum(1 for x in products if x["draft"]), "claims_pending_verification": pending},
        "evidence_levels": {e.name: int(e) for e in Evidence},
        "products": products,
        "presets": presets,
        "coverage": _coverage(cat, repo_root, draft_ids),
    }


def _coverage(cat: Catalog, repo_root: Path | None, draft_ids: set[str] | frozenset = frozenset()) -> dict | None:
    """Per-vendor coverage vs. the per-vendor target, exactly as `hwdb coverage` prints it (drafts are not reviewed)."""
    from .coverage import GROUPS, load_target, report
    target = (repo_root or Path(".")) / "data" / "coverage.yaml"
    if not target.exists():
        return None
    rep = report(cat, load_target(target), draft_ids)
    return {**rep, "groups": list(GROUPS)}


def parity_grid(cat: Catalog) -> list[dict]:
    """Python engine results over a grid of queries (all buckets incl. unknown): the browser
    engine must reproduce them (site/parity-test.js). Not published, CI-only."""
    import itertools
    out = []
    for n, lanes, gen, mode, direct, ev in itertools.product((1, 2, 3, 4), (8, 16), (3, 4, 5), Mode,
                                                             (False, True), Evidence):
        q = Query(n, lanes, gen, mode, direct, ev)
        res = search(cat.variants, q, include_conditional=True, include_unknown=True)
        out.append({"query": {"min_slots": n, "min_lanes": lanes, "min_gen": gen, "mode": mode.value,
                              "direct_cpu_only": direct, "min_evidence": int(ev)},
                    "results": [{"product": r.product_id, "variant": r.variant_id, "bucket": b.value,
                                 "evidence": Evidence(r.evidence).name, "topology": r.best_topology,
                                 **_best_detail(r)}
                                for b in (Bucket.match, Bucket.conditional, Bucket.unknown) for r in res[b]]})
    return out


def _best_detail(r) -> dict:
    t = next(t for t in r.topologies if t.name == r.best_topology)
    return {"counted": t.counted, "requirements": t.requirements, "cpu_note": t.cpu_note}


def products_from_export(data: dict) -> list[Product]:
    return [Product.model_validate(p["record"]) for p in data["products"]]
