"""Performance measurements (printed, not asserted).

Marked slow and skipped by default. Run with:  pytest -m slow -s
"""
import random
import time

import pytest

from conftest import check_invariants, pack

pytestmark = pytest.mark.slow


def _timed(bins, items):
    t = time.perf_counter()
    p, inp = pack(bins, items)
    dt = time.perf_counter() - t
    check_invariants(p, inp)
    placed = sum(len(b.items) for b in p.bins)
    return dt, placed, len(p.unfit_items)


def _rand_items(n, seed, lo=5, hi=30):
    r = random.Random(seed)
    return [(r.randint(lo, hi), r.randint(lo, hi), r.randint(lo, hi)) for _ in range(n)]


@pytest.mark.parametrize("n", [50, 100, 200, 500])
def test_perf_single_large_bin_all_fit(n):
    dt, placed, unfit = _timed([(1000, 1000, 1000)], _rand_items(n, n))
    print(f"\n[perf] 1 bin 1000^3, {n} random items: {dt:.2f}s placed={placed} unfit={unfit}")


@pytest.mark.parametrize("n", [50, 200, 500])
def test_perf_app_default_bins(n):
    # same as the app with no custom bin: 5 x (100x50x50)
    dt, placed, unfit = _timed([(100, 50, 50)] * 5, _rand_items(n, 1000 + n))
    print(f"\n[perf] 5 default bins, {n} random items: {dt:.2f}s placed={placed} unfit={unfit}")


@pytest.mark.parametrize("n", [50, 200, 500])
def test_perf_identical_boxes(n):
    dt, placed, unfit = _timed([(100, 100, 100)], [(10, 10, 10)] * n)
    print(f"\n[perf] 1 bin 100^3, {n} identical 10^3 boxes: {dt:.2f}s placed={placed} unfit={unfit}")


def test_perf_visualizer_500_items():
    from visualizer import visualize_bin
    p, _ = pack([(100, 100, 100)], [(10, 10, 10)] * 500)
    t = time.perf_counter()
    fig = visualize_bin(p.bins[0])
    dt = time.perf_counter() - t
    t = time.perf_counter()
    js = fig.to_json()
    dt2 = time.perf_counter() - t
    print(f"\n[perf] visualize_bin(500 items): build {dt:.2f}s, to_json {dt2:.2f}s, {len(js)//1024} KB")


def test_perf_app_end_to_end_200_items():
    from test_app_smoke import new_app, upload_items, btn
    r = random.Random(7)
    rows = "\n".join(f"I{k},{r.randint(5,30)},{r.randint(5,30)},{r.randint(5,30)},1" for k in range(200))
    at = new_app()
    assert upload_items(at, "many.csv", ("name,w,h,d,qty\n" + rows + "\n").encode())
    t = time.perf_counter()
    btn(at, "RUN OPTIMIZATION").click().run()
    dt = time.perf_counter() - t
    print(f"\n[perf] AppTest RUN OPTIMIZATION with 200 items: {dt:.2f}s exception={bool(at.exception)}")
