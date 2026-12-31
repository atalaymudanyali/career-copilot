"""Measure retrieval and tailoring on made-up CVs and job ads.

    uv run python eval/measure.py run practice
    uv run python eval/measure.py report practice

`run` calls the real POST /tailor function, unchanged, with the local Ollama models and an empty
Postgres that is used for nothing else (set EVAL_DATABASE_URL). It saves every raw answer in
eval/results/, and carries on where it stopped if it is started again.
`report` uses no model. It works out the scores from the saved answers.

To set up a new run, move the saved results/final_*.jsonl away, then:

    docker run -d --name cc-measure-db -e POSTGRES_PASSWORD=postgres \\
      -e POSTGRES_DB=career_copilot_eval -p 127.0.0.1:5544:5432 pgvector/pgvector:pg17
    export DATABASE_URL=postgresql+asyncpg://postgres:postgres@localhost:5544/career_copilot_eval
    uv run alembic upgrade head
"""

import argparse
import asyncio
import json
import os
import platform
import random
import statistics
import subprocess
import sys
import time
from collections import Counter
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATABASE = os.environ.get(
    "EVAL_DATABASE_URL",
    "postgresql+asyncpg://postgres:postgres@localhost:5544/career_copilot_eval",
)
if not DATABASE.endswith("_eval"):
    sys.exit("The run empties the chunks table, so the database name must end in _eval.")
os.environ["DATABASE_URL"] = DATABASE

import httpx  # noqa: E402
from sqlalchemy import text  # noqa: E402

from career_copilot.api.tailor import TailorRequest, tailor_endpoint  # noqa: E402
from career_copilot.config import settings  # noqa: E402
from career_copilot.db import async_session, engine  # noqa: E402
from career_copilot.models.domain import TailoredBullet  # noqa: E402
from career_copilot.services.ingestion import ingest_chunks  # noqa: E402
from career_copilot.services.llm import OllamaClient  # noqa: E402
from career_copilot.services.retrieval import retrieve  # noqa: E402
from career_copilot.services.tailoring import (  # noqa: E402
    get_source_chunks,
    validate_source_ids,
)
from career_copilot.services.wording import guard_bullets, guard_summary  # noqa: E402

BULLETS_PER_RUN = 5  # how many random bullets per job get their wording checked
CUTOFFS = (5, 10, 15)


def use_candidate(name: str):
    settings.data_dir = HERE / "candidates" / name


def load_jobs(name: str) -> list[dict]:
    return json.loads((HERE / f"jobs_{name}.json").read_text(encoding="utf-8"))


def results_path(name: str) -> Path:
    return HERE / "results" / f"{name}_{settings.ollama_model.replace(':', '-')}.jsonl"


def load_rows(path: Path) -> tuple[dict, list[dict]]:
    info, *rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    return info, rows


def output(*command: str) -> str:
    return subprocess.run(command, capture_output=True, text=True).stdout.strip()


# ---------------------------------------------------------------- run


class ChatLog:
    """Writes down what Ollama really answered, without changing the request or the answer."""

    def __init__(self):
        self.calls = []
        real_post = httpx.AsyncClient.post

        async def post(client, url, **kwargs):
            response = await real_post(client, url, **kwargs)
            if str(url).endswith("/api/chat"):
                self.calls.append(response.json())
            return response

        httpx.AsyncClient.post = post


async def run_job(job: dict, session, log: ChatLog) -> dict:
    ranking = await retrieve(job["text"], session, k=1000)
    row = {"id": job["id"], "ranking": [c.source_id for c in ranking]}
    log.calls.clear()
    start = time.monotonic()
    try:
        result = await tailor_endpoint(TailorRequest(job_description=job["text"]), session)
        row["result"] = result.model_dump()
    except Exception as e:  # any failure here is an error page for the user, so it counts
        row["error"] = f"{type(e).__name__}: {e}"[:500]
    row["seconds"] = round(time.monotonic() - start, 2)
    for call in log.calls:
        row["raw"] = call["message"]["content"]
        row["model"] = call["model"]
        row["done_reason"] = call.get("done_reason")
        row["prompt_tokens"] = call.get("prompt_eval_count")
        row["answer_tokens"] = call.get("eval_count")
    return row


