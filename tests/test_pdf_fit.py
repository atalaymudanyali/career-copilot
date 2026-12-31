"""One-page fitting, tested with a fake renderer so no PDF engine is needed."""

from types import SimpleNamespace

from career_copilot.models.domain import CV, ContactInfo, Experience
from career_copilot.services.pdf import (
    TEXT_SIZES_PT,
    _choose_for_experience,
    _fit_to_one_page,
)

NEWEST = "newest-job"
OLDER = "older-job"


def _cv():
    def job(exp_id, count, most, least):
        bullets = [f"{exp_id} original {i}" for i in range(count)]
        return Experience(
            id=exp_id,
            role="Developer",
            company="Example",
            dates="2024",
            bullets=bullets,
            max_bullets=most,
            min_bullets=least,
        )

    return CV(
        name="Test User",
        contact=ContactInfo(email="test@example.com"),
        experience=[job(NEWEST, 7, 6, 5), job(OLDER, 4, 3, 2)],
    )


def _bullet(exp_id, i, relevance="high", text=None):
    return {
        "text": text or f"{exp_id} fact {i}",
        "source_id": f"{exp_id}:bullet:{i}",
        "relevance": relevance,
    }


def _choose(tailored, starred=frozenset(), limits=None):
    cv = _cv()
    limits = limits or {}
    return cv, {
        e.id: _choose_for_experience(e, tailored, set(starred), limits.get(e.id, e.max_bullets))
        for e in cv.experience
    }


def _renderer(capacity):
    """Pretend a page holds `capacity` bullets at 10pt and one more per smaller size."""

    def render(bullets, text_pt):
        used = sum(len(b) for b in bullets.values())
        room = capacity + TEXT_SIZES_PT.index(text_pt)
        return SimpleNamespace(pages=[1] if used <= room else [1, 2])

    return render


def _all_high():
    return [_bullet(OLDER, i) for i in range(4)] + [_bullet(NEWEST, i) for i in range(7)]


def test_older_job_gives_up_space_before_newest_job():
    cv, bullets = _choose(_all_high())
    assert (len(bullets[NEWEST]), len(bullets[OLDER])) == (6, 3)

    doc, text_pt, left_out = _fit_to_one_page(cv, bullets, _renderer(8))

    assert len(doc.pages) == 1
    assert (len(bullets[NEWEST]), len(bullets[OLDER])) == (6, 2)
    assert text_pt == 10
    assert [b.source_id.split(":")[0] for b in left_out] == [OLDER]


def test_text_shrinks_before_a_newest_job_bullet_is_cut():
    cv, bullets = _choose(_all_high())
    _, text_pt, _ = _fit_to_one_page(cv, bullets, _renderer(6))

    assert text_pt == TEXT_SIZES_PT[-1]
    assert (len(bullets[NEWEST]), len(bullets[OLDER])) == (6, 2)


def test_irrelevant_newest_job_bullets_still_fill_its_minimum():
    tailored = [_bullet(OLDER, i) for i in range(4)]
    tailored += [_bullet(NEWEST, i, "low") for i in reversed(range(7))]
    _, bullets = _choose(tailored)

    # The CV lists its strongest facts first, whatever order the model returned.
    assert [b.source_id[-1] for b in bullets[NEWEST]] == ["0", "1", "2", "3", "4"]


def test_missing_tailored_bullets_use_originals_up_to_the_minimum():
    cv, bullets = _choose([])

    assert [b.text for b in bullets[NEWEST]] == cv.experience[0].bullets[:5]
    assert len(bullets[OLDER]) == 2


def test_starred_bullets_are_the_last_to_go():
    starred = {f"{OLDER} fact 0", f"{OLDER} fact 1", f"{OLDER} fact 2"}
    cv, bullets = _choose(_all_high(), starred)
    _fit_to_one_page(cv, bullets, _renderer(3))

    assert all(b.starred for b in bullets[OLDER])
    assert len(bullets[OLDER]) == 3


def test_always_ends_when_nothing_is_left_to_cut():
    cv, bullets = _choose(_all_high())
    doc, _, _ = _fit_to_one_page(cv, bullets, _renderer(-5))

    assert len(doc.pages) == 2
    assert all(len(b) == 1 for b in bullets.values())


def test_same_fact_is_not_used_twice():
    tailored = [_bullet(NEWEST, 0), _bullet(NEWEST, 0, text="same fact, reworded")]
    _, bullets = _choose(tailored)

    assert [b.source_id for b in bullets[NEWEST]].count(f"{NEWEST}:bullet:0") == 1


def test_context_line_is_not_repeated_as_a_bullet():
    tailored = [{"text": "Shipped it", "source_id": f"{NEWEST}:context", "relevance": "high"}]
    _, bullets = _choose(tailored)

    assert "Shipped it" not in [b.text for b in bullets[NEWEST]]


def test_user_limit_wins_over_the_minimum():
    _, bullets = _choose(_all_high(), limits={NEWEST: 2})

    assert len(bullets[NEWEST]) == 2
