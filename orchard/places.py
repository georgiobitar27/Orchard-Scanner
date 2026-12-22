"""Turn many photos into a few places to check, and compare the places of two scans.

Positions are where the wearer stood. Under trees GPS is right to about 2 to 3 m and trees
stand about 4 m apart, so a place is a small area to search, never one exact tree.
"""
import math
from collections import defaultdict

PLACE_RADIUS_M = 5.0    # matches the 5 m position target (NFR-03)
MATCH_RADIUS_M = 8.0    # two scans: both positions carry their own GPS error
M_PER_DEG = 111_320.0


class Plane:
    """Latitude and longitude as metres on a flat plane. Accurate enough across one orchard."""

    def __init__(self, lat, lon):
        self.lat, self.lon = lat, lon
        self.per_lon = M_PER_DEG * max(0.01, math.cos(math.radians(lat)))

    def xy(self, lat, lon):
        return (lon - self.lon) * self.per_lon, (lat - self.lat) * M_PER_DEG


class Grid:
    """Finds the points near a spot without comparing against every point.

    Points are sorted into square cells as wide as the search radius, so only
    the 9 cells around the spot can hold a match.
    """

    def __init__(self, points, radius):
        self.points, self.radius = points, radius
        self.cells = defaultdict(list)
        for i, (x, y) in enumerate(points):
            self.cells[self._cell(x, y)].append(i)

    def _cell(self, x, y):
        return math.floor(x / self.radius), math.floor(y / self.radius)

    def near(self, x, y):
        cx, cy = self._cell(x, y)
        return [i for dx in (-1, 0, 1) for dy in (-1, 0, 1) for i in self.cells.get((cx + dx, cy + dy), ())
                if math.dist(self.points[i], (x, y)) <= self.radius]


def group(pins, all_frames=()):
    """Group pins into places, strongest evidence first.

    pins: rows with id, lat, lon, pin, confidence. all_frames: rows with lat, lon (healthy ones too).
    Method: take the pin with the most pins around it, claim every free pin within 5 m, repeat.
    A fixed radius stops a whole row of trees from merging into one long place.
    """
    pins = [p for p in pins if p["lat"] is not None]
    if not pins:
        return []
    plane = Plane(pins[0]["lat"], pins[0]["lon"])
    points = [plane.xy(p["lat"], p["lon"]) for p in pins]
    grid = Grid(points, PLACE_RADIUS_M)
    near = [grid.near(*xy) for xy in points]
    order = sorted(range(len(pins)), key=lambda i: (
        -sum(pins[j]["pin"] == "red" for j in near[i]), -len(near[i]), pins[i]["id"]))

    taken, places = set(), []
    for i in order:
        if i in taken:
            continue
        members = [j for j in near[i] if j not in taken]
        taken.update(members)
        rows = sorted((pins[j] for j in members), key=lambda p: (p["pin"] != "red", -p["confidence"], p["id"]))
        places.append({
            "x": sum(points[j][0] for j in members) / len(members),
            "y": sum(points[j][1] for j in members) / len(members),
            "lat": sum(p["lat"] for p in rows) / len(rows),
            "lon": sum(p["lon"] for p in rows) / len(rows),
            "red": sum(p["pin"] == "red" for p in rows),
            "orange": sum(p["pin"] == "orange" for p in rows),
            "ids": [p["id"] for p in rows],
            "best": rows[0]["confidence"],
        })

    frame_grid = Grid([plane.xy(f["lat"], f["lon"]) for f in all_frames if f["lat"] is not None], PLACE_RADIUS_M)
    places.sort(key=lambda p: (-p["red"], -p["orange"], -p["best"], p["ids"][0]))
    for n, p in enumerate(places, 1):
        p["n"] = n
        p["pin"] = "red" if p["red"] else "orange"
        # How many photos were taken here in total: 4 of 5 is stronger evidence than 4 of 40.
        p["photos"] = max(len(frame_grid.near(p.pop("x"), p.pop("y"))), len(p["ids"]))
    return places


def track(frames, limit=1200):
    """The walked path, for drawing. Photos taken at the same moment are averaged."""
    moments = {}
    for f in frames:
        if f["lat"] is not None:
            moments.setdefault(f["captured_at"], []).append((f["lat"], f["lon"]))
    line = [(sum(a for a, _ in v) / len(v), sum(b for _, b in v) / len(v)) for _, v in sorted(moments.items())]
    step = max(1, math.ceil(len(line) / limit))
    return [[round(a, 7), round(b, 7)] for a, b in line[::step]]


def walk_strip(frames, place_of, bins=240):
    """The scan in walking order, one lane per camera, cut into equal steps.

    Uses no GPS at all, so it also shows photos that have no position.
    Each step: [red, orange, other photos, place number or 0, one flagged detection id or 0].
    """
    if not frames:
        return {"steps": 0, "lanes": {}}
    moments = {t: i for i, t in enumerate(sorted({f["captured_at"] for f in frames}))}
    steps = min(bins, len(moments))
    lanes = {}
    for f in frames:
        lane = lanes.setdefault(f["camera"], [[0, 0, 0, 0, 0] for _ in range(steps)])
        cell = lane[moments[f["captured_at"]] * steps // len(moments)]
        slot = {"red": 0, "orange": 1}.get(f["pin"], 2)
        if slot < 2 and (not cell[4] or (slot == 0 and cell[0] == 0)):
            cell[3], cell[4] = place_of.get(f["id"], 0), f["id"]  # link to the strongest one
        cell[slot] += 1
    return {"steps": steps, "lanes": lanes}


def compare(old_places, old_frames, new_places, new_frames):
    """Which places are new, still there, or no longer flagged.

    'gone' and 'new' are only claimed where the other scan also took photos. Otherwise we
    cannot know, and say so ('not_rescanned', 'not_scanned_before').
    """
    every = old_places + new_places
    if not every:
        return []
    plane = Plane(every[0]["lat"], every[0]["lon"])

    def xy(p):
        return plane.xy(p["lat"], p["lon"])

    def coverage(frames):
        return Grid([xy(f) for f in frames if f["lat"] is not None], MATCH_RADIUS_M)

    pairs = sorted((math.dist(xy(a), xy(b)), i, j) for i, a in enumerate(old_places) for j, b in enumerate(new_places)
                   if math.dist(xy(a), xy(b)) <= MATCH_RADIUS_M)
    used_old, used_new, out = set(), set(), []
    for _d, i, j in pairs:  # closest pairs first
        if i in used_old or j in used_new:
            continue
        used_old.add(i)
        used_new.add(j)
        out.append({"state": "both", "old": old_places[i], "new": new_places[j]})
    old_cover, new_cover = coverage(old_frames), coverage(new_frames)
    for j, p in enumerate(new_places):
        if j not in used_new:
            out.append({"state": "new" if old_cover.near(*xy(p)) else "not_scanned_before", "old": None, "new": p})
    for i, p in enumerate(old_places):
        if i not in used_old:
            out.append({"state": "gone" if new_cover.near(*xy(p)) else "not_rescanned", "old": p, "new": None})
    return out
