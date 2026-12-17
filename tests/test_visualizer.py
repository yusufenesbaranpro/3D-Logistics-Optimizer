"""Tests for visualizer.py (Plotly figure construction).

Self-contained on purpose (does not import conftest helpers) so it keeps
working while app.py is being refactored.
"""
import json
import math
import os
import sys
import time

import plotly.graph_objects as go
import pytest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if REPO not in sys.path:
    sys.path.insert(0, REPO)

from packer import Bin, Item, Packer  # noqa: E402
from visualizer import ITEM_COLORS, get_cube_mesh, get_cube_wireframe, visualize_bin  # noqa: E402


def pack(bin_dims, items):
    """items: list of (name, w, h, d[, weight]) tuples. Returns the packed Bin."""
    p = Packer()
    p.add_bin(Bin("b", *bin_dims))
    for it in items:
        p.add_item(Item(*it))
    p.pack()
    return p.bins[0]


def meshes(fig):
    return [t for t in fig.data if isinstance(t, go.Mesh3d)]


def lines(fig):
    return [t for t in fig.data if isinstance(t, go.Scatter3d)]


def test_empty_bin_figure():
    fig = visualize_bin(Bin("b", 10, 20, 30))
    assert isinstance(fig, go.Figure)
    assert len(fig.data) == 1                      # only the container wireframe
    assert fig.layout.scene.aspectmode == "data"
    assert not fig.data[0].showlegend
    json.loads(fig.to_json())                      # serialisable for st.plotly_chart


def test_one_mesh_and_one_wire_trace_per_name():
    b = pack((20, 20, 20), [("A", 5, 5, 5)] * 4 + [("B", 4, 4, 4)] * 2)
    fig = visualize_bin(b)
    assert len(meshes(fig)) == 2
    assert len(lines(fig)) == 3                    # container + 1 per name
    json.loads(fig.to_json())


def test_same_name_same_colour_different_names_differ():
    b = pack((30, 30, 30), [("A", 5, 5, 5)] * 3 + [("B", 4, 4, 4)] * 3 + [("C", 3, 3, 3)])
    fig = visualize_bin(b)
    cols = [m.color for m in meshes(fig)]
    assert len(cols) == 3 and len(set(cols)) == 3
    # stable: first appearance order -> palette order
    names_in_order = []
    for it in b.items:
        if it.name not in names_in_order:
            names_in_order.append(it.name)
    assert cols == ITEM_COLORS[:3]
    assert [m.name.split(" ×")[0] for m in meshes(fig)] == names_in_order


def test_colours_cycle_beyond_palette():
    n = len(ITEM_COLORS) + 2
    b = pack((100, 100, 100), [(f"n{i}", 1, 1, 1) for i in range(n)])
    cols = [m.color for m in meshes(visualize_bin(b))]
    assert len(cols) == n
    assert cols[len(ITEM_COLORS)] == cols[0]


def test_legend_one_entry_per_name_with_count():
    b = pack((30, 30, 30), [("Laptop Box", 5, 5, 5)] * 3 + [("Phone", 2, 2, 2)] * 2)
    fig = visualize_bin(b)
    shown = [t for t in fig.data if t.showlegend]
    assert sorted(t.name for t in shown) == ["Laptop Box ×3", "Phone ×2"]
    assert all(isinstance(t, go.Mesh3d) for t in shown)
    # wireframes share the legendgroup of their mesh so they toggle together
    groups = {t.legendgroup for t in fig.data if t.legendgroup}
    assert len(groups) == 2
    for m in meshes(fig):
        w = [t for t in lines(fig) if t.legendgroup == m.legendgroup]
        assert len(w) == 1 and not w[0].showlegend


def test_axis_titles_with_units():
    fig = visualize_bin(Bin("b", 10, 10, 10))
    s = fig.layout.scene
    assert (s.xaxis.title.text, s.yaxis.title.text, s.zaxis.title.text) == (
        "Width (cm)", "Depth (cm)", "Height (cm)")
    s = visualize_bin(Bin("b", 10, 10, 10), unit="in").layout.scene
    assert s.xaxis.title.text == "Width (in)" and s.zaxis.title.text == "Height (in)"


def test_camera_and_height():
    fig = visualize_bin(Bin("b", 10, 10, 10))
    cam = fig.layout.scene.camera
    assert (cam.up.x, cam.up.y, cam.up.z) == (0, 0, 1)
    assert cam.eye.x > 0 and cam.eye.z > 0         # right and above
    assert fig.layout.height == 560
    assert fig.layout.scene.aspectmode == "data"


