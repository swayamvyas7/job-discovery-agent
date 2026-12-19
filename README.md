# OpenClaw-Powered Non-Technical Job Discovery Agent

An automated job discovery, deduplication, and tracking system for **non-technical roles**.

The system searches across company career pages (Greenhouse, Lever, Ashby) and job boards (LinkedIn, Indeed, Glassdoor, Naukri, Bayt, Google Jobs via JobSpy), inspects vacancies, filters out irrelevant engineering positions, deduplicates across sources, records history, and produces an auto-updating 5-sheet Excel workbook that **strictly preserves manual user tracking notes and statuses**.

> [!IMPORTANT]
> **Strict Operational Boundary**: This agent is strictly a **job discovery and tracking intelligence system**. It NEVER applies for jobs, submits candidate forms, contacts recruiters, creates accounts, or sends outbound messages.

---

## Architecture Overview

```text
                               ┌───────────────────────────────────────────────┐
                               │           OpenClaw Orchestrator /             │
                               │          Local LLM (Qwen 3.5 / 2.5)           │
                               │        Agent: 'job-discovery'                 │
                               │        Skill: 'job-search' (SKILL.md)         │
                               └───────────────────────┬───────────────────────┘
                                                       │
                                   Web Discovery & ATS │ REST API / JSON
                                                       ▼
┌────────────────────────────────────────────────────────────────────────────────────────────────────────┐
│                                 FastAPI Local Backend (127.0.0.1:8000)                                 │
├─────────────────────────┬────────────────────────────┬────────────────────────────┬────────────────────┤
│   Official ATS Sources  │      Job Board Sources     │    Deduplication Engine    │    Verification    │
│  - Greenhouse API       │  - python-jobspy           │  - URL Canonicalizer       │  - HTTP Liveliness │
│  - Lever Postings API   │  - LinkedIn, Indeed,       │  - Composite Slugs         │  - 404 / 410 Detect│
│  - Ashby Job Board API  │    Naukri, Glassdoor, Bayt │  - Multi-source References │  - Closed Checks   │
└─────────────────────────┴─────────────┬──────────────┴────────────────────────────┴────────────────────┘
                                        │
                                        ▼
┌────────────────────────────────────────────────────────────────────────────────────────────────────────┐
│                                       Storage & Export Layer                                           │
├──────────────────────────────────────────────────────┬─────────────────────────────────────────────────┤
│                 SQLite Database (jobs.db)            │         Professional Excel Workbook             │
│  - 23 required vacancy fields                        │  - Sheet 1: All Jobs                            │
│  - Multi-source references table                     │  - Sheet 2: New Jobs (last 48 hours)            │
│  - Search history audit log                          │  - Sheet 3: Application Tracker                 │
│  - Source health & rate-limit tracker                │  - Sheet 4: Search History                      │
│                                                      │  - Sheet 5: Source Health                       │
│                                                      │  * Preserves manual user statuses and notes!   │
└──────────────────────────────────────────────────────┴─────────────────────────────────────────────────┘
```

---

## 1. Quick Start Guide for macOS (M4 / Apple Silicon)

### Prerequisites
- macOS with Homebrew and zsh
- Python 3.11+
- Node.js & OpenClaw (`openclaw` CLI)
- Ollama (for local model inference)

### Step 1: Virtual Environment & Dependencies
In your terminal, navigate to the project directory:

```bash
cd job-discovery-agent

# Create and activate a virtual environment
python3 -m venv .venv
source .venv/bin/activate

# Install all backend requirements
pip install -r backend/requirements.txt
```

### Step 2: Configure Environment
Copy `.env.example` to `.env` (pre-configured for local operation):

```bash
cp .env.example .env
```

### Step 3: Run Acceptance Verification
Execute the comprehensive 15-point verification suite:

```bash
./.venv/bin/python scripts/verify_system.py
```

