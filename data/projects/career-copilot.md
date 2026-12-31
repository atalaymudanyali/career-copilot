---
id: career-copilot
title: Career Copilot
tech: [Python, FastAPI, PostgreSQL, pgvector, Ollama, Docker, MCP, HTMX]
date: 2026-08
---

AI-powered career tool that tailors CV bullets to job descriptions using retrieval-augmented generation, grounded exclusively in real experience. Enforces a "never invent" constraint through structured LLM output with mandatory source attribution and post-generation validation.

Containerized FastAPI service backed by PostgreSQL with pgvector for semantic search and Ollama for local LLM inference. Includes an application tracker with skill gap analysis across job postings.

Exposed as an MCP server with 15 tools for bullet tailoring, application logging, and skill gap analysis — enabling conversational use from Claude or Cursor.
