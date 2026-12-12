"""Load YAML records, validate them and resolve evidence into a catalog."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import yaml
from pydantic import ValidationError

from .evidence import Archive, QuoteResult
from .gpurows import drop_non_gpus
from .resolve import Issue, ResolvedVariant, resolve_variant
from .schema import Product
from .validate import check_product


@dataclass
class Catalog:
    products: list[Product] = field(default_factory=list)
    variants: list[ResolvedVariant] = field(default_factory=list)
    issues: list[Issue] = field(default_factory=list)
    # (product id, part number) -> quote check of a factory configuration (same rules as claims)
    config_checks: dict[tuple[str, str], QuoteResult] = field(default_factory=dict)

    @property
    def errors(self) -> list[Issue]:
        return [i for i in self.issues if i.level == "error"]


def parse_product(raw: dict, *, origin: str = "<memory>") -> Product:
    try:
        return Product.model_validate(raw)
    except ValidationError as e:
        raise ValueError(f"{origin}: {e}") from e


def build_catalog(products: list[Product], archive: Archive, *, allow_synthetic: bool = False) -> Catalog:
    cat = Catalog()
    seen: set[str] = set()
    for p in products:
        if p.synthetic and not allow_synthetic:
            cat.issues.append(Issue("error", p.id, None, "synthetic fixture found in live data; refused"))
            continue
        if p.id in seen:
            cat.issues.append(Issue("error", p.id, None, "duplicate product id"))
            continue
        seen.add(p.id)
        structural = check_product(p)
        cat.issues += structural
        cat.products.append(p)
        srcs = {s.id: s for s in p.sources}
        for c in p.configurations:
            if c.source in srcs and c.quote and c.page:
                qr = archive.check(srcs[c.source].sha256, c.quote, c.page).result
                cat.config_checks[(p.id, c.part_number)] = qr
                if qr == QuoteResult.not_found:
                    cat.issues.append(Issue("review", p.id, None, f"configuration {c.part_number!r}: quote not found "
                                                                  "on stated page; shown as rejected",
                                            f"configurations.{c.part_number}"))
        bad_variants = {i.variant_id for i in structural if i.level == "error"}
        for v in p.variants:
            rv = resolve_variant(p, v, archive)
            cat.issues += rv.issues
            resolve_errors = any(i.level == "error" for i in rv.issues)
            # Any error (structural or evidence) keeps the variant out of search and export.
            if v.id not in bad_variants and None not in bad_variants and not resolve_errors:
                cat.variants.append(rv)
    return cat


def load_dir(data_dir: Path, archive_dir: Path | None = None, *, allow_synthetic: bool = False,
             evidence=None, exclude: tuple[Path, ...] = (), drafts: bool = False) -> Catalog:
    """evidence: an Archive-like object (e.g. StampArchive) used instead of archive_dir."""
    if not Path(data_dir).is_dir():
        raise FileNotFoundError(f"data directory not found: {data_dir}")
    if archive_dir is not None and not Path(archive_dir).is_dir():
        raise FileNotFoundError(f"archive directory not found: {archive_dir}")
    products: list[Product] = []
    parse_issues: list[Issue] = []
    skip = [Path(x).resolve() for x in exclude]
    for path in sorted(Path(data_dir).rglob("*.yaml")):
        if any(path.resolve().is_relative_to(s) for s in skip):  # e.g. data/drafts when loading data/
            continue
        raw = yaml.safe_load(path.read_text("utf-8"))
        if drafts:
            raw = drop_non_gpus(raw)
        try:
            p = parse_product(raw, origin=str(path))
        except ValueError as e:
            parse_issues.append(Issue("error", path.stem, None, str(e)))
            continue
        if path.stem != p.id:
            parse_issues.append(Issue("error", p.id, None, f"file name {path.name} must be {p.id}.yaml"))
            continue
        products.append(p)
    cat = build_catalog(products, evidence or Archive(archive_dir), allow_synthetic=allow_synthetic)
    cat.issues = parse_issues + cat.issues
    return cat


def load_dirs(data_dirs: list[Path], archive_dir: Path | None = None, *, evidence=None) -> Catalog:
    """Curated dir first, then draft dirs; a later record with an existing id is skipped
    (curated always wins) and noted as a review item."""
    seen: set[str] = set()
    products: list[Product] = []
    issues: list[Issue] = []
    for i, d in enumerate(data_dirs):
        if i > 0 and not Path(d).is_dir():  # a draft dir that does not exist yet = no drafts
            continue
        sub = load_dir(d, None, exclude=tuple(Path(x) for x in data_dirs[i + 1:]), drafts=i > 0)
        issues += [i for i in sub.issues if i.level == "error"]  # parse/structure errors of ANY dir
        for prod in sub.products:
            if prod.id in seen:
                issues.append(Issue("review", prod.id, None, f"draft in {d} shadowed by curated record"))
                continue
            seen.add(prod.id)
            products.append(prod)
    cat = build_catalog(products, evidence or Archive(archive_dir))
    cat.issues = issues + cat.issues
    return cat
