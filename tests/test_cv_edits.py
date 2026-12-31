import pytest

from career_copilot.models.domain import CV, ContactInfo, Experience
from career_copilot.services.cv_edits import change, line_id
from career_copilot.services.pdf import PlacedBullet, _apply_edits, _next_cut, _own_wording

JOB = Experience(
    id="shop", role="Dev", company="Shop", dates="2024", context="A shop", bullets=["mine 0"]
)


def _lines(*texts):
    return [PlacedBullet(text, f"shop:bullet:{i}") for i, text in enumerate(texts)]


def test_an_edit_can_be_undone():
    edits = change({}, "text", "a", "  my \n words ")
    assert edits == {"lines": {"a": "my words"}}
    assert change(edits, "text", "a", "") == {}


def test_changing_edits_leaves_the_stored_ones_alone():
    stored = {"lines": {"a": "one"}}
    change(stored, "text", "a", "two")
    assert stored == {"lines": {"a": "one"}}


def test_a_line_is_either_out_or_kept():
    edits = change({}, "remove", "a")
    assert edits == {"out": ["a"]}
    assert change(edits, "restore", "a") == {"kept": ["a"]}


def test_reset_drops_everything_and_unknown_changes_fail():
    assert change({"summary": "x", "out": ["a"]}, "reset") == {}
    with pytest.raises(ValueError):
        change({}, "explode")


def test_edits_change_and_remove_the_right_lines():
    lines = _lines("ai 0", "ai 1", "ai 2")
    edits = {"lines": {lines[0].id: "edited"}, "out": [lines[1].id]}
    on, off = _apply_edits(lines, edits)
    assert [line.text for line in on] == ["edited", "ai 2"]
    assert [line.text for line in off] == ["ai 1"]


def test_edits_do_not_touch_a_line_that_was_tailored_again():
    edits = {"lines": {line_id("shop:bullet:0", "ai 0"): "edited"}}
    on, _ = _apply_edits(_lines("new ai 0"), edits)
    assert on[0].text == "new ai 0"


def test_a_line_put_back_is_cut_after_the_others():
    cv = CV(name="T", contact=ContactInfo(email="t@example.com"), experience=[JOB])
    lines = _lines("a", "b", "c")
    lines[2].kept = True
    assert _next_cut(cv, {"shop": lines}, "unstarred").text == "b"


def test_own_wording_comes_from_the_named_source():
    assert _own_wording(JOB, "shop:bullet:0") == "mine 0"
    assert _own_wording(JOB, "shop:context") == "A shop"
    assert _own_wording(JOB, "shop:bullet:9") == ""
