"""Deterministic unit tests for packer.py (Item / Bin / Packer)."""
import math

import pytest

from conftest import Bin, Item, Packer, check_invariants, make_packer, pack


# ───────────── Item / Bin primitives ─────────────

def test_item_rotations_are_all_six_permutations():
    it = Item("x", 1, 2, 3)
    dims = set()
    for r in range(6):
        it.rotation_type = r
        dims.add(tuple(it.get_dimension()))
    assert dims == {(1, 2, 3), (1, 3, 2), (2, 1, 3), (2, 3, 1), (3, 1, 2), (3, 2, 1)}


def test_item_volume_and_bin_volume():
    assert Item("x", 2, 3, 4).get_volume() == 24
    assert Bin("b", 2, 3, 4).get_volume() == 24


def test_bin_intersect_touching_faces_is_not_overlap():
    b = Bin("b", 10, 10, 10)
    a = Item("a", 5, 5, 5)
    assert b.put_item(a, [0, 0, 0])
    c = Item("c", 5, 5, 5)
    assert b.put_item(c, [5, 0, 0])        # touching face -> allowed
    d = Item("d", 5, 5, 5)
    assert not b.put_item(d, [4, 0, 0])    # overlapping -> rejected
    assert d.position == [0, 0, 0]          # position restored on failure


# ───────────── basic packing ─────────────

def test_single_item_fits_at_origin():
    p, inp = pack([(10, 10, 10)], [(2, 3, 4)])
    placed, unfit = check_invariants(p, inp)
    assert len(placed) == 1 and not unfit
    assert placed[0].position == [0, 0, 0]


def test_item_exactly_equal_to_bin():
    p, inp = pack([(10, 20, 30)], [(10, 20, 30)])
    placed, unfit = check_invariants(p, inp)
    assert len(placed) == 1 and not unfit


def test_item_exactly_equal_to_bin_but_rotated():
    p, inp = pack([(10, 20, 30)], [(30, 10, 20)])
    placed, unfit = check_invariants(p, inp)
    assert len(placed) == 1 and not unfit
    assert placed[0].get_dimension() == [10, 20, 30]


def test_item_too_large_is_unfitted():
    p, inp = pack([(10, 10, 10)], [(11, 1, 1), (2, 2, 2)])
    placed, unfit = check_invariants(p, inp)
    assert [i.name for i in unfit] == ["item0"]
    assert [i.name for i in placed] == ["item1"]


def test_item_too_large_in_every_rotation():
    # volume smaller than bin but longest side does not fit in any orientation
    p, inp = pack([(10, 10, 10)], [(12, 1, 1)])
    placed, unfit = check_invariants(p, inp)
    assert not placed and len(unfit) == 1


def test_rotation_needed_to_fit():
    # bin is 30 wide, 10 high, 10 deep; item given as 10x30x10 must lie down
    p, inp = pack([(30, 10, 10)], [(10, 30, 10)])
    placed, unfit = check_invariants(p, inp)
    assert len(placed) == 1
    assert placed[0].get_dimension() == [30, 10, 10]


def test_rotation_needed_for_multiple_items():
    p, inp = pack([(30, 10, 20)], [(10, 20, 30)] * 1 + [(20, 30, 10)])
    placed, unfit = check_invariants(p, inp)
    assert len(placed) == 1  # volume 6000 each, bin 6000 -> only one fits
    assert len(unfit) == 1


@pytest.mark.parametrize("n", [1, 2, 3, 4, 5])
def test_perfect_cube_lattice(n):
    p, inp = pack([(n, n, n)], [(1, 1, 1)] * (n ** 3))
    placed, unfit = check_invariants(p, inp)
    assert len(placed) == n ** 3 and not unfit


def test_bricks_fill_bin_exactly():
    p, inp = pack([(2, 2, 2)], [(2, 1, 1)] * 4)
    placed, unfit = check_invariants(p, inp)
    assert len(placed) == 4 and not unfit


def test_many_identical_items_overflow():
    # 10x10x10 bin, 5x5x5 boxes -> exactly 8 fit
    p, inp = pack([(10, 10, 10)], [(5, 5, 5)] * 20)
    placed, unfit = check_invariants(p, inp)
    assert len(placed) == 8 and len(unfit) == 12


def test_mixed_sizes_perfect_fill():
    p, inp = pack([(4, 2, 2)], [(2, 2, 2)] + [(1, 1, 1)] * 8)
    placed, unfit = check_invariants(p, inp)
    assert len(placed) == 9 and not unfit


def test_bigger_first_ordering():
    p, inp = pack([(10, 10, 10)], [(1, 1, 1), (5, 5, 5), (2, 2, 2)])
    check_invariants(p, inp)
    assert [i.name for i in p.items] == ["item1", "item2", "item0"]


# ───────────── empty inputs ─────────────

def test_no_bins_all_items_unfit():
    p, inp = pack([], [(1, 1, 1)] * 3)
    placed, unfit = check_invariants(p, inp)
    assert not placed and len(unfit) == 3


def test_no_items():
    p, inp = pack([(10, 10, 10)], [])
    placed, unfit = check_invariants(p, inp)
    assert not placed and not unfit