Expected output:
```text
================================================================================
🧪  STARTING FINAL ACCEPTANCE VERIFICATION (15 CHECKS)
================================================================================
[PASS] Test 01: Database initializes successfully SQLite created at sqlite:///./data/jobs.db
[PASS] Test 02: A sample job can be imported
[PASS] Test 03: Duplicate jobs are detected
[PASS] Test 04: Different jobs are not incorrectly merged
[PASS] Test 05: Job filters work
[PASS] Test 06: Excel workbook is generated with 5 sheets
[PASS] Test 07: Hyperlinks work in Excel
[PASS] Test 08: Manual application status and notes survive workbook regeneration
[PASS] Test 09: Search history is recorded
[PASS] Test 10: Source errors are recorded without crashing
[PASS] Test 11: OpenClaw skill files installed in correct workspace
[PASS] Test 12: OpenClaw agent registered and configured
[PASS] Test 13: Backend starts & health endpoint works
[PASS] Test 14: Real search discovers & imports from working source (Ashby API)
[PASS] Test 15: Real search discovers & imports from JobSpy board
================================================================================
📊  FINAL ACCEPTANCE RESULTS: 15/15 PASSED, 0 FAILED
================================================================================
```

### Step 4: Run the Backend Server
Start the local FastAPI server bound to `127.0.0.1:8000`:

```bash
uvicorn backend.app.main:app --host 127.0.0.1 --port 8000 --reload
```

Test health in another terminal tab:
```bash
curl http://127.0.0.1:8000/health
```
Output:
```json
{"status":"healthy","timestamp":"...","database":"connected","version":"1.0.0","openclaw_agent":"job-discovery"}
```

---

## 2. OpenClaw Agent Setup & Local Qwen 3.5 / 2.5 Model

The agent can run on a local Qwen model through Ollama:

### Step 1: Start Ollama with Qwen
In a terminal, start Ollama and pull Qwen:

```bash
# Pull Qwen 2.5 7B (or 14B / Qwen 3.5 when available on Ollama)
ollama run qwen2.5:7b
```
Ollama serves an OpenAI-compatible API locally at:
`http://127.0.0.1:11434/v1`

### Step 2: Register OpenClaw Agent & Skill
Run the automated OpenClaw registration script:

```bash
chmod +x scripts/setup_openclaw_agent.sh
./scripts/setup_openclaw_agent.sh
```

This script:
1. Registers the isolated agent `job-discovery` in OpenClaw.
2. Sets workspace to `./openclaw/workspace`.
3. Installs the `job-search` skill (`SKILL.md`) into `./openclaw/workspace/skills/job-search/`.
4. Validates model routes to `ollama/qwen2.5:7b`.

### Step 3: Trigger an OpenClaw Agent Turn
Run a turn through OpenClaw:

```bash
openclaw agent --agent job-discovery -m "Read active search profile from config/search_profiles.json and discover new HR and Operations vacancies."
```

---

## 3. Running Immediate Job Discovery

You can trigger a real search either via CLI or REST API:

### Option A: CLI Runner
```bash
# Single keyword & location
./.venv/bin/python scripts/run_search.py --keyword "HR Executive" --location "Mumbai" --limit 20

# Multiple keywords & multiple locations at once (comma-separated)
./.venv/bin/python scripts/run_search.py --keyword "Customer Service, HR Executive, Operations Associate" --location "Pune, Mumbai, Remote" --hours-old 72

# Full power search (Layer 1 Scraper + Layer 2 OpenClaw Agent with Qwen LLM)
./.venv/bin/python scripts/full_search.py --keyword "Customer Service, Operations" --location "Pune, Bengaluru" --hours-old 48
```

### Option B: REST API
```bash
curl -X POST http://127.0.0.1:8000/api/search/start \
  -H "Content-Type: application/json" \
  -d '{"profile_id": "india_non_technical_mid_entry", "results_wanted": 25}'
```

---

## 3a. Relevance Filtering (why results are on-target)

