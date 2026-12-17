import plotly.graph_objects as go
import html
from typing import List
from packer import Bin, Item

# Vibrant color palette for items
ITEM_COLORS = [
    '#6C63FF',  # Purple
    '#00D2FF',  # Cyan
    '#FF6B6B',  # Coral Red
    '#FFD93D',  # Golden Yellow
    '#6BCB77',  # Green
    '#FF8C42',  # Orange
    '#A855F7',  # Violet
    '#EC4899',  # Pink
    '#14B8A6',  # Teal
    '#F97316',  # Amber
    '#8B5CF6',  # Lavender
    '#06B6D4',  # Sky
    '#EF4444',  # Red
    '#22C55E',  # Emerald
    '#FACC15',  # Yellow
]


def _num(v) -> str:
    """Up to 1 decimal place, no trailing '.0' for whole numbers."""
    s = f"{float(v):.1f}"
    return s[:-2] if s.endswith(".0") else s


def _hover_text(item: Item, unit: str = "") -> str:
    dx, dy, dz = item.get_dimension()
    x, y, z = item.position
    u = f" {unit}" if unit else ""
    name = html.escape(str(item.name))
    text = (f"<b>{name}</b><br>"
            f"Size (W×H×D): {_num(dx)}×{_num(dy)}×{_num(dz)}{u}<br>"
            f"Position (x, y, z): ({_num(x)}, {_num(y)}, {_num(z)})")
    weight = getattr(item, "weight", 0) or 0
    if weight > 0:
        text += f"<br>Weight: {_num(weight)}"
    return text


# Triangles (vertex indices into the 8 cube corners) for the 6 faces.
_TRI_I = [0, 0, 4, 4, 0, 0, 3, 3, 0, 0, 1, 1]
_TRI_J = [1, 2, 5, 6, 1, 5, 2, 6, 3, 7, 2, 6]
_TRI_K = [2, 3, 6, 7, 5, 4, 6, 7, 7, 4, 6, 5]

# Coordinate mapping
# The packer uses (x = width, y = height, z = depth), while Plotly draws its
# z axis vertically. Every trace therefore passes the packer's y values as
# Plotly's z and the packer's z values as Plotly's y, so height points up.

def get_cube_mesh(item: Item, color='#6C63FF', opacity=0.75):
    x, y, z = item.position
    dx, dy, dz = item.get_dimension()
    
    # Vertices
    X = [x, x+dx, x+dx, x, x, x+dx, x+dx, x]
    Y = [y, y, y+dy, y+dy, y, y, y+dy, y+dy]
    Z = [z, z, z, z, z+dz, z+dz, z+dz, z+dz]
    
    return go.Mesh3d(
        x=X, y=Z, z=Y,  # height (packer y) on the vertical axis
        color=color,
        opacity=opacity,
        alphahull=0,
        flatshading=True,
        name=item.name,
        hoverinfo='text',
        hovertext=_hover_text(item)
    ), X, Y, Z

def get_cube_wireframe(X, Y, Z, color='white'):
    # Define line segments for the cube edges
    # Bottom face: 0-1, 1-2, 2-3, 3-0
    # Top face: 4-5, 5-6, 6-7, 7-4
    # Vertical: 0-4, 1-5, 2-6, 3-7
    
    Xe = [X[0], X[1], X[2], X[3], X[0], X[4], X[5], X[6], X[7], X[4], None, X[1], X[5], None, X[2], X[6], None, X[3], X[7]]
    Ye = [Y[0], Y[1], Y[2], Y[3], Y[0], Y[4], Y[5], Y[6], Y[7], Y[4], None, Y[1], Y[5], None, Y[2], Y[6], None, Y[3], Y[7]]
    Ze = [Z[0], Z[1], Z[2], Z[3], Z[0], Z[4], Z[5], Z[6], Z[7], Z[4], None, Z[1], Z[5], None, Z[2], Z[6], None, Z[3], Z[7]]
    
    return go.Scatter3d(
        x=Xe, y=Ze, z=Ye,  # height (packer y) on the vertical axis
        mode='lines',
        line=dict(color=color, width=2),
        hoverinfo='none',
        showlegend=False
    )