def test_nothing_at_all():
    p, inp = pack([], [])
    assert p.bins == [] and p.unfit_items == []


# ───────────── multiple bins ─────────────

def test_overflow_into_second_bin():
    p, inp = pack([(10, 10, 10), (10, 10, 10)], [(10, 10, 10)] * 3)
    placed, unfit = check_invariants(p, inp)
    assert [len(b.items) for b in p.bins] == [1, 1]
    assert len(unfit) == 1


def test_bins_keep_insertion_order_but_smallest_tried_first_and_item_goes_to_bin_where_it_fits():
    p, inp = pack([("big", 20, 20, 20), ("small", 5, 5, 5)], [(10, 10, 10), (5, 5, 5)])
    check_invariants(p, inp)
    # bins keep insertion order; they are only *tried* smallest-volume first
    assert [b.name for b in p.bins] == ["big", "small"]
    big, small = p.bins
    assert [i.name for i in small.items] == ["item1"]
    assert [i.name for i in big.items] == ["item0"]


def test_weight_limit_respected():
    p, inp = pack([("b", 100, 100, 100, 10)], [("a", 1, 1, 1, 6), ("b", 1, 1, 1, 6), ("c", 1, 1, 1, 4)])
    placed, unfit = check_invariants(p, inp)
    assert sum(i.weight for i in placed) <= 10
    assert len(unfit) == 1


# ───────────── float dimensions ─────────────

def test_integer_float_dimensions_work():
    p, inp = pack([(10.0, 10.0, 10.0)], [(5.0, 5.0, 5.0)] * 8)
    placed, unfit = check_invariants(p, inp)
    assert len(placed) == 8


def test_half_float_dimensions_work():
    # binary-exact fractions are fine
    p, inp = pack([(1.5, 1, 1)], [(0.5, 1, 1)] * 3)
    placed, unfit = check_invariants(p, inp)
    assert len(placed) == 3


@pytest.mark.parametrize("bin_w,item_w,n", [
    (0.3, None, None),   # 0.2 + 0.1
    (0.6, 0.2, 3),
    (1.2, 0.4, 3),
    (2.4, 0.8, 3),       # e.g. 2.4 m wide truck, 0.8 m wide pallets
])
def test_decimal_dimensions_that_fit_exactly(bin_w, item_w, n):
    """Regression: items that fit exactly must be accepted even when coordinates
    accumulate float error (0.8+0.8+0.8 = 2.4000000000000004); the packer uses EPS."""
    if item_w is None:
        items = [(0.2, 1, 1), (0.1, 1, 1)]
    else:
        items = [(item_w, 1, 1)] * n
    p, inp = pack([(bin_w, 1, 1)], items)
    placed, unfit = check_invariants(p, inp)
    assert not unfit, (f"{len(unfit)} item(s) rejected although they fit exactly: "
                       f"positions={[i.position for i in placed]}")


# ───────────── invalid dimensions ─────────────

@pytest.mark.parametrize("dims", [(-5, 5, 5), (5, -5, 5), (0, 5, 5), (0, 0, 0)])
def test_non_positive_item_dimensions_are_not_packed(dims):
    """An item with a zero/negative side is physically meaningless; it must not be
    reported as 'packed' (either reject it or put it in unfit_items)."""
    p, inp = pack([(10, 10, 10)], [dims] * 3)
    placed = [i for b in p.bins for i in b.items]
    assert not placed, f"{len(placed)} item(s) with dims {dims} were 'packed' at {[i.position for i in placed]}"


def test_negative_item_volume_corrupts_utilisation():
    p, inp = pack([(10, 10, 10)], [(-5, 5, 5)])
    vol = sum(i.get_volume() for i in p.bins[0].items)
    assert vol >= 0, f"bin reports packed volume {vol} (negative)"


def test_nan_dimension_item_is_unfit():
    p, inp = pack([(10, 10, 10)], [(math.nan, 1, 1)])
    assert len(p.unfit_items) == 1


def test_zero_size_bin_holds_nothing():
    p, inp = pack([(0, 10, 10)], [(1, 1, 1)])
    placed, unfit = check_invariants(p, inp)
    assert not placed and len(unfit) == 1


# ───────────── API robustness ─────────────

def test_pack_called_twice_keeps_invariants():
    """pack() is a public method; calling it twice must not leave the same item
    both inside a bin and in unfit_items."""
    p, inp = pack([(10, 10, 10)], [(5, 5, 5)] * 3)
    p.pack()
    check_invariants(p, inp)


# ───────────── P1 behaviour ─────────────

def test_pack_is_idempotent():
    items = [(f"i{k}", 3 + k % 4, 2 + k % 3, 4 + k % 5) for k in range(25)]
    p, inp = pack([("a", 12, 12, 12), ("b", 9, 9, 9)], items)
    snap = lambda: ([(b.name, [(i.name, tuple(i.position), i.rotation_type) for i in b.items]) for b in p.bins],
                    [i.name for i in p.unfit_items])
    first = snap()
    p.pack()
    assert snap() == first
    p.pack()
    assert snap() == first
    check_invariants(p, inp)


