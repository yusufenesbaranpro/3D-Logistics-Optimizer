"""3D bin packing: data model (Item, Bin) and a First Fit Decreasing packer.

Coordinate convention: x = width, y = height (vertical), z = depth.
An item's ``position`` is its bottom-back-left corner.

Algorithm (``Packer.pack``):
  * Items are sorted by volume (largest first by default).
  * Every bin keeps a set of candidate positions ("extreme points"). It starts
    with the origin. Each placed box adds its right, top and front corners,
    plus the points where the right and front corners would land if they
    dropped down (to the floor or to the top of a box below them).
  * Candidate points are tried bottom-back-left (lowest y, then z, then x).
    At each point the distinct orientations are tried in rotation_type order
    and the first one that fits is used. (Choosing the "lowest" orientation
    instead was tried and gave clearly worse fill rates.)
  * A placement is valid if it stays inside the bin, does not overlap another
    box, stays under the bin's weight limit and is supported: an item that is
    not on the floor must have at least ``min_support_ratio`` of its base
    resting on the top faces of the boxes directly below it.
"""

import math
from typing import List, Optional, Sequence, Tuple

# Tolerance for floating-point comparisons. Lets e.g. 3 x 0.8 fit into 2.4
# (0.8 + 0.8 + 0.8 == 2.4000000000000004) and makes touching faces never count
# as an overlap.
EPS = 1e-6

# Default share of an item's base that must rest on boxes below it.
DEFAULT_MIN_SUPPORT_RATIO = 0.75

# rotation_type -> indices into (width, height, depth) that give the
# dimensions along (x, y, z).
ROTATIONS: Tuple[Tuple[int, int, int], ...] = (
    (0, 1, 2),  # 0: width, height, depth
    (0, 2, 1),  # 1: width, depth, height
    (1, 0, 2),  # 2: height, width, depth
    (1, 2, 0),  # 3: height, depth, width
    (2, 0, 1),  # 4: depth, width, height
    (2, 1, 0),  # 5: depth, height, width
)

# A placed box as (x1, y1, z1, x2, y2, z2).
Box = Tuple[float, float, float, float, float, float]


def _valid_dims(dims: Sequence[float]) -> bool:
    """True if every dimension is a finite number greater than zero."""
    return all(isinstance(v, (int, float)) and math.isfinite(v) and v > 0 for v in dims)


class Item:
    def __init__(self, name: str, width: float, height: float, depth: float, weight: float = 0):
        self.name = name
        self.width = width
        self.height = height
        self.depth = depth
        self.weight = weight
        self.rotation_type = 0
        self.position: List[float] = [0, 0, 0]

    def get_dimension(self) -> List[float]:
        """Dimensions along (x, y, z) for the current rotation_type."""
        base = (self.width, self.height, self.depth)
        a, b, c = ROTATIONS[self.rotation_type] if 0 <= self.rotation_type < 6 else ROTATIONS[0]
        return [base[a], base[b], base[c]]

    def get_volume(self) -> float:
        return self.width * self.height * self.depth

    def unique_rotations(self) -> List[int]:
        """Rotation types that give distinct orientations (1, 3 or 6 of them)."""
        seen = set()
        result = []
        for r in range(6):
            dims = tuple(self.get_dimension_for(r))
            if dims not in seen:
                seen.add(dims)
                result.append(r)
        return result

    def get_dimension_for(self, rotation_type: int) -> List[float]:
        base = (self.width, self.height, self.depth)
        a, b, c = ROTATIONS[rotation_type]
        return [base[a], base[b], base[c]]

    def string(self) -> str:
        return f"{self.name}({self.width}x{self.height}x{self.depth})"


