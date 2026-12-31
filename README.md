# Career Copilot

AI-powered career tool that tailors CV bullets to job descriptions — grounded exclusively in real experience.

Paste a job description, get back your existing experience reordered and rephrased to match, with skill gaps identified. It is built to use only your real experience: every bullet must name its source in your CV data, and code puts your original wording back when a bullet contains a number or name its source doesn't. That catches some invented claims, not all of them ([measured below](#measured)), so read the result before you send it.

## Features

- **MCP server** — 15 tools accessible from Claude Desktop, Claude Code, or Cursor for conversational CV tailoring, gap analysis, application tracking, versioning, favorites, and PDF generation
- **RAG-powered tailoring** — embeds your job description, retrieves the most relevant CV chunks via pgvector, and generates tailored bullets with source traceability
- **Tailoring versioning** — every tailor run creates a versioned snapshot; browse and compare past versions without losing history
- **Bullet favorites** — star individual bullets from any version; favorited bullets get priority in PDF generation
- **Application tracker** — CRUD for job applications with status tracking (saved, applied, interviewing, offered, rejected)
- **One page for each job** — the job list with status tabs beside the CV itself, server-rendered with Jinja2 + HTMX. The CV on the page and the PDF share one template, so they always match
- **Edit on the CV** — click a line to change it, take it out or put it back, star it, pick the projects, or go back to your own wording. Your changes are stored apart from the AI's text, so each can be undone
- **Wording check you can see** — when the model claims something your data doesn't mention, the page shows what was refused and why
- **PDF export** — generates a tailored CV as a downloadable PDF; favorited bullets go first, remaining slots filled by relevance
- **CLI mode** — tailor directly from the terminal without a browser

## Quick Start

### Prerequisites

