"""PCIe topology acceptance matrix (plan §7 and §12). All boards are synthetic."""

from __future__ import annotations

import pytest

from conftest import hv, product, resolve_one, slot
from hwdb.topology import Bucket, Evidence, Mode, Query, evaluate_variant, link_bandwidth_gbs

STRICT_2x16 = Query(min_slots=2, min_lanes=16, min_gen=4)


def bucket(raw, q=STRICT_2x16):
    return evaluate_variant(resolve_one(raw), q).bucket


def test_bandwidth_constants():
    assert link_bandwidth_gbs(4, 16) == pytest.approx(31.51, abs=0.01)
    assert link_bandwidth_gbs(5, 8) == pytest.approx(link_bandwidth_gbs(4, 16))
    assert link_bandwidth_gbs(3, 16) == pytest.approx(15.75, abs=0.01)


def test_two_verified_gen4_x16_matches():
    raw = product([slot("S1"), slot("S2")],
                  [{"name": "default", "slots": [{"slot": "S1"}, {"slot": "S2"}]}])
    r = evaluate_variant(resolve_one(raw), STRICT_2x16)
    assert r.bucket == Bucket.match
    assert r.best_topology == "default"


def test_physical_x16_electrical_x8_excluded():
    raw = product([slot("S1"), slot("S2", lanes=8)],
                  [{"name": "default", "slots": [{"slot": "S1"}, {"slot": "S2"}]}])
    assert bucket(raw) == Bucket.no


def test_two_gen5_x8_strict_no_bandwidth_yes():
    raw = product([slot("S1", gen=5, lanes=8), slot("S2", gen=5, lanes=8)],
                  [{"name": "default", "slots": [{"slot": "S1"}, {"slot": "S2"}]}])
    assert bucket(raw) == Bucket.no
    assert bucket(raw, Query(2, 16, 4, Mode.bandwidth)) == Bucket.match


def test_x16_in_separate_topologies_not_simultaneous():
    """The plan's TEST-BOARD-01: x16+x8 / x8+x16 must not become 2 x16."""
    raw = product([slot("S1"), slot("S2")], [
        {"name": "default", "slots": [{"slot": "S1", "lanes": 16}, {"slot": "S2", "lanes": 8}]},
        {"name": "alternate", "slots": [{"slot": "S1", "lanes": 8}, {"slot": "S2", "lanes": 16}]},
    ])
    assert bucket(raw) == Bucket.no


def test_x16_x16_topology_matches_among_alternatives():
    raw = product([slot("S1"), slot("S2"), slot("S3")], [
        {"name": "all", "slots": [{"slot": "S1", "lanes": 8}, {"slot": "S2", "lanes": 8}, {"slot": "S3", "lanes": 16}]},
        {"name": "two", "slots": [{"slot": "S1"}, {"slot": "S2", "enabled": False}, {"slot": "S3"}]},
    ])
    r = evaluate_variant(resolve_one(raw), STRICT_2x16)
    assert (r.bucket, r.best_topology) == (Bucket.match, "two")


def test_gen3_plus_gen4_fails():
    raw = product([slot("S1", gen=3), slot("S2")],
                  [{"name": "default", "slots": [{"slot": "S1"}, {"slot": "S2"}]}])
    assert bucket(raw) == Bucket.no


def test_slot_needs_second_cpu_is_conditional():
    raw = product([slot("S1", cpu_index=0), slot("S2", cpu_index=1)], [
        {"name": "1cpu", "slots": [{"slot": "S1"}]},
        {"name": "2cpu", "requirements": {"cpu_count": 2}, "slots": [{"slot": "S1"}, {"slot": "S2"}]},
    ], sockets=2)
    r = evaluate_variant(resolve_one(raw), STRICT_2x16)
    assert r.bucket == Bucket.conditional
    t = next(t for t in r.topologies if t.name == "2cpu")
    assert t.requirements == ["2 CPU"]


