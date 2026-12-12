**English** · [Deutsch](AGENTS.de.md) · [Magyar](AGENTS.hu.md)

# Rules for AI agents contributing to this repo

- Never invent product data or sources. Unknown = `null`.
- Do not infer electrical lanes from physical slot size, or board wiring from CPU lane count.
  Derived values only in the guarded cases of docs/architecture.md ("Derived values"), citing
  the specification they come from.
- Every value needs a claim: verbatim quote + physical PDF page of an official vendor
  document (manual, datasheet, QuickSpecs, PSREF, service guide, vendor spec page). Forums, shops and
  reviews are not sources.
- LLM output is a draft: mark it `method: llm` with a verbatim quote and page, status
  `source_supported` at most; never `human_verified`.
- Do not edit `data/products/approved/`: it is written by the maintainer's review editor.
  Propose changes there in an issue or pull request description instead.
- Real records go in `data/products/<manufacturer>/<id>.yaml`, or fix a draft in place in
  `data/drafts/`. Synthetic fixtures only in `tests/` with `synthetic: true` (the loader refuses
  them as live data).
- Run `scripts/build-site.sh` (or `make test` and `make validate-public`) before opening a PR.
- No price tracking or marketplace scraping; market search links only.

See [CONTRIBUTING.md](CONTRIBUTING.md).
