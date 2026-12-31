import pytest

from career_copilot.models.domain import SourceChunk, TailoredBullet
from career_copilot.services.wording import guard_bullets, guard_summary, unsupported

REPORTS = SourceChunk(
    source_id="shop:bullet:0",
    source_type="cv_bullet",
    content="[Developer at Example Shop] Made monthly reports faster with PostgreSQL",
)
ALERTS = SourceChunk(
    source_id="shop:bullet:1",
    source_type="cv_bullet",
    content="[Developer at Example Shop] Sent 2,000 alerts a day through Kafka",
)
CHUNKS = [REPORTS, ALERTS]


@pytest.mark.parametrize(
    ("text", "source", "expected"),
    [
        ("Made reports 40% faster", "Made reports faster", "40"),
        ("Built reports with Redis", "Built reports", "Redis"),
        ("Released an iOS app", "Released an app", "iOS"),
        ("Sent 2000 alerts", "Sent 2,000 alerts", None),
        ("Served 20 shops", "Served 200 shops", "20"),
        ("Designed REST APIs", "Built a REST API", None),
        ("Wrote JavaScript", "Wrote JavaScript and Java", None),
        ("Wrote plain Java", "Wrote JavaScript", "Java"),
        ("Created reports. Improved alerts.", "Made reports and alerts", None),
        ("Improved Kafka-based alerts", "Sent alerts with Kafka", None),
    ],
)
def test_unsupported_finds_new_numbers_and_names(text, source, expected):
    assert unsupported(text, source) == expected


def test_a_refused_bullet_goes_back_to_the_original_wording():
    invented = TailoredBullet(text="Made reports 40% faster", source_id="shop:bullet:0")
    kept, refused = guard_bullets([invented], CHUNKS)

    assert [b.text for b in kept] == ["Made monthly reports faster with PostgreSQL"]
    assert refused == [(invented, "40")]


def test_a_bullet_is_checked_against_its_own_source_only():
    wrong_source = TailoredBullet(text="Sent alerts through Kafka", source_id="shop:bullet:0")
    _, refused = guard_bullets([wrong_source], CHUNKS)

    assert refused == [(wrong_source, "Kafka")]


@pytest.mark.parametrize(
    "leak", [", [source_id]: shop:bullet:1", " (shop:bullet:1)", " [shop:bullet:1]"]
)
def test_source_ids_are_removed_from_the_sentence(leak):
    bullet = TailoredBullet(text=f"Sent alerts through Kafka{leak}", source_id="shop:bullet:1")
    kept, refused = guard_bullets([bullet], CHUNKS)

    assert kept[0].text == "Sent alerts through Kafka"
    assert refused == []


def test_summary_loses_only_the_invented_sentence():
    summary = "Developer who used Kafka and PostgreSQL. My ITIL certificate is a plus."
    kept, refused = guard_summary(summary, CHUNKS)

    assert kept == "Developer who used Kafka and PostgreSQL."
    assert refused == [("My ITIL certificate is a plus.", "ITIL")]


@pytest.mark.parametrize(
    ("ending", "kept_ending"),
    [
        (", showcasing leadership skills", ""),
        (", increasing efficiency and reducing errors", ""),
        (", leveraging Python expertise", ""),
        (", reducing noise in 2,000 alerts", ", reducing noise in 2,000 alerts"),
        (", utilizing Kafka", ", utilizing Kafka"),
    ],
)
def test_praise_is_cut_but_facts_stay(ending, kept_ending):
    bullet = TailoredBullet(text=f"Sent daily alerts{ending}", source_id="shop:bullet:1")
    kept, _ = guard_bullets([bullet], CHUNKS)

    assert kept[0].text == f"Sent daily alerts{kept_ending}"
