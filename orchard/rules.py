"""The pin rule. This is the only place it is written down.

It is applied when data is read, never stored, so a new threshold re-colours old scans.
db.py also registers pin_for() as an SQL function, so queries use this same code.
"""
RED = "red"
ORANGE = "orange"

CLASSES = ("healthy", "scab", "other_disease")
CAMERAS = ("chest_left", "chest_right", "head")

DEFAULT_THRESHOLD = 0.90  # measured in Part 1; see CLAUDE.md
MIN_THRESHOLD, MAX_THRESHOLD = 0.50, 0.99


def pin_for(cls, confidence, threshold, feedback=None):
    """Return 'red', 'orange' or None (no pin). The order of the checks matters."""
    if feedback == "rejected":
        return None
    if cls == "other_disease" or confidence < threshold:
        return ORANGE
    if cls == "scab":
        return RED
    if feedback == "confirmed":
        return ORANGE  # the model was sure the leaf is healthy, but a person saw a problem on it
    return None  # confidently healthy: stored and counted, but not shown on the map


def feedback_for(label):
    """People judge the leaf, not the model: a healthy leaf rejects the pin, a problem confirms it."""
    if label is None:
        return None
    return "rejected" if label == "healthy" else "confirmed"
