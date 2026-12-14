#!/bin/sh
# Build + check the public site exactly as CI and the Pages deploy do (native Python 3.12, Node 20).
# Every step must pass; the site in build/site is only produced from a fully checked catalog.
# No pipes on checked commands: a pipeline's exit status is its LAST command's (e.g. `| tail`),
# which would let a failed check through. Each step logs to a file and is checked on its own.
set -eu
cd "$(dirname "$0")/.."
export PYTHONPATH=src PYTHONDONTWRITEBYTECODE=1
mkdir -p build
LOG=build/step.log

step() {  # step <name> <command...>: run, show the last lines, stop the build on failure
  name=$1; shift
  echo "== $name"
  if "$@" > "$LOG" 2>&1; then
    tail -n 2 "$LOG"
  else
    rc=$?
    tail -n 30 "$LOG"
    echo "BUILD FAILED at '$name' (exit $rc)"
    exit 1
  fi
}

step tests    python -m pytest -q
step validate python -m hwdb validate data/products --drafts data/drafts --stamps data/evidence
step export   python -m hwdb export data/products --drafts data/drafts --stamps data/evidence \
                --out build/public --parity-out build/parity.json
step parity   node site/test/parity-test.js build/public/catalog.json build/parity.json
rm -rf build/site && mkdir -p build/site
cp site/index.html site/style.css site/app.js site/engine.js site/facets.js site/i18n.js site/config.js \
   build/public/catalog.json build/public/product.schema.json build/site/
cp LICENSE build/site/LICENSE-code.txt && cp data/LICENSE.md build/site/LICENSE-data.md
step npm      sh -c 'cd site/test && npm ci --ignore-scripts --silent'
step smoke    node --max-old-space-size=6144 site/test/smoke.js build/site
echo "site ready: build/site ($(du -sh build/site | cut -f1))"