def test_optional_riser_unknown_wiring_is_unknown():
    raw = product([slot("S1"), slot("R1", lanes=None, connector_type="riser", riser_required=True)],
                  [{"name": "with-riser", "requirements": {"risers": ["optional riser"]},
                    "slots": [{"slot": "S1"}, {"slot": "R1"}]}])
    r = evaluate_variant(resolve_one(raw), STRICT_2x16)
    assert r.bucket == Bucket.unknown
    s = next(s for t in r.topologies for s in t.slots if s.label == "R1")
    assert "electrical lanes unknown" in s.reasons


def test_switch_ports_share_uplink_and_direct_only_excludes():
    raw = product([slot("S1", up="switch"), slot("S2", up="switch")], [{
        "name": "default",
        "uplinks": [{"id": "cpu", "link_type": "direct_cpu", "generation": 4, "lanes": 16},
                    {"id": "plx", "link_type": "switch", "generation": 4, "lanes": 16, "parent": "cpu"}],
        "slots": [{"slot": "S1", "uplink": "plx"}, {"slot": "S2", "uplink": "plx"}],
    }])
    rv = resolve_one(raw)
    r = evaluate_variant(rv, STRICT_2x16)
    assert r.bucket == Bucket.match  # slot links are x16 each…
    shared = r.topologies[0].shared_uplinks
    assert len(shared) == 1 and shared[0].slots == ["S1", "S2"] and shared[0].lanes == 16  # …but share x16
    assert all(s.upstream == "switch" for s in r.topologies[0].slots)
    assert evaluate_variant(rv, Query(2, 16, 4, direct_cpu_only=True)).bucket == Bucket.no


def test_m2_population_disables_slot():
    raw = product([slot("S1"), slot("S2")], [
        {"name": "m2-used", "tradeoffs": ["M.2_1 populated"],
         "slots": [{"slot": "S1"}, {"slot": "S2", "enabled": False}]},
    ])
    r = evaluate_variant(resolve_one(raw), STRICT_2x16)
    assert r.bucket == Bucket.no
    assert r.topologies[0].tradeoffs == ["M.2_1 populated"]


def test_missing_electrical_lanes_excluded_by_strict():
    raw = product([slot("S1"), slot("S2", lanes=None)],
                  [{"name": "default", "slots": [{"slot": "S1"}, {"slot": "S2"}]}])
    rv = resolve_one(raw)
    assert rv.variant.slots[1].electrical_lanes_max is None  # stays NULL, never 0
    assert evaluate_variant(rv, STRICT_2x16).bucket == Bucket.unknown


def test_unverified_values_shown_but_labelled():
    """Drafts appear in search, labelled; a min-evidence filter removes them."""
    raw = product([slot("S1"), slot("S2")], [{"name": "default", "slots": [{"slot": "S1"}, {"slot": "S2"}]}],
                  skip={"slots.S2.electrical_lanes_max"})
    rv = resolve_one(raw)
    r = evaluate_variant(rv, STRICT_2x16)
    assert (r.bucket, r.evidence) == (Bucket.match, Evidence.unverified)
    assert evaluate_variant(rv, Query(min_evidence=Evidence.source_supported)).bucket == Bucket.no


def test_unapproved_topology_shown_as_draft():
    raw = product([slot("S1"), slot("S2")], [{"name": "default", "slots": [{"slot": "S1"}, {"slot": "S2"}]}],
                  skip={"topologies.default"})
    rv = resolve_one(raw)
    assert evaluate_variant(rv, STRICT_2x16).evidence == Evidence.unverified
    assert evaluate_variant(rv, Query(min_evidence=Evidence.human_verified)).bucket == Bucket.no


def test_fully_verified_result_has_top_evidence():
    raw = product([slot("S1"), slot("S2")], [{"name": "default", "slots": [{"slot": "S1"}, {"slot": "S2"}]}])
    assert evaluate_variant(resolve_one(raw), STRICT_2x16).evidence == Evidence.human_verified


def test_slot_without_topology_is_not_counted():
    raw = product([slot("S1"), slot("S2")], [])
    assert bucket(raw) == Bucket.no