class Bin:
    def __init__(self, name: str, width: float, height: float, depth: float, max_weight: float = 0):
        self.name = name
        self.width = width
        self.height = height
        self.depth = depth
        self.max_weight = max_weight
        self.items: List[Item] = []
        # Cached bounds of the placed items, kept parallel to self.items.
        self._boxes: List[Box] = []
        self._weight = 0.0

    def get_volume(self) -> float:
        return self.width * self.height * self.depth

    def get_total_weight(self) -> float:
        return sum(i.weight for i in self.items)

    def reset(self) -> None:
        """Remove all placed items."""
        self.items = []
        self._boxes = []
        self._weight = 0.0

    def _sync_cache(self) -> None:
        # Rebuild the cache if self.items was changed from outside put_item.
        if len(self._boxes) != len(self.items):
            self._boxes = []
            for it in self.items:
                x, y, z = it.position
                w, h, d = it.get_dimension()
                self._boxes.append((x, y, z, x + w, y + h, z + d))
            self._weight = self.get_total_weight()

    def _fits(self, x: float, y: float, z: float, w: float, h: float, d: float,
              min_support_ratio: float) -> bool:
        """Bounds, overlap and support check for a box at (x, y, z) with dims (w, h, d)."""
        x2, y2, z2 = x + w, y + h, z + d
        if x < -EPS or y < -EPS or z < -EPS:
            return False
        if x2 > self.width + EPS or y2 > self.height + EPS or z2 > self.depth + EPS:
            return False
        for bx1, by1, bz1, bx2, by2, bz2 in self._boxes:
            if (x < bx2 - EPS and x2 > bx1 + EPS and
                    y < by2 - EPS and y2 > by1 + EPS and
                    z < bz2 - EPS and z2 > bz1 + EPS):
                return False
        if y > EPS and min_support_ratio > 0:
            supported = 0.0
            for bx1, by1, bz1, bx2, by2, bz2 in self._boxes:
                if abs(by2 - y) <= EPS:
                    ox = min(x2, bx2) - max(x, bx1)
                    if ox > 0:
                        oz = min(z2, bz2) - max(z, bz1)
                        if oz > 0:
                            supported += ox * oz
            if supported < min_support_ratio * w * d - EPS:
                return False
        return True

    def _place(self, item: Item, pivot: Sequence[float], dims: Sequence[float]) -> None:
        x, y, z = pivot
        item.position = [x, y, z]
        self.items.append(item)
        self._boxes.append((x, y, z, x + dims[0], y + dims[1], z + dims[2]))
        self._weight += item.weight

    def put_item(self, item: Item, pivot: List[float], min_support_ratio: float = 0.0) -> bool:
        """Place ``item`` (in its current rotation_type) with its corner at ``pivot``.

        Returns True and appends the item if it fits inside the bin, does not
        overlap another item, respects max_weight and is supported by at least
        ``min_support_ratio`` of its base (0 = no support check). On failure
        the item's position is left unchanged.
        """
        dims = item.get_dimension()
        # Items with a zero, negative or non-finite dimension can never be
        # placed: they would pass the bounds and overlap checks while
        # occupying no space.
        if not _valid_dims(dims):
            return False
        self._sync_cache()
        if self.max_weight > 0 and self._weight + item.weight > self.max_weight + EPS:
            return False
        if not self._fits(pivot[0], pivot[1], pivot[2], dims[0], dims[1], dims[2], min_support_ratio):
            return False
        self._place(item, pivot, dims)
        return True

    def _intersect(self, i1: Item, i2: Item) -> bool:
        """True if the two items overlap by more than EPS on every axis."""
        p1, p2 = i1.position, i2.position
        d1, d2 = i1.get_dimension(), i2.get_dimension()
        return all(
            p1[k] < p2[k] + d2[k] - EPS and p1[k] + d1[k] > p2[k] + EPS
            for k in range(3)
        )


