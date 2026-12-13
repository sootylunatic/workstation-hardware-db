/* Workstation Hardware DB — faceted filters over the catalog rows (one row = one variant).
 * Within a facet the selected values are OR-ed, facets are AND-ed. The count next to a value is the
 * number of rows that would remain with that value selected, given every OTHER active facet.
 * "min" facets are thresholds ("at least N"): one value at a time. Rows without a value never match
 * an active facet (unknown is not a match). Pure functions, no DOM: tested by site/test/smoke.js. */
(function () {
  "use strict";

  const variantOf = (r) => r.entry.record.variants.find((v) => v.id === r.variant) || {};
  const derivedOf = (r) => r.entry.derived[r.variant] || {};
  const num = (x) => (typeof x === "number" && isFinite(x) ? x : null);
  const uniq = (a) => [...new Set(a.filter((x) => x != null && x !== ""))];
  const maxOf = (a) => { const n = a.filter((x) => num(x) != null); return n.length ? Math.max(...n) : null; };

  function storageCount(v, kind) {
    const items = (v.storage || []).filter((s) => s.kind === kind);
    if (!items.length) return null;
    if (items.some((s) => s.count == null)) return null;  // a group without a stated count: total unknown
    return items.reduce((n, s) => n + s.count, 0);
  }

  // memory class (config/memory_modules.yaml): registered server memory (always ECC), unbuffered ECC
  // (workstation), standard unbuffered without ECC (office / home), soldered; unbuffered with ECC unknown
  const REGISTERED = ["RDIMM", "LRDIMM", "3DS-RDIMM", "3DS-LRDIMM", "MRDIMM"];
  function memClass(m) {
    const t = m.supported_module_types || [];
    if (t.some((x) => REGISTERED.includes(x))) return "mc_registered";
    if (t.length && t.every((x) => x === "soldered")) return "mc_soldered";
    if (m.ecc === true) return "mc_ecc_unbuffered";
    if (m.ecc === false) return "mc_standard";
    return t.length ? "mc_unbuffered" : null;
  }

  // CPU maker, from the CPU families and processor names of the record, else from an unambiguous socket name
  // (LGA sockets are Intel's except AMD's LGA1718 = AM5, LGA4094 = SP3, LGA6096 = SP5, LGA4844 = SP6 and Ampere's LGA4926)
  const CPU_MAKERS = [["Intel", /\b(xeon|core|pentium|celeron|atom|intel)\b|^(ald-|twl-)?n\d{2,3}\b/i],
    ["AMD", /\b(epyc|ryzen|threadripper|opteron|athlon|amd)\b|\ba(4|6|8|9|10|12)-\d{4}/i], ["NVIDIA", /\b(nvidia|grace)\b/i],
    ["Ampere", /\b(ampere|altra)\b/i], ["Qualcomm", /\b(snapdragon|qualcomm)\b/i]];
  const AMD_SOCKETS = /^(am4|am5|sp3|sp5|sp6|sp7|str5|swrx8|strx4|tr4|lga1718|lga4094|lga6096|lga4844)$/i;
  function cpuMakers(v) {
    const names = [...(v.cpu_support || []).map((c) => c.family), ...(v.cpu_options || []).map((c) => c.name)];
    const found = uniq(names.flatMap((n) => CPU_MAKERS.filter(([, re]) => re.test(n || "")).map(([m]) => m)));
    if (found.length) return found;
    const s = v.socket || "";
    if (AMD_SOCKETS.test(s)) return ["AMD"];
    if (/^lga\d/i.test(s) && !/^lga4926/i.test(s)) return ["Intel"];
    return [];
  }

  // key, group, kind ("set" | "min"), value(s) of a row, threshold list for "min", sort for "set"
  const FACETS = [
    { key: "vendor", group: "general", kind: "set", get: (r) => [r.entry.record.manufacturer] },
    { key: "category", group: "general", kind: "set", get: (r) => [r.entry.record.category] },
    { key: "chassis", group: "general", kind: "set", get: (r) => [variantOf(r).chassis_type] },
    { key: "form_factor", group: "general", kind: "set", get: (r) => [variantOf(r).form_factor] },
    { key: "status", group: "general", kind: "set", get: (r) => [r.entry.draft ? "draft" : "curated"] },
    { key: "missing", group: "general", kind: "set", get: (r) => {
      const cov = derivedOf(r).coverage || {};
      const miss = Object.entries(cov).filter(([, ok]) => !ok).map(([g]) => g);
      return Object.keys(cov).length ? (miss.length ? miss : ["complete"]) : [];
    } },
    { key: "cpu_maker", group: "cpu", kind: "set", get: (r) => cpuMakers(variantOf(r)) },
    { key: "socket", group: "cpu", kind: "set", get: (r) => [variantOf(r).socket] },
    { key: "cpu_count", group: "cpu", kind: "set", sort: "num", get: (r) => [variantOf(r).cpu_socket_count] },
    { key: "cpu_family", group: "cpu", kind: "set", get: (r) => (variantOf(r).cpu_support || []).map((c) => c.family) },
    { key: "cpu_gen", group: "cpu", kind: "set", sort: "num",
      get: (r) => [maxOf((variantOf(r).cpu_support || []).map((c) => c.pcie_gen))] },
    { key: "cpu_model", group: "cpu", kind: "set", get: (r) => (variantOf(r).cpu_options || []).map((c) => c.name) },
    { key: "npu", group: "cpu", kind: "set", get: (r) => { const n = variantOf(r).npu || {}; return [n.tops || n.name ? "npu" : null]; } },
    { key: "mem_type", group: "memory", kind: "set", get: (r) => [(variantOf(r).memory || {}).type] },
    { key: "ecc", group: "memory", kind: "set", get: (r) => {
      const e = (variantOf(r).memory || {}).ecc;
      return [e === true ? "ecc" : e === false ? "non_ecc" : null];
    } },
    { key: "mem_class", group: "memory", kind: "set", get: (r) => [memClass(variantOf(r).memory || {})] },
    { key: "module_type", group: "memory", kind: "set", get: (r) => (variantOf(r).memory || {}).supported_module_types || [] },
    { key: "dimm_min", group: "memory", kind: "min", steps: [2, 4, 8, 12, 16, 24, 32, 48],
      get: (r) => num((variantOf(r).memory || {}).dimm_slots) },
    { key: "cap_min", group: "memory", kind: "min", steps: [32, 64, 128, 256, 512, 1024, 2048, 4096, 8192],
      get: (r) => num((variantOf(r).memory || {}).max_capacity_gib) },
    { key: "channels", group: "memory", kind: "set", sort: "num", get: (r) => [(variantOf(r).memory || {}).channels_per_cpu] },
    { key: "mts_min", group: "memory", kind: "min", steps: [2133, 2400, 2666, 2933, 3200, 4800, 5600, 6400],
      get: (r) => num((variantOf(r).memory || {}).max_mts) },
    { key: "slots_min", group: "pcie", kind: "min", steps: [1, 2, 3, 4, 5, 6, 7, 8, 10],
      get: (r) => { const s = variantOf(r).slots || []; return s.length ? s.length : null; } },
    { key: "x16_min", group: "pcie", kind: "min", steps: [1, 2, 3, 4, 6, 8],
      get: (r) => { const s = variantOf(r).slots || []; return s.length ? s.filter((x) => x.electrical_lanes_max === 16).length : null; } },
    { key: "slot_gen", group: "pcie", kind: "set", sort: "num",
      get: (r) => [maxOf((variantOf(r).slots || []).map((s) => s.generation))] },
    { key: "gpu_min", group: "pcie", kind: "min", steps: [1, 2, 4, 6, 8, 10],
      get: (r) => num((variantOf(r).gpu || {}).max_gpu_count) },
    { key: "igpu", group: "cpu", kind: "set",
      get: (r) => (variantOf(r).gpu_options || []).filter((g) => g.kind === "integrated")
        .map((g) => g.name.replace(/\bgraphics\b/g, "Graphics")) },
    { key: "gpu_model", group: "pcie", kind: "set",
      get: (r) => (variantOf(r).gpu_options || []).filter((g) => g.kind === "discrete").map((g) => g.name) },
    { key: "m2_min", group: "storage", kind: "min", steps: [1, 2, 3, 4, 6, 8], get: (r) => storageCount(variantOf(r), "m2") },
    { key: "sata_min", group: "storage", kind: "min", steps: [2, 4, 6, 8, 12, 16], get: (r) => storageCount(variantOf(r), "sata") },
    { key: "storage_kind", group: "storage", kind: "set", get: (r) => (variantOf(r).storage || []).map((s) => s.kind) },
    { key: "psu_min", group: "power", kind: "min", steps: [300, 500, 800, 1000, 1300, 1600, 2000, 3000],
      get: (r) => { const p = variantOf(r).power || {}; return num(p.max_psu_w) != null ? p.max_psu_w : maxOf(p.psu_watts || []); } },
  ];
  const GROUP_ORDER = ["general", "cpu", "memory", "pcie", "storage", "power"];
  const BY_KEY = Object.fromEntries(FACETS.map((f) => [f.key, f]));

  // active filters: { facetKey: [values as strings] }
  function matchOne(f, row, values) {
    if (f.kind === "min") {
      const n = f.get(row);
      return n != null && n >= Number(values[0]);
    }
    const have = uniq(f.get(row)).map(String);
    return values.some((v) => have.includes(v));
  }
  function matches(row, active, skip) {
    for (const [k, vals] of Object.entries(active)) {
      if (k === skip || !vals.length || !BY_KEY[k]) continue;
      if (!matchOne(BY_KEY[k], row, vals)) return false;
    }
    return true;
  }
  function filter(rows, active) { return rows.filter((r) => matches(r, active, null)); }

  // per facet: [{ value, count, on }] — values with count 0 are left out unless selected
  function counts(rows, active) {
    const out = {};
    for (const f of FACETS) {
      const base = rows.filter((r) => matches(r, active, f.key));
      const sel = (active[f.key] || []).map(String);
      let items;
      if (f.kind === "min") {
        items = f.steps.map((s) => ({ value: String(s), count: base.filter((r) => { const n = f.get(r); return n != null && n >= s; }).length }));
      } else {
        const c = new Map();
        for (const r of base) for (const v of uniq(f.get(r)).map(String)) c.set(v, (c.get(v) || 0) + 1);
        items = [...c.entries()].map(([value, count]) => ({ value, count }));
        items.sort(f.sort === "num" ? (a, b) => Number(a.value) - Number(b.value)
                                    : (a, b) => b.count - a.count || (a.value < b.value ? -1 : 1));
      }
      for (const v of sel) if (!items.some((i) => i.value === v)) items.push({ value: v, count: 0 });
      out[f.key] = items.filter((i) => i.count > 0 || sel.includes(i.value)).map((i) => ({ ...i, on: sel.includes(i.value) }));
    }
    return out;
  }

  // URL form: "vendor:asus,dell;mem_type:DDR5" (values URI-encoded)
  function encode(active) {
    return Object.entries(active).filter(([, v]) => v.length)
      .map(([k, v]) => `${k}:${v.map(encodeURIComponent).join(",")}`).join(";");
  }
  function decode(s) {
    const out = {};
    for (const part of (s || "").split(";")) {
      const i = part.indexOf(":");
      if (i < 1) continue;
      const k = part.slice(0, i);
      if (!BY_KEY[k]) continue;
      const vals = part.slice(i + 1).split(",").filter(Boolean).map((x) => { try { return decodeURIComponent(x); } catch (_) { return x; } });
      if (vals.length) out[k] = BY_KEY[k].kind === "min" ? vals.slice(0, 1) : vals;
    }
    return out;
  }

  const api = { FACETS, GROUP_ORDER, BY_KEY, filter, counts, encode, decode, matches };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else window.HwdbFacets = api;
})();