Every job from every source (boards, ATS APIs, OpenClaw/Claude imports) is scored by
`backend/app/services/relevance.py` before it is saved. Anything off-target is dropped and
counted as "Filtered (irrelevant)" in the run summary.

| Check | Effect |
|---|---|
| Title vs searched role | phrase in title 1.0 · all key words 0.9 · same role family (e.g. Customer Service ↔ Customer Support, Voice/Chat Process) 0.75 · partial 0.4 · description only 0.3 |
| `min_relevance_score` (profile, default 0.6) or `--min-score` | jobs below it are dropped |
| Technical roles | engineer/developer/architect/SAP/scrum master etc. rejected |
| `excluded_keywords`, `excluded_companies` (profile) | rejected |
| Seniority vs `experience_range.max_years` | director/head/VP rejected when max ≤ 5; senior/lead/manager −0.2 (rejected when max ≤ 2), unless you searched for that word |
| Required experience (Naukri field, or "N+ years experience" in description) | rejected if above `max_years` |
| Location | wrong city / outside India rejected; state-only ("MH, India") −0.1; city unknown −0.15; remote −0.1 unless "Remote" was requested |
| `--work-mode remote` | only remote jobs kept |

The score and reason are stored per job (`relevance_score`, `match_reason`), shown as the last
two columns in Excel, and the **Application Tracker** sheet is sorted best-match first.
The API supports `GET /api/jobs?sort=relevance&min_relevance=0.8`.

Tune vocabulary in `backend/app/utils/synonyms.py` (`ROLE_FAMILIES`, `ABBREVIATIONS`) and city
aliases in `relevance.py` (`CITY_ALIASES`).

### Running with every filter
```bash
./.venv/bin/python scripts/run_search.py \
  --keyword "Customer Service, Customer Support Executive" \
  --location "Pune, Mumbai, Remote" \
  --hours-old 72 \
  --limit 25 \
  --sources linkedin,indeed,naukri \
  --work-mode any \
  --min-score 0.75 \
  --profile india_non_technical_mid_entry \
  --top 25
```

| Flag | Meaning |
|---|---|
| `--keyword` / `-k` | roles, comma-separated (synonyms are added automatically) |
| `--location` / `-l` | cities and/or `Remote`; other cities are rejected |
| `--hours-old` / `-H` | posted within N hours (24, 72, 168, 336, 720) |
| `--limit` / `-n` | results requested from each board per role × city (10–50) |
| `--sources` / `-s` | linkedin, indeed, naukri, glassdoor, google, bayt, greenhouse, lever, ashby |
| `--work-mode` / `-w` | `remote` = remote only; `onsite`/`hybrid`/`any` don't filter |
| `--min-score` | relevance threshold 0–1 (0.5 looser, 0.9 near-exact titles) |
| `--profile` / `-p` | profile with excluded keywords/companies, experience range, country |
| `--top` | how many best new matches to print |

Experience range, excluded keywords/companies, country and the default threshold live in the
profile in `config/search_profiles.json`.

### Cleaning up results saved before this filter existed
```bash
./.venv/bin/python scripts/rescore_jobs.py -k "Customer Service, HR Executive" -l "Pune, Mumbai"          # preview
./.venv/bin/python scripts/rescore_jobs.py -k "Customer Service, HR Executive" -l "Pune, Mumbai" --apply  # save
```
`--apply` stores scores and marks rejected jobs `Not relevant` **only** if they are still
`Not reviewed` with no notes. It never deletes anything.

---

## 3b. Running with Claude

**Interactive (Claude Code):** from the project folder run `claude`, then:
```
/find-jobs Customer Service and HR Executive in Pune or Mumbai, posted in the last 3 days
```
The `find-jobs` skill (`.claude/skills/find-jobs/SKILL.md`) runs the scraper, searches company
career pages with web search, opens each page to verify it, imports matches through
`scripts/import_jobs.py` (same relevance gate), and reports the best matches with links.

