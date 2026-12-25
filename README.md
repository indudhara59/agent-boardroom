# Agent Boardroom

A voice meeting room where you are the team lead and six AI agents work for you.
Give them a topic and they discuss how to do it, its drawbacks, its effects and its
future use. Give them a task and they split it up, research it and report back.

**Status:** in development. Stages 1 to 7 of 8 are complete: you can open a meeting
room, talk to all six agents by voice or text, let them discuss a topic,
give them work and download documents about it. See the [project plan](docs/PLAN.md) for what
comes next.

## The team

| Agent | Role | Job |
|---|---|---|
| Maya | Project manager | Runs the discussion and splits up the work |
| Jonas | Researcher | Finds facts, options and sources |
| Amara | Architect | Decides how it should be built |
| Leo | Developer | Judges feasibility, effort and technical risk |
| Ines | QA and security | Challenges ideas and finds weak points |
| Kenji | Product analyst | Looks at impact and future use |

## Technology

- **Frontend:** Next.js, TypeScript, Tailwind CSS
- **Backend:** Python, FastAPI, SQLAlchemy, Alembic
- **Database:** PostgreSQL
- **Models:** Gemini free tier with Groq as backup
- **Web search:** Tavily free tier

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

## How a meeting works

The browser keeps one WebSocket open per meeting. Messages are stored before they are
shown, so a lost connection or a server restart does not lose the conversation. After
a reconnect, the browser sends unconfirmed messages again and the server stores each
one only once. Rooms are held in memory, so run the backend as a single process.

## Who speaks when

- Call an agent by name, or click its tile, and that agent answers.
- Say "everyone" or "the whole team" to hear all six. The project manager speaks last.
- Otherwise a small model call picks the one to three agents who fit the question.
- An agent who is asked a question by a colleague answers next. Each agent speaks at most
  once per round, and a normal round has at most four turns.
- You always have priority: if you write while the agents talk, the round stops after
  the current speaker and the team reacts to you.

## Voice

Press **Turn on voice** in the meeting room and start talking. Each agent answers in its
own voice, and the next one waits until the last one has finished. To cut in, just talk:
the agent stops, and the others drop what they were about to say.

- **Listening** uses the browser's speech recognition. It works best in Chrome, which may
  send the audio to its maker's servers to recognise it. In browsers without it, you can
  type and still hear the team.
- **Natural voices** come from [Kokoro](https://huggingface.co/hexgrad/Kokoro-82M), a
  speech model that runs in your browser. It is downloaded once and speaks English only.
  Until it is ready, on slow computers and in other languages, the voices of your device
  are used.
- **Headphones** work best. With speakers, the app filters out the agents' own voices, but
  not perfectly.
- The microphone only works on `localhost` or over HTTPS.

## Giving work

Say or write "Research ...", "Find out ..." or "Leo, prepare an estimate", or press
**Give task**. Maya splits the work into at most four tasks and says who does what. The
agents work in the background while the meeting goes on, report when they are finished,
and use the results in the conversation. The **Tasks** tab shows the progress, the written
results and their sources.

- Web search needs a free [Tavily](https://app.tavily.com) key in `TAVILY_API_KEY`. The
  search words are sent to Tavily. Without a key the agents still work, but the result
  says that there are no web sources.
- Sources are checked by number: a reference to a page that was not found is removed.
  Agents can still misread a page, so check important facts at the source.
- Agents cannot write code, send messages or open private files.
- Work takes one model call for the plan and one per task, plus up to two searches per
  task. If a limit is reached, press **Try again** later.

## Documents

Say or write "write a proposal", or open the **Documents** tab and choose meeting minutes,
a report or a proposal. Maya writes it from the conversation, the discussions, your
decisions and the results of the tasks, including their sources. You can read it in the
meeting room and download it as Word, PDF or Markdown, also after the meeting has ended.

- Date, time and participants come from the records and not from the model.
- Every file says that AI agents wrote it.
- PDF files support Latin, Greek and Cyrillic letters. For other scripts, use Word.
- The PDF font is [Carlito](https://github.com/googlefonts/carlito), under the
  [SIL Open Font License](backend/app/documents/fonts/LICENSE.txt).

## How a discussion works

Write "discuss ..." or press **Discuss**. The team goes through four questions: how to do
it, drawbacks, effects and future use. Two agents speak on each, and the second one
challenges the first. Maya closes with a summary and a recommendation, and you decide.

- You can comment at any time. The team answers you and then goes on.
- Write "stop" or press **Stop** to end it early.
- If the model reaches its limit, the discussion pauses and continues where it was when
  you press **Continue**. This also works after a server restart.

A discussion takes nine model calls, plus the ones for your comments.

## What the team remembers

When a meeting ends, one model call writes up to six short notes about decisions, facts,
wishes and open questions. Some are for the whole team and some for one agent. They are
part of later meetings, and you can delete each one on the start page. If the model is
not available at that moment, the notes are written when the next meeting starts or ends.

## How model calls work

`LLM_CHAIN` lists models in order of preference. If one is rate limited or fails, the
next one answers, and a rate-limited model rests until its limit resets. Each call is
counted at `GET /api/usage/today`. Prompts and answers are not written to the usage
table or the logs.

On the Gemini free tier, Google may use your content to improve its products, so do
not discuss confidential topics.
