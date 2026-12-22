"""FR-06, FR-10: the pin rule, exactly as fixed in CLAUDE.md."""
import pytest

from orchard import db
from orchard.rules import feedback_for, pin_for


@pytest.mark.parametrize("cls, confidence, feedback, pin", [
    ("scab", 0.95, None, "red"),
    ("scab", 0.90, None, "red"),              # exactly at the threshold is not below it
    ("scab", 0.8999, None, "orange"),
    ("other_disease", 0.99, None, "orange"),  # always needs review, however sure the model is
    ("other_disease", 0.30, None, "orange"),
    ("healthy", 0.95, None, None),
    ("healthy", 0.89, None, "orange"),        # an unsure "healthy" is not trusted
    ("scab", 0.99, "rejected", None),
    ("other_disease", 0.99, "rejected", None),
    ("healthy", 0.50, "rejected", None),
    ("healthy", 0.99, "confirmed", "orange"), # a person saw a problem the model missed
    ("healthy", 0.99, "rejected", None),      # a person agrees that the leaf is healthy
    ("scab", 0.95, "confirmed", "red"),
    ("scab", 0.60, "confirmed", "orange"),    # confirming does not change the colour
])
def test_pin_rule(cls, confidence, feedback, pin):
    assert pin_for(cls, confidence, 0.90, feedback) == pin


def test_threshold_is_a_setting():
    assert pin_for("scab", 0.75, 0.70) == "red"
    assert pin_for("scab", 0.75, 0.80) == "orange"


def test_people_judge_the_leaf_not_the_model():
    assert feedback_for("healthy") == "rejected"
    assert feedback_for("scab") == feedback_for("other_disease") == "confirmed"
    assert feedback_for(None) is None


def test_sql_uses_the_same_rule(con):
    row = con.execute("SELECT pin_for('scab', 0.95, 0.9, NULL), pin_for('healthy', 0.95, 0.9, NULL)").fetchone()
    assert tuple(row) == ("red", None)


def test_new_threshold_recolours_old_scans(browser, send):
    from conftest import frame, manifest, package
    assert send(package(manifest([frame(1, "scab", 0.92)]))).status_code == 201
    admin = browser("admin")
    assert admin.get("/api/scans/1/map").json["red"] == 1
    assert admin.post("/settings/detection", {"threshold": 95, "max_upload_mb": 1000}).status_code == 302
    after = admin.get("/api/scans/1/map").json
    assert (after["red"], after["orange"]) == (0, 1)
