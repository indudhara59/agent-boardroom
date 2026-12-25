# Project plan

## Goal

A meeting room in the browser. The user is the team lead and joins by voice. Six AI
agents with their own roles, voices and memory discuss topics, carry out research and
writing tasks, and report back in the meeting.

Writing code in repositories is out of scope, because it needs far more model calls
than the free tiers allow.

## Decisions

- **Own meeting room instead of Google Meet.** Google is winding down the Meet Media
  API, and that API could only receive audio, so agents could not speak through it.
- **WebSocket instead of a video-call server.** There is one human per meeting, so
  only text, events and generated speech have to travel.
- **Free services only.** Gemini free tier with Groq as backup, Vercel for the
  website, Render for the backend and Neon for the database.
- **Speech in the browser.** Speech recognition from the browser and Kokoro for the
  agent voices, so there is no cost per minute.
- **Access code for live meetings.** It protects the free model quota. Visitors
  without a code see a recorded session.
- **Tavily for web search.** Its free quota needs no credit card, and its results work
  with every model.

## Stages

Each stage has its own branch and is merged into `main` after review.

| Stage | Branch | Result |
|---|---|---|
| 1 | `stage/01-foundation` | Project skeleton, database, model connection, automated tests |
| 2 | `stage/02-meeting-room` | Meeting room with agent tiles and text chat |
| 3 | `stage/03-agent-team` | Six roles, personalities, turn-taking, memory |
| 4 | `stage/04-discussion` | Structured debate with summary and decision |
| 5 | `stage/05-voice` | Speaking, listening and interrupting |
| 6 | `stage/06-tasks-research` | Task board and web research with sources |
| 7 | `stage/07-documents` | Reports, proposals and meeting minutes to download |
| 8 | `stage/08-deploy-docs` | Live website, documentation, demo video |
