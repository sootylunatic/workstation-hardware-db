/* PCIe topology search in the browser — a line-by-line port of src/hwdb/topology.py.
 *
 * It works on catalog.json `derived` data only (evidence is already resolved by the Python
 * exporter). The parity test (site/parity-test.js) must reproduce every `presets` result of
 * the Python engine before a catalog is published, so the two cannot drift apart silently.
 */
(function (root) {
  "use strict";

  const RATE = { 1: [2.5, 8 / 10], 2: [5.0, 8 / 10], 3: [8.0, 128 / 130], 4: [16.0, 128 / 130],
                 5: [32.0, 128 / 130], 6: [64.0, 242 / 256] };
  const RANK = { match: 3, conditional: 2, unknown: 1, no: 0 };
  const EVIDENCE = ["unverified", "source_supported", "human_verified"];
  const UNKNOWN_CAP = -1;

  function linkBandwidth(gen, lanes) {
    const [gts, eff] = RATE[gen];
    return (gts * eff / 8) * lanes;
  }

  function meets(q, gen, lanes) {
    if (q.mode === "strict") {
      const checks = [lanes == null ? null : lanes >= q.min_lanes, gen == null ? null : gen >= q.min_gen];
      if (checks.includes(false)) return false;
      return checks.includes(null) ? null : true;
    }
    if (gen == null || lanes == null) return null;
    return linkBandwidth(gen, lanes) + 1e-9 >= linkBandwidth(q.min_gen, q.min_lanes);
  }

  function evalSlot(d, topo, s, q, cap) {
    const reasons = [], reqs = [];
    let lanes = s.lanes, gen = s.generation;
    if (cap !== UNKNOWN_CAP && gen != null && cap != null && cap < gen) {
      reasons.push(`Gen${gen} slot runs at Gen${cap} with this CPU family`);
      gen = cap;
    }
    let ev = s.evidence;
    if (lanes == null) reasons.push("electrical lanes unknown");
    if (gen == null) reasons.push("generation unknown");
    let m = meets(q, gen, lanes);
    if (cap === UNKNOWN_CAP && m === true) {
      m = null;
      reasons.push("CPU family PCIe generation unknown");
    }
    const upstream = s.upstream_effective;
    if (q.direct_cpu_only) {
      ev = Math.min(ev, s.upstream_evidence);
      if (upstream === "switch" || upstream === "chipset") {
        m = false;
        reasons.push(`upstream is ${upstream}`);
      } else if (upstream === "unknown") {
        m = m === false ? false : null;
        reasons.push("upstream unknown");
      }
    }
    const sockets = d.cpu_socket_count;
    if (s.cpu_index != null) {
      if (s.cpu_index >= 1 && (topo.cpu_count || 1) < s.cpu_index + 1) reqs.push(`${s.cpu_index + 1} CPU`);
      if (sockets !== 1) ev = Math.min(ev, s.cpu_index_evidence);
    } else if (sockets !== 1) {
      m = m === false ? false : null;
      reasons.push("CPU attachment unknown on a multi-socket (or unknown-socket) board");
    }
    if (s.gpu_usable === false) {
      m = false;
      reasons.push("documented as not GPU-usable");
    }
    if (s.connector_type !== "cem") reqs.push(`${s.label}: ${s.connector_type} adapter/riser`);
    else if (s.riser_required) reqs.push(`${s.label}: riser ${s.riser_part_no || "(part no. unknown)"}`);
    return { label: s.label, lanes, generation: gen, upstream, root_uplink: s.root_uplink, chain: s.uplink_chain || [], meets: m,
             evidence: ev, requirements: reqs, reasons };
  }

  const uniq = (xs) => [...new Set(xs)];

  function uplinkCapacity(topo, q, uid) {
    const u = (topo.uplinks || []).find((x) => x.id === uid);
    if (!u || !u.generation || !u.lanes) return null;
    return Math.floor((linkBandwidth(u.generation, u.lanes) + 1e-9) / linkBandwidth(q.min_gen, q.min_lanes));
  }

  function fitUplinks(topo, q, evs, knownOnly) {  // port of topology._fit_uplinks
    const used = {}, out = [];
    for (const e of evs) {
      let full = null;
      for (const uid of e.chain) {
        let cap = uplinkCapacity(topo, q, uid);
        if (cap == null && knownOnly) continue;
        const unknown = cap == null;
        cap = unknown ? 0 : cap;  // unknown width: nothing definite behind it
        if ((used[uid] || 0) >= cap) { full = [uid, cap, unknown]; break; }
      }
      if (full) {
        const note = full[2] ? `uplink ${full[0]}: width / generation unknown, bandwidth not guaranteed`
          : `shares uplink ${full[0]}: bandwidth for ${full[1]} slot(s) at once`;
        if (!e.reasons.includes(note)) e.reasons.push(note);
        continue;
      }
      for (const uid of e.chain) used[uid] = (used[uid] || 0) + 1;
      out.push(e);
    }
    return out;
  }

  function evalTopology(d, topo, q, cap, evCap) {
    const evals = topo.slots.filter((s) => s.enabled).map((s) => evalSlot(d, topo, s, q, cap));
    // only slots backed well enough for the query are definite (same rule as topology.py)
    let definite = evals.filter((e) => e.meets === true && e.evidence >= q.min_evidence)
      .sort((a, b) => b.evidence - a.evidence);
    let plain = definite.filter((e) => e.requirements.length === 0);
    let possible = evals.filter((e) => e.meets !== false);
    if (q.mode === "bandwidth") {  // slots behind one uplink share its bandwidth (same rule as topology.py)
      const extraAll = definite.filter((e) => e.requirements.length > 0);
      plain = fitUplinks(topo, q, plain, false);
      definite = fitUplinks(topo, q, plain.concat(extraAll), false).sort((a, b) => b.evidence - a.evidence);
      possible = fitUplinks(topo, q, possible, true);
    }
    const topoReqs = topo.requirements;
    let bucket, counted = [], basis, reqs = [];
    if (plain.length >= q.min_slots && topoReqs.length === 0) {
      bucket = "match"; counted = plain; basis = plain.slice(0, q.min_slots);
    } else if (definite.length >= q.min_slots) {
      bucket = "conditional";
      const extra = definite.filter((e) => e.requirements.length > 0);
      counted = plain.concat(extra.slice(0, Math.max(0, q.min_slots - plain.length)));
      basis = counted.slice(0, q.min_slots);
      reqs = topoReqs.concat(uniq(counted.flatMap((e) => e.requirements)));
    } else if (possible.length >= q.min_slots) {
      bucket = "unknown"; counted = possible; basis = counted;
      reqs = topoReqs.concat(uniq(possible.flatMap((e) => e.requirements)));
    } else {
      bucket = "no"; basis = [];
    }
    const evidence = Math.min(topo.evidence, ...basis.map((e) => e.evidence), ...(evCap == null ? [] : [evCap]));
    return { name: topo.name, bucket, evidence, counted: counted.map((e) => e.label), requirements: reqs,
             tradeoffs: topo.tradeoffs, slots: evals, cpu_note: null, storage_off: topo.storage_off };
  }

  const key = (e) => [RANK[e.bucket], e.evidence, e.counted.length];
  function greater(a, b) {  // lexicographic tuple comparison, like Python
    for (let i = 0; i < a.length; i++) if (a[i] !== b[i]) return a[i] > b[i];
    return false;
  }
  function maxBy(xs, f) {  // first maximum wins, like Python's max()
    let best;
    for (const x of xs) if (best === undefined || greater(f(x), f(best))) best = x;
    return best;
  }

  function best(evals, q) {
    return maxBy(evals.filter((e) => e.evidence >= q.min_evidence), key);
  }

  function evaluateVariant(d, q) {
    const fams = d.cpu_families;
    const capOf = {};
    for (const c of fams) capOf[c.family] = c.pcie_gen != null ? c.pcie_gen : UNKNOWN_CAP;
    let caps = uniq(Object.values(capOf)).sort((a, b) => a - b);
    if (caps.length === 0) caps = [null];
    const evCap = new Map();  // ceiling per CPU-family generation: best-backed family with that generation
    for (const c of fams) {
      const k = capOf[c.family];
      evCap.set(k, Math.max(evCap.has(k) ? evCap.get(k) : -1, c.evidence));
    }
    const perCap = new Map(caps.map((cap) => [cap, d.topologies.map((t) =>
      evalTopology(d, t, q, cap, cap === null ? null : evCap.get(cap)))]));
    const ranked = [];
    for (const cap of caps) {
      const b = best(perCap.get(cap), q);
      if (b !== undefined) ranked.push([cap, b]);
    }
    if (ranked.length === 0) {
      return { bucket: "no", evidence: 0, topology: null, topologies: perCap.get(caps[caps.length - 1]) };
    }
    const [cap, top] = maxBy(ranked, (cb) => key(cb[1]));
    if (top.bucket === "no") return { bucket: "no", evidence: 0, topology: null, topologies: perCap.get(cap) };

    const okCaps = new Set(ranked.filter(([, b]) => RANK[b.bucket] >= RANK[top.bucket]).map(([c]) => c));
    // families below the evidence filter never appear as a condition, even with the same PCIe generation
    const ok = fams.filter((c) => okCaps.has(capOf[c.family]) && (c.pcie_gen == null || c.evidence >= q.min_evidence));
    const notes = [];
    const weak = fams.filter((c) => okCaps.has(capOf[c.family]) && !ok.includes(c)).map((c) => c.family);
    if (fams.length && ok.length !== fams.length) {
      if (top.bucket === "match" || top.bucket === "conditional") {
        top.requirements = [`CPU: ${ok.map((c) => c.family).join(", ")}`].concat(top.requirements);
        if (top.bucket === "match") top.bucket = "conditional";
      } else {
        notes.push(`possible only with ${ok.map((c) => c.family).join(", ")}`);
      }
      const low = fams.filter((c) => !okCaps.has(capOf[c.family]) && c.pcie_gen != null)
        .map((c) => `${c.family} (Gen${c.pcie_gen})`);
      if (low.length) notes.push(`not with ${low.join(", ")}`);
      if (weak.length) notes.push(`below the evidence filter: ${weak.join(", ")}`);
    }
    const bios = (c) => {
      const out = [];
      if (c.latest_bios_supported === false || c.max_bios) out.push(`${c.family}: BIOS ${c.max_bios || "older than latest"}`);
      if (c.min_bios) out.push(`${c.family}: BIOS >= ${c.min_bios}`);
      return out;
    };
    const biosBy = ok.map(bios);
    if (ok.length && biosBy.every((x) => x.length) && (top.bucket === "match" || top.bucket === "conditional")) {
      top.requirements = top.requirements.concat(biosBy.flat());
      top.bucket = "conditional";
    } else if (biosBy.some((x) => x.length)) {
      notes.push(biosBy.flat().join("; "));
    }
    const unknown = fams.filter((c) => c.pcie_gen == null).map((c) => c.family);
    if (unknown.length) notes.push(`PCIe generation unknown for ${unknown.join(", ")}`);
    top.cpu_note = notes.join("; ") || null;
    return { bucket: top.bucket, evidence: top.evidence, topology: top.name, best: top, topologies: perCap.get(cap) };
  }

  /* rows: [{product, variant, derived}] -> {match: [...], conditional: [...], unknown: [...]} */
  function search(rows, q, opts) {
    const o = Object.assign({ include_conditional: true, include_unknown: false }, opts || {});
    const allowed = new Set(["match"]);
    if (o.include_conditional) allowed.add("conditional");
    if (o.include_unknown) allowed.add("unknown");
    const out = { match: [], conditional: [], unknown: [] };
    for (const r of rows) {
      const res = evaluateVariant(r.derived, q);
      if (allowed.has(res.bucket)) out[res.bucket].push(Object.assign({ product: r.product, variant: r.variant, entry: r.entry }, res));
    }
    const cmp = (a, b) => (a < b ? -1 : a > b ? 1 : 0);
    for (const k of Object.keys(out)) {
      out[k].sort((a, b) => b.evidence - a.evidence || cmp(a.product, b.product) || cmp(a.variant, b.variant));
    }
    return out;
  }

  /* catalog.json -> engine rows */
  function rowsOf(catalog) {
    const rows = [];
    for (const p of catalog.products) {
      for (const [vid, d] of Object.entries(p.derived)) rows.push({ product: p.record.id, variant: vid, derived: d, entry: p });
    }
    return rows;
  }

  const api = { search, evaluateVariant, rowsOf, linkBandwidth, EVIDENCE, RANK };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else root.HwdbEngine = api;
})(typeof window !== "undefined" ? window : globalThis);
