# Put it online for free

Three services, about 20 minutes. Create the accounts yourself, and enter keys only on
the websites of these services. Never put them into the repository.

| Part | Service | Free plan, checked in December 2026 |
|---|---|---|
| Database | [Neon](https://neon.com) | 1 GB, sleeps after 5 minutes without use |
| Backend | [Render](https://render.com) | 750 hours a month, sleeps after 15 minutes without use and then needs about a minute to start |
| Website | [Vercel](https://vercel.com) | Always on, for personal projects |

Before you start, choose an **access code** with at least 12 characters. Everyone who
knows it can use up your free model limits, so share it only with people you trust.

## 1. Database

1. Create a project on Neon. Choose the region Frankfurt.
2. Open **Connect** and copy the connection string. It starts with `postgresql://`.

The string contains a password, so treat it like one.

## 2. Backend

1. On Render, choose **New**, then **Blueprint**, and select this repository. Render reads
   `render.yaml`.
2. Enter the values it asks for:

   | Name | Value |
   |---|---|
   | `DATABASE_URL` | The string from Neon |
   | `ACCESS_CODE` | Your access code |
   | `CORS_ORIGINS` | `http://localhost:3000` for now. It changes in step 4 |
   | `GEMINI_API_KEY` | Your key |
   | `GROQ_API_KEY` | Your key, or leave it empty |
   | `TAVILY_API_KEY` | Your key, or leave it empty |

3. Wait until the service is live. Its address looks like
   `https://agent-boardroom-api.onrender.com`.
4. Open that address with `/health/ready` at the end. It should show `"status":"ok"`.

The tables are created at the first start. Later changes on `main` are deployed when the
checks on GitHub have passed.

## 3. Website

1. On Vercel, import this repository and set **Root Directory** to `frontend`.
2. Add the environment variable `NEXT_PUBLIC_API_URL` with the address of the backend.
3. Deploy, and copy the address of the website.

`NEXT_PUBLIC_API_URL` is built into the website. If you change it, deploy again.

## 4. Connect them

On Render, open **Environment**, set `CORS_ORIGINS` to the address of the website, and
save. Then open the website and start a meeting with your access code.

## 5. Add a recorded meeting for visitors

Visitors without the access code can watch a recording. Until there is one, the link to it
is hidden.

1. Hold a meeting that shows what the team can do, and end it. Good ingredients are a
   question, a discussion with a decision, a research task and a proposal.
2. Export it. For a meeting on your computer:

   ```bash
   docker compose exec -T backend python -m app.export > frontend/src/demo/recording.json
   ```

   This takes the last meeting that has ended. For another one, add its id, which is the
   last part of its address.
3. **Read the file before you publish it.** It contains everything that was said.
4. Commit it and push to `main`.

## If something does not work

| What you see | What to do |
|---|---|
| "Waiting for the server" for longer than two minutes | Check that `NEXT_PUBLIC_API_URL` and `CORS_ORIGINS` are exactly the two addresses, with `https://`. Look at the logs on Render |
| The backend stops at the start with "ACCESS_CODE ... is required" | The code is missing or shorter than 12 characters |
| Database: Unavailable | Copy the connection string from Neon again, without spaces |
| "No AI model is available" | Check the keys on Render. The logs show `rejected` for a wrong key or model name |
| "The AI model has reached its limit" | Wait, or add a Groq key as backup |
| A preview address of Vercel does not connect | Only the address in `CORS_ORIGINS` may use the backend. Separate several addresses with commas |
| The microphone does not work | It needs `https://` and your permission in the browser |