def test_bin_order_preserved_for_many_bins():
    sizes = [(30, 30, 30), (5, 5, 5), (20, 20, 20), (10, 10, 10)]
    bins = [(f"B{k}", *s) for k, s in enumerate(sizes)]
    p, inp = pack(bins, [("x", 4, 4, 4)])
    assert [b.name for b in p.bins] == ["B0", "B1", "B2", "B3"]
    assert [len(b.items) for b in p.bins] == [0, 1, 0, 0]   # smallest bin tried first


def test_smallest_bin_tried_first_and_overflow_goes_to_next():
    p, inp = pack([("big", 10, 10, 10), ("small", 5, 5, 5)], [("a", 5, 5, 5), ("b", 5, 5, 5)])
    assert [len(b.items) for b in p.bins] == [1, 1]
    assert p.bins[1].name == "small" and len(p.bins[1].items) == 1


def test_repeated_pack_with_different_support_override():
    p, inp = pack([(10, 10, 10)], [(10, 5, 10), (4, 4, 4)])
    p.pack(min_support_ratio=0)
    check_invariants(p, inp)
    p.pack(min_support_ratio=1)
    check_invariants(p, inp)


@pytest.mark.parametrize("bin_dims,items", [
    ((2.4, 1, 1), [(0.8, 1, 1)] * 3),
    ((0.9, 1, 1), [(0.3, 1, 1)] * 3),
    ((1.0, 1, 1), [(0.1, 1, 1)] * 10),
    ((3.3, 1, 1), [(1.1, 1, 1)] * 3),
    ((1, 1, 0.7), [(1, 1, 0.1)] * 7),
    ((1, 0.6, 1), [(1, 0.2, 1)] * 3),        # stacking in y
])
def test_decimal_tolerance_exact_fits(bin_dims, items):
    p, inp = pack([bin_dims], items)
    placed, unfit = check_invariants(p, inp, eps=1e-6)
    assert not unfit, f"unfitted {len(unfit)}: {[i.position for i in placed]}"


def test_tolerance_does_not_accept_real_overflow():
    p, inp = pack([(2.4, 1, 1)], [(0.8, 1, 1)] * 3 + [(0.01, 1, 1)])
    assert len(p.unfit_items) == 1


# ───────────── support check ─────────────

def _support_ratio(b, it):
    if it.position[1] <= 1e-6:
        return 1.0
    d = it.get_dimension()
    area = 0.0
    for o in b.items:
        if o is it:
            continue
        od = o.get_dimension()
        if abs(o.position[1] + od[1] - it.position[1]) > 1e-6:
            continue
        ox = max(0, min(it.position[0] + d[0], o.position[0] + od[0]) - max(it.position[0], o.position[0]))
        oz = max(0, min(it.position[2] + d[2], o.position[2] + od[2]) - max(it.position[2], o.position[2]))
        area += ox * oz
    return area / (d[0] * d[2])


def test_item_cannot_float_in_the_air():
    # A thin 1x10x10 plate sits on the floor; a second flat item cannot hover.
    p, inp = pack([(10, 10, 10)], [(10, 10, 10)] * 1 + [(5, 5, 5)])
    check_invariants(p, inp)
    for b in p.bins:
        for it in b.items:
            assert _support_ratio(b, it) >= 0.75 - 1e-9


def test_min_support_ratio_1_requires_full_support():
    p = make_packer([(10, 10, 10)], [(10, 4, 10), (7, 3, 7)])
    p.pack(min_support_ratio=1.0)
    for b in p.bins:
        for it in b.items:
            assert _support_ratio(b, it) >= 1 - 1e-9


def test_supported_stack_is_allowed():
    p, inp = pack([(10, 10, 10)], [(10, 5, 10), (10, 5, 10)])
    placed, unfit = check_invariants(p, inp)
    assert not unfit
    assert sorted(i.position[1] for i in placed) == [0, 5]


def test_narrow_item_on_wide_base_is_supported_when_ratio_met():
    # 8x8 base on a 10x10 plate: 100% supported; fits in a 10x10x10 bin
    p, inp = pack([(10, 10, 10)], [(10, 5, 10), (8, 5, 8)])
    placed, unfit = check_invariants(p, inp)
    assert not unfit


def test_overhang_beyond_support_is_rejected():
    # Bin 10 wide, 1 tall layers: a 10x5x10 box and a second 10x5x10 stack; but a
    # box half-hanging off a 5-wide column is below the 75% rule.
    p = Packer()
    p.add_bin(Bin("b", 10, 10, 10))
    base = Item("base", 5, 5, 10)
    top = Item("top", 10, 5, 10)         # only 50% supported by base if placed on it
    # The packer may rotate; use put_item directly for a deterministic check.
    assert p.bins[0].put_item(base, [0, 0, 0], 0.75)
    assert not p.bins[0].put_item(top, [0, 5, 0], 0.75)
    top2 = Item("top2", 6, 5, 10)       # 5/6 = 83% supported
    assert p.bins[0].put_item(top2, [0, 5, 0], 0.75)
