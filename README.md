# Agent Boardroom

[![CI](https://github.com/indudhara59/agent-boardroom/actions/workflows/ci.yml/badge.svg)](https://github.com/indudhara59/agent-boardroom/actions/workflows/ci.yml)

A meeting room in the browser where you are the team lead and six AI agents work for you.
You talk to them, they answer aloud in their own voices, argue with each other, research
on the web, and hand you a written proposal at the end. You can interrupt them at any
time, and you make the decisions.

It runs entirely on free services.

## What it does

- **Conversation by voice or text.** The agents take turns, react to each other and stop
  when you start talking.
- **Structured discussions.** The team works out how to do something, its drawbacks, its
  effects and its future use. You get a recommendation and decide.
- **Work in the background.** Agents research and write while the meeting goes on, and
  report with links to their sources.
- **Documents.** Minutes, reports and proposals as Word, PDF or Markdown files.
- **Memory.** The team remembers decisions and open questions in the next meeting, and you
  can delete every note.

## The team

| Agent | Role | Job |
|---|---|---|
| Maya | Project manager | Runs the discussion and splits up the work |
| Jonas | Researcher | Finds facts, options and sources |
| Amara | Architect | Decides how it should be built |
| Leo | Developer | Judges feasibility, effort and technical risk |
| Ines | QA and security | Challenges ideas and finds weak points |
| Kenji | Product analyst | Looks at impact and future use |

## Architecture

```mermaid
flowchart LR
    subgraph Browser
        UI[Meeting room<br>Next.js]
        STT[Speech recognition]
        TTS[Agent voices<br>Kokoro]
    end
    subgraph Backend[Backend, FastAPI]
        Room[Room<br>one speaker at a time]
        Plan[Who speaks,<br>discusses or works]
        Desk[Tasks and documents<br>in the background]
        Router[Model router<br>with fallback]
    end
    STT --> UI
    UI --> TTS
    UI <-->|WebSocket| Room
    Room --> Plan
    Room --> Desk
    Plan --> Router
    Desk --> Router
    Router --> LLM[Gemini, then Groq]
    Desk --> Search[Tavily web search]
    Room --> DB[(PostgreSQL)]
    Desk --> DB
```

Some decisions behind it:

- **Real turn-taking.** In a spoken meeting the server waits until an answer was heard
  before the next agent speaks. If you interrupt, answers nobody has heard are dropped.
- **Nothing gets lost.** Messages are stored before they are shown. After a lost
  connection the browser sends unconfirmed messages again, and each one is stored once.
  Interrupted discussions, tasks and documents can be continued after a restart.
- **Few model calls.** Names and clear requests are recognised without a model. A question
  takes about 2 to 5 calls, a discussion 9, a task or a document 1.
- **Limits are expected.** If a model reaches its limit, the next one answers, and the
  limited one rests until it is available again.
- **Checked sources.** A reference to a page that was not found is removed. Web pages are
  treated as untrusted text, and results are shown without HTML or links from the model.
- **Speech stays free.** The natural voices are generated in the browser.

## Run it with Docker

```bash
cp .env.example .env
docker compose up --build
```

Open http://localhost:3000. The API documentation is at http://localhost:8000/docs.

Without API keys the app runs in practice mode with placeholder answers. For the real
thing, put these free keys into `.env` and start it again:

| Key | Needed for | Where |
|---|---|---|
| `GEMINI_API_KEY` | Answers | https://aistudio.google.com/apikey |
| `TAVILY_API_KEY` | Web search, optional | https://app.tavily.com |
| `GROQ_API_KEY` | Backup model, optional | https://console.groq.com/keys |

`docker compose exec backend python -m app.llm.check` sends one short request to each
model and shows whether the keys work.

To put it online for free, follow the [deployment guide](docs/DEPLOYMENT.md).

## How to use it

| You want | Say, write or press |
|---|---|
| A quick opinion | Just ask. The one to three best people answer |
| One person | "Leo, how long would that take?" or click the tile |
| All six | "I want to hear everyone" |
| A discussion | "Let's discuss ..." or **Discuss** |
| Work | "Research ...", "Leo, prepare an estimate" or **Give task** |
| A document | "Write a proposal" or the **Documents** tab |
| To cut in | Just start talking |

Voice works best in Chrome and with headphones. Natural voices are English only and are
downloaded once, about 90 MB.

## Limits and privacy

- The agents are AI and make mistakes. Check important facts at the source.
- They only deliver text. They cannot write code, send messages or open private files.
- Your messages go to the model providers. On the Gemini free tier, Google may use them to
  improve its products. Search words go to Tavily, and Chrome may send your speech to
  Google to recognise it. Do not discuss confidential topics or personal data of others.
- Conversations are stored in your own database. Prompts and answers are not logged.
- PDF files support Latin, Greek and Cyrillic letters. For other scripts, use Word.

## Development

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

The backend tests need a database whose name ends in `_test`. Create it once with
`docker compose exec database createdb -U boardroom boardroom_test`.

```bash
cd backend && uv run ruff check . && uv run mypy && uv run pytest
cd frontend && npm run lint && npm run typecheck && npm test
```

`LLM_CHAIN` lists the models in order of preference. Rooms are held in memory, so run the
backend as a single process. The [project plan](docs/PLAN.md) shows how it was built in
eight stages.

## Third-party parts

Agent voices: [Kokoro](https://huggingface.co/hexgrad/Kokoro-82M), Apache 2.0. PDF font:
[Carlito](https://github.com/googlefonts/carlito),
[SIL Open Font License](backend/app/documents/fonts/LICENSE.txt).
