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
from career_copilot.services.favorites import (
    edit_favorite,
    get_favorited_texts,
    list_all_favorites,
    list_favorites,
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


@router.get("/dashboard")
async def dashboard_list(
    request: Request,
    status: str | None = None,
    session: AsyncSession = Depends(get_session),
):
    applications = await list_applications(session, status)
    return templates.TemplateResponse(
        request,
        "dashboard/list.html",
        {"applications": applications, "status_filter": status},
    )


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
    data = ApplicationCreate(company=company, role=role, jd_text=jd_text, url=url, notes=notes)
    application = await create_application(session, data)

    is_htmx = request.headers.get("HX-Request") == "true"
    if is_htmx:
        return templates.TemplateResponse(request, "dashboard/_app_row.html", {"app": application})

    return templates.TemplateResponse(
        request,
        "dashboard/list.html",
        {"applications": await list_applications(session)},
    )


@router.get("/dashboard/pipeline")
async def dashboard_pipeline(
    request: Request,
    session: AsyncSession = Depends(get_session),
):
    all_apps = await list_applications(session)
    statuses = [s.value for s in ApplicationStatus]
    apps_by_status: dict[str, list] = {s: [] for s in statuses}
    for app in all_apps:
        if app.status in apps_by_status:
            apps_by_status[app.status].append(app)
    return templates.TemplateResponse(
        request,
        "dashboard/pipeline.html",
        {"statuses": statuses, "apps_by_status": apps_by_status},
    )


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
        return await dashboard_starred_bullets(request, application_id, session)

    return templates.TemplateResponse(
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


@router.get("/dashboard/{application_id}")
async def dashboard_detail(
    request: Request,
    application_id: int,
    session: AsyncSession = Depends(get_session),
):
    application = await get_application(session, application_id)
    if not application:
        return templates.TemplateResponse(request, "dashboard/404.html", status_code=404)
    statuses = [s.value for s in ApplicationStatus]
    versions = await list_versions(session, application_id)
    favorited = await get_favorited_texts(session, application_id)
    return templates.TemplateResponse(
        request,
        "dashboard/detail.html",
        {
            "app": application,
            "statuses": statuses,
            "versions": versions,
            "favorited_texts": favorited,
        },
    )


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
    application = await update_application(session, application, data)

    statuses = [s.value for s in ApplicationStatus]
    versions = await list_versions(session, application_id)
    favorited = await get_favorited_texts(session, application_id)
    ctx = {
        "app": application,
        "statuses": statuses,
        "versions": versions,
        "favorited_texts": favorited,
    }
    return templates.TemplateResponse(request, "dashboard/detail.html", ctx)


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
    await store_tailoring_result(session, application, result_dict)
    version = await create_version(session, application.id, result_dict)

    is_htmx = request.headers.get("HX-Request") == "true"
    versions = await list_versions(session, application.id)
    favorited = await get_favorited_texts(session, application_id)
    if is_htmx:
        return templates.TemplateResponse(
            request,
            "dashboard/_tailoring_result.html",
            {
                "app": application,
                "version": version,
                "versions": versions,
                "favorited_texts": favorited,
            },
        )

    statuses = [s.value for s in ApplicationStatus]
    return templates.TemplateResponse(
        request,
        "dashboard/detail.html",
        {
            "app": application,
            "statuses": statuses,
            "versions": versions,
            "favorited_texts": favorited,
        },
    )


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
    return templates.TemplateResponse(
        request,
        "dashboard/_tailoring_result.html",
        {
            "app": ApplicationView(application, starred_result),
            "version": None,
            "versions": versions,
            "favorited_texts": favorited,
            "is_starred_view": True,
            "version_fits": version_fits,
            "bullet_limits": bullet_limits,
        },
    )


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

    await delete_version(session, version)

    latest = await get_latest_version(session, application_id)
    if latest:
        await store_tailoring_result(session, application, latest.tailoring_result)
        versions = await list_versions(session, application_id)
        favorited = await get_favorited_texts(session, application_id)
        return templates.TemplateResponse(
            request,
            "dashboard/_tailoring_result.html",
            {
                "app": application,
                "version": latest,
                "versions": versions,
                "favorited_texts": favorited,
            },
        )

    await store_tailoring_result(session, application, None)
    return templates.TemplateResponse(
        request, "dashboard/_tailor_button.html", {"app": application}
    )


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


@router.get("/dashboard/{application_id}/cv-fit")
async def dashboard_cv_fit(
    request: Request,
    application_id: int,
    session: AsyncSession = Depends(get_session),
):
    """What fitting to one page did: shown next to the download button."""
    application = await get_application(session, application_id)
    if not application or not application.tailoring_result:
        return HTMLResponse("Application not found or not yet tailored", status_code=404)

    result, options = await _cv_inputs(session, application)
    cv = await run_in_threadpool(build_cv, result, application.company, application.role, **options)
    return templates.TemplateResponse(request, "dashboard/_cv_fit.html", {"cv": cv})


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
        return await dashboard_version_detail(request, application_id, version_id, session)
    return await dashboard_starred_bullets(request, application_id, session)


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
    return await dashboard_starred_bullets(request, application_id, session)


@router.delete("/dashboard/{application_id}")
async def dashboard_delete(
    application_id: int,
    session: AsyncSession = Depends(get_session),
):
    application = await get_application(session, application_id)
    if application:
        await delete_application(session, application)
    return RedirectResponse(url="/dashboard", status_code=303)
