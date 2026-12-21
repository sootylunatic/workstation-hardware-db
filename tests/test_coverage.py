"""Coverage report: per-vendor detailed records vs. the publishing threshold."""

from __future__ import annotations

from conftest import auto_claims, hv, product, slot
from hwdb.catalog import build_catalog
from hwdb.coverage import format_report, report
from hwdb.evidence import Archive
from hwdb.schema import Product

TOPO = [{"name": "all", "slots": [{"slot": "SLOT1"}]}]
FULL = dict(socket="SP3", chipset="SoC", cpu_support=[{"family": "EPYC 7003", "pcie_gen": 4}],
            memory={"type": "DDR4", "dimm_slots": 8, "channels_per_cpu": 8, "max_capacity_gib": 2048, "ecc": True},
            storage=[{"kind": "m2", "label": "M2_1", "count": 1}])
PROVEN = [hv("socket", "SP3"), hv("cpu_support.EPYC 7003", True),
          hv("memory.type", "DDR4"), hv("memory.dimm_slots", 8), hv("memory.channels_per_cpu", 8),
          hv("memory.max_capacity_gib", 2048), hv("memory.ecc", True), hv("storage.M2_1.count", 1)]


def _proven(pid, extra=(), **kw):
    rec = product([slot("SLOT1", 4, 16)], TOPO, pid=pid, **kw)
    v = rec["variants"][0]
    v["claims"] = auto_claims(v) + [hv("socket", v["socket"]) if c["field"] == "socket" else c
                                    for c in PROVEN + list(extra)]
    return rec


def _cat(*records):
    return build_catalog([Product.model_validate(r) for r in records], Archive(None), allow_synthetic=True)


def test_board_is_detailed_only_with_every_board_group():
    full = _proven("test-full", **FULL)
    thin = product([slot("SLOT1", 4, 16)], TOPO, pid="test-thin")
    rep = report(_cat(full, thin), {"vendors": ["test-vendor", "nobody"], "min_detailed": 1})
    v = {r["vendor"]: r for r in rep["vendors"]}
    assert v["test-vendor"]["records"] == 2 and v["test-vendor"]["detailed"] == 1
    assert v["test-vendor"]["ok"] and not v["nobody"]["ok"]
    assert rep["ready"] is False  # a target vendor without data blocks publishing
    assert "NOT ready" in format_report(rep)


def test_system_also_needs_chassis_and_power():
    ws = _proven("test-ws", **FULL)
    ws["category"] = "workstation"
    assert report(_cat(ws), {"vendors": ["test-vendor"], "min_detailed": 1})["vendors"][0]["detailed"] == 0
    ws["variants"][0].update(form_factor="Tower", dimensions_mm="400 x 200 x 450", power={"max_psu_w": 1400})
    ws["variants"][0]["claims"] += [hv("form_factor", "Tower"), hv("dimensions_mm", "400 x 200 x 450"),
                                    hv("power.max_psu_w", 1400)]
    assert report(_cat(ws), {"vendors": ["test-vendor"], "min_detailed": 1})["ready"] is True


def test_computed_or_unknown_values_are_not_coverage():
    """review 2026-12-05 #5: a board with unknown chipset / ECC and a computed (unverified) max memory was 'complete'"""
    t = {"vendors": ["test-vendor"], "min_detailed": 1}
    intel = dict(FULL, socket="LGA4677", cpu_support=[{"family": "Xeon 6700", "pcie_gen": 5}], chipset=None)
    rec = _proven("test-intel", **intel)
    rec["variants"][0]["claims"] = [c for c in rec["variants"][0]["claims"] if c["field"] != "cpu_support.EPYC 7003"] + \
        [hv("cpu_support.Xeon 6700", True)]
    row = report(_cat(rec), t)["vendors"][0]
    assert row["chipset"] == 0 and row["detailed"] == 0  # Intel platform: chipset required, unknown
    rec["variants"][0]["chipset"] = "C741"
    rec["variants"][0]["claims"].append(hv("chipset", "C741"))
    assert report(_cat(rec), t)["vendors"][0]["detailed"] == 1
    for field in ("memory.max_capacity_gib", "memory.ecc"):  # computed / unchecked instead of proven
        r2 = _proven("test-x", **intel)
        r2["variants"][0]["chipset"] = "C741"
        r2["variants"][0]["claims"] = [dict(c, status="unverified", reviewed_by=None) if c["field"] == field else c
                                       for c in r2["variants"][0]["claims"] + [hv("chipset", "C741")]
                                       if c["field"] != "cpu_support.EPYC 7003"] + [hv("cpu_support.Xeon 6700", True)]
        row = report(_cat(r2), t)["vendors"][0]
        assert row["memory"] == 0 and row["detailed"] == 0, field
    row = report(_cat(_proven("test-epyc", **FULL)), t)["vendors"][0]
    assert row["chipset_of"] == 0 and row["detailed"] == 1  # SoC: not applicable, neither filled nor missing