**Scripted (headless Claude as Layer 2):** with the API running (`uvicorn ...`, Step 4):
```bash
./.venv/bin/python scripts/full_search.py --agent claude \
  --keyword "Customer Service" --location "Pune" --hours-old 72 [--claude-model sonnet]
```
This runs `claude -p` restricted to WebSearch, WebFetch, Read, writing only inside
`data/agent_inbox/`, and running only `scripts/import_jobs.py`. `--agent openclaw` (default)
keeps the local Qwen path.

**Any agent can import directly** (no server needed):
```bash
./.venv/bin/python scripts/import_jobs.py -k "Customer Service" -l "Pune" --file found.json
```

---

## 4. Excel Workbook (`exports/job_tracker.xlsx`)

The system automatically generates a formatted Excel file with 5 sheets:

1. **All Jobs**: Complete database with all 23 attributes (title, company, salary, currency, publication date, URLs, and active status).
2. **New Jobs**: Positions discovered within the last 48 hours.
3. **Application Tracker**: Designed specifically for your manual tracking workflow with statuses:
   - `Not reviewed`
   - `Shortlisted`
   - `Interested`
   - `Applied`
   - `Interview`
   - `Rejected`
   - `Offer`
   - `Not relevant`
4. **Search History**: Audit log of query terms, sources queried, total discovered, and elapsed runtimes.
5. **Source Health**: Live status of each platform (Greenhouse, Lever, Ashby, LinkedIn, Indeed, etc.), block rates, and error logs.

### Status & Notes Preservation Guarantee
When new jobs are discovered or when you re-export the Excel file, the system:
1. Opens the existing `job_tracker.xlsx`.
2. Extracts your custom changes to **Application Status** and **Notes**.
3. Updates SQLite.
4. Rewrites the workbook with all your manual entries intact.

---

## 5. Daily Scheduling Setup

A restart-safe scheduled runner script is provided at `scripts/scheduled_search.sh`.

### Option A: macOS Cron (Recommended for simplicity)
Edit your user crontab:
```bash
crontab -e
```
Add a daily job to run every morning at 8:30 AM:
```cron
30 8 * * * /path/to/job-discovery-agent/scripts/scheduled_search.sh >> /path/to/job-discovery-agent/logs/cron.log 2>&1
```

### Option B: OpenClaw Automations / Cron
OpenClaw provides a built-in automation scheduler backed by its gateway:
```bash
openclaw cron add \
  --name "daily-nontech-jobs" \
  --cron "30 8 * * *" \
  --agent job-discovery \
  --message "Execute daily non-technical vacancy discovery and update Excel tracker."
```

> [!NOTE]
> Scheduled runs depend on your Mac being awake and the OpenClaw Gateway being running (default port `18789`). The lockfile at `/tmp/job_discovery_search.lock` prevents overlapping runs.

---

## 6. Configurable Search Profiles

Edit `config/search_profiles.json` to change search criteria without modifying code:
- **Keywords**: Specific job titles (e.g. "HR Executive", "Operations Associate").
- **Excluded Keywords**: Filtering out unwanted developer/engineering terms ("Software Engineer", "Full Stack", "DevOps", "Python Developer").
- **Locations**: "Mumbai", "Bengaluru", "Delhi NCR", "Pune", "Remote".
- **Salary Preferences**: Min and max annual amounts in INR.
- **Experience Range**: E.g. 0 to 5 years.

Edit `config/companies.json` to add new company career boards:
- Greenhouse board tokens
- Lever company slugs
- Ashby board names

---

## 7. Security and Operational Rules

- **Local Loopback**: Backend is bound strictly to `127.0.0.1`.
- **Untrusted Input**: All web content and scraped listings are treated as untrusted strings. Embedded scripts or instructions are never executed.
- **No Direct Contact**: The system does not possess credentials to email recruiters, submit forms, or post messages.
