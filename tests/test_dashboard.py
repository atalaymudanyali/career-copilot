import pytest


def test_index_returns_html():
    from fastapi.testclient import TestClient

    from career_copilot.main import app

    client = TestClient(app)
    response = client.get("/")
    assert response.status_code == 200
    assert "text/html" in response.headers["content-type"]
    assert "Career Copilot" in response.text


def test_index_contains_dashboard_link():
    from fastapi.testclient import TestClient

    from career_copilot.main import app

    client = TestClient(app)
    response = client.get("/")
    assert '/dashboard"' in response.text


def _job(job_id, status="saved", tailored=None):
    from types import SimpleNamespace

    return SimpleNamespace(
        id=job_id,
        company=f"Company {job_id}",
        role="Backend <Developer>",
        status=status,
        jd_text="Java and PostgreSQL",
        url=None,
        notes=None,
        tailoring_result=tailored,
    )


def _open(path, jobs, **request):
    """Fetch a page with the real templates and made-up jobs in place of the database."""
    from unittest.mock import AsyncMock, patch

    from fastapi.testclient import TestClient

    from career_copilot.db import get_session
    from career_copilot.main import app

    def find(session, job_id):
        return next((job for job in jobs if job.id == job_id), None)

    app.dependency_overrides[get_session] = lambda: AsyncMock()
    try:
        with (
            patch("career_copilot.api.dashboard.list_applications", return_value=jobs),
            patch("career_copilot.api.dashboard.get_application", side_effect=find),
            patch("career_copilot.api.dashboard.list_versions", return_value=[]),
            patch("career_copilot.api.dashboard.get_favorited_texts", return_value=set()),
        ):
            return TestClient(app, follow_redirects=False).request("GET", path, **request)
    finally:
        app.dependency_overrides.clear()


def test_the_list_opens_its_first_job():
    page = _open("/dashboard", [_job(1), _job(2, "applied")]).text

    assert "Company 1" in page and "Company 2" in page
    assert "All 2" in page and "Applied 1" in page
    assert "Tailor my CV" in page
    assert "/dashboard/1/cv-page" not in page  # nothing to show before tailoring
    assert "Backend &lt;Developer&gt;" in page and "<Developer>" not in page


def test_a_status_tab_filters_the_list_and_stays_on():
    page = _open("/dashboard?status=applied", [_job(1), _job(2, "applied")]).text

    assert "Company 1" not in page
    assert 'href="/dashboard/2?status=applied"' in page


def test_an_unknown_status_shows_every_job():
    assert "Company 1" in _open("/dashboard?status=nonsense", [_job(1)]).text


def test_a_tailored_job_shows_its_cv_and_gaps():
    tailored = {"tailored_bullets": [], "why_i_fit": "Good fit", "gaps": ["Kubernetes"]}
    page = _open("/dashboard/1", [_job(1, tailored=tailored)]).text

    assert 'hx-get="/dashboard/1/cv-page"' in page
    assert "Download PDF" in page
    assert "Kubernetes" in page


def test_no_jobs_and_unknown_jobs_have_their_own_pages():
    assert "No jobs yet" in _open("/dashboard", []).text
    assert _open("/dashboard/99", []).status_code == 404


def test_old_pipeline_links_lead_to_the_list():
    response = _open("/dashboard/pipeline", [])
    assert response.status_code == 303
    assert response.headers["location"] == "/dashboard"


async def _call_with_application(handler, application, **kwargs):
    from unittest.mock import AsyncMock, MagicMock, patch

    session = AsyncMock()
    with (
        patch("career_copilot.api.dashboard.get_application", return_value=application),
        patch("career_copilot.api.dashboard.list_versions", return_value=[]),
        patch("career_copilot.api.dashboard.get_favorited_texts", return_value=set()),
        patch("career_copilot.api.dashboard.templates") as templates,
    ):
        await handler(request=MagicMock(), application_id=1, session=session, **kwargs)
    return templates


def _application(notes):
    from unittest.mock import MagicMock

    from career_copilot.models.db import Application

    app = MagicMock(spec=Application)
    app.notes = notes
    app.company = "Acme Corp"
    return app


@pytest.mark.asyncio
async def test_removing_the_last_note_clears_notes():
    from career_copilot.api.dashboard import dashboard_remove_note

    application = _application("only note")
    await _call_with_application(dashboard_remove_note, application, note_index=0)

    assert application.notes is None


@pytest.mark.asyncio
async def test_empty_required_field_in_form_is_ignored():
    from unittest.mock import AsyncMock, MagicMock, patch

    from career_copilot.api.dashboard import dashboard_update

    application = _application("keep")
    request = MagicMock()
    request.form = AsyncMock(return_value={"company": "", "notes": ""})
    with (
        patch("career_copilot.api.dashboard.get_application", return_value=application),
        patch("career_copilot.api.dashboard.list_versions", return_value=[]),
        patch("career_copilot.api.dashboard.get_favorited_texts", return_value=set()),
        patch("career_copilot.api.dashboard.templates"),
    ):
        await dashboard_update(request=request, application_id=1, session=AsyncMock())

    assert application.company == "Acme Corp"
    assert application.notes is None