class Packer:
    def __init__(self, min_support_ratio: float = DEFAULT_MIN_SUPPORT_RATIO):
        """
        min_support_ratio: share (0..1) of an item's base that must rest on
            the top faces of the items directly below it when it is not on the
            floor. 0 disables the support check (boxes may float); 1 requires
            full support. Default 0.75.
        """
        self.bins: List[Bin] = []
        self.items: List[Item] = []
        self.unfit_items: List[Item] = []
        self.min_support_ratio = min_support_ratio

    def add_bin(self, bin: Bin):
        self.bins.append(bin)

    def add_item(self, item: Item):
        self.items.append(item)

    def pack(self, bigger_first: bool = True, distribute_items: bool = False,
             min_support_ratio: Optional[float] = None) -> None:
        """Pack self.items into self.bins.

        bigger_first: sort items by volume, largest first (True) or smallest
            first (False). self.items is sorted in place.
        distribute_items: kept for compatibility with the py3dbp API; ignored.
            Every item is always placed in at most one bin.
        min_support_ratio: overrides the value given to Packer() for this call.

        Bins are tried smallest volume first, but self.bins keeps the order in
        which they were added. Calling pack() again starts from empty bins and
        gives the same result.
        """
        support = self.min_support_ratio if min_support_ratio is None else min_support_ratio
        support = min(max(support, 0.0), 1.0)

        # Start from a clean state so pack() is idempotent.
        self.unfit_items = []
        for b in self.bins:
            b.reset()
        for it in self.items:
            it.rotation_type = 0
            it.position = [0, 0, 0]

        self.items.sort(key=lambda x: x.get_volume(), reverse=bigger_first)
        bin_order = sorted(self.bins, key=lambda b: b.get_volume())  # stable copy
        # Candidate points per bin, keyed by id(bin).
        points = {id(b): {(0.0, 0.0, 0.0)} for b in self.bins}

        for item in self.items:
            if not _valid_dims((item.width, item.height, item.depth)):
                self.unfit_items.append(item)
                continue
            rotations = [(r, item.get_dimension_for(r)) for r in item.unique_rotations()]
            min_dim = min(item.width, item.height, item.depth)
            placed = False
            for b in bin_order:
                if b.max_weight > 0 and b._weight + item.weight > b.max_weight + EPS:
                    continue
                if self._place_in_bin(b, item, rotations, min_dim, points[id(b)], support):
                    placed = True
                    break
            if not placed:
                item.rotation_type = 0
                item.position = [0, 0, 0]
                self.unfit_items.append(item)

    @staticmethod
    def _place_in_bin(b: Bin, item: Item, rotations, min_dim: float,
                      pts: set, support: float) -> bool:
        W, H, D = b.width, b.height, b.depth
        for p in sorted(pts, key=lambda q: (q[1], q[2], q[0])):
            x, y, z = p
            # Skip points where even the smallest side sticks out.
            if x + min_dim > W + EPS or y + min_dim > H + EPS or z + min_dim > D + EPS:
                continue
            for r, dims in rotations:
                if b._fits(x, y, z, dims[0], dims[1], dims[2], support):
                    item.rotation_type = r
                    b._place(item, p, dims)
                    Packer._update_points(b, pts, p, dims)
                    return True
        return False

    @staticmethod
    def _update_points(b: Bin, pts: set, p: Tuple[float, float, float],
                       dims: Sequence[float]) -> None:
        x, y, z = p
        w, h, d = dims
        pts.discard(p)
        new = [(x + w, y, z), (x, y + h, z), (x, y, z + d)]
        # Also drop the right and front corners down to the surface below them,
        # so the next boxes can be placed on the floor or on another box.
        for nx, ny, nz in ((x + w, y, z), (x, y, z + d)):
            if ny > EPS:
                floor = 0.0
                for bx1, by1, bz1, bx2, by2, bz2 in b._boxes:
                    if (bx1 - EPS <= nx < bx2 - EPS and bz1 - EPS <= nz < bz2 - EPS
                            and by2 <= ny + EPS and by2 > floor):
                        floor = by2
                new.append((nx, floor, nz))
        for q in new:
            pts.add(tuple(round(v, 9) for v in q))
