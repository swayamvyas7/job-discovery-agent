# Job Discovery Agent

Local job discovery + tracking system for non-technical roles (India focus). Discovery
only: it never applies, submits forms, or contacts anyone. Keep it that way.

## Run
- Find jobs with Claude: `/find-jobs Customer Service in Pune, last 3 days`
  (skill: `.claude/skills/find-jobs/SKILL.md`).
- Scraper only: `.venv/bin/python scripts/run_search.py -k "Customer Service" -l "Pune" -H 72`
- Scraper + Claude web discovery: `.venv/bin/python scripts/full_search.py --agent claude -k "..." -l "..."`
  (needs the API running: `uvicorn backend.app.main:app --host 127.0.0.1 --port 8000`).
- Tests: `.venv/bin/python -m pytest -q`

## Pipeline
`search_service.execute_job_search` → sources (`backend/app/sources/`: JobSpy boards, Greenhouse,
Lever, Ashby) → **relevance gate** (`services/relevance.py`: `score_job`) → dedup/persist
(`services/deduplication.py`) → Excel (`services/excel_exporter.py`, preserves user status/notes).

Relevance: title match ladder (phrase 1.0 / all key words 0.9 / same role family 0.75 / partial 0.4),
minus seniority and location penalties. Hard rejects: technical role, profile `excluded_keywords` /
`excluded_companies`, too senior or needs more experience than `experience_range.max_years`, wrong city
or outside India. Threshold: profile `min_relevance_score` (0.6). Role families, abbreviations and
technical patterns: `utils/synonyms.py`. City aliases: `services/relevance.py`.

## Rules
- Every new source or import path must call `score_job` before `process_and_deduplicate_job`.
- Never overwrite `application_status`/`notes` from code paths other than the user or rescore `--apply`
  (which only touches untouched rows).
- Schema changes: add nullable columns and register them in `_ADDED_COLUMNS` in
  `database/session.py` (there is no Alembic).
- `scripts/verify_system.py` writes test rows into the real `data/jobs.db`. Don't run it casually.
