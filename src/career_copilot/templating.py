import re
from pathlib import Path

from fastapi.templating import Jinja2Templates
from markupsafe import Markup, escape

from career_copilot.services.data_loader import load_cv

templates = Jinja2Templates(directory=Path(__file__).resolve().parent.parent.parent / "templates")


def _linkify(text):
    escaped = str(escape(text))
    url_re = re.compile(r"(https?://[^\s<>]+)")
    result = url_re.sub(
        r'<a href="\1" target="_blank" rel="noopener">\1</a>',
        escaped,
    )
    return Markup(result)


def _default_bullet_limits() -> dict[str, int]:
    return {exp.id: exp.max_bullets for exp in load_cv().experience}


def _experience_names() -> dict[str, str]:
    return {exp.id: exp.company for exp in load_cv().experience}


templates.env.filters["linkify"] = _linkify
templates.env.globals["default_bullet_limits"] = _default_bullet_limits
templates.env.globals["experience_names"] = _experience_names