def test_load_dirs_does_not_load_a_nested_draft_dir_twice(tmp_path):
    """`hwdb coverage data --drafts data/drafts`: data/drafts is inside data/ -> loaded once, as drafts."""
    import yaml
    from hwdb.catalog import load_dirs
    (tmp_path / "products").mkdir()
    (tmp_path / "drafts").mkdir()
    old = product([slot("SLOT1", 4, 16)], TOPO, pid="test-a")
    (tmp_path / "products" / "test-a.yaml").write_text(yaml.safe_dump(old))
    (tmp_path / "drafts" / "test-b.yaml").write_text(yaml.safe_dump(product([slot("SLOT1", 4, 16)], TOPO, pid="test-b")))
    cat = load_dirs([tmp_path, tmp_path / "drafts"], None)
    msgs = [i.message for i in cat.issues]
    assert msgs.count("synthetic fixture found in live data; refused") == 2  # each file read exactly once
    assert not any("shadowed" in m for m in msgs)  # before the fix: drafts/test-b.yaml loaded twice


def test_family_derived_channels_count_when_the_cpu_quote_is_found(tmp_path):
    """owner decision 2026-12-05: channels per CPU derived from the CPU family's official spec count for coverage"""
    import hashlib, json as _j
    orig = b"%PDF SYNTHETIC CPU DATASHEET"
    sha = hashlib.sha256(orig).hexdigest()
    d = tmp_path / sha
    d.mkdir()
    (d / "original.pdf").write_bytes(orig)
    (d / "pages.json").write_text(_j.dumps(["Memory: 8 channels DDR4 per processor"]))
    t = {"vendors": ["test-vendor"], "min_detailed": 1}
    def rec(quote):
        r = _proven("test-derived", **FULL)
        v = r["variants"][0]
        v["claims"] = [c for c in v["claims"] if c["field"] != "memory.channels_per_cpu"] + [
            {"field": "memory.channels_per_cpu", "value": 8, "status": "unverified", "method": "parser",
             "source": "cpu", "page": 1, "quote": quote,
             "note": "inferred, derived from the CPU family (EPYC 7003): 8 channels per CPU (CPU vendor)"}]
        r["sources"] = [{"id": "cpu", "url": "https://example.com/cpu.pdf", "source_type": "datasheet", "sha256": sha}]
        return r
    cat = build_catalog([Product.model_validate(rec("8 channels DDR4 per processor"))], Archive(tmp_path),
                        allow_synthetic=True)
    assert report(cat, t)["vendors"][0]["memory"] == 1
    bad = build_catalog([Product.model_validate(rec("12 channels DDR5 per processor"))], Archive(tmp_path),
                        allow_synthetic=True)
    assert report(bad, t)["vendors"][0]["memory"] == 0  # quote not in the CPU document: does not count


def test_soc_platform_needs_no_socket():
    """owner decision 2026-12-06: soldered CPU (SoC platform) -> no socket required"""
    t = {"vendors": ["test-vendor"], "min_detailed": 1}
    rec = _proven("test-soc", **dict(FULL, socket=None, chipset="Intel SoC (System on Chip) platform"))
    v = rec["variants"][0]
    v["claims"] = [c for c in v["claims"] if c["field"] != "socket"]
    assert report(_cat(rec), t)["vendors"][0]["cpu"] == 0  # chipset not proven yet
    v["claims"].append(hv("chipset", "Intel SoC (System on Chip) platform"))
    assert report(_cat(rec), t)["vendors"][0]["cpu"] == 1


def test_readme_status_table_per_language_between_the_markers(tmp_path):
    from hwdb.coverage import readme_table, update_readme
    rep = {"min_detailed": 50, "vendors": [
        {"vendor": "dell", "records": 100, "detailed": 25, "reviewed": 10, "pcie": 30, "pcie_of": 100,
         "memory": 70, "memory_of": 100},
        {"vendor": "tyan", "records": 0, "detailed": 0, "reviewed": 0}]}  # no records: no row
    t = readme_table(rep, "hu", "2026-12-10")
    assert t.startswith("Állapot: 2026-12-10.")
    assert "| Dell | 100 | `█████░░░░░` 50% | `█████░░░░░` 50% | `█░░░░░░░░░` 10% |" in t
    assert "TYAN" not in t
    f = tmp_path / "README.md"
    f.write_text("intro\n<!-- coverage:start -->\nOUTDATED\n<!-- coverage:end -->\nrest\n", encoding="utf-8")
    assert update_readme(f, rep, "en", "2026-12-10")
    s = f.read_text(encoding="utf-8")
    assert "OUTDATED" not in s and s.startswith("intro\n") and s.endswith("<!-- coverage:end -->\nrest\n")
    assert "As of 2026-12-10." in s
    g = tmp_path / "plain.md"
    g.write_text("no markers\n", encoding="utf-8")
    assert not update_readme(g, rep, "en", "2026-12-10")
