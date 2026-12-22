"""Grouping photos into places, the walk strip and comparing scans (FR-10, FR-21)."""
from orchard import places

M = 1 / places.M_PER_DEG  # one metre, in degrees of latitude


def pin(i, north, pin="red", confidence=0.95, t="t1", camera="chest_left"):
    return {"id": i, "lat": 34 + north * M if north is not None else None, "lon": 35.0 if north is not None else None,
            "pin": pin, "confidence": confidence, "captured_at": t, "camera": camera}


def test_near_photos_become_one_place():
    spots = places.group([pin(1, 0), pin(2, 2), pin(3, 30, "orange")])
    assert [(s["n"], s["pin"], s["red"], s["orange"]) for s in spots] == [(1, "red", 2, 0), (2, "orange", 0, 1)]


def test_a_long_row_does_not_merge_into_one_place():
    spots = places.group([pin(i, i * 3) for i in range(20)])  # one pin every 3 m for 57 m
    assert len(spots) >= 5
    for s in spots:
        norths = [i * 3 for i in s["ids"]]
        assert max(norths) - min(norths) <= 2 * places.PLACE_RADIUS_M


def test_every_pin_is_in_exactly_one_place():
    pins = [pin(i, (i * 7919) % 100, "red" if i % 3 else "orange") for i in range(200)]
    ids = [i for s in places.group(pins) for i in s["ids"]]
    assert sorted(ids) == list(range(200))


def test_place_counts_healthy_photos_too():
    frames = [pin(1, 0), pin(2, 1, None), pin(3, 2, None), pin(4, 50, None)]
    assert places.group(frames[:1], frames)[0]["photos"] == 3


def test_no_pins_and_no_gps():
    assert places.group([]) == []
    assert places.group([pin(1, None)]) == []


def test_walk_strip_keeps_photos_without_gps():
    frames = [pin(1, 0, None, t="t1"), pin(2, None, "orange", t="t2"), pin(3, 9, "red", t="t3", camera="chest_right")]
    strip = places.walk_strip(frames, {3: 1})
    assert strip["steps"] == 3
    assert strip["lanes"]["chest_left"] == [[0, 0, 1, 0, 0], [0, 1, 0, 0, 2], [0, 0, 0, 0, 0]]
    assert strip["lanes"]["chest_right"][2] == [1, 0, 0, 1, 3]


def test_compare():
    old_frames = [pin(100 + i, i * 5) for i in range(11)]            # walked 0 to 50 m
    new_frames = [pin(200 + i, 20 + i * 5) for i in range(15)]       # walked 20 to 90 m
    old = places.group([pin(1, 0), pin(2, 25), pin(3, 45)], old_frames)
    new = places.group([pin(4, 28), pin(5, 35.5), pin(6, 85)], new_frames)
    states = sorted((c["state"], (c["new"] or c["old"])["ids"][0]) for c in places.compare(old, old_frames, new, new_frames))
    assert states == [
        ("both", 4),                 # 3 m apart: the same place
        ("gone", 3),                 # photographed again, not flagged
        ("new", 5),                  # photographed before, not flagged then
        ("not_rescanned", 1),        # nobody walked there the second time: we cannot say it is gone
        ("not_scanned_before", 6)]
    assert places.compare([], [], [], []) == []