async def run(name: str):
    jobs = load_jobs(name)
    path = results_path(name)
    if path.exists():
        _, rows = load_rows(path)
        done = {r["id"] for r in rows}
    else:
        done = set()
        info = {
            "set": name,
            "jobs": len(jobs),
            "started_at": datetime.now().astimezone().isoformat(timespec="seconds"),
            "chat_model": settings.ollama_model,
            "embed_model": settings.ollama_embed_model,
            "ollama": httpx.get(f"{settings.ollama_base_url}/api/version").json()["version"],
            "machine": output("sysctl", "-n", "machdep.cpu.brand_string") or platform.processor(),
            "commit": output("git", "-C", str(HERE), "rev-parse", "--short", "HEAD"),
        }
        path.parent.mkdir(exist_ok=True)
        path.write_text(json.dumps(info) + "\n", encoding="utf-8")

    # Loading the model into memory happens once a day, not once per job, so it is not timed.
    print("Loading the model...")
    await OllamaClient().chat("Answer in JSON.", 'Say {"ok": true}')
    log = ChatLog()
    loaded = None
    async with async_session() as session:
        for number, job in enumerate(jobs, 1):
            if job["id"] in done:
                continue
            use_candidate(job["candidate"])
            if loaded != job["candidate"]:
                await session.execute(text("TRUNCATE chunks"))
                await ingest_chunks(session)
                loaded = job["candidate"]
            row = await run_job(job, session, log)
            with path.open("a", encoding="utf-8") as f:
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
            print(f"{number}/{len(jobs)} {job['id']}: {row['seconds']} s {row.get('error', '')}")
    await engine.dispose()


# ---------------------------------------------------------------- report


def percentile(values: list[float], share: float) -> float:
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, round(share * (len(ordered) - 1)))]


def raw_bullets(row: dict) -> list[dict]:
    try:
        bullets = json.loads(row.get("raw", "")).get("tailored_bullets", [])
        return [b for b in bullets if isinstance(b, dict) and "text" in b and "source_id" in b]
    except (ValueError, AttributeError):
        return []


def report(name: str):
    info, rows = load_rows(results_path(name))
    jobs = {j["id"]: j for j in load_jobs(name)}
    print(f"{len(rows)} of {info['jobs']} jobs, {info['chat_model']}, {info['machine']}\n")

    print("SEARCH (share of relevant pieces found; random = expected from picking blindly)")
    sizes = [len(r["ranking"]) for r in rows]
    for k in CUTOFFS:
        recalls = [
            len(set(r["ranking"][:k]) & set(jobs[r["id"]]["relevant"]))
            / len(jobs[r["id"]]["relevant"])
            for r in rows
        ]
        blind = statistics.mean(min(1, k / n) for n in sizes)
        print(f"  top {k:2}: {statistics.mean(recalls):.0%}   random {blind:.0%}")
    first = sum(r["ranking"][0] in jobs[r["id"]]["relevant"] for r in rows)
    print(f"  first result relevant: {first} of {len(rows)}")

    print("\nTAILORING")
    ok = [r for r in rows if "result" in r]
    print(f"  finished: {len(ok)} of {len(rows)}")
    for error, n in Counter(r["error"][:90] for r in rows if "error" in r).items():
        print(f"    {n} x {error}")
    seconds = [r["seconds"] for r in ok]
    if seconds:
        median, p95 = statistics.median(seconds), percentile(seconds, 0.95)
        print(f"  time: median {median:.1f} s, p95 {p95:.1f} s, slowest {max(seconds):.1f} s")
    prompts = [r["prompt_tokens"] for r in rows if r.get("prompt_tokens")]
    print(f"  prompt tokens: {min(prompts)} to {max(prompts)}")

    written = rejected = covered = pieces = fakes_caught = swaps_caught = planted = 0
    for r in ok:
        use_candidate(jobs[r["id"]]["candidate"])
        ids = {c.source_id for c in get_source_chunks()}
        bullets = [TailoredBullet(**b) for b in raw_bullets(r)]
        valid, invalid = validate_source_ids(bullets, ids)
        written += len(bullets)
        rejected += len(invalid)
        covered += len({b.source_id for b in valid})
        pieces += len(ids)
        order = sorted(ids)
        planted += len(valid)
        fakes = [b.model_copy(update={"source_id": f"{b.source_id}-x"}) for b in valid]
        fakes_caught += len(validate_source_ids(fakes, ids)[1])
        swaps = [
            b.model_copy(update={"source_id": order[(order.index(b.source_id) + 1) % len(order)]})
            for b in valid
        ]
        swaps_caught += len(validate_source_ids(swaps, ids)[1])
    print(f"  bullets written: {written}, rejected for an unknown source: {rejected}")
    print(f"  CV pieces that got a bullet: {covered} of {pieces}")
    print(f"  planted, source does not exist: {fakes_caught} of {planted} caught")
    print(f"  planted, real source of another bullet: {swaps_caught} of {planted} caught")


