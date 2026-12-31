import json
from typing import Literal

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool

from career_copilot.db import get_session
from career_copilot.models.domain import ApplicationCreate, ApplicationStatus, ApplicationUpdate
from career_copilot.services.applications import (
    create_application,
    delete_application,
    get_application,
    get_applications_by_ids,
    list_applications,
    store_tailoring_result,
    update_application,
)
from career_copilot.services.cv_edits import change, line_id
from career_copilot.services.favorites import (
    add_favorite,
    edit_favorite,
    get_favorited_texts,
    list_all_favorites,
    list_favorites,
    remove_favorite,
    toggle_favorite,
)
from career_copilot.services.filenames import content_disposition
from career_copilot.services.pdf import build_cv, generate_cv_pdf
from career_copilot.services.retrieval import retrieve
from career_copilot.services.tailoring import get_source_chunks, tailor_rag
from career_copilot.services.tailoring_versions import (
    create_version,
    delete_version,
    get_latest_version,
    get_version,
    list_versions,
)
from career_copilot.templating import templates

router = APIRouter(tags=["dashboard"])

# Optional fields an empty form input may clear; required fields ignore empty input.
CLEARABLE_FIELDS = {"notes", "url"}


class ApplicationView:
    """Template stand-in that shows a different tailoring result for an application.

    Assigning to the ORM object instead would mark it dirty, and the next query in the
    request autoflushes an UPDATE; any later commit would overwrite the stored result.
    """

    def __init__(self, application, tailoring_result: dict | None):
        self._application = application
        self.tailoring_result = tailoring_result

    def __getattr__(self, name):
        return getattr(self._application, name)


@router.get("/")
async def index(request: Request):
    return templates.TemplateResponse(request, "index.html")


async def _desk(
    request: Request, session: AsyncSession, application=None, status: str | None = None
):
    """The job list with one job open. Without an application, the list's first job shows."""
    everything = await list_applications(session)
    counts = {s.value: 0 for s in ApplicationStatus}
    for item in everything:
        counts[item.status] = counts.get(item.status, 0) + 1
    if status not in counts:
        status = None
    listed = [item for item in everything if status is None or item.status == status]

    shown = application or (listed[0] if listed else None)
    context = {
        "applications": listed,
        "app": shown,
        "opened": application is not None,  # on a phone, show this job and not the list
        "total": len(everything),
        "counts": counts,
        "status_filter": status,
    }
    if shown:
        versions = await list_versions(session, shown.id)
        current = _current_version(shown, versions)
        context["versions"] = versions
        context["version"] = context["current"] = current
        context["favorited_texts"] = await get_favorited_texts(session, shown.id)
    return templates.TemplateResponse(request, "dashboard/desk.html", context)


def _current_version(application, versions: list):
    """The version the CV is made from. Older data doesn't name one: that was the latest."""
    wanted = (application.tailoring_result or {}).get("version_id")
    return next((v for v in versions if v.id == wanted), versions[0] if versions else None)


def _reload(request: Request, url: str) -> Response:
    """Send the browser to `url`: htmx needs a header, a plain form a redirect."""
    if request.headers.get("HX-Request") == "true":
        return Response(headers={"HX-Redirect": url})
    return RedirectResponse(url=url, status_code=303)


def _cv_changed(response: Response) -> Response:
    """Tell the page to fetch the CV again."""
    response.headers["HX-Trigger"] = "cv-changed"
    return response


@router.get("/dashboard")
async def dashboard_list(
    request: Request,
    status: str | None = None,
    session: AsyncSession = Depends(get_session),
):
    return await _desk(request, session, status=status)


@router.post("/dashboard")
async def dashboard_create(
    request: Request,
    company: str = Form(),
    role: str = Form(),
    jd_text: str = Form(),
    url: str | None = Form(None),
    notes: str | None = Form(None),
    session: AsyncSession = Depends(get_session),
):
    data = ApplicationCreate(
        company=company, role=role, jd_text=jd_text, url=url or None, notes=notes or None
    )
    application = await create_application(session, data)
    return _reload(request, f"/dashboard/{application.id}")


@router.get("/dashboard/pipeline")
async def dashboard_pipeline():
    """The board became the status tabs; old links still work."""
    return RedirectResponse(url="/dashboard", status_code=303)