@pytest.mark.asyncio
async def test_version_view_does_not_modify_the_application():
    from unittest.mock import AsyncMock, MagicMock, patch

    from career_copilot.api.dashboard import dashboard_version_detail

    application = _application("notes")
    application.tailoring_result = {"tailored_bullets": [], "why_i_fit": "latest"}
    version = MagicMock()
    version.application_id = 1
    version.tailoring_result = {"tailored_bullets": [], "why_i_fit": "old version"}

    with (
        patch("career_copilot.api.dashboard.get_application", return_value=application),
        patch("career_copilot.api.dashboard.get_version", return_value=version),
        patch("career_copilot.api.dashboard.list_versions", return_value=[version]),
        patch("career_copilot.api.dashboard.get_favorited_texts", return_value=set()),
        patch("career_copilot.api.dashboard.templates") as templates,
    ):
        await dashboard_version_detail(
            request=MagicMock(), application_id=1, version_id=5, session=AsyncMock()
        )

    assert application.tailoring_result["why_i_fit"] == "latest"
    shown = templates.TemplateResponse.call_args.args[2]["app"]
    assert shown.tailoring_result["why_i_fit"] == "old version"
    assert shown.company == "Acme Corp"


@pytest.mark.asyncio
async def test_favorites_page_fetches_applications_in_one_call():
    from unittest.mock import AsyncMock, MagicMock, patch

    from career_copilot.api.dashboard import dashboard_favorites

    favorites = [MagicMock(application_id=i % 3) for i in range(9)]
    with (
        patch("career_copilot.api.dashboard.list_all_favorites", return_value=favorites),
        patch("career_copilot.api.dashboard.get_applications_by_ids", return_value={}) as by_ids,
        patch("career_copilot.api.dashboard.get_application") as single,
        patch("career_copilot.api.dashboard.templates"),
    ):
        await dashboard_favorites(request=MagicMock(), session=AsyncMock())

    by_ids.assert_awaited_once()
    assert by_ids.await_args.args[1] == {0, 1, 2}
    single.assert_not_called()


async def _edit(result, favorites=(), **form):
    """Run one edit against made-up data. Returns the stored result and the version."""
    from types import SimpleNamespace
    from unittest.mock import AsyncMock, MagicMock, patch

    from career_copilot.api.dashboard import dashboard_edit_cv

    job = _job(1, tailored=result)
    version = SimpleNamespace(id=7, tailoring_result={"why_i_fit": "from the version"})
    values = {"line": "", "text": "", "old": "", **form}
    where = "career_copilot.api.dashboard."
    with (
        patch(where + "get_application", return_value=job),
        patch(where + "list_versions", return_value=[version]),
        patch(where + "get_favorited_texts", return_value=set(favorites)),
        patch(where + "add_favorite") as add,
        patch(where + "remove_favorite"),
        patch(where + "edit_favorite") as edit,
        patch(where + "dashboard_cv_page", return_value=MagicMock()),
        patch(where + "store_tailoring_result") as store,
    ):
        await dashboard_edit_cv(MagicMock(), 1, session=AsyncMock(), **values)
    return store.await_args.args[2], version, add, edit


@pytest.mark.asyncio
async def test_an_edit_is_saved_with_the_job_and_its_version():
    before = {"tailored_bullets": [], "version_id": 7}
    stored, version, _, _ = await _edit(before, action="text", line="a#1", text="My words")

    assert stored["edits"] == {"lines": {"a#1": "My words"}}
    assert version.tailoring_result["edits"] == stored["edits"]
    assert version.tailoring_result["why_i_fit"] == "from the version"
    assert "edits" not in before


@pytest.mark.asyncio
async def test_editing_a_starred_line_edits_the_star():
    form = {"action": "text", "line": "a#1", "old": "Old", "text": "New"}
    stored, _, _, edit = await _edit({"tailored_bullets": []}, ["Old"], **form)
    assert edit.await_args.args[2:] == ("Old", "New")
    assert stored["edits"] == {}


@pytest.mark.asyncio
async def test_unstarring_an_edited_line_keeps_its_words():
    from career_copilot.services.cv_edits import line_id

    result = {"tailored_bullets": [{"text": "AI text", "source_id": "shop:bullet:0"}]}
    form = {"action": "unstar", "line": "shop:bullet:0#x", "old": "My words"}
    stored, _, _, _ = await _edit(result, **form)
    assert stored["edits"]["lines"] == {line_id("shop:bullet:0", "AI text"): "My words"}
