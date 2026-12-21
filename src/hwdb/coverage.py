"""Coverage report: how far the data is from the publishing threshold (data/coverage.yaml).

A record counts as *detailed* when, in at least one variant, every field group that applies to its category is
filled with PROVEN values: a source-supported (quote found) or human-verified claim. A computed, inferred or
unchecked value (unverified) and an unknown field do not count (review 2026-12-05: "complete" overclaimed).
Exceptions, stated in the legend: the CPU count may be the guarded inference from a singular socket statement
or from CPU families that only exist for one-CPU systems;
what a product cannot have (applicability.py: soldered CPU, SoC, soldered memory, no card slot, DC input) is "not
applicable": neither filled nor missing (owner decision 2026-12-19);
channels per CPU may be derived from the CPU family's official spec (owner decision 2026-12-05); a SoC platform
(soldered CPU, proven chipset statement) needs no socket (owner decision 2026-12-06).
"""

from __future__ import annotations

import re
from collections import defaultdict
from pathlib import Path

import yaml

from .applicability import not_applicable
from .catalog import Catalog
from .evidence import QuoteResult
from .resolve import ResolvedVariant
from .schema import VERIFIED_STATUSES, Category

def _ok(rv: ResolvedVariant, *paths: str) -> bool:
    return all(rv.status(p) in VERIFIED_STATUSES for p in paths)


def _any_ok(rv: ResolvedVariant, prefix: str) -> bool:
    return any(rc.effective in VERIFIED_STATUSES and (rc.claim.field == prefix or rc.claim.field.startswith(prefix + "."))
               for rc in rv.claims)


def _pcie(rv: ResolvedVariant) -> bool:
    v = rv.variant
    return bool(v.topologies) and any(s.electrical_lanes_max and s.generation
                                      and _ok(rv, f"slots.{s.label}.electrical_lanes_max", f"slots.{s.label}.generation")
                                      for s in v.slots)


FAMILY_DERIVED = "inferred, derived from the CPU family"


def _channels(rv: ResolvedVariant) -> bool:
    """proven, or (owner decision 2026-12-05) derived from the CPU family's official spec: the guarded draft rule
    (1-3 DIMMs on every channel) with the CPU vendor's quote found in its document and the same value"""
    if _ok(rv, "memory.channels_per_cpu"):
        return True
    value = rv.variant.memory.channels_per_cpu
    return value is not None and any(
        rc.claim.field == "memory.channels_per_cpu" and (rc.claim.note or "").startswith(FAMILY_DERIVED)
        and rc.quote_check == QuoteResult.ok and rc.claim.value == value for rc in rv.claims)


def _memory(rv: ResolvedVariant) -> bool:
    m = rv.variant.memory
    return m.ecc is not None and _channels(rv) and _ok(rv, "memory.type", "memory.max_capacity_gib", "memory.ecc") \
        and (_ok(rv, "memory.dimm_slots") or "memory.dimm_slots" in not_applicable(rv))


def _soc(rv: ResolvedVariant) -> bool:
    """owner decision 2026-12-06: a soldered CPU on a SoC platform has no socket ("the SoC itself"); the proven
    chipset statement ("Intel SoC (System on Chip) platform") stands for it"""
    c = rv.variant.chipset or ""
    return bool(re.search(r"\bsoc\b|system on (?:a )?chip", c, re.I)) and _ok(rv, "chipset")


def _cpu(rv: ResolvedVariant) -> bool:
    v = rv.variant
    soldered = "socket" in not_applicable(rv)
    # two soldered CPUs exist (NVIDIA Grace superchip): there the count stays a field to fill
    one = soldered and not any("Grace" in f.family for f in v.cpu_support)
    return bool((v.cpu_socket_count or one) and (v.cpu_support or v.cpu_options)) \
        and (_ok(rv, "socket") or _soc(rv) or soldered) \
        and (_any_ok(rv, "cpu_support") or _any_ok(rv, "cpu_options"))


def _chipset(rv: ResolvedVariant) -> bool:
    return _ok(rv, "chipset")


def _storage(rv: ResolvedVariant) -> bool:
    return bool(rv.variant.storage) and _any_ok(rv, "storage")


def _chassis(rv: ResolvedVariant) -> bool:
    return _ok(rv, "form_factor", "dimensions_mm")