@router.get("/dashboard/favorites")
async def dashboard_favorites(
    request: Request,
    session: AsyncSession = Depends(get_session),
):
    favorites = await list_all_favorites(session)
    apps_by_id = await get_applications_by_ids(session, {fav.application_id for fav in favorites})
    return templates.TemplateResponse(
        request,
        "dashboard/favorites.html",
        {"favorites": favorites, "apps_by_id": apps_by_id},
    )


@router.post("/dashboard/favorites/toggle")
async def dashboard_toggle_favorite(
    request: Request,
    application_id: int = Form(),
    bullet_text: str = Form(),
    source_id: str = Form(),
    relevance: str = Form("medium"),
    view: str = Form(""),
    session: AsyncSession = Depends(get_session),
):
    is_favorited = await toggle_favorite(session, application_id, bullet_text, source_id, relevance)

    if view == "starred":
        return _cv_changed(await dashboard_starred_bullets(request, application_id, session))

    response = templates.TemplateResponse(
        request,
        "dashboard/_bullet_star.html",
        {
            "bullet": {
                "text": bullet_text,
                "source_id": source_id,
                "relevance": relevance,
            },
            "app_id": application_id,
            "is_favorited": is_favorited,
        },
    )
    return _cv_changed(response)


@router.get("/dashboard/{application_id}")
async def dashboard_detail(
    request: Request,
    application_id: int,
    status: str | None = None,
    session: AsyncSession = Depends(get_session),
):
    application = await get_application(session, application_id)
    if not application:
        return templates.TemplateResponse(request, "dashboard/404.html", status_code=404)
    return await _desk(request, session, application, status)


@router.patch("/dashboard/{application_id}")
async def dashboard_update(
    request: Request,
    application_id: int,
    session: AsyncSession = Depends(get_session),
):
    application = await get_application(session, application_id)
    if not application:
        return HTMLResponse("Not found", status_code=404)

    form_data = await request.form()
    update_fields = {}
    for field in ("status", "notes", "company", "role", "jd_text", "url"):
        if field in form_data:
            value = form_data[field]
            if value != "":
                update_fields[field] = value
            elif field in CLEARABLE_FIELDS:
                update_fields[field] = None

    data = ApplicationUpdate(**update_fields)
    await update_application(session, application, data)
    return _reload(request, f"/dashboard/{application_id}")


@router.post("/dashboard/{application_id}/tailor")
async def dashboard_tailor(
    request: Request,
    application_id: int,
    session: AsyncSession = Depends(get_session),
):
    application = await get_application(session, application_id)
    if not application:
        return HTMLResponse("Not found", status_code=404)

    chunks = await retrieve(application.jd_text, session)
    all_chunks = get_source_chunks()
    retrieved_ids = {c.source_id for c in chunks}
    filler_chunks = [c for c in all_chunks if c.source_id not in retrieved_ids]
    result = await tailor_rag(application.jd_text, chunks, filler_chunks=filler_chunks)
    result_dict = result.model_dump()
    old_limits = (application.tailoring_result or {}).get("bullet_limits")
    if old_limits:
        result_dict["bullet_limits"] = old_limits
    version = await create_version(session, application.id, result_dict)
    await store_tailoring_result(session, application, {**result_dict, "version_id": version.id})
    return _reload(request, f"/dashboard/{application_id}")


@router.post("/dashboard/{application_id}/notes/add")
async def dashboard_add_note(
    request: Request,
    application_id: int,
    note_text: str = Form(),
    session: AsyncSession = Depends(get_session),
):
    application = await get_application(session, application_id)
    if not application:
        return HTMLResponse("Not found", status_code=404)

    note_text = note_text.strip()
    if note_text:
        existing = application.notes or ""
        new_notes = f"{existing}\n{note_text}" if existing.strip() else note_text
        data = ApplicationUpdate(notes=new_notes)
        application = await update_application(session, application, data)

    return templates.TemplateResponse(
        request, "dashboard/_notes_section.html", {"app": application}
    )


