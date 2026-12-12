"""Command line: validate records and run topology searches."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from .catalog import load_dir
from .topology import Bucket, Evidence, Mode, Query, search

EVIDENCE_HU = {Evidence.human_verified: "ember által ellenőrzött",
               Evidence.source_supported: "forrással alátámasztott",
               Evidence.unverified: "vázlat"}


def _evidence(args):
    """--archive (documents) or --stamps (public repo verification stamps), never both."""
    stamps = getattr(args, "stamps", None)
    if stamps and args.archive:
        raise SystemExit("use either --archive or --stamps")
    if stamps:
        from .evidence import StampArchive
        if not Path(stamps).is_dir():
            raise FileNotFoundError(f"stamps directory not found: {stamps}")
        return StampArchive(Path(stamps))
    return None


def _catalog(args):
    archive = Path(args.archive) if args.archive else None
    ev = _evidence(args)
    drafts = getattr(args, "drafts", None)
    if drafts:
        from .catalog import load_dirs
        return load_dirs([Path(args.data), Path(drafts)], archive, evidence=ev)
    return load_dir(Path(args.data), archive, evidence=ev)


def _pipeline_cfg(args):
    import yaml

    from .pipeline.worker import Config

    src = yaml.safe_load(Path(args.config).read_text())
    return Config(state=Path(args.state), archive=Path(args.archive), data=Path(args.data), seeds=Path(args.seeds),
                  allow_domains=src["allow_domains"], min_interval_s=src.get("min_interval_s", 3),
                  max_bytes=src.get("max_bytes", 150 * 1024 * 1024),
                  archive_quota_bytes=int(src.get("archive_quota_gib", 20) * 1024**3))


def cmd_pipeline(args) -> int:
    import json

    from .pipeline.queue import Queue
    from .pipeline.worker import Worker, seed, seed_cpu_sources

    cfg = _pipeline_cfg(args)
    q = Queue(cfg.state / "jobs.sqlite")
    if args.action == "seed":
        from .pipeline.adapters import ADAPTERS
        vendors = args.vendor or sorted(ADAPTERS)  # no --vendor = every vendor with an adapter
        print(f"{seed(q, vendors, seeds_dir=cfg.seeds)} discover job(s) scheduled, "
              f"{seed_cpu_sources(q)} CPU-source fetch(es)")
    elif args.action == "run":
        import fcntl
        # Exclusive run lock, shared with the backup: a backup never sees a half-written run,
        # and a run never starts while a backup is in progress.
        lock = open(cfg.state / "pipeline.lock", "a")
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            print("pipeline busy (another run or a backup holds the lock); skipping")
            q.close()
            return 0
        st = Worker(cfg, q).run(max_jobs=args.max_jobs, max_seconds=args.max_seconds)
        print(json.dumps(st.__dict__, indent=1))
    elif args.action == "status":
        print(json.dumps(q.stats(), indent=1))
        for row in q.dead(args.limit):
            print("DEAD", *row)
    elif args.action == "ingest":
        import fcntl
        with open(cfg.state / "pipeline.lock", "a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)  # waits for a running collection / backup to finish
            print(json.dumps(_ingest_manual(cfg, q, args.vendor or ["dell"], Path(args.inbox)), indent=1))
    elif args.action == "reextract":
        print(f"{q.requeue_done('extract', args.vendor[0] if args.vendor else None)} extract job(s) re-queued")
    elif args.action == "retry-dead":
        print(f"{q.retry_dead(args.vendor[0] if args.vendor else None)} job(s) re-queued")
    q.close()
    return 0


def _ingest_manual(cfg, q, vendors: list[str], inbox: Path) -> dict:
    """Archive the hand-downloaded documents listed under ``manual_docs`` in config/seeds/<vendor>.yaml (file in
    ``inbox`` + pinned sha256) and re-open their model jobs, so the next run links and extracts them."""
    import hashlib

    import yaml

    from .pipeline.adapters import dell_key
    from .pipeline.worker import PRIORITY, Worker

    out = {"ingested": [], "missing_file": [], "sha_mismatch": [], "models_reopened": 0}
    w = Worker(cfg, q)
    by_sha: dict[str, Path] = {}  # the file name may change (browser, copies, trash): the content decides
    for f in sorted(inbox.glob("*")) if inbox.is_dir() else []:
        if f.is_file() and not f.name.startswith("."):
            by_sha.setdefault(hashlib.sha256(f.read_bytes()).hexdigest(), f)
    for vendor in vendors:
        data = yaml.safe_load((cfg.seeds / f"{vendor}.yaml").read_text()) or {}
        slugs = set()
        for e in data.get("manual_docs") or []:
            f = by_sha.get(e["sha256"])
            if f is None:
                named = inbox / e["file"]
                out["sha_mismatch" if named.is_file() else "missing_file"].append(e["file"])
                continue
            r = w.docs.ingest(e["url"], f, f"downloaded by hand from {e['url']} ({e.get('title') or e['file']}); "
                                          "the host disallows automated download")
            out["ingested"].append({"file": e["file"], "sha256": r.sha256, "pages": r.pages, "new": r.new_blob})
            # extracts that ran while this document was missing finished as waiting_for_ingest: re-open them
            # (the model job's enqueue is a no-op for an existing extract key)
            out["extracts_reopened"] = out.get("extracts_reopened", 0) + q.db.execute(
                "UPDATE jobs SET status='pending', attempts=0, next_attempt_at=0 WHERE kind='extract' "
                "AND status IN ('done','dead') AND json_extract(payload, '$.sha256')=? "
                "AND (json_extract(result, '$.waiting_for_ingest')=1 OR status='dead')", (r.sha256,)).rowcount
            key = dell_key(e["name"]) if vendor == "dell" else None
            if key:
                slugs.add((f"dell-{key}", e["name"]))
        from .pipeline.adapters import load_adapter
        adapter = load_adapter(vendor, cfg.seeds)
        for slug, name in sorted(slugs):
            slug = getattr(adapter, "by_key", {}).get(slug.removeprefix("dell-"), slug)
            n = q.db.execute("UPDATE jobs SET status='pending', attempts=0, next_attempt_at=0 "
                             "WHERE kind='model' AND key=?", (f"{vendor}:{slug}",)).rowcount
            if not n:
                q.enqueue("model", f"{vendor}:{slug}", vendor, {"slug": slug, "name": name, "lifecycle": None},
                          priority=PRIORITY["model"])
            out["models_reopened"] += 1
        q.db.commit()
    return out


def cmd_validate(args) -> int:
    cat = _catalog(args)
    for i in cat.issues:
        loc = f"{i.product_id}/{i.variant_id or '-'}"
        print(f"[{i.level.upper():6}] {loc}: {i.message}" + (f"  ({i.field})" if i.field else ""))
    print(f"\n{len(cat.products)} products, {len(cat.variants)} variants, "
          f"{len(cat.errors)} errors, {len(cat.issues) - len(cat.errors)} review items")
    missing = [i for i in cat.issues if "not in local archive" in i.message]
    if getattr(args, "require_archive", False) and (missing or not args.archive):
        print(f"FAIL --require-archive: {len(missing)} claim(s) cite a source missing from the archive")
        return 1
    return 1 if cat.errors else 0


def cmd_search(args) -> int:
    cat = _catalog(args)
    q = Query(args.min_slots, args.min_lanes, args.min_gen, Mode(args.mode), args.direct_cpu_only,
              Evidence[args.min_evidence])
    res = search(cat.variants, q, include_conditional=not args.no_conditional, include_unknown=args.unknown)
    titles = {Bucket.match: "Találatok", Bucket.conditional: "Feltételes találatok",
              Bucket.unknown: "Hiányos adat (lehetséges)"}
    for b, rows in res.items():
        if not rows:
            continue
        print(f"== {titles[b]} ({len(rows)})")
        for r in rows:
            t = next(t for t in r.topologies if t.name == r.best_topology)
            req = f"\n      feltétel: {', '.join(t.requirements)}" if t.requirements else ""
            cpu = f"\n      CPU: {t.cpu_note}" if t.cpu_note else ""
            off = f"\n      kiesik: {', '.join(t.storage_off)}" if t.storage_off else ""
            stale = " ELAVULT" if next(p.stale for p in cat.products if p.id == r.product_id) else ""
            print(f"  {r.product_id}/{r.variant_id}{stale}  [{t.name}] {len(t.counted)} slot: {', '.join(t.counted)}"
                  f"  ({EVIDENCE_HU[r.evidence]}){req}{cpu}{off}")
    return 0


def cmd_review(args) -> int:
    """List topologies awaiting human verification with a ready-to-paste claim."""
    from .paths import topology_fingerprint

    cat = _catalog(args)
    n = 0
    for rv in cat.variants:
        for t in rv.variant.topologies:
            path = f"topologies.{t.name}"
            st = rv.status(path)
            if rv.is_verified(path):
                continue
            n += 1
            fp = topology_fingerprint(rv.variant, t)
            print(f"# {rv.product.id}/{rv.variant.id}  topology '{t.name}'  status={st.value}")
            for rc in rv.claims:
                if rc.claim.field == path and rc.claim.note:
                    print(f"#   draft note: {rc.claim.note}")
            print(f"      - field: {path}\n        value: \"{fp}\"\n        status: human_verified\n"
                  f"        method: manual\n        reviewed_by: {args.by}\n        note: \"<what you checked, page>\"\n")
    print(f"{n} topologies awaiting review")
    return 0


def cmd_refresh_drafts(args) -> int:
    """Set the fingerprint of *unverified* topology claims to the current topology.

    Verified claims are never touched: a changed topology must be re-reviewed.
    """
    import re

    import yaml

    from .paths import topology_fingerprint
    from .schema import Product

    changed = 0
    for f in sorted(Path(args.data).rglob("*.yaml")):
        p = Product.model_validate(yaml.safe_load(f.read_text("utf-8")))
        text = f.read_text("utf-8")
        for name in {t.name for v in p.variants for t in v.topologies}:
            fps = {topology_fingerprint(v, t) for v in p.variants for t in v.topologies if t.name == name}
            if len(fps) != 1:
                print(f"SKIP {f.name}: topology {name!r} differs between variants; give it variant-specific names")
                continue
            fp = fps.pop()
            name_re = re.escape(name)
            # flow style: {field: topologies.N, value: "...", status: unverified ...}
            pat_flow = re.compile(rf'(\{{field: topologies\.{name_re}, value: )(?:"sha256:[0-9a-f]{{16}}"|true)(, status: unverified)')
            # block style: - field: topologies.N \n value: ... \n status: unverified
            pat_block = re.compile(rf'(- field: topologies\.{name_re}\n(\s+)value: )(?:"sha256:[0-9a-f]{{16}}"|true)(\n\2status: unverified)')
            new = pat_flow.sub(rf'\g<1>"{fp}"\g<2>', text)
            new = pat_block.sub(rf'\g<1>"{fp}"\g<3>', new)
            if new != text:
                changed += 1
                text = new
        f.write_text(text, "utf-8")
    print(f"{changed} draft topology claim(s) refreshed")
    return 0


def cmd_export(args) -> int:
    import json

    from .export import ExportError, export_catalog
    from .schema import Product

    if not args.archive and not args.stamps:
        print("EXPORT FAILED: --archive or --stamps is required (quotes must be verifiable)")
        return 1
    try:
        cat = _catalog(args)
        from .evidence import Archive
        ev = _evidence(args) or Archive(Path(args.archive))
        curated = {f.stem for f in Path(args.data).rglob("*.yaml")}
        drafts = {f.stem for f in Path(args.drafts).rglob("*.yaml")} - curated if args.drafts else set()
        data = export_catalog(cat, repo_root=Path(args.data).resolve().parents[1], archive=ev,
                              allow_pending=bool(args.stamps), draft_ids=drafts)
    except (ExportError, FileNotFoundError) as e:
        print(f"EXPORT FAILED: {e}")
        return 1
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "catalog.json").write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), "utf-8")
    (out / "product.schema.json").write_text(json.dumps(Product.model_json_schema(), indent=1), "utf-8")
    if args.parity_out:
        from .export import parity_grid
        Path(args.parity_out).write_text(json.dumps(parity_grid(cat), separators=(",", ":")), "utf-8")
    print(f"catalog {data['catalog_version']}: {data['counts']} -> {out}/catalog.json")
    return 0


def cmd_admin(args) -> int:
    from .admin.server import serve

    serve(Path(args.state), Path(args.data) if args.data else None, Path(args.archive) if args.archive else None,
          args.host, args.port)
    return 0


def cmd_coverage(args) -> int:
    from .coverage import format_report, load_target, report

    dd = Path(args.drafts).resolve() if args.drafts else None
    curated = {f.stem for f in Path(args.data).rglob("*.yaml") if not (dd and f.resolve().is_relative_to(dd))}
    drafts = {f.stem for f in dd.rglob("*.yaml")} - curated if dd else set()
    rep = report(_catalog(args), load_target(Path(args.target)), drafts)
    if args.readme:
        from datetime import date
        from .coverage import update_readme
        today = args.date or date.today().isoformat()
        for name, lang in (("README.md", "en"), ("README.de.md", "de"), ("README.hu.md", "hu")):
            if not update_readme(Path(name), rep, lang, today):
                print(f"{name}: no coverage markers")
                return 1
        print(f"README status tables updated ({today})")
        return 0
    print(json.dumps(rep) if args.json else format_report(rep))
    if args.require and not rep["ready"]:
        print("COVERAGE TARGET NOT MET")
        return 1
    return 0


def cmd_stamp(args) -> int:
    from .stamps import write_stamps
    cat = _catalog(args)
    if cat.errors:
        print(f"STAMP FAILED: {len(cat.errors)} error(s), first: {cat.errors[0].message}")
        return 1
    from .evidence import Archive
    if not args.archive:
        print("STAMP FAILED: --archive (the real document archive) is required")
        return 1
    print(f"stamps -> {args.out}: {write_stamps(cat, Path(args.out), Archive(Path(args.archive)))}")
    return 0


def cmd_probe(args) -> int:
    import yaml

    from .fetch import Fetcher
    from .probe import results_json, run_probe, to_markdown

    cfg = yaml.safe_load(Path(args.config).read_text())
    probes = yaml.safe_load(Path(args.probes).read_text())["probes"]
    if args.vendor:
        probes = [p for p in probes if p["vendor"] == args.vendor]
    f = Fetcher(Path(args.archive), cfg["allow_domains"], min_interval_s=cfg.get("min_interval_s", 3),
                max_bytes=cfg.get("max_bytes", 150 * 1024 * 1024))
    res = run_probe(probes, f)
    md = to_markdown(res)
    print(md)
    if args.out:
        Path(args.out).write_text(results_json(res), "utf-8")
    return 0


def cmd_candidates(args) -> int:
    from .candidates import candidates_markdown

    md = candidates_markdown(_catalog(args), limit=args.limit)
    if args.out:
        Path(args.out).write_text(md, "utf-8")
        print(f"written {args.out}")
    else:
        print(md)
    return 0


def cmd_fetch(args) -> int:
    import yaml

    from .fetch import FetchBlocked, FetchFailed, Fetcher

    cfg = yaml.safe_load(Path(args.config).read_text())
    f = Fetcher(Path(args.archive), cfg["allow_domains"], min_interval_s=cfg.get("min_interval_s", 3),
                max_bytes=cfg.get("max_bytes", 150 * 1024 * 1024))
    rc = 0
    for url in args.urls:
        try:
            r = f.fetch(url)
        except (FetchBlocked, FetchFailed) as e:
            print(f"FAIL  {url}\n      {type(e).__name__}: {e}")
            rc = 1
            continue
        state = "unchanged" if r.not_modified else ("new" if r.new_blob else "duplicate blob")
        print(f"OK    {url}\n      sha256={r.sha256} {r.kind} {r.size} B, {r.pages} page(s), {state}")
    return rc


def cmd_find(args) -> int:
    """Grep an archived document by page: helps writing exact quotes."""
    import json
    import re

    pages = json.loads((Path(args.archive) / args.sha256 / "pages.json").read_text())
    rx = re.compile(args.pattern, re.IGNORECASE)
    for no, text in enumerate(pages, 1):
        for line in text.splitlines():
            if rx.search(line):
                print(f"p.{no:<4} {line.strip()}")
    return 0


def _has_collector() -> bool:
    import importlib.util
    return all(importlib.util.find_spec(m) is not None for m in ("hwdb.pipeline", "hwdb.fetch", "hwdb.candidates"))


def _add_admin_command(sub) -> None:
    ad = sub.add_parser("admin", help="admin editor (localhost only; reach it through scripts/admin.sh)")
    ad.add_argument("--state", default="state", help="pipeline state dir (drafts/, human/, curated/)")
    ad.add_argument("--data", default="data/products", help="hand-written curated records (shown read-only)")
    ad.add_argument("--archive", default="archive")
    ad.add_argument("--host", default="127.0.0.1")
    ad.add_argument("--port", type=int, default=8790)
    ad.set_defaults(fn=cmd_admin)


def _add_collector_commands(sub) -> None:
    pr = sub.add_parser("probe", help="fetch one document per vendor and report extraction quality")
    pr.add_argument("--probes", default="config/probe.yaml")
    pr.add_argument("--archive", default="archive")
    pr.add_argument("--config", default="config/sources.yaml")
    pr.add_argument("--vendor")
    pr.add_argument("--out")
    pr.set_defaults(fn=cmd_probe)
    pl = sub.add_parser("pipeline", help="autonomous collection: seed | run | status | retry-dead | reextract | ingest")
    pl.add_argument("action", choices=["seed", "run", "status", "retry-dead", "reextract", "ingest"])
    pl.add_argument("--inbox", default="/opt/hwdb/inbox", help="ingest: folder of hand-downloaded documents")
    pl.add_argument("--vendor", action="append", default=[])
    pl.add_argument("--state", default="/opt/hwdb/state")
    pl.add_argument("--archive", default="/opt/hwdb/archive")
    pl.add_argument("--data", default="data/products")
    pl.add_argument("--seeds", default="config/seeds")
    pl.add_argument("--config", default="config/sources.yaml")
    pl.add_argument("--max-jobs", type=int, default=200,
                    help="vendor-site jobs (discover/model/fetch) per run; extraction is not limited")
    pl.add_argument("--max-seconds", type=float, default=3000)
    pl.add_argument("--limit", type=int, default=20)
    pl.set_defaults(fn=cmd_pipeline)
    cd = sub.add_parser("candidates", help="Hungarian review list of the best candidates for the owner profile")
    cd.add_argument("data")
    cd.add_argument("--archive")
    cd.add_argument("--drafts")
    cd.add_argument("--stamps")
    cd.add_argument("--limit", type=int, default=15)
    cd.add_argument("--out")
    cd.set_defaults(fn=cmd_candidates)
    f = sub.add_parser("fetch", help="download + archive documents")
    f.add_argument("urls", nargs="+")
    f.add_argument("--archive", default="archive")
    f.add_argument("--config", default="config/sources.yaml")
    f.set_defaults(fn=cmd_fetch)
    g = sub.add_parser("find", help="search an archived document page by page")
    g.add_argument("sha256")
    g.add_argument("pattern")
    g.add_argument("--archive", default="archive")
    g.set_defaults(fn=cmd_find)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="hwdb")
    sub = p.add_subparsers(required=True)
    for name, fn in (("validate", cmd_validate), ("search", cmd_search)):
        s = sub.add_parser(name)
        s.add_argument("data")
        s.add_argument("--archive")
        s.add_argument("--drafts", help="also load auto-drafts from this directory (curated wins)")
        s.add_argument("--stamps", help="verification stamps dir instead of --archive")
        s.set_defaults(fn=fn)
        if name == "validate":
            s.add_argument("--require-archive", action="store_true",
                           help="fail if any cited source is missing/unreadable in --archive (backup checks)")
        if name == "search":
            s.add_argument("--min-slots", type=int, default=2)
            s.add_argument("--min-lanes", type=int, default=16)
            s.add_argument("--min-gen", type=int, default=4)
            s.add_argument("--mode", choices=[m.value for m in Mode], default="strict")
            s.add_argument("--direct-cpu-only", action="store_true")
            s.add_argument("--no-conditional", action="store_true")
            s.add_argument("--unknown", action="store_true", help="also show results with missing values")
            s.add_argument("--min-evidence", choices=[e.name for e in Evidence], default="unverified")
    r = sub.add_parser("review", help="topologies awaiting human verification")
    r.add_argument("data")
    r.add_argument("--archive")
    r.add_argument("--by", default="<your name>")
    r.set_defaults(fn=cmd_review)
    d = sub.add_parser("refresh-drafts", help="update fingerprints of unverified topology claims")
    d.add_argument("data")
    d.set_defaults(fn=cmd_refresh_drafts)
    e = sub.add_parser("export", help="write versioned catalog.json + JSON schema (fails on errors)")
    e.add_argument("data")
    e.add_argument("--archive")
    e.add_argument("--stamps", help="verification stamps dir (public repo / CI) instead of --archive")
    e.add_argument("--drafts", help="also export auto-drafts from this directory (curated wins)")
    e.add_argument("--out", default="build/public")
    e.add_argument("--parity-out", help="also write the parity grid (CI check of the browser engine)")
    e.set_defaults(fn=cmd_export)
    import importlib.util
    if importlib.util.find_spec("hwdb.admin") is not None:  # private module: not in the public tree
        _add_admin_command(sub)
    cv = sub.add_parser("coverage", help="per-vendor record count and field coverage vs. the per-vendor target")
    cv.add_argument("data")
    cv.add_argument("--archive")
    cv.add_argument("--drafts")
    cv.add_argument("--stamps")
    cv.add_argument("--target", default="data/coverage.yaml")
    cv.add_argument("--json", action="store_true")
    cv.add_argument("--readme", action="store_true", help="write the per-vendor status table into README.md / .de / .hu")
    cv.add_argument("--date", help="date shown in the README table (default: today)")
    cv.add_argument("--require", action="store_true", help="exit 1 unless every target vendor meets the threshold")
    cv.set_defaults(fn=cmd_coverage)
    st = sub.add_parser("stamp", help="write verification stamps (quote hashes) from the document archive")
    st.add_argument("data")
    st.add_argument("--archive", required=True)
    st.add_argument("--drafts")
    st.add_argument("--out", default="data/evidence")
    st.set_defaults(fn=cmd_stamp)
    if _has_collector():  # collector commands exist only where the (private) collector is installed
        _add_collector_commands(sub)
    args = p.parse_args(argv)
    return args.fn(args)