def test_direct_cpu_only_rejects_chipset_and_unknown():
    raw = product([slot("S1"), slot("S2", up="chipset")],
                  [{"name": "default", "slots": [{"slot": "S1"}, {"slot": "S2"}]}])
    rv = resolve_one(raw)
    assert evaluate_variant(rv, STRICT_2x16).bucket == Bucket.match
    assert evaluate_variant(rv, Query(2, 16, 4, direct_cpu_only=True)).bucket == Bucket.no


def test_non_cem_connector_is_conditional():
    raw = product([slot("S1"), slot("M1", connector_type="mcio")],
                  [{"name": "default", "slots": [{"slot": "S1"}, {"slot": "M1"}]}])
    r = evaluate_variant(resolve_one(raw), STRICT_2x16)
    assert r.bucket == Bucket.conditional
    assert any("mcio" in x for x in r.topologies[0].requirements)


def test_three_gpu_preset():
    raw = product([slot("S1"), slot("S2"), slot("S3")],
                  [{"name": "default", "slots": [{"slot": "S1"}, {"slot": "S2"}, {"slot": "S3"}]}])
    assert bucket(raw, Query(min_slots=3)) == Bucket.match
    assert bucket(raw, Query(min_slots=4)) == Bucket.no


# --- review finding 2026-11-30: approval must bind to the approved content ----------

def _approved_then_edited(edit):
    """Approve a topology with S2 disabled, then apply `edit` to the record afterwards."""
    raw = product([slot("S1"), slot("S2")],
                  [{"name": "t", "slots": [{"slot": "S1"}, {"slot": "S2", "enabled": False}]}])
    edit(raw["variants"][0])  # claims (incl. fingerprint) were computed before the edit
    return raw


def test_enabling_slot_after_approval_invalidates_it():
    def enable(v):
        v["topologies"][0]["slots"][1]["enabled"] = True
    rv = resolve_one(_approved_then_edited(enable))
    assert rv.status("topologies.t").value == "conflicting"
    r = evaluate_variant(rv, STRICT_2x16)
    assert r.evidence == Evidence.unverified  # old approval no longer counts
    assert evaluate_variant(rv, Query(min_evidence=Evidence.human_verified)).bucket == Bucket.no
    assert any("fingerprint mismatch" in i.message for i in rv.issues)


@pytest.mark.parametrize("edit", [
    lambda v: v["slots"][0].update(connector_type="mcio"),
    lambda v: v["slots"][0].update(riser_required=True),
    lambda v: v["topologies"][0].update(requirements={"bios": ["x"]}),
    lambda v: v["topologies"][0].update(tradeoffs=["M.2 off"]),
    lambda v: v.update(cpu_socket_count=2),
])
def test_any_relevant_change_invalidates_approval(edit):
    rv = resolve_one(_approved_then_edited(edit))
    assert rv.status("topologies.t").value == "conflicting"


def test_topology_claim_must_be_fingerprint():
    from hwdb.catalog import build_catalog, parse_product
    from hwdb.evidence import Archive
    raw = product([slot("S1")], [{"name": "t", "slots": [{"slot": "S1"}]}], skip={"topologies.t"})
    raw["variants"][0]["claims"].append(
        {"field": "topologies.t", "value": True, "status": "human_verified", "reviewed_by": "x"})
    cat = build_catalog([parse_product(raw)], Archive(None), allow_synthetic=True)
    assert any("fingerprint" in i.message for i in cat.errors)


# --- CPU conditions (review finding 2026-11-30) --------------------------------------

def test_slot_on_second_cpu_needs_cpu_even_if_topology_omits_it():
    raw = product([slot("S1", cpu_index=0), slot("S2", cpu_index=1)],
                  [{"name": "t", "slots": [{"slot": "S1"}, {"slot": "S2"}]}], sockets=2,
                  claims=None)
    raw["variants"][0]["claims"] += [
        {"field": "slots.S1.cpu_index", "value": 0, "status": "human_verified", "reviewed_by": "t"},
        {"field": "slots.S2.cpu_index", "value": 1, "status": "human_verified", "reviewed_by": "t"}]
    r = evaluate_variant(resolve_one(raw), STRICT_2x16)
    assert r.bucket == Bucket.conditional
    assert "2 CPU" in r.topologies[0].requirements


