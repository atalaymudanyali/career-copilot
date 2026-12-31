"""Check tailored text against its source: the model suggests, this code decides.

A valid source_id only proves that the source exists. This looks for numbers and names in
the text that the source doesn't contain, which is how most invented claims show up. It
cannot see an exaggeration that uses ordinary words ("helped" becoming "led").
"""

import re

from career_copilot.models.domain import SourceChunk, TailoredBullet

_NUMBER = re.compile(r"\d+(?:[.,:]\d+)*")
_WORD = re.compile(r"[^\W_][\w.+#/&'’-]*")
_SENTENCE_END = re.compile(r"(?<=[.!?])\s+")
# Endings such as ", showcasing leadership skills" praise the candidate or add a vague result.
_ADD_ON = re.compile(
    r",\s+(?:thereby\s+|thus\s+)?(showcasing|demonstrating|showing|highlighting|illustrating"
    r"|leveraging|utilizing|increasing|reducing|improving|enhancing)\b[^.;]*(?=[.;]|$)"
)
_LABEL = re.compile(r"^\[[^\]]*\]\s*")


def _numbers(text: str) -> set[str]:
    return {number.replace(",", "") for number in _NUMBER.findall(text)}


def _contains(word: str, source: str) -> bool:
    stem = re.sub(r"['’]s$", "", word.lower())
    options = {stem, stem.removesuffix("s"), stem.removesuffix("es")}
    return any(
        re.search(rf"(?<!\w){re.escape(option)}(?:e?s)?(?!\w)", source, re.IGNORECASE)
        for option in options
        if option
    )


def _names(sentence: str) -> list[str]:
    """Words written like a name: capitalised, or with a capital inside, such as iOS.

    The first word of a sentence always has a capital, so it only counts with a second one.
    """
    names = []
    for i, match in enumerate(_WORD.finditer(sentence)):
        for part in re.split(r"[/-]", match.group().rstrip(".'’-/&")):
            is_name = any(c.isupper() for c in (part[1:] if i == 0 else part))
            if is_name and part != "I" and not part.startswith(("I'", "I’")):
                names.append(part)
    return names


def unsupported(text: str, source: str) -> str | None:
    """The first number or name in the text that the source doesn't have, or None."""
    known = _numbers(source)
    for number in _NUMBER.findall(text):
        if number.replace(",", "") not in known:
            return number
    for sentence in _SENTENCE_END.split(text):
        for name in _names(sentence):
            if not _contains(name, source):
                return name
    return None


def original_wording(chunk: SourceChunk) -> str:
    """The candidate's own text, without the "[Role at Company]" label added for the model."""
    return _LABEL.sub("", chunk.content)


def _without_source_ids(text: str, source_ids: list[str]) -> str:
    """Remove source ids the model copied into the sentence itself."""
    ids = "|".join(re.escape(i) for i in sorted(source_ids, key=len, reverse=True))
    leaked = rf"[\s,;]*[(\[]?(?:\[?source_id\]?\s*[:=]\s*)?(?<![\w-])(?:{ids})(?![\w-])[)\]]?"
    return re.sub(leaked, "", text).strip()


def _without_add_ons(text: str, source: str) -> str:
    """Cut praise from the end, but keep an ending that carries a fact from the source."""

    def cut(match: re.Match) -> str:
        ending = match.group()
        has_fact = (
            match[1].removesuffix("ing") in source.lower()
            or _numbers(ending) & _numbers(source)
            or any(_contains(name, source) for name in _names(ending))
        )
        return ending if has_fact else ""

    return _ADD_ON.sub(cut, text)


def guard_bullets(
    bullets: list[TailoredBullet], chunks: list[SourceChunk]
) -> tuple[list[TailoredBullet], list[tuple[TailoredBullet, str]]]:
    """Put back the original wording of any bullet its own source doesn't support.

    Returns the bullets to use and the refused ones, each with the word that gave it away.
    """
    by_id = {chunk.source_id: chunk for chunk in chunks}
    kept, refused = [], []
    for bullet in bullets:
        chunk = by_id[bullet.source_id]
        text = _without_source_ids(bullet.text, list(by_id))
        text = _without_add_ons(text, chunk.content)
        reason = unsupported(text, chunk.content)
        if reason:
            refused.append((bullet, reason))
            text = original_wording(chunk)
        kept.append(bullet.model_copy(update={"text": text}))
    return kept, refused


def guard_summary(summary: str, chunks: list[SourceChunk]) -> tuple[str, list[tuple[str, str]]]:
    """Drop the sentences that nothing in the CV supports. The PDF has its own fallback."""
    source = "\n".join(chunk.content for chunk in chunks)
    kept, refused = [], []
    for sentence in _SENTENCE_END.split(
        _without_source_ids(summary, [c.source_id for c in chunks])
    ):
        reason = unsupported(sentence, source)
        if reason:
            refused.append((sentence, reason))
        else:
            kept.append(sentence)
    return " ".join(kept), refused