- [Docker](https://docker.com) and Docker Compose
- [Ollama](https://ollama.com) running locally with models pulled

### Setup

```bash
# Clone and install
git clone https://github.com/atalaymudanyali/career-copilot.git
cd career-copilot

# Pull the required Ollama models
ollama pull llama3.1:8b
ollama pull nomic-embed-text

# Start the stack (Postgres + pgvector + FastAPI)
docker compose up --build
```

The app is available at **http://localhost:8000**.

### First Run

1. **Ingest your CV data** — embeds and stores your CV chunks in pgvector:
   ```bash
   curl -X POST http://localhost:8000/ingest
   ```

2. **Open the dashboard** — go to http://localhost:8000/dashboard

3. **Add an application** — click "Add a job", enter the company, role, and job ad

4. **Tailor your CV** — open the job and click "Tailor my CV"; the finished CV appears on the page

5. **Download the PDF** — click "Download PDF"


### CLI Mode (no Docker needed)

```bash
uv sync

# Tailor from a file
career-copilot tailor --jd path/to/job-description.txt

# Pipe from clipboard or another command
cat job-description.txt | career-copilot tailor

# Use a different model
career-copilot tailor --jd jd.txt --model mistral

# Use API mode (requires Docker stack running)
career-copilot tailor --jd jd.txt --api
```

### MCP Server (Claude Desktop / Claude Code / Cursor)

The MCP server exposes all functionality as conversational tools. No Docker required for basic use.

**Setup for Claude Desktop:**

1. Install dependencies: `uv sync`
2. Copy the config into Claude Desktop's settings:

```json
{
  "mcpServers": {
    "career-copilot": {
      "command": "uv",
      "args": ["--directory", "/path/to/career-copilot", "run", "career-copilot-mcp"]
    }
  }
}
```

On Windows, the config file is at `%APPDATA%\Claude\claude_desktop_config.json`.
On macOS, it's at `~/Library/Application Support/Claude/claude_desktop_config.json`.

3. Restart Claude Desktop — tools appear under the Connectors menu.

**Available tools:**

| Tool | Needs | What it does |
|------|-------|-------------|
| `get_cv_summary` | Nothing | Candidate overview |
| `list_skills` | Nothing | Skills by category |
| `list_source_chunks` | Nothing | Raw CV/project chunks |
| `tailor_cv` | Ollama | Tailor bullets for a job description |
| `analyze_skill_gaps` | Ollama | Gap analysis for a job description |
| `generate_cv_pdf` | Ollama + WeasyPrint | Tailor + generate PDF in one call |
| `list_applications` | Docker | List tracked applications |
| `add_application` | Docker | Save a new application |
| `get_application` | Docker | Full application details |
| `update_application_status` | Docker | Change application status |
| `list_tailoring_versions` | Docker | List version history for an application |
| `get_tailoring_version` | Docker | Get a specific version's full result |
| `list_favorite_bullets` | Docker | List starred bullets (all or per-app) |
| `star_bullet` | Docker | Star a bullet (safe to repeat) |
| `unstar_bullet` | Docker | Unstar a bullet (safe to repeat) |

**Example prompts:**
- "Tailor my CV for this role: [paste JD]"
- "What skills am I missing for this job? [paste JD]"
- "Generate a PDF for the Backend Developer role at Google: [paste JD]"
- "Save this job posting" / "Show my applications" / "Update #1 to interviewing"
- "Show my tailoring versions for application #3" / "Star this bullet for app #1"

### Edit Your CV Data

- **`data/cv.json`** — your structured CV (contact, education, skills, experience)
- **`data/cv_projects.json`** — your projects, each with a pool of bullets you wrote. The job ad's topics decide which two projects are printed, and which bullet follows each one's first
- **`data/projects/*.md`** — one markdown file per project with YAML frontmatter

## API Endpoints

| Method | Path | Description |
|--------|------|-------------|
| GET | `/health` | Health check (includes Ollama connectivity) |
| POST | `/ingest` | Embed CV chunks and store in pgvector |
| POST | `/tailor` | Retrieve relevant chunks and generate tailored bullets |
| GET | `/dashboard` | Job list with status tabs; opens the first job |
| GET | `/dashboard/{id}` | The same page with this job open |
| GET | `/dashboard/{id}/cv-page` | The CV as HTML, as the PDF has it |
| POST | `/dashboard/{id}/cv` | Save one change made on the CV |
| GET | `/dashboard/{id}/cv.pdf` | Download tailored CV as PDF |
| POST | `/api/applications` | Create application (JSON API) |
| GET | `/api/applications` | List applications (JSON API) |
| PATCH | `/api/applications/{id}` | Update application (JSON API) |
| DELETE | `/api/applications/{id}` | Delete application (JSON API) |
| GET | `/docs` | Interactive API documentation (Swagger UI) |

## Architecture

```
career-copilot/
├── data/                          # Your real CV/project data
│   ├── cv.json                    # Structured CV
│   ├── cv_projects.json           # Project bullets to choose from
│   └── projects/*.md              # Project descriptions (YAML frontmatter)
├── src/career_copilot/
│   ├── cli.py                     # Typer CLI (local + API mode)
│   ├── mcp_server.py              # MCP server (15 tools for Claude/Cursor)
│   ├── config.py                  # pydantic-settings configuration
│   ├── db.py                      # Async database session management
│   ├── main.py                    # FastAPI application
│   ├── templating.py              # Shared Jinja2 template config
│   ├── api/
│   │   ├── health.py              # GET /health
│   │   ├── ingest.py              # POST /ingest
│   │   ├── tailor.py              # POST /tailor
│   │   ├── applications.py        # JSON API for applications
│   │   └── dashboard.py           # Server-rendered dashboard routes
│   ├── models/
│   │   ├── domain.py              # Pydantic models + enums
│   │   └── db.py                  # SQLAlchemy models (Chunk, Application, TailoringVersion, FavoriteBullet)
│   ├── prompts/templates.py       # LLM prompt templates
│   └── services/
│       ├── llm.py                 # Ollama client (chat + embed)
│       ├── data_loader.py         # CV/project file parser
│       ├── ingestion.py           # Embed + store chunks
│       ├── retrieval.py           # Semantic search via pgvector
│       ├── tailoring.py           # Tailoring orchestration + validation
│       ├── wording.py             # Checks bullets against their source text
│       ├── applications.py        # Application CRUD operations
│       ├── tailoring_versions.py  # Tailoring version CRUD
│       ├── favorites.py           # Bullet favorites service
│       ├── cv_edits.py            # The candidate's own changes to one CV
│       └── pdf.py                 # CV template rendering + PDF generation (favorites-aware)
├── templates/
│   ├── base.html                  # Base layout (Tailwind CDN + HTMX)
│   ├── index.html                 # Landing page
│   ├── cv/document.html           # CV page for the PDF
│   ├── cv/_body.html, _styles.css # The CV itself, shared by the PDF and the job page
│   ├── cv/_line.html, _line_out.html # A line on the job page, and one taken out
│   └── dashboard/
│       ├── desk.html              # Job list, status tabs and the open job
│       ├── _job.html              # One job: status, CV, job ad, gaps, notes
│       ├── _cv_page.html          # The CV on the page + what was left out to fit
│       ├── _script.js             # Editing on the CV
│       ├── _tailoring_result.html # Lines, stars and versions (HTMX)
│       ├── _bullet_star.html      # Star/unstar toggle button
│       ├── _notes_section.html    # Notes with clickable links
│       ├── _form_create.html      # "Add a job" dialog
│       ├── _frame.html, _style.css # Layout and styles of these pages
│       ├── favorites.html         # All favorited bullets page
│       └── 404.html               # Not found page
├── alembic/                       # Database migrations
├── claude-desktop-config.example.json  # Example MCP config for Claude Desktop
├── Dockerfile                     # Multi-stage build with uv + WeasyPrint
├── docker-compose.yml             # App + Postgres + pgvector
└── tests/                         # pytest test suite (201 tests)
```

## Keeping to Real Experience

Four checks:

1. **Prompt**: the model is told to rephrase source chunks only and to list anything missing as a gap
2. **Schema**: every bullet must carry a `source_id`
3. **Source check**: a bullet whose `source_id` doesn't exist is dropped. This can't tell whether the bullet matches that source
4. **Wording guard**: a number or name that isn't in the bullet's own source puts the original wording back; in the summary, the sentence is dropped. Exaggeration in ordinary words ("helped" becoming "led") gets through

## Measured

One run on 24 made-up job ads and 3 made-up CVs on 2026-12-31, with `llama3.1:8b` and
`nomic-embed-text` on an Apple M5 Pro laptop. The wording guard was finished on 5 separate practice
ads first and not changed afterwards.

| Measure | Result | |
|---|---|---|
| Relevant CV pieces found in the top 5 search results | **78%** | 20% if picked at random |
| Runs that finished | 23 / 24 | one answer had its gaps in the wrong format |
| Time per finished run | median 27.7 s, p95 37.6 s | the failed run took 50.8 s |

How many texts claim something their source doesn't support (lower is better):

| | Before the guard | After |
|---|---|---|
| CV summaries | 11 / 23 | **6 / 23** |
| Bullets (5 random ones per run) | 17 / 115 | **13 / 115** |

**What this shows**

- **A valid source is not the same as a true sentence.** All 530 bullets named a real source, so the
  source check rejected none, yet about 1 in 7 of those checked said something that source doesn't.
- **The guard helps most with the summary.** It removed an invented "5+ years", AWS, Elasticsearch and
  WCAG certificates. It can't see "leading teams" or a duty copied from the ad.
- **It is sometimes too strict.** Of the 17 bullets it refused out of 530, 4 were fine; they went back
  to the original wording. Of the 10 summary sentences it dropped, 5 were harmless.

**How far to trust this**

- An AI (Claude) wrote the CVs, the ads, the [relevance key](eval/RELEVANCE_RULES.md) and the
  [wording rules](eval/WORDING_RULES.md), built the guard, and judged the wording. It had seen some of
  the guard's log lines before judging, so the check was not blind. No person has checked it yet.
- A second AI session (also Claude) judged 14 of the texts again and agreed on 12: all 10 bullets, but
  only 2 of the 4 summaries. So the summary counts are the less certain ones.
- The rules are strict: 4 of the bullets counted as unsupported, before and after, are true but take
  a detail from another line of the same job.
- With 23 summaries and 115 bullets the numbers are rough, and a second run would differ somewhat.
- The test CVs have 25 pieces. The app picks the best 15, so for a short CV search changes little.

Every raw answer and judgment is in [`eval/results/`](eval/results/). To see the scores again (the
top of [`eval/measure.py`](eval/measure.py) explains how to set up a new run):

```bash
uv run python eval/measure.py report final   # needs no model and no database
```

## Tech Stack

| Component | Choice | Why |
|-----------|--------|-----|
| API | FastAPI | Async, auto-docs, Pydantic integration |
| Frontend | Jinja2 + HTMX + Tailwind CSS | Server-rendered, no build step, dynamic UI without JS framework |
| CLI | Typer + Rich | Clean CLI with formatted tables and spinners |
| LLM | Ollama (local) | Free, no API costs, no rate limits, full GPU |
| Embeddings | nomic-embed-text | 768-dim vectors, runs on Ollama |
| Vector DB | PostgreSQL + pgvector | Cosine similarity search for RAG |
| ORM | SQLAlchemy 2.0 (async) | Type-safe async database access |
| Migrations | Alembic | Versioned schema changes |
| MCP | mcp[cli] | Model Context Protocol server for AI assistants |
| PDF | WeasyPrint | HTML/CSS to PDF with Cairo + Pango |
| HTTP | httpx | Async HTTP client for Ollama API |
| Config | pydantic-settings | Type-safe, env-driven configuration |
| Container | Docker Compose | One-command deployment |
| Tests | pytest | 201 tests with mocked external services |
| Lint | Ruff | Fast Python linter and formatter |

## Roadmap

- [x] **V0** — CLI tailoring tool with structured output and source validation
- [x] **V1** — RAG with PostgreSQL + pgvector, FastAPI service, Docker Compose
- [x] **V2** — Application tracker, dashboard (Jinja2/HTMX), pipeline view, PDF export
- [x] **V3** — MCP server (10 tools for Claude/Cursor), page-fill fix, skill gap analysis
- [x] **V4** — Dark theme redesign, tailoring versioning, bullet favorites with PDF priority, inline bullet editing, permanent projects, interests, 14 MCP tools
- [x] **V5** — Wording guard, [measured results](#measured), project bullets picked per job ad, one-page PDF fitting
- [x] **V6** (current) — The CV on the job page with editing, light and dark look; status tabs replace the pipeline view

## License

MIT
