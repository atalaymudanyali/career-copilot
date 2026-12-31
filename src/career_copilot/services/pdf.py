import logging
from dataclasses import dataclass, field
from pathlib import Path

from jinja2 import Environment, FileSystemLoader
from pydantic import TypeAdapter

from career_copilot.models.domain import CV, CVProject, Experience, ProjectBullet
from career_copilot.services.cv_edits import line_id
from career_copilot.services.skills import mentions

logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parents[3]

# Body text sizes, tried in order. Below 9.5pt a printed CV gets hard to read.
TEXT_SIZES_PT = (10, 9.75, 9.5)

# A third project costs about three lines of work experience.
PROJECTS_SHOWN = 2
PROJECT_BULLETS_SHOWN = 2


def load_cv_projects() -> list[CVProject]:
    path = PROJECT_ROOT / "data" / "cv_projects.json"
    return TypeAdapter(list[CVProject]).validate_json(path.read_text(encoding="utf-8"))


def choose_projects(projects: list[CVProject], job_text: str) -> list[CVProject]:
    """The projects whose topics the ad mentions most, printed in file order.

    On a tie the earlier one wins, so the strongest project belongs first in the file.
    """

    def score(project: CVProject) -> int:
        topics = {t.lower(): t for t in project.topics}
        topics |= {t.lower(): t for bullet in project.bullets for t in bullet.topics}
        return sum(mentions(job_text, topic) for topic in topics.values())

    best = sorted(projects, key=score, reverse=True)[:PROJECTS_SHOWN]
    return [project for project in projects if project in best]


def choose_project_bullets(project: CVProject, job_text: str) -> list[str]:
    """The project's first bullet, which says what it is, then the ones this ad asks for most.

    A bullet scores one point per topic the ad mentions. On a tie the earlier one wins,
    so the order in the file is the default.
    """

    def score(bullet: ProjectBullet) -> int:
        return sum(mentions(job_text, topic) for topic in bullet.topics)

    first, rest = project.bullets[:1], project.bullets[1:]
    best = sorted(rest, key=score, reverse=True)[: PROJECT_BULLETS_SHOWN - 1]
    return [bullet.text for bullet in first + best]


def load_cv() -> CV:
    cv_path = PROJECT_ROOT / "data" / "cv.json"
    return CV.model_validate_json(cv_path.read_text())


@dataclass
class PlacedBullet:
    text: str
    source_id: str
    starred: bool = False
    id: str = ""
    own: str = ""  # the candidate's own wording, when the line has one
    kept: bool = False

    def __post_init__(self):
        self.id = self.id or line_id(self.source_id, self.text)


@dataclass
class CVDocument:
    pdf: bytes
    pages: int
    text_pt: float
    bullets: dict[str, list[PlacedBullet]]
    left_out: list[PlacedBullet] = field(default_factory=list)
    context: dict = field(default_factory=dict)  # what cv/_body.html was rendered with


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


def _own_wording(exp: Experience, source_id: str) -> str:
    part, _, index = source_id.partition(":")[2].partition(":")
    if part == "bullet" and index.isdigit() and int(index) < len(exp.bullets):
        return exp.bullets[int(index)]
    return exp.context if part == "context" else ""


def _apply_edits(lines: list[PlacedBullet], edits: dict) -> tuple[list, list]:
    """The lines with the candidate's changes, and the ones they took off the CV."""
    on, off = [], []
    for line in lines:
        line.text = edits.get("lines", {}).get(line.id, line.text)
        line.kept = line.id in edits.get("kept", [])
        (off if line.id in edits.get("out", []) else on).append(line)
    return on, off


def _next_cut(cv: CV, bullets: dict[str, list[PlacedBullet]], stage: str) -> PlacedBullet | None:
    """Remove and return the least valuable bullet this stage may cut, or None.

    Experiences are listed newest first, so older ones give up space first.
    """
    for exp in reversed(cv.experience):
        placed = bullets[exp.id]
        floor = exp.min_bullets if stage == "extra" else 1
        if len(placed) <= floor:
            continue
        for i in reversed(range(len(placed))):
            if stage == "starred" or not (placed[i].starred or placed[i].kept):
                return placed.pop(i)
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
    job_text: str = "",
    edits: dict | None = None,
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

    edits = edits or {}
    taken_out: dict[str, list[PlacedBullet]] = {}
    for exp in cv.experience:
        for line in bullets[exp.id]:
            line.own = _own_wording(exp, line.source_id)
        bullets[exp.id], taken_out[exp.id] = _apply_edits(bullets[exp.id], edits)

    every_project = load_cv_projects()
    picked = [p for title in edits.get("projects", []) for p in every_project if p.title == title]
    projects = []
    for p in picked or choose_projects(every_project, job_text):
        source = f"project:{p.title}"
        lines = [PlacedBullet(t, source, own=t) for t in choose_project_bullets(p, job_text)]
        lines, taken_out[source] = _apply_edits(lines, edits)
        projects.append({"title": p.title, "tech": p.tech, "source": source, "bullets": lines})

    env = Environment(loader=FileSystemLoader(str(PROJECT_ROOT / "templates")), autoescape=True)
    template = env.get_template("cv/document.html")

    def context(current: dict[str, list[PlacedBullet]]) -> dict:
        return {
            "cv": cv,
            "bullets_by_source": current,
            "projects": projects,
            "why_i_fit": edits.get("summary") or tailoring_result.get("why_i_fit", ""),
        }

    def render(current: dict[str, list[PlacedBullet]], text_pt: float):
        return HTML(string=template.render(**context(current), text_pt=text_pt)).render()

    document, text_pt, left_out = _fit_to_one_page(cv, bullets, render)
    for line in left_out:
        taken_out[line.source_id.split(":")[0]].append(line)
    page = {
        **context(bullets),
        "taken_out": taken_out,
        "project_titles": [p.title for p in every_project],
    }
    return CVDocument(document.write_pdf(), len(document.pages), text_pt, bullets, left_out, page)


def generate_cv_pdf(
    tailoring_result: dict,
    company: str,
    role: str,
    favorite_texts: set[str] | None = None,
    bullet_limits: dict[str, int] | None = None,
    job_text: str = "",
    edits: dict | None = None,
) -> bytes:
    return build_cv(
        tailoring_result, company, role, favorite_texts, bullet_limits, job_text, edits
    ).pdf