@router.post("/dashboard/{application_id}/notes/remove")
async def dashboard_remove_note(
    request: Request,
    application_id: int,
    note_index: int = Form(),
    session: AsyncSession = Depends(get_session),
):
    application = await get_application(session, application_id)
    if not application:
        return HTMLResponse("Not found", status_code=404)

    lines = (application.notes or "").split("\n")
    notes = [n for n in lines if n.strip()]
    if 0 <= note_index < len(notes):
        notes.pop(note_index)

    new_notes = "\n".join(notes) if notes else None
    data = ApplicationUpdate(notes=new_notes)
    application = await update_application(session, application, data)

    return templates.TemplateResponse(
        request, "dashboard/_notes_section.html", {"app": application}
    )


@router.get("/dashboard/{application_id}/starred")
async def dashboard_starred_bullets(
    request: Request,
    application_id: int,
    session: AsyncSession = Depends(get_session),
):
    application = await get_application(session, application_id)
    if not application:
        return HTMLResponse("Not found", status_code=404)

    favorites = await list_favorites(session, application_id)
    versions = await list_versions(session, application_id)

    starred_result = {
        "tailored_bullets": [
            {"text": f.bullet_text, "source_id": f.source_id, "relevance": f.relevance}
            for f in favorites
        ],
    }
    if versions:
        latest = versions[0]
        if latest.tailoring_result:
            starred_result["why_i_fit"] = latest.tailoring_result.get("why_i_fit", "")
            starred_result["gaps"] = latest.tailoring_result.get("gaps", [])

    active_fit = starred_result.get("why_i_fit", "")
    version_fits = []
    for v in reversed(versions):
        if v.tailoring_result:
            version_fits.append(
                {
                    "version_number": v.version_number,
                    "version_id": v.id,
                    "why_i_fit": v.tailoring_result.get("why_i_fit", ""),
                    "gaps": v.tailoring_result.get("gaps", []),
                    "covered_gaps": v.tailoring_result.get("covered_gaps", []),
                    "is_active": v.tailoring_result.get("why_i_fit", "") == active_fit,
                }
            )

    raw_result = application.tailoring_result or {}
    bullet_limits = raw_result.get("bullet_limits", {})

    favorited = await get_favorited_texts(session, application_id)
    return templates.TemplateResponse(
        request,
        "dashboard/_tailoring_result.html",
        {
            "app": ApplicationView(application, starred_result),
            "version": None,
            "current": _current_version(application, versions),
            "versions": versions,
            "favorited_texts": favorited,
            "is_starred_view": True,
            "version_fits": version_fits,
            "bullet_limits": bullet_limits,
        },
    )


@router.post("/dashboard/{application_id}/use-fit/{version_id}")
async def dashboard_use_fit(
    request: Request,
    application_id: int,
    version_id: int,
    session: AsyncSession = Depends(get_session),
):
    application = await get_application(session, application_id)
    if not application:
        return HTMLResponse("Not found", status_code=404)

    version = await get_version(session, version_id)
    if not version or version.application_id != application_id:
        return HTMLResponse("Version not found", status_code=404)

    result = dict(application.tailoring_result or {})
    result["why_i_fit"] = version.tailoring_result.get("why_i_fit", "")
    result["gaps"] = version.tailoring_result.get("gaps", [])
    result["edits"] = change(result.get("edits"), "summary")  # or it would hide this one
    await store_tailoring_result(session, application, result)

    favorites = await list_favorites(session, application_id)
    versions = await list_versions(session, application_id)

    starred_result = {
        "tailored_bullets": [
            {"text": f.bullet_text, "source_id": f.source_id, "relevance": f.relevance}
            for f in favorites
        ],
        "why_i_fit": result["why_i_fit"],
        "gaps": result["gaps"],
    }

    version_fits = []
    for v in reversed(versions):
        if v.tailoring_result:
            version_fits.append(
                {
                    "version_number": v.version_number,
                    "version_id": v.id,
                    "why_i_fit": v.tailoring_result.get("why_i_fit", ""),
                    "gaps": v.tailoring_result.get("gaps", []),
                    "covered_gaps": v.tailoring_result.get("covered_gaps", []),
                    "is_active": v.tailoring_result.get("why_i_fit", "") == result["why_i_fit"],
                }
            )

    bullet_limits = result.get("bullet_limits", {})

    favorited = await get_favorited_texts(session, application_id)
    response = templates.TemplateResponse(
        request,
        "dashboard/_tailoring_result.html",
        {
            "app": ApplicationView(application, starred_result),
            "version": None,
            "current": _current_version(application, versions),
            "versions": versions,
            "favorited_texts": favorited,
            "is_starred_view": True,
            "version_fits": version_fits,
            "bullet_limits": bullet_limits,
        },
    )
    return _cv_changed(response)


