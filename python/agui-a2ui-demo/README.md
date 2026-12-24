# AG-UI and A2UI: apart, then together

Three small lessons around one task, planning a dinner party. Every element on
the page carries a badge that says which protocol put it there. Press a badge to
read what the feature is, why it is used, where the code is, and what was sent.

| Lesson | Who draws the UI | How data travels |
| --- | --- | --- |
| **1. AG-UI** | The app's own code | AG-UI events over SSE |
| **2. A2UI** | The agent, as A2UI JSON | A home-made endpoint, one JSON message per line |
| **3. Together** | Both, side by side | A2UI messages inside AG-UI events |

In one sentence: **AG-UI is how the agent and the app talk, A2UI is one thing they
can say.**

## Run it

```bash
cd python/agui-a2ui-demo
python -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python server.py  # http://localhost:8767
```

It works at once with a **scripted agent** (fixed answers, no model, free). Its
steps are the ones listed under each lesson.

For a real model, press **Sign in with OpenRouter**. There is no key to copy. The
default model is `deepseek/deepseek-v4.1-flash-1214`. The button next to it opens a
searchable list of all OpenRouter models that can call tools.

## What to look at

**Lesson 1.** The agent changes the party with small JSON Patches (shared state). You
change it too, and the agent knows. "Switch to dark mode" calls a function that lives
in your browser. "Order the groceries" ends the run with a question (interrupt).

**Lesson 2.** The form is built from JSON, piece by piece. Type in it: the line below
follows and no request is sent. Hover the badges under the form to see which
components use a feature. Note what is missing: no history, no progress, no error
format. The app had to invent those.

**Lesson 3.** The same A2UI, now delivered by AG-UI:

```
 agent calls the tool render_a2ui(surfaceId, data, components)
   ↓ ACTIVITY_SNAPSHOT  a2ui-surface  {a2ui_operations: [createSurface]}
   ↓ ACTIVITY_DELTA     add /a2ui_operations/-  updateComponents     (repeats)
 the renderer shows it. You fill in the form and press a button
   ↑ RunAgentInput      forwardedProps.a2uiAction.userAction = {name, context, …}
 the agent changes the party                ↓ STATE_DELTA
 the agent updates the surface              ↓ ACTIVITY_DELTA  updateDataModel
```

Two questions the lesson answers:

- **Shared state or A2UI data model?** The party belongs to the app and outlives any
  surface, so it is AG-UI state. Half-typed form input belongs to one surface, so it
  is A2UI data.
- **Interrupt or A2UI button?** Ordering costs money. The app draws that question
  itself (AG-UI interrupt), because UI drawn by a model can be wrong or misleading.

## Files

| File | What it does |
| --- | --- |
| `agent.py` | The AG-UI side. Search for `A2UI:` to find where the two meet. |
| `a2ui.py` | The A2UI side: catalog prompt, checks, and painting from half-finished JSON. |
| `brains.py` | Prompts, the LLM, and the scripted agent. |
| `party.py` | State, recipes and tools. Knows neither protocol. |
| `auth.py` | Sign-in with OpenRouter. |
| `server.py` | `POST /agent` (lessons 1 and 3), `POST /a2ui` (lesson 2), model list. |
| `static/features.js` | Every explanation, in one place. |
| `static/explain.js` | Badges and the right-hand panel. |
| `static/lesson-agui.js`, `static/lesson-a2ui.js` | The app side of the lessons. |
| `static/a2ui-renderer.js` | Hand-written A2UI renderer, from [`../a2ui-demo`](../a2ui-demo). |
| `static/vendor/ag-ui-client.js` | Official `@ag-ui/client` 1.0.7, from [`../ag-ui-demo`](../ag-ui-demo). |

## Sign-in and your key

- It is OAuth with PKCE. OpenRouter creates a key for this app and suggests a $5 limit
  and 30 days. You can change both on its page.
- The key stays on the server, in `.sessions.json` (readable by you only, ignored by
  git), so a restart does not sign you out. The browser only holds a session cookie.
- **Sign out** deletes the key here, not at OpenRouter. To delete it there, open the
  link that shows the credit left before you sign out.
- Use `localhost`, not `127.0.0.1`. The server redirects you if needed.

## Good to know

- The activity type `a2ui-surface`, `a2ui_operations` and `a2uiAction` follow the
  official `@ag-ui/a2ui-middleware`, which does this job in real projects. One
  difference: it repeats the whole list in snapshots, while this demo sends deltas so
  that each step is visible.
- The server trusts the state and history that the browser sends. A real app must keep
  prices and approvals on the server.
- Models differ in how well they write A2UI. If a surface is broken, the agent gets the
  list of problems and can try again (lesson 3 only).
- Environment variables: `OPENROUTER_MODEL` (default model), `PORT`.
