"""Evidence, status resolution, invariants and loading. All data is synthetic."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml

from conftest import ARCHIVE, FIXTURES, hv, live_catalog, product, resolve_one, slot
from hwdb.catalog import build_catalog, load_dir, parse_product
from hwdb.evidence import Archive, QuoteResult, normalize
from hwdb.schema import ClaimStatus

SHA = "a" * 64  # synthetic archive entry in tests/fixtures/archive


def sourced(field, value, quote, page=2):
    return {"field": field, "value": value, "status": "source_supported",
            "source": "manual", "page": page, "quote": quote}


def with_source(raw):
    raw["sources"] = [{"id": "manual", "url": "https://example.invalid/manual.pdf",
                       "source_type": "manual", "sha256": SHA}]
    return raw


def test_normalize_handles_pdf_artifacts():
    assert normalize("PCIe 5.0  x16\n(Slot‑7)") == "pcie 5.0 x16 (slot-7)"


def test_quote_found_on_stated_page(archive_dir):
    a = Archive(archive_dir)
    assert a.check(SHA, "SLOT7 PCIe 4.0 x16", 2).result == QuoteResult.ok
    chk = a.check(SHA, "SLOT7 PCIe 4.0 x16", 1)
    assert chk.result == QuoteResult.not_found and chk.found_pages == (2,)


def test_fabricated_quote_is_rejected(archive_dir):
    """An invented quote (e.g. from an LLM) must not support anything."""
    raw = with_source(product([slot("SLOT7")], [], claims=[
        sourced("slots.SLOT7.electrical_lanes_max", 16, "SLOT7 runs at x16 with any CPU"),
    ]))
    rv = resolve_one(raw, archive_dir)
    assert rv.claims[0].effective == ClaimStatus.rejected
    assert rv.status("slots.SLOT7.electrical_lanes_max") == ClaimStatus.unverified
    assert any("quote not found" in i.message for i in rv.issues)


def test_real_quote_supports_value(archive_dir):
    raw = with_source(product([slot("SLOT7")], [], claims=[
        sourced("slots.SLOT7.electrical_lanes_max", 16, "SLOT7 PCIe 4.0 x16"),
    ]))
    assert resolve_one(raw, archive_dir).status("slots.SLOT7.electrical_lanes_max") == ClaimStatus.source_supported


def test_missing_archive_downgrades_to_unverified():
    raw = with_source(product([slot("SLOT7")], [], claims=[
        sourced("slots.SLOT7.electrical_lanes_max", 16, "SLOT7 PCIe 4.0 x16"),
    ]))
    rv = resolve_one(raw, archive_dir=None)
    assert rv.status("slots.SLOT7.electrical_lanes_max") == ClaimStatus.unverified


def test_conflicting_sources_go_to_review(archive_dir):
    raw = with_source(product([slot("SLOT7")], [], claims=[
        sourced("slots.SLOT7.electrical_lanes_max", 16, "SLOT7 PCIe 4.0 x16"),
        sourced("slots.SLOT7.electrical_lanes_max", 8, "SLOT7 operates at x8 when SLOT6 is populated", page=3),
    ]))
    rv = resolve_one(raw, archive_dir)
    assert rv.status("slots.SLOT7.electrical_lanes_max") == ClaimStatus.conflicting
    assert any(i.message.startswith("conflicting") for i in rv.issues)
    assert len(rv.claims) == 2  # nothing deleted


def test_human_verification_resolves_conflict_but_keeps_record(archive_dir):
    raw = with_source(product([slot("SLOT7")], [], claims=[
        sourced("slots.SLOT7.electrical_lanes_max", 8, "SLOT7 operates at x8 when SLOT6 is populated", page=3),
        hv("slots.SLOT7.electrical_lanes_max", 16),
    ]))
    rv = resolve_one(raw, archive_dir)
    assert rv.status("slots.SLOT7.electrical_lanes_max") == ClaimStatus.human_verified
    assert any("overrides" in i.message for i in rv.issues)


def test_llm_cannot_self_verify():
    with pytest.raises(ValueError, match="LLM"):
        parse_product(product([slot("S1")], [], claims=[
            {**hv("slots.S1.generation", 4), "method": "llm"}]))


def test_source_supported_requires_quote():
    with pytest.raises(ValueError, match="quote"):
        parse_product(product([slot("S1")], [], claims=[
            {"field": "slots.S1.generation", "value": 4, "status": "source_supported", "source": "x"}]))


def test_electrical_cannot_exceed_physical():
    cat = build_catalog([parse_product(product([slot("S1", lanes=16, phys=8)], []))], Archive(None),
                        allow_synthetic=True)
    assert any("electrical x16 > physical x8" in i.message for i in cat.errors)
    assert cat.variants == []  # invalid variant is not published


def test_topology_override_cannot_exceed_slot_max():
    raw = product([slot("S1", lanes=8, phys=16)],
                  [{"name": "t", "slots": [{"slot": "S1", "lanes": 16}]}])
    cat = build_catalog([parse_product(raw)], Archive(None), allow_synthetic=True)
    assert any("exceeds slot max" in i.message for i in cat.errors)


def test_unknown_claim_path_is_error():
    raw = product([slot("S1")], [], claims=[hv("slots.S9.generation", 4)])
    cat = build_catalog([parse_product(raw)], Archive(None), allow_synthetic=True)
    assert any("unknown field path" in i.message for i in cat.errors)


def test_dimm_slots_and_channels_stay_separate():
    raw = product([], [], memory={"type": "DDR4", "dimm_slots": 16, "channels_per_cpu": 8})
    v = resolve_one(raw).variant
    assert (v.memory.dimm_slots, v.memory.channels_per_cpu) == (16, 8)


def test_unknown_is_null_not_zero_or_false():
    v = resolve_one(product([{"label": "S1"}], [])).variant
    s = v.slots[0]
    assert s.electrical_lanes_max is None and s.generation is None and s.riser_required is None
    assert v.memory.ecc is None


def test_revisions_are_not_merged():
    raw = product([slot("S1")], [])
    v1 = raw["variants"][0]
    raw["variants"] = [{**v1, "id": "rev-1", "revision": "1.0"}, {**v1, "id": "rev-3", "revision": "3.0"}]
    cat = build_catalog([parse_product(raw)], Archive(None), allow_synthetic=True)
    assert [rv.variant.revision for rv in cat.variants] == ["1.0", "3.0"]


def test_duplicate_variant_id_is_error():
    raw = product([slot("S1")], [])
    raw["variants"] = raw["variants"] * 2
    cat = build_catalog([parse_product(raw)], Archive(None), allow_synthetic=True)
    assert any("duplicate variant id" in i.message for i in cat.errors)


def test_synthetic_fixture_refused_as_live_data():
    cat = build_catalog([parse_product(product([slot("S1")], []))], Archive(None))
    assert any("synthetic" in i.message for i in cat.errors)
    assert cat.products == []


def test_load_dir_roundtrip(tmp_path: Path):
    raw = product([slot("S1"), slot("S2")], [{"name": "default", "slots": [{"slot": "S1"}, {"slot": "S2"}]}])
    (tmp_path / "test-board.yaml").write_text(yaml.safe_dump(raw), "utf-8")
    (tmp_path / "wrong-name.yaml").write_text(yaml.safe_dump({**raw, "id": "test-other"}), "utf-8")
    cat = load_dir(tmp_path, allow_synthetic=True)
    assert [p.id for p in cat.products] == ["test-board"]
    assert any("must be test-other.yaml" in i.message for i in cat.errors)


def test_live_data_dir_is_valid():
    """Every committed real record must load without structural errors."""
    root = Path(__file__).parents[1] / "data" / "products"
    cat = live_catalog(root)
    assert cat.errors == [], cat.errors


def test_fixture_archive_is_json_pages():
    pages = json.loads((FIXTURES / "archive" / SHA / "pages.json").read_text())
    assert len(pages) >= 3


def test_source_supported_requires_physical_page():
    with pytest.raises(ValueError, match="page"):
        parse_product(product([slot("S1")], [], claims=[
            {"field": "slots.S1.generation", "value": 4, "status": "source_supported",
             "source": "x", "quote": "PCIe 4.0"}]))


def test_live_gen3_control_never_matches_gen4():
    """Real control record (ASRock Rack EPYCD8, all slots Gen3) incl. R32 variants with Rome support."""
    from hwdb.topology import Bucket, Query, evaluate_variant
    root = Path(__file__).parents[1] / "data" / "products"
    cat = live_catalog(root)
    epyc = [rv for rv in cat.variants if rv.product.id == "asrockrack-epycd8"]
    assert len(epyc) == 4
    for rv in epyc:
        assert evaluate_variant(rv, Query()).bucket == Bucket.no
        assert evaluate_variant(rv, Query(min_gen=3)).bucket == Bucket.match


def test_variant_with_evidence_error_is_not_searchable():
    """Audit 2026-11-30: a claim citing an unknown source must keep the variant out of search."""
    raw = product([slot("S1"), slot("S2")], [{"name": "t", "slots": [{"slot": "S1"}, {"slot": "S2"}]}])
    raw["variants"][0]["claims"].append({"field": "slots.S1.generation", "value": 4, "status": "source_supported",
                                         "source": "nope", "page": 1, "quote": "x"})
    cat = build_catalog([parse_product(raw)], Archive(None), allow_synthetic=True)
    assert any("unknown source" in i.message for i in cat.errors)
    assert cat.variants == []



def test_validate_with_drafts_fails_on_a_broken_draft(tmp_path):
    from hwdb.cli import main
    drafts = tmp_path / "drafts"
    drafts.mkdir()
    (drafts / "broken.yaml").write_text("id: broken\nmanufacturer: x\n")  # invalid record
    assert main(["validate", str(Path(__file__).parents[1] / "data" / "products"), "--drafts", str(drafts)]) == 1



def test_validate_require_archive_fails_when_cited_documents_are_missing(tmp_path, capsys):
    """Backup check: an unreadable/missing archive must fail, not just add review items."""
    from hwdb.cli import main
    from conftest import REPO
    empty = tmp_path / "archive"
    empty.mkdir()
    data = str(REPO / "data" / "products")
    assert main(["validate", data, "--archive", str(empty)]) == 0  # normal validation: review items only
    assert main(["validate", data, "--archive", str(empty), "--require-archive"]) == 1
    assert "FAIL --require-archive" in capsys.readouterr().out


# --- factory options / field checklist (2026-12-05) ---

def _options_product(**kw):
    raw = product([], [], claims=[hv("gpu_options.RTX-A2000", True), hv("gpu_options.RTX-A2000.power_w", 70),
                                  hv("psu_options.500W.rating", "80 PLUS Platinum"), hv("npu.tops", 13),
                                  hv("memory.speeds_mts", [4400, 5600]), hv("weight_kg", 6.5)],
                  gpu_options=[{"label": "RTX-A2000", "name": "NVIDIA RTX A2000 12GB", "kind": "discrete", "power_w": 70}],
                  psu_options=[{"label": "500W", "name": "500W Fixed 92%", "watts": 500, "rating": "80 PLUS Platinum"}],
                  npu={"name": "Intel AI Boost", "tops": 13}, weight_kg=6.5,
                  memory={"type": "DDR5", "speeds_mts": [4400, 5600]}, **kw)
    raw["category"] = "office_pc"
    return raw


def test_option_lists_resolve_by_label():
    rv = resolve_one(_options_product())
    for path in ("gpu_options.RTX-A2000", "gpu_options.RTX-A2000.power_w", "psu_options.500W.rating",
                 "npu.tops", "memory.speeds_mts", "weight_kg"):
        assert rv.status(path) == ClaimStatus.human_verified, path


def test_option_claim_with_unknown_label_is_error():
    raw = _options_product()
    raw["variants"][0]["claims"].append(hv("gpu_options.RTX-9999", True))
    cat = build_catalog([parse_product(raw)], Archive(None), allow_synthetic=True)
    assert any("unknown field path" in i.message for i in cat.errors)


def test_option_label_without_dots_and_unique():
    raw = _options_product()
    raw["variants"][0]["gpu_options"].append({"label": "RTX-A2000", "name": "dup"})
    with pytest.raises(Exception, match="duplicate labels"):
        parse_product(raw)
    raw = _options_product()
    raw["variants"][0]["network"] = [{"label": "Wi-Fi 6E AX211, 802.11ax", "name": "x"}]
    with pytest.raises(Exception, match="no dots"):
        parse_product(raw)


def test_factory_configurations_are_product_level_list():
    raw = _options_product()
    raw["configurations"] = [{"part_number": "12TY0001GE", "cpu": "Core i5-14500", "memory": "16GB DDR5-5600"}]
    p = parse_product(raw)
    assert p.configurations[0].part_number == "12TY0001GE" and len(p.variants) == 1
