"""Write verification stamps (data/evidence/<sha256>.json) from the real document archive.

Run where the archive is (VPS or a maintainer machine). Quotes that the archive check found on
their stated page are stamped as verified; quotes it did NOT find there are stamped as rejected
(so a public build shows the same verdict as the archive, not "pending"). Output is deterministic: a stamp file changes only when
its set of verified quotes changes (verified_at is kept otherwise), stamps of documents no
longer cited are removed. No document text is written.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

from .catalog import Catalog
from .evidence import Archive, QuoteResult, quote_key


def collect(cat: Catalog, archive: Archive) -> dict[str, dict]:
    """sha256 -> {"url": first cited URL, "quotes": quote keys verified 'ok', "rejected": keys checked, not found}.
    Only documents whose ORIGINAL is in the archive and hashes to its key are stamped: extracted
    text alone (pages.json) never proves that the cited document exists."""
    out: dict[str, dict] = {}
    orig: dict[str, bool] = {}
    for rv in cat.variants:
        srcs = {s.id: s for s in rv.product.sources}
        for rc in rv.claims:
            c = rc.claim
            if rc.quote_check not in (QuoteResult.ok, QuoteResult.not_found) or c.source not in srcs \
                    or not srcs[c.source].sha256:
                continue
            s = srcs[c.source]
            if s.sha256 not in orig:
                orig[s.sha256] = archive.has_original(s.sha256)
            if not orig[s.sha256]:
                continue
            e = out.setdefault(s.sha256, {"url": str(s.url), "quotes": set(), "rejected": set()})
            e["quotes" if rc.quote_check == QuoteResult.ok else "rejected"].add(quote_key(c.page, c.quote))
    for p in cat.products:  # factory configurations carry quotes too
        srcs = {s.id: s for s in p.sources}
        for c in p.configurations:
            qr = cat.config_checks.get((p.id, c.part_number))
            s = srcs.get(c.source)
            if qr not in (QuoteResult.ok, QuoteResult.not_found) or s is None or not s.sha256:
                continue
            if s.sha256 not in orig:
                orig[s.sha256] = archive.has_original(s.sha256)
            if orig[s.sha256]:
                e = out.setdefault(s.sha256, {"url": str(s.url), "quotes": set(), "rejected": set()})
                e["quotes" if qr == QuoteResult.ok else "rejected"].add(quote_key(c.page, c.quote))
    for e in out.values():
        e["rejected"] -= e["quotes"]  # the same quote cited correctly elsewhere stays verified
    return out


def write_stamps(cat: Catalog, out_dir: Path, archive: Archive, *, now: str | None = None) -> dict[str, int]:
    now = now or datetime.now(UTC).isoformat(timespec="seconds")
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    stats = {"written": 0, "unchanged": 0, "removed": 0}
    if not isinstance(archive, Archive):
        raise TypeError("stamps are written from the real document archive only")
    want = collect(cat, archive)
    for sha, e in sorted(want.items()):
        path = out_dir / f"{sha}.json"
        quotes, rejected = sorted(e["quotes"]), sorted(e["rejected"])
        old = json.loads(path.read_text("utf-8")) if path.is_file() else None
        if old and old.get("quotes") == quotes and old.get("rejected", []) == rejected and old.get("url") == e["url"] \
                and old.get("original_verified") is True:
            stats["unchanged"] += 1
            continue
        rec = {"sha256": sha, "url": e["url"], "verified_at": now, "original_verified": True, "quotes": quotes}
        if rejected:
            rec["rejected"] = rejected
        tmp = path.with_name(f".{path.name}.tmp")
        tmp.write_text(json.dumps(rec, indent=1) + "\n", "utf-8")
        tmp.replace(path)
        stats["written"] += 1
    for path in out_dir.glob("*.json"):
        if path.stem not in want:
            path.unlink()
            stats["removed"] += 1
    return stats
