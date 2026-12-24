# Agent Boardroom

A voice meeting room where you are the team lead and six AI agents work for you.
Give them a topic and they discuss how to do it, its drawbacks, its effects and its
future use. Give them a task and they split it up, research it and report back.

**Status:** in development. Stage 1 of 8 (foundation) is complete; see the
[project plan](docs/PLAN.md) for what comes next.

## The team

| Agent | Job |
|---|---|
| Project manager | Runs the discussion and splits up the work |
| Researcher | Finds facts, options and sources |
| Architect | Decides how it should be built |
| Developer | Judges feasibility, effort and technical risk |
| QA and security | Challenges ideas and finds weak points |
| Product analyst | Looks at impact and future use |

## Technology

- **Frontend:** Next.js, TypeScript, Tailwind CSS
- **Backend:** Python, FastAPI, SQLAlchemy, Alembic
- **Database:** PostgreSQL
- **Models:** Gemini free tier with Groq as backup

## Run it with Docker

```bash
cp .env.example .env
docker compose up --build
```

Open http://localhost:3000. The API documentation is at http://localhost:8000/docs.

Without an API key the app runs in practice mode with placeholder answers. For real
answers, add `GEMINI_API_KEY` to `.env` and restart.

## Run it for development

You need Python 3.13, [uv](https://docs.astral.sh/uv/), Node.js 22 and PostgreSQL.
`docker compose up database` starts only the database.

```bash
# Terminal 1
cd backend
uv sync
uv run alembic upgrade head
uv run uvicorn app.main:create_app --factory --reload

# Terminal 2
cd frontend
npm install
npm run dev
```

To check your API keys, run `uv run python -m app.llm.check` in `backend`. It sends
one short request to each configured model.

## Tests

The backend tests need a database whose name ends in `_test`. Create it once with
`docker compose exec database createdb -U boardroom boardroom_test`.

```bash
cd backend && uv run ruff check . && uv run mypy && uv run pytest
cd frontend && npm run lint && npm run typecheck && npm test
```

## How model calls work

`LLM_CHAIN` lists models in order of preference. If one is rate limited or fails, the
next one answers, and a rate-limited model rests until its limit resets. Each call is
counted at `GET /api/usage/today`. Prompts and answers are not written to the usage
table or the logs.

On the Gemini free tier, Google may use your content to improve its products, so do
not discuss confidential topics.