@router.get("/dashboard/{application_id}/versions/{version_id}")
async def dashboard_version_detail(
    request: Request,
    application_id: int,
    version_id: int,
    session: AsyncSession = Depends(get_session),
):
    application = await get_application(session, application_id)
    if not application:
        return HTMLResponse("Not found", status_code=404)

    version = await get_version(session, version_id)
    if not version or version.application_id != application_id:
        return HTMLResponse("Version not found", status_code=404)

    versions = await list_versions(session, application_id)
    bullet_limits = (version.tailoring_result or {}).get("bullet_limits", {})

    favorited = await get_favorited_texts(session, application_id)
    return templates.TemplateResponse(
        request,
        "dashboard/_tailoring_result.html",
        {
            "app": ApplicationView(application, version.tailoring_result),
            "version": version,
            "current": _current_version(application, versions),
            "versions": versions,
            "favorited_texts": favorited,
            "bullet_limits": bullet_limits,
        },
    )


@router.delete("/dashboard/{application_id}/versions/{version_id}")
async def dashboard_delete_version(
    request: Request,
    application_id: int,
    version_id: int,
    session: AsyncSession = Depends(get_session),
):
    application = await get_application(session, application_id)
    if not application:
        return HTMLResponse("Not found", status_code=404)

    version = await get_version(session, version_id)
    if not version or version.application_id != application_id:
        return HTMLResponse("Version not found", status_code=404)

    current = _current_version(application, await list_versions(session, application_id))
    await delete_version(session, version)

    if current and current.id == version_id:
        latest = await get_latest_version(session, application_id)
        result = {**latest.tailoring_result, "version_id": latest.id} if latest else None
        await store_tailoring_result(session, application, result)
    return _reload(request, f"/dashboard/{application_id}")


@router.post("/dashboard/{application_id}/versions/{version_id}/use")
async def dashboard_use_version(
    request: Request,
    application_id: int,
    version_id: int,
    session: AsyncSession = Depends(get_session),
):
    application = await get_application(session, application_id)
    version = await get_version(session, version_id)
    if not application or not version or version.application_id != application_id:
        return HTMLResponse("Version not found", status_code=404)

    result = {**version.tailoring_result, "version_id": version_id}
    await store_tailoring_result(session, application, result)
    return _reload(request, f"/dashboard/{application_id}")


async def _cv_inputs(session: AsyncSession, application) -> tuple[dict, dict]:
    """The tailoring result with every starred bullet in it, and the PDF options."""
    favorites = await list_favorites(session, application.id)
    result = dict(application.tailoring_result)
    result["tailored_bullets"] = list(result.get("tailored_bullets", []))
    existing_texts = {b["text"] for b in result["tailored_bullets"]}
    for fav in favorites:
        if fav.bullet_text not in existing_texts:
            result["tailored_bullets"].append(
                {
                    "text": fav.bullet_text,
                    "source_id": fav.source_id,
                    "relevance": fav.relevance,
                }
            )
    options = {
        "favorite_texts": {f.bullet_text for f in favorites},
        "bullet_limits": application.tailoring_result.get("bullet_limits") or {},
        "job_text": application.jd_text,
        "edits": application.tailoring_result.get("edits") or {},
    }
    return result, options


@router.get("/dashboard/{application_id}/cv.pdf")
async def download_cv_pdf(
    application_id: int,
    session: AsyncSession = Depends(get_session),
):
    application = await get_application(session, application_id)
    if not application or not application.tailoring_result:
        return HTMLResponse("Application not found or not yet tailored", status_code=404)

    result, options = await _cv_inputs(session, application)
    # WeasyPrint is synchronous and CPU-heavy; running it in a worker thread keeps the
    # event loop free so other requests aren't blocked while the PDF renders.
    pdf_bytes = await run_in_threadpool(
        generate_cv_pdf, result, application.company, application.role, **options
    )
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": content_disposition(application.company, application.role)},
    )


