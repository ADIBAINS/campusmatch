from campusmatch.search.service import diversify
from campusmatch.search.verification import classify


def test_link_observation_and_reasons_are_distinct():
    row = dict(
        first_seen=0,
        last_seen=0,
        revision=1,
        pay_status="paid",
        text="description " * 25,
    )
    assert classify(row, 0, 48, False, "live")["verification_status"] == "verified"
    assert classify(row, 0, 48, False, None)["verification_status"] == "unverified"
    assert classify(row, 0, 48, False, "dead")["verification_status"] == "suspect"


def test_diversification_breaks_duplicate_cluster():
    rows = [
        dict(id=i, title="Intern", text=t)
        for i, t in [("A", "Go APIs"), ("B", "Go APIs"), ("C", "Python data")]
    ]
    result = diversify(rows, {"A": 1, "B": 0.99, "C": 0.98})
    assert [r["id"] for r in result] == ["A", "C", "B"]