def test_multi_socket_unknown_cpu_attachment_is_unknown():
    raw = product([slot("S1"), slot("S2")], [{"name": "t", "slots": [{"slot": "S1"}, {"slot": "S2"}]}],
                  sockets=2)
    assert bucket(raw) == Bucket.unknown


def test_older_cpu_family_makes_result_conditional():
    """Audit 2026-11-30: Gen4 only with some CPU families is a requirement, not a note."""
    raw = product([slot("S1"), slot("S2")], [{"name": "t", "slots": [{"slot": "S1"}, {"slot": "S2"}]}],
                  cpu_support=[{"family": "OLD", "pcie_gen": 3}, {"family": "NEW", "pcie_gen": 4}])
    r = evaluate_variant(resolve_one(raw), STRICT_2x16)
    assert r.bucket == Bucket.conditional
    t = next(t for t in r.topologies if t.name == r.best_topology)
    assert t.requirements[0] == "CPU: NEW"
    assert "OLD (Gen3)" in t.cpu_note


def test_all_cpu_families_new_enough_is_plain_match():
    raw = product([slot("S1"), slot("S2")], [{"name": "t", "slots": [{"slot": "S1"}, {"slot": "S2"}]}],
                  cpu_support=[{"family": "A", "pcie_gen": 4}, {"family": "B", "pcie_gen": 5}])
    assert bucket(raw) == Bucket.match


def test_bandwidth_mode_caps_gen5_slot_to_cpu_gen4():
    """Audit 2026-11-30: Gen5 x16 slots with a Gen4 CPU still give Gen4 x16 bandwidth."""
    raw = product([slot("S1", gen=5), slot("S2", gen=5)], [{"name": "t", "slots": [{"slot": "S1"}, {"slot": "S2"}]}],
                  cpu_support=[{"family": "G4", "pcie_gen": 4}])
    rv = resolve_one(raw)
    assert evaluate_variant(rv, Query(2, 16, 4, Mode.bandwidth)).bucket == Bucket.match
    assert evaluate_variant(rv, Query(2, 16, 5, Mode.bandwidth)).bucket == Bucket.no
    assert evaluate_variant(rv, Query(2, 16, 4)).bucket == Bucket.match
    assert evaluate_variant(rv, Query(2, 16, 5)).bucket == Bucket.no


def test_cpu_family_bios_limit_becomes_requirement():
    raw = product([slot("S1"), slot("S2")], [{"name": "t", "slots": [{"slot": "S1"}, {"slot": "S2"}]}],
                  cpu_support=[{"family": "OLD", "pcie_gen": 4, "latest_bios_supported": False}])
    r = evaluate_variant(resolve_one(raw), STRICT_2x16)
    t = next(t for t in r.topologies if t.name == r.best_topology)
    assert r.bucket == Bucket.conditional
    assert any(x.startswith("OLD: BIOS") for x in t.requirements)


def test_bios_limit_of_one_family_is_only_a_note_if_another_qualifies():
    raw = product([slot("S1"), slot("S2")], [{"name": "t", "slots": [{"slot": "S1"}, {"slot": "S2"}]}],
                  cpu_support=[{"family": "OLD", "pcie_gen": 4, "latest_bios_supported": False},
                               {"family": "NEW", "pcie_gen": 4}])
    r = evaluate_variant(resolve_one(raw), STRICT_2x16)
    t = next(t for t in r.topologies if t.name == r.best_topology)
    assert r.bucket == Bucket.match and "OLD: BIOS" in t.cpu_note


def test_all_cpu_families_too_old_means_no():
    raw = product([slot("S1"), slot("S2")], [{"name": "t", "slots": [{"slot": "S1"}, {"slot": "S2"}]}],
                  cpu_support=[{"family": "OLD", "pcie_gen": 3}])
    assert bucket(raw) == Bucket.no



