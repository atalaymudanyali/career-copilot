import json
import logging

from career_copilot.models.domain import (
    RefusedText,
    SourceChunk,
    TailoredBullet,
    TailoringResult,
)
from career_copilot.prompts.templates import (
    SYSTEM_PROMPT,
    build_user_prompt,
    build_user_prompt_with_fillers,
)
from career_copilot.services.data_loader import build_source_chunks, load_cv, load_projects
from career_copilot.services.llm import OllamaClient
from career_copilot.services.skills import (
    build_skill_index,
    format_equivalents,
    load_equivalents,
    split_gaps,
)
from career_copilot.services.wording import guard_bullets, guard_summary

logger = logging.getLogger(__name__)


def _gap_context() -> tuple[dict[str, str], str]:
    """Known-skill index for filtering gaps, and the equivalents text for the prompt."""
    equivalents = load_equivalents()
    index = build_skill_index(load_cv(), load_projects(), equivalents)
    return index, format_equivalents(equivalents)


def _final_result(
    result: TailoringResult,
    valid_bullets: list[TailoredBullet],
    index: dict[str, str],
    chunks: list[SourceChunk],
) -> TailoringResult:
    bullets, refused = guard_bullets(valid_bullets, chunks)
    for bullet, reason in refused:
        logger.warning("Kept original wording, '%s' is not in source: %s", reason, bullet.text)
    summary, dropped = guard_summary(result.why_i_fit, chunks)
    for sentence, reason in dropped:
        logger.warning("Dropped summary sentence, '%s' is not in the CV: %s", reason, sentence)

    missing, covered = split_gaps(result.gaps, index)
    for item in covered:
        logger.info("Gap covered by candidate data: %s (%s)", item.gap, item.covered_by)
    return TailoringResult(
        tailored_bullets=bullets,
        why_i_fit=summary,
        gaps=missing,
        covered_gaps=covered,
        refused=[
            *(RefusedText(text=bullet.text, reason=reason) for bullet, reason in refused),
            *(RefusedText(text=text, reason=reason, in_summary=True) for text, reason in dropped),
        ],
    )


def validate_source_ids(
    bullets: list[TailoredBullet],
    valid_ids: set[str],
) -> tuple[list[TailoredBullet], list[TailoredBullet]]:
    valid = []
    invalid = []
    for bullet in bullets:
        if bullet.source_id in valid_ids:
            valid.append(bullet)
        else:
            invalid.append(bullet)
    return valid, invalid


async def tailor(job_description: str, client: OllamaClient | None = None) -> TailoringResult:
    llm = client or OllamaClient()

    cv = load_cv()
    projects = load_projects()
    chunks = build_source_chunks(cv, projects)

    valid_source_ids = {chunk.source_id for chunk in chunks}

    chunks_json = json.dumps(
        [chunk.model_dump() for chunk in chunks],
        indent=2,
    )
    index, equivalents_text = _gap_context()
    user_prompt = build_user_prompt(chunks_json, job_description, equivalents_text)

    raw_response = await llm.chat(
        system_prompt=SYSTEM_PROMPT,
        user_prompt=user_prompt,
        json_mode=True,
    )

    result = TailoringResult.model_validate(raw_response)

    valid_bullets, invalid_bullets = validate_source_ids(result.tailored_bullets, valid_source_ids)
    for bullet in invalid_bullets:
        logger.warning(
            "Dropped bullet with unresolvable source_id '%s': %s",
            bullet.source_id,
            bullet.text,
        )

    return _final_result(result, valid_bullets, index, chunks)


async def tailor_rag(
    job_description: str,
    chunks: list[SourceChunk],
    client: OllamaClient | None = None,
    filler_chunks: list[SourceChunk] | None = None,
) -> TailoringResult:
    llm = client or OllamaClient()

    all_chunks = chunks + (filler_chunks or [])
    valid_source_ids = {chunk.source_id for chunk in all_chunks}

    chunks_json = json.dumps(
        [chunk.model_dump() for chunk in chunks],
        indent=2,
    )

    index, equivalents_text = _gap_context()
    if filler_chunks:
        filler_json = json.dumps(
            [chunk.model_dump() for chunk in filler_chunks],
            indent=2,
        )
        user_prompt = build_user_prompt_with_fillers(
            chunks_json, filler_json, job_description, equivalents_text
        )
    else:
        user_prompt = build_user_prompt(chunks_json, job_description, equivalents_text)

    raw_response = await llm.chat(
        system_prompt=SYSTEM_PROMPT,
        user_prompt=user_prompt,
        json_mode=True,
    )

    result = TailoringResult.model_validate(raw_response)

    valid_bullets, invalid_bullets = validate_source_ids(result.tailored_bullets, valid_source_ids)
    for bullet in invalid_bullets:
        logger.warning(
            "Dropped bullet with unresolvable source_id '%s': %s",
            bullet.source_id,
            bullet.text,
        )

    return _final_result(result, valid_bullets, index, all_chunks)


def get_source_chunks() -> list[SourceChunk]:
    cv = load_cv()
    projects = load_projects()
    return build_source_chunks(cv, projects)
