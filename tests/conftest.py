"""Builders for SYNTHETIC test records. Nothing here describes a real product."""

from __future__ import annotations

from pathlib import Path

import pytest

from hwdb.catalog import build_catalog, parse_product
from hwdb.evidence import Archive
from hwdb.paths import topology_fingerprint
from hwdb.resolve import ResolvedVariant
from hwdb.schema import Variant

import os

FIXTURES = Path(__file__).parent / "fixtures"
REPO = Path(__file__).parents[1]
# Real document archive: $HWDB_ARCHIVE (VPS: /opt/hwdb/archive) or ./archive (dev copy).
ARCHIVE = Path(os.environ.get("HWDB_ARCHIVE", REPO / "archive"))


def live_evidence():
    """Real archive when present (dev machine / VPS), else the committed verification stamps
    (public CI checkout: vendor documents are never in git)."""
    from hwdb.evidence import StampArchive
    return Archive(ARCHIVE) if ARCHIVE.is_dir() else StampArchive(REPO / "data" / "evidence")


def live_catalog(root=None):
    from hwdb.catalog import load_dir
    return load_dir(Path(root) if root else REPO / "data" / "products", evidence=live_evidence())


def slot(label, gen=4, lanes=16, phys=16, up="direct_cpu", **kw):
    return {"label": label, "generation": gen, "electrical_lanes_max": lanes,
            "physical_width": phys, "upstream_type": up, **kw}


def hv(field, value):
    return {"field": field, "value": value, "status": "human_verified", "reviewed_by": "test"}


def auto_claims(variant: dict, skip: set[str] = frozenset()) -> list[dict]:
    """human_verified claims for every slot/topology value present (minus `skip`)."""
    out = []
    for s in variant.get("slots", []):
        for f in ("generation", "electrical_lanes_max", "upstream_type"):
            if s.get(f) is not None:
                out.append(hv(f"slots.{s['label']}.{f}", s[f]))
    parsed = Variant.model_validate({**variant, "claims": []})
    for t in variant.get("topologies", []):
        topo = next(x for x in parsed.topologies if x.name == t["name"])
        out.append(hv(f"topologies.{t['name']}", topology_fingerprint(parsed, topo)))
        for ts in t["slots"]:
            for f in ("lanes", "generation"):
                if ts.get(f) is not None:
                    out.append(hv(f"topologies.{t['name']}.slots.{ts['slot']}.{f}", ts[f]))
        for u in t.get("uplinks", []):
            out.append(hv(f"topologies.{t['name']}.uplinks.{u['id']}.link_type", u["link_type"]))
    return [c for c in out if c["field"] not in skip]


def product(slots, topologies, *, pid="test-board", skip=(), claims=None, sockets=1, **variant_kw):
    v = {"id": "rev-1", "cpu_socket_count": sockets, "slots": slots, "topologies": topologies, **variant_kw}
    v["claims"] = (claims if claims is not None else auto_claims(v, set(skip)))
    return {"id": pid, "synthetic": True, "manufacturer": "test-vendor", "canonical_model": pid.upper(),
            "category": "motherboard", "variants": [v]}


def resolve_one(raw: dict, archive_dir: Path | None = None) -> ResolvedVariant:
    cat = build_catalog([parse_product(raw)], Archive(archive_dir), allow_synthetic=True)
    assert not cat.errors, cat.errors
    return cat.variants[0]


@pytest.fixture
def archive_dir() -> Path:
    return FIXTURES / "archive"
