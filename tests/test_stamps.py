"""Verification stamps: the public repo checks quotes without holding vendor documents."""

from __future__ import annotations

import copy
import hashlib
import json

from conftest import product, slot
from hwdb.catalog import build_catalog as _build
from hwdb.evidence import Archive, StampArchive
from hwdb.export import export_catalog
from hwdb.schema import ClaimStatus, Product
from hwdb.stamps import write_stamps


def build_catalog(products, evidence):
    return _build(products, evidence, allow_synthetic=True)

# SYNTHETIC document text (no real product)
PAGES = ["SYNTHETIC MANUAL\nSingle AMD EPYC Processor",
         "Expansion Slots\nSLOT1 PCIe 4.0 x16\nSLOT2 PCIe 4.0 x8\nSLOT3 PCIe 4.0 x16"]
ORIGINAL = b"%PDF-1.4 SYNTHETIC STAMPBOARD"
SHA = hashlib.sha256(ORIGINAL).hexdigest()


def _claim(field, value, quote):
    return {"field": field, "value": value, "status": "source_supported", "method": "manual",
            "source": "doc", "page": 2, "quote": quote}


def _setup(tmp_path, *, original=True):
    arch = tmp_path / "archive" / SHA
    arch.mkdir(parents=True)
    (arch / "pages.json").write_text(json.dumps(PAGES))
    if original:
        (arch / "original.pdf").write_bytes(ORIGINAL)
    slots = [slot("SLOT1", 4, 16), slot("SLOT2", 4, 8), slot("SLOT3", 4, 16)]
    claims = []
    for label, lanes in (("SLOT1", 16), ("SLOT2", 8), ("SLOT3", 16)):
        q = f"{label} PCIe 4.0 x{lanes}"
        claims += [_claim(f"slots.{label}.generation", 4, q), _claim(f"slots.{label}.electrical_lanes_max", lanes, q)]
    rec = product(slots, [{"name": "all", "slots": [{"slot": "SLOT1"}, {"slot": "SLOT2"}, {"slot": "SLOT3"}]}],
                  pid="test-stampboard", claims=claims)
    rec["sources"] = [{"id": "doc", "url": "https://example.com/STAMPBOARD.pdf", "source_type": "manual",
                       "sha256": SHA}]
    return tmp_path / "archive", rec


def _statuses(cat):
    return {(rc.claim.field, str(rc.claim.value)): rc.effective for rv in cat.variants for rc in rv.claims}


def test_stamp_mode_resolves_exactly_like_the_archive(tmp_path):
    archive, rec = _setup(tmp_path)
    real = build_catalog([Product.model_validate(rec)], Archive(archive))
    stats = write_stamps(real, tmp_path / "evidence", Archive(archive), now="2026-12-02T00:00:00+00:00")
    assert stats["written"] == 1
    stamped = build_catalog([Product.model_validate(rec)], StampArchive(tmp_path / "evidence"))
    assert _statuses(stamped) == _statuses(real)
    assert ClaimStatus.source_supported in _statuses(stamped).values()
    # the stamp holds hashes only, never document text
    raw = (tmp_path / "evidence" / f"{SHA}.json").read_text()
    assert "PCIe" not in raw and "SLOT1" not in raw


def test_changed_quote_without_stamp_is_unverified_not_supported(tmp_path):
    archive, rec = _setup(tmp_path)
    write_stamps(build_catalog([Product.model_validate(rec)], Archive(archive)), tmp_path / "evidence", Archive(archive))
    bad = copy.deepcopy(rec)  # a PR edits a quote (and value) without the archive machine seeing it
    c = next(c for c in bad["variants"][0]["claims"] if c["field"] == "slots.SLOT2.electrical_lanes_max")
    c["quote"], c["value"] = "SLOT2 PCIe 4.0 x16", 16
    bad["variants"][0]["slots"][1]["electrical_lanes_max"] = 16
    cat = build_catalog([Product.model_validate(bad)], StampArchive(tmp_path / "evidence"))
    st = {rc.claim.field: rc.effective for rv in cat.variants for rc in rv.claims}
    assert st["slots.SLOT2.electrical_lanes_max"] == ClaimStatus.unverified
    assert st["slots.SLOT1.electrical_lanes_max"] == ClaimStatus.source_supported
    # public export publishes it as pending instead of failing
    data = export_catalog(cat, archive=StampArchive(tmp_path / "evidence"), allow_pending=True)
    assert data["counts"]["claims_pending_verification"] >= 1