@router.get("/dashboard/{application_id}/cv-page")
async def dashboard_cv_page(
    request: Request,
    application_id: int,
    session: AsyncSession = Depends(get_session),
):
    """The CV exactly as the PDF has it, and what fitting to one page left out."""
    application = await get_application(session, application_id)
    if not application or not application.tailoring_result:
        return HTMLResponse("Application not found or not yet tailored", status_code=404)

    result, options = await _cv_inputs(session, application)
    doc = await run_in_threadpool(
        build_cv, result, application.company, application.role, **options
    )
    return templates.TemplateResponse(
        request,
        "dashboard/_cv_page.html",
        {"doc": doc, "result": result, "editing": True, **doc.context},
    )


@router.post("/dashboard/{application_id}/cv")
async def dashboard_edit_cv(
    request: Request,
    application_id: int,
    action: Literal["text", "summary", "remove", "restore", "projects", "star", "unstar", "reset"],
    line: str = Form(""),
    text: str = Form(""),
    old: str = Form(""),
    session: AsyncSession = Depends(get_session),
):
    """Save one change made on the CV itself, and send the CV back.

    The candidate's own words aren't checked by the wording guard: they know what is true.
    """
    application = await get_application(session, application_id)
    if not application or not application.tailoring_result:
        return HTMLResponse("Application not found or not yet tailored", status_code=404)

    result = dict(application.tailoring_result)
    edits = dict(result.get("edits") or {})
    source_id = line.partition("#")[0]
    if action == "star":
        # Star what the page shows, so an edited line survives tailoring again.
        await add_favorite(session, application_id, old, source_id)
        edits = change(edits, "text", line)
    elif action == "unstar":
        await remove_favorite(session, application_id, old)
        tailored = [b for b in result.get("tailored_bullets", []) if b["source_id"] == source_id]
        if tailored and old not in [b["text"] for b in tailored]:
            edits = change(edits, "text", line_id(source_id, tailored[0]["text"]), old)
    elif action == "projects":
        edits["projects"] = [str(title) for title in json.loads(text)]
    elif (
        action == "text"
        and text.strip()
        and old in await get_favorited_texts(session, application_id)
    ):
        await edit_favorite(session, application_id, old, " ".join(text.split()))
    else:
        edits = change(edits, action, line, text)

    await store_tailoring_result(session, application, {**result, "edits": edits})
    version = _current_version(application, await list_versions(session, application_id))
    if version:  # so the changes stay with this version after tailoring again
        version.tailoring_result = {**version.tailoring_result, "edits": edits}
        await session.commit()
        await session.refresh(application)

    response = await dashboard_cv_page(request, application_id, session)
    if action in ("star", "unstar"):
        response.headers["HX-Trigger"] = "stars-changed"
    return response


@router.post("/dashboard/{application_id}/bullet-limits")
async def dashboard_set_bullet_limits(
    request: Request,
    application_id: int,
    session: AsyncSession = Depends(get_session),
):
    application = await get_application(session, application_id)
    if not application:
        return HTMLResponse("Not found", status_code=404)

    form = await request.form()
    result = dict(application.tailoring_result or {})
    limits: dict[str, int] = {}
    for key, val in form.items():
        if key.startswith("limit_"):
            exp_id = key[6:]
            try:
                limits[exp_id] = max(1, min(int(val), 6))
            except ValueError:
                pass
    result["bullet_limits"] = limits
    await store_tailoring_result(session, application, result)

    view = form.get("view", "starred")
    if view == "version":
        version_id = int(form.get("version_id", 0))
        response = await dashboard_version_detail(request, application_id, version_id, session)
    else:
        response = await dashboard_starred_bullets(request, application_id, session)
    return _cv_changed(response)


@router.post("/dashboard/favorites/edit")
async def dashboard_edit_favorite(
    request: Request,
    application_id: int = Form(),
    old_text: str = Form(),
    new_text: str = Form(),
    session: AsyncSession = Depends(get_session),
):
    new_text = new_text.strip()
    if new_text and new_text != old_text:
        await edit_favorite(session, application_id, old_text, new_text)
    return _cv_changed(await dashboard_starred_bullets(request, application_id, session))


@router.delete("/dashboard/{application_id}")
async def dashboard_delete(
    request: Request,
    application_id: int,
    session: AsyncSession = Depends(get_session),
):
    application = await get_application(session, application_id)
    if application:
        await delete_application(session, application)
    return _reload(request, "/dashboard")
