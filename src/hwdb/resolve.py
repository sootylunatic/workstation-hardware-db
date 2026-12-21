"""Compute effective claim statuses and per-field verification status.

Rules (see docs/validation.md):

* ``source_supported`` survives only if the quote is found in the archived
  document on the stated page. Quote absent -> ``rejected``; document not in the
  local archive -> ``unverified`` (cannot be checked, so it cannot count as proof).
* Field status, given the canonical value V:
    - V is None                                             -> unknown
    - a human_verified claim supports V                     -> human_verified
      (other, disagreeing claims stay on record and are reported for review)
    - any verified claim (or explicit 'conflicting' claim) disagrees with V
                                                            -> conflicting
    - a source_supported claim supports V                   -> source_supported
    - otherwise                                             -> unverified
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any

from .evidence import Archive, QuoteResult
import re

from .paths import FINGERPRINT_RE, PathError, get_value, states_absence
from .schema import VERIFIED_STATUSES, Claim, ClaimStatus, Product, Variant


def _same(a: Any, b: Any) -> bool:
    return json.dumps(a, sort_keys=True, default=str) == json.dumps(b, sort_keys=True, default=str)


@dataclass(frozen=True)
class Issue:
    level: str  # "error" (record invalid) | "review" (human attention needed)
    product_id: str
    variant_id: str | None
    message: str
    field: str | None = None


@dataclass
class ResolvedClaim:
    claim: Claim
    effective: ClaimStatus
    quote_check: QuoteResult | None = None


@dataclass
class ResolvedVariant:
    product: Product
    variant: Variant
    claims: list[ResolvedClaim]
    issues: list[Issue] = field(default_factory=list)

    def status(self, path: str) -> ClaimStatus:
        try:
            value = get_value(self.variant, path)
        except PathError:
            return ClaimStatus.unknown
        return field_status([c for c in self.claims if c.claim.field == path], value)

    def is_verified(self, path: str) -> bool:
        return self.status(path) in VERIFIED_STATUSES


def field_status(claims: list[ResolvedClaim], value: Any) -> ClaimStatus:
    if value is None:
        return ClaimStatus.unknown
    live = [c for c in claims if c.effective != ClaimStatus.rejected]
    if any(c.effective == ClaimStatus.human_verified and _same(c.claim.value, value) for c in live):
        return ClaimStatus.human_verified
    if any(
        c.effective == ClaimStatus.conflicting
        or (c.effective in VERIFIED_STATUSES and not _same(c.claim.value, value))
        for c in live
    ):
        return ClaimStatus.conflicting
    if any(c.effective == ClaimStatus.source_supported and _same(c.claim.value, value) for c in live):
        return ClaimStatus.source_supported
    return ClaimStatus.unverified


def resolve_variant(product: Product, variant: Variant, archive: Archive) -> ResolvedVariant:
    sources = {s.id: s for s in product.sources}
    out = ResolvedVariant(product, variant, [])

    def issue(level: str, msg: str, fld: str | None = None) -> None:
        out.issues.append(Issue(level, product.id, variant.id, msg, fld))

    for c in variant.claims:
        try:
            if not states_absence(variant, c.field, c.value):
                get_value(variant, c.field)
        except PathError:
            issue("error", f"claim points at unknown field path {c.field!r}", c.field)
            out.claims.append(ResolvedClaim(c, ClaimStatus.rejected))
            continue
        if re.fullmatch(r"topologies\.[^.]+", c.field) and not (
            isinstance(c.value, str) and re.fullmatch(FINGERPRINT_RE, c.value)
        ):
            issue("error", "topology claim value must be its fingerprint (run 'hwdb review')", c.field)
            out.claims.append(ResolvedClaim(c, ClaimStatus.rejected))
            continue
        if c.source is not None and c.source not in sources:
            issue("error", f"claim cites unknown source {c.source!r}", c.field)
            out.claims.append(ResolvedClaim(c, ClaimStatus.rejected))
            continue

        effective = c.status
        qr = None
        if c.status == ClaimStatus.source_supported:
            chk = archive.check(sources[c.source].sha256, c.quote, c.page)
            qr = chk.result
            if qr == QuoteResult.not_found:
                effective = ClaimStatus.rejected
                where = f" (found on page(s) {list(chk.found_pages)})" if chk.found_pages else ""
                issue("review", f"quote not found on stated page{where}; claim rejected", c.field)
            elif qr == QuoteResult.document_missing:
                effective = ClaimStatus.unverified
                issue("review", f"source {c.source!r} not in local archive; quote unchecked", c.field)
        elif c.status == ClaimStatus.unverified and c.quote and c.source in sources:
            # an inference with a quote (e.g. CPU-family channels): the quote is checked and recorded, the status
            # stays unverified; coverage may accept named, guarded inferences whose quote is found
            qr = archive.check(sources[c.source].sha256, c.quote, c.page).result
        out.claims.append(ResolvedClaim(c, effective, qr))

    for path in sorted({c.field for c in variant.claims}):
        st = out.status(path)
        if st == ClaimStatus.conflicting:
            msg = ("topology changed after it was verified (fingerprint mismatch); re-review"
                   if re.fullmatch(r"topologies\.[^.]+", path) else "conflicting claims for this field")
            issue("review", msg, path)
        elif st == ClaimStatus.human_verified:
            others = [
                rc for rc in out.claims
                if rc.claim.field == path and rc.effective == ClaimStatus.source_supported
                and not _same(rc.claim.value, get_value(variant, path))
            ]
            if others:
                issue("review", "human-verified value overrides a disagreeing source claim (kept on record)", path)
    for t in variant.topologies:
        path = f"topologies.{t.name}"
        if not out.is_verified(path):
            issue("review", f"topology '{t.name}' not verified ({out.status(path).value}); "
                            "strict search cannot match it until a human verifies it", path)
    return out