def _power(rv: ResolvedVariant) -> bool:
    return _ok(rv, "power.max_psu_w") or _any_ok(rv, "power.psu_watts") or _any_ok(rv, "psu_options")


GROUPS = {"pcie": _pcie, "memory": _memory, "cpu": _cpu, "chipset": _chipset, "storage": _storage,
          "chassis": _chassis, "power": _power}
BOARD_GROUPS = ("pcie", "memory", "cpu", "chipset", "storage")  # a bare motherboard has no chassis / PSU


def groups_for(category: Category) -> tuple[str, ...]:
    return BOARD_GROUPS if category == Category.motherboard else tuple(GROUPS)


# a whole group does not apply when this field does not; socket and DIMM slots are only parts of their group
GROUP_FIELD = {"pcie": "slots", "chipset": "chipset", "power": "power.max_psu_w"}


def group_states(rv: ResolvedVariant) -> dict[str, bool | None]:
    """per field group of the category: True = filled, False = missing, None = not applicable to this product"""
    na = not_applicable(rv)
    return {g: True if GROUPS[g](rv) else None if GROUP_FIELD.get(g) in na else False
            for g in groups_for(rv.product.category)}


def report(cat: Catalog, target: dict, draft_ids: set[str] | frozenset = frozenset()) -> dict:
    """draft_ids: records that are automatic drafts (everything else was reviewed by a human: hand-written or
    approved in the review editor)"""
    vendors = list(target.get("vendors", []))
    need = int(target.get("min_detailed", 50))
    rows: dict[str, dict] = defaultdict(lambda: {"records": 0, "detailed": 0, "reviewed": 0, **{g: 0 for g in GROUPS},
                                                 **{f"{g}_of": 0 for g in GROUPS}})
    resolved: dict[int, list[ResolvedVariant]] = defaultdict(list)
    for rv in cat.variants:
        resolved[id(rv.product)].append(rv)
    for p in cat.products:
        r = rows[p.manufacturer]
        r["records"] += 1
        r["reviewed"] += p.id not in draft_ids
        gs = groups_for(p.category)
        rvs = resolved.get(id(p), [])
        states = [group_states(rv) for rv in rvs]
        for g in gs:
            if states and all(s[g] is None for s in states):
                continue  # the product cannot have it: neither filled nor missing
            r[f"{g}_of"] += 1
            r[g] += any(s[g] for s in states)
        r["detailed"] += any(all(x is not False for x in s.values()) for s in states)
    out = []
    for name in vendors + sorted(set(rows) - set(vendors)):
        r = dict(rows[name]) if name in rows else {"records": 0, "detailed": 0, "reviewed": 0}
        out.append({"vendor": name, "target": name in vendors, "ok": r["detailed"] >= need, **r})
    ready = all(o["ok"] for o in out if o["target"])
    return {"min_detailed": need, "ready": ready, "vendors": out}


def load_target(path: Path) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def format_report(rep: dict) -> str:
    def pct(r, g):
        of = r.get(f"{g}_of", 0)
        return f"{100 * r.get(g, 0) // of:>3}%" if of else "   -"
    head = f"{'vendor':<12} {'records':>7} {'detailed':>8}  " + " ".join(f"{g:>7}" for g in GROUPS)
    lines = [head, "-" * len(head)]
    for r in rep["vendors"]:
        mark = "OK " if r["ok"] else ("   " if r["target"] else " + ")
        lines.append(f"{r['vendor']:<12} {r['records']:>7} {r['detailed']:>8}  "
                     + " ".join(f"{pct(r, g):>7}" for g in GROUPS) + f"  {mark}")
    lines.append(f"\nthreshold: {rep['min_detailed']} detailed records per target vendor -> "
                 + ("READY to publish" if rep["ready"] else "NOT ready"))
    lines.append("detailed = every applicable group PROVEN in one variant (quote found or human-verified; computed /"
                 " inferred / unchecked values do not count, except an inferred CPU count of 1 and channels per CPU from the"
                 " CPU family's official spec); what a product provably cannot have (soldered CPU, SoC, no card slot,"
                 " DC input) is left out of the count\n"
                 "groups: boards pcie, memory (incl. ECC), cpu, chipset, storage; systems + chassis, power; '+' = vendor not in target list")
    return "\n".join(lines)


