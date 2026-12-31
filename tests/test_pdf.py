from unittest.mock import MagicMock, patch

import pytest

from career_copilot.models.db import Application


def _make_application(**overrides):
    from datetime import UTC, datetime

    now = datetime.now(UTC)
    defaults = {
        "id": 1,
        "company": "Acme Corp",
        "role": "Backend Engineer",
        "status": "saved",
        "jd_text": "Looking for a backend engineer...",
        "url": None,
        "notes": None,
        "tailoring_result": {
            "tailored_bullets": [
                {
                    "text": "Built REST APIs with .NET Core",
                    "source_id": "internship-mobven:bullet:2",
                    "relevance": "high",
                },
            ],
            "why_i_fit": "Strong backend experience with REST APIs and Docker.",
            "gaps": ["Kubernetes experience"],
        },
        "applied_at": None,
        "created_at": now,
        "updated_at": now,
    }
    defaults.update(overrides)
    app = MagicMock(spec=Application)
    for key, value in defaults.items():
        setattr(app, key, value)
    return app


def test_cv_pdf_route_registered():
    from fastapi.testclient import TestClient

    from career_copilot.main import app

    client = TestClient(app, raise_server_exceptions=False)
    resp = client.get("/dashboard/1/cv.pdf")
    assert resp.status_code != 404


@pytest.mark.asyncio
@patch("career_copilot.api.dashboard.generate_cv_pdf", return_value=b"%PDF-mock-content")
@patch("career_copilot.api.dashboard.list_favorites")
@patch("career_copilot.api.dashboard.get_application")
async def test_download_cv_pdf_returns_pdf(mock_get, mock_favs, mock_pdf):
    from fastapi.testclient import TestClient

    from career_copilot.main import app

    application = _make_application()
    mock_get.return_value = application

    mock_fav = MagicMock()
    mock_fav.bullet_text = "Built REST APIs with .NET Core"
    mock_fav.source_id = "internship-mobven:bullet:2"
    mock_fav.relevance = "high"
    mock_favs.return_value = [mock_fav]

    client = TestClient(app, raise_server_exceptions=False)
    resp = client.get("/dashboard/1/cv.pdf")

    assert resp.status_code == 200
    assert resp.headers["content-type"] == "application/pdf"
    assert b"%PDF-mock-content" in resp.content
    mock_pdf.assert_called_once()
    call_kwargs = mock_pdf.call_args
    assert call_kwargs.kwargs.get("favorite_texts") == {"Built REST APIs with .NET Core"}


@pytest.mark.asyncio
@patch("career_copilot.api.dashboard.get_application", return_value=None)
async def test_download_cv_pdf_not_found(mock_get):
    from fastapi.testclient import TestClient

    from career_copilot.main import app

    client = TestClient(app, raise_server_exceptions=False)
    resp = client.get("/dashboard/999/cv.pdf")

    assert resp.status_code == 404


@pytest.mark.asyncio
@patch("career_copilot.api.dashboard.get_application")
async def test_download_cv_pdf_not_tailored(mock_get):
    from fastapi.testclient import TestClient

    from career_copilot.main import app

    application = _make_application(tailoring_result=None)
    mock_get.return_value = application

    client = TestClient(app, raise_server_exceptions=False)
    resp = client.get("/dashboard/1/cv.pdf")

    assert resp.status_code == 404


def test_edit_favorite_route_registered():
    from fastapi.testclient import TestClient

    from career_copilot.main import app

    client = TestClient(app, raise_server_exceptions=False)
    resp = client.post(
        "/dashboard/favorites/edit",
        data={"application_id": "1", "old_text": "old", "new_text": "new"},
    )
    assert resp.status_code != 405


def test_load_cv_returns_cv_model():
    from career_copilot.services.pdf import load_cv

    cv = load_cv()

    assert cv.name == "Atalay Mudanyali"
    assert cv.contact.email == "atalay.mudanyali@gmail.com"
    assert len(cv.experience) > 0
    assert len(cv.education) > 0


@pytest.mark.asyncio
@patch("career_copilot.api.dashboard.run_in_threadpool")
@patch("career_copilot.api.dashboard.list_favorites", return_value=[])
@patch("career_copilot.api.dashboard.get_application")
async def test_download_cv_pdf_renders_off_the_event_loop(mock_get, mock_favs, mock_threadpool):
    from fastapi.testclient import TestClient

    from career_copilot.main import app
    from career_copilot.services.pdf import generate_cv_pdf

    mock_get.return_value = _make_application()
    mock_threadpool.return_value = b"%PDF-mock"

    client = TestClient(app, raise_server_exceptions=False)
    resp = client.get("/dashboard/1/cv.pdf")

    assert resp.status_code == 200
    assert mock_threadpool.call_args.args[0] is generate_cv_pdf


@pytest.mark.asyncio
@patch("career_copilot.api.dashboard.build_cv")
@patch("career_copilot.api.dashboard.list_favorites", return_value=[])
@patch("career_copilot.api.dashboard.get_application")
async def test_cv_page_shows_the_cv_and_what_was_left_out(mock_get, mock_favs, mock_build):
    from fastapi.testclient import TestClient

    from career_copilot.main import app
    from career_copilot.services.pdf import CVDocument, PlacedBullet, load_cv

    mock_get.return_value = _make_application()
    kept = PlacedBullet("Kept", "internship-mobven:bullet:0")
    cut = PlacedBullet("Wrote unit tests", "internship-kkb:bullet:3")
    context = {
        "cv": load_cv(),
        "bullets_by_source": {"internship-mobven": [kept]},
        "taken_out": {"internship-kkb": [cut]},
        "projects": [],
        "why_i_fit": "Good fit",
    }
    mock_build.return_value = CVDocument(
        b"%PDF", 1, 10, {"internship-mobven": [kept]}, [cut], context
    )

    resp = TestClient(app).get("/dashboard/1/cv-page")

    assert resp.status_code == 200
    assert "Fits on one page" in resp.text
    assert ">Kept</span>" in resp.text
    assert "1 line left out to fit" in resp.text
    assert "<s>Wrote unit tests</s>" in resp.text
    assert "Wrote unit tests" in resp.text
