"""Public docs: English is primary; every page has standalone German and Hungarian versions."""

from __future__ import annotations

from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
DOCS = ["README.md", "CONTRIBUTING.md", "AGENTS.md", "docs/architecture.md", "docs/validation.md",
        "data/LICENSE.md"]
LANGS = [("", "English"), (".de", "Deutsch"), (".hu", "Magyar")]


def _variant(doc: str, suffix: str) -> Path:
    p = ROOT / doc
    return p.with_name(p.stem + suffix + p.suffix)


def test_every_public_doc_has_all_languages_and_a_language_bar_in_order():
    for doc in DOCS:
        for suffix, own in LANGS:
            path = _variant(doc, suffix)
            assert path.exists(), f"missing {path.relative_to(ROOT)}"
            bar = path.read_text(encoding="utf-8").splitlines()[0]
            assert f"**{own}**" in bar, f"{path.name}: language bar must mark {own}"
            names = [n for _, n in LANGS]
            assert [bar.index(n) for n in names] == sorted(bar.index(n) for n in names), \
                f"{path.name}: order must be English · Deutsch · Magyar"
            for s, n in LANGS:  # links to the other languages point at existing files
                if s != suffix:
                    assert f"]({_variant(doc, s).name})" in bar, f"{path.name}: no link to {n}"


def test_issue_forms_are_per_language_in_order():
    forms = sorted((ROOT / ".github/ISSUE_TEMPLATE").glob("[0-9]-*.yml"))
    langs = [f.stem.rsplit("-", 1)[1] for f in forms]
    assert langs == ["en", "en", "de", "de", "hu", "hu"]
    for f in forms:
        data = yaml.safe_load(f.read_text(encoding="utf-8"))
        assert data["name"] and data["body"]