def test_hover_text_content_and_formatting():
    b = Bin("b", 30, 30, 30)
    it = Item("Gadget <1>", 10, 5.25, 2.5, weight=3)
    assert b.put_item(it, [1, 2, 3.5])
    fig = visualize_bin(b)
    m = meshes(fig)[0]
    assert m.hoverinfo == "text"
    assert len(m.hovertext) == len(m.x) == 8
    h = m.hovertext[0]
    assert "Gadget &lt;1&gt;" in h
    assert "10×5.2×2.5" in h or "10×5.3×2.5" in h   # 1 decimal, no ".0"
    assert ".0" not in h.replace("5.2", "").replace("5.3", "").replace("3.5", "")
    assert "(1, 2, 3.5)" in h
    assert "Weight: 3" in h


def test_hover_omits_zero_weight():
    b = pack((10, 10, 10), [("A", 2, 2, 2)])
    assert "Weight" not in meshes(visualize_bin(b))[0].hovertext[0]


def test_hover_uses_rotated_dims():
    b = Bin("b", 30, 10, 10)
    it = Item("lying", 10, 30, 10)
    it.rotation_type = 2                 # -> [30, 10, 10]
    assert b.put_item(it, [0, 0, 0])
    assert "30×10×10" in meshes(visualize_bin(b))[0].hovertext[0]


def test_mesh_vertices_match_rotated_position_and_dims():
    b = Bin("b", 30, 10, 10)
    it = Item("lying", 10, 30, 10)
    it.rotation_type = 2
    assert b.put_item(it, [0, 0, 0])
    mesh, X, Y, Z = get_cube_mesh(it)
    assert (min(X), max(X), min(Y), max(Y), min(Z), max(Z)) == (0, 30, 0, 10, 0, 10)
    assert "30×10×10" in mesh.hovertext


def test_height_on_vertical_axis():
    b = Bin("b", 10, 20, 30)
    it = Item("tall", 1, 20, 1)
    assert b.put_item(it, [0, 0, 0])
    m = meshes(visualize_bin(b))[0]
    assert max(m.z) == 20 and max(m.y) == 1        # packer y -> plotly z


def test_merged_mesh_geometry_is_valid():
    b = pack((20, 20, 20), [("A", 5, 5, 5)] * 4)
    m = meshes(visualize_bin(b))[0]
    assert len(m.x) == 32 and len(m.i) == len(m.j) == len(m.k) == 48
    assert max(m.i) < 32 and max(m.j) < 32 and max(m.k) < 32


def test_wireframe_has_12_edges():
    X = [0, 1, 1, 0, 0, 1, 1, 0]
    Y = [0, 0, 1, 1, 0, 0, 1, 1]
    Z = [0, 0, 0, 0, 1, 1, 1, 1]
    pts = list(get_cube_wireframe(X, Y, Z).x)
    segments = run = 0
    for v in pts + [None]:
        if v is None:
            segments += max(run - 1, 0)
            run = 0
        else:
            run += 1
    assert segments == 12


def test_merged_wireframe_has_12_edges_per_box():
    b = pack((20, 20, 20), [("A", 5, 5, 5)] * 3)
    w = lines(visualize_bin(b))[1]
    segments = run = 0
    for v in list(w.x) + [None]:
        if v is None:
            segments += max(run - 1, 0)
            run = 0
        else:
            run += 1
    assert segments == 12 * 3


@pytest.mark.parametrize("name", [math.nan, 123, "", "<b>x</b>", "Çanta ğüşiöç"])
def test_odd_item_names(name):
    b = Bin("b", 10, 10, 10)
    it = Item(name, 1, 2, 3)
    assert b.put_item(it, [0, 0, 0])
    json.loads(visualize_bin(b).to_json())


def test_float_dimensions_figure():
    b = pack((2.5, 2.5, 2.5), [("f", 1.25, 1.25, 1.25)] * 8)
    fig = visualize_bin(b)
    assert len(meshes(fig)) == 1 and len(meshes(fig)[0].x) == 8 * len(b.items)


def test_build_time_500_items():
    b = pack((200, 200, 200), [(f"n{i % 5}", 2, 2, 2, 1) for i in range(500)])
    assert len(b.items) == 500
    visualize_bin(b)                                # warm-up
    t = time.perf_counter()
    fig = visualize_bin(b)
    assert time.perf_counter() - t < 1.0
    assert len(fig.data) == 1 + 2 * 5
