import logging
from dataclasses import dataclass, field
from pathlib import Path

from jinja2 import Environment, FileSystemLoader

from career_copilot.models.domain import CV, Experience

logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parents[3]

# Body text sizes, tried in order. Below 9.5pt a printed CV gets hard to read.
TEXT_SIZES_PT = (10, 9.75, 9.5)

PERMANENT_PROJECTS = [
    {
        "title": "Career Copilot",
        "tech": "Python, FastAPI, PostgreSQL, pgvector, Docker, MCP",
        "bullets": [
            "Built an AI career tool using RAG with pgvector semantic search that"
            " tailors CV bullets to job descriptions while enforcing source"
            " traceability on every output through structured validation",
            "Full-stack containerized application: FastAPI, PostgreSQL + pgvector,"
            " async SQLAlchemy, HTMX dashboard with versioning and favorites,"
            " PDF export, and an MCP server with 15 tools for use from"
            " Claude Desktop",
        ],
    },
    {
        "title": "AI Triage Pipeline",
        "tech": "Python, FastAPI, Kafka/Redpanda, PostgreSQL, Docker, Kubernetes",
        "bullets": [
            "Event-driven microservices pipeline: AI agent consumes support ticket"
            " events from Kafka (Redpanda), triages through a multi-step LLM agent"
            " with idempotent writes and dead-letter topic for failed events",
            "Two deployment paths with full observability: Docker Compose and"
            " Kubernetes (kind) with Prometheus metrics, pre-built Grafana"
            " dashboard, React admin UI, and CI via GitHub Actions",
        ],
    },
]


def load_cv() -> CV:
    cv_path = PROJECT_ROOT / "data" / "cv.json"
    return CV.model_validate_json(cv_path.read_text())


@dataclass
class PlacedBullet:
    text: str
    source_id: str
    starred: bool = False


@dataclass
class CVDocument:
    pdf: bytes
    pages: int
    text_pt: float
    bullets: dict[str, list[PlacedBullet]]
    left_out: list[PlacedBullet] = field(default_factory=list)


def _choose_for_experience(
    exp: Experience, tailored: list[dict], starred_texts: set[str], limit: int
) -> list[PlacedBullet]:
    """Best bullets for one job, strongest first: starred, then by relevance."""
    rank = {"high": 0, "medium": 1, "low": 2}

    def strength(b: dict) -> tuple:
        relevance = rank.get(b.get("relevance"), 1)
        # The model doesn't rank what it calls low, so those keep the CV's own order.
        index = b["source_id"].rpartition(":")[2]
        cv_order = int(index) if relevance == 2 and index.isdigit() else 0
        return (b["text"] not in starred_texts, relevance, cv_order)

    ordered = sorted((b for b in tailored if b["source_id"].split(":")[0] == exp.id), key=strength)

    chosen: list[PlacedBullet] = []
    spare: list[PlacedBullet] = []
    texts: set[str] = set()
    sources: set[str] = set()
    for b in ordered:
        starred = b["text"] in starred_texts
        # The template already prints the experience's context line above its bullets.
        if b["source_id"].endswith(":context") and not starred:
            continue
        # Re-tailoring rewords the same fact, so an unstarred twin would repeat it.
        if b["text"] in texts or (not starred and b["source_id"] in sources):
            continue
        texts.add(b["text"])
        sources.add(b["source_id"])
        placed = PlacedBullet(b["text"], b["source_id"], starred)
        is_weak = not starred and b.get("relevance") == "low"
        (spare if is_weak else chosen).append(placed)

    chosen = chosen[:limit]
    # Too few relevant bullets: top up to the minimum, first with the weaker tailored
    # ones, then with the original wording of anything the model skipped.
    spare += [
        PlacedBullet(text, f"{exp.id}:bullet:{i}")
        for i, text in enumerate(exp.bullets)
        if f"{exp.id}:bullet:{i}" not in sources
    ]
    missing = min(exp.min_bullets, limit) - len(chosen)
    return chosen + spare[: max(0, missing)]


def _next_cut(cv: CV, bullets: dict[str, list[PlacedBullet]], stage: str) -> PlacedBullet | None:
    """Remove and return the least valuable bullet this stage may cut, or None.

    Experiences are listed newest first, so older ones give up space first.
    """
    for exp in reversed(cv.experience):
        placed = bullets[exp.id]
        floor = exp.min_bullets if stage == "extra" else 1
        if len(placed) <= floor:
            continue
        if placed[-1].starred and stage != "starred":
            continue
        return placed.pop()
    return None


def _fit_to_one_page(cv: CV, bullets: dict[str, list[PlacedBullet]], render):
    """Render, count pages, and give up the least valuable thing until one page is left.

    `render(bullets, text_pt)` returns a document with a `pages` list.
    """
    left_out: list[PlacedBullet] = []
    older = cv.model_copy(update={"experience": cv.experience[1:]})
    size = 0
    document = render(bullets, TEXT_SIZES_PT[size])
    while len(document.pages) > 1:
        cut = _next_cut(older, bullets, "extra")
        if cut is None and size + 1 < len(TEXT_SIZES_PT):
            size += 1
        elif cut is None:
            cut = (
                _next_cut(cv, bullets, "extra")
                or _next_cut(cv, bullets, "unstarred")
                or _next_cut(cv, bullets, "starred")
            )
            if cut is None:
                logger.warning("CV is still %d pages with nothing left to cut", len(document.pages))
                break
        if cut:
            left_out.append(cut)
        document = render(bullets, TEXT_SIZES_PT[size])
    return document, TEXT_SIZES_PT[size], left_out


def build_cv(
    tailoring_result: dict,
    company: str,
    role: str,
    favorite_texts: set[str] | None = None,
    bullet_limits: dict[str, int] | None = None,
) -> CVDocument:
    from weasyprint import HTML

    cv = load_cv()
    limits = bullet_limits or {}
    bullets = {
        exp.id: _choose_for_experience(
            exp,
            tailoring_result.get("tailored_bullets", []),
            favorite_texts or set(),
            limits.get(exp.id, exp.max_bullets),
        )
        for exp in cv.experience
    }

    env = Environment(loader=FileSystemLoader(str(PROJECT_ROOT / "templates")), autoescape=True)
    template = env.get_template("cv/document.html")

    def render(current: dict[str, list[PlacedBullet]], text_pt: float):
        html = template.render(
            cv=cv,
            bullets_by_source={k: [b.text for b in v] for k, v in current.items()},
            permanent_projects=PERMANENT_PROJECTS,
            why_i_fit=tailoring_result.get("why_i_fit", ""),
            company=company,
            role=role,
            text_pt=text_pt,
        )
        return HTML(string=html).render()

    document, text_pt, left_out = _fit_to_one_page(cv, bullets, render)
    return CVDocument(document.write_pdf(), len(document.pages), text_pt, bullets, left_out)


def generate_cv_pdf(
    tailoring_result: dict,
    company: str,
    role: str,
    favorite_texts: set[str] | None = None,
    bullet_limits: dict[str, int] | None = None,
) -> bytes:
    return build_cv(tailoring_result, company, role, favorite_texts, bullet_limits).pdf
