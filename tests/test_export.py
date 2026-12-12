"""Export acceptance tests (audit 2026-11-30: JSON round-trip changed results 8 -> 0)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from conftest import ARCHIVE, live_catalog, live_evidence, product, slot
from hwdb.catalog import build_catalog, load_dir, parse_product
from hwdb.evidence import Archive
from hwdb.export import PRESETS, ExportError, export_catalog, products_from_export
from hwdb.topology import Bucket, Mode, Query, search

ROOT = Path(__file__).parents[1]
QUERIES = list(PRESETS.values()) + [Query(min_slots=n, min_lanes=l, min_gen=g, mode=m)
                                    for n in (1, 2, 4, 7) for l in (8, 16) for g in (3, 4) for m in Mode]


def _fingerprint(cat):
    out = []
    for q in QUERIES:
        res = search(cat.variants, q, include_conditional=True, include_unknown=True)
        out.append(sorted((b.value, r.product_id, r.variant_id, r.best_topology, int(r.evidence))
                          for b, rows in res.items() for r in rows))
    return out


def test_json_round_trip_keeps_search_results():
    cat = live_catalog()
    data = json.loads(json.dumps(export_catalog(cat)))  # through real JSON text
    again = build_catalog(products_from_export(data), live_evidence())
    assert again.errors == []
    assert _fingerprint(again) == _fingerprint(cat)
    assert any(len(x) > 0 for x in _fingerprint(cat))  # not vacuous


def test_inherited_lanes_survive_plain_model_dump():
    raw = product([slot("S1"), slot("S2")], [{"name": "t", "slots": [{"slot": "S1"}, {"slot": "S2"}]}])
    p = parse_product(raw)
    p2 = parse_product(json.loads(p.model_dump_json()))
    assert p2.variants[0].topologies[0].slots[0].lanes == "max"
    c1 = build_catalog([p], Archive(None), allow_synthetic=True)
    c2 = build_catalog([p2], Archive(None), allow_synthetic=True)
    assert _fingerprint(c1) == _fingerprint(c2)


def test_export_refuses_on_errors():
    raw = product([slot("S1", lanes=16, phys=8)], [])
    cat = build_catalog([parse_product(raw)], Archive(None), allow_synthetic=True)
    with pytest.raises(ExportError):
        export_catalog(cat)


def test_export_has_presets_links_and_derived_slots():
    cat = live_catalog(ROOT / "data" / "products")
    data = export_catalog(cat)
    assert data["export_schema_version"] == 1 and data["counts"]["variants"] == len(cat.variants)
    romed = next(p for p in data["products"] if p["record"]["id"] == "asrockrack-romed8-2t")
    d = romed["derived"]["romed8-2t"]
    t = next(t for t in d["topologies"] if t["name"] == "pcie2-x8")
    assert next(s for s in t["slots"] if s["label"] == "PCIE2")["lanes"] == 8
    assert t["storage_off"] == ["OCU1", "OCU2"]
    links = [e["link"] for e in romed["evidence"]["romed8-2t"] if e["link"]]
    assert any(l.endswith("#page=33") for l in links)
    ai = {(r["product"], r["variant"]): r for r in data["presets"]["ai-2x-gen4-x16"]["results"]}
    assert ai[("asrockrack-romed8-2t", "romed8-2t")]["bucket"] == Bucket.conditional.value
    assert ("asrockrack-epycd8", "epycd8") not in ai



# --- audit 3: export input checks and public field allowlist --------------------------

def test_export_cli_fails_on_missing_inputs(tmp_path):
    from hwdb.cli import main
    assert main(["export", str(tmp_path / "nope"), "--archive", str(ARCHIVE), "--out", str(tmp_path / "o")]) == 1
    assert main(["export", str(ROOT / "data" / "products"), "--out", str(tmp_path / "o")]) == 1  # no archive
    assert main(["export", str(ROOT / "data" / "products"), "--archive", str(tmp_path / "missing"),
                 "--out", str(tmp_path / "o")]) == 1
    assert not (tmp_path / "o" / "catalog.json").exists()


def test_export_refuses_incomplete_archive(tmp_path):
    (tmp_path / "empty-archive").mkdir()
    cat = load_dir(ROOT / "data" / "products", tmp_path / "empty-archive")
    with pytest.raises(ExportError, match="archive incomplete"):
        export_catalog(cat)


def test_export_refuses_empty_catalog(tmp_path):
    (tmp_path / "data").mkdir()
    with pytest.raises(ExportError, match="empty"):
        export_catalog(load_dir(tmp_path / "data"))


def test_public_json_has_no_internal_notes_or_reviewer_names():
    raw = product([slot("S1"), slot("S2")], [{"name": "t", "slots": [{"slot": "S1"}, {"slot": "S2"}]}])
    raw["variants"][0]["claims"].append({"field": "slots.S1.physical_width", "value": 16, "status": "unverified",
                                         "note": "INTERNAL DRAFT NOTE"})
    cat = build_catalog([parse_product(raw)], Archive(None), allow_synthetic=True)
    text = json.dumps(export_catalog(cat))
    assert "INTERNAL DRAFT NOTE" not in text
    assert '"reviewed_by": "test"' not in text and '"reviewed_by": "redacted"' in text
    for prod in json.loads(text)["products"]:
        for v in prod["record"]["variants"]:
            for c in v["claims"]:
                assert set(c) <= {"field", "value", "status", "method", "source", "page", "printed_page",
                                  "section", "quote", "reviewed_by"}



def test_export_refuses_archive_with_text_but_without_original_documents(tmp_path):
    import shutil
    from hwdb.evidence import Archive
    if not ARCHIVE.is_dir():
        pytest.skip("no document archive available")
    text_only = tmp_path / "archive"
    for d in ARCHIVE.iterdir():
        if d.is_dir() and (d / "pages.json").exists():
            (text_only / d.name).mkdir(parents=True)
            shutil.copy(d / "pages.json", text_only / d.name / "pages.json")
    cat = load_dir(ROOT / "data" / "products", text_only)
    with pytest.raises(ExportError, match="original document missing"):
        export_catalog(cat, archive=Archive(text_only))
    export_catalog(live_catalog(ROOT / "data" / "products"), archive=Archive(ARCHIVE))  # full archive OK



def test_export_detects_corrupted_original_documents(tmp_path):
    import shutil
    from hwdb.evidence import Archive
    if not ARCHIVE.is_dir():
        pytest.skip("no document archive available")
    bad = tmp_path / "archive"
    for d in ARCHIVE.iterdir():
        if d.is_dir() and (d / "pages.json").exists():
            (bad / d.name).mkdir(parents=True)
            shutil.copy(d / "pages.json", bad / d.name / "pages.json")
            (bad / d.name / "original.pdf").write_bytes(b"%PDF-1.7 not the real file")
    with pytest.raises(ExportError, match="not matching its sha256"):
        export_catalog(load_dir(ROOT / "data" / "products", bad), archive=Archive(bad))


def test_a_decided_none_survives_the_export():
    """the first records approved in the admin editor: "no NPU" is a claim without a value"""
    raw = product([slot("S1")], [{"name": "t", "slots": [{"slot": "S1"}]}])
    raw["variants"][0]["claims"] = [*(raw["variants"][0].get("claims") or []), {
        "field": "npu.name", "value": None, "status": "human_verified", "method": "manual", "reviewed_by": "maintainer"}]
    data = json.loads(json.dumps(export_catalog(build_catalog([parse_product(raw)], Archive(None), allow_synthetic=True))))
    claims = products_from_export(data)[0].variants[0].claims
    assert [(c.value, c.status) for c in claims if c.field == "npu.name"] == [(None, "human_verified")]


def test_exported_coverage_does_not_count_drafts_as_reviewed():
    cat = live_catalog(ROOT / "data" / "products")
    ids = {p.id for p in cat.products}
    some = next(iter(ids))
    rows = {r["vendor"]: r for r in export_catalog(cat, repo_root=ROOT, draft_ids={some})["coverage"]["vendors"]}
    vendor = next(p.manufacturer for p in cat.products if p.id == some)
    n = sum(1 for p in cat.products if p.manufacturer == vendor)
    assert rows[vendor]["reviewed"] == n - 1