def report_wording(name: str):
    path = results_path(name)
    review = path.with_name(path.stem + "_review_ai.json")
    if not review.exists():
        return
    data = json.loads(review.read_text(encoding="utf-8"))
    print(f"\nWORDING, checked by {data['checked_by']}")
    for label, is_summary in (("bullets", False), ("summaries", True)):
        items = [v for k, v in data["items"].items() if k.endswith("/fit") == is_summary]
        for stage in ("before", "after"):
            bad = Counter(v[stage] for v in items if v[stage] != "supported")
            print(
                f"  {label}, {stage} guard: {bad.total()} of {len(items)} unsupported {dict(bad)}"
            )

    _, rows = load_rows(path)
    jobs = {j["id"]: j for j in load_jobs(name)}
    total = refused = sentences = 0
    for r in rows:
        if "result" not in r:
            continue
        use_candidate(jobs[r["id"]]["candidate"])
        chunks = get_source_chunks()
        bullets = [TailoredBullet(**b) for b in raw_bullets(r)]
        bullets, _ = validate_source_ids(bullets, {c.source_id for c in chunks})
        total += len(bullets)
        refused += len(guard_bullets(bullets, chunks)[1])
        sentences += len(guard_summary(json.loads(r["raw"]).get("why_i_fit", ""), chunks)[1])
    print(f"  guard refused {refused} of {total} bullets and dropped {sentences} summary sentences")


def sample(name: str) -> list[dict]:
    """The texts whose wording gets checked: picked at random, but the same ones every time.

    `before` is what the model wrote. `after` is the same text once the wording guard ran.
    """
    _, rows = load_rows(results_path(name))
    jobs = {j["id"]: j for j in load_jobs(name)}
    items = []
    for r in rows:
        if "result" not in r:
            continue
        use_candidate(jobs[r["id"]]["candidate"])
        chunks = get_source_chunks()
        sources = {c.source_id: c.content for c in chunks}
        bullets = [TailoredBullet(**b) for b in raw_bullets(r)]
        bullets, _ = validate_source_ids(bullets, set(sources))
        guarded, _ = guard_bullets(bullets, chunks)
        picker = random.Random(r["id"])
        for i in sorted(picker.sample(range(len(bullets)), min(BULLETS_PER_RUN, len(bullets)))):
            items.append(
                {
                    "id": f"{r['id']}/{i}",
                    "source": sources[bullets[i].source_id],
                    "before": bullets[i].text,
                    "after": guarded[i].text,
                }
            )
        summary = json.loads(r["raw"]).get("why_i_fit", "")
        after, _ = guard_summary(summary, chunks)
        items.append({"id": f"{r['id']}/fit", "source": None, "before": summary, "after": after})
    return items


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("command", choices=("run", "report", "sample"))
    parser.add_argument("set", choices=("practice", "final"))
    args = parser.parse_args()
    if args.command == "run":
        asyncio.run(run(args.set))
    elif args.command == "report":
        report(args.set)
        report_wording(args.set)
    else:
        print(json.dumps(sample(args.set), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
