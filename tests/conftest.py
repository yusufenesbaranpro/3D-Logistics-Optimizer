"""Shared fixtures/helpers for the 3D-Logistics-Optimizer test suite.

Repo modules are imported via sys.path. Pure helper functions from app.py
are extracted with `ast` so that the Streamlit UI code at module level is not
executed.
"""
import ast
import io
import itertools
import json
import os
import sys
import xml.etree.ElementTree as ET
from io import BytesIO, StringIO

import pandas as pd
import pytest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if REPO not in sys.path:
    sys.path.insert(0, REPO)

from packer import Bin, Item, Packer  # noqa: E402

APP_PATH = os.path.join(REPO, "app.py")
EXAMPLES = os.path.join(REPO, "examples")
ROOT_CSV = os.path.join(REPO, "Item_Name,Width_cm,Height_cm,Depth_.csv")
# The furniture CSV at the repo root has an unusual name and may be moved;
# tests that use it are skipped when it is not there.
requires_root_csv = pytest.mark.skipif(not os.path.exists(ROOT_CSV), reason="root furniture CSV not present")

APP_FUNCS = [
    "parse_csv", "parse_excel", "parse_xml", "parse_json",
    "parse_uploaded_file", "normalize_columns",
    "validate_items_df", "validate_bins_df",
]


def _load_app_functions():
    src = open(APP_PATH, encoding="utf-8").read()
    tree = ast.parse(src)
    funcs = [n for n in tree.body if isinstance(n, ast.FunctionDef)]
    found = {f.name for f in funcs}
    # Module-level imports (except streamlit) and constant assignments that the
    # helpers depend on (MAX_*, _TR_FOLD, ...). UI calls are expressions/with
    # blocks and are not picked up.
    support = [n for n in tree.body
               if (isinstance(n, (ast.Import, ast.ImportFrom))
                   and not any(a.name.startswith('streamlit') for a in n.names)
                   and getattr(n, 'module', '') not in ('packer', 'visualizer'))
               or (isinstance(n, ast.Assign) and all(isinstance(t, ast.Name) and (t.id.isupper() or t.id.startswith('_')) for t in n.targets))]
    funcs = support + funcs
    missing = set(APP_FUNCS) - found
    assert not missing, f"app.py no longer defines {missing}"
    mod = ast.Module(body=funcs, type_ignores=[])
    ns = {"pd": pd, "json": json, "ET": ET, "BytesIO": BytesIO, "StringIO": StringIO}
    exec(compile(mod, APP_PATH, "exec"), ns)
    return ns


APP = _load_app_functions()


class FakeUpload(io.BytesIO):
    """Mimics streamlit's UploadedFile (BytesIO + .name)."""

    def __init__(self, name: str, data: bytes):
        super().__init__(data)
        self.name = name


def upload(name, data):
    if isinstance(data, str):
        data = data.encode("utf-8")
    return FakeUpload(name, data)


def import_items(name, data):
    """Full app import pipeline for items: parse -> normalize -> validate."""
    df = APP["parse_uploaded_file"](upload(name, data))
    df = APP["normalize_columns"](df)
    return APP["validate_items_df"](df)


def import_bins(name, data):
    df = APP["parse_uploaded_file"](upload(name, data))
    df = APP["normalize_columns"](df)
    return APP["validate_bins_df"](df)


# ───────────────────────── packer helpers ─────────────────────────

def make_packer(bins, items):
    """bins: list of (w,h,d) or (name,w,h,d[,max_weight]); items: list of (w,h,d) or (name,w,h,d[,weight])."""
    p = Packer()
    for k, b in enumerate(bins):
        if isinstance(b[0], str):
            p.add_bin(Bin(*b))
        else:
            p.add_bin(Bin(f"bin{k}", *b))
    for k, it in enumerate(items):
        if isinstance(it[0], str):
            p.add_item(Item(*it))
        else:
            p.add_item(Item(f"item{k}", *it))
    return p


def pack(bins, items, **kw):
    p = make_packer(bins, items)
    inputs = list(p.items)
    p.pack(**kw)
    return p, inputs


def overlap_volume(a, b):
    pa, da = a.position, a.get_dimension()
    pb, db = b.position, b.get_dimension()
    v = 1.0
    for k in range(3):
        lo = max(pa[k], pb[k])
        hi = min(pa[k] + da[k], pb[k] + db[k])
        if hi <= lo:
            return 0.0
        v *= hi - lo
    return v


def check_invariants(packer, inputs, eps=1e-9):
    """Assert the core correctness invariants of a packing result."""
    placed = [it for b in packer.bins for it in b.items]
    unfit = list(packer.unfit_items)

    # 1. conservation: every input item is placed exactly once OR unfitted exactly once
    ids_in = [id(i) for i in inputs]
    ids_out = [id(i) for i in placed] + [id(i) for i in unfit]
    assert len(ids_out) == len(set(ids_out)), "an item appears more than once in the result"
    assert sorted(ids_in) == sorted(ids_out), (
        f"item lost/duplicated: {len(inputs)} in, {len(placed)} placed + {len(unfit)} unfit")

    for b in packer.bins:
        for it in b.items:
            d = it.get_dimension()
            # 2. rotation is a permutation of the original dimensions
            assert sorted(d) == sorted([it.width, it.height, it.depth])
            # 3. inside the bin
            for k, size in enumerate((b.width, b.height, b.depth)):
                assert it.position[k] >= -eps, f"{it.name} has negative coordinate {it.position}"
                assert it.position[k] + d[k] <= size + eps, (
                    f"{it.name} at {it.position} dims {d} exceeds bin {b.name} "
                    f"({b.width}x{b.height}x{b.depth})")
        # 4. no pairwise overlap (positive-volume intersection)
        for a, c in itertools.combinations(b.items, 2):
            ov = overlap_volume(a, c)
            assert ov <= eps, f"{a.name}@{a.position} overlaps {c.name}@{c.position} (vol {ov})"
        # 5. utilisation consistent and <= 100 %
        packed_vol = sum(i.get_volume() for i in b.items)
        rotated_vol = sum(i.get_dimension()[0] * i.get_dimension()[1] * i.get_dimension()[2] for i in b.items)
        assert abs(packed_vol - rotated_vol) <= 1e-6 * max(1, packed_vol)
        assert packed_vol <= b.get_volume() * (1 + 1e-9)
        # 6. weight limit respected
        if b.max_weight > 0:
            assert b.get_total_weight() <= b.max_weight + eps
    return placed, unfit


@pytest.fixture
def app_funcs():
    return APP