# --- audit 3: unknown CPU-family generation is its own possibility --------------------

def _two(cpu):
    return product([slot("S1"), slot("S2")], [{"name": "t", "slots": [{"slot": "S1"}, {"slot": "S2"}]}],
                   cpu_support=cpu)


def test_gen4_plus_unknown_family_is_conditional_on_gen4_family():
    r = evaluate_variant(resolve_one(_two([{"family": "G4", "pcie_gen": 4}, {"family": "UNK"}])), STRICT_2x16)
    t = next(t for t in r.topologies if t.name == r.best_topology)
    assert r.bucket == Bucket.conditional
    assert t.requirements[0] == "CPU: G4"
    assert "unknown for UNK" in t.cpu_note


def test_gen3_plus_unknown_family_is_unknown_not_no():
    r = evaluate_variant(resolve_one(_two([{"family": "G3", "pcie_gen": 3}, {"family": "UNK"}])), STRICT_2x16)
    t = next(t for t in r.topologies if t.name == r.best_topology)
    assert r.bucket == Bucket.unknown
    assert "possible only with UNK" in t.cpu_note and "not with G3 (Gen3)" in t.cpu_note


def test_only_unknown_family_is_unknown():
    assert bucket(_two([{"family": "UNK"}])) == Bucket.unknown


def test_unknown_cpu_cannot_rescue_a_gen3_slot():
    raw = product([slot("S1", gen=3), slot("S2", gen=3)], [{"name": "t", "slots": [{"slot": "S1"}, {"slot": "S2"}]}],
                  cpu_support=[{"family": "UNK"}])
    assert bucket(raw) == Bucket.no



# --- review 2026-12-04 ------------------------------------------------------------------

def test_evidence_filter_does_not_let_a_weaker_plain_slot_hide_a_verified_riser_slot():
    from hwdb.topology import Bucket, Evidence, Query, evaluate_variant
    slots = [slot("SLOT1"), slot("SLOT2", connector_type="cem", riser_required=True, riser_part_no="RSC-1")]
    topo = [{"name": "all", "slots": [{"slot": "SLOT1"}, {"slot": "SLOT2"}]}]
    rv = resolve_one(product(slots, topo, skip={"slots.SLOT1.generation", "slots.SLOT1.electrical_lanes_max"}))
    r = evaluate_variant(rv, Query(min_slots=1, min_evidence=Evidence.human_verified))
    assert r.bucket == Bucket.conditional and r.evidence == Evidence.human_verified  # SLOT2 with its riser
    t = next(t for t in r.topologies if t.name == r.best_topology)
    assert t.counted == ["SLOT2"]


def test_cpu_family_dependent_result_is_capped_by_the_family_claims():
    from hwdb.topology import Bucket, Evidence, Query, evaluate_variant
    slots = [slot("SLOT1", gen=5)]
    topo = [{"name": "all", "slots": [{"slot": "SLOT1"}]}]
    raw = product(slots, topo, cpu_support=[{"family": "Fam A", "pcie_gen": 5}, {"family": "Fam B", "pcie_gen": 4}])
    v = raw["variants"][0]
    v["claims"] += [hv("cpu_support.Fam A", True), hv("cpu_support.Fam B", True), hv("cpu_support.Fam B.pcie_gen", 4),
                    {"field": "cpu_support.Fam A.pcie_gen", "value": 5, "status": "unverified"}]
    r = evaluate_variant(resolve_one(raw), Query(min_slots=1, min_gen=5))
    assert r.bucket == Bucket.conditional  # "CPU: Fam A"
    assert r.evidence == Evidence.unverified  # Fam A's Gen5 is not verified
    assert evaluate_variant(resolve_one(raw), Query(min_slots=1, min_gen=5, min_evidence=Evidence.human_verified)).bucket == Bucket.no


