"""The candidate's own changes to one CV.

They are kept apart from the tailored text and applied when the CV is built, so each one
can be undone and the AI's text is never lost. Stored with the tailoring result as:

    lines     line id -> the candidate's text
    out       line ids taken off the CV
    kept      line ids put back: when space runs out, other lines go first
    summary   the candidate's summary
    projects  titles of the projects to print
"""

import hashlib
from copy import deepcopy


def line_id(source_id: str, text: str) -> str:
    """The same for a line until its underlying text changes, for example by tailoring again."""
    return f"{source_id}#{hashlib.sha256(text.encode()).hexdigest()[:10]}"


def change(edits: dict | None, action: str, line: str = "", text: str = "") -> dict:
    """The edits after one more change. An empty text goes back to the tailored one."""
    edits = deepcopy(edits or {})
    text = " ".join(text.split())
    if action == "reset":
        return {}
    if action == "text":
        lines = edits.setdefault("lines", {})
        lines.pop(line, None)
        if text:
            lines[line] = text
    elif action == "summary":
        edits["summary"] = text
    elif action in ("remove", "restore"):
        for name, wanted in (("out", action == "remove"), ("kept", action == "restore")):
            ids = [i for i in edits.get(name, []) if i != line]
            edits[name] = [*ids, line] if wanted else ids
    else:
        raise ValueError(f"Unknown change: {action}")
    return {name: value for name, value in edits.items() if value}