# --- README status table (owner request 2026-12-10): per vendor, three bars, with the date --------------------
README_START, README_END = "<!-- coverage:start -->", "<!-- coverage:end -->"
NAMES = {"dell": "Dell", "hp": "HP", "hpe": "HPE", "lenovo": "Lenovo", "fujitsu": "Fujitsu", "supermicro": "Supermicro",
         "asus": "ASUS", "gigabyte": "GIGABYTE", "asrock-rack": "ASRock Rack", "msi": "MSI", "tyan": "TYAN"}
TEXT = {
    "en": {"head": ("Vendor", "Records", "Coverage", "Filled", "Reviewed"),
           "asof": "As of {date}.",
           "legend": "*Coverage*: detailed records against the target of {need} per vendor. *Filled*: "
                     "share of the field groups (PCIe, memory, CPU, chipset, storage; for systems also chassis and "
                     "power) proven by a quote found in the document or by human review; what a product cannot "
                     "have (e.g. a socket when the CPU is soldered on) is not counted. *Reviewed*: records "
                     "checked field by field by the maintainer; the rest are automatic drafts."},
    "de": {"head": ("Hersteller", "Datensätze", "Abdeckung", "Ausgefüllt", "Geprüft"),
           "asof": "Stand: {date}.",
           "legend": "*Abdeckung*: detaillierte Datensätze gemessen am Ziel von {need} je "
                     "Hersteller. *Ausgefüllt*: Anteil der Feldgruppen (PCIe, Speicher, CPU, Chipsatz, Laufwerke; "
                     "bei Systemen auch Gehäuse und Stromversorgung), die durch ein im Dokument gefundenes Zitat "
                     "oder eine manuelle Prüfung belegt sind; was ein Produkt nicht haben kann (z. B. ein Sockel "
                     "bei verlöteter CPU), zählt nicht mit. *Geprüft*: vom Maintainer Feld für Feld geprüfte "
                     "Datensätze; der Rest sind automatische Entwürfe."},
    "hu": {"head": ("Gyártó", "Rekord", "Lefedettség", "Kitöltöttség", "Ellenőrizve"),
           "asof": "Állapot: {date}.",
           "legend": "*Lefedettség*: részletes rekordok a gyártónkénti {need} darabos célhoz mérve. "
                     "*Kitöltöttség*: a mezőcsoportok (PCIe, memória, CPU, chipset, tárolók; rendszereknél a ház "
                     "és a tápellátás is) hányadát igazolja a dokumentumban megtalált idézet vagy emberi "
                     "ellenőrzés; ami egy terméknél eleve nem létezhet (pl. foglalat forrasztott CPU-nál), az nem "
                     "számít bele. *Ellenőrizve*: a karbantartó által mezőnként ellenőrzött rekordok; a többi "
                     "automatikus vázlat."},
}


def _bar(part: int, whole: int, width: int = 10) -> str:
    p = min(100, round(100 * part / whole)) if whole else 0
    n = round(width * p / 100)
    return f"`{'█' * n}{'░' * (width - n)}` {p}%"


def readme_table(rep: dict, lang: str, date: str) -> str:
    t = TEXT[lang]
    rows = [r for r in rep["vendors"] if r["records"]]
    lines = [t["asof"].format(date=date), "", "| " + " | ".join(t["head"]) + " |", "|---|--:|---|---|---|"]
    for r in rows:
        filled = sum(r.get(g, 0) for g in GROUPS)
        of = sum(r.get(f"{g}_of", 0) for g in GROUPS)
        lines.append(f"| {NAMES.get(r['vendor'], r['vendor'])} | {r['records']} | {_bar(r['detailed'], rep['min_detailed'])}"
                     f" | {_bar(filled, of)} | {_bar(r['reviewed'], r['records'])} |")
    lines += ["", t["legend"].format(need=rep["min_detailed"])]
    return "\n".join(lines)


def update_readme(path: Path, rep: dict, lang: str, date: str) -> bool:
    """replace the block between the coverage markers; False when the file has no markers"""
    text = path.read_text(encoding="utf-8")
    a, b = text.find(README_START), text.find(README_END)
    if a < 0 or b < a:
        return False
    new = text[:a + len(README_START)] + "\n" + readme_table(rep, lang, date) + "\n" + text[b:]
    if new != text:
        path.write_text(new, encoding="utf-8")
    return True
