"""Golden tests on the REAL records, one block per manufacturer.

They pin the technically important facts (slot count per topology, sharing, CPU
caps, memory, storage) so that a later manual edit or an automatic extractor that
breaks them fails loudly. `test_every_manufacturer_has_golden_tests` enforces that
a new manufacturer in data/products cannot be added without its own tests here.
Evidence levels are not asserted (they depend on the local document archive).
"""

from __future__ import annotations

from pathlib import Path

import pytest

from conftest import ARCHIVE, live_catalog
from hwdb.catalog import load_dir
from hwdb.topology import Bucket, Query, evaluate_variant, pcie_gen_depends_on_cpu

ROOT = Path(__file__).parents[1]


@pytest.fixture(scope="module")
def cat():
    c = live_catalog(ROOT / "data" / "products")
    assert c.errors == [], c.errors
    return c


def rv(cat, product_id, variant_id):
    return next(r for r in cat.variants if r.product.id == product_id and r.variant.id == variant_id)


def best(cat, pid, vid, q=Query()):
    r = evaluate_variant(rv(cat, pid, vid), q)
    t = next((t for t in r.topologies if t.name == r.best_topology), None)
    return r, t


# ------------------------------------------------------------------ Supermicro
def test_supermicro_h12ssl_slots(cat):
    for vid in ("h12ssl-i", "h12ssl-c", "h12ssl-ct", "h12ssl-nt"):
        r, t = best(cat, "supermicro-h12ssl", vid)
        assert r.bucket == Bucket.match and t.name == "all-slots"
        assert t.counted == ["SLOT1", "SLOT3", "SLOT5", "SLOT6", "SLOT7"]  # SLOT2/SLOT4 are x8
        assert best(cat, "supermicro-h12ssl", vid, Query(min_slots=6))[0].bucket == Bucket.no
        assert len(best(cat, "supermicro-h12ssl", vid, Query(min_slots=7, min_lanes=8))[1].counted) == 7


def test_supermicro_h12ssl_platform_memory_storage(cat):
    v = rv(cat, "supermicro-h12ssl", "h12ssl-i").variant
    assert (v.socket, v.cpu_socket_count, v.chipset) == ("SP3", 1, "System on Chip")
    assert {c.family for c in v.cpu_support} == {"EPYC 7002", "EPYC 7003"}
    assert (v.memory.channels_per_cpu, v.memory.dimm_slots, v.memory.max_capacity_gib) == (8, 8, 2048)
    assert {c.label: c.max_capacity_gib for c in v.memory.configs}["rdimm-2r"] == 512
    st = {s.label: s for s in v.storage}
    assert (st["M.2-M1"].pcie_generation, st["M.2-M1"].pcie_lanes) == (4, 4)
    assert "JNVMe0/SATA0~7" in st and "L-SAS0~L-SAS7" not in st
    c_labels = {s.label for s in rv(cat, "supermicro-h12ssl", "h12ssl-c").variant.storage}
    assert "L-SAS0~L-SAS7" in c_labels and "JNVMe0/SATA0~7" not in c_labels
    assert "JNVMe1/SATA8~15" in {s.label for s in rv(cat, "supermicro-h12ssl", "h12ssl-nt").variant.storage}


# ------------------------------------------------------------------ ASRock Rack
def test_asrockrack_romed8_jumper_sharing(cat):
    r, t = best(cat, "asrockrack-romed8-2t", "romed8-2t", Query(min_slots=7))
    assert (r.bucket, t.name) == (Bucket.conditional, "pcie2-x16")  # Gen4 needs EPYC 7002/7003
    assert t.requirements == ["CPU: EPYC 7002, EPYC 7003"]
    assert t.storage_off == ["M2_1", "SATA_4_7", "OCU1", "OCU2"]
    topos = {x.name: x for x in r.topologies}
    assert topos["pcie2-x8"].storage_off == ["OCU1", "OCU2"]
    assert topos["pcie2-off-ocu"].storage_off == ["M2_1", "SATA_4_7"]
    assert topos["pcie2-off-all"].storage_off == []
    assert "PCIE2" not in topos["pcie2-off-all"].counted


def test_asrockrack_romed8_cpu_dependency(cat):
    x = rv(cat, "asrockrack-romed8-2t", "romed8-2t")
    assert pcie_gen_depends_on_cpu(x)
    _, t = best(cat, "asrockrack-romed8-2t", "romed8-2t")
    assert "EPYC 7001 (Gen3)" in t.cpu_note
    assert x.variant.chipset == "System on chip"


def test_asrockrack_epycd8_gen3_control(cat):
    for vid in ("epycd8-2t", "epycd8", "epycd8-2t-r32", "epycd8-r32"):
        assert best(cat, "asrockrack-epycd8", vid)[0].bucket == Bucket.no
        r, t = best(cat, "asrockrack-epycd8", vid, Query(min_gen=3))
        assert r.bucket == Bucket.match and t.counted == ["PCIE1", "PCIE3", "PCIE5", "PCIE7"]
    cfg = {c.label: c.max_mts for c in rv(cat, "asrockrack-epycd8", "epycd8-r32").variant.memory.configs}
    assert cfg == {"naples": 2666, "rome": 3200}
    assert {c.label for c in rv(cat, "asrockrack-epycd8", "epycd8").variant.memory.configs} == {"naples"}


# ------------------------------------------------------------------ Gigabyte
def test_gigabyte_mz32_ar0_rev1x(cat):
    r, t = best(cat, "gigabyte-mz32-ar0", "rev-1x")
    assert (r.bucket, t.name) == (Bucket.conditional, "default")  # Gen4 only with EPYC 7002
    assert t.requirements == ["CPU: EPYC 7002"]
    assert t.counted == ["Slot_3", "Slot_4", "Slot_6"]  # Slot_5 is x8 electrical, Slot_1 Gen3
    r4, t4 = best(cat, "gigabyte-mz32-ar0", "rev-1x", Query(min_slots=4))
    assert (r4.bucket, t4.name) == (Bucket.conditional, "slot7-cabled")
    assert any("25CFM-450820-A4R" in x for x in t4.requirements)
    assert t4.storage_off == ["SlimSAS-NVMe"]
    assert best(cat, "gigabyte-mz32-ar0", "rev-1x", Query(min_slots=5))[0].bucket == Bucket.no
    v = rv(cat, "gigabyte-mz32-ar0", "rev-1x").variant
    assert (v.memory.channels_per_cpu, v.memory.dimm_slots) == (8, 16)
    assert "EPYC 7001 (Gen3)" in t.cpu_note


# ------------------------------------------------------------------ coverage guard
GOLDEN_MANUFACTURERS = {"supermicro", "asrock-rack", "gigabyte"}


def test_every_manufacturer_has_golden_tests(cat):
    # records approved in the admin editor (data/products/approved) are checked cell by cell by a human there; the
    # golden tests are for the hand-written ones
    approved = {f.stem for f in (ROOT / "data" / "products" / "approved").rglob("*.yaml")}
    present = {p.manufacturer for p in cat.products if p.id not in approved}
    missing = present - GOLDEN_MANUFACTURERS
    assert not missing, f"add golden tests in tests/test_vendors.py for: {sorted(missing)}"