def _axis(title):
    return dict(
        title=dict(text=title, font=dict(color='#C8D0E0')),
        showbackground=True,
        backgroundcolor='rgba(15, 22, 41, 0.5)',
        showgrid=True,
        gridcolor='rgba(108, 99, 255, 0.15)',
        showline=False,
        zeroline=False,
        visible=True,
        color='#9AA5BA',
    )


def visualize_bin(bin: Bin, unit: str = "cm"):
    fig = go.Figure()

    W, H, D = bin.width, bin.height, bin.depth

    # Container corner points
    BX = [0, W, W, 0, 0, W, W, 0]
    BY = [0, 0, H, H, 0, 0, H, H]
    BZ = [0, 0, 0, 0, D, D, D, D]

    # Container wireframe - soft blue glow (never in the legend)
    bin_wire = get_cube_wireframe(BX, BY, BZ, color='rgba(108, 99, 255, 0.6)')
    bin_wire.line.width = 3
    fig.add_trace(bin_wire)

    # Group items by name, in order of first appearance -> stable colours.
    groups = {}
    for item in bin.items:
        groups.setdefault(item.name, []).append(item)

    wire_color = 'rgba(255, 255, 255, 0.4)'
    for gi, (name, items) in enumerate(groups.items()):
        color = ITEM_COLORS[gi % len(ITEM_COLORS)]
        vx, vy, vz, hover = [], [], [], []
        ti, tj, tk = [], [], []
        ex, ey, ez = [], [], []
        for n, item in enumerate(items):
            x, y, z = item.position
            dx, dy, dz = item.get_dimension()
            X = [x, x+dx, x+dx, x, x, x+dx, x+dx, x]
            Y = [y, y, y+dy, y+dy, y, y, y+dy, y+dy]
            Z = [z, z, z, z, z+dz, z+dz, z+dz, z+dz]
            vx += X; vy += Y; vz += Z
            hover += [_hover_text(item, unit)] * 8
            base = 8 * n
            ti += [base + v for v in _TRI_I]
            tj += [base + v for v in _TRI_J]
            tk += [base + v for v in _TRI_K]
            # 12 edges as 4 polylines separated by None
            for path in ((0, 1, 2, 3, 0, 4, 5, 6, 7, 4), (1, 5), (2, 6), (3, 7)):
                ex += [X[p] for p in path] + [None]
                ey += [Y[p] for p in path] + [None]
                ez += [Z[p] for p in path] + [None]

        label = f"{name} ×{len(items)}"
        group = f"item-{gi}"
        # packer y (height) goes on Plotly's vertical z axis
        fig.add_trace(go.Mesh3d(
            x=vx, y=vz, z=vy, i=ti, j=tj, k=tk,
            color=color, opacity=0.7, flatshading=True,
            name=label, legendgroup=group, showlegend=True,
            hoverinfo='text', hovertext=hover,
        ))
        fig.add_trace(go.Scatter3d(
            x=ex, y=ez, z=ey, mode='lines',
            line=dict(color=wire_color, width=1.5),
            hoverinfo='none', showlegend=False, legendgroup=group, name=label,
        ))

    fig.update_layout(
        scene=dict(
            xaxis=_axis(f'Width ({unit})'),
            yaxis=_axis(f'Depth ({unit})'),
            zaxis=_axis(f'Height ({unit})'),
            aspectmode='data',
            camera=dict(
                up=dict(x=0, y=0, z=1),
                eye=dict(x=1.5, y=-1.6, z=1.0),  # front-right-top
                center=dict(x=0, y=0, z=-0.1),
            ),
        ),
        height=560,
        margin=dict(l=0, r=0, b=0, t=0),
        paper_bgcolor='#0B1120',
        plot_bgcolor='#0B1120',
        font=dict(color='#C8D0E0', family='Inter'),
        showlegend=True,
        legend=dict(
            orientation='h',
            x=0.5, xanchor='center',
            y=0.0, yanchor='bottom',
            bgcolor='rgba(26, 35, 64, 0.75)',
            bordercolor='rgba(108, 99, 255, 0.3)',
            borderwidth=1,
            font=dict(color='#E0E6F0', size=12),
        ),
    )
    return fig
