"""Packing workflow for the 3D Logistics Optimizer, independent of Streamlit.

Turns the app's item/container rows into a packed ``Packer`` and summarises
the result (per-container statistics and a placement table for export).
"""
from typing import Dict, List, Optional, Sequence

import pandas as pd

from packer import Bin, Item, Packer

# Containers used when the user has not added any of their own
DEFAULT_BIN_COUNT = 5


def build_and_pack(cargo_items: Sequence[Dict], bins: Sequence[Dict],
                   default_bin: Optional[Dict] = None) -> Packer:
    """Pack the given rows and return the Packer with its result.

    cargo_items: dicts with name, w, h, d, qty and optional weight (kg).
    bins: dicts with w, h, d and optional max_weight (kg, 0 = no limit).
        When empty, DEFAULT_BIN_COUNT copies of ``default_bin`` are used.
    """
    packer = Packer()
    bin_rows = list(bins) if bins else [default_bin] * DEFAULT_BIN_COUNT if default_bin else []
    for i, b in enumerate(bin_rows):
        packer.add_bin(Bin(f"Container {i + 1}", b['w'], b['h'], b['d'],
                           max_weight=float(b.get('max_weight') or 0)))

    for row in cargo_items:
        for _ in range(int(row['qty'])):
            packer.add_item(Item(str(row['name']), row['w'], row['h'], row['d'],
                                 weight=float(row.get('weight') or 0)))

    packer.pack(bigger_first=True)
    return packer


def bin_stats(bin_obj: Bin) -> Dict[str, float]:
    """Item count, volume utilisation (%) and load of one packed container."""
    total_vol = bin_obj.get_volume()
    packed_vol = sum(it.get_volume() for it in bin_obj.items)
    return {
        'items': len(bin_obj.items),
        'utilization': (packed_vol / total_vol) * 100 if total_vol > 0 else 0.0,
        'volume': total_vol,
        'weight': bin_obj.get_total_weight(),
        'max_weight': bin_obj.max_weight,
    }


PLACEMENT_COLUMNS = ['container', 'item', 'x', 'y', 'z',
                     'width', 'height', 'depth', 'rotation', 'weight']


def placements_dataframe(packer: Packer) -> pd.DataFrame:
    """One row per placed item: its container, corner position and the
    oriented size along x (width), y (height) and z (depth)."""
    rows: List[Dict] = []
    for b in packer.bins:
        for it in b.items:
            w, h, d = it.get_dimension()
            x, y, z = it.position
            rows.append({
                'container': b.name, 'item': it.name,
                'x': x, 'y': y, 'z': z,
                'width': w, 'height': h, 'depth': d,
                'rotation': it.rotation_type, 'weight': it.weight,
            })
    return pd.DataFrame(rows, columns=PLACEMENT_COLUMNS)


def unfit_reason(item: Item, bins: Sequence[Bin]) -> str:
    """Why an item was left out: too big for every container, too heavy for
    every container, or no room left."""
    dims = sorted((item.width, item.height, item.depth))
    fits_somewhere = [b for b in bins
                      if all(a <= c + 1e-6 for a, c in zip(dims, sorted((b.width, b.height, b.depth))))]
    if not fits_somewhere:
        return "Larger than every container"
    if all(0 < b.max_weight < item.weight for b in fits_somewhere):
        return "Heavier than every container's load limit"
    return "No space or load capacity left"


UNFIT_COLUMNS = ['item', 'width', 'height', 'depth', 'weight', 'reason']


def unfitted_dataframe(packer: Packer) -> pd.DataFrame:
    """Items that fit in no container, grouped by name, size and reason."""
    rows = [{'item': it.name, 'width': it.width, 'height': it.height,
             'depth': it.depth, 'weight': it.weight,
             'reason': unfit_reason(it, packer.bins)} for it in packer.unfit_items]
    df = pd.DataFrame(rows, columns=UNFIT_COLUMNS)
    if df.empty:
        return df.assign(count=pd.Series(dtype=int))
    return (df.groupby(UNFIT_COLUMNS, as_index=False, sort=False)
              .size().rename(columns={'size': 'count'}))
