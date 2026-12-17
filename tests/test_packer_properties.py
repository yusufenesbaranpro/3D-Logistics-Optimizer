"""Property-style (randomised, fixed-seed) invariant checks for packer.py."""
import random

import pytest

from conftest import check_invariants, pack
from packer import EPS

N_CASES = 400


def _random_case(seed):
    r = random.Random(seed)
    n_bins = r.randint(0, 3)
    bins = []
    for k in range(n_bins):
        mw = r.choice([0, 0, r.randint(5, 200)])
        bins.append((f"B{k}", r.randint(1, 50), r.randint(1, 50), r.randint(1, 50), mw))
    items = []
    for k in range(r.randint(0, 40)):
        items.append((f"I{k}", r.randint(1, 30), r.randint(1, 30), r.randint(1, 30), r.randint(0, 20)))
    return bins, items


@pytest.mark.parametrize("seed", range(N_CASES))
def test_random_integer_cases_keep_invariants(seed):
    bins, items = _random_case(seed)
    p, inp = pack(bins, items)
    check_invariants(p, inp)


@pytest.mark.parametrize("seed", range(100))
def test_random_float_cases_keep_invariants(seed):
    """Floats with 1 decimal (typical cm/m input). Invariants must still hold
    (the packer may be pessimistic, but must never overlap/overflow)."""
    r = random.Random(10_000 + seed)
    bins = [(round(r.uniform(1, 30), 1), round(r.uniform(1, 30), 1), round(r.uniform(1, 30), 1))
            for _ in range(r.randint(1, 3))]
    items = [(round(r.uniform(0.1, 15), 1), round(r.uniform(0.1, 15), 1), round(r.uniform(0.1, 15), 1))
             for _ in range(r.randint(1, 30))]
    p, inp = pack(bins, items)
    check_invariants(p, inp)


@pytest.mark.parametrize("seed", range(100))
def test_unpacked_items_really_do_not_fit_alone(seed):
    """Sanity: an item reported unfitted must at least be too big for every
    *empty* bin OR the bins must be non-empty (FFD may legitimately fail later)."""
    bins, items = _random_case(seed)
    p, inp = pack(bins, items)
    for it in p.unfit_items:
        s = sorted([it.width, it.height, it.depth])
        for b in p.bins:
            fits_empty = all(a <= c for a, c in zip(s, sorted([b.width, b.height, b.depth])))
            weight_ok = b.max_weight == 0 or it.weight <= b.max_weight
            if fits_empty and weight_ok:
                assert b.items, f"{it.string()} fits empty bin {b.name} but the bin stayed empty"


def _guillotine(r, w, h, d, depth):
    """Recursively split a box -> a perfectly packable item set."""
    if depth == 0 or (w <= 1 and h <= 1 and d <= 1) or r.random() < 0.15:
        return [(w, h, d)]
    axis = r.choice([a for a, s in enumerate((w, h, d)) if s > 1] or [0])
    size = (w, h, d)[axis]
    if size <= 1:
        return [(w, h, d)]
    cut = r.randint(1, size - 1)
    a, b = list((w, h, d)), list((w, h, d))
    a[axis], b[axis] = cut, size - cut
    return _guillotine(r, *a, depth - 1) + _guillotine(r, *b, depth - 1)


def test_quality_on_perfectly_packable_instances(record_property):
    """Informational: on instances that are known to fit 100 %, how often does
    the FFD heuristic find a complete packing?  (No hard assertion beyond invariants.)"""
    complete, fills = 0, []
    n = 150
    for seed in range(n):
        r = random.Random(50_000 + seed)
        W, H, D = r.randint(4, 20), r.randint(4, 20), r.randint(4, 20)
        items = _guillotine(r, W, H, D, depth=4)
        r.shuffle(items)
        p, inp = pack([(W, H, D)], items)
        check_invariants(p, inp)
        vol = sum(i.get_volume() for i in p.bins[0].items)
        fills.append(vol / (W * H * D))
        complete += not p.unfit_items
    avg = sum(fills) / len(fills)
    print(f"\n[quality] perfectly-packable instances: {complete}/{n} fully packed, "
          f"mean fill {avg:.1%}, min fill {min(fills):.1%}")
    record_property("complete", complete)
    record_property("mean_fill", avg)


def _base_support(b, it):
    if it.position[1] <= EPS:
        return 1.0
    d = it.get_dimension()
    area = 0.0
    for o in b.items:
        if o is it:
            continue
        od = o.get_dimension()
        if abs(o.position[1] + od[1] - it.position[1]) > EPS:
            continue
        ox = max(0, min(it.position[0] + d[0], o.position[0] + od[0]) - max(it.position[0], o.position[0]))
        oz = max(0, min(it.position[2] + d[2], o.position[2] + od[2]) - max(it.position[2], o.position[2]))
        area += ox * oz
    return area / (d[0] * d[2])


@pytest.mark.parametrize("seed", range(300))
def test_support_invariant_every_raised_item_has_75pct_support(seed):
    """Every placed item with y > EPS rests >= 75% of its base on top faces below."""
    bins, items = _random_case(seed)
    p, inp = pack(bins, items)
    for b in p.bins:
        for it in b.items:
            assert _base_support(b, it) >= 0.75 - 1e-9, (it.name, it.position, it.get_dimension())


@pytest.mark.parametrize("seed", range(60))
def test_support_invariant_float_cases(seed):
    r = random.Random(20_000 + seed)
    bins = [(round(r.uniform(5, 30), 1),) * 1 + (round(r.uniform(5, 30), 1), round(r.uniform(5, 30), 1))]
    items = [(round(r.uniform(0.5, 10), 1), round(r.uniform(0.5, 10), 1), round(r.uniform(0.5, 10), 1))
             for _ in range(r.randint(1, 30))]
    p, inp = pack(bins, items)
    check_invariants(p, inp, eps=1e-6)
    for b in p.bins:
        for it in b.items:
            assert _base_support(b, it) >= 0.75 - 1e-9


@pytest.mark.parametrize("seed", range(60))
def test_pack_twice_gives_identical_result(seed):
    bins, items = _random_case(seed)
    p, inp = pack(bins, items)
    snap = lambda: ([[(i.name, tuple(i.position), i.rotation_type) for i in b.items] for b in p.bins],
                    [i.name for i in p.unfit_items])
    first = snap()
    p.pack()
    assert snap() == first
    check_invariants(p, inp)


@pytest.mark.parametrize("seed", range(60))
def test_bins_keep_insertion_order(seed):
    bins, items = _random_case(seed)
    p, inp = pack(bins, items)
    assert [b.name for b in p.bins] == [b[0] for b in bins]
