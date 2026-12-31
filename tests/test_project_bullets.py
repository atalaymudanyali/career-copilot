from career_copilot.models.domain import CVProject
from career_copilot.services.pdf import choose_project_bullets, choose_projects, load_cv_projects

PROJECT = CVProject(
    title="Example",
    tech="Python",
    bullets=[
        {"text": "what it is"},
        {"text": "measured", "topics": ["LLM", "evaluation"]},
        {"text": "deployed", "topics": ["Docker", "Kubernetes"]},
    ],
)


def test_the_ad_decides_the_second_bullet():
    assert choose_project_bullets(PROJECT, "LLM evaluation") == ["what it is", "measured"]
    assert choose_project_bullets(PROJECT, "Docker, Kubernetes") == ["what it is", "deployed"]


def test_file_order_is_the_default():
    assert choose_project_bullets(PROJECT, "") == ["what it is", "measured"]
    assert choose_project_bullets(PROJECT, "LLM and Docker") == ["what it is", "measured"]


def test_topics_match_whole_words_only():
    project = PROJECT.model_copy(deep=True)
    project.bullets[2].topics = ["AI"]
    assert choose_project_bullets(project, "email and maintenance") == ["what it is", "measured"]


def test_every_real_project_shows_two_bullets():
    for project in load_cv_projects():
        assert len(choose_project_bullets(project, "")) == 2
        assert all(bullet.topics for bullet in project.bullets[1:])


def _titles(job_text):
    return [project.title for project in choose_projects(load_cv_projects(), job_text)]


def test_the_ad_decides_which_two_projects_show():
    assert _titles("Backend developer, Redis and PostgreSQL")[0] == "QuickBytes"
    assert _titles("LLM evaluation, prompt work and MCP agents") == [
        "Career Copilot",
        "AI Triage Pipeline",
    ]
    assert _titles("") == ["QuickBytes", "Career Copilot"]


def test_go_the_language_is_not_go_the_verb():
    ad = "LLM evaluation and agents. You go the extra mile."
    assert "QuickBytes" not in _titles(ad)
