"""Quote verification against the local document archive.

Archive layout (outside git, rebuilt by fetching each source's URL)::

    <archive_root>/<sha256>/original.<ext>
    <archive_root>/<sha256>/pages.json      # ["page 1 text", "page 2 text", ...]

A claim's quote must appear (after normalisation) on the stated physical page
(1-based PDF page index; HTML documents have a single page 1).
"""

from __future__ import annotations

import json
import re
import unicodedata
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

_DASHES = dict.fromkeys(map(ord, "‐‑‒–—−"), "-")
_QUOTES = {ord("‘"): "'", ord("’"): "'", ord("“"): '"', ord("”"): '"'}
_MARKS = dict.fromkeys(map(ord, "®™©"), None)


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).translate(_DASHES).translate(_QUOTES)
    text = re.sub(r"-\s*\n\s*", "-", text)  # hyphenated line breaks
    return re.sub(r"\s+", " ", text).strip().casefold()


class QuoteResult(StrEnum):
    ok = "ok"
    not_found = "not_found"  # document present, quote absent -> claim rejected
    document_missing = "document_missing"  # cannot check -> claim downgraded to unverified
    no_quote = "no_quote"


@dataclass(frozen=True)
class QuoteCheck:
    result: QuoteResult
    found_pages: tuple[int, ...] = ()


class Archive:
    def __init__(self, root: Path | None):
        self.root = Path(root) if root else None
        self._cache: dict[str, list[str] | None] = {}

    def pages(self, sha256: str | None) -> list[str] | None:
        if not sha256 or self.root is None:
            return None
        if sha256 not in self._cache:
            p = self.root / sha256 / "pages.json"
            self._cache[sha256] = (
                [normalize(t) for t in json.loads(p.read_text("utf-8"))] if p.is_file() else None
            )
        return self._cache[sha256]

    def has_original(self, sha256: str | None) -> bool:
        """The original document exists AND its bytes hash to the archive key (content check)."""
        if not sha256 or self.root is None:
            return False
        d = self.root / sha256
        originals = list(d.glob("original.*"))
        if len(originals) != 1 or not (d / "pages.json").is_file():
            return False
        import hashlib
        h = hashlib.sha256()
        with open(originals[0], "rb") as f:
            for chunk in iter(lambda: f.read(1 << 20), b""):
                h.update(chunk)
        return h.hexdigest() == sha256

    def check(self, sha256: str | None, quote: str | None, page: int | None) -> QuoteCheck:
        if not quote:
            return QuoteCheck(QuoteResult.no_quote)
        pages = self.pages(sha256)
        if pages is None:
            return QuoteCheck(QuoteResult.document_missing)
        q = normalize(quote)
        found = tuple(i + 1 for i, t in enumerate(pages) if q in t)
        if page is None:  # schema already requires a page; never accept "somewhere"
            return QuoteCheck(QuoteResult.not_found, found)
        return QuoteCheck(QuoteResult.ok if page in found else QuoteResult.not_found, found)


# ---------------------------------------------------------------------------------------------
# Verification stamps: the public repo cannot hold vendor documents (copyright), so the machine
# that has the archive records WHICH quotes it found where. A stamp holds hashes only, no text.


def quote_key(page: int, quote: str) -> str:
    """Stable key of one verified quote: physical page + hash of the normalized quote."""
    import hashlib
    return f"{page}:{hashlib.sha256(normalize(quote).encode('utf-8')).hexdigest()[:24]}"


class StampArchive:
    """Same interface as Archive, backed by data/evidence/<sha256>.json stamps.

    A stamped quote checks 'ok'; a quote the archive machine checked and did not find on its page
    ('rejected' list) checks 'not_found', exactly as against the archive. Anything else is
    'document_missing' (cannot check here): unverified until stamped, never 'source_supported'."""

    def __init__(self, root: Path):
        self.root = Path(root)
        self._cache: dict[str, dict | None] = {}

    def stamp(self, sha256: str | None) -> dict | None:
        if not sha256 or not re.fullmatch(r"[0-9a-f]{64}", sha256):
            return None
        if sha256 not in self._cache:
            p = self.root / f"{sha256}.json"
            data = json.loads(p.read_text("utf-8")) if p.is_file() else None
            if data is not None:
                data["_keys"] = set(data.get("quotes", []))
                data["_rejected"] = set(data.get("rejected", [])) if data.get("original_verified") is True else set()
            self._cache[sha256] = data
        return self._cache[sha256]

    def has_original(self, sha256: str | None) -> bool:
        """The archive machine held the original with this sha256 (content-checked) when it stamped it.
        Stamps without `original_verified` (older format, or text-only) do not count."""
        st = self.stamp(sha256)
        return st is not None and st.get("sha256") == sha256 and st.get("original_verified") is True

    def check(self, sha256: str | None, quote: str | None, page: int | None) -> QuoteCheck:
        if not quote:
            return QuoteCheck(QuoteResult.no_quote)
        st = self.stamp(sha256)
        if st is None or page is None:
            return QuoteCheck(QuoteResult.document_missing)
        key = quote_key(page, quote)
        if key in st["_keys"]:
            return QuoteCheck(QuoteResult.ok, (page,))
        if key in st["_rejected"]:
            return QuoteCheck(QuoteResult.not_found)
        return QuoteCheck(QuoteResult.document_missing)


def supports(value, quote: str) -> bool:
    """Does the quote itself state this value? Numbers as whole numbers ("48" not in "448" / "4.8"), text as a
    normalised substring (trade marks ignored). Booleans and other types never count as stated."""
    q = normalize(quote).translate(_MARKS)
    if isinstance(value, bool) or value is None:
        return False
    if isinstance(value, (int, float)):
        return re.search(rf"(?<![\d.]){value:g}(?!\d|\.\d)", q) is not None
    if isinstance(value, str):
        return normalize(value).translate(_MARKS) in q
    return False


# option-list attributes whose evidence is a word in the quote rather than the value itself
OPTION_WORDS: dict[tuple[str, str], dict] = {
    ("gpu_options", "kind"): {"discrete": ("discrete",), "integrated": ("integrated",)},
    ("gpu_options", "slot_width"): {1: ("single",), 2: ("dual", "double"), 3: ("triple",)},
    ("psu_options", "kind"): {"external": ("adapter",), "internal": ("fixed",),
                              "hot_swap": ("hot-swap", "hot- swap", "hot swap")},
    ("psu_options", "redundant"): {True: ("redundant",)},
    ("network", "speed_gbps"): {1.0: ("gigabit", "gbe", "1gbe"), 1: ("gigabit", "gbe")},
    ("network", "kind"): {"wlan": ("wi-fi", "wlan", "wireless")},
}


def option_attr_supported(lst: str, key: str, value, quote: str) -> bool:
    if supports(value, quote):
        return True
    words = OPTION_WORDS.get((lst, key), {}).get(value)
    q = normalize(quote).translate(_MARKS)
    return bool(words) and any(w in q for w in words)