def test_stamps_are_deterministic_and_pruned(tmp_path):
    archive, rec = _setup(tmp_path)
    cat = build_catalog([Product.model_validate(rec)], Archive(archive))
    ev = tmp_path / "evidence"
    write_stamps(cat, ev, Archive(archive), now="2026-12-01T00:00:00+00:00")
    again = write_stamps(cat, ev, Archive(archive), now="2026-12-02T00:00:00+00:00")
    assert again == {"written": 0, "unchanged": 1, "removed": 0}
    assert json.loads((ev / f"{SHA}.json").read_text())["verified_at"].startswith("2026-12-01")
    (ev / ("d" * 64 + ".json")).write_text("{}")  # stamp of a document no longer cited
    assert write_stamps(cat, ev, Archive(archive))["removed"] == 1


def test_stamp_for_another_document_version_does_not_count(tmp_path):
    archive, rec = _setup(tmp_path)
    write_stamps(build_catalog([Product.model_validate(rec)], Archive(archive)), tmp_path / "evidence", Archive(archive))
    newer = copy.deepcopy(rec)
    newer["sources"][0]["sha256"] = "e" * 64  # same URL, new document version, not stamped yet
    cat = build_catalog([Product.model_validate(newer)], StampArchive(tmp_path / "evidence"))
    assert ClaimStatus.source_supported not in _statuses(cat).values()


def test_text_only_archive_gives_no_stamp_and_old_stamps_prove_no_original(tmp_path):
    archive, rec = _setup(tmp_path, original=False)  # pages.json only: the cited document is not there
    cat = build_catalog([Product.model_validate(rec)], Archive(archive))
    ev = tmp_path / "evidence"
    assert write_stamps(cat, ev, Archive(archive))["written"] == 0 and not list(ev.glob("*.json"))
    # a stamp without `original_verified` (older format / hand-made) is no proof of the original
    (ev / f"{SHA}.json").write_text(json.dumps({"sha256": SHA, "url": "https://example.com/x.pdf", "quotes": []}))
    assert not StampArchive(ev).has_original(SHA)


def test_quote_the_archive_rejected_is_rejected_in_stamp_mode_too(tmp_path):
    """review 2026-12-05 #4: a quote not on its page was 'rejected' with the archive but 'pending' with stamps"""
    archive, rec = _setup(tmp_path)
    c = next(c for c in rec["variants"][0]["claims"] if c["field"] == "slots.SLOT2.generation")
    c["quote"] = "SLOT2 PCIe 5.0 x8"  # not in the document
    real = build_catalog([Product.model_validate(rec)], Archive(archive))
    write_stamps(real, tmp_path / "evidence", Archive(archive))
    stamped = build_catalog([Product.model_validate(rec)], StampArchive(tmp_path / "evidence"))
    assert _statuses(stamped) == _statuses(real)
    assert _statuses(stamped)[("slots.SLOT2.generation", "4")] == ClaimStatus.rejected
    raw = json.loads((tmp_path / "evidence" / f"{SHA}.json").read_text())
    assert len(raw["rejected"]) == 1 and "PCIe" not in json.dumps(raw)
    data = export_catalog(stamped, archive=StampArchive(tmp_path / "evidence"), allow_pending=True)
    assert data["counts"]["claims_pending_verification"] == 0


def test_factory_configurations_are_checked_like_claims(tmp_path):
    """review 2026-12-05 #6: unknown variant / source refs were accepted; SKU quotes were never checked"""
    from hwdb.validate import check_product
    archive, rec = _setup(tmp_path)
    rec["configurations"] = [
        {"part_number": "PN-OK", "variant": "rev-1", "source": "doc", "page": 2, "quote": "SLOT1 PCIe 4.0 x16"},
        {"part_number": "PN-BAD", "source": "doc", "page": 2, "quote": "SLOT9 PCIe 9.0 x99"},
        {"part_number": "PN-NOQ", "source": "doc"}]
    real = build_catalog([Product.model_validate(rec)], Archive(archive))
    assert not real.errors
    write_stamps(real, tmp_path / "evidence", Archive(archive))
    stamped = build_catalog([Product.model_validate(rec)], StampArchive(tmp_path / "evidence"))
    assert stamped.config_checks == real.config_checks
    data = export_catalog(stamped, archive=StampArchive(tmp_path / "evidence"), allow_pending=True)
    st = {c["part_number"]: c["status"] for c in data["products"][0]["record"]["configurations"]}
    assert st == {"PN-OK": "source_supported", "PN-BAD": "rejected", "PN-NOQ": "unverified"}
    for bad, msg in (({"variant": "nope"}, "unknown variant"), ({"source": "zz"}, "unknown source"),
                     ({"source": None}, "without a source")):
        r2 = copy.deepcopy(rec)
        r2["configurations"] = [dict(r2["configurations"][0], **bad)]
        assert any(msg in i.message and i.level == "error" for i in check_product(Product.model_validate(r2)))
    r3 = copy.deepcopy(rec)
    r3["configurations"].append(dict(r3["configurations"][0]))
    assert any("duplicate configuration" in i.message for i in check_product(Product.model_validate(r3)))