def test_unverified_family_with_the_same_generation_is_not_a_condition_under_the_evidence_filter():
    from hwdb.topology import Bucket, Evidence, Query, evaluate_variant
    slots = [slot("SLOT1", gen=4)]
    topo = [{"name": "all", "slots": [{"slot": "SLOT1"}]}]
    raw = product(slots, topo, cpu_support=[{"family": "Fam A", "pcie_gen": 4}, {"family": "Fam B", "pcie_gen": 4}])
    v = raw["variants"][0]
    v["claims"] += [hv("cpu_support.Fam A", True), hv("cpu_support.Fam A.pcie_gen", 4),
                    {"field": "cpu_support.Fam B", "value": True, "status": "unverified"},
                    {"field": "cpu_support.Fam B.pcie_gen", "value": 4, "status": "unverified"}]
    r = evaluate_variant(resolve_one(raw), Query(min_slots=1, min_gen=4, min_evidence=Evidence.human_verified))
    assert r.bucket == Bucket.conditional
    best = next(t for t in r.topologies if t.name == r.best_topology)
    assert "CPU: Fam A" in best.requirements and not any("Fam B" in x for x in best.requirements)
    assert "below the evidence filter: Fam B" in (best.cpu_note or "")


def test_bandwidth_mode_counts_shared_uplink_bandwidth_once():
    """review 2026-12-05 #7: two Gen4 x16 slots behind one Gen4 x16 switch uplink cannot both get x16 bandwidth"""
    def board(up_gen, up_lanes):
        up = {"id": "plx", "link_type": "switch", "parent": "cpu"}
        if up_gen:
            up.update(generation=up_gen, lanes=up_lanes)
        return product([slot("S1", up="switch"), slot("S2", up="switch")], [{
            "name": "default",
            "uplinks": [{"id": "cpu", "link_type": "direct_cpu", "generation": 5, "lanes": 16}, up],
            "slots": [{"slot": "S1", "uplink": "plx"}, {"slot": "S2", "uplink": "plx"}]}])
    bw2 = Query(2, 16, 4, Mode.bandwidth)
    r = evaluate_variant(resolve_one(board(4, 16)), bw2)
    assert r.bucket == Bucket.no
    assert any("shares uplink plx" in x for s in r.topologies[0].slots for x in s.reasons)
    assert evaluate_variant(resolve_one(board(4, 16)), Query(1, 16, 4, Mode.bandwidth)).bucket == Bucket.match
    assert evaluate_variant(resolve_one(board(4, 16)), Query(2, 8, 4, Mode.bandwidth)).bucket == Bucket.match
    assert evaluate_variant(resolve_one(board(4, 16)), STRICT_2x16).bucket == Bucket.match  # strict = link width
    # root uplink of unknown width: one slot definite, the second only possible
    assert evaluate_variant(resolve_one(board(None, None)), bw2).bucket in (Bucket.unknown, Bucket.match)


def test_bandwidth_mode_unknown_uplink_width_is_never_a_definite_match():
    """review 2026-12-05 (2nd): one slot behind an uplink of unknown generation / width gave an unconditional match"""
    raw = product([slot("S1", up="switch")], [{
        "name": "default", "uplinks": [{"id": "plx", "link_type": "switch"}], "slots": [{"slot": "S1", "uplink": "plx"}]}])
    r = evaluate_variant(resolve_one(raw), Query(1, 16, 4, Mode.bandwidth))
    assert r.bucket == Bucket.unknown
    assert any("width / generation unknown" in x for s in r.topologies[0].slots for x in s.reasons)
    narrow = product([slot("S1", up="switch")], [{
        "name": "default", "uplinks": [{"id": "plx", "link_type": "switch", "generation": 3, "lanes": 4}],
        "slots": [{"slot": "S1", "uplink": "plx"}]}])
    r2 = evaluate_variant(resolve_one(narrow), Query(1, 16, 4, Mode.bandwidth))
    assert r2.bucket == Bucket.no and any("bandwidth for 0 slot" in x for s in r2.topologies[0].slots for x in s.reasons)
