"""Tests for services.py (packing workflow, statistics, export) and the
weight / load-limit columns of the import pipeline."""
import pandas as pd

from conftest import check_invariants, import_bins, import_items
from services import (
    DEFAULT_BIN_COUNT, PLACEMENT_COLUMNS, bin_stats, build_and_pack,
    placements_dataframe, unfit_reason, unfitted_dataframe,
)
from packer import Bin, Item


def items(*rows):
    return [dict(zip(['name', 'w', 'h', 'd', 'qty', 'weight'], r)) for r in rows]


def test_default_bins_used_when_none_given():
    p = build_and_pack(items(('A', 10, 10, 10, 2, 0)), [], {'w': 50, 'h': 50, 'd': 50})
    assert len(p.bins) == DEFAULT_BIN_COUNT
    assert [b.name for b in p.bins] == [f"Container {i}" for i in range(1, DEFAULT_BIN_COUNT + 1)]
    assert sum(len(b.items) for b in p.bins) == 2


def test_custom_bins_replace_defaults_and_keep_order():
    bins = [{'w': 30, 'h': 30, 'd': 30}, {'w': 10, 'h': 10, 'd': 10}]
    p = build_and_pack(items(('A', 10, 10, 10, 1, 0)), bins, {'w': 99, 'h': 99, 'd': 99})
    assert [(b.name, b.width) for b in p.bins] == [("Container 1", 30), ("Container 2", 10)]


def test_weight_limit_is_respected():
    bins = [{'w': 100, 'h': 100, 'd': 100, 'max_weight': 25}]
    p = build_and_pack(items(('Heavy', 10, 10, 10, 5, 10.0)), bins)
    assert len(p.bins[0].items) == 2          # 2 × 10 kg ≤ 25 kg, a third would exceed it
    assert len(p.unfit_items) == 3
    assert bin_stats(p.bins[0])['weight'] == 20.0


def test_zero_max_weight_means_no_limit():
    bins = [{'w': 100, 'h': 100, 'd': 100, 'max_weight': 0}]
    p = build_and_pack(items(('Heavy', 10, 10, 10, 5, 1000.0)), bins)
    assert len(p.bins[0].items) == 5 and not p.unfit_items


def test_bin_stats():
    p = build_and_pack(items(('A', 10, 10, 10, 2, 1.5)), [{'w': 20, 'h': 10, 'd': 10, 'max_weight': 50}])
    s = bin_stats(p.bins[0])
    assert s == {'items': 2, 'utilization': 100.0, 'volume': 2000, 'weight': 3.0, 'max_weight': 50}


def test_placements_dataframe_matches_packer():
    rows = items(('A', 10, 20, 30, 3, 2.0), ('B', 5, 5, 5, 4, 0))
    p = build_and_pack(rows, [{'w': 60, 'h': 60, 'd': 60}])
    df = placements_dataframe(p)
    assert list(df.columns) == PLACEMENT_COLUMNS
    assert len(df) == sum(len(b.items) for b in p.bins) == 7
    for _, r in df.iterrows():
        assert r.x + r.width <= 60 + 1e-6 and r.y + r.height <= 60 + 1e-6 and r.z + r.depth <= 60 + 1e-6
        # the oriented size is a permutation of the item's own size
        original = (10, 20, 30) if r['item'] == 'A' else (5, 5, 5)
        assert sorted((r.width, r.height, r.depth)) == sorted(original)
    assert df.loc[df['item'] == 'A', 'weight'].eq(2.0).all()
    csv = df.to_csv(index=False)
    assert csv.splitlines()[0] == ",".join(PLACEMENT_COLUMNS)


def test_placements_dataframe_empty():
    p = build_and_pack([], [{'w': 10, 'h': 10, 'd': 10}])
    df = placements_dataframe(p)
    assert df.empty and list(df.columns) == PLACEMENT_COLUMNS


def test_unfit_reasons():
    bins = [Bin("C1", 10, 10, 10, max_weight=5)]
    assert unfit_reason(Item("Big", 20, 1, 1), bins) == "Larger than every container"
    assert unfit_reason(Item("Heavy", 1, 1, 1, weight=9), bins) == "Heavier than every container's load limit"
    assert unfit_reason(Item("Ok", 1, 1, 1, weight=1), bins) == "No space or load capacity left"
    # rotation counts: 1×1×10 fits a 10×10×10 container in some orientation
    assert unfit_reason(Item("Long", 1, 10, 1), [Bin("C", 10, 1, 1)]) == "No space or load capacity left"


def test_unfitted_dataframe_groups_and_counts():
    rows = items(('Big', 200, 1, 1, 3, 0), ('Fits', 10, 10, 10, 1, 0))
    p = build_and_pack(rows, [{'w': 10, 'h': 10, 'd': 10}])
    df = unfitted_dataframe(p)
    assert df.to_dict('records') == [{'item': 'Big', 'width': 200, 'height': 1, 'depth': 1, 'weight': 0.0,
                                      'reason': 'Larger than every container', 'count': 3}]
    assert unfitted_dataframe(build_and_pack(items(('A', 1, 1, 1, 1, 0)), [{'w': 5, 'h': 5, 'd': 5}])).empty


def test_invariants_hold_with_weights():
    rows = items(('A', 7, 3, 5, 20, 2.5), ('B', 4, 4, 4, 30, 1.0))
    p = build_and_pack(rows, [{'w': 20, 'h': 20, 'd': 20, 'max_weight': 40}, {'w': 15, 'h': 15, 'd': 15}])
    check_invariants(p, list(p.items))
    assert p.bins[0].get_total_weight() <= 40


# ───────────────────────── import: weight columns ─────────────────────────

def test_item_weight_column_imported_and_defaulted():
    ok, msg, df = import_items("x.csv", "name,w,h,d,qty,weight\nA,1,1,1,2,3.5\nB,1,1,1,1,\n")
    assert ok, msg
    assert df['weight'].tolist() == [3.5, 0.0]
    ok, msg, df = import_items("x.csv", "name,w,h,d\nA,1,1,1\n")
    assert ok and df['weight'].tolist() == [0.0]


def test_turkish_weight_header_and_negative_weight_rejected():
    ok, msg, df = import_items("x.csv", "isim;en;boy;yükseklik;adet;Ağırlık (kg)\nA;1;1;1;1;2,5\nB;1;1;1;1;-1\n")
    assert ok, msg
    assert df['weight'].tolist() == [2.5]
    assert "1 rows rejected" in msg


def test_container_max_weight_column():
    ok, msg, df = import_bins("b.csv", "w,h,d,max_weight\n10,10,10,500\n20,20,20,\n")
    assert ok, msg
    assert df['max_weight'].tolist() == [500.0, 0.0]
    # a plain 'weight' / 'kapasite' column on a container is its load limit
    ok, _, df = import_bins("b.csv", "w,h,d,weight\n10,10,10,70\n")
    assert df['max_weight'].tolist() == [70.0]
    ok, _, df = import_bins("b.csv", "en,boy,yükseklik,Kapasite\n10,10,10,80\n")
    assert df['max_weight'].tolist() == [80.0]


def test_validated_columns_are_exact():
    _, _, items_df = import_items("x.csv", "name,w,h,d,qty,colour\nA,1,1,1,1,red\n")
    assert list(items_df.columns) == ['name', 'w', 'h', 'd', 'qty', 'weight']
    _, _, bins_df = import_bins("b.csv", "w,h,d,label\n1,1,1,x\n")
    assert list(bins_df.columns) == ['w', 'h', 'd', 'max_weight']
