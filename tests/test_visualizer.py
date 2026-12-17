"""Tests for visualizer.py (Plotly figure construction)."""
import json
import math

import plotly.graph_objects as go
import pytest

from conftest import Bin, Item, pack
from visualizer import ITEM_COLORS, get_cube_mesh, get_cube_wireframe, visualize_bin


def test_empty_bin_figure():
    fig = visualize_bin(Bin("b", 10, 20, 30))
    assert isinstance(fig, go.Figure)
    assert len(fig.data) == 1                      # only the container wireframe
    assert fig.layout.scene.aspectmode == "data"
    json.loads(fig.to_json())                      # serialisable for st.plotly_chart


def test_figure_with_items_has_mesh_and_wire_per_item():
    p, _ = pack([(10, 10, 10)], [(5, 5, 5)] * 8)
    fig = visualize_bin(p.bins[0])
    meshes = [t for t in fig.data if isinstance(t, go.Mesh3d)]
    lines = [t for t in fig.data if isinstance(t, go.Scatter3d)]
    assert len(meshes) == 8 and len(lines) == 9
    json.loads(fig.to_json())


def test_mesh_vertices_match_rotated_position_and_dims():
    b = Bin("b", 30, 10, 10)
    it = Item("lying", 10, 30, 10)
    it.rotation_type = 2                 # -> [30, 10, 10]
    assert b.put_item(it, [0, 0, 0])
    mesh, X, Y, Z = get_cube_mesh(it)
    assert (min(X), max(X), min(Y), max(Y), min(Z), max(Z)) == (0, 30, 0, 10, 0, 10)
    assert "30×10×10" in mesh.hovertext


def test_wireframe_has_12_edges():
    X = [0, 1, 1, 0, 0, 1, 1, 0]
    Y = [0, 0, 1, 1, 0, 0, 1, 1]
    Z = [0, 0, 0, 0, 1, 1, 1, 1]
    w = get_cube_wireframe(X, Y, Z)
    pts = list(w.x)
    segments = 0
    run = 0
    for v in pts + [None]:
        if v is None:
            segments += max(run - 1, 0)
            run = 0
        else:
            run += 1
    assert segments == 12


def test_colors_cycle_beyond_palette():
    n = len(ITEM_COLORS) + 3
    p, _ = pack([(100, 100, 100)], [(1, 1, 1)] * n)
    fig = visualize_bin(p.bins[0])
    colors = [t.color for t in fig.data if isinstance(t, go.Mesh3d)]
    assert colors[len(ITEM_COLORS)] == colors[0]


@pytest.mark.parametrize("name", [math.nan, 123, "", "<b>x</b>", "Çanta ğüşiöç"])
def test_odd_item_names(name):
    b = Bin("b", 10, 10, 10)
    it = Item(name, 1, 2, 3)
    assert b.put_item(it, [0, 0, 0])
    fig = visualize_bin(b)
    json.loads(fig.to_json())


def test_float_dimensions_figure():
    p, _ = pack([(2.5, 2.5, 2.5)], [(1.25, 1.25, 1.25)] * 8)
    fig = visualize_bin(p.bins[0])
    assert len(fig.data) == 1 + 2 * len(p.bins[0].items)
