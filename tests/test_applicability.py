"""Three states per field: filled / not applicable (proven) / missing (owner decision 2026-12-19)."""

from __future__ import annotations

import pytest
from conftest import hv, product, slot
from hwdb.applicability import cpu_package, not_applicable
from hwdb.catalog import build_catalog
from hwdb.coverage import group_states, report
from hwdb.evidence import Archive
from hwdb.schema import Product

YES, NO, BGA = (True, True), (False, False), (True, False)


@pytest.mark.parametrize("name,want", [
    ("Core i5-8265U", YES), ("Core i3-1315UE", YES), ("Core i5-1145G7E", YES), ("Core i3-1115GRE", YES),
    ("Core i7-1260P", YES), ("Core i7-13620H", YES), ("Core i7-12800HE", YES), ("Core Ultra 5-135U", YES),
    ("Core Ultra 5 226V", YES), ("Core 7 240H", YES), ("Core 3 100U", YES), ("N150", YES), ("TWL-N250", YES),
    ("Core i3-N305", YES), ("Celeron J1900", YES), ("Celeron 3965U", YES), ("Celeron 6305E", YES), ("Pentium N4200", YES),
    ("Atom x7433RE", YES), ("Intel Atom x6214RE", YES), ("Atom x5-E3940", YES), ("Ryzen V1605B Embedded", YES),
    ("Ryzen R2314 Embedded", YES), ("Ryzen 5 7535U", YES), ("Ryzen 7 260", YES), ("Ryzen AI 7 350", YES),
    # soldered, with a separate chipset
    ("Core Ultra 9 275HX", BGA), ("Core i9-13900HX", BGA), ("Core i7-9750H", BGA), ("Core i7-6700HQ", BGA),
    # desktop parts and look-alikes of the mobile suffixes
    ("Core i5-14400F", NO), ("Core i3-6100T", NO), ("Core i5-12400E", NO), ("Core Ultra 5 225", NO), ("Core Ultra 7 265K", NO),
    ("Core Ultra 7 165UL", NO), ("Core Ultra 7 165HL", NO), ("Core i7-13700HL", NO), ("Core i7-1365UL", NO), ("Core 7 251E", NO),
    ("Pentium G4400", NO), ("Celeron G1820", NO), ("AMD Ryzen 3 8300G", NO), ("AMD Athlon Silver 3050GE", NO),
    ("Ryzen 7 7800X 3D", NO), ("Ryzen AI 7 450G", NO), ("Ryzen 3 PRO 1200", NO), ("Processor 300", NO), ("Atom D525", NO),
    ("Xeon E-2300", NO), ("Core 7 350", NO), ("Core i5-3320M", NO), ("Core i7-4810MQ", NO)])
def test_cpu_package(name, want):
    assert cpu_package(name) == want


def _rv(category="edge_pc", claims=(), **v):
    rec = product([], [], pid="test-x")
    rec["category"] = category
    rec["variants"][0] = {"id": "x", "claims": list(claims), **v}
    cat = build_catalog([Product.model_validate(rec)], Archive(None), allow_synthetic=True)
    assert not cat.errors, cat.errors
    return cat, cat.variants[0]


CPU = dict(cpu_options=[{"label": "N150", "name": "N150"}])


def test_soldered_cpu_needs_no_socket_and_no_chipset():
    cat, rv = _rv(claims=[hv("cpu_options.N150", True)], **CPU)
    assert not_applicable(rv) == {"socket": "soldered_cpu", "chipset": "soc"}
    s = group_states(rv)
    assert s["cpu"] is True and s["chipset"] is None
    assert s["pcie"] is False and s["power"] is False and s["memory"] is False  # nothing proves these absent
    row = report(cat, {"vendors": ["test-vendor"], "min_detailed": 1})["vendors"][0]
    assert row["chipset_of"] == 0 and row["pcie_of"] == 1 and row["detailed"] == 0


def test_one_socketed_option_or_an_unproven_list_decides_nothing():
    two = [{"label": "N150", "name": "N150"}, {"label": "I5", "name": "Core i5-14400"}]
    assert not_applicable(_rv(claims=[hv("cpu_options.N150", True), hv("cpu_options.I5", True)], cpu_options=two)[1]) == {}
    assert not_applicable(_rv(**CPU)[1]) == {}  # no claim behind the CPU list
    xeon = dict(CPU, cpu_support=[{"family": "Xeon Scalable Gen4"}])
    assert not_applicable(_rv(claims=[hv("cpu_options.N150", True)], **xeon)[1]) == {}


def test_epyc_on_am5_has_a_chipset():
    assert "chipset" in not_applicable(_rv(cpu_support=[{"family": "EPYC 9004"}])[1])
    assert "chipset" not in not_applicable(_rv(cpu_support=[{"family": "EPYC 4004"}])[1])


def test_lpddr_has_no_dimm_slots():
    assert not_applicable(_rv(memory={"type": "LPDDR5"}, claims=[hv("memory.type", "LPDDR5")])[1]) == {
        "memory.dimm_slots": "soldered_memory"}
    m = {"type": "LPDDR5X", "supported_module_types": ["LPCAMM2"]}
    assert not_applicable(_rv(memory=m, claims=[hv("memory.type", "LPDDR5X")])[1]) == {}


def test_state_none_needs_a_proof():
    none = {"slots": "none", "power.max_psu_w": "none"}
    assert not_applicable(_rv(field_states=none)[1]) == {}
    _, rv = _rv(field_states=none, claims=[hv("slots", None), hv("power.max_psu_w", None)])
    assert not_applicable(rv) == {"slots": "no_card_slot", "power.max_psu_w": "dc_input"}
    assert group_states(rv)["pcie"] is None and group_states(rv)["power"] is None
    _, rv = _rv(field_states={"slots": "not_stated"})
    assert group_states(rv)["pcie"] is False  # "not stated" stays missing


def test_null_claim_without_the_state_is_still_an_error():
    rec = product([slot("SLOT1", 4, 16)], [], pid="test-x")
    rec["variants"][0]["claims"] = [hv("slots", None)]
    assert build_catalog([Product.model_validate(rec)], Archive(None), allow_synthetic=True).errors
