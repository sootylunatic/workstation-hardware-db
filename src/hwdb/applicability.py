"""Which fields a product cannot have at all ("not applicable"), so that they are not counted as missing.

Owner decision 2026-12-19: three states instead of two - filled / not applicable / missing. "Not applicable" always
needs a proof, an empty field alone is never one:

* soldered CPU: every processor of the record is a mobile / embedded part that exists only as a BGA package
  -> no socket (and no socket count) to state;
* SoC: the chipset functions sit in the processor package -> no separate chipset;
* soldered memory: the memory type is a proven LPDDR type and no module type is named -> no DIMM slots;
* `field_states: none` with a claim (value null) whose quote was found, or decided by the reviewer:
  `slots` (a closed list of expansion slots without a PCIe card slot), `power.max_psu_w` (DC input, no power supply).
"""

from __future__ import annotations

import re

from .resolve import ResolvedVariant
from .schema import VERIFIED_STATUSES

# CPU families that exist only soldered (BGA) / only as SoC. EPYC 4004 / 4005 are AM5 parts on chipset boards.
SOLDERED_FAMILY = re.compile(r"^(?:Xeon D\b|Xeon 6 SoC|Xeon E3-1500 v5|Atom (?:C[23]000|P5000|X6000|X7000)|NVIDIA Grace|"
                             r"EPYC Embedded 3000)")
SOC_FAMILY = re.compile(r"^(?:EPYC (?!4\d{3}\b)|Ampere|Altra|Xeon D\b|Xeon 6 SoC|Atom (?:C[23]000|P5000|X6000|X7000)|"
                        r"NVIDIA Grace|Grace)")
# families that name a whole generation, desktop and mobile parts alike: the processor models decide
MIXED_FAMILY = re.compile(r"^(?:Core|Ryzen|Athlon|Atom|Celeron|Pentium|Processor)\b")


def cpu_package(name: str) -> tuple[bool, bool]:
    """(soldered, SoC) of a processor model by the vendor's suffix rules; (False, False) when not certain"""
    n = re.sub(r"[®™]|\b(?:intel|amd|processor|twl)\b", " ", name, flags=re.I)
    n = re.sub(r"\s+", " ", n).strip(" -").lower()
    no, yes, bga = (False, False), (True, True), (True, False)
    if re.search(r"\bjetson\b|\bsnapdragon\b", n):
        return yes
    if (m := re.search(r"\bcore ultra x?[3579][ -](\d{3})([a-z]*)\b", n)):  # 165UL / 165HL: LGA1851 parts
        return yes if m.group(2) in ("u", "h", "v") else bga if m.group(2) == "hx" else no
    if (m := re.search(r"\bi[3579][ -](\d{4,5})(g\d|gre|g\de)\b", n)) and m.group(1)[0] == "1":  # i5-1145G7E
        return yes
    if (m := re.search(r"\bi[3579][ -](\d{4,5})([a-z]+)\b", n)):  # 1365UL / 13700HL: LGA1700 parts
        num, suf = m.group(1), m.group(2)
        gen = int(num[:2]) if num[0] == "1" else int(num[0])
        if suf in ("u", "ue", "y", "ure"):
            return yes if gen >= 4 else no
        if suf in ("p", "pe", "pre"):
            return yes if gen >= 12 else no
        if suf in ("h", "he", "hre", "hk", "hq"):
            return yes if gen >= 12 else bga if gen >= 5 or suf == "hq" and gen == 4 else no
        return bga if suf == "hx" else no
    if re.search(r"\bcore [3579][ -]\d{3}(?:u|h)\b", n):
        return yes
    if re.search(r"(?:^|i3-| )n(?:\d{2}|\d{3})$", n) and "atom" not in n:  # N97, N150, Core i3-N305
        return yes
    if re.search(r"\b(?:celeron|pentium)\b.*\b[jn]\d{4}\b", n) or re.search(r"\b(?:celeron|pentium)\b.* [3-7]\d{3}ue?\b", n) \
            or re.search(r"\bceleron (?:6305|7305)e?\b|\bpentium gold (?:7505|8505)\b", n):
        return yes
    if re.search(r"\batom (?:x[567]|c[23]\d{3}|p5\d{3}|e39\d\d)", n):
        return yes
    if re.search(r"\bryzen\b.*\b[vr][123]\d{3}[a-z]*\b", n):  # Ryzen Embedded V1605B, R2314
        return yes
    if (m := re.search(r"\bryzen ai (?:max\+? (?:pro )?)?(?:[3579] )?(?:hx )?(?:pro )?(\d{3})([a-z]*)\b", n)):
        return no if m.group(2) else yes  # 450G / 440GE: AM5
    if re.search(r"\bryzen [3579] (?:pro )?2\d{2}$", n):  # Ryzen 200 series: mobile only
        return yes
    if re.search(r"\b(?:ryzen|athlon)\b.*\b\d{4}(?:u|h|hs|hx)\b", n):
        return yes
    return no


def _packages(rv: ResolvedVariant) -> tuple[bool, bool]:
    v = rv.variant
    fams = [f.family for f in v.cpu_support]
    if v.cpu_options:
        ok = any(rv.status(f"cpu_options.{o.label}") in VERIFIED_STATUSES for o in v.cpu_options)
        pk = [cpu_package(o.name) for o in v.cpu_options]
        # a family outside the mixed ones (Xeon Scalable, Threadripper ...) must be soldered / SoC itself
        return (ok and all(p[0] for p in pk) and all(MIXED_FAMILY.match(f) or SOLDERED_FAMILY.match(f) for f in fams),
                ok and all(p[1] for p in pk) and all(MIXED_FAMILY.match(f) or SOC_FAMILY.match(f) for f in fams))
    return (bool(fams) and all(SOLDERED_FAMILY.match(f) for f in fams), bool(fams) and all(SOC_FAMILY.match(f) for f in fams))


def stated_none(rv: ResolvedVariant, path: str) -> bool:
    """the field is officially absent: state "none" + a checked quote, or the reviewer's decision"""
    if rv.variant.field_states.get(path) != "none":
        return False
    return rv.product.approved_at is not None or any(
        rc.claim.field == path and rc.claim.value is None and rc.effective in VERIFIED_STATUSES for rc in rv.claims)


def not_applicable(rv: ResolvedVariant) -> dict[str, str]:
    """{field: reason} of the fields this variant cannot have; a proven value is never in it"""
    v, out = rv.variant, {}
    soldered, soc = _packages(rv)
    if v.socket is None and (soldered or stated_none(rv, "socket")):
        out["socket"] = "soldered_cpu"
    if (soc and rv.status("chipset") not in VERIFIED_STATUSES) or (v.chipset is None and stated_none(rv, "chipset")):
        out["chipset"] = "soc"
    m = v.memory
    if m.dimm_slots is None and (stated_none(rv, "memory.dimm_slots") or (
            (m.type or "").startswith("LPDDR") and set(m.supported_module_types) <= {"soldered"}
            and rv.status("memory.type") in VERIFIED_STATUSES)):
        out["memory.dimm_slots"] = "soldered_memory"
    if not v.slots and stated_none(rv, "slots"):
        out["slots"] = "no_card_slot"
    if v.power.max_psu_w is None and not v.power.psu_watts and not v.psu_options and stated_none(rv, "power.max_psu_w"):
        out["power.max_psu_w"] = "dc_input"
    return out
