"""Rows of vendor graphics tables that are not GPUs: a feature, a piece of the column header, the remark line."""

from __future__ import annotations

import re

NOT_A_GPU_RE = re.compile(r"\bcores$|\bvideo (?:de|en)coder|^ai tops\b|\bkey features$|^remarks?$", re.I)


def drop_non_gpus(rec: dict) -> dict:
    """drafts written by an extractor before 2026.12.06-10 still hold such rows: they and their claims are left out
    when drafts are loaded (validate, export, site), whether or not the model was extracted again"""
    for v in rec.get("variants") or [] if isinstance(rec, dict) else []:
        bad = {g.get("label") for g in v.get("gpu_options") or [] if NOT_A_GPU_RE.search(str(g.get("name") or ""))}
        if bad:
            v["gpu_options"] = [g for g in v["gpu_options"] if g.get("label") not in bad]
            v["claims"] = [c for c in v.get("claims") or [] if not (
                str(c.get("field")).startswith("gpu_options.") and c["field"].split(".")[1] in bad)]
    return rec
